"""Choose witnesses of fixed edge actions by the corners they leave behind."""

from dataclasses import dataclass
from functools import cache
from time import perf_counter

from .corner_score import corner_score, solve_corners
from .cubie import SOLVED, State, apply, compose
from .edge_candidates import EdgeCandidate, edge_candidates
from .frames import best_frame_solution
from .reduce import normalized
from .solver import Phase, Word

# Search limits are per depth and per macro, measured after normalization.
BEAM_WIDTH = 16
EXTRA_HTM = 2


@cache
def _original(word: Word) -> EdgeCandidate:
    return EdgeCandidate(normalized(word), apply(SOLVED, word), "baseline")


@cache
def _options(word: Word, equal_cost: bool, include_pure: bool) -> tuple[EdgeCandidate, ...]:
    original = _original(word)
    if len(word) == 1:  # the initial parity turn is fixed in every arm
        return (original,)
    variants = edge_candidates(include_pure=include_pure)[original.effect.ep, original.effect.eo]
    length = len(original.word)
    others = []
    for candidate in variants:
        size = len(candidate.word)
        if size > length + EXTRA_HTM:
            break
        if equal_cost and size != length:
            continue
        if candidate.effect != original.effect or size < length:
            others.append(candidate)
    return (original, *others)


def _suffixes(phase: Phase) -> list[State]:
    """The effect of all baseline E macros after the macro at each position."""
    suffix = SOLVED
    result = []
    for word in reversed(phase):
        result.append(suffix)
        suffix = compose(_original(word).effect, suffix)
    return result[::-1]


@dataclass(slots=True)
class Path:
    state: State
    edge: Phase
    cost: int


def _continue(path: Path, candidate: EdgeCandidate) -> Path:
    return Path(compose(path.state, candidate.effect),
                path.edge + (candidate.word,), path.cost + len(candidate.word))


def _beam(initial, phase, suffixes, *, equal_cost, include_pure, counts):
    paths = [Path(initial, (), 0)]
    for word, suffix in zip(phase, suffixes, strict=True):
        candidates = _options(word, equal_cost, include_pure)
        counts["expanded"] += len(paths) * len(candidates)
        distinct = {}
        for path in paths:
            for candidate in candidates:
                child = _continue(path, candidate)
                old = distinct.get(child.state)
                if old is None or child.cost < old.cost:
                    distinct[child.state] = child

        def priority(path):
            # Predict the boundary by completing the unchanged E suffix.
            boundary = compose(path.state, suffix)
            return path.cost + corner_score(boundary.cp, boundary.co), path.cost

        paths = sorted(distinct.values(), key=priority)[:BEAM_WIDTH]
    return paths


def _normalized_cost(phase: Phase) -> int:
    return sum(len(normalized(word)) for word in phase)


def route_finalists(state: State, edge: Phase, counts: dict) -> list[Path]:
    """Original route and the v0.4 +2 beam, in the input's physical frame."""
    original = Path(state, (), 0)
    for word in edge:
        original = _continue(original, _original(word))
    return [original, *_beam(state, edge, _suffixes(edge), equal_cost=False,
                             include_pure=False, counts=counts)]


def _compare(state, *, include_pure, diagnostics):
    started = perf_counter()
    frame, (edge, corner) = best_frame_solution(state)
    baseline_time = perf_counter() - started
    initial = frame.state(state)
    suffixes = _suffixes(edge)
    counts = {"expanded": 0, "corner_solves": 0}

    # All options have the same projected edge action at each depth. At a
    # finished path only its corner coordinates can distinguish boundaries.
    corner_cache = {}
    baseline_path = Path(initial, (), 0)
    shortest_path = baseline_path
    for word in edge:
        baseline_path = _continue(baseline_path, _original(word))
        cheapest = min(_options(word, False, False), key=lambda c: len(c.word))
        shortest_path = _continue(shortest_path, cheapest)
    corner_cache[baseline_path.state] = (corner, _normalized_cost(corner))

    def finish(path):
        if path.state not in corner_cache:
            c_words = solve_corners(path.state, cyclic=True)
            corner_cache[path.state] = c_words, _normalized_cost(c_words)
            counts["corner_solves"] += 1
        c_words, c_cost = corner_cache[path.state]
        return path.cost + c_cost, (path.edge, c_words)

    # Keeping the original as a finalist gives a constructive fallback.
    # Restore the raw baseline for consumers comparing v0.3 byte for byte.
    baseline = (baseline_path.cost + _normalized_cost(corner), (edge, corner))
    shortest = finish(shortest_path)

    def best(fallbacks, *, equal_cost=False, pure=False):
        paths = _beam(initial, edge, suffixes, equal_cost=equal_cost,
                      include_pure=pure, counts=counts)
        return min((*fallbacks, *(finish(path) for path in paths)), key=lambda answer: answer[0])

    equal = best([baseline], equal_cost=True)
    lookahead = best([equal, shortest], equal_cost=False)
    methods = {"baseline": baseline, "edge_only": shortest, "equal_cost": equal, "lookahead": lookahead}
    alpha_end = perf_counter()
    if include_pure:
        methods["with_pure"] = best([lookahead], pure=True)
    ended = perf_counter()
    if diagnostics is not None:
        diagnostics.update(counts, baseline_seconds=baseline_time,
                           selection_seconds=alpha_end - started - baseline_time,
                           pure_seconds=ended - alpha_end)
    return {name: frame.original_words(phases) for name, (_, phases) in methods.items()}


def compare(state: State, *, diagnostics=None) -> dict[str, tuple[Phase, Phase]]:
    """Return the five paired controls and treatments on the winning v0.3 route."""
    return _compare(state, include_pure=True, diagnostics=diagnostics)


def solve_selected(state: State, *, include_pure: bool = False) -> tuple[Phase, Phase]:
    """Solve with α and β, optionally adding the published pure edge three-cycle."""
    modes = _compare(state, include_pure=include_pure, diagnostics=None)
    return modes["with_pure" if include_pure else "lookahead"]
