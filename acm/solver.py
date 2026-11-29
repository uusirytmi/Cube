"""Constructive ACM solver. Each returned macro can be replayed separately."""

from dataclasses import dataclass
from functools import cache
from itertools import combinations

from .catalog import catalog
from .cubie import MOVES, State, apply, apply_move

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


def _place(state: State, phase: str, cyclic: bool) -> tuple[State, list[Word]]:
    cycles, _ = _operations(phase, cyclic)
    modulus = 2 if phase == "E" else 3
    words = []
    while True:
        perm, ori = (state.ep, state.eo) if phase == "E" else (state.cp, state.co)
        if all(i == p for i, p in enumerate(perm)):
            return state, words

        best = None
        for cycle in cycles:
            a, b, c = cycle.slots
            if perm[a] == a or perm[b] == b or perm[c] == c:
                continue
            fixed = [(j, src) for j, (pos, src) in enumerate(zip(cycle.slots, cycle.sources))
                     if perm[src] == pos]
            if not fixed:
                continue
            for change, word in cycle.variants:
                fully_fixed = sum((ori[src] + change[j]) % modulus == 0 for j, src in fixed)
                # Favor a short word that both places and orients pieces.
                gain = len(fixed) + 2 * fully_fixed
                rank = (gain / len(word), fully_fixed, len(fixed), -len(word))
                if best is None or rank > best:
                    best, selected = rank, word

        # In an even nonidentity permutation there are at least three
        # displaced pieces. Cycle one into its home with any third displaced
        # piece; already placed pieces are untouched.
        if best is None:
            raise ValueError("expected an even permutation of the phase pieces")
        state = apply(state, selected)
        words.append(selected)


def _orient(ori: tuple[int, ...], phase: str, cyclic: bool) -> Phase:
    _, repairs = _operations(phase, cyclic)
    modulus = 2 if phase == "E" else 3
    defects = tuple((i, -o % modulus) for i, o in enumerate(ori) if o)

    @cache
    def partition(remaining):
        if not remaining:
            return 0, ()
        best = None
        first, *rest = remaining
        # Two flips, two opposite twists, or three equal twists have sum 0.
        # Every legal residual orientation partitions into these groups.
        for size in range(2, modulus + 1):
            for others in combinations(rest, size - 1):
                group = (first, *others)
                if group not in repairs:
                    continue
                unused = tuple(entry for entry in rest if entry not in others)
                tail = partition(unused)
                if tail is None:
                    continue
                cost, pair = repairs[group]
                if best is None or cost + tail[0] < best[0]:
                    best = cost + tail[0], pair + tail[1]
        return best

    result = partition(defects)
    if result is None:
        raise ValueError("orientation sum must vanish")
    return result[1]


def _parity_turn(state: State) -> Word:
    inversions = sum(a > b for i, a in enumerate(state.ep) for b in state.ep[i + 1:])
    if inversions % 2 == 0:
        return ()

    def rank(token):
        candidate = apply_move(state, token)
        # An odd-length permutation cycle of size k takes (k-1)/2
        # three-cycles. Two even cycles of combined size k take k/2.
        visited = set()
        odd_cycles = 0
        for i in range(12):
            length = 0
            while i not in visited:
                visited.add(i)
                length += 1
                i = candidate.ep[i]
            odd_cycles += length % 2
        solved = sum(i == p and o == 0 for i, (p, o) in enumerate(zip(candidate.ep, candidate.eo)))
        return odd_cycles, solved

    return (max((m for m in MOVES if not m.endswith("2")), key=rank),)


def solve(state: State, *, cyclic: bool = False) -> tuple[Phase, Phase]:
    """Return the E and C macro sequences for a legal fixed-centre state."""
    parity = _parity_turn(state)
    after_parity = apply(state, parity)
    edge_state, placements = _place(after_parity, "E", cyclic)
    edge_repairs = _orient(edge_state.eo, "E", cyclic)
    edge_words = ((parity,) if parity else ()) + tuple(placements) + edge_repairs
    for word in edge_repairs:
        edge_state = apply(edge_state, word)

    corner_state, placements = _place(edge_state, "C", cyclic)
    corner_repairs = _orient(corner_state.co, "C", cyclic)
    return edge_words, tuple(placements) + corner_repairs
