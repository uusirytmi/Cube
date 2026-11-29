import random
import unittest

from acm.cubie import CORNERS, EDGES, MOVES, SOLVED, apply, random_state
from acm.stickers import replay


def sticker_action(names, permutation, orientation):
    """Read the destination and new face of each original solved sticker."""
    result = {}
    for dest, (piece, twist) in enumerate(zip(permutation, orientation)):
        if dest == piece and twist == 0:
            continue
        source = names[piece]
        target = names[dest]
        result[source] = (
            target,
            {face: target[(i + twist) % len(target)] for i, face in enumerate(source)},
        )
    return result


class StickerTests(unittest.TestCase):
    def test_all_moves_from_solved_and_random_states(self):
        rng = random.Random(392)
        for state in (SOLVED, *(random_state(rng) for _ in range(8))):
            self.assertEqual(replay(state, ()), state)
            for token in MOVES:
                with self.subTest(token=token):
                    self.assertEqual(replay(state, [token]), apply(state, [token]))
                    face = token[0]
                    self.assertEqual(replay(state, [face] * 4), state)
                    self.assertEqual(replay(state, [face, face + "'"]), state)
                    self.assertEqual(replay(state, [face + "2"] * 2), state)

    def test_random_words(self):
        rng = random.Random(733)
        for _ in range(40):
            state = random_state(rng)
            word = [rng.choice(MOVES) for _ in range(70)]
            self.assertEqual(replay(state, iter(word)), apply(state, word))

    def test_documented_alpha(self):
        state = replay(SOLVED, "U' R U R'")
        self.assertEqual(sticker_action(EDGES, state.ep, state.eo), {
            "UF": ("UR", {"U": "U", "F": "R"}),
            "UR": ("FR", {"U": "F", "R": "R"}),
            "FR": ("UF", {"F": "U", "R": "F"}),
        })
        corners = sticker_action(CORNERS, state.cp, state.co)
        self.assertEqual({src: dest for src, (dest, _) in corners.items()}, {
            "UFL": "DFR", "DFR": "UFL", "UBR": "URF", "URF": "UBR",
        })
        self.assertTrue(any(state.co))

    def test_documented_beta(self):
        state = replay(SOLVED, "R' D R U R' D' R U'")
        self.assertEqual(sticker_action(CORNERS, state.cp, state.co), {
            "DLF": ("URF", {"D": "F", "L": "U", "F": "R"}),
            "URF": ("UBR", {"U": "U", "R": "B", "F": "R"}),
            "UBR": ("DLF", {"U": "L", "B": "F", "R": "D"}),
        })
        self.assertEqual(sticker_action(EDGES, state.ep, state.eo), {})


if __name__ == "__main__":
    unittest.main()
