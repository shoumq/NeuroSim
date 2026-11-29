import gymnasium as gym
import numpy as np
from engine import City, Config


def local(city, i):
    c = city.cfg
    queues = [city.queue(i, d) for d in range(4)]
    waits = [
        max(0, city.t - city.lanes[i, d][0].ready) if city.lanes[i, d] else 0
        for d in range(4)
    ]
    density = [len(city.lanes[i, d]) / c.capacity for d in range(4)]
    return [
        *(q / (q + c.capacity) for q in queues),
        *(w / (w + 30) for w in waits),
        *density,
        city.phase[i],
        city.clearance[i] / c.yellow,
        min(1, city.age[i] / c.min_green),
        sum(density) / 4,
        city.recent[i] / (1 + city.recent[i]),
    ]


def observe(city):
    return np.asarray([local(city, i) for i in range(city.n)], dtype=np.float32).ravel()


def baseline(city, kind):
    if kind == "fixed":
        return [
            p ^ int(a >= city.cfg.fixed_green) for p, a in zip(city.phase, city.age)
        ]
    if kind != "adaptive":
        raise ValueError("Unknown baseline")
    out = []
    for i in range(city.n):
        q = [city.queue(i, d) for d in range(4)]
        score = q[1] + q[3] - q[0] - q[2]
        out.append(int(score > 0) if score else city.phase[i])
    return out


def decode(city, action):
    phases = city.phase.copy()
    if action:
        phases[int(action) - 1] ^= 1
    return phases


class TrafficEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, cfg=Config()):
        self.cfg = cfg
        self.action_space = gym.spaces.Discrete(cfg.rows * cfg.cols + 1)
        self.observation_space = gym.spaces.Box(
            0.0, 1.0, (17 * cfg.rows * cfg.cols,), np.float32
        )

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        # Even scenario seeds belong exclusively to training.
        self.city = City(self.cfg, int(self.np_random.integers(0, 2**30)) * 2)
        return observe(self.city), {}

    def step(self, action):
        r = self.city.step(decode(self.city, action))
        return (
            observe(self.city),
            float(r),
            False,
            self.city.t >= self.cfg.horizon,
            {"metrics": self.city.metrics()},
        )
