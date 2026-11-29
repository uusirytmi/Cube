"""HTM simplification using turns about one axis at a time."""

from collections.abc import Iterable

_AXES = ("UD", "RL", "FB")
_SUFFIXES = ("", "", "2", "'")
_TURNS = {face + _SUFFIXES[power]: (axis, side, power)
          for axis in _AXES for side, face in enumerate(axis) for power in (1, 2, 3)}


def normalized(word: Iterable[str] | str) -> tuple[str, ...]:
    """Combine turns on parallel faces within one macro, keeping axes in order."""
    stack: list[tuple[str, list[int]]] = []
    for token in word.split() if isinstance(word, str) else word:
        try:
            axis, side, power = _TURNS[token]
        except KeyError:
            raise ValueError(f"unknown move {token!r}") from None
        if not stack or stack[-1][0] != axis:
            stack.append((axis, [0, 0]))
        powers = stack[-1][1]
        powers[side] = (powers[side] + power) % 4
        if powers == [0, 0]:
            stack.pop()
    return tuple(face + _SUFFIXES[power]
                 for axis, powers in stack for face, power in zip(axis, powers) if power)
