import unittest
from random import Random

from acm.benchmark import verify
from acm.cubie import SOLVED, apply, random_state
from acm.route_selection import compare_routes
from acm.selection import solve_selected
from acm.reduce import normalized


class RouteSelectionTests(unittest.TestCase):
    def test_methods_and_portfolio(self):
        for state in (SOLVED, apply(SOLVED, "U"), random_state(Random(209))):
            counters = {}
            solutions = compare_routes(state, diagnostics=counters)
            self.assertEqual(solutions["baseline"], solve_selected(state))
            lengths = {}
            for method, (edge, corner) in solutions.items():
                verify(state, [" ".join(w) for w in edge], [" ".join(w) for w in corner])
                lengths[method] = sum(len(normalized(w)) for phase in (edge, corner) for w in phase)
            self.assertEqual(lengths["portfolio"], min(lengths[m] for m in ("baseline", "fixed", "dynamic")))
            for method in ("fixed", "dynamic"):
                self.assertTrue(1 <= counters[method + "_routes"] <= 4)
