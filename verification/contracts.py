"""Finite checks for the local inductive laws, input boundaries and counterexamples."""

import csv
import importlib
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from acm.benchmark import verify
from acm.catalog import BETA
from acm.corner_score import corner_score
from acm.cubie import MOVES, SOLVED, apply, inverse
from acm.frames import FRAMES
from acm.reduce import normalized
from acm.stickers import replay


def require(expression, message):
    if not expression:
        raise AssertionError(message)


def rejects(operation):
    try:
        operation()
    except ValueError:
        return
    raise AssertionError("invalid input was accepted")


def input_contract():
    SOLVED.validate()
    pieces = list(SOLVED.cp)
    decoded = replace(SOLVED, cp=pieces)
    pieces[0] = 7
    require(decoded == SOLVED and hash(decoded) == hash(SOLVED), "mutable coordinates")
    # One in-range but nonphysical defect per legality constraint, plus
    # malformed representations. Duplicate and out-of-range pieces differ.
    malformed = [
        {"cp": SOLVED.cp[:-1]}, {"ep": SOLVED.ep + (0,)},
        {"co": SOLVED.co[:-1]}, {"eo": SOLVED.eo + (0,)},
        {"cp": (1,) + SOLVED.cp[1:]}, {"ep": (-1,) + SOLVED.ep[1:]},
        {"cp": (8,) + SOLVED.cp[1:]}, {"ep": (False,) + SOLVED.ep[1:]},
        {"co": (3,) + SOLVED.co[1:]}, {"eo": (-1,) + SOLVED.eo[1:]},
        {"co": (1,) + SOLVED.co[1:]}, {"eo": (1,) + SOLVED.eo[1:]},
        {"cp": (1, 0) + SOLVED.cp[2:]}, {"ep": None},
    ]
    for fields in malformed:
        rejects(lambda: replace(SOLVED, **fields).validate())
    # Turning and undoing a face used to silently reduce a noncanonical 3
    # to 0. Replay has to reject the input before applying either turn.
    rejects(lambda: verify(replace(SOLVED, co=(3,) + SOLVED.co[1:]), ["U U'"], []))
    return len(malformed)


def local_state(corner, slot, piece, orientation):
    """Make a legal witness containing the specified piece in the specified slot."""
    field, orient, other = ("cp", "co", "ep") if corner else ("ep", "eo", "cp")
    modulus = 3 if corner else 2
    p, o, q = (list(getattr(SOLVED, key)) for key in (field, orient, other))
    if slot != piece:
        p[slot], p[piece] = p[piece], p[slot]
        q[0], q[1] = q[1], q[0]
    o[slot] = orientation
    o[(slot + 1) % len(o)] = -orientation % modulus
    return replace(SOLVED, **{field: tuple(p), orient: tuple(o), other: tuple(q)})


def local_move_contract():
    comparisons = frame_cases = 0
    require(len(FRAMES) == len({tuple(f.forward.items()) for f in FRAMES}) == 24, "frame count")
    for corner, size, radix in ((True, 8, 3), (False, 12, 2)):
        for slot in range(size):
            for piece in range(size):
                for twist in range(radix):
                    s = local_state(corner, slot, piece, twist)
                    s.validate()
                    renamed = [(f, f.state(s)) for f in FRAMES]
                    for turn in MOVES:
                        p = apply(s, (turn,))
                        require(p == replay(s, (turn,)), (corner, slot, piece, twist, turn))
                        p.validate()
                        comparisons += 1
                        for f, initial in renamed:
                            move = turn.translate(f.forward)
                            require(f.state(p) == apply(initial, (move,)), ("frame", turn, move))
                            frame_cases += 1
    return comparisons, frame_cases


def normalization_contract():
    checks = 0
    powers = ("", "", "2", "'")
    for axis in ("UD", "RL", "FB"):
        for a in range(4):
            for b in range(4):
                prefix = tuple(f + powers[p] for f, p in zip(axis, (a, b)) if p)
                for turn in MOVES:
                    word = prefix + (turn,)
                    reduced = normalized(word)
                    require(replay(SOLVED, word) == replay(SOLVED, reduced), word)
                    require(len(reduced) <= len(word) and normalized(reduced) == reduced, word)
                    checks += 1
    # Counting each macro preserves its checkpoint. Flattening across a
    # checkpoint can give a different length even for this two-turn example.
    require(tuple(map(len, (normalized("U"), normalized("U'")))) == (1, 1), "boundary")
    require(normalized("U U'") == (), "flattened")
    return checks


def heuristic_counterexample():
    state = replay(SOLVED, BETA)
    score = corner_score(state.cp, state.co)
    require(replay(state, inverse(BETA)) == SOLVED, "witness does not solve")
    require(score > len(BETA), "the counterexample changed")
    return score, len(BETA)


def study_contracts():
    study = importlib.import_module("field-study.study")
    decisions = study.read_cases()
    rules = [study.assignment(group, trial) for group in range(1, 5) for trial in range(1, 7)]
    for case in (f"C{i}" for i in range(1, 7)):
        for rule in ("優先", "比較"):
            require(rules.count((case, rule)) == 2, (case, rule))
    for file, data, run in (
        ("responses.csv",
         dict(choice="A", decision_s="1", status="decision_timeout"),
         lambda p: study.summarize(p, decisions)),
        ("route-responses.csv",
         dict(case="R1", route="fixed", status="ok", d_s="100", cross_s="10", solved_s="15"),
         study.summarize_routes),
    ):
        with (study.HERE / file).open(encoding="utf-8-sig", newline="") as source:
            header = next(csv.reader(source))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "invalid-synthetic.csv"
            with path.open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=header)
                writer.writeheader()
                writer.writerow(dict(participant_id="fixture", mode="solo", group=1, trial=1, **data))
            with redirect_stdout(StringIO()):
                rejects(lambda: run(path))


def main():
    print("move/slot/piece/orientation cases and their 24 frame checks:", local_move_contract())
    print("axis accumulator/input turn transitions:", normalization_contract())
    print("invalid State examples rejected:", input_contract())
    print("heuristic score and explicit solution HTM:", heuristic_counterexample())
    study_contracts()
    print("field allocation and contradictory observations: checked")


if __name__ == "__main__":
    main()
