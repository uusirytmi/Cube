"""Measure and independently replay the two-phase ACM solver on fixed samples."""

import argparse
import json
import math
import platform
import statistics
from dataclasses import asdict
from itertools import chain
from pathlib import Path
from random import Random
from time import perf_counter

from .cubie import SOLVED, State, apply, random_state
from .frames import solve_frames
from .reduce import normalized
from .solver import solve
from .stickers import replay


def verify(state: State, phase_e: list[str], phase_c: list[str]) -> None:
    """Replay the saved words with two models and check every required boundary."""
    edge_steps = " ".join(phase_e)
    by_pieces = apply(state, edge_steps)
    by_stickers = replay(state, edge_steps)
    if by_pieces != by_stickers or (by_pieces.ep, by_pieces.eo) != (SOLVED.ep, SOLVED.eo):
        raise ValueError("Phase E did not produce matching complete crosses")
    for i, macro in enumerate(phase_c, 1):
        by_pieces = apply(by_pieces, macro)
        by_stickers = replay(by_stickers, macro)
        if by_pieces != by_stickers or (by_pieces.ep, by_pieces.eo) != (SOLVED.ep, SOLVED.eo):
            raise ValueError(f"Phase C macro {i} failed the cross or model check")
    if by_pieces != SOLVED:
        raise ValueError("final state is unsolved")


def _case(index: int, case_seed: int, method: str) -> dict:
    state = random_state(Random(case_seed))
    raw_e, raw_c = solve_frames(state) if method == "frames" else solve(state, cyclic=method == "cyclic")
    edge = [normalized(word) for word in raw_e]
    corner = [normalized(word) for word in raw_c]
    phase_e = [" ".join(word) for word in edge]
    phase_c = [" ".join(word) for word in corner]
    verify(state, phase_e, phase_c)
    e_htm = sum(map(len, edge))
    c_htm = sum(map(len, corner))
    half_turns = sum(move.endswith("2") for word in chain(edge, corner) for move in word)
    return {
        "index": index, "case_seed": case_seed, "state": asdict(state),
        "phase_e": phase_e, "phase_c": phase_c,
        "e_htm": e_htm, "c_htm": c_htm, "htm": e_htm + c_htm,
        "qtm": e_htm + c_htm + half_turns,
        "raw_htm": sum(map(len, chain(raw_e, raw_c))),
    }


METHODS = ("base", "cyclic", "frames")


def benchmark(seed: int, count: int, output: Path, *, method: str = "base") -> dict:
    if count < 1:
        raise ValueError("count must be positive")
    if method not in METHODS:
        raise ValueError(f"unknown solver method {method!r}")
    rng = Random(seed)
    rows = []
    started = perf_counter()
    for index in range(1, count + 1):
        case_seed = rng.getrandbits(53)
        try:
            rows.append(_case(index, case_seed, method))
        except ValueError as exc:
            raise ValueError(f"case {index} (seed {case_seed}): {exc}") from exc
    elapsed = perf_counter() - started
    ordered = sorted(row["htm"] for row in rows)
    summary = {
        "seed": seed, "count": count, "verified": len(rows), "method": method,
        "mean": {key: statistics.mean(row[key] for row in rows)
                 for key in ("htm", "qtm", "e_htm", "c_htm", "raw_htm")},
        "htm": {
            "min": ordered[0], "median": statistics.median(ordered),
            "p90": ordered[math.ceil(0.90 * count) - 1],
            "p95": ordered[math.ceil(0.95 * count) - 1], "max": ordered[-1],
            "at_most_60": sum(x <= 60 for x in ordered),
        },
        "elapsed_seconds": round(elapsed, 3),
        "python": platform.python_version(),
    }
    output.mkdir(parents=True, exist_ok=True)
    with (output / "cases.jsonl").open("w", encoding="utf-8") as stream:
        for row in rows:
            print(json.dumps(row, separators=(",", ":")), file=stream)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--count", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--method", choices=METHODS, default="base",
                        help="base catalog, cyclic shifts, or cyclic shifts in 24 frames")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    print(json.dumps(benchmark(args.seed, args.count, args.output, method=args.method), indent=2))


if __name__ == "__main__":
    main()
