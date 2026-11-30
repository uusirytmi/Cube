"""Check constructive subgroup order certificates using only the standard library.

Run from the repository root with python -m verification.group_orders.
The optional --rebuild step uses deterministic Schreier–Sims in SymPy.
"""

import argparse
import json
from math import factorial, prod
from pathlib import Path

from acm.catalog import ALPHA, BETA, rotated_words
from acm.cubie import MOVES
from acm.stickers import _TURNS


CERTIFICATE = Path(__file__).with_name("group_orders.json")
EVEN_EDGES = factorial(12) // 2 * 2**11
CORNERS_AFTER_CROSS = factorial(8) // 2 * 3**7
LEGAL_CUBE = EVEN_EDGES * 2 * CORNERS_AFTER_CROSS


def identity(n):
    return tuple(range(n))


def compose(a, b):
    return tuple(a[j] for j in b)


def inverse(p):
    result = [0] * len(p)
    for i, j in enumerate(p):
        result[j] = i
    return tuple(result)


def decode_slots(points, width):
    """Recover slot sources and orientations from individually labelled stickers."""
    perm, ori = [], []
    for i in range(0, len(points), width):
        slot = points[i:i + width]
        source, first = divmod(slot[0], width)
        expected = tuple(width * source + (first + j) % width for j in range(width))
        if slot != expected:
            raise ValueError("sticker mapping splits or reflects a piece")
        perm.append(source)
        ori.append(-first % width)
    if sorted(perm) != list(range(len(perm))) or sum(ori) % width:
        raise ValueError("invalid piece permutation or orientation sum")
    return perm


def sign(p):
    return sum(a > b for i, a in enumerate(p) for b in p[i + 1:]) % 2


def problems():
    alpha = sorted(rotated_words(ALPHA))
    beta = sorted(rotated_words(BETA))
    return {
        "rotated_alpha_on_edges": (alpha, 24, EVEN_EDGES),
        "rotated_beta_on_all_stickers": (beta, 0, CORNERS_AFTER_CROSS),
        "rotated_alpha_beta_and_U": (alpha + beta + [("U",)], 0, LEGAL_CUBE),
        "ordinary_face_turns": ([(m,) for m in sorted(MOVES)], 0, LEGAL_CUBE),
    }


def generators(name, words, start):
    generators = []
    for word in words:
        full = identity(48)
        for turn in word:
            full = compose(full, _TURNS[turn])
        corners = decode_slots(full[:24], 3)
        edges = decode_slots(tuple(i - 24 for i in full[24:]), 2)
        if sign(corners) != sign(edges) or (start == 24 and sign(edges)):
            raise ValueError("generator violates the required permutation parity")
        if name == "rotated_beta_on_all_stickers" and full[24:] != identity(48)[24:]:
            raise ValueError("beta generator moved an edge sticker")
        p = tuple(point - start for point in full[start:])
        if sorted(p) != list(range(len(p))):
            raise ValueError("projection did not preserve the sticker set")
        generators.append(p)
    return generators


def rebuild():
    from sympy.combinatorics import Permutation, PermutationGroup

    result = {}
    for name, (words, start, expected) in problems().items():
        initial = [Permutation(p) for p in generators(name, words, start)]
        group = PermutationGroup(initial)
        base, strong, programs = group.schreier_sims_incremental(slp_dict=True)
        if group.order() != expected:
            raise ValueError(f"{name}: unexpected order {group.order()}")
        known = initial.copy()
        definitions = []
        for p in strong:
            if p in known:
                continue
            # A positive reference uses this earlier generator, a negative
            # reference its inverse. Indices start at one.
            expression = []
            for factor in programs[p]:
                if factor in known:
                    expression.append(known.index(factor) + 1)
                else:
                    expression.append(-(known.index(~factor) + 1))
            definitions.append(expression)
            known.append(p)
        result[name] = {"base": base, "products": definitions}
    CERTIFICATE.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def check(name, cert, words, start, upper):
    perms = generators(name, words, start)
    degree = len(perms[0])
    base = cert["base"]
    if len(set(base)) != len(base) or any(i not in range(degree) for i in base):
        raise ValueError("invalid stabilizer base")
    for expression in cert["products"]:
        p = identity(degree)
        for ref in expression:
            if not 1 <= abs(ref) <= len(perms):
                raise ValueError("a product referenced an unknown generator")
            factor = perms[abs(ref) - 1]
            p = compose(p, factor if ref > 0 else inverse(factor))
        perms.append(p)

    # These explicit products all belong to the specified group. After each
    # base point keep only products that fix it. They can generate a *proper*
    # subgroup of the stabilizer: the measured orbit still gives a lower bound.
    sizes = []
    for point in base:
        orbit = {point}
        frontier = [point]
        while frontier:
            i = frontier.pop()
            for p in perms:
                if p[i] not in orbit:
                    orbit.add(p[i])
                    frontier.append(p[i])
        sizes.append(len(orbit))
        perms = [p for p in perms if p[point] == point]
    lower = prod(sizes)
    if lower != upper:
        raise ValueError(f"{name}: certified {lower}, combinatorial upper bound {upper}")
    return sizes, lower


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true")
    if parser.parse_args().rebuild:
        rebuild()
    cert = json.loads(CERTIFICATE.read_text(encoding="utf-8"))
    for name, values in problems().items():
        sizes, order = check(name, cert[name], *values)
        print(f"{name} = {order:,}  (orbit sizes {sizes})")


if __name__ == "__main__":
    main()
