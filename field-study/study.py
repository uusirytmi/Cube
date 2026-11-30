"""Verify the physical task recipes or summarize anonymous observations."""

import argparse
import csv
import json
import math
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ACTIONS = {"A": "U' R U R'", "B": "U L' U' L"}


def read_cases():
    with (HERE / "cases.csv").open(encoding="utf-8", newline="") as source:
        return {row["case"]: row for row in csv.DictReader(source)}


def assignment(group, trial):
    if group not in (1, 2, 3, 4) or not 1 <= trial <= 6:
        raise ValueError("group は1〜4、trial は1〜6")
    case = trial if group in (1, 2) else 7 - trial
    priority = trial in (1, 4, 5)
    if group in (2, 4):
        priority = not priority
    return f"C{case}", "優先" if priority else "比較"


def _rust_report(args, stdin=None):
    # The study script also works when launched outside the repository.
    root = str(HERE.parent)
    if root not in sys.path:
        sys.path.insert(0, root)
    from acm.native import binary

    result = subprocess.run([binary(), "study", *args], stdin=stdin, capture_output=True, encoding="utf-8")
    if result.returncode:
        message = result.stderr.strip()
        if message.startswith('Error: "'):
            try:
                message = json.loads(message.removeprefix("Error: "))
            except json.JSONDecodeError:
                pass
        raise ValueError(message)
    print(result.stdout, end="")


def _with_cases(args, cases, stdin=None):
    # Imported callers may supply their own case scores and scrambles.
    with TemporaryDirectory() as directory:
        path = Path(directory) / "cases.csv"
        with path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=("case", "scramble", "before", "after_A", "after_B"),
                                    extrasaction="ignore")
            writer.writeheader()
            for case, row in cases.items():
                writer.writerow({**row, "case": case})
        _rust_report([*args, "--cases", path], stdin)


def verify(cases):
    _with_cases(["verify", "--route-cases", HERE / "route-cases.csv"], cases)


def optional_time(value):
    if not value:
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("時間は0以上の有限値")
    return number


def summarize(path, cases):
    with path.open("rb") as source:
        _with_cases(["summary", "-"], cases, source)


def print_rule_summary(rules):
    decision_by_person = defaultdict(dict)
    for rule, rows in rules.items():
        included = [r for r in rows if r[1] != "setup_error"]
        declared = [r for r in included if r[2]]
        ok = [r for r in included if r[1] == "ok"]
        errors = sum(r[2] != r[3] for r in declared)
        print(f"{rule}: 有効開始{len(included)}件、手順完遂{len(ok)}件、宣言の誤認 {errors}/{len(declared)}、設営ミス{len(rows)-len(included)}件")
        for status in ("execution_error", "decision_timeout", "execution_timeout", "stop"):
            print(f"  {status}: {sum(r[1] == status for r in included)}")
        for label, col in (("認識秒", 4), ("操作秒", 5), ("持ち替え", 6), ("完成エッジ増加数", 7)):
            observed = [r[col] for r in ok if r[col] is not None]
            value = f"{median(observed):g}" if observed else "未観測"
            print(f"  完遂試行の{label} 中央値 {value} (n={len(observed)})")
        times = defaultdict(list)
        for pid, _, _, _, decision, *_ in ok:
            if decision is not None:
                times[pid].append(decision)
        for pid, observed in times.items():
            decision_by_person[pid][rule] = median(observed)
    diffs = [v["比較"] - v["優先"] for v in decision_by_person.values() if len(v) == 2]
    if diffs:
        print(f"両条件で完遂時の認識秒を記録した{len(diffs)}人の個人内認識時間差（比較−優先）の中央値 {median(diffs):g}秒")
    else:
        print("両条件で完遂時の認識秒を記録した参加者0人。個人内の時間差は算出できません。")


def summarize_routes(path):
    with path.open("rb") as source:
        _rust_report(["route-summary", "-"], source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("verify")
    summary = commands.add_parser("summary")
    summary.add_argument("csv", nargs="?", type=Path, default=HERE / "responses.csv")
    route_summary = commands.add_parser("route-summary")
    route_summary.add_argument("csv", nargs="?", type=Path, default=HERE / "route-responses.csv")
    args = parser.parse_args()
    try:
        if args.action == "verify":
            verify(read_cases())
        elif args.action == "route-summary":
            summarize_routes(args.csv)
        else:
            summarize(args.csv, read_cases())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
