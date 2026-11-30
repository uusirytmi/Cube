import json
import unittest
from dataclasses import asdict
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from acm.benchmark import _case as old_frame_case
from acm.benchmark import verify
from acm.cubie import random_state
from acm.selection_benchmark import METHODS, _paired, benchmark


class SelectionBenchmarkTests(unittest.TestCase):
    def test_paired_case_replays_and_matches_frame_baseline(self):
        with TemporaryDirectory() as temp:
            output = Path(temp)
            summary = benchmark(31, 1, output)
            row = json.loads((output / "cases.jsonl").read_text())
            self.assertEqual(summary, json.loads((output / "summary.json").read_text()))
        case_seed = Random(31).getrandbits(53)
        state = random_state(Random(case_seed))
        self.assertEqual((row["index"], row["case_seed"]), (1, case_seed))
        self.assertEqual(row["state"], {key: list(values) for key, values in asdict(state).items()})
        self.assertEqual(set(row["methods"]), set(METHODS))
        self.assertEqual(summary["diagnostics"], row["diagnostics"])
        self.assertFalse(any(key.endswith("_seconds") for key in row["diagnostics"]))
        self.assertTrue(summary["worker_seconds_sum"])
        self.assertEqual(len(summary["paired_htm"]), 10)
        baseline = old_frame_case(1, case_seed, "frames")
        for key, value in row["methods"]["baseline"].items():
            self.assertEqual(value, baseline[key], key)
        for name, result in row["methods"].items():
            verify(state, result["phase_e"], result["phase_c"])
            phase_lengths = []
            half_turns = 0
            for phase in ("phase_e", "phase_c"):
                moves = " ".join(result[phase]).split()
                phase_lengths.append(len(moves))
                half_turns += sum(move.endswith("2") for move in moves)
            self.assertEqual(phase_lengths, [result["e_htm"], result["c_htm"]])
            self.assertEqual(result["htm"], sum(phase_lengths))
            self.assertEqual(result["qtm"], result["htm"] + half_turns)
            self.assertEqual(summary["methods"][name]["verified"], 1)
        self.assertIsNone(summary["paired_htm"]["lookahead_minus_edge_only"]["ci95_mean_delta_htm"])

    def test_bootstrap_keeps_each_control_and_treatment_together(self):
        controls = [{"htm": n, "e_htm": n, "c_htm": 0} for n in (60, 70, 80, 90)]
        treated = [{"htm": n, "e_htm": n, "c_htm": 0} for n in (57, 67, 77, 87)]
        comparison = _paired(controls, treated)
        self.assertEqual(comparison["mean_delta_htm"], -3)
        self.assertEqual(comparison["ci95_mean_delta_htm"], [-3, -3])
        self.assertEqual((comparison["shorter"], comparison["tied"], comparison["longer"]), (4, 0, 0))
