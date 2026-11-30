"""Constructive ACM solver. Each returned macro can be replayed separately."""

from dataclasses import dataclass
from functools import cache

from .catalog import catalog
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


@cache
def _operations(phase: str, cyclic: bool = False):
    """Index three-cycles and shortest raw two-macro orientation repairs."""
    modulus = 2 if phase == "E" else 3
    grouped = {}
    for (perm, orientation), word in catalog(phase, cyclic=cyclic).items():
        slots = tuple(i for i, p in enumerate(perm) if p != i)
        sources = tuple(perm[i] for i in slots)
        deltas = tuple(orientation[i] for i in slots)
        grouped.setdefault((slots, sources), []).append((deltas, word))

    cycles = []
    repairs = {}
    for (slots, sources), variants in grouped.items():
        cycles.append(Cycle(slots, sources, tuple(variants)))
        # Pair this permutation with its inverse. The first word's deltas
        # move with their pieces under the second word.
        order = tuple(sources.index(slot) for slot in slots)
        reverse = tuple(slots[i] for i in order)
        for delta, first in variants:
            for undo_delta, second in grouped[(slots, reverse)]:
                net = tuple((delta[i] + d) % modulus for i, d in zip(order, undo_delta))
                changes = tuple((i, d) for i, d in zip(slots, net) if d)
                length = len(first) + len(second)
                if changes and (changes not in repairs or length < repairs[changes][0]):
                    repairs[changes] = (length, (first, second))
    return cycles, repairs


def solve(state: State, *, cyclic: bool = False) -> tuple[Phase, Phase]:
    """Return raw edge and corner macros for a legal fixed-centre state."""
    return phases(request(state, "cyclic" if cyclic else "base"))
