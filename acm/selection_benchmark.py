"""Replay ACM selection rules on paired, uniformly sampled legal states."""

import argparse
import json
import math
import platform
import statistics
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from itertools import combinations
from pathlib import Path
from random import Random
from time import perf_counter

from .benchmark import verify
from .cubie import State, random_state
from .reduce import normalized
from .selection import compare
from .solver import Phase


METHODS = ("baseline", "edge_only", "equal_cost", "lookahead", "with_pure")
BOOTSTRAP_SEED = 3107
BOOTSTRAP_REPLICATES = 4000


def _measure(state: State, phases: tuple[Phase, Phase]) -> dict:
    edge, corner = [[normalized(word) for word in phase] for phase in phases]
    phase_e = [" ".join(word) for word in edge]
    phase_c = [" ".join(word) for word in corner]
    verify(state, phase_e, phase_c)
    e_htm = sum(map(len, edge))
    c_htm = sum(map(len, corner))
    halves = sum(move.endswith("2") for phase in (edge, corner) for word in phase for move in word)
    return {
        "phase_e": phase_e, "phase_c": phase_c,
        "e_htm": e_htm, "c_htm": c_htm, "htm": e_htm + c_htm, "qtm": e_htm + c_htm + halves,
    }


def _case(job: tuple[int, int]) -> tuple[dict, dict]:
    index, case_seed = job
    state = random_state(Random(case_seed))
    diagnostics = {}
    try:
        solutions = compare(state, diagnostics=diagnostics)
    except ValueError as exc:
        raise ValueError(f"case {index} (seed {case_seed}): {exc}") from exc
    methods = {}
    for name in METHODS:
        try:
            methods[name] = _measure(state, solutions[name])
        except (KeyError, ValueError) as exc:
            raise ValueError(f"case {index} (seed {case_seed}), method {name}: {exc}") from exc
    timings = {k: v for k, v in diagnostics.items() if k.endswith("_seconds")}
    counters = {k: v for k, v in diagnostics.items() if not k.endswith("_seconds")}
    return {"index": index, "case_seed": case_seed, "state": asdict(state),
            "methods": methods, "diagnostics": counters}, timings


def _summarize_method(rows: list[dict]) -> dict:
    htm = sorted(row["htm"] for row in rows)
    return {
        "verified": len(rows),
        "mean": {key: statistics.mean(row[key] for row in rows)
                 for key in ("e_htm", "c_htm", "htm", "qtm")},
        "htm": {
            "min": htm[0], "median": statistics.median(htm),
            "p95": htm[math.ceil(0.95 * len(htm)) - 1], "max": htm[-1],
            "at_most_60": sum(value <= 60 for value in htm),
        },
    }


def _paired(control: list[dict], candidate: list[dict]) -> dict:
    delta = [right["htm"] - left["htm"] for left, right in zip(control, candidate, strict=True)]
    count = len(delta)
    interval = None
    if count > 1:
        # Resample whole cases. Reusing the seed aligns resamples across comparisons.
        rng = Random(BOOTSTRAP_SEED)
        means = sorted(sum(rng.choices(delta, k=count)) / count for _ in range(BOOTSTRAP_REPLICATES))
        quantiles = statistics.quantiles(means, n=40, method="inclusive")
        interval = [quantiles[0], quantiles[-1]]
    return {
        "mean_delta_htm": statistics.mean(delta), "ci95_mean_delta_htm": interval,
        "mean_delta_e_htm": statistics.mean(b["e_htm"] - a["e_htm"] for a, b in zip(control, candidate)),
        "mean_delta_c_htm": statistics.mean(b["c_htm"] - a["c_htm"] for a, b in zip(control, candidate)),
        "shorter": sum(x < 0 for x in delta), "tied": delta.count(0), "longer": sum(x > 0 for x in delta),
    }


def benchmark(seed: int, count: int, output: Path, *, workers: int = 1) -> dict:
    if count < 1:
        raise ValueError("count must be positive")
    if not 1 <= workers <= 4:
        raise ValueError("workers must be between 1 and 4")
    rng = Random(seed)
    jobs = [(i, rng.getrandbits(53)) for i in range(1, count + 1)]
    started = perf_counter()
    if workers == 1:
        samples = list(map(_case, jobs))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            samples = list(pool.map(_case, jobs))
    elapsed = perf_counter() - started
    rows = [row for row, _ in samples]
    totals = Counter()
    timings = Counter()
    for row, times in samples:
        totals.update(row["diagnostics"])
        timings.update(times)
    by_method = {name: [row["methods"][name] for row in rows] for name in METHODS}
    summary = {
        "seed": seed, "count": count, "verified": len(rows), "workers": workers,
        "methods": {name: _summarize_method(cases) for name, cases in by_method.items()},
        "paired_htm": {f"{new}_minus_{old}": _paired(by_method[old], by_method[new])
                       for old, new in combinations(METHODS, 2)},
        "ci": {"method": "paired percentile bootstrap of mean HTM difference, "
                         "pointwise 95% for each comparison",
               "replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED},
        "diagnostics": dict(totals),
        "worker_seconds_sum": {k: round(v, 6) for k, v in timings.items()},
        "timing_scope": "elapsed_seconds is wall time for solving and replay; "
                        "worker_seconds_sum adds measured stage durations across all cases and workers",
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
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    print(json.dumps(benchmark(args.seed, args.count, args.output, workers=args.workers), indent=2))


if __name__ == "__main__":
    main()
