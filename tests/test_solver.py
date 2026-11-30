import unittest
from dataclasses import replace
from itertools import combinations
from random import Random

from acm.cubie import SOLVED, apply, random_state
from acm.solver import _operations, solve
from acm.stickers import replay


class SolverTests(unittest.TestCase):
    def assert_replays(self, state):
        edges, corners = solve(state)
        for word in edges:
            state = apply(state, word)
        self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
        for word in corners:
            state = apply(state, word)
            self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
        self.assertEqual(state, SOLVED)
        return edges, corners

    def test_solved_and_odd_parity(self):
        self.assertEqual(solve(SOLVED), ((), ()))
        edges, _ = self.assert_replays(apply(SOLVED, "F"))
        self.assertEqual(len(edges[0]), 1)
        self.assertNotIn("2", edges[0][0])

    def test_two_disjoint_transpositions(self):
        state = replace(SOLVED, cp=(1, 0, 3, 2, 4, 5, 6, 7),
                        ep=(1, 0, 3, 2, 4, 5, 6, 7, 8, 9, 10, 11))
        self.assert_replays(state)

    def test_orientation_only(self):
        state = replace(SOLVED, eo=(1,) * 12, co=(1, 1, 1, 1, 1, 2, 2, 0))
        self.assert_replays(state)
        for value in (1, 2):
            self.assert_replays(replace(SOLVED, co=(value,) * 3 + (0,) * 5))

    def test_all_orientation_witnesses(self):
        for phase, n in (("E", 12), ("C", 8)):
            expected = set()
            for a, b in combinations(range(n), 2):
                if phase == "E":
                    expected.add(((a, 1), (b, 1)))
                else:
                    expected.update([((a, 1), (b, 2)), ((a, 2), (b, 1))])
            if phase == "C":
                for slots in combinations(range(n), 3):
                    for value in (1, 2):
                        expected.add(tuple((i, value) for i in slots))
            _, repairs = _operations(phase)
            self.assertEqual(set(repairs), expected)
            for changes, (length, words) in repairs.items():
                first, second = words
                self.assertEqual(length, len(first) + len(second))
                result = apply(SOLVED, first + second)
                effect = [0] * n
                for i, value in changes:
                    effect[i] = value
                if phase == "E":
                    self.assertEqual((result.ep, result.eo), (SOLVED.ep, tuple(effect)))
                else:
                    self.assertEqual(result, replace(SOLVED, co=tuple(effect)))

    def test_uniform_states(self):
        rng = Random(9821)
        for i in range(24):
            with self.subTest(i=i):
                self.assert_replays(random_state(rng))

    def test_cyclic_catalog_in_both_models(self):
        rng = Random(17)
        states = [random_state(rng) for _ in range(12)]
        states.append(replace(SOLVED, eo=(1,) * 12, co=(0, 0, 0, 1, 1, 1, 1, 2)))
        for initial in states:
            state = initial
            geometric = initial
            for phase_index, words in enumerate(solve(initial, cyclic=True)):
                for word in words:
                    state = apply(state, word)
                    geometric = replay(geometric, word)
                    self.assertEqual(state, geometric)
                    if phase_index == 1:
                        self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
                self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
            self.assertEqual(state, SOLVED)
