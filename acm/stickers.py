"""Independent geometric replay on the 48 movable stickers of a 3×3 cube."""

from collections.abc import Iterable

from .cubie import CORNERS, EDGES, State


# x points right, y up, and z toward the front face. A sticker is identified
# by its cubie's position and the outward normal of the sticker itself.
NORMAL = {
    "R": (1, 0, 0), "L": (-1, 0, 0),
    "U": (0, 1, 0), "D": (0, -1, 0),
    "F": (0, 0, 1), "B": (0, 0, -1),
}


def _position(slot):
    return tuple(map(sum, zip(*(NORMAL[face] for face in slot))))


_STICKERS = tuple(
    (_position(slot), NORMAL[face])
    for slot in (*CORNERS, *EDGES)
    for face in slot
)
_INDEX = {sticker: i for i, sticker in enumerate(_STICKERS)}


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _clockwise(vector, axis):
    # Right-hand rotation by −90° around the outward normal.
    x, y, z = vector
    a, b, c = axis
    along = _dot(vector, axis)
    return (
        along * a + y * c - z * b,
        along * b + z * a - x * c,
        along * c + x * b - y * a,
    )


def _turn(face, quarters):
    axis = NORMAL[face]
    sources = [0] * len(_STICKERS)
    for source, (position, normal) in enumerate(_STICKERS):
        if _dot(position, axis) == 1:
            for _ in range(quarters):
                position = _clockwise(position, axis)
                normal = _clockwise(normal, axis)
        sources[_INDEX[position, normal]] = source
    return tuple(sources)


_TURNS = {
    face + suffix: _turn(face, quarters)
    for face in NORMAL
    for quarters, suffix in ((1, ""), (2, "2"), (3, "'"))
}


def _encode(names, perm, ori):
    # The cubie's first sticker occupies index 'orientation' at the slot.
    return [
        names[piece][(i - orientation) % len(names[piece])]
        for piece, orientation in zip(perm, ori)
        for i in range(len(names[piece]))
    ]


_CORNER_IDS = {frozenset(name): i for i, name in enumerate(CORNERS)}
_EDGE_IDS = {frozenset(name): i for i, name in enumerate(EDGES)}


def _decode(colors, names, ids):
    size = len(names[0])
    permutation = []
    orientation = []
    for offset in range(0, len(colors), size):
        stickers = colors[offset:offset + size]
        piece = ids[frozenset(stickers)]
        permutation.append(piece)
        orientation.append(stickers.index(names[piece][0]))
    return tuple(permutation), tuple(orientation)


def replay(state: State, tokens: str | Iterable[str]) -> State:
    """Encode a legal state as sticker colors, turn faces, and decode it."""
    colors = _encode(CORNERS, state.cp, state.co) + _encode(EDGES, state.ep, state.eo)
    for token in tokens.split() if isinstance(tokens, str) else tokens:
        try:
            sources = _TURNS[token]
        except KeyError:
            raise ValueError(f"Invalid face turn: {token!r}") from None
        colors = [colors[source] for source in sources]

    boundary = 3 * len(CORNERS)
    cp, co = _decode(colors[:boundary], CORNERS, _CORNER_IDS)
    ep, eo = _decode(colors[boundary:], EDGES, _EDGE_IDS)
    return State(cp, co, ep, eo)
