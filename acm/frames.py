"""Solve one physical state in each of the 24 proper orientations."""

from dataclasses import dataclass

from .catalog import rotated_words
from .cubie import CORNERS, EDGES, State
from .reduce import normalized
from .solver import Phase, solve


def _slot_map(names, rename):
    """For each old slot, give its new index and its first sticker's offset."""
    index = {frozenset(name): i for i, name in enumerate(names)}
    mapping = []
    for name in names:
        renamed = name.translate(rename)
        target = index[frozenset(renamed)]
        mapping.append((target, names[target].index(renamed[0])))
    return tuple(mapping)


def _remap(perm, ori, slots, modulus):
    new_perm = [0] * len(perm)
    new_ori = [0] * len(ori)
    for source, piece in enumerate(perm):
        target, slot_offset = slots[source]
        new_piece, piece_offset = slots[piece]
        new_perm[target] = new_piece
        # Rename the slot's faces and the piece's stickers together. Their
        # first stickers can have different offsets in the new conventions.
        new_ori[target] = (ori[source] + slot_offset - piece_offset) % modulus
    return tuple(new_perm), tuple(new_ori)


@dataclass(frozen=True)
class Frame:
    forward: dict
    backward: dict
    corners: tuple
    edges: tuple

    def state(self, state: State) -> State:
        cp, co = _remap(state.cp, state.co, self.corners, 3)
        ep, eo = _remap(state.ep, state.eo, self.edges, 2)
        return State(cp, co, ep, eo)

    def original_words(self, phases: tuple[Phase, Phase]) -> tuple[Phase, Phase]:
        def restore(phase):
            return tuple(tuple(turn.translate(self.backward) for turn in word) for word in phase)
        return restore(phases[0]), restore(phases[1])


def _frames():
    faces = "URFDLB"
    for names in rotated_words(tuple(faces)):
        rotated = "".join(names)
        forward = str.maketrans(faces, rotated)
        backward = str.maketrans(rotated, faces)
        yield Frame(forward, backward, _slot_map(CORNERS, forward), _slot_map(EDGES, forward))


FRAMES = tuple(_frames())


def best_frame_solution(state: State) -> tuple[Frame, tuple[Phase, Phase]]:
    """Return the winning frame and raw macros expressed in that frame."""
    best_length = None
    for frame in FRAMES:  # identity first; ties retain the first candidate
        phases = solve(frame.state(state), cyclic=True)
        # Renaming faces preserves the number of turns after simplification.
        length = sum(len(normalized(word)) for phase in phases for word in phase)
        if best_length is None or length < best_length:
            best_length = length
            best_frame, best_phases = frame, phases
    return best_frame, best_phases


def solve_frames(state: State) -> tuple[Phase, Phase]:
    """Return raw macros of the candidate with least macro-normalized HTM."""
    frame, phases = best_frame_solution(state)
    return frame.original_words(phases)
