import unittest
from dataclasses import replace
from random import Random

from acm.corner_score import corner_score, solve_corners
from acm.cubie import SOLVED, apply, random_state
from acm.solver import solve
from acm.stickers import replay


class CornerScoreTests(unittest.TestCase):
    def test_permutation_and_cycle_twists(self):
        cp = (1, 2, 0, 4, 5, 3, 6, 7)
        untwisted = corner_score(cp, SOLVED.co)
        self.assertEqual(corner_score(SOLVED.cp, SOLVED.co), 0)
        self.assertGreater(untwisted, 0)
        # Two opposing twists in one cycle cancel when its pieces are placed.
        self.assertEqual(corner_score(cp, (1, 2, 0, 0, 0, 0, 0, 0)), untwisted)
        self.assertGreater(corner_score(cp, (1, 0, 0, 2, 0, 0, 0, 0)), untwisted)

    def test_even_cycle_pairing(self):
        cp = (1, 0, 3, 2, 5, 4, 7, 6)
        # Pair the first and third cycles, then the second and fourth.
        self.assertEqual(corner_score(cp, (1, 0, 1, 0, 2, 0, 2, 0)), corner_score(cp, SOLVED.co))

    def test_twists_in_place(self):
        pair = corner_score(SOLVED.cp, (1, 2, 0, 0, 0, 0, 0, 0))
        triple = corner_score(SOLVED.cp, (1, 1, 1, 0, 0, 0, 0, 0))
        two_triples = corner_score(SOLVED.cp, (1, 1, 1, 2, 2, 2, 0, 0))
        self.assertGreater(pair, 0)
        self.assertEqual(pair, triple)
        self.assertEqual(two_triples, 2 * triple)

    def test_corner_solver_from_boundary(self):
        rng = Random(6813)
        self.assertEqual(solve_corners(SOLVED), ())
        with self.assertRaises(ValueError):
            solve_corners(apply(SOLVED, "F"))
        with self.assertRaises(ValueError):
            solve_corners(replace(SOLVED, eo=(1, 1) + (0,) * 10))
        for cyclic in (False, True):
            for _ in range(6):
                state = random_state(rng)
                edges, expected = solve(state, cyclic=cyclic)
                for word in edges:
                    state = apply(state, word)
                words = solve_corners(state, cyclic=cyclic)
                self.assertEqual(words, expected)
                for word in words:
                    state = replay(state, word)
                    self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
                self.assertEqual(state, SOLVED)
