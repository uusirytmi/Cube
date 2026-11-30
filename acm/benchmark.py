"""Measure and independently replay the two-phase ACM solver on fixed samples."""

import platform
import statistics
from dataclasses import asdict
from itertools import chain
from pathlib import Path
from random import Random
from time import perf_counter

from .bench_common import htm_stats, run_cli, save_results
from .cubie import SOLVED, State, apply, random_state
from .frames import solve_frames
from .reduce import normalized
from .solver import Phase, solve
from .stickers import replay


def verify(state: State, phase_e: list[str], phase_c: list[str]) -> None:
    """Replay the saved words with two models and check every required boundary."""
    state.validate()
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


def _case(index: int, case_seed: int, method: str) -> dict:
    state = random_state(Random(case_seed))
    raw_e, raw_c = solve_frames(state) if method == "frames" else solve(state, cyclic=method == "cyclic")
    return {
        "index": index, "case_seed": case_seed, "state": asdict(state),
        **_measure(state, (raw_e, raw_c)),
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
    summary = {
        "seed": seed, "count": count, "verified": len(rows), "method": method,
        "mean": {key: statistics.mean(row[key] for row in rows)
                 for key in ("htm", "qtm", "e_htm", "c_htm", "raw_htm")},
        "htm": htm_stats(rows, (90, 95)),
        "elapsed_seconds": round(elapsed, 3),
        "python": platform.python_version(),
    }
    return save_results(output, rows, summary)


def main() -> None:
    run_cli(benchmark, __doc__, methods=METHODS)


if __name__ == "__main__":
    main()
