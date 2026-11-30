"""Measure edge-routing policies and independently check the fixed layer order."""

import platform
import statistics
from dataclasses import asdict
from pathlib import Path
from random import Random

from .bench_common import BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED, comparison_sample, run_cli, save_results
from .catalog import Effect
from .cubie import EDGES, State, random_state
from .native import request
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
    try:
        case = request(state, "route_case")
    except ValueError as exc:
        raise ValueError(f"case {index} (seed {case_seed}): {exc}") from exc
    # The native worker verifies both models and the portfolio before returning.
    # Its JSON object keys are sorted. Restore the on-disk research record order.
    metrics = ("phase_e", "phase_c", "e_htm", "c_htm", "htm", "qtm")
    methods = {name: {k: case["methods"][name][k] for k in metrics} for name in METHODS}
    stages = ("d", "d_middle", "all_edges")
    diagnostics = [f"{arm}_{k}" for arm in ("fixed", "dynamic")
                   for k in ("expanded", "corner_solves", "decisions", "position_candidates", "flip_candidates", "routes")]
    return {
        "index": index, "case_seed": case_seed, "state": asdict(state), "methods": methods,
        "fixed_boundaries": {k: case["fixed_boundaries"][k] for k in stages},
        "fixed_dynamic_edges_differ": case["fixed_dynamic_edges_differ"],
        "diagnostics": {k: case["diagnostics"][k] for k in diagnostics},
    }, {k: case["seconds"][k] for k in ("baseline_seconds", "fixed_seconds", "dynamic_seconds")}


def benchmark(seed: int, count: int, output: Path, *, workers: int = 1) -> dict:
    rows, summary, counters, elapsed = comparison_sample(
        seed, count, workers, _case, METHODS, COMPARISONS)
    summary.update({
        "fixed_boundaries_verified": len(rows),
        "mean_fixed_boundary_macro_index": {
            stage: statistics.mean(row["fixed_boundaries"][stage] for row in rows)
            for stage in ("d", "d_middle", "all_edges")
        },
        "fixed_dynamic_edges_differ": sum(row["fixed_dynamic_edges_differ"] for row in rows),
        **counters,
        "elapsed_seconds": elapsed,
        "timing_scope": "elapsed_seconds is wall time for solving and replay; "
                        "worker_seconds_sum adds measured stage durations across cases and workers",
        "python": platform.python_version(),
    })
    return save_results(output, rows, summary)


def main() -> None:
    run_cli(benchmark, __doc__)


if __name__ == "__main__":
    main()
