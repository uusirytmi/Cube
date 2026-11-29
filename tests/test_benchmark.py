import json
import unittest
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from acm.benchmark import benchmark, verify
from acm.cubie import SOLVED, State, random_state


class BenchmarkTests(unittest.TestCase):
    def test_saved_cases_reproduce_the_scramble_and_solution(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            summary = benchmark(seed=31, count=3, output=output)
            rows = [json.loads(line) for line in (output / "cases.jsonl").read_text().splitlines()]
            self.assertEqual(summary, json.loads((output / "summary.json").read_text()))
            self.assertEqual((summary["verified"], len(rows)), (3, 3))
            for row in rows:
                state = random_state(Random(row["case_seed"]))
                self.assertEqual(State(**{k: tuple(v) for k, v in row["state"].items()}), state)
                verify(state, row["phase_e"], row["phase_c"])
                moves = " ".join(row["phase_e"] + row["phase_c"]).split()
                self.assertEqual(row["htm"], len(moves))
                self.assertEqual(row["qtm"], len(moves) + sum(t.endswith("2") for t in moves))

    def test_rejects_broken_cross_even_when_the_final_state_is_solved(self):
        with self.assertRaises(ValueError):
            verify(SOLVED, ["R"], ["R'"])
        with self.assertRaises(ValueError):
            verify(SOLVED, [], ["R", "R'"])
