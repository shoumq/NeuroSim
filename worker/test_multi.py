import unittest
from multi import JunctionAgent, JunctionTeam, Reading
from engine import Config, City
from learning import policy
from environment import baseline


class MultiTests(unittest.TestCase):
    def test_local_observations(self):
        local = Reading((3, 4, 0, 0), (1, 7, 0, 0), 0.5, 0, 8)
        agent = JunctionAgent(0, "adaptive", 10)
        self.assertEqual(agent.decide(local, {}), 1)
        self.assertEqual(agent.decide(local, {3: 1}), 0)

    def test_distinct_policies(self):
        cfg = Config(
            local_policies=["fixed", "oldest", "adaptive", "fixed"],
            exchange_neighbors=True,
        )
        team = policy("multi", cfg)
        self.assertIsInstance(team, JunctionTeam)
        c = City(cfg)
        for _ in range(100):
            actions = team(c)
            self.assertEqual(actions[0], baseline(c, "fixed")[0])
            c.step(actions)
        self.assertGreater(c.done, 0)
        with self.assertRaises(ValueError):
            Config(local_policies=["fixed"])
