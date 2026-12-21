import unittest

from wardwise import PROJECTS, WEIGHTS, allocate


class AllocationTests(unittest.TestCase):
    def test_default_tradeoff(self):
        popular = allocate(PROJECTS, 10, "Popularity")
        balanced = allocate(PROJECTS, 10, "Balanced", 2)
        self.assertEqual([p.ward for p in popular], ["Central", "Central"])
        self.assertEqual([p.ward for p in balanced], ["East", "South"])

    def test_budget_and_coverage(self):
        for budget in range(26):
            for policy in WEIGHTS:
                floor = 2 if policy == "Balanced" else 0
                result = allocate(PROJECTS, budget, policy, floor)
                if result is None:
                    self.assertEqual(policy, "Balanced")
                    self.assertLess(budget, 8)
                else:
                    self.assertLessEqual(sum(p.cost for p in result), budget)
                    self.assertGreaterEqual(len({p.ward for p in result}), floor)

    def test_empty_and_infeasible(self):
        self.assertEqual(allocate(PROJECTS, 0, "Popularity"), ())
        self.assertIsNone(allocate(PROJECTS, 10, "Balanced", 5))


if __name__ == "__main__":
    unittest.main()
