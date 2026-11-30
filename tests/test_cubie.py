import random
import unittest

from acm.cubie import CORNERS, EDGES, MOVES, SOLVED, apply, apply_move, compose, inverse, random_state


def permutation_parity(permutation):
    unseen = set(range(len(permutation)))
    cycles = 0
    while unseen:
        i = next(iter(unseen))
        while i in unseen:
            unseen.remove(i)
            i = permutation[i]
        cycles += 1
    return (len(permutation) - cycles) % 2


class CubieTests(unittest.TestCase):
    def assert_legal(self, state):
        self.assertEqual(sorted(state.cp), list(range(8)))
        self.assertEqual(sorted(state.ep), list(range(12)))
        self.assertEqual(len(state.co), 8)
        self.assertEqual(len(state.eo), 12)
        self.assertTrue(set(state.co) <= {0, 1, 2})
        self.assertTrue(set(state.eo) <= {0, 1})
        self.assertEqual(sum(state.co) % 3, 0)
        self.assertEqual(sum(state.eo) % 2, 0)
        self.assertEqual(permutation_parity(state.cp), permutation_parity(state.ep))

    def test_face_turns(self):
        self.assertEqual(len({apply_move(SOLVED, m) for m in MOVES}), 18)
        state = random_state(random.Random(17))
        for face in "URFDLB":
            with self.subTest(face=face):
                self.assertEqual(apply(state, [face] * 4), state)
                self.assertEqual(apply(state, [face] * 3), apply_move(state, face + "'"))
                self.assertEqual(apply(state, [face] * 2), apply_move(state, face + "2"))
        for move in MOVES:
            with self.subTest(move=move):
                after = apply_move(state, move)
                self.assert_legal(after)
                self.assertEqual(apply(after, inverse([move])), state)

    def test_sequence_and_composition(self):
        before = random_state(random.Random(999))
        sequence = "U R2 D F' B L2"
        self.assertEqual(inverse(iter(sequence.split())), ("L2", "B'", "F", "D'", "R2", "U'"))
        after = apply(before, sequence)
        self.assertEqual(apply(after, inverse(sequence)), before)
        self.assertEqual(compose(before, apply(SOLVED, sequence)), after)
        self.assertEqual(apply(before, ""), before)
        for move in ("M", "U3", "RU"):
            with self.subTest(move=move), self.assertRaises(ValueError):
                apply_move(before, move)

    def test_alpha_and_beta(self):
        alpha = apply(SOLVED, "U' R U R'")
        self.assertEqual(alpha.ep, (1, 8, 2, 3, 4, 5, 6, 7, 0, 9, 10, 11))
        self.assertEqual(alpha.eo, SOLVED.eo)
        self.assertEqual(alpha.cp, (3, 4, 2, 0, 1, 5, 6, 7))
        beta = apply(SOLVED, "R' D R U R' D' R U'")
        self.assertEqual((beta.ep, beta.eo), (SOLVED.ep, SOLVED.eo))
        self.assertEqual(beta.cp, (5, 1, 2, 0, 4, 3, 6, 7))
        self.assertEqual(beta.co, (2, 0, 0, 0, 0, 1, 0, 0))
        self.assertEqual(EDGES[alpha.ep[EDGES.index("UR")]], "UF")
        self.assertEqual(CORNERS[beta.cp[CORNERS.index("URF")]], "DLF")

    def test_legal_state_sampling(self):
        first = random.Random(217)
        second = random.Random(217)
        parities = set()
        for _ in range(96):
            state = random_state(first)
            self.assertEqual(state, random_state(second))
            self.assert_legal(state)
            parities.add(permutation_parity(state.ep))
        self.assertEqual(parities, {0, 1})


if __name__ == "__main__":
    unittest.main()
