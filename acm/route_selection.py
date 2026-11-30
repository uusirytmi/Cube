"""Compare physical-layer order, unconstrained edge order and the v0.4 policy."""
from .cubie import State
from .native import compare_native
from .solver import Phase

ROUTE_LIMIT = 4


def compare_routes(state: State, *, diagnostics=None) -> dict[str, tuple[Phase, Phase]]:
    return compare_native(state, "routes", diagnostics)
