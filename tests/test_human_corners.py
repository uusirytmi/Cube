"""Check the printed sticker guide in every grip against both cube models."""

import unittest
from dataclasses import replace
from itertools import permutations, product
from pathlib import Path

from acm.catalog import BETA, catalog, rotated_words
from acm.cubie import CORNERS, SOLVED, State, apply, inverse
from acm.stickers import replay
from tests.test_corner_setups import CASES


SHAPES = (("UFL", "URF", "UBR"), ("DLF", "URF", "UBR"), ("DFR", "UFL", "UBR"))
GUIDE = Path(__file__).resolve().parents[1] / "docs" / "corner-setups.md"
SLOT_INDEX = {frozenset(name): i for i, name in enumerate(CORNERS)}


def printed_rows():
    rows = {}
    for line in GUIDE.read_text(encoding="utf-8").splitlines():
        fields = [field.strip() for field in line.strip("|").split("|")]
        if len(fields) == 5 and fields[0] in ("0", "1", "2"):
            key = (int(fields[0]), int(fields[1]))
            if key in rows:
                raise ValueError(f"duplicate corner-guide row {key}")
            rows[key] = [cell.strip("`").split() for cell in fields[2:]]
    return rows


def expected_cycle(marks):
    """Mark in each source slot moves to the next marked slot and face."""
    cp, co = list(SOLVED.cp), list(SOLVED.co)
    for (source_name, source_face), (dest_name, dest_face) in zip(marks, marks[1:] + marks[:1]):
        src, dst = SLOT_INDEX[frozenset(source_name)], SLOT_INDEX[frozenset(dest_name)]
        cp[dst] = src
        co[dst] = (CORNERS[dst].index(dest_face) - CORNERS[src].index(source_face)) % 3
    return State(tuple(cp), tuple(co), SOLVED.ep, SOLVED.eo)


def printed_word(cell):
    setup, symbol = tuple(cell[:-1]), cell[-1]
    if symbol not in ("β", "β⁻¹"):
        raise ValueError(f"unknown core {symbol}")
    core = BETA if symbol == "β" else inverse(BETA)
    return setup + core + inverse(setup)


class HumanCornerTests(unittest.TestCase):
    def test_printed_plans_cover_every_oriented_cycle(self):
        rows = printed_rows()
        self.assertEqual(set(rows), {(b, c) for b in range(3) for c in range(3)})
        seen = set()
        frames = tuple(rotated_words(tuple("URFDLB")))
        for (b, c), cells in rows.items():
            for slots, cell in zip(SHAPES, cells, strict=True):
                self.assertLessEqual(len(cell[:-1]), 4)
                word = printed_word(cell)
                for frame in frames:
                    rename = str.maketrans("URFDLB", "".join(frame))
                    marks = [(slot.translate(rename), slot[i].translate(rename))
                             for slot, i in zip(slots, (0, b, c))]
                    forward = tuple(token.translate(rename) for token in word)
                    for sequence, ordered in ((forward, marks), (inverse(forward), marks[::-1])):
                        goal = expected_cycle(ordered)
                        self.assertEqual(apply(SOLVED, sequence), goal, sequence)
                        self.assertEqual(replay(SOLVED, sequence), goal, sequence)
                        seen.add((goal.cp, goal.co))
        self.assertEqual(len(seen), 1008)
        self.assertEqual(seen, set(catalog("C")))

    def test_paper_placement_step_progresses_for_every_even_permutation(self):
        actions = {}
        for frame in rotated_words(tuple("URFDLB")):
            rename = str.maketrans("URFDLB", "".join(frame))
            for setup, slots, *_ in CASES:
                ids = [SLOT_INDEX[frozenset(s.translate(rename))] for s in slots]
                for core in (BETA, inverse(BETA)):
                    word = setup + core + inverse(setup)
                    effect = replay(SOLVED, (token.translate(rename) for token in word))
                    for source in ids:
                        target = effect.cp.index(source)
                        helper = next(i for i in ids if i not in (source, target))
                        actions[source, target, helper] = effect.cp
        checked = 0
        for cp in permutations(range(8)):
            if sum(x > y for i, x in enumerate(cp) for y in cp[i + 1:]) % 2:
                continue
            wrong = [i for i, piece in enumerate(cp) if piece != i]
            if wrong:
                source = wrong[0]
                target = cp[source]
                helper = next(i for i in wrong if i not in (source, target))
                after = tuple(cp[i] for i in actions[source, target, helper])
                self.assertEqual(after[target], target)
                self.assertTrue(all(after[i] == i for i in range(8) if i not in wrong))
            checked += 1
        self.assertEqual(checked, 20160)

    def test_paper_twist_repair_for_all_2187_residuals(self):
        rows = printed_rows()
        grips = {}
        for frame in rotated_words(tuple("URFDLB")):
            rename = str.maketrans("URFDLB", "".join(frame))
            for shape, slots in enumerate(SHAPES):
                ids = [SLOT_INDEX[frozenset(s.translate(rename))] for s in slots]
                grips.setdefault(frozenset(ids), (ids, shape, rename))
        self.assertEqual(len(grips), 56)

        for prefix in product(range(3), repeat=7):
            co = prefix + (-sum(prefix) % 3,)
            state = replace(SOLVED, co=co)
            while any(state.co):
                plus = [i for i, twist in enumerate(state.co) if twist == 2]
                minus = [i for i, twist in enumerate(state.co) if twist == 1]
                if plus and minus:
                    needs = {plus[0]: 1, minus[0]: -1}
                    helper = next(i for i in range(8) if i not in needs)
                    needs[helper] = 0
                else:
                    chosen = (plus or minus)[:3]
                    self.assertEqual(len(chosen), 3)
                    needs = dict.fromkeys(chosen, 1 if plus else -1)
                (a, b, _), shape, rename = grips[frozenset(needs)]
                first = inverse(printed_word(rows[0, 0][shape]))
                second = printed_word(rows[needs[b] % 3, -needs[a] % 3][shape])
                expected = tuple((v + needs.get(i, 0)) % 3 for i, v in enumerate(state.co))
                for macro in (first, second):
                    state = replay(state, (token.translate(rename) for token in macro))
                    self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
                self.assertEqual(state, replace(SOLVED, co=expected), co)
            self.assertEqual(state, SOLVED)

    def test_physical_example(self):
        scramble = "U' L2 U R' D R U' R' D' R L2 U"
        solution = "U' L2 R' D R U R' D' R U' L2 U"
        for model in (apply, replay):
            state = model(SOLVED, scramble)
            self.assertEqual((state.ep, state.eo), (SOLVED.ep, SOLVED.eo))
            target = expected_cycle([("UFL", "U"), ("URF", "U"), ("UBR", "B")])
            self.assertEqual(model(SOLVED, solution), target)
            self.assertEqual(model(state, solution), SOLVED)
