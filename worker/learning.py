from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
from uuid import uuid4

from stable_baselines3 import PPO, DQN
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.monitor import Monitor
from environment import TrafficEnv, baseline, decode, observe

ALGORITHMS = {"ppo": PPO, "dqn": DQN}


def root():
    path = Path(os.environ.get("MODEL_DIR", "models"))
    path.mkdir(exist_ok=True, parents=True)
    return path


def checkpoints():
    return sorted(
        (json.loads(p.read_text()) for p in root().glob("*.json")),
        key=lambda m: m["id"],
    )


def save(model, algorithm, cfg, seed, run):
    key = f"{run}-{model.num_timesteps}"
    path = root() / f"{key}.zip"
    model.save(path)
    meta = dict(
        id=key,
        algorithm=algorithm,
        config=asdict(cfg),
        seed=seed,
        steps=model.num_timesteps,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        schema=1,
    )
    tmp = root() / f"{key}.tmp"
    tmp.write_text(json.dumps(meta))
    tmp.replace(root() / f"{key}.json")
    return key


def policy(key, cfg):
    if key == "multi":
        from multi import JunctionTeam

        return JunctionTeam(cfg)
    if key in ("adaptive", "fixed"):
        return lambda city: baseline(city, key)
    if not re.fullmatch(r"[0-9a-f]{32}-[0-9]+", key):
        raise ValueError("Expected a baseline or a checkpoint ID")
    manifest = root() / f"{key}.json"
    if not manifest.exists():
        raise ValueError("Checkpoint not found")
    meta = json.loads(manifest.read_text())
    if (cfg.rows, cfg.cols) != (meta["config"]["rows"], meta["config"]["cols"]):
        raise ValueError("Checkpoint grid differs from scenario")
    path = root() / f"{key}.zip"
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"]:
        raise ValueError("Checkpoint checksum mismatch")
    model = ALGORITHMS[meta["algorithm"]].load(path, device="cpu")
    return lambda city: decode(
        city, int(model.predict(observe(city), deterministic=True)[0].item())
    )


def train(cfg, algorithm, seed, steps, interval, publish, cancel):
    run = uuid4().hex
    env = Monitor(TrafficEnv(cfg))
    opts = (
        dict(n_steps=32, batch_size=32, n_epochs=4)
        if algorithm == "ppo"
        else dict(
            buffer_size=10000,
            learning_starts=32,
            train_freq=4,
            batch_size=32,
            target_update_interval=128,
        )
    )
    model = ALGORITHMS[algorithm]("MlpPolicy", env, seed=seed, device="cpu", **opts)
    episodes = []
    saved = [] if cancel.is_set() else [save(model, algorithm, cfg, seed, run)]

    def report(status):
        losses = {
            k: float(v) for k, v in model.logger.name_to_value.items() if "loss" in k
        }
        publish(
            dict(
                status=status,
                steps=model.num_timesteps,
                target=steps,
                episodes=list(episodes),
                losses=losses,
                checkpoints=list(saved),
                algorithm=algorithm,
                seed=seed,
            )
        )

    class Progress(BaseCallback):
        def _on_step(self):
            episode = self.locals["infos"][0].get("episode")
            if episode:
                episodes.append(
                    dict(
                        step=self.num_timesteps,
                        reward=episode["r"],
                        length=episode["l"],
                    )
                )
            if self.num_timesteps % interval == 0 and self.num_timesteps < steps:
                saved.append(save(model, algorithm, cfg, seed, run))
            if episode or self.num_timesteps % 16 == 0:
                report("running")
            return not cancel.is_set()

    try:
        model.learn(total_timesteps=steps, callback=Progress())
        if not cancel.is_set():
            saved.append(save(model, algorithm, cfg, seed, run))
        report("cancelled" if cancel.is_set() else "completed")
    finally:
        env.close()
