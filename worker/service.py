import asyncio
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import logging
from threading import Event
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from engine import City, Config
from learning import policy, checkpoints
from optimizer import run_training


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Scenario(Strict):
    config: Config = Field(default_factory=Config)
    seed: int = Field(default=101, ge=0, le=2**31 - 1)
    controller: str = "adaptive"


class Control(Strict):
    command: Literal["start", "pause", "reset", "speed", "controller", "incident"]
    speed: float = Field(default=1, ge=0.25, le=16)
    controller: str = "adaptive"
    node: int = 0
    side: int = 0
    duration: int = Field(default=15, ge=1, le=600)


class Training(Strict):
    config: Config = Field(default_factory=Config)
    algorithm: Literal["ppo", "dqn"] = "ppo"
    seed: int = Field(default=7, ge=0, le=2**31 - 1)
    steps: int = Field(default=4096, ge=64, le=1000000, multiple_of=32)
    interval: int = Field(default=1024, ge=32, le=1000000)


class Experiment(Strict):
    config: Config = Field(default_factory=Config)
    seeds: list[int] = Field(
        default_factory=lambda: [101, 103, 105], min_length=2, max_length=50
    )
    controllers: list[str] = Field(
        default_factory=lambda: ["fixed", "adaptive"], min_length=1, max_length=12
    )


sessions = {}
jobs = {}
pool = ThreadPoolExecutor(max_workers=2)
log = logging.getLogger("uvicorn.error")


def get_session(key):
    if key not in sessions:
        raise HTTPException(404, "Simulation expired or missing")
    s = sessions[key]
    s["seen"] = time.monotonic()
    return s


def state(s):
    return dict(
        **s["city"].snapshot(),
        id=s["id"],
        status=s["status"],
        speed=s["speed"],
        controller=s["controller"],
        config=asdict(s["city"].cfg),
    )


async def clock():
    while True:
        now = time.monotonic()
        for key, s in list(sessions.items()):
            if now - s["seen"] > 3600:
                del sessions[key]
                continue
            if s["status"] == "running" and now >= s["next"]:
                c = s["city"]
                c.step(s["policy"](c))
                s["next"] = now + 1 / s["speed"]
                if c.t == c.cfg.horizon:
                    s["status"] = "finished"
        await asyncio.sleep(0.02)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(clock())
    yield
    task.cancel()
    for job in jobs.values():
        job["cancel"].set()
    await asyncio.gather(task, return_exceptions=True)
    pool.shutdown(wait=True)


app = FastAPI(title="NeuroSim worker", lifespan=lifespan)


@app.exception_handler(ValueError)
async def invalid(request: Request, exc: ValueError):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/models")
def models():
    return checkpoints()


@app.post("/simulations")
async def create_sim(spec: Scenario):
    if len(sessions) >= 128:
        raise HTTPException(429, "Session limit reached")
    key = uuid4().hex
    s = dict(
        id=key,
        city=City(spec.config, spec.seed),
        policy=policy(spec.controller, spec.config),
        controller=spec.controller,
        status="paused",
        speed=1,
        next=0,
        seen=time.monotonic(),
    )
    sessions[key] = s
    return state(s)


@app.get("/simulations/{key}")
async def read_sim(key: str):
    return state(get_session(key))


@app.delete("/simulations/{key}")
async def close_sim(key: str):
    get_session(key)
    del sessions[key]
    return {"status": "closed"}


@app.post("/simulations/{key}/control")
async def control(key: str, body: Control):
    s = get_session(key)
    c = s["city"]
    match body.command:
        case "start":
            if c.t >= c.cfg.horizon:
                raise HTTPException(409, "Reset the finished scenario first")
            s.update(status="running", next=time.monotonic() + 1 / s["speed"])
        case "pause":
            s["status"] = "paused"
        case "reset":
            s.update(city=City(c.cfg, c.seed), status="paused")
        case "speed":
            s.update(speed=body.speed, next=time.monotonic() + 1 / body.speed)
        case "controller":
            s.update(policy=policy(body.controller, c.cfg), controller=body.controller)
        case "incident":
            c.incident(body.node, body.side, body.duration)
    return state(s)


def launch(key, initial, run):
    if key in jobs:
        return jobs[key]["data"]
    if sum(j["data"]["status"] == "running" for j in jobs.values()) >= 2:
        raise HTTPException(429, "Both worker slots are busy")
    j = dict(data=dict(status="running", **initial), cancel=Event())
    jobs[key] = j

    def publish(data):
        j["data"] = data

    def execute():
        try:
            run(publish, j["cancel"])
        except Exception as exc:
            log.exception("Job failed", extra={"job": key})
            publish(dict(status="failed", error=str(exc)))

    pool.submit(execute)
    return j["data"]


@app.put("/training/{key}")
async def training(key: str, spec: Training):
    if any(
        j["data"].get("algorithm") and j["data"]["status"] == "running"
        for k, j in jobs.items()
        if k != key
    ):
        raise HTTPException(409, "Training already running")
    progress = launch(
        key,
        dict(algorithm=spec.algorithm, target=spec.steps, steps=0),
        lambda pub, stop: run_training(
            spec.config, spec.algorithm, spec.seed, spec.steps, spec.interval, pub, stop
        ),
    )
    return dict(config=spec.model_dump(), progress=progress)


@app.put("/experiments/{key}")
async def experiment(key: str, spec: Experiment):
    from evaluation import evaluate, validate

    validate(spec.seeds, spec.controllers)
    progress = launch(
        key,
        {},
        lambda pub, stop: evaluate(
            spec.config, spec.seeds, spec.controllers, pub, stop
        ),
    )
    return dict(config=spec.model_dump(), progress=progress)


@app.get("/jobs/{key}")
async def job(key: str):
    if key not in jobs:
        raise HTTPException(404, "Worker job unavailable")
    return jobs[key]["data"]


@app.post("/jobs/{key}/cancel")
async def cancel(key: str):
    await job(key)
    jobs[key]["cancel"].set()
    return jobs[key]["data"]


@app.delete("/jobs/{key}")
async def acknowledge(key: str):
    data = await job(key)
    if data["status"] == "running":
        raise HTTPException(409, "Job is active")
    del jobs[key]
    return {"status": "released"}
