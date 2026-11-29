"""Compare physical-layer order, unconstrained edge order and the v0.4 solver."""

from time import perf_counter

from .corner_score import solve_corners
from .cubie import State
from .reduce import normalized
from .routes import edge_routes
from .selection import route_finalists, solve_selected
from .solver import Phase


ROUTE_LIMIT = 4


def _length(phase: Phase) -> int:
    return sum(len(normalized(word)) for word in phase)


def _best_order(state: State, *, fixed: bool):
    counts = {"expanded": 0, "corner_solves": 0}
    routes = edge_routes(state, fixed=fixed, limit=ROUTE_LIMIT, diagnostics=counts)
    counts["routes"] = len(routes)
    corner_cache = {}
    best_cost = None
    for route in routes:
        for path in route_finalists(state, route.edge, counts):
            # The routes run in the same physical frame. Identical boundary
            # states have identical C completions, even across different routes.
            if path.state not in corner_cache:
                corner = solve_corners(path.state, cyclic=True)
                corner_cache[path.state] = corner, _length(corner)
                counts["corner_solves"] += 1
            corner, corner_cost = corner_cache[path.state]
            cost = path.cost + corner_cost
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best_solution = path.edge, corner
    return best_solution, counts


def compare_routes(state: State, *, diagnostics=None) -> dict[str, tuple[Phase, Phase]]:
    """Solve all three conditions and return their shortest solution as portfolio."""
    start = perf_counter()
    solutions = {"baseline": solve_selected(state)}
    if diagnostics is not None:
        diagnostics["baseline_seconds"] = perf_counter() - start
    for name in ("fixed", "dynamic"):
        start = perf_counter()
        solution, counts = _best_order(state, fixed=name == "fixed")
        solutions[name] = solution
        if diagnostics is not None:
            diagnostics.update({f"{name}_{k}": v for k, v in counts.items()})
            diagnostics[f"{name}_seconds"] = perf_counter() - start
    solutions["portfolio"] = min(solutions.values(), key=lambda phases: sum(map(_length, phases)))
    return solutions
