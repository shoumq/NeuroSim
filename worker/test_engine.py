import unittest
from engine import City, Config


class EngineTests(unittest.TestCase):
    def test_replay_capacity_and_conservation(self):
        a, b = [City(Config(capacity=2, rate=0.85), 31) for _ in range(2)]
        for t in range(160):
            for city in (a, b):
                city.step([(t // 8) % 2] * 4)
                self.assertTrue(all(len(l) <= 2 for l in city.lanes.values()))
                self.assertEqual(
                    city.generated,
                    city.done
                    + sum(map(len, city.lanes.values()))
                    + sum(map(len, city.pending.values())),
                )
            self.assertEqual(a.snapshot(), b.snapshot())

    def test_clearance(self):
        c = City(Config(min_green=3, yellow=2))
        for _ in range(3):
            c.step([1] * 4)
        self.assertEqual(c.phase, [0] * 4)
        c.step([1] * 4)
        self.assertEqual(c.clearance, [1] * 4)
        c.step([0] * 4)
        self.assertEqual(c.phase, [1] * 4)
        self.assertEqual(c.age, [0] * 4)

    def test_disturbances_independent(self):
        a, b = City(seed=9), City(seed=9)
        for t in range(100):
            a.step([0] * 4)
            b.step([t % 2] * 4)
            self.assertEqual(
                (a.generated, a.rng.getstate(), a.blocks),
                (b.generated, b.rng.getstate(), b.blocks),
            )

    def test_invalid_route(self):
        with self.assertRaises(ValueError):
            Config(routes=[[0, 3]])

    def test_custom_topology(self):
        cfg = Config(
            x_coords=[0, 3], y_coords=[0, 2], links=[[0, 1], [1, 3], [3, 2]], rate=0.7
        )
        city = City(cfg)
        self.assertIsNone(cfg.neighbor(0, 2))
        self.assertNotIn((0, 2), city.entries)
        for t in range(60):
            city.step([t // 8 % 2] * 4)
            for lane in city.lanes.values():
                for car in lane:
                    self.assertTrue(
                        all(
                            [a, b] in cfg.links or [b, a] in cfg.links
                            for a, b in zip(car.route, car.route[1:])
                        )
                    )
        with self.assertRaises(ValueError):
            Config(links=[[0, 1]])
