"""Index edge three-cycles by their edge action while retaining corner effects."""

from collections import defaultdict
from dataclasses import dataclass
from functools import cache

from .catalog import ALPHA, Effect, Word, _SETUP_TURNS, _conjugates, _cores, catalog
from .cubie import SOLVED, State, apply, apply_move, compose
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

    for core in sorted(set(_cores(base, cyclic=True))):
        core_state = apply(SOLVED, core)
        retain(core, core_state)
        for one, one_state in _conjugates(core_state, core):
            retain(one, one_state)
            # Adjacent turns of one face are covered by the shorter setups.
            for two, two_state in _conjugates(one_state, one, skip_face=one[0][0]):
                retain(two, two_state)

    # Spend the third setup turn on rare edge actions. Alpha needs two
    # distinct full actions per key; every pure witness fixes all corners.
    target = 2 if source == "alpha" else 1
    grouped = defaultdict(list)
    for state, word in by_action.items():
        grouped[state.ep, state.eo].append((state, word))
    counts = {key: len(group) for key, group in grouped.items()}
    for group in grouped.values():
        example = group[0][0]
        for token, move, undo in _SETUP_TURNS:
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
