"""Index edge three-cycles by their edge action while retaining corner effects."""

from collections import defaultdict
from dataclasses import dataclass
from functools import cache

from .catalog import ALPHA, Effect, Word, catalog, rotated_words
from .cubie import MOVES, SOLVED, State, apply, apply_move, compose, inverse
from .reduce import normalized

# Singmaster, Notes on Rubik's "Magic Cube", verified in
# tests/test_published_algorithms.py. This three-cycle fixes every corner.
PURE_THREE_CYCLE = ("R", "L'", "U2", "L", "R'", "F2")


@dataclass(frozen=True, slots=True)
class EdgeCandidate:
    word: Word
    effect: State
    source: str


@cache
def _family(source: str) -> tuple[EdgeCandidate, ...]:
    """Keep the shortest enumerated witness for each full cubie action."""
    base = ALPHA if source == "alpha" else PURE_THREE_CYCLE
    by_action = {}

    def retain(word, state):
        reduced = normalized(word)
        old = by_action.get(state)
        if old is None or (len(reduced), reduced) < (len(old), old):
            by_action[state] = reduced

    cores = set()
    for shift in range(len(base)):
        for rotated in rotated_words(base[shift:] + base[:shift]):
            cores.add(rotated)
            cores.add(inverse(rotated))

    turns = tuple((token, apply_move(SOLVED, token), inverse((token,))[0]) for token in MOVES)
    for core in sorted(cores):
        core_state = apply(SOLVED, core)
        retain(core, core_state)
        for first, move, undo_first in turns:
            one = (first, *core, undo_first)
            one_state = apply_move(compose(move, core_state), undo_first)
            retain(one, one_state)
            for second, move2, undo_second in turns:
                # Adjacent turns of the same face have a zero- or one-turn
                # equivalent, already included among the shorter setups.
                if second[0] == first[0]:
                    continue
                state = apply_move(compose(move2, one_state), undo_second)
                retain((second, *one, undo_second), state)

    # Spend the third setup turn on rare edge actions. Alpha needs two
    # distinct full actions per key; every pure witness fixes all corners.
    target = 2 if source == "alpha" else 1
    grouped = defaultdict(list)
    for state, word in by_action.items():
        grouped[state.ep, state.eo].append((state, word))
    counts = {key: len(group) for key, group in grouped.items()}
    for group in grouped.values():
        example = group[0][0]
        for token, move, undo in turns:
            successor = apply_move(compose(move, example), undo)
            if counts.get((successor.ep, successor.eo), 0) >= target:
                continue
            for state, word in group:
                child = apply_move(compose(move, state), undo)
                retain((token, *word, undo), child)

    if source == "alpha":
        for word in catalog("E", cyclic=True).values():
            retain(word, apply(SOLVED, word))

    return tuple(EdgeCandidate(word, state, source) for state, word in by_action.items())


@cache
def edge_candidates(*, include_pure: bool = False) -> dict[Effect, tuple[EdgeCandidate, ...]]:
    """Group distinct full actions by (ep, eo). Words are macro-normalized.

    Enumerate proper rotations, inverses, cyclic shifts and 0–2 setup turns.
    Add a third setup turn for keys with fewer than two alpha actions (or
    without a pure witness). Include the baseline cyclic alpha catalog. Optionally
    add the published six-turn pure three-cycle and its conjugates.
    """
    grouped = defaultdict(list)
    families = ("alpha", "singmaster") if include_pure else ("alpha",)
    for source in families:
        for candidate in _family(source):
            effect = candidate.effect
            grouped[effect.ep, effect.eo].append(candidate)
    return {key: tuple(sorted(values, key=lambda c: (len(c.word), c.word)))
            for key, values in grouped.items()}
