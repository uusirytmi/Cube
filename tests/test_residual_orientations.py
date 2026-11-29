import unittest
from dataclasses import replace
from itertools import chain, product

from acm.cubie import SOLVED
from acm.solver import solve
from acm.stickers import replay


class ResidualOrientationTests(unittest.TestCase):
    def test_all_legal_edge_and_corner_orientations(self):
        for field, slots, modulus in (("eo", 12, 2), ("co", 8, 3)):
            for prefix in product(range(modulus), repeat=slots - 1):
                # Each prefix has exactly one legal final orientation.
                orientations = prefix + (-sum(prefix) % modulus,)
                initial = replace(SOLVED, **{field: orientations})
                for cyclic in (False, True):
                    with self.subTest(field=field, orientations=orientations, cyclic=cyclic):
                        edges, corners = solve(initial, cyclic=cyclic)
                        boundary = replay(initial, chain.from_iterable(edges))
                        self.assertEqual((boundary.ep, boundary.eo), (SOLVED.ep, SOLVED.eo))
                        self.assertEqual(replay(boundary, chain.from_iterable(corners)), SOLVED)
