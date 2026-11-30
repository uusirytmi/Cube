"""Construct alternative projected edge routes with or without a D/M/U order."""

from dataclasses import dataclass

from .cubie import EDGES, State
from .native import request, phase
from .solver import Phase

ALL = frozenset(range(len(EDGES)))
WHITE = frozenset(i for i, name in enumerate(EDGES) if "D" in name)
YELLOW = frozenset(i for i, name in enumerate(EDGES) if "U" in name)
MIDDLE = ALL - WHITE - YELLOW


@dataclass(frozen=True, slots=True)
class EdgeRoute:
    edge: Phase
    checkpoints: tuple[int, ...]  # cumulative macro counts


def edge_routes(state: State, *, fixed: bool, limit: int = 4, diagnostics=None) -> tuple[EdgeRoute, ...]:
    if limit < 1:
        raise ValueError("limit must be positive")
    routes, counts = request(state, "edge_routes", fixed, limit)
    if diagnostics is not None:
        diagnostics.update(counts)
    return tuple(EdgeRoute(phase(words), tuple(marks)) for words, marks in routes)
