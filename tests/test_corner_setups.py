"""Replay the three human-facing beta setups in all 24 proper cube orientations."""

from itertools import combinations
import unittest

from acm.cubie import CORNERS, SOLVED, apply, inverse


BETA = tuple("R' D R U R' D' R U'".split())
# Each cycle lists source slots in order. Sticker destinations refer to each
# source slot's original U/D sticker, in the same order as the cycle.
CASES = (
    (("L",), ("UFL", "URF", "UBR"), "RUL", (1, 1, 2), 24),
    ((), ("DLF", "URF", "UBR"), "FUL", (1, 2, 3), 24),
    (("F",), ("DFR", "UFL", "UBR"), "LBD", (2, 2, 2), 8),
)


def frames():
    """Rotate all six face labels about the right and the up axis."""
    faces = "UDFBRL"
    rotations = [str.maketrans(faces, labels) for labels in ("BFUDRL", "UDRLBF")]
    seen = {faces}
    pending = [faces]
    while pending:
        labels = pending.pop()
        yield str.maketrans(faces, labels)
        for rotation in rotations:
            next_labels = labels.translate(rotation)
            if next_labels not in seen:
                seen.add(next_labels)
                pending.append(next_labels)


def shape(slots):
    """Pair distances in cube edges are 1, 2, or 3."""
    return tuple(sorted(3 - len(set(a) & set(b)) for a, b in combinations(slots, 2)))


class TestCornerSetups(unittest.TestCase):
    def test_sticker_destinations(self):
        for setup, cycle, destinations, _, _ in CASES:
            state = apply(SOLVED, setup + BETA + inverse(setup))
            for source, face in zip(cycle, destinations):
                slot = state.cp.index(CORNERS.index(source))
                self.assertEqual(CORNERS[slot][state.co[slot]], face)

    def test_both_directions_on_every_triple(self):
        orientations = list(frames())
        self.assertEqual(len(orientations), 24)
        index_by_faces = {frozenset(name): i for i, name in enumerate(CORNERS)}
        triples = {frozenset(slots) for slots in combinations(CORNERS, 3)}
        for setup, cycle, _, distances, count in CASES:
            covered = set()
            for frame in orientations:
                slots = [index_by_faces[frozenset(s.translate(frame))] for s in cycle]
                covered.add(frozenset(CORNERS[i] for i in slots))
                for kernel, direction in ((BETA, 1), (inverse(BETA), -1)):
                    word = setup + kernel + inverse(setup)
                    state = apply(SOLVED, (move.translate(frame) for move in word))
                    for i, source in enumerate(slots):
                        self.assertEqual(state.cp[slots[(i + direction) % 3]], source)
                    for i in range(8):
                        if i not in slots:
                            self.assertEqual((state.cp[i], state.co[i]), (i, 0))
                    self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
            self.assertEqual(covered, {t for t in triples if shape(t) == distances})
            self.assertEqual(len(covered), count)
