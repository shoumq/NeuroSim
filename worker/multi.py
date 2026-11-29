"""Independent junction controllers decide simultaneously from local sensor readings."""

from dataclasses import dataclass
from engine import City


@dataclass(frozen=True)
class Reading:
    queues: tuple
    waits: tuple
    occupied: float
    phase: int
    age: int


def sense(city: City, node: int):
    lanes = [city.lanes[node, d] for d in range(4)]
    return Reading(
        tuple(city.queue(node, d) for d in range(4)),
        tuple(max(0, city.t - l[0].ready) if l else 0 for l in lanes),
        sum(map(len, lanes)) / (4 * city.cfg.capacity),
        city.phase[node],
        city.age[node],
    )


@dataclass(frozen=True)
class JunctionAgent:
    node: int
    strategy: str
    fixed_green: int

    def decide(self, local, neighbors):
        if self.strategy == "fixed":
            return local.phase ^ int(local.age >= self.fixed_green)
        weights = local.queues if self.strategy == "adaptive" else local.waits
        # Downweight an approach when its straight-ahead neighbor reports high occupancy.
        demand = [
            w * (1 - neighbors.get((d + 2) % 4, 0)) for d, w in enumerate(weights)
        ]
        diff = demand[1] + demand[3] - demand[0] - demand[2]
        return int(diff > 0) if diff else local.phase


class JunctionTeam:
    def __init__(self, cfg):
        self.exchange = cfg.exchange_neighbors
        self.agents = [
            JunctionAgent(i, kind, cfg.fixed_green)
            for i, kind in enumerate(
                cfg.local_policies or ["adaptive"] * (cfg.rows * cfg.cols)
            )
        ]
        self.adjacent = [
            {d: n for d in range(4) if (n := cfg.neighbor(a.node, d)) is not None}
            for a in self.agents
        ]

    def __call__(self, city):
        readings = [sense(city, a.node) for a in self.agents]
        return [
            a.decide(
                readings[a.node],
                {d: readings[n].occupied for d, n in self.adjacent[a.node].items()}
                if self.exchange
                else {},
            )
            for a in self.agents
        ]
