"""Replay ACM selection rules on paired, uniformly sampled legal states."""

import platform
from dataclasses import asdict
from itertools import combinations
from pathlib import Path
from random import Random

from .bench_common import (
    BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED, _paired, _summarize_method,
    comparison_sample, run_cli, save_results,
)
from .benchmark import _measure
from .cubie import random_state
from .selection import compare


METHODS = ("baseline", "edge_only", "equal_cost", "lookahead", "with_pure")


def _case(job: tuple[int, int]) -> tuple[dict, dict]:
    index, case_seed = job
    state = random_state(Random(case_seed))
    diagnostics = {}
    try:
        solutions = compare(state, diagnostics=diagnostics)
    except ValueError as exc:
        raise ValueError(f"case {index} (seed {case_seed}): {exc}") from exc
    methods = {}
    verified = set()  # Search policies can return the same macro boundaries and words.
    for name in METHODS:
        try:
            methods[name] = _measure(state, solutions[name], verified=verified)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"case {index} (seed {case_seed}), method {name}: {exc}") from exc
    timings = {k: v for k, v in diagnostics.items() if k.endswith("_seconds")}
    counters = {k: v for k, v in diagnostics.items() if not k.endswith("_seconds")}
    return {"index": index, "case_seed": case_seed, "state": asdict(state),
            "methods": methods, "diagnostics": counters}, timings


def benchmark(seed: int, count: int, output: Path, *, workers: int = 1) -> dict:
    rows, summary, counters, elapsed = comparison_sample(
        seed, count, workers, _case, METHODS, combinations(METHODS, 2))
    summary.update(counters)
    summary.update(
        timing_scope="elapsed_seconds is wall time for solving and replay; "
                     "worker_seconds_sum adds measured stage durations across all cases and workers",
        elapsed_seconds=elapsed,
        python=platform.python_version(),
    )
    return save_results(output, rows, summary)


def main() -> None:
    run_cli(benchmark, __doc__)


if __name__ == "__main__":
    main()
