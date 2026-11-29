import unittest
from itertools import product

from acm.catalog import catalog
from acm.cubie import MOVES, SOLVED, apply
from acm.reduce import normalized


class ReduceTests(unittest.TestCase):
    def test_face_turn_powers(self):
        examples = {"": (), "B B": ("B2",), "R' R'": ("R2",), "D2 D2": (),
                    "F F'": (), "R2 R'": ("R",), "L' L' L'": ("L",)}
        for word, expected in examples.items():
            self.assertEqual(normalized(word), expected)

    def test_only_parallel_faces_commute(self):
        self.assertEqual(normalized("D U D'"), ("U",))
        self.assertEqual(normalized("D' U2"), ("U2", "D'"))
        self.assertEqual(normalized("R F F' L R'"), ("L",))
        self.assertEqual(normalized("R U R'"), ("R", "U", "R'"))

    def test_per_macro_boundaries(self):
        phases = ((("R", "R"), ("R2",)), (("R",), ("R'", "R2")))
        preserved = tuple(tuple(normalized(macro) for macro in phase) for phase in phases)
        self.assertEqual(preserved, ((("R2",), ("R2",)), (("R",), ("R",))))

    def test_equivalence(self):
        for word in product(MOVES, repeat=2):
            self.assertEqual(apply(SOLVED, normalized(word)), apply(SOLVED, word))
        for phase in ("E", "C"):
            for word in catalog(phase).values():
                result = normalized(word)
                self.assertLessEqual(len(result), len(word))
                self.assertEqual(normalized(result), result)
                self.assertEqual(apply(SOLVED, result), apply(SOLVED, word))

    def test_invalid_token(self):
        with self.assertRaises(ValueError):
            normalized("R3")
