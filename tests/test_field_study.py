import csv
import subprocess
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path


STUDY = import_module("field-study.study")
DIRECTORY = Path(STUDY.__file__).parent


class FieldStudyTests(unittest.TestCase):
    def summarize(self, rows, route=False):
        template = "route-responses.csv" if route else "responses.csv"
        command = "route-summary" if route else "summary"
        with (DIRECTORY / template).open(encoding="utf-8", newline="") as source:
            header = next(csv.reader(source))
        with tempfile.TemporaryDirectory(dir="/tmp") as directory:
            path = Path(directory) / "synthetic-fixture.csv"
            with path.open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=header)
                writer.writeheader()
                writer.writerows(rows)
            return subprocess.run([sys.executable, str(DIRECTORY / "study.py"), command, str(path)],
                                  cwd=directory, capture_output=True, text=True)

    def trial(self, pid, number, **values):
        return {"participant_id": pid, "mode": "solo", "group": 1, "trial": number,
                "choice": "A", "status": "ok", **values}

    def test_missing_zero_and_paired_comparisons(self):
        report = self.summarize([
            self.trial("fixture-a", 1, decision_s=0, regrips=0),
            self.trial("fixture-a", 2, decision_s=6, execution_s=2),
            self.trial("fixture-b", 1),
            self.trial("fixture-b", 2, choice="B", execution_s=0, regrips=0),
        ])
        self.assertEqual(report.returncode, 0, report.stderr)
        priority, comparison = report.stdout.split("比較: ")
        self.assertIn("手順完遂2件、宣言の誤認 0/2", priority)
        self.assertIn("認識秒 中央値 0 (n=1)", priority)
        self.assertIn("操作秒 中央値 未観測 (n=0)", priority)
        self.assertIn("持ち替え 中央値 0 (n=1)", priority)
        self.assertIn("完成エッジ増加数 中央値 1 (n=2)", priority)
        self.assertIn("手順完遂2件、宣言の誤認 1/2", comparison)
        self.assertIn("操作秒 中央値 1 (n=2)", comparison)
        self.assertIn("認識秒を記録した1人の個人内認識時間差（比較−優先）の中央値 6秒", comparison)

    def test_unpaired_recognition_times(self):
        report = self.summarize([self.trial("fixture-a", 1), self.trial("fixture-a", 2, decision_s=1)])
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertIn("認識秒を記録した参加者0人", report.stdout)

    def test_assignment_for_all_four_groups(self):
        rules = ("優先比較比較優先優先比較", "比較優先優先比較比較優先")
        for group in range(1, 5):
            assigned = [STUDY.assignment(group, trial) for trial in range(1, 7)]
            order = range(1, 7) if group <= 2 else range(6, 0, -1)
            self.assertEqual([case for case, _ in assigned], [f"C{i}" for i in order])
            self.assertEqual("".join(rule for _, rule in assigned), rules[(group - 1) % 2])

    def test_invalid_entries(self):
        for change in ({"choice": "C"}, {"choice": ""}, {"status": "maybe"},
                       {"mode": "unset"}, {"group": 5}, {"trial": 7}):
            with self.subTest(change=change):
                row = self.trial("fixture-a", 1, **change)
                report = self.summarize([row])
                self.assertNotEqual(report.returncode, 0)
                self.assertIn("CSV 2行目", report.stderr)

    def test_full_route_optional_responses(self):
        common = {"participant_id": "fixture-route", "mode": "observer", "group": 1,
                  "status": "ok", "cross_s": 12, "solved_s": 20}
        report = self.summarize([
            {**common, "trial": 1, "case": "R1", "route": "fixed", "lookups": 0},
            {**common, "trial": 2, "case": "R2", "route": "free", "memory_load": 3},
        ], route=True)
        self.assertEqual(report.returncode, 0, report.stderr)
        fixed, free = report.stdout.split("observer R2 free")
        self.assertIn("memory_load=未観測", fixed)
        self.assertIn("lookups=0 (n=1)", fixed)
        self.assertIn("memory_load=3 (n=1)", free)
        self.assertIn("lookups=未観測", free)
