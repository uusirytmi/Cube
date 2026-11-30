"""Recount archived solutions with turn cancellation across macro boundaries.

The published HTM simplifies each macro on its own and adds the results. Here
the same simplification is applied to longer runs of the saved solutions:

* per_macro: the published count, checked against each record's ``htm``.
* within_phase: macros joined inside Phase E and inside Phase C. The state at
  the E/C boundary, with all 12 edges solved, is the same as before.
* joined: the whole solution as one sequence.

The saved solutions and summaries are only read, never rewritten.
"""
import argparse
import json
from pathlib import Path

from acm.cubie import SOLVED, State, apply
from acm.reduce import normalized

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUTPUT = RESULTS / "joined-htm.json"
SUITES = [f"{split}/{method}" for split in ("development", "evaluation")
          for method in ("base", "cyclic", "frames")]
SUITES += [f"{suite}/{split}" for suite in ("selection", "routes")
           for split in ("development", "evaluation")]


def counts(phase_e, phase_c):
    """Return (per_macro, within_phase, joined) HTM for saved macro strings."""
    edge = [tuple(word.split()) for word in phase_e]
    corner = [tuple(word.split()) for word in phase_c]
    per_macro = sum(len(normalized(word)) for word in edge + corner)
    e_moves = [turn for word in edge for turn in word]
    c_moves = [turn for word in corner for turn in word]
    within_phase = len(normalized(e_moves)) + len(normalized(c_moves))
    return per_macro, within_phase, len(normalized(e_moves + c_moves))


def _mean(values):
    return round(sum(values) / len(values), 3)


def suite_report(folder):
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    lines = (folder / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    by_method = {}
    for line in lines:
        row = json.loads(line)
        state = State(**{k: tuple(v) for k, v in row["state"].items()})
        methods = row["methods"] if "methods" in row else {summary["method"]: row}
        for name, record in methods.items():
            moves = " ".join(record["phase_e"] + record["phase_c"]).split()
            joined_moves = normalized(moves)
            if apply(state, joined_moves) != SOLVED:
                raise ValueError(f"{folder.name} case {row['index']} {name}: joined sequence does not solve")
            per_macro, within_phase, joined = counts(record["phase_e"], record["phase_c"])
            if per_macro != record["htm"] or joined != len(joined_moves):
                raise ValueError(f"{folder.name} case {row['index']} {name}: HTM differs from the archive")
            by_method.setdefault(name, []).append((per_macro, within_phase, joined))
    report = {"seed": summary["seed"], "count": len(lines), "methods": {}}
    for name, rows in by_method.items():
        per_macro, within_phase, joined = zip(*rows)
        report["methods"][name] = {
            "per_macro": _mean(per_macro),
            "within_phase": _mean(within_phase),
            "joined": _mean(joined),
            "cases_shorter_within_phase": sum(w < p for p, w, _ in rows),
            "cases_shorter_joined": sum(j < p for p, _, j in rows),
            "max_saving_joined": max(p - j for p, _, j in rows),
        }
    return report


def build():
    return {
        "rule": "HTM after merging same-axis turns (as in each macro) over the whole phase or solution",
        "suites": {name: suite_report(RESULTS / name) for name in SUITES},
    }


def render(report):
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with the checked-in report")
    args = parser.parse_args()
    text = render(build())
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            parser.exit(1, f"{OUTPUT.relative_to(ROOT)} differs from the archived solutions\n")
        print(f"{OUTPUT.relative_to(ROOT)} matches the archived solutions")
    else:
        OUTPUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
