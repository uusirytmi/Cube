"""Sampling, paired comparisons and file format shared by the ACM benchmarks."""

import argparse
import json
import math
import statistics
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from time import perf_counter

from .cubie import SOLVED
from .native import request

BOOTSTRAP_SEED = 3107
BOOTSTRAP_REPLICATES = 4000


def htm_stats(rows, percentiles):
    ordered = sorted(row["htm"] for row in rows)
    return {
        "min": ordered[0], "median": statistics.median(ordered),
        **{f"p{p}": ordered[math.ceil((p / 100) * len(ordered)) - 1] for p in percentiles},
        "max": ordered[-1], "at_most_60": sum(x <= 60 for x in ordered),
    }


def _summarize_method(rows: list[dict]) -> dict:
    return {
        "verified": len(rows),
        "mean": {key: statistics.mean(row[key] for row in rows)
                 for key in ("e_htm", "c_htm", "htm", "qtm")},
        "htm": htm_stats(rows, (95,)),
    }


def _paired(control: list[dict], candidate: list[dict]) -> dict:
    delta = [right["htm"] - left["htm"] for left, right in zip(control, candidate, strict=True)]
    count = len(delta)
    interval = None
    if count > 1:
        # Use CPython's seeded generator state so all comparisons draw the same cases.
        mt_state = list(Random(BOOTSTRAP_SEED).getstate()[1])
        means = request(SOLVED, "bootstrap", mt_state, delta, BOOTSTRAP_REPLICATES)
        quantiles = statistics.quantiles(means, n=40, method="inclusive")
        interval = [quantiles[0], quantiles[-1]]
    return {
        "mean_delta_htm": statistics.mean(delta), "ci95_mean_delta_htm": interval,
        "mean_delta_e_htm": statistics.mean(b["e_htm"] - a["e_htm"] for a, b in zip(control, candidate)),
        "mean_delta_c_htm": statistics.mean(b["c_htm"] - a["c_htm"] for a, b in zip(control, candidate)),
        "shorter": sum(x < 0 for x in delta), "tied": delta.count(0), "longer": sum(x > 0 for x in delta),
    }


def comparison_sample(seed, count, workers, case, methods, comparisons):
    """Prepare paired case records and statistics, preserving submission order."""
    if count < 1:
        raise ValueError("count must be positive")
    if not 1 <= workers <= 4:
        raise ValueError("workers must be between 1 and 4")
    rng = Random(seed)
    jobs = [(i, rng.getrandbits(53)) for i in range(1, count + 1)]
    started = perf_counter()
    if workers == 1:
        samples = list(map(case, jobs))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            samples = list(pool.map(case, jobs))
    elapsed = perf_counter() - started
    rows = []
    totals = Counter()
    timings = Counter()
    for row, times in samples:
        rows.append(row)
        totals.update(row["diagnostics"])
        timings.update(times)
    by_method = {name: [row["methods"][name] for row in rows] for name in methods}
    summary = {
        "seed": seed, "count": count, "verified": len(rows), "workers": workers,
        "methods": {name: _summarize_method(cases) for name, cases in by_method.items()},
        "paired_htm": {f"{new}_minus_{old}": _paired(by_method[old], by_method[new])
                       for old, new in comparisons},
        "ci": {"method": "paired percentile bootstrap of mean HTM difference, "
                         "pointwise 95% for each comparison",
               "replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED},
    }
    counters = {"diagnostics": dict(totals),
                "worker_seconds_sum": {k: round(v, 6) for k, v in timings.items()}}
    return rows, summary, counters, round(elapsed, 3)


def save_results(output, rows, summary):
    output.mkdir(parents=True, exist_ok=True)
    with (output / "cases.jsonl").open("w", encoding="utf-8") as stream:
        for row in rows:
            print(json.dumps(row, separators=(",", ":")), file=stream)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def run_cli(benchmark, description, *, methods=None):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--count", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    if methods is None:
        parser.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    else:
        parser.add_argument("--method", choices=methods, default="base",
                            help="base catalog, cyclic shifts, or cyclic shifts in 24 frames")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    print(json.dumps(benchmark(**vars(args)), indent=2))
