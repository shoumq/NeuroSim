import unittest
from threading import Event
from engine import Config
from evaluation import evaluate, validate


class EvaluationTests(unittest.TestCase):
    def test_seed_partition(self):
        for seeds in ([2, 3], [3, 3], [-1, 5]):
            with self.assertRaises(ValueError):
                validate(seeds, ["fixed"])

    def test_paired_replay(self):
        results = []
        for keys in (["fixed", "adaptive"], ["adaptive", "fixed"]):
            log = []
            evaluate(Config(horizon=48), [101, 103, 105], keys, log.append, Event())
            res = log[-1]
            self.assertEqual(len(res["summary"]), 12)
            for row in res["summary"]:
                self.assertLessEqual(row["low"], row["mean"])
                self.assertGreaterEqual(row["high"], row["mean"])
            results.append(
                sorted(res["rows"], key=lambda r: (r["controller"], r["seed"]))
            )
        self.assertEqual(*results)
