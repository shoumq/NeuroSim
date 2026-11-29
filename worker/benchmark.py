"""End-to-end paired experiment through the public Go API."""

import argparse
import csv
import io
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from dataclasses import asdict
from engine import Config


def benchmark(base, out, steps):
    def request(path, body=None):
        req = Request(
            base + "/api/" + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        with urlopen(req, timeout=30) as response:
            return json.load(response)

    def finish(kind, body, path=None):
        key = request(path or kind, body)["id"]
        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            run = request(kind + "/" + key)
            result = run["result"]
            if result["status"] == "completed":
                return run
            if result["status"] != "running":
                raise RuntimeError(result)
            time.sleep(0.25)
        raise TimeoutError(key)

    cfg = asdict(Config())
    keys = ["fixed", "adaptive"]
    labels = {"fixed": "Fixed timing", "adaptive": "Adaptive"}
    versions = {}
    initial = []
    for alg in ("ppo", "dqn"):
        run = finish(
            "training",
            dict(config=cfg, seed=7, algorithm=alg, steps=steps, interval=steps),
        )
        key = run["result"]["checkpoints"][-1]
        keys.append(key)
        labels[key] = alg.upper()
        untrained = run["result"]["checkpoints"][0]
        initial.append(untrained)
        labels[untrained] = alg.upper()+" initial"
        for model in request("models"):
            if model["id"] in (key,untrained):
                versions[labels[model["id"]]] = model
        print(alg, run["id"], key, flush=True)
    spec = dict(config=cfg, seeds=list(range(301,321,2)), controllers=keys+initial)
    first = finish("experiments", spec)
    repeated = finish("experiments", {}, "experiments/" + first["id"] + "/replay")
    assert first["result"] == repeated["result"], "Replay differed"
    with urlopen(
        base + "/api/experiments/" + first["id"] + "/csv", timeout=30
    ) as response:
        raw = response.read().decode()
    assert len(list(csv.DictReader(io.StringIO(raw)))) == len(spec["controllers"]) * len(spec["seeds"])
    out.mkdir(exist_ok=True, parents=True)
    (out / "per-seed.csv").write_text(raw, encoding="utf-8")
    (out / "experiment.json").write_text(
        json.dumps(
            dict(
                config=spec,
                steps=steps,
                training_seed=7,
                models=versions,
                experiment_id=first["id"],
                replay_id=repeated["id"],
                summary=first["result"]["summary"],
            ),
            indent=2,
        )
    )
    metrics = {
        "wait": "Wait per arrival (s)",
        "queue": "Mean network queue (vehicles)",
        "throughput": "Throughput (vehicles/hour)",
        "travel": "Completed travel time (s)",
        "completion": "Routes completed (%)",
        "changes": "Signal changes",
    }
    fig, axes = plt.subplots(2, 3, figsize=(13, 7), layout="constrained")
    df = pd.DataFrame(first["result"]["summary"])
    for ax, (metric, title) in zip(axes.flat, metrics.items()):
        subset = df[(df.metric == metric) & df.controller.isin(keys)]
        ax.bar(
            [labels[k] for k in subset.controller],
            subset["mean"],
            yerr=subset["high"] - subset["mean"],
            capsize=4,
            color=["#73857c", "#45906c", "#5689aa", "#b19561"],
        )
        ax.set_title(title, fontsize=11)
        ax.spines[["right", "top"]].set_visible(False)
    fig.suptitle(
        f"NeuroSim · ten held-out traffic seeds · {steps:,} training steps\nMeans with 95% Student t intervals",
        fontsize=14,
    )
    fig.savefig(out / "comparison.png", dpi=150)
    plt.close(fig)
    print(
        df[df.metric == "wait"]
        .assign(controller=lambda d: d.controller.map(labels))
        .to_string(index=False)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://api:8080")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=32768)
    args = parser.parse_args()
    benchmark(args.url, args.output, args.steps)
