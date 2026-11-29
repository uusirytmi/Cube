"""Construct alternative projected edge routes with or without a D/M/U order."""

from dataclasses import dataclass
from functools import cache

from .cubie import EDGES, State, apply
from .reduce import normalized
from .solver import Cycle, Phase, _operations, _parity_turn

ALL = frozenset(range(len(EDGES)))
WHITE = frozenset(i for i, name in enumerate(EDGES) if "D" in name)
YELLOW = frozenset(i for i, name in enumerate(EDGES) if "U" in name)
MIDDLE = ALL - WHITE - YELLOW


@dataclass(frozen=True, slots=True)
class EdgeRoute:
    edge: Phase
    checkpoints: tuple[int, ...]  # cumulative macro counts


def _done(state, goal):
    return all(state.ep[i] == i and state.eo[i] == 0 for i in goal)


@cache
def _permitted(locked):
    """Alpha three-cycles and flip pairs whose constituent macros avoid locked slots."""
    cycles = []
    for c in _operations("E", True)[0]:
        if locked.isdisjoint(c.slots):
            variants = tuple((delta, normalized(word)) for delta, word in c.variants)
            cycles.append(Cycle(c.slots, c.sources, variants))

    # As in solver._operations, pair each permutation with its inverse.
    # Both actions must avoid earlier layers, even at the intermediate exit.
    by_perm = {(c.slots, c.sources): c for c in cycles}
    flips = {}
    for c in cycles:
        order = tuple(c.sources.index(i) for i in c.slots)
        reverse = by_perm[c.slots, tuple(c.slots[j] for j in order)]
        for delta, first in c.variants:
            for undo_delta, second in reverse.variants:
                pair = tuple(i for i, j, d in zip(c.slots, order, undo_delta)
                             if delta[j] != d)
                if not pair:
                    continue
                cost = len(first) + len(second)
                candidate = cost, (first, second)
                if pair not in flips or candidate < flips[pair]:
                    flips[pair] = candidate
    return cycles, flips


def _choices(state, goal, locked, limit, counts):
    counts["decisions"] += 1
    cycles, flips = _permitted(locked)
    misplaced = {i for i, p in enumerate(state.ep) if i != p}
    ranked = []
    if misplaced & goal:
        for c in cycles:
            a, b, d = c.slots
            if a not in misplaced or b not in misplaced or d not in misplaced:
                continue
            fixed = [(j, dest, src) for j, (dest, src) in enumerate(zip(c.slots, c.sources))
                     if state.ep[src] == dest]
            target = [(j, src) for j, dest, src in fixed if dest in goal]
            if not target:
                continue
            counts["position_candidates"] += len(c.variants)
            best = None
            for change, word in c.variants:
                correct = sum(state.eo[src] == change[j] for j, src in target)
                all_correct = sum(state.eo[src] == change[j] for j, _, src in fixed)
                gain = len(target) + 2 * correct
                rank = (gain / len(word), correct, len(target), len(fixed) + 2 * all_correct, -len(word))
                if best is None or rank > best:
                    best, selected = rank, word
            # Keep one orientation variant per directed position cycle. Two
            # alternatives must move different positions or change their order.
            ranked.append((best, (selected,)))
    else:
        # All goal pieces are placed. An even total number of flips ensures
        # every flipped target has another flipped partner outside locked.
        for pair, (cost, words) in flips.items():
            a, b = pair
            if not (state.eo[a] and state.eo[b]):
                continue
            gain = (a in goal) + (b in goal)
            if gain:
                counts["flip_candidates"] += 1
                ranked.append(((gain / cost, gain, -cost), words))

    if not ranked:
        raise ValueError("no improving edge action for this state")
    ranked.sort(key=lambda entry: entry[0], reverse=True)
    return [words for _, words in ranked[:limit]]


def edge_routes(state: State, *, fixed: bool, limit: int = 4, diagnostics=None) -> tuple[EdgeRoute, ...]:
    """Build up to limit deterministic routes in the input's physical frame.

    Run the greedy path and retain its earliest alternative directed cycles
    (or different flip pairs), then finish each such branch greedily. Both
    modes use the same candidates, ranking and cap on complete paths.
    """
    if limit < 1:
        raise ValueError("limit must be positive")
    goals = (WHITE, MIDDLE, YELLOW) if fixed else (ALL,)
    checkpoints = ()
    for goal in goals:
        if not _done(state, goal):
            break
        checkpoints += (0,)

    parity = _parity_turn(state)
    if parity and _done(state, WHITE):
        parity = ("U",)  # same rule in both arms; preserves D and middle
    words = (parity,) if parity else ()
    state = apply(state, parity)
    alternatives = []
    counts = {"decisions": 0, "position_candidates": 0, "flip_candidates": 0}

    def finish(current, path, marks, *, branch):
        while True:
            while len(marks) < len(goals) and _done(current, goals[len(marks)]):
                marks += (len(path),)
            if len(marks) == len(goals):
                return EdgeRoute(path, marks)

            stage = len(marks)
            locked = frozenset().union(*goals[:stage])
            slots_left = limit - 1 - len(alternatives) if branch else 0
            choices = _choices(current, goals[stage], locked, 1 + slots_left, counts)

            def advance(step):
                child = current
                for word in step:
                    child = apply(child, word)
                return child, path + step, marks

            for other in choices[1:]:
                alternatives.append(advance(other))
            current, path, marks = advance(choices[0])

    first = finish(state, words, checkpoints, branch=True)
    routes = (first, *(finish(*start, branch=False) for start in alternatives))
    if diagnostics is not None:
        diagnostics.update(counts)
    return routes
