"""Constructive ACM solver. Each returned macro can be replayed separately."""

from dataclasses import dataclass

from .cubie import State
from .native import request, phases

Word = tuple[str, ...]
Phase = tuple[Word, ...]


@dataclass(frozen=True)
class Cycle:
    # At the three destination slots, read the following source slots and add
    # the orientation deltas of the chosen variant.
    slots: tuple[int, ...]
    sources: tuple[int, ...]
    variants: tuple[tuple[tuple[int, ...], Word], ...]


def solve(state: State, *, cyclic: bool = False) -> tuple[Phase, Phase]:
    """Return raw edge and corner macros for a legal fixed-centre state."""
    return phases(request(state, "cyclic" if cyclic else "base"))
