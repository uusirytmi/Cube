"""Adversarial fixed-order edge cases replayed using geometric stickers."""

import unittest
from dataclasses import replace
from itertools import combinations, permutations, product

from acm.cubie import EDGES, SOLVED
from acm.routes import edge_routes
from acm.stickers import replay


WHITE = tuple(i for i, name in enumerate(EDGES) if "D" in name)
YELLOW = tuple(i for i, name in enumerate(EDGES) if "U" in name)
MIDDLE = tuple(i for i, name in enumerate(EDGES) if "D" not in name and "U" not in name)


class FixedOrderEdgeTests(unittest.TestCase):
    def check_fixed(self, initial):
        routes = edge_routes(initial, fixed=True)
        self.assertTrue(routes)
        for route in routes:
            state = initial
            white, middle, yellow = route.checkpoints
            self.assertTrue(0 <= white <= middle <= yellow == len(route.edge))
            stages = ((white, WHITE), (middle, WHITE + MIDDLE),
                      (yellow, WHITE + MIDDLE + YELLOW))
            for i in range(len(route.edge) + 1):
                if i:
                    state = replay(state, route.edge[i - 1])
                for checkpoint, slots in stages:
                    complete = all(state.ep[pos] == pos and state.eo[pos] == 0 for pos in slots)
                    self.assertEqual(complete, i >= checkpoint)

    def test_every_yellow_layer_state_with_white_and_middle_complete(self):
        # 4! permutations × 8 even-flip patterns. An odd permutation of these
        # four edges is legal when two arbitrary corners are also exchanged.
        for arrangement in permutations(YELLOW):
            ep = list(SOLVED.ep)
            for pos, piece in zip(YELLOW, arrangement):
                ep[pos] = piece
            parity = sum(a > b for a, b in combinations(arrangement, 2)) % 2
            cp = (1, 0, *SOLVED.cp[2:]) if parity else SOLVED.cp
            for flips in product((0, 1), repeat=4):
                if sum(flips) % 2:
                    continue
                eo = list(SOLVED.eo)
                for pos, flip in zip(YELLOW, flips):
                    eo[pos] = flip
                with self.subTest(arrangement=arrangement, flips=flips):
                    state = replace(SOLVED, cp=cp, ep=tuple(ep), eo=tuple(eo))
                    self.check_fixed(state)

    def test_two_flipped_edges_in_every_pair_of_slots(self):
        for a, b in combinations(range(len(EDGES)), 2):
            eo = list(SOLVED.eo)
            eo[a] = eo[b] = 1
            with self.subTest(pair=(EDGES[a], EDGES[b])):
                self.check_fixed(replace(SOLVED, eo=tuple(eo)))

    def test_single_edge_swap_with_matching_corner_parity(self):
        for a, b in combinations(range(len(EDGES)), 2):
            ep = list(SOLVED.ep)
            ep[a], ep[b] = ep[b], ep[a]
            state = replace(SOLVED, ep=tuple(ep), cp=(1, 0, *SOLVED.cp[2:]))
            with self.subTest(pair=(EDGES[a], EDGES[b])):
                self.check_fixed(state)
