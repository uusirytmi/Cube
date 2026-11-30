"""Verify the physical task recipes or summarize anonymous observations."""

import argparse
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
ACTIONS = {"A": "U' R U R'", "B": "U L' U' L"}


def read_cases():
    with (HERE / "cases.csv").open(encoding="utf-8", newline="") as source:
        return {row["case"]: row for row in csv.DictReader(source)}


def assignment(group, trial):
    if group not in (1, 2, 3, 4) or not 1 <= trial <= 6:
        raise ValueError("group は1〜4、trial は1〜6")
    case = trial if group in (1, 2) else 7 - trial
    priority = trial in (1, 4, 5)
    if group in (2, 4):
        priority = not priority
    return f"C{case}", "優先" if priority else "比較"


def verify(cases):
    sys.path.insert(0, str(HERE.parent))
    from acm.cubie import SOLVED, apply, inverse
    from acm.stickers import replay

    for case, row in cases.items():
        for choice, action in {"before": "", **ACTIONS}.items():
            word = row["scramble"].split() + action.split()
            pieces = apply(SOLVED, word)
            stickers = replay(SOLVED, word)
            solved = sum(p == i and o == 0 for i, (p, o) in enumerate(zip(stickers.ep, stickers.eo)))
            key = "before" if not action else f"after_{choice}"
            if pieces != stickers or solved != int(row[key]) or replay(stickers, inverse(word)) != SOLVED:
                raise ValueError(f"{case} {choice}: 盤面または採点値が一致しません")
    with (HERE / "route-cases.csv").open(encoding="utf-8", newline="") as source:
        routes = list(csv.DictReader(source))
    groups = {"d": range(4, 8), "middle": range(8, 12), "u": range(4)}
    for row in routes:
        for order in (("d", "middle", "u"), ("middle", "d", "u")):
            pieces = apply(SOLVED, row["scramble"])
            stickers = replay(SOLVED, row["scramble"])
            finished = []
            for stage in order:
                finished.append(stage)
                pieces = apply(pieces, row[stage])
                stickers = replay(stickers, row[stage])
                for group in finished:
                    if any(stickers.ep[i] != i or stickers.eo[i] for i in groups[group]):
                        raise ValueError(f"{row['case']} {stage}: エッジ未完成")
                if pieces != stickers:
                    raise ValueError(f"{row['case']} {stage}: 盤面不一致")
            if replay(stickers, row["c"]) != SOLVED or apply(pieces, row["c"]) != SOLVED:
                raise ValueError(f"{row['case']}: コーナー未完成")
    print(f"二択{len(cases)}盤面と全体ルート{len(routes)}盤面の両手順を照合しました。")


def optional_time(value):
    if not value:
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("時間は0以上の有限値")
    return number


def summarize(path, cases):
    modes = defaultdict(lambda: {"優先": [], "比較": []})
    groups = {}
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        expected = "participant_id mode group trial choice decision_s execution_s regrips status".split()
        if reader.fieldnames != expected:
            raise ValueError("CSVの見出しは responses.csv と同じ順序を使用してください")
        for row in reader:
            try:
                pid = row["participant_id"].strip()
                group, trial = int(row["group"]), int(row["trial"])
                case, rule = assignment(group, trial)
                mode = row["mode"]
                if mode not in ("solo", "observer"):
                    raise ValueError("modeはsoloまたはobserver")
                if not pid or (pid, trial) in seen or groups.setdefault(pid, (group, mode)) != (group, mode):
                    raise ValueError("参加者記号が空欄、試行が重複、または割付が不一致")
                seen.add((pid, trial))
                status, choice = row["status"], row["choice"]
                if status not in {"ok", "execution_error", "decision_timeout", "execution_timeout", "stop", "setup_error"}:
                    raise ValueError("未定義のstatus")
                if choice not in ("", "A", "B"):
                    raise ValueError("choiceは空欄、A、Bのいずれか")
                decision = optional_time(row["decision_s"])
                execution = optional_time(row["execution_s"])
                turns = int(row["regrips"]) if row["regrips"] else None
                if turns is not None and turns < 0:
                    raise ValueError("持ち替え数は0以上")
                if status == "ok" and not choice:
                    raise ValueError("okの試行は宣言したAまたはBが必要")
                item = cases[case]
                before, after_a, after_b = (int(item[k]) for k in ("before", "after_A", "after_B"))
                correct = after_a > before if rule == "優先" else after_a >= after_b
                expected_choice = "A" if correct else "B"
                gain = int(item["after_" + choice]) - before if choice and status == "ok" else None
                modes[mode][rule].append((pid, status, choice, expected_choice, decision, execution, turns, gain))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"CSV {reader.line_num}行目: {exc}") from exc

    if not seen:
        print("実機記録0件。時間・誤認率・条件差は算出できません。")
        return
    print(f"参加者{len(groups)}人、記録{len(seen)}件。")
    for mode, rules in modes.items():
        print(mode)
        print_rule_summary(rules)


def print_rule_summary(rules):
    decision_by_person = defaultdict(dict)
    for rule, rows in rules.items():
        included = [r for r in rows if r[1] != "setup_error"]
        declared = [r for r in included if r[2]]
        ok = [r for r in included if r[1] == "ok"]
        errors = sum(r[2] != r[3] for r in declared)
        print(f"{rule}: 有効開始{len(included)}件、手順完遂{len(ok)}件、宣言の誤認 {errors}/{len(declared)}、設営ミス{len(rows)-len(included)}件")
        for status in ("execution_error", "decision_timeout", "execution_timeout", "stop"):
            print(f"  {status}: {sum(r[1] == status for r in included)}")
        for label, col in (("認識秒", 4), ("操作秒", 5), ("持ち替え", 6), ("完成エッジ増加数", 7)):
            observed = [r[col] for r in ok if r[col] is not None]
            value = f"{median(observed):g}" if observed else "未観測"
            print(f"  完遂試行の{label} 中央値 {value} (n={len(observed)})")
        times = defaultdict(list)
        for pid, _, _, _, decision, *_ in ok:
            if decision is not None:
                times[pid].append(decision)
        for pid, observed in times.items():
            decision_by_person[pid][rule] = median(observed)
    diffs = [v["比較"] - v["優先"] for v in decision_by_person.values() if len(v) == 2]
    if diffs:
        print(f"両条件で完遂時の認識秒を記録した{len(diffs)}人の個人内認識時間差（比較−優先）の中央値 {median(diffs):g}秒")
    else:
        print("両条件で完遂時の認識秒を記録した参加者0人。個人内の時間差は算出できません。")


def summarize_routes(path):
    times = "first_turn_s d_s middle_s u_s cross_s solved_s stop_s".split()
    counts = "regrips_e regrips_c errors_e errors_c memory_load lookups".split()
    statuses = ("ok", "timeout", "stop", "order_error", "setup_error")
    groups = defaultdict(list)
    participants = {}
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = set("participant_id mode group trial case route status".split() + times + counts[:4])
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("route-responses.csv の見出しを使ってください")
        for row in reader:
            try:
                pid = row["participant_id"].strip()
                group, trial = int(row["group"]), int(row["trial"])
                if group not in (1, 2, 3, 4) or trial not in (1, 2):
                    raise ValueError("groupは1〜4、trialは1〜2")
                mode, case, route = row["mode"], row["case"], row["route"]
                if mode not in ("solo", "observer") or row["status"] not in statuses:
                    raise ValueError("modeまたはstatusが未定義")
                case_number = trial if group < 3 else 3 - trial
                fixed = (trial == 1) == (group in (1, 3))
                if (case, route) != (f"R{case_number}", "fixed" if fixed else "free"):
                    raise ValueError("割付表と盤面・規則が一致しません")
                if not pid or (pid, trial) in seen or participants.setdefault(pid, (mode, group)) != (mode, group):
                    raise ValueError("参加者記号が空欄、試行が重複、または割付が不一致")
                seen.add((pid, trial))
                for key in times:
                    row[key] = optional_time(row[key])
                for key in counts:
                    row[key] = int(row[key]) if row.get(key) else None
                    if row[key] is not None and row[key] < 0:
                        raise ValueError(f"{key}は0以上")
                if row["memory_load"] is not None and not 1 <= row["memory_load"] <= 7:
                    raise ValueError("memory_loadは1〜7")
                if row["status"] == "ok":
                    if row["cross_s"] is None or row["solved_s"] is None or row["solved_s"] < row["cross_s"]:
                        raise ValueError("完遂にはクロスと6面完成の累積秒が必要")
                    row["corner_s"] = row["solved_s"] - row["cross_s"]
                groups[mode, case, route].append(row)
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"CSV {reader.line_num}行目: {exc}") from exc
    if not seen:
        print("全体ルートの実機記録0件。時間・暗記負荷・参照回数・条件差は未測定です。")
        return
    print(f"全体ルート参加者{len(participants)}人、記録{len(seen)}件。")
    for (mode, case, route), rows in sorted(groups.items()):
        valid = [row for row in rows if row["status"] != "setup_error"]
        cross = sum(row["cross_s"] is not None for row in valid)
        print(f"{mode} {case} {route}　有効開始{len(valid)}件、クロス完成{cross}件")
        print("  " + "、".join(f"{s} {sum(r['status'] == s for r in rows)}件" for s in statuses))
        complete = [r for r in valid if r["status"] == "ok"]
        for label, keys, subset in (("完遂時の累積秒", times[:6], complete),
                                    ("完遂時のコーナー秒", ["corner_s"], complete),
                                    ("有効試行の観測回数", counts[:4] + ["lookups"], valid),
                                    ("有効試行の主観評価", ["memory_load"], valid)):
            values = []
            for key in keys:
                observed = [r[key] for r in subset if r[key] is not None]
                item = f"{median(observed):g} (n={len(observed)})" if observed else "未観測"
                values.append(f"{key}={item}")
            print(f"  {label}の中央値　" + "　".join(values))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("verify")
    summary = commands.add_parser("summary")
    summary.add_argument("csv", nargs="?", type=Path, default=HERE / "responses.csv")
    route_summary = commands.add_parser("route-summary")
    route_summary.add_argument("csv", nargs="?", type=Path, default=HERE / "route-responses.csv")
    args = parser.parse_args()
    try:
        if args.action == "verify":
            verify(read_cases())
        elif args.action == "route-summary":
            summarize_routes(args.csv)
        else:
            summarize(args.csv, read_cases())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
