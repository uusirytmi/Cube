from random import Random
import unittest

from acm.benchmark import verify
from acm.cubie import SOLVED, apply, random_state
from acm.frames import solve_frames
from acm.reduce import normalized
from acm.selection import compare


class SelectionTests(unittest.TestCase):
    def test_controls_share_the_same_edge_actions_and_solve(self):
        for state in (SOLVED, apply(SOLVED, "U"), random_state(Random(81))):
            methods = compare(state)
            self.assertEqual(methods["baseline"], solve_frames(state))
            edge_reference = [apply(SOLVED, w) for w in methods["baseline"][0]]
            totals = {}
            sizes = {}
            for name, (edge, corner) in methods.items():
                self.assertEqual(len(edge), len(edge_reference))
                for word, ref in zip(edge, edge_reference):
                    effect = apply(SOLVED, word)
                    self.assertEqual((effect.ep, effect.eo), (ref.ep, ref.eo))
                sizes[name] = [len(normalized(w)) for w in edge]
                totals[name] = sum(sizes[name]) + sum(len(normalized(w)) for w in corner)
                verify(state, [" ".join(w) for w in edge], [" ".join(w) for w in corner])
            self.assertEqual(sizes["baseline"], sizes["equal_cost"])
            self.assertLessEqual(totals["equal_cost"], totals["baseline"])
            self.assertLessEqual(totals["lookahead"], min(totals["edge_only"], totals["equal_cost"]))
            self.assertLessEqual(totals["with_pure"], totals["lookahead"])
