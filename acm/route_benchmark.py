"""Measure edge-routing policies and independently check the fixed layer order."""

import argparse
import json
import platform
import statistics
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from random import Random
from time import perf_counter

from .catalog import Effect
from .cubie import EDGES, State, random_state
from .route_selection import compare_routes
from .selection_benchmark import (
    BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED, _measure, _paired, _summarize_method,
)
from .stickers import replay


METHODS = ("baseline", "fixed", "dynamic", "portfolio")
COMPARISONS = (("baseline", "fixed"), ("baseline", "dynamic"),
               ("baseline", "portfolio"), ("fixed", "dynamic"))
DOWN = tuple(EDGES.index(name) for name in ("DF", "DR", "DB", "DL"))
MIDDLE = tuple(EDGES.index(name) for name in ("FR", "BR", "BL", "FL"))


def edge_trace(state: State, phase_e: list[str]) -> list[Effect]:
    """Edge projections at the start and each saved macro exit in physical coordinates."""
    trace = [(state.ep, state.eo)]
    for word in phase_e:
        state = replay(state, word)
        trace.append((state.ep, state.eo))
    return trace


def fixed_boundaries(trace: list[Effect]) -> dict[str, int]:
    """Index the first completion of each nested layer set and check it stays solved."""
    boundaries = {}
    for stage, slots in (("d", DOWN), ("d_middle", DOWN + MIDDLE),
                         ("all_edges", range(len(EDGES)))):
        for index, (perm, ori) in enumerate(trace):
            if all(perm[i] == i and ori[i] == 0 for i in slots):
                boundaries.setdefault(stage, index)
            elif stage in boundaries:
                raise ValueError(f"fixed {stage} completed at {boundaries[stage]}, broken at macro {index}")
        if stage not in boundaries:
            raise ValueError(f"fixed {stage} never completed")
    return boundaries


def _case(job: tuple[int, int]) -> tuple[dict, dict]:
    index, case_seed = job
    state = random_state(Random(case_seed))
    diagnostics = {}
    try:
        solutions = compare_routes(state, diagnostics=diagnostics)
        results = {}
        for name in METHODS:
            try:
                results[name] = _measure(state, solutions[name])
            except (KeyError, ValueError) as exc:
                raise ValueError(f"{name}: {exc}") from exc
        candidates = [results[name] for name in ("baseline", "fixed", "dynamic")]
        if (results["portfolio"] not in candidates or
                results["portfolio"]["htm"] != min(row["htm"] for row in candidates)):
            raise ValueError("portfolio must select a shortest measured candidate")
        fixed = edge_trace(state, results["fixed"]["phase_e"])
        dynamic = edge_trace(state, results["dynamic"]["phase_e"])
        boundaries = fixed_boundaries(fixed)
    except ValueError as exc:
        raise ValueError(f"case {index} (seed {case_seed}): {exc}") from exc
    return {
        "index": index, "case_seed": case_seed, "state": asdict(state), "methods": results,
        "fixed_boundaries": boundaries, "fixed_dynamic_edges_differ": fixed != dynamic,
        "diagnostics": {k: v for k, v in diagnostics.items() if not k.endswith("_seconds")},
    }, {k: v for k, v in diagnostics.items() if k.endswith("_seconds")}


def benchmark(seed: int, count: int, output: Path, *, workers: int = 1) -> dict:
    if count < 1:
        raise ValueError("count must be positive")
    if not 1 <= workers <= 4:
        raise ValueError("workers must be between 1 and 4")
    rng = Random(seed)
    jobs = [(index, rng.getrandbits(53)) for index in range(1, count + 1)]
    started = perf_counter()
    if workers == 1:
        samples = list(map(_case, jobs))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            samples = list(pool.map(_case, jobs))
    elapsed = perf_counter() - started
    rows = [row for row, _ in samples]
    counters = Counter()
    timings = Counter()
    for row, times in samples:
        counters.update(row["diagnostics"])
        timings.update(times)
    by_method = {name: [row["methods"][name] for row in rows] for name in METHODS}
    summary = {
        "seed": seed, "count": count, "verified": len(rows), "workers": workers,
        "methods": {name: _summarize_method(cases) for name, cases in by_method.items()},
        "paired_htm": {f"{new}_minus_{old}": _paired(by_method[old], by_method[new])
                       for old, new in COMPARISONS},
        "ci": {"method": "paired percentile bootstrap of mean HTM difference, "
                         "pointwise 95% for each comparison",
               "replicates": BOOTSTRAP_REPLICATES, "seed": BOOTSTRAP_SEED},
        "fixed_boundaries_verified": len(rows),
        "mean_fixed_boundary_macro_index": {
            stage: statistics.mean(row["fixed_boundaries"][stage] for row in rows)
            for stage in ("d", "d_middle", "all_edges")
        },
        "fixed_dynamic_edges_differ": sum(row["fixed_dynamic_edges_differ"] for row in rows),
        "diagnostics": dict(counters),
        "worker_seconds_sum": {k: round(v, 6) for k, v in timings.items()},
        "elapsed_seconds": round(elapsed, 3),
        "timing_scope": "elapsed_seconds is wall time for solving and replay; "
                        "worker_seconds_sum adds measured stage durations across cases and workers",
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
