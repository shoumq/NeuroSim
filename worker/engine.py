"""Synchronous one-second traffic model. Randomness is reserved for demand and incidents."""

from collections import defaultdict, deque
from dataclasses import dataclass, field
import math
import random

DIR = [(0, -1), (1, 0), (0, 1), (-1, 0)]


@dataclass(frozen=True)
class Config:
    rows: int = 2
    cols: int = 2
    horizon: int = 240
    rate: float = 0.28
    pattern: str = "peak"
    capacity: int = 12
    transit: int = 5
    min_green: int = 5
    yellow: int = 2
    fixed_green: int = 10
    incident_rate: float = 0.008
    routes: list = field(default_factory=list)

    x_coords: list[float] = field(default_factory=list)
    y_coords: list[float] = field(default_factory=list)
    links: list[list[int]] = field(default_factory=list)
    local_policies: list[str] = field(default_factory=list)
    exchange_neighbors: bool = False

    def __post_init__(self):
        if self.local_policies and (
            len(self.local_policies) != self.rows * self.cols
            or any(
                p not in ("fixed", "adaptive", "oldest") for p in self.local_policies
            )
        ):
            raise ValueError("Supply one valid local policy per junction")
        for name, lo, hi in [
            ("rows", 1, 4),
            ("cols", 1, 4),
            ("horizon", 1, 3600),
            ("capacity", 1, 100),
            ("transit", 1, 60),
            ("min_green", 1, 120),
            ("yellow", 1, 30),
            ("fixed_green", 1, 120),
        ]:
            v = getattr(self, name)
            if type(v) is not int or not lo <= v <= hi:
                raise ValueError(f"{name} must be an integer from {lo} to {hi}")
        if (
            self.pattern not in ("peak", "off-peak", "uniform")
            or not 0 <= self.rate <= 1
            or not 0 <= self.incident_rate <= 1
        ):
            raise ValueError("Invalid demand or incident setting")
        for coords, count in [(self.x_coords, self.cols), (self.y_coords, self.rows)]:
            if coords and (
                len(coords) != count
                or any(not math.isfinite(x) for x in coords)
                or any(b <= a for a, b in zip(coords, coords[1:]))
            ):
                raise ValueError(
                    "Grid coordinates must be finite and strictly increasing"
                )
        if self.links:
            for pair in self.links:
                if len(pair) != 2 or any(
                    type(i) is not int or not 0 <= i < self.rows * self.cols
                    for i in pair
                ):
                    raise ValueError("Invalid road endpoints")
                if pair[1] not in [self.grid_neighbor(pair[0], d) for d in range(4)]:
                    raise ValueError("Roads must join adjacent grid locations")
            if len(self.distances(0)) != self.rows * self.cols:
                raise ValueError("Road network must be connected")
        for path in self.routes:
            if not path or any(
                type(i) is not int or not 0 <= i < self.rows * self.cols for i in path
            ):
                raise ValueError("Invalid route node")
            if not any(self.grid_neighbor(path[0], d) is None for d in range(4)):
                raise ValueError("Route must begin at a boundary")
            if any(
                b not in [self.neighbor(a, d) for d in range(4)]
                for a, b in zip(path, path[1:])
            ):
                raise ValueError("Route crosses a missing link")

    def distances(self, target):
        distance = {target: 0}
        frontier = deque([target])
        while frontier:
            node = frontier.popleft()
            for side in range(4):
                other = self.neighbor(node, side)
                if other is not None and other not in distance:
                    distance[other] = distance[node] + 1
                    frontier.append(other)
        return distance

    def neighbor(self, node, side):
        other = self.grid_neighbor(node, side)
        if (
            self.links
            and [node, other] not in self.links
            and [other, node] not in self.links
        ):
            return None
        return other

    def grid_neighbor(self, node, side):
        dx, dy = DIR[side]
        x, y = node % self.cols + dx, node // self.cols + dy
        return y * self.cols + x if 0 <= x < self.cols and 0 <= y < self.rows else None


@dataclass
class Car:
    id: int
    route: list
    born: int
    index: int = 0
    ready: int = 0
    wait: int = 0


class City:
    def __init__(self, cfg=Config(), seed=1):
        self.cfg, self.seed, self.rng = cfg, seed, random.Random(seed)
        self.n = cfg.rows * cfg.cols
        self.lanes = {(i, d): deque() for i in range(self.n) for d in range(4)}
        self.entries = [k for k in self.lanes if cfg.grid_neighbor(*k) is None]
        self.paths = [cfg.distances(i) for i in range(self.n)] if cfg.links else []
        self.pending = defaultdict(deque)
        self.phase = [0] * self.n
        self.age = [0] * self.n
        self.clearance = [0] * self.n
        self.request = [0] * self.n
        self.recent = [0.0] * self.n
        self.blocks = {}
        self.t = self.generated = self.done = self.changes = 0
        self.wait_sum = self.queue_sum = self.travel_sum = 0
        self.last_reward = 0.0

    def incident(self, node, side, duration):
        if (node, side) not in self.lanes or not 1 <= duration <= 600:
            raise ValueError("Invalid incident")
        self.blocks[node, side] = max(
            self.blocks.get((node, side), 0), self.t + duration
        )

    def demand(self):
        c, r = self.cfg, self.rng
        factor = {
            "peak": 0.65 + 0.7 * math.sin(math.pi * self.t / c.horizon) ** 2,
            "off-peak": 0.55,
            "uniform": 1.0,
        }[c.pattern]
        if r.random() < c.incident_rate:
            self.incident(r.randrange(self.n), r.randrange(4), r.randint(6, 18))
        for node, side in self.entries:
            if r.random() >= min(1, c.rate * factor * (1.15 if side % 2 else 0.85)):
                continue
            if c.routes:
                paths = [p for p in c.routes if p[0] == node]
                if not paths:
                    continue
                route = r.choice(paths)
            else:
                target = r.randrange(self.n)
                route = [node]
                while route[-1] != target:
                    a = route[-1]
                    if self.paths:
                        dist = self.paths[target]
                        choices = [
                            b
                            for d in range(4)
                            if (b := c.neighbor(a, d)) is not None and dist[b] < dist[a]
                        ]
                        route.append(r.choice(choices))
                        continue
                    dirs = []
                    if a % c.cols != target % c.cols:
                        dirs.append(1 if a % c.cols < target % c.cols else 3)
                    if a // c.cols != target // c.cols:
                        dirs.append(2 if a // c.cols < target // c.cols else 0)
                    route.append(c.neighbor(a, r.choice(dirs)))
            self.generated += 1
            self.pending[node, side].append(Car(self.generated, route, self.t))

    def queue(self, node, side):
        return len(self.pending[node, side]) + sum(
            v.ready <= self.t for v in self.lanes[node, side]
        )

    def step(self, actions):
        if (
            self.t >= self.cfg.horizon
            or len(actions) != self.n
            or any(a not in (0, 1) for a in actions)
        ):
            raise ValueError("Invalid step")
        c = self.cfg
        self.request = list(actions)
        before, switches = self.done, self.changes
        self.demand()
        incoming = [0] * self.n
        for k in self.entries:
            while self.pending[k] and len(self.lanes[k]) < c.capacity:
                car = self.pending[k].popleft()
                car.ready = self.t + c.transit
                self.lanes[k].append(car)
                incoming[k[0]] += 1
        for i, action in enumerate(actions):
            if (
                not self.clearance[i]
                and action != self.phase[i]
                and self.age[i] >= c.min_green
            ):
                self.clearance[i] = c.yellow
                self.changes += 1
            if self.clearance[i]:
                self.clearance[i] -= 1
                if not self.clearance[i]:
                    self.phase[i] ^= 1
                    self.age[i] = 0
                continue
            self.age[i] += 1
            sides = [self.phase[i], self.phase[i] + 2]
            sides.sort(
                key=lambda d: (
                    self.lanes[i, d][0].ready if self.lanes[i, d] else math.inf
                )
            )
            for d in sides:
                lane = self.lanes[i, d]
                if (
                    not lane
                    or lane[0].ready > self.t
                    or self.blocks.get((i, d), 0) > self.t
                ):
                    continue
                v = lane[0]
                if v.index + 1 < len(v.route):
                    dest = v.route[v.index + 1]
                    back = next(s for s in range(4) if c.neighbor(dest, s) == i)
                    out = self.lanes[dest, back]
                    if len(out) >= c.capacity:
                        continue
                    v.index += 1
                    v.ready = self.t + c.transit
                    out.append(v)
                    incoming[dest] += 1
                else:
                    self.done += 1
                    self.travel_sum += self.t + 1 - v.born
                lane.popleft()
                break
        q = 0
        for k, lane in self.lanes.items():
            for v in lane:
                if v.ready <= self.t:
                    v.wait += 1
                    q += 1
            q += len(self.pending[k])
        self.wait_sum += q
        self.queue_sum += q
        self.recent = [0.8 * a + 0.2 * b for a, b in zip(self.recent, incoming)]
        self.t += 1
        self.last_reward = (
            (self.done - before)
            - 0.15 * q / self.n
            - 0.25 * q / max(1, self.generated)
            - 0.2 * (self.changes - switches)
        )
        return self.last_reward

    def metrics(self):
        return dict(
            wait=self.wait_sum / max(1, self.generated),
            queue=self.queue_sum / max(1, self.t),
            throughput=3600 * self.done / max(1, self.t),
            travel=self.travel_sum / max(1, self.done),
            completion=100 * self.done / max(1, self.generated),
            changes=self.changes,
        )

    def snapshot(self):
        return dict(
            t=self.t,
            seed=self.seed,
            rows=self.cfg.rows,
            cols=self.cfg.cols,
            horizon=self.cfg.horizon,
            generated=self.generated,
            completed=self.done,
            metrics=self.metrics(),
            reward=self.last_reward,
            nodes=[
                dict(
                    id=i,
                    phase=self.phase[i],
                    yellow=self.clearance[i],
                    age=self.age[i],
                    action=self.request[i],
                    queues=[self.queue(i, d) for d in range(4)],
                )
                for i in range(self.n)
            ],
            vehicles=[
                dict(
                    id=v.id,
                    node=i,
                    side=d,
                    progress=max(
                        0,
                        min(
                            1 - (v.ready - self.t) / self.cfg.transit,
                            1 - j / (self.cfg.capacity + 1),
                        ),
                    ),
                )
                for (i, d), lane in self.lanes.items()
                for j, v in enumerate(lane)
            ],
            incidents=[
                dict(node=i, side=d, until=end)
                for (i, d), end in self.blocks.items()
                if end > self.t
            ],
        )
