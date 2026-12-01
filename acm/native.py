"""A persistent Rust solver for the original Python APIs (one serialized pipe per process)."""
import json
import os
from multiprocessing.util import Finalize
from pathlib import Path
from shutil import which
import subprocess
from threading import Lock

from .cubie import MOVES

ROOT = Path(__file__).resolve().parents[1]
ROUTE_METHODS = ("baseline", "fixed", "dynamic", "portfolio")
ROUTE_COUNTER_KEYS = tuple(
    f"{arm}_{key}" for arm in ("fixed", "dynamic")
    for key in ("expanded", "corner_solves", "decisions", "position_candidates", "flip_candidates", "routes")
)
ROUTE_TIMING_KEYS = ("baseline_seconds", "fixed_seconds", "dynamic_seconds")
_lock = Lock()
_process = None
_finalizer = None


def binary():
    name = "acm-cube.exe" if os.name == "nt" else "acm-cube"
    if override := os.getenv("ACM_CUBE_BIN"):
        return Path(override).resolve(strict=True)
    target = ROOT / os.getenv("CARGO_TARGET_DIR", "target")
    path = target / "release" / name
    inputs = (ROOT / "Cargo.toml", ROOT / "Cargo.lock", ROOT / "field-study/cases.csv",
              ROOT / "field-study/route-cases.csv", *(ROOT / "src").rglob("*"))
    compiled = path.stat().st_mtime_ns if path.is_file() else -1
    if any(p.is_file() and p.stat().st_mtime_ns > compiled for p in inputs):
        cargo = which("cargo")
        if not cargo:
            raise RuntimeError("Build this checkout with cargo build --release --locked, or set ACM_CUBE_BIN")
        subprocess.run([cargo, "build", "--release", "--locked"], cwd=ROOT, check=True)
    return path


def _close(*, inherited=False):
    global _process
    if _process is not None:
        try:
            _process.stdin.close()
        except BrokenPipeError:
            pass
        _process.stdout.close()
        if inherited:
            # waitpid(WNOHANG) sees ECHILD for the parent's worker. This also
            # releases the copied Popen object's process bookkeeping.
            _process.poll()
        else:
            _process.wait()
        _process = None


def _after_fork():
    # Close only this process's duplicate pipe ends. The parent owns the child.
    global _finalizer
    _close(inherited=True)
    _finalizer = None
    _lock.release()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(before=_lock.acquire, after_in_parent=_lock.release, after_in_child=_after_fork)


def request(state, command, *args):
    global _process, _finalizer
    state.validate()
    encoded = ''.join(format(i, 'x') for a in (state.cp, state.co, state.ep, state.eo) for i in a)
    with _lock:
        if _process is None or _process.poll() is not None:
            _close()
            _process = subprocess.Popen([binary(), "serve"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, encoding="utf-8", bufsize=1)
        if _finalizer is None:
            # multiprocessing workers can bypass ordinary atexit handlers.
            _finalizer = Finalize(None, _close, exitpriority=1)
        _process.stdin.write(json.dumps([command, encoded, args]) + '\n')
        response = _process.stdout.readline()
        if not response:
            raise RuntimeError(f"Rust solver exited during {command} (exit {_process.wait()})")
    answer = json.loads(response)
    if isinstance(answer, dict) and "error" in answer:
        raise ValueError(answer["error"])
    return answer


def phase(data):
    return tuple(tuple(MOVES[i] for i in word) for word in data)


def phases(data):
    return phase(data[0]), phase(data[1])


def compare_native(state, command, diagnostics=None, pure=True):
    methods, counts, seconds = request(state, command, pure)
    if command == "routes":
        names, count_keys, timing_keys = ROUTE_METHODS, ROUTE_COUNTER_KEYS, ROUTE_TIMING_KEYS
    else:
        names = ("baseline", "edge_only", "equal_cost", "lookahead", "with_pure")
        count_keys = ("expanded", "corner_solves")
        timing_keys = ("baseline_seconds", "selection_seconds", "pure_seconds")
    if diagnostics is not None:
        diagnostics.update((k, counts[k]) for k in count_keys)
        diagnostics.update((k, seconds[k]) for k in timing_keys)
    return {name: phases(methods[name]) for name in names if name in methods}
