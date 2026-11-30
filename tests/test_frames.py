import unittest
from random import Random

from acm.cubie import MOVES, SOLVED, apply, apply_move, random_state
from acm.frames import FRAMES, solve_frames
from acm.reduce import normalized
from acm.solver import solve
from acm.stickers import replay


class FrameTests(unittest.TestCase):
    def test_all_24_rotations_agree_with_turns(self):
        self.assertEqual(len(FRAMES), 24)
        self.assertEqual(len({"URFDLB".translate(f.forward) for f in FRAMES}), 24)
        rng = Random(20261128)
        for state in [SOLVED] + [random_state(rng) for _ in range(4)]:
            self.assertEqual(FRAMES[0].state(state), state)
            for frame in FRAMES:
                self.assertEqual(frame.state(SOLVED), SOLVED)
                for token in MOVES:
                    rotated = token.translate(frame.forward)
                    self.assertEqual(rotated.translate(frame.backward), token)
                    self.assertEqual(frame.state(apply_move(state, token)),
                                     apply_move(frame.state(state), rotated))

    def test_best_length_and_all_boundaries(self):
        def length(phases):
            return sum(len(normalized(word)) for phase in phases for word in phase)

        rng = Random(20261128)
        for _ in range(4):
            state = random_state(rng)
            phases = solve_frames(state)
            expected = min(length(solve(f.state(state), cyclic=True)) for f in FRAMES)
            self.assertEqual(length(phases), expected)
            physical = state
            for index, words in enumerate(phases):
                for word in words:
                    state = apply(state, word)
                    physical = replay(physical, normalized(word))
                    self.assertEqual(physical, state)
                    if index == 1:
                        self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
                self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
            self.assertEqual(state, SOLVED)
        self.assertEqual(solve_frames(SOLVED), ((), ()))
