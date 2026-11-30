"""Check saved v0.3–v0.5 solutions, selection guarantees and per-method summaries."""

import json
from collections import Counter
from itertools import chain
from math import ceil
from pathlib import Path
from random import Random
from statistics import mean, median

from acm.cubie import EDGES, SOLVED, State, random_state
from acm.stickers import replay
from .contracts import require


ROOT = Path(__file__).resolve().parents[1] / "results"
SOLVED_EDGES = (SOLVED.ep, SOLVED.eo)


def check_solution(initial, record):
    state = initial
    trace = [(state.ep, state.eo)]
    edge, corner = ([word.split() for word in record[field]] for field in ("phase_e", "phase_c"))
    for word in edge:
        state = replay(state, word)
        trace.append((state.ep, state.eo))
    require(trace[-1] == SOLVED_EDGES, "incomplete cross")
    for word in corner:
        state = replay(state, word)
        require((state.ep, state.eo) == SOLVED_EDGES, "broken cross after C macro")
    require(state == SOLVED, "unsolved final state")
    e, c = sum(map(len, edge)), sum(map(len, corner))
    halves = sum(turn.endswith("2") for word in chain(edge, corner) for turn in word)
    require((e, c, e + c, e + c + halves) ==
            tuple(record[key] for key in ("e_htm", "c_htm", "htm", "qtm")), "wrong move count")
    return trace


def check_policy(row, methods, traces):
    if "lookahead" in methods:
        reference = methods["baseline"]
        require(all(trace == traces["baseline"] for trace in traces.values()), "route changed")
        equal = methods["equal_cost"]
        require([len(w.split()) for w in equal["phase_e"]] ==
                [len(w.split()) for w in reference["phase_e"]], "unequal E macro")
        require(methods["with_pure"]["htm"] <= methods["lookahead"]["htm"] <=
                min(equal["htm"], methods["edge_only"]["htm"]), "beam fallback")
        require(equal["htm"] <= reference["htm"], "equal-cost fallback")
    if "portfolio" in methods:
        best = min(("baseline", "fixed", "dynamic"), key=lambda k: methods[k]["htm"])
        require(methods["portfolio"] == methods[best], "portfolio cost or tie break")
        fixed = traces["fixed"]
        require(row["fixed_dynamic_edges_differ"] == (fixed != traces["dynamic"]), "route identity")
        d = [i for i, name in enumerate(EDGES) if "D" in name]
        middle = [i for i, name in enumerate(EDGES) if "D" not in name and "U" not in name]
        for label, slots in (("d", d), ("d_middle", d + middle), ("all_edges", range(12))):
            complete = [all(ep[i] == i and eo[i] == 0 for i in slots) for ep, eo in fixed]
            cut = row["fixed_boundaries"][label]
            require(0 <= cut < len(fixed) and complete == [i >= cut for i in range(len(fixed))],
                    f"invalid fixed checkpoint {label}")


def check_summary(records, summary):
    require(summary["verified"] == len(records), "verified count")
    for key, published in summary["mean"].items():
        require(mean(row[key] for row in records) == published, f"mean {key}")
    htm = sorted(row["htm"] for row in records)
    stats = {"min": htm[0], "median": median(htm), "p90": htm[ceil(.90 * len(htm)) - 1],
             "p95": htm[ceil(.95 * len(htm)) - 1], "max": htm[-1],
             "at_most_60": sum(x <= 60 for x in htm)}
    for key, published in summary["htm"].items():
        require(published == stats[key], key)


def main():
    folders = [ROOT / split / method for split in ("development", "evaluation")
               for method in ("base", "cyclic", "frames")]
    folders += [ROOT / suite / split for suite in ("selection", "routes")
                for split in ("development", "evaluation")]
    datasets = {}
    counts = Counter()
    for folder in folders:
        summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        rows = [json.loads(s) for s in (folder / "cases.jsonl").read_text(encoding="utf-8").splitlines()]
        require(len(rows) == summary["count"] == summary["verified"], "archive size")
        rng = Random(summary["seed"])
        states = []
        samples = {}
        for index, row in enumerate(rows, 1):
            state = State(**{k: tuple(v) for k, v in row["state"].items()})
            require(row["index"] == index and row["case_seed"] == rng.getrandbits(53), "seed stream")
            require(state == random_state(Random(row["case_seed"])), "sample reconstruction")
            state.validate()
            states.append(state)
            methods = row["methods"] if "methods" in row else {summary["method"]: row}
            traces = {name: check_solution(state, record) for name, record in methods.items()}
            check_policy(row, methods, traces)
            counts["solutions"] += len(methods)
            for name, record in methods.items():
                counts["E macros"] += len(record["phase_e"])
                counts["C macros"] += len(record["phase_c"])
                samples.setdefault(name, []).append(record)
        for name, samples_for_method in samples.items():
            stats = summary["methods"][name] if "methods" in summary else summary
            check_summary(samples_for_method, stats)
        require(len(set(states)) == len(rows), "duplicate state within sample")
        previous = datasets.setdefault(summary["seed"], states)
        require(previous == states, "paired sets or ordering differ")
    union = set().union(*datasets.values())
    require(len(union) == sum(map(len, datasets.values())), "distinct seeds share a state")
    print(f"{len(folders)} case files, {len(union)} different initial states, {dict(counts)}")


if __name__ == "__main__":
    main()
