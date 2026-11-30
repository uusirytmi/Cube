import unittest
from random import Random

from acm.cubie import SOLVED, apply, random_state
from acm.routes import ALL, MIDDLE, WHITE, edge_routes
from acm.stickers import replay


class RouteTests(unittest.TestCase):
    def test_route_budget_and_different_directed_cycles(self):
        state = random_state(Random(37391))
        for fixed in (True, False):
            counts = {}
            paths = edge_routes(state, fixed=fixed, limit=4, diagnostics=counts)
            self.assertEqual(len(paths), 4)
            self.assertEqual(paths, edge_routes(state, fixed=fixed, limit=4))
            self.assertEqual(paths[:1], edge_routes(state, fixed=fixed, limit=1))
            # Route geometries differ even if all orientation deltas are ignored.
            projections = {tuple(apply(SOLVED, w).ep for w in r.edge) for r in paths}
            self.assertEqual(len(projections), 4)
            self.assertGreater(counts["decisions"], 0)
            self.assertGreater(counts["position_candidates"], counts["decisions"])
            self.assertGreaterEqual(counts["flip_candidates"], 0)
        with self.assertRaises(ValueError):
            edge_routes(state, fixed=True, limit=0)

    def test_checkpoints_and_independent_replay(self):
        rng = Random(65471)
        for _ in range(20):
            initial = random_state(rng)
            for fixed in (True, False):
                goals = (WHITE, WHITE | MIDDLE, ALL) if fixed else (ALL,)
                for route in edge_routes(initial, fixed=fixed):
                    state = initial
                    marks = []
                    for n in range(len(route.edge) + 1):
                        done = [all(state.ep[i] == i and state.eo[i] == 0 for i in g)
                                for g in goals]
                        self.assertTrue(all(done[:len(marks)]))
                        while len(marks) < len(done) and done[len(marks)]:
                            marks.append(n)
                        if n != len(route.edge):
                            state = replay(state, route.edge[n])
                    self.assertEqual(tuple(marks), route.checkpoints)
                    self.assertEqual(len(marks), len(goals))

    def test_odd_parity_respects_existing_layers_in_both_modes(self):
        state = apply(SOLVED, "U")
        for fixed in (True, False):
            for r in edge_routes(state, fixed=fixed):
                self.assertIn(r.edge[0], (("U",), ("U'",)))
                if fixed:
                    self.assertEqual(r.checkpoints[:2], (0, 0))
        self.assertEqual(edge_routes(SOLVED, fixed=True)[0].checkpoints, (0, 0, 0))
