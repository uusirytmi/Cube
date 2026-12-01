"""Witness words for every oriented edge or corner three-cycle."""

from collections import deque
from functools import cache

from .cubie import MOVES, SOLVED, State, apply, apply_move, compose, inverse


ALPHA = ("U'", "R", "U", "R'")
BETA = ("R'", "D", "R", "U", "R'", "D'", "R", "U'")
Effect = tuple[tuple[int, ...], tuple[int, ...]]
Word = tuple[str, ...]
_SETUP_TURNS = tuple((m, apply_move(SOLVED, m), inverse((m,))[0]) for m in MOVES)


def rotated_words(word: Word):
    # These two perpendicular quarter turns generate all 24 proper rotations.
    # A rotation renames the face of each turn and preserves its direction.
    faces = "URFDLB"
    rotations = (str.maketrans("UFDB", "FDBU"), str.maketrans("FRBL", "RBLF"))
    frames = deque([faces])
    seen = {faces}
    while frames:
        frame = frames.popleft()
        rename = str.maketrans(faces, frame)
        yield tuple(turn.translate(rename) for turn in word)
        for rotation in rotations:
            rotated = frame.translate(rotation)
            if rotated not in seen:
                seen.add(rotated)
                frames.append(rotated)


def _effect(state: State, phase: str) -> Effect:
    return (state.ep, state.eo) if phase == "E" else (state.cp, state.co)


def _cores(base: Word, cyclic: bool):
    # If base = A B, its shift B A = A⁻¹ base A has the same length.
    for start in range(len(base) if cyclic else 1):
        shifted = base[start:] + base[:start]
        for word in rotated_words(shifted):
            yield word
            yield inverse(word)


def _conjugates(state: State, word: Word, *, skip_face=None):
    """Wrap a witness in one setup turn and its inverse, in MOVES order."""
    for move, turn, undo in _SETUP_TURNS:
        if move[0] != skip_face:
            yield (move, *word, undo), apply_move(compose(turn, state), undo)


@cache
def catalog(phase: str, cyclic: bool = False) -> dict[Effect, Word]:
    """Return raw setup + core + inverted setup words, indexed by effect.

    Multi-source BFS minimizes setup length in face turns over the rotated
    cores and their inverses. With cyclic=True, any cyclic shift of the base
    is also a core. In E, two words with the same edge effect have
    the same projected successors even when their corner effects differ.
    """
    if phase not in ("E", "C"):
        raise ValueError("phase must be 'E' or 'C'")
    words: dict[Effect, Word] = {}
    frontier = deque()
    for word in _cores(ALPHA if phase == "E" else BETA, cyclic):
        state = apply(SOLVED, word)
        key = _effect(state, phase)
        if key not in words:
            words[key] = word
            frontier.append((state, word))

    while frontier:
        state, word = frontier.popleft()
        for witness, conjugate in _conjugates(state, word):
            key = _effect(conjugate, phase)
            if key not in words:
                words[key] = witness
                frontier.append((conjugate, witness))
    return words
