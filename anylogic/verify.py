"""Compare a default Simulation CSV with the reference city, second by second."""

import csv
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "worker"))
from engine import City, Config
from multi import JunctionTeam


def verify(path):
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    cfg = Config()
    if len(rows) != cfg.horizon:
        raise ValueError(f"Expected {cfg.horizon} seconds, got {len(rows)}")
    city = City(cfg, int(rows[0]["seed"]))
    policies = {
        "adaptive": JunctionTeam(cfg),
        "multi": JunctionTeam(cfg),
        "fixed": JunctionTeam(Config(local_policies=["fixed"] * city.n)),
    }
    for row in rows:
        previous = city.queue_sum
        reward = city.step(policies[row["controller"]](city))
        expected = dict(seed=city.seed, t=city.t, generated=city.generated, completed=city.done,
                        queued=city.queue_sum - previous,
                        reward=reward, **city.metrics())
        for field, value in expected.items():
            if not math.isclose(float(row[field]), value, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError(f"t={city.t} {field}: AnyLogic={row[field]}, reference={value}")
    print(f"OK: {city.t} steps, {city.done}/{city.generated} trips completed, seed={city.seed}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
    else:
        path = max((HERE / "results").glob("traffic-*.csv"), key=lambda p: p.stat().st_mtime,
                   default=None)
        if path is None:
            raise SystemExit("Run Simulation in AnyLogic first, or supply a CSV path.")
    verify(path)
