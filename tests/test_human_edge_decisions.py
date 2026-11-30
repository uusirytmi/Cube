"""Replay the printed lookup table and its piece-selection instructions."""

from dataclasses import replace
from itertools import combinations
from pathlib import Path
from random import Random
import unittest

from acm.catalog import ALPHA, rotated_words
from acm.cubie import EDGES, SOLVED, apply, inverse, random_state
from acm.stickers import replay


DOC = Path(__file__).resolve().parents[1] / "docs" / "edge-decisions.md"
MASKS = ("000", "011", "101", "110")


def read_table():
    for line in DOC.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| UF ") or "`" not in line:
            continue
        names, *cells, count = [cell.strip() for cell in line.strip("|").split("|")]
        setups = [tuple(cell.strip("`").replace("—", "").split()) for cell in cells]
        yield tuple(EDGES.index(slot) for slot in names.split()), setups, int(count)


def cycle_effect(slots, bits):
    ep, eo = list(SOLVED.ep), list(SOLVED.eo)
    for source, target, bit in zip(slots, slots[1:] + slots[:1], bits, strict=True):
        ep[target], eo[target] = source, int(bit)
    return tuple(ep), tuple(eo)


def orbit_cycles(ep):
    """Follow current slot → home slot of the piece."""
    cycles, seen = [], set()
    for start in range(12):
        positions = []
        i = start
        while i not in seen:
            positions.append(i)
            seen.add(i)
            i = ep[i]
        if len(positions) > 1:
            cycles.append(positions)
    return cycles


class TestHumanEdgeDecisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(read_table())
        cls.words = {}
        for _, setups, _ in cls.rows:
            for setup in setups:
                for core in (ALPHA, inverse(ALPHA)):
                    for word in rotated_words(setup + core + inverse(setup)):
                        state = replay(SOLVED, word)
                        cls.words[state.ep, state.eo] = word

    def test_cells_and_all_edge_actions(self):
        self.assertEqual(len(self.rows), 13)
        self.assertEqual(len(self.words), 1760)
        supports = set()
        for slots, setups, count in self.rows:
            for bits, setup in zip(MASKS, setups, strict=True):
                self.assertLessEqual(len(setup), 4)
                word = setup + ALPHA + inverse(setup)
                ep, eo = cycle_effect(slots, bits)
                state = apply(SOLVED, word)
                self.assertEqual((state.ep, state.eo), (ep, eo))
                self.assertEqual(replay(SOLVED, word), state)
                self.assertEqual(replay(state, inverse(word)), SOLVED)
            group = set()
            for word in rotated_words(setups[0] + ALPHA + inverse(setups[0])):
                state = apply(SOLVED, word)
                group.add(frozenset(i for i, piece in enumerate(state.ep) if i != piece))
            self.assertEqual(len(group), count)
            self.assertTrue(supports.isdisjoint(group))
            supports.update(group)
        self.assertEqual(len(supports), 220)

    def test_two_edge_flips(self):
        fixed = set()
        for slots, setups, _ in self.rows:
            forward = setups[0] + ALPHA + inverse(setups[0])
            for bits, setup in zip(MASKS[1:], setups[1:], strict=True):
                back = setup + inverse(ALPHA) + inverse(setup)
                pair = {slot for slot, bit in zip(slots, bits) if bit == "1"}
                state = replay(SOLVED, forward + back)
                self.assertEqual({i for i, flip in enumerate(state.eo) if flip}, pair)
                for word in rotated_words(forward + back):
                    state = replay(SOLVED, word)
                    self.assertEqual(state.ep, SOLVED.ep)
                    flips = frozenset(i for i, flip in enumerate(state.eo) if flip)
                    self.assertEqual(len(flips), 2)
                    fixed.add(flips)
        self.assertEqual(fixed, {frozenset(pair) for pair in combinations(range(12), 2)})

    def test_practice_case_sticker_colors(self):
        setup = ("B'", "R2")
        word = setup + ALPHA + inverse(setup)
        scrambled = replay(SOLVED, inverse(word))
        for slot, colors in (("UF", "DR"), ("DR", "BU"), ("UB", "FU")):
            i = EDGES.index(slot)
            faces = EDGES[scrambled.ep[i]]
            self.assertEqual(faces[::-1] if scrambled.eo[i] else faces, colors)
        self.assertEqual(replay(scrambled, word), SOLVED)

    def test_manual_piece_selection(self):
        rng = Random(523)
        for _ in range(100):
            state = random_state(rng)
            if sum(len(c) % 2 == 0 for c in orbit_cycles(state.ep)) % 2:
                state = replay(state, "U")
            while cycles := orbit_cycles(state.ep):
                slots = next((c[:3] for c in cycles if len(c) >= 3), None)
                if slots is None:
                    slots = [*cycles[0], cycles[1][0]]
                a, b, c = slots
                first = state.eo[a]
                second = state.eo[b] if state.ep[b] == c else 0
                word = self.words[cycle_effect(slots, (first, second, first ^ second))]
                before = sum(state.ep[i] == i for i in range(12))
                state = replay(state, word)
                self.assertGreater(sum(state.ep[i] == i for i in range(12)), before)
            flipped = [i for i, bit in enumerate(state.eo) if bit]
            for a, b in zip(flipped[::2], flipped[1::2], strict=True):
                helper = next(i for i in range(12) if i not in (a, b))
                slots = (a, b, helper)
                forward = self.words[cycle_effect(slots, "000")]
                back = inverse(self.words[cycle_effect(slots, "110")])
                state = replay(state, forward + back)
            self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))

    def test_white_middle_yellow_group_locks(self):
        # Index the two printed cells as a pair in the *same* grip, retaining
        # the midway state so a broken group lock cannot hide in a net effect.
        flip_words = {}
        for _, setups, _ in self.rows:
            forward = setups[0] + ALPHA + inverse(setups[0])
            for setup in setups[1:]:
                backward = setup + inverse(ALPHA) + inverse(setup)
                for first, second in zip(rotated_words(forward), rotated_words(backward), strict=True):
                    halfway = replay(SOLVED, first)
                    end = replay(halfway, second)
                    pair = frozenset(i for i, flip in enumerate(end.eo) if flip)
                    helper, = (i for i, piece in enumerate(halfway.ep)
                               if i != piece and i not in pair)
                    flip_words[pair, helper] = first, second
        self.assertEqual(len(flip_words), 66 * 10)

        groups = [tuple(map(EDGES.index, names.split()))
                  for names in ("DR DF DL DB", "FR FL BL BR", "UR UF UL UB")]
        fixtures = [SOLVED]
        for pair_names in ("DR UR", "FR UF", "DR DF FR FL UR UF"):
            eo = tuple(int(name in pair_names.split()) for name in EDGES)
            fixtures.append(replace(SOLVED, eo=eo))
        rng = Random(892)
        fixtures.extend(random_state(rng) for _ in range(100))

        def check_locks(state, locked):
            for i in locked:
                self.assertEqual((state.ep[i], state.eo[i]), (i, 0))

        def execute(state, word, locked):
            next_state = replay(state, word)
            self.assertEqual(next_state, apply(state, word))
            check_locks(next_state, locked)
            return next_state

        for index, state in enumerate(fixtures):
            with self.subTest(case=index):
                locked = []
                if sum(len(c) % 2 == 0 for c in orbit_cycles(state.ep)) % 2:
                    state = execute(state, ("U",), locked)
                for group in groups:
                    available = [i for i in range(12) if i not in locked]
                    while (y := next((i for i in group if state.ep[i] != i), None)) is not None:
                        x = state.ep.index(y)
                        z = next(i for i in available if i not in (x, y) and state.ep[i] != i)
                        bits = (state.eo[x], 0, state.eo[x])
                        word = self.words[cycle_effect((x, y, z), bits)]
                        before = sum(state.ep[i] == i for i in group)
                        state = execute(state, word, locked)
                        self.assertEqual((state.ep[y], state.eo[y]), (y, 0))
                        self.assertGreater(sum(state.ep[i] == i for i in group), before)
                    while (a := next((i for i in group if state.eo[i]), None)) is not None:
                        b = next(i for i in (*group, *available) if i != a and state.eo[i])
                        helper = next(i for i in available if i not in (a, b))
                        pair = frozenset((a, b))
                        before = state
                        for word in flip_words[pair, helper]:
                            state = execute(state, word, locked)
                        self.assertEqual(state.ep, before.ep)
                        expected = tuple(bit ^ (i in pair) for i, bit in enumerate(before.eo))
                        self.assertEqual(state.eo, expected)
                    locked.extend(group)
                    check_locks(state, locked)
                self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
