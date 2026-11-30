"""Seeded property regressions. CSV examples are synthetic observations."""

import csv
import io
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from acm.benchmark import verify
from acm.cubie import MOVES, SOLVED, apply, inverse
from acm.frames import FRAMES
from acm.reduce import normalized
from acm.stickers import replay


STUDY = import_module("field-study.study")
STUDY_DIR = Path(STUDY.__file__).parent
WORD_SEED = 55193


def check_words(check):
    """On a failure, delete ranges of moves until no single deletion helps."""
    rng = Random(WORD_SEED)
    for index in range(96):
        word = tuple(rng.choices(MOVES, k=rng.randrange(30)))
        try:
            check(word)
        except Exception as original:
            reduced = word
            width = max(1, len(word) // 2)
            while width:
                start = 0
                while start + width <= len(reduced):
                    candidate = reduced[:start] + reduced[start + width:]
                    try:
                        check(candidate)
                    except type(original):
                        reduced = candidate
                        start = 0
                    else:
                        start += 1
                width //= 2
            raise AssertionError(f"seed={WORD_SEED} example={index} reduced={reduced!r}") from original


def report(rows, *, route=False, alter_csv=None):
    template = "route-responses.csv" if route else "responses.csv"
    with (STUDY_DIR / template).open(encoding="utf-8", newline="") as source:
        fields = next(csv.reader(source))
    with TemporaryDirectory() as directory:
        path = Path(directory) / "synthetic.csv"
        with path.open("w", encoding="utf-8", newline="") as out:
            data = [[row.get(key, "") for key in fields] for row in rows]
            if alter_csv is not None:
                fields, data = alter_csv(fields, data)
            writer = csv.writer(out)
            writer.writerow(fields)
            writer.writerows(data)
        with redirect_stdout(io.StringIO()) as result:
            if route:
                STUDY.summarize_routes(path)
            else:
                STUDY.summarize(path, STUDY.read_cases())
            return result.getvalue()


class RegressionProperties(unittest.TestCase):
    def test_generated_move_sequences_and_regrips(self):
        def check(word):
            source = replay(SOLVED, "B L2 F D'")
            expected = replay(source, word)
            self.assertEqual(apply(source, iter(word)), expected)
            self.assertEqual(replay(expected, inverse(iter(word))), source)
            reduced = normalized(iter(word))
            self.assertEqual(normalized(reduced), reduced)
            self.assertEqual(replay(source, reduced), expected)
            for frame in FRAMES:
                turns = [m.translate(frame.forward) for m in word]
                self.assertEqual(frame.state(expected), replay(frame.state(source), turns))

        check_words(check)

    def test_generated_boundary_violations_and_invalid_tokens(self):
        def check(word):
            state = replay(SOLVED, word)
            edge = [" ".join(inverse(word))]
            turn = MOVES[len(word) % len(MOVES)]
            undo = inverse((turn,))[0]
            verify(state, edge, [f"{turn} {undo}"])
            with self.assertRaises(ValueError):
                verify(state, edge, [turn, undo])
            for token in (turn + "2'", "M", "U3"):
                invalid = word[:1] + (token,) + word[1:]
                for parse in (lambda w: apply(state, w), lambda w: replay(state, w),
                              normalized, inverse):
                    with self.assertRaises(ValueError):
                        parse(iter(invalid))

        check_words(check)

    def test_generated_decision_timeouts_cannot_supply_a_declared_choice(self):
        rng = Random(94347)
        for group in range(1, 5):
            for trial in range(1, 7):
                row = dict(participant_id="sample", mode=rng.choice(("solo", "observer")),
                           group=group, trial=trial, status="decision_timeout", decision_s=60)
                _, rule = STUDY.assignment(group, trial)
                self.assertIn(f"{rule}: 有効開始1件、手順完遂0件、宣言の誤認 0/0", report([row]))
                for bad in ({"choice": "A"}, {"choice": "B"},
                            {"decision_s": rng.randint(0, 59)}):
                    with self.subTest(group=group, trial=trial, bad=bad), self.assertRaises(ValueError):
                        report([{**row, **bad}])

    def test_generated_execution_failures_begin_with_a_declaration(self):
        rng = Random(55681)
        for status in ("execution_error", "execution_timeout"):
            for group in range(1, 5):
                row = dict(participant_id="sample", mode="solo", group=group,
                           trial=rng.randrange(1, 7), choice=rng.choice(("A", "B")),
                           status=status, decision_s=rng.randrange(60), execution_s=30)
                self.assertIn("有効開始1件", report([row]))
                with self.subTest(status=status, group=group), self.assertRaises(ValueError):
                    report([{**row, "choice": ""}])

    def test_generated_finish_times_and_free_route_violations(self):
        rng = Random(58223)
        for group in range(1, 5):
            for trial in (1, 2):
                fixed = (trial == 1) == (group in (1, 3))
                first = rng.randrange(1, 10)
                cross = first + rng.randrange(10, 21)
                end = cross + rng.randrange(10, 21)
                row = dict(participant_id="sample", mode="observer", group=group, trial=trial,
                           case=f"R{trial if group < 3 else 3 - trial}",
                           route="fixed" if fixed else "free", status="ok",
                           first_turn_s=first, cross_s=cross, solved_s=end)
                self.assertIn("クロス完成1件", report([row], route=True))
                for bad in ({"first_turn_s": end + 1}, {"middle_s": cross + 1}):
                    with self.subTest(group=group, trial=trial, bad=bad), self.assertRaises(ValueError):
                        report([{**row, **bad}], route=True)
                if not fixed:
                    with self.subTest(group=group, trial=trial), self.assertRaises(ValueError):
                        report([{**row, "status": "order_error", "solved_s": "", "stop_s": end}],
                               route=True)

    def test_csv_structure_cannot_hide_a_response_value(self):
        choice = dict(participant_id="sample", mode="solo", group=1, trial=1, status="ok", choice="A")
        route = {**choice, "case": "R1", "route": "fixed", "cross_s": 1, "solved_s": 2}
        for row, is_route in ((choice, False), (route, True)):
            with self.subTest(route=is_route), self.assertRaises(ValueError):
                report([row], route=is_route, alter_csv=lambda h, d: (h, [d[0] + ["unlabelled"]]))
        # An older template can omit optional columns when the row matches its header.
        self.assertIn("クロス完成1件", report(
            [route], route=True, alter_csv=lambda h, d: (h[:-2], [d[0][:-2]])))
        for label, change in (("ragged", lambda h, d: (h, [d[0][:-1]])),
                              ("duplicate", lambda h, d: (h + ["case"], [d[0] + ["R1"]]))):
            with self.subTest(label=label), self.assertRaises(ValueError):
                report([route], route=True, alter_csv=change)
