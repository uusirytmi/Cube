"""Re-run the archived v0.5 route benchmarks and require identical results.

Each split is solved again by the release binary. Its cases.jsonl must match the
archive byte for byte, and its summary may differ only in run-time fields.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results" / "routes"
SPLITS = {"development": (20261128, 100), "evaluation": (90473261, 1000)}
VOLATILE = {"elapsed_seconds", "workers", "worker_seconds_sum", "backend", "python"}


def main():
    exe = ROOT / "target" / "release" / ("acm-cube.exe" if sys.platform == "win32" else "acm-cube")
    if not exe.is_file():
        sys.exit("build first: cargo build --release --locked")
    failures = []
    with tempfile.TemporaryDirectory() as temp:
        for split, (seed, count) in SPLITS.items():
            output = Path(temp) / split
            subprocess.run([exe, "benchmark", "--seed", str(seed), "--count", str(count),
                            "--workers", "2", "--output", output],
                           check=True, stdout=subprocess.DEVNULL)
            saved = ARCHIVE / split
            if (output / "cases.jsonl").read_bytes() != (saved / "cases.jsonl").read_bytes():
                failures.append(f"{split}: cases.jsonl differs")
            fresh, archived = (json.loads((folder / "summary.json").read_text(encoding="utf-8"))
                               for folder in (output, saved))
            changed = sorted(k for k in fresh.keys() | archived.keys()
                             if k not in VOLATILE and fresh.get(k) != archived.get(k))
            if changed:
                failures.append(f"{split}: summary differs in {changed}")
            print(f"{split}: seed {seed}, {count} states checked")
    if failures:
        sys.exit("\n".join(failures))


if __name__ == "__main__":
    main()
