"""Fast ranking of Phase E boundaries and constructive Phase C replay."""

from functools import cache

from .cubie import SOLVED, State
from .solver import Phase, _orient, _place


@cache
def _cycles(cp: tuple[int, ...]):
    """Separate the odd and even cycles of a legal corner permutation."""
    odd, even = [], []
    seen = [False] * 8
    for start in range(8):
        if seen[start]:
            continue
        cycle = []
        i = start
        while not seen[i]:
            cycle.append(i)
            seen[i] = True
            i = cp[i]
        (odd if len(cycle) % 2 else even).append(tuple(cycle))
    return tuple(odd), tuple(even)


@cache
def _repair_groups(ones: int, twos: int, even: tuple[int, ...]) -> int:
    # Two even-length cycles can be joined when placing their pieces. Try
    # every pairing (there are at most four even cycles) and pool their twists.
    if even:
        first = even[0]
        best = 8
        for i in range(1, len(even)):
            twist = (first + even[i]) % 3
            rest = even[1:i] + even[i + 1:]
            best = min(best, _repair_groups(ones + (twist == 1), twos + (twist == 2), rest))
        return best

    # A zero-sum residual partitions into opposite pairs and equal triples.
    # Using as few pairs as possible minimizes the number of groups.
    pairs = ones % 3  # ones ≡ twos (mod 3) for legal inputs
    return pairs + (ones + twos - 2 * pairs) // 3


def corner_score(cp: tuple[int, ...], co: tuple[int, ...]) -> int:
    """Estimate Phase C HTM on legal post-cross corners. Lower scores rank first.

    A cycle's twist is the sum of its slot orientations modulo three. Estimate
    the cost of placing odd cycles individually and even cycles in pairs, then
    repairing the residual twists. The weights approximate normalized cyclic
    catalog words. This is a ranking heuristic, not a lower bound on HTM.
    """
    odd, even = _cycles(cp)
    odd_twists = [sum(co[i] for i in cycle) % 3 for cycle in odd]
    even_twists = tuple(sum(co[i] for i in cycle) % 3 for cycle in even)
    placements = (8 - len(odd)) // 2
    repairs = _repair_groups(odd_twists.count(1), odd_twists.count(2), even_twists)
    return 9 * placements + 16 * repairs


def solve_corners(state: State, *, cyclic: bool = False) -> Phase:
    """Return the solver's Phase C macros for a legal state with all edges solved."""
    if state.ep != SOLVED.ep or state.eo != SOLVED.eo:
        raise ValueError("Phase C requires all edges in their solved positions and orientations")
    placed, words = _place(state, "C", cyclic)
    return tuple(words) + _orient(placed.co, "C", cyclic)
