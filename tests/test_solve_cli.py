"""Replay and count the solutions users actually receive from the native CLI."""
import re
import subprocess
import unittest
from random import Random

from acm.benchmark import verify
from acm.cubie import MOVES, SOLVED, inverse
from acm.native import binary
from acm.reduce import normalized
from acm.stickers import replay


class SolveCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exe = binary()

    def solve(self, *args):
        return subprocess.run([self.exe, "solve", *args], capture_output=True, encoding="utf-8")

    def phase(self, line, label):
        prefix = f"  {label}  "
        self.assertTrue(line.startswith(prefix), line)
        text = line[len(prefix):]
        if text == "-":
            return []
        macros = text.split(" / ")
        for word in macros:
            self.assertTrue(word)
            self.assertEqual(word, " ".join(normalized(word)))
        return macros

    def test_printed_solutions_and_counts_match_for_generated_scrambles(self):
        rng = Random(9536)
        saw_joined_saving = False
        for length in range(1, 25):
            scramble = rng.choices(MOVES, k=length)
            if length % 8 == 0:
                scramble.extend(inverse(scramble))
            with self.subTest(scramble=scramble):
                args = scramble if length % 2 else [" ".join(scramble)]
                result = self.solve(*args)
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                lines = result.stdout.splitlines()
                self.assertEqual(len(lines), 12)
                state = replay(SOLVED, scramble)
                candidates = []
                for i, name in enumerate(("baseline", "fixed", "dynamic", "portfolio")):
                    header, edge, corner = lines[3 * i : 3 * i + 3]
                    note = "; shortest of the three above" if name == "portfolio" else ""
                    match = re.fullmatch(rf"{name}  (\d+) HTM \(E (\d+) \+ C (\d+); "
                                         rf"(\d+) HTM joined across macros{note}\)", header)
                    self.assertIsNotNone(match, header)
                    edge, corner = self.phase(edge, "E"), self.phase(corner, "C")
                    verify(state, edge, corner)
                    if state == SOLVED:
                        self.assertEqual((edge, corner), ([], []))
                    e, c = (sum(len(word.split()) for word in phase) for phase in (edge, corner))
                    joined = len(normalized(" ".join(edge + corner)))
                    self.assertEqual(tuple(map(int, match.groups())), (e + c, e, c, joined))
                    saw_joined_saving |= joined < e + c
                    if name == "portfolio":
                        self.assertEqual(e + c, min(cost for cost, _, _ in candidates))
                        self.assertIn((e + c, edge, corner), candidates)
                    else:
                        candidates.append((e + c, edge, corner))
        self.assertTrue(saw_joined_saving)

    def test_empty_and_generated_invalid_arguments_fail_with_plain_errors(self):
        for args in ((), ("",), ("  ", "\t")):
            with self.subTest(args=args):
                result = self.solve(*args)
                self.assertEqual((result.returncode, result.stdout), (1, ""))
                self.assertRegex(result.stderr, r"^error: solve needs a scramble[^\n]*\nusage: [^\n]+\n\Z")
        for i, face in enumerate("URFDLB"):
            bad = face + ("3", "''", "w")[i % 3]
            args = ["U2", "R'", "F"]
            args.insert(i % 4, bad)
            with self.subTest(args=args):
                result = self.solve(*args)
                self.assertEqual((result.returncode, result.stdout), (1, ""))
                self.assertEqual(result.stderr, f'error: unknown move "{bad}"\n')
