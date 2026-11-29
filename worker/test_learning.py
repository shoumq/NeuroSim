import os
import tempfile
import unittest
from threading import Event
from unittest.mock import patch
from engine import City, Config
from learning import train, policy, checkpoints


class TrainingTests(unittest.TestCase):
    def test_training_and_reload(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, MODEL_DIR=d):
            for alg in ("ppo", "dqn"):
                logs = []
                cfg = Config(horizon=16)
                train(cfg, alg, 3, 64, 32, logs.append, Event())
                last = logs[-1]
                self.assertEqual(last["status"], "completed")
                self.assertEqual(len(last["episodes"]), 4)
                key = last["checkpoints"][-1]
                a, b = policy(key, cfg), policy(key, cfg)
                city = City(cfg, 101)
                for _ in range(16):
                    self.assertEqual(a(city), b(city))
                    city.step(a(city))
            self.assertEqual(len(checkpoints()), 6)

    def test_cancel(self):
        flag = Event()
        flag.set()
        logs = []
        train(Config(), "ppo", 1, 64, 32, logs.append, flag)
        self.assertEqual(logs[-1]["status"], "cancelled")
