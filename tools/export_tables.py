"""Regenerate the Rust witness tables from the v0.5 ACM model.

Reference commit: 09090596d4b0f2d91e776f84f8f41f391c60cd2c (uusirytmi/Cube).
Pass --reference PATH to use a separate checkout of that revision.
"""

import argparse
import struct
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "src" / "data"


def export(reference):
    sys.path.insert(0, str(reference))
    from acm.catalog import catalog
    from acm.cubie import MOVES
    from acm.edge_candidates import edge_candidates

    ids = {move: i for i, move in enumerate(MOVES)}

    def write_word(buffer, word, pure=False):
        if not 0 < len(word) < 128:
            raise ValueError("invalid macro length")
        buffer.append(len(word) + (128 if pure else 0))
        buffer.extend(ids[move] for move in word)

    # Binary v1: little-endian u16 counts and one-byte move IDs. Preserve the
    # reference's dictionary order: several exact ties pick the first witness.
    cycles = bytearray(b"ACMC\x01")
    for phase in ("E", "C"):
        for cyclic in (False, True):
            words = catalog(phase, cyclic=cyclic)
            cycles.extend(struct.pack("<H", len(words)))
            for word in words.values():
                write_word(cycles, word)

    groups = edge_candidates(include_pure=True)
    variants = bytearray(b"ACME\x01")
    variants.extend(struct.pack("<H", len(groups)))
    for candidates in groups.values():
        variants.extend(struct.pack("<H", len(candidates)))
        for candidate in candidates:
            write_word(variants, candidate.word, pure=candidate.source == "singmaster")
    return {"cycles.bin": cycles, "edge_candidates.bin": variants}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true", help="compare without modifying the checked-in data")
    opts = parser.parse_args()
    for name, data in export(opts.reference.resolve()).items():
        target = DEST / name
        if opts.check:
            if not target.exists() or target.read_bytes() != data:
                parser.exit(1, f"table differs from the reference: {name}\n")
        else:
            DEST.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        print(f"{name}  {len(data)} bytes")
