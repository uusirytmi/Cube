"""Time fresh single-worker CLI processes on the same seeded workload."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter


def measure(command, cwd, output, seed, count):
    start = perf_counter()
    result = subprocess.run(
        [*command, "--seed", str(seed), "--count", str(count), "--workers", "1", "--output", str(output)],
        cwd=cwd, stdout=subprocess.PIPE, check=True,
    )
    wall = perf_counter() - start  # Includes startup, independent replay, summaries and both output files.
    saved = json.loads((output / "summary.json").read_text())
    if json.loads(result.stdout) != saved:
        raise ValueError("stdout differs from the summary file")
    digest = hashlib.sha256((output / "cases.jsonl").read_bytes()).hexdigest()
    return wall, digest, saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True, help="checkout of the Python baseline")
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=90473261)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if min(args.repeat, args.count) < 1:
        parser.error("repeat and count must be positive")
    repo = Path(__file__).resolve().parents[1]
    exe = repo / "target/release" / ("acm-cube.exe" if sys.platform == "win32" else "acm-cube")
    py = [sys.executable, "-m", "acm.route_benchmark"]
    implementations = [("v0.5", py, args.reference.resolve()), ("rust", [exe, "benchmark"], repo),
                       ("python_api", py, repo)]
    data = {name: [] for name, *_ in implementations}
    expected_digest = expected_metrics = None
    with tempfile.TemporaryDirectory() as temp:
        for rep in range(args.repeat):
            for name, command, cwd in (reversed(implementations) if rep % 2 else implementations):
                out = Path(temp) / f"{rep}-{name}"
                wall, digest, summary = measure(command, cwd, out, args.seed, args.count)
                metrics = {k: summary[k] for k in ("seed", "count", "verified", "methods", "paired_htm",
                           "ci", "fixed_boundaries_verified", "mean_fixed_boundary_macro_index",
                           "fixed_dynamic_edges_differ", "diagnostics")}
                if expected_digest is None:
                    expected_digest, expected_metrics = digest, metrics
                elif (digest, metrics) != (expected_digest, expected_metrics):
                    raise ValueError(f"{name} disagrees with the first run")
                data[name].append(wall)
    print(json.dumps({"seed": args.seed, "count": args.count, "workers": 1, "sha256": expected_digest,
                      "wall_seconds": data, "median_seconds": {k: statistics.median(v) for k,v in data.items()}}, indent=2))


if __name__ == "__main__":
    main()
