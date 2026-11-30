"""Rank a post-cross boundary or construct its corner solution."""
from .cubie import SOLVED, State
from .native import phase, request
from .solver import Phase


def corner_score(cp: tuple[int, ...], co: tuple[int, ...]) -> int:
    return request(State(cp, co, SOLVED.ep, SOLVED.eo), "score")


def solve_corners(state: State, *, cyclic: bool = False) -> Phase:
    return phase(request(state, "corners", cyclic))
