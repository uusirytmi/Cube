"""Fixed-centre 3×3 cube in Kociemba's cubie coordinates.

Each slot holds a piece index and its orientation. In the ordered face names
below, orientation tells where the piece's first sticker sits in that slot.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from random import Random


CORNERS = ("URF", "UFL", "ULB", "UBR", "DFR", "DLF", "DBL", "DRB")
EDGES = ("UR", "UF", "UL", "UB", "DR", "DF", "DL", "DB", "FR", "FL", "BL", "BR")


@dataclass(frozen=True, slots=True)
class State:
    cp: tuple[int, ...]
    co: tuple[int, ...]
    ep: tuple[int, ...]
    eo: tuple[int, ...]

    def __post_init__(self):
        # Accept coordinates decoded from JSON without retaining mutable aliases.
        if not all(type(v) is tuple for v in (self.cp, self.co, self.ep, self.eo)):
            for key in ("cp", "co", "ep", "eo"):
                value = getattr(self, key)
                if isinstance(value, list):
                    object.__setattr__(self, key, tuple(value))
                elif not isinstance(value, tuple):
                    raise ValueError("coordinates must be tuples or lists")

    def validate(self) -> None:
        """Reject coordinates outside the fixed-centre cube group at public boundaries."""
        for permutation, orientations, size, modulus in (
            (self.cp, self.co, 8, 3), (self.ep, self.eo, 12, 2),
        ):
            if (len(permutation) != size or any(type(i) is not int for i in permutation)
                    or set(permutation) != set(range(size))):
                raise ValueError("invalid piece permutation")
            if (len(orientations) != size or any(type(i) is not int or not 0 <= i < modulus for i in orientations)
                    or sum(orientations) % modulus):
                raise ValueError("invalid piece orientations")
        if _parity(self.cp) != _parity(self.ep):
            raise ValueError("permutation parities disagree")


SOLVED = State(tuple(range(8)), (0,) * 8, tuple(range(12)), (0,) * 12)

# For each clockwise face turn, read the source of each destination slot and
# add the orientation change listed for the destination.
_QUARTER = {
    "U": State(
        (3, 0, 1, 2, 4, 5, 6, 7), (0,) * 8,
        (3, 0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11), (0,) * 12,
    ),
    "R": State(
        (4, 1, 2, 0, 7, 5, 6, 3), (2, 0, 0, 1, 1, 0, 0, 2),
        (8, 1, 2, 3, 11, 5, 6, 7, 4, 9, 10, 0), (0,) * 12,
    ),
    "F": State(
        (1, 5, 2, 3, 0, 4, 6, 7), (1, 2, 0, 0, 2, 1, 0, 0),
        (0, 9, 2, 3, 4, 8, 6, 7, 1, 5, 10, 11), (0, 1, 0, 0, 0, 1, 0, 0, 1, 1, 0, 0),
    ),
    "D": State(
        (0, 1, 2, 3, 5, 6, 7, 4), (0,) * 8,
        (0, 1, 2, 3, 5, 6, 7, 4, 8, 9, 10, 11), (0,) * 12,
    ),
    "L": State(
        (0, 2, 6, 3, 4, 1, 5, 7), (0, 1, 2, 0, 0, 2, 1, 0),
        (0, 1, 10, 3, 4, 5, 9, 7, 8, 2, 6, 11), (0,) * 12,
    ),
    "B": State(
        (0, 1, 3, 7, 4, 5, 2, 6), (0, 0, 1, 2, 0, 0, 2, 1),
        (0, 1, 2, 11, 4, 5, 6, 10, 8, 9, 3, 7), (0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 1),
    ),
}


def compose(state: State, turn: State) -> State:
    """Apply the transformation represented by turn after state."""
    return State(
        tuple(state.cp[i] for i in turn.cp),
        tuple((state.co[i] + delta) % 3 for i, delta in zip(turn.cp, turn.co)),
        tuple(state.ep[i] for i in turn.ep),
        tuple(state.eo[i] ^ delta for i, delta in zip(turn.ep, turn.eo)),
    )


_TURNS = {}
_INVERSE = {}
for face, quarter in _QUARTER.items():
    half = compose(quarter, quarter)
    _TURNS.update({face: quarter, face + "2": half, face + "'": compose(half, quarter)})
    _INVERSE.update({face: face + "'", face + "2": face + "2", face + "'": face})

MOVES = tuple(_TURNS)


def apply_move(state: State, token: str) -> State:
    """Apply a face turn such as U, R2 or F'."""
    try:
        turn = _TURNS[token]
    except KeyError:
        raise ValueError(f"unknown move {token!r}") from None
    return compose(state, turn)


def apply(state: State, tokens: Iterable[str] | str) -> State:
    """Apply tokens in reading order. An empty sequence leaves state intact."""
    for move in tokens.split() if isinstance(tokens, str) else tokens:
        state = apply_move(state, move)
    return state


def inverse(tokens: Iterable[str] | str) -> tuple[str, ...]:
    """Return the reverse sequence of inverse face turns."""
    sequence = tokens.split() if isinstance(tokens, str) else tuple(tokens)
    try:
        return tuple(_INVERSE[move] for move in reversed(sequence))
    except KeyError as exc:
        raise ValueError(f"unknown move {exc.args[0]!r}") from None


def _parity(permutation: list[int]) -> int:
    return sum(a > b for i, a in enumerate(permutation) for b in permutation[i + 1:]) % 2


def random_state(rng: Random) -> State:
    """Sample uniformly over legal fixed-centre states using the supplied RNG."""
    cp = list(range(8))
    ep = list(range(12))
    rng.shuffle(cp)
    rng.shuffle(ep)
    # A fixed transposition pairs each wrong-parity permutation with exactly
    # one right-parity permutation, preserving uniformity within this class.
    if _parity(cp) != _parity(ep):
        ep[0], ep[1] = ep[1], ep[0]
    co = [rng.randrange(3) for _ in range(7)]
    eo = [rng.randrange(2) for _ in range(11)]
    co.append(-sum(co) % 3)
    eo.append(sum(eo) % 2)
    return State(tuple(cp), tuple(co), tuple(ep), tuple(eo))
