"""Reproduce face-turn examples compared in docs/prior-work.md."""

import unittest
from dataclasses import replace

from acm.catalog import BETA, rotated_words
from acm.cubie import CORNERS, EDGES, SOLVED, apply, inverse
from acm.stickers import replay


def permutation(names, *cycles):
    """Convert cycles written as source → destination into a slot → piece tuple."""
    pieces = list(range(len(names)))
    for cycle in cycles:
        for source, dest in zip(cycle, cycle[1:] + cycle[:1]):
            pieces[names.index(dest)] = names.index(source)
    return tuple(pieces)


def orientation(names, **changes):
    return tuple(changes.get(name, 0) for name in names)


class PublishedAlgorithmTests(unittest.TestCase):
    def check_word(self, word, htm, expected):
        self.assertEqual(len(word), htm)
        for model in (apply, replay):
            with self.subTest(model=model.__name__):
                self.assertEqual(model(SOLVED, word), expected)

    def test_singmaster_three_edges(self):
        word = "R L' U2 L R' F2".split()
        self.check_word(word, 6, replace(SOLVED, ep=permutation(EDGES, ("UF", "UB", "DF"))))

    def test_carr_two_edge_swaps(self):
        word = ("F2", "R2") * 3
        ep = permutation(EDGES, ("UF", "DF"), ("UR", "DR"))
        self.check_word(word, 6, replace(SOLVED, ep=ep))

    def test_singmaster_flips_two_edges_in_place(self):
        word = "B' U2 B2 U B' U' B' U2 F R B R' F'".split()
        self.check_word(word, 13, replace(SOLVED, eo=orientation(EDGES, UR=1, UB=1)))

    def test_mckeeman_twists_two_corners_in_place(self):
        z = ("R'", "D", "R", "F", "D", "F'")
        word = (*z, "U", *inverse(z), "U'")
        self.check_word(word, 14, replace(SOLVED, co=orientation(CORNERS, URF=1, UBR=2)))

    def test_page_44_twelve_turn_corner_twist(self):
        word = ("U2", "B", "R'", "D2", "R", "B'") * 2
        self.check_word(word, 12, replace(SOLVED, co=orientation(CORNERS, URF=2, ULB=1)))

    def test_heise_example_one_is_a_rotation_of_beta(self):
        word = tuple("F' U F D F' U' F D'".split())
        # R → F, F → R, U → D is a 180° proper rotation.
        rename = str.maketrans("URFDLB", "DFRUBL")
        self.assertEqual(tuple(turn.translate(rename) for turn in BETA), word)
        self.assertIn(word, rotated_words(BETA))
        cp = permutation(CORNERS, ("DLF", "UBR", "DFR"))
        co = orientation(CORNERS, UBR=1, DFR=2)
        self.check_word(word, 8, replace(SOLVED, cp=cp, co=co))
