import json
import unittest
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from acm.benchmark import verify
from acm.cubie import SOLVED, apply, inverse, random_state
from acm.route_benchmark import METHODS, benchmark, edge_trace, fixed_boundaries


class RouteBenchmarkTests(unittest.TestCase):
    def test_first_completion_then_preservation_at_all_macro_exits(self):
        macros = ["D'", "U' R U R'", "U"]
        start = apply(SOLVED, inverse(" ".join(macros)))
        self.assertEqual(fixed_boundaries(edge_trace(start, macros)), {"d": 1, "d_middle": 2, "all_edges": 3})
        with self.assertRaisesRegex(ValueError, "fixed d completed at 0, broken at macro 1"):
            fixed_boundaries(edge_trace(SOLVED, ["D", "D'"]))
        with self.assertRaisesRegex(ValueError, "fixed d_middle completed at 0, broken at macro 1"):
            fixed_boundaries(edge_trace(SOLVED, ["U' R U R'", "R U' R' U"]))

    def test_middle_alone_does_not_trigger_a_lock(self):
        start = apply(SOLVED, "D")
        macros = ["U' R U R'", "R U' R' U", "D'"]
        self.assertEqual(fixed_boundaries(edge_trace(start, macros)), {"d": 3, "d_middle": 3, "all_edges": 3})

    def test_matching_edge_routes_can_have_different_corner_effects(self):
        alpha, beta = "U' R U R'", "R' D R U R' D' R U'"
        self.assertNotEqual(apply(SOLVED, alpha), apply(SOLVED, alpha + " " + beta))
        self.assertEqual(edge_trace(SOLVED, [alpha]), edge_trace(SOLVED, [alpha + " " + beta]))

    def test_paired_cases_use_shared_states_and_replay_saved_projections(self):
        with TemporaryDirectory() as temp:
            output = Path(temp)
            summary = benchmark(20261128, 1, output)
            row = json.loads((output / "cases.jsonl").read_text())
            self.assertEqual(summary, json.loads((output / "summary.json").read_text()))
        case_seed = Random(20261128).getrandbits(53)
        self.assertEqual((row["index"], row["case_seed"]), (1, case_seed))
        state = random_state(Random(case_seed))
        self.assertEqual(row["state"]["ep"], list(state.ep))
        self.assertEqual(set(row["methods"]), set(METHODS))
        for name, result in row["methods"].items():
            verify(state, result["phase_e"], result["phase_c"])
            self.assertEqual(result["htm"], len(" ".join(result["phase_e"] + result["phase_c"]).split()))
            self.assertEqual(summary["methods"][name]["verified"], 1)
        fixed = edge_trace(state, row["methods"]["fixed"]["phase_e"])
        dynamic = edge_trace(state, row["methods"]["dynamic"]["phase_e"])
        self.assertEqual(row["fixed_boundaries"], fixed_boundaries(fixed))
        self.assertEqual(row["fixed_dynamic_edges_differ"], fixed != dynamic)
        self.assertEqual(summary["diagnostics"], row["diagnostics"])
        self.assertFalse(any(key.endswith("_seconds") for key in row["diagnostics"]))
        self.assertIn("dynamic_minus_fixed", summary["paired_htm"])
