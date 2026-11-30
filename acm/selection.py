"""Select witnesses of fixed edge actions by the corners they leave behind."""
from dataclasses import dataclass

from .cubie import MOVES, State, apply
from .native import compare_native, phase, request
from .solver import Phase

BEAM_WIDTH = 16
EXTRA_HTM = 2


@dataclass(slots=True)
class Path:
    state: State
    edge: Phase
    cost: int


def route_finalists(state: State, edge: Phase, counts: dict) -> list[Path]:
    encoded = [[MOVES.index(m) for m in word] for word in edge]
    words, expanded = request(state, "finalists", encoded)
    counts["expanded"] += expanded
    paths = []
    for item in words:
        macros = phase(item)
        moves = tuple(m for word in macros for m in word)
        paths.append(Path(apply(state, moves), macros, len(moves)))
    return paths


def compare(state: State, *, diagnostics=None) -> dict[str, tuple[Phase, Phase]]:
    return compare_native(state, "selection", diagnostics)


def solve_selected(state: State, *, include_pure: bool = False) -> tuple[Phase, Phase]:
    return compare_native(state, "selection", pure=include_pure)["with_pure" if include_pure else "lookahead"]
