import unittest
from stable_baselines3.common.env_checker import check_env
from environment import *


class EnvironmentTests(unittest.TestCase):
    def test_contract(self):
        env = TrafficEnv(Config(rows=3, cols=2, horizon=8))
        check_env(env)
        env.reset(seed=5)
        a = env.city.seed
        env.reset(seed=5)
        self.assertEqual(a, env.city.seed)
        self.assertEqual(a % 2, 0)
        for _ in range(8):
            obs, _, end, trunc, _ = env.step(1)
        self.assertTrue(trunc and not end and env.observation_space.contains(obs))

    def test_baselines(self):
        for policy in ["fixed", "adaptive"]:
            c = City()
            for _ in range(120):
                c.step(baseline(c, policy))
            self.assertGreater(c.done, 0)
            self.assertGreater(c.changes, 0)
