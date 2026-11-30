"""Conformance at the same Python entry point used by researchers."""
import json
import os
from dataclasses import replace
from random import Random
import unittest
from pathlib import Path

from acm.cubie import MOVES, SOLVED, State, apply, inverse
from acm.reduce import normalized


class NativeContract(unittest.TestCase):
    def test_recorded_routes_including_diagnostic_counts(self):
        from acm.native import compare_native
        path = Path(__file__).resolve().parents[1] / 'results/routes/development/cases.jsonl'
        with path.open() as rows:
            for line in (next(rows) for _ in range(3)):
                row = json.loads(line)
                state = State(**{k: tuple(v) for k, v in row['state'].items()})
                counts = {}
                solutions = compare_native(state, "routes", counts)
                for name, (edges, corners) in solutions.items():
                    for phase, label in ((edges, 'phase_e'), (corners, 'phase_c')):
                        self.assertEqual([' '.join(normalized(w)) for w in phase], row['methods'][name][label])
                self.assertEqual({k:v for k,v in counts.items() if not k.endswith('_seconds')}, row['diagnostics'])

    def test_invalid_orientations_rejected_before_the_first_move(self):
        from acm.benchmark import verify
        from acm.native import request
        rng = Random(55194)
        for _ in range(16):
            scramble = rng.choices(MOVES, k=rng.randrange(1, 20))
            state = apply(SOLVED, scramble)
            undo = [" ".join(inverse(scramble))]
            verify(state, undo, [])
            for attr, modulus in (("co", 3), ("eo", 2)):
                for slot in range(len(getattr(state, attr))):
                    values = list(getattr(state, attr))
                    values[slot] += modulus * rng.choice((-2, -1, 1, 2))
                    malformed = replace(state, **{attr: tuple(values)})
                    with self.assertRaises(ValueError):
                        verify(malformed, undo, [])
                    with self.assertRaises(ValueError):
                        request(malformed, "routes")

    def test_transient_threads_do_not_accumulate_workers(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        from acm import native
        # Count additional worker launches across pools of varied sizes.
        self.assertEqual(native.request(SOLVED, "score"), 0)
        with patch.object(native.subprocess, "Popen", wraps=native.subprocess.Popen) as spawn:
            for count in (1, 3, 2, 5):
                with ThreadPoolExecutor(max_workers=count) as pool:
                    self.assertEqual(list(pool.map(lambda _: native.request(SOLVED, "score"), range(count))), [0]*count)
            spawn.assert_not_called()

    @unittest.skipUnless(hasattr(os, "fork"), "fork is unavailable")
    def test_parent_and_child_keep_independent_working_pipes(self):
        from concurrent.futures import ProcessPoolExecutor
        from multiprocessing import get_context
        from acm.native import request
        self.assertEqual(request(SOLVED, "score"), 0)
        with ProcessPoolExecutor(2, mp_context=get_context("fork")) as pool:
            self.assertEqual(list(pool.map(request, [SOLVED]*6, ["score"]*6)), [0]*6)
        self.assertEqual(request(SOLVED, "score"), 0)
