import itertools
import unittest

from acm.catalog import catalog
from acm.cubie import SOLVED, apply
from acm.stickers import replay


def expected_cycles(slots, modulus):
    """Enumerate both cycles on each triple and every zero-sum orientation."""
    for a, b, c in itertools.combinations(range(slots), 3):
        for second, third in ((b, c), (c, b)):
            perm = list(range(slots))
            perm[a], perm[second], perm[third] = second, third, a
            for x, y in itertools.product(range(modulus), repeat=2):
                ori = [0] * slots
                ori[a], ori[b], ori[c] = x, y, (-x - y) % modulus
                yield tuple(perm), tuple(ori)


class CatalogTests(unittest.TestCase):
    def test_shifted_cores_save_setup_turns(self):
        for phase, shifted in (("E", "R U R' U'"), ("C", "D R U R' D' R U' R'")):
            state = replay(SOLVED, shifted)
            effect = (state.ep, state.eo) if phase == "E" else (state.cp, state.co)
            base_length = len(catalog(phase)[effect])
            shifted_length = len(catalog(phase, True)[effect])
            self.assertEqual(shifted_length, len(shifted.split()))
            self.assertEqual(base_length, shifted_length + 2)

    def test_complete_oriented_cycles_and_words(self):
        dimensions = (("E", 12, 2), ("C", 8, 3))
        for (phase, slots, radix), cyclic in itertools.product(dimensions, (False, True)):
            with self.subTest(phase=phase, cyclic=cyclic):
                words = catalog(phase, cyclic)
                self.assertEqual(set(words), set(expected_cycles(slots, radix)))
                for effect, word in words.items():
                    actual = apply(SOLVED, word)
                    self.assertEqual(replay(SOLVED, word), actual, word)
                    if phase == "C":
                        self.assertEqual((actual.cp, actual.co), effect, word)
                        self.assertEqual(actual.ep, SOLVED.ep, word)
                        self.assertEqual(actual.eo, SOLVED.eo, word)
                    else:
                        self.assertEqual((actual.ep, actual.eo), effect, word)
