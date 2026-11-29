import pandas as pd
from scipy.stats import t
from engine import City
from learning import policy


def validate(seeds, controllers):
    if len(set(seeds)) != len(seeds) or any(
        s < 1 or s >= 2**31 or s % 2 == 0 for s in seeds
    ):
        raise ValueError("Use distinct positive odd evaluation seeds below 2^31")
    if len(set(controllers)) != len(controllers):
        raise ValueError("Duplicate controllers")


def evaluate(cfg, seeds, controllers, publish, cancel):
    validate(seeds, controllers)
    rows = []
    for key in controllers:
        decide = policy(key, cfg)
        for seed in seeds:
            city = City(cfg, seed)
            for _ in range(cfg.horizon):
                if cancel.is_set():
                    publish(dict(status="cancelled", rows=rows))
                    return
                city.step(decide(city))
            rows.append(dict(controller=key, seed=seed, **city.metrics()))
            publish(
                dict(
                    status="running",
                    finished=len(rows),
                    target=len(seeds) * len(controllers),
                )
            )
    summary = []
    for key, group in pd.DataFrame(rows).groupby("controller", sort=False):
        for metric in city.metrics():
            xs = group[metric]
            mean, std = float(xs.mean()), float(xs.std(ddof=1))
            half = float(t.ppf(0.975, len(xs) - 1)) * std / len(xs) ** 0.5
            summary.append(
                dict(
                    controller=key,
                    metric=metric,
                    mean=mean,
                    std=std,
                    low=mean - half,
                    high=mean + half,
                )
            )
    publish(dict(status="completed", rows=rows, summary=summary))
