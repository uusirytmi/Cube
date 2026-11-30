//! Physical-study reports. Missing observations stay missing; recipes are separate from responses.
use crate::{parse_word, replay::verified_traces, State};
use csv::ReaderBuilder;
use std::collections::{BTreeSet, HashMap, HashSet};
use std::fmt::Write as _;
use std::fs;

const CASES: &str = include_str!("../field-study/cases.csv");
const ROUTES: &str = include_str!("../field-study/route-cases.csv");
const CHOICE_HEADER: &str =
    "participant_id mode group trial choice decision_s execution_s regrips status";
const TIMES: [&str; 7] = [
    "first_turn_s",
    "d_s",
    "middle_s",
    "u_s",
    "cross_s",
    "solved_s",
    "stop_s",
];
const COUNTS: [&str; 6] = [
    "regrips_e",
    "regrips_c",
    "errors_e",
    "errors_c",
    "memory_load",
    "lookups",
];
const ROUTE_STATUS: [&str; 5] = ["ok", "timeout", "stop", "order_error", "setup_error"];
const CHOICE_STATUS: [&str; 6] = [
    "ok",
    "execution_error",
    "decision_timeout",
    "execution_timeout",
    "stop",
    "setup_error",
];
const RULES: [&str; 2] = ["優先", "比較"];
type Row = HashMap<String, String>;
type ResultS<T> = Result<T, String>;

fn field<'a>(row: &'a Row, key: &str) -> &'a str {
    row.get(key).map(String::as_str).unwrap_or("")
}

fn load_csv<T>(
    bytes: &[u8],
    check_header: impl FnOnce(&[&str]) -> ResultS<()>,
    mut parse_row: impl FnMut(u64, Row) -> ResultS<T>,
) -> ResultS<Vec<T>> {
    let mut reader = ReaderBuilder::new().flexible(true).from_reader(bytes);
    let header = reader.headers().map_err(|e| e.to_string())?.clone();
    check_header(&header.iter().collect::<Vec<_>>())?;
    // Python's csv.line_num points at the last physical line in a quoted record.
    // csv-core may stop just after the CR of a CRLF pair, before counting the LF.
    let mut line_starts = vec![0];
    for (i, &byte) in bytes.iter().enumerate() {
        if byte == b'\n' || (byte == b'\r' && bytes.get(i + 1) != Some(&b'\n')) {
            line_starts.push(i + 1);
        }
    }
    let mut rows = Vec::new();
    let mut record = csv::StringRecord::new();
    while reader.read_record(&mut record).map_err(|e| e.to_string())? {
        let end = reader.position().byte() as usize;
        let line = line_starts.partition_point(|&offset| offset < end) as u64;
        if record.len() != header.len() {
            return Err(format!(
                "CSV {line}行目: CSVのデータ列数が見出しと一致しません"
            ));
        }
        rows.push(
            parse_row(
                line,
                header
                    .iter()
                    .zip(record.iter())
                    .map(|(k, v)| (k.to_owned(), v.to_owned()))
                    .collect(),
            )
            .map_err(|e| format!("CSV {line}行目: {e}"))?,
        );
    }
    Ok(rows)
}

fn recipes(text: &str) -> ResultS<Vec<Row>> {
    load_csv(text.as_bytes(), |_| Ok(()), |_, row| Ok(row))
}

fn verify_recipes(recipes_csv: &str, route_recipes_csv: &str) -> ResultS<String> {
    let choices = recipes(recipes_csv)?;
    for row in &choices {
        for (key, action) in [
            ("before", ""),
            ("after_A", "U' R U R'"),
            ("after_B", "U L' U' L"),
        ] {
            let scramble = parse_word(field(row, "scramble"))?;
            let moves = parse_word(action)?;
            let undo = scramble
                .iter()
                .chain(&moves)
                .rev()
                .map(|m| m - m % 3 + 2 - m % 3)
                .collect();
            let trace = verified_traces(State::SOLVED, &vec![scramble, moves, undo], &vec![])?;
            let score = (0..12)
                .filter(|&i| trace[2].ep[i] as usize == i && trace[2].eo[i] == 0)
                .count();
            if score as i64 != integer(field(row, key))? {
                let label = key.strip_prefix("after_").unwrap_or(key);
                return Err(format!(
                    "{} {label}: 盤面または採点値が一致しません",
                    field(row, "case")
                ));
            }
        }
    }
    let routes = recipes(route_recipes_csv)?;
    for row in &routes {
        for layers in [["d", "middle", "u"], ["middle", "d", "u"]] {
            let mut edge = vec![parse_word(field(row, "scramble"))?];
            for layer in layers {
                edge.push(parse_word(field(row, layer))?);
            }
            let trace = verified_traces(State::SOLVED, &edge, &vec![parse_word(field(row, "c"))?])?;
            for (i, stage) in layers.iter().enumerate() {
                let state = trace[i + 2];
                for layer in &layers[..=i] {
                    let start = match *layer {
                        "d" => 4,
                        "middle" => 8,
                        _ => 0,
                    };
                    if (start..start + 4).any(|s| state.ep[s] as usize != s || state.eo[s] != 0) {
                        return Err(format!("{} {stage}: エッジ未完成", field(row, "case")));
                    }
                }
            }
        }
    }
    Ok(format!(
        "二択{}盤面と全体ルート{}盤面の両手順を照合しました。\n",
        choices.len(),
        routes.len()
    ))
}

// Unicode 15.0 decimal-digit block starts (the Unicode database in Python 3.12).
const DECIMAL_ZERO: &[u32] = &[
    0x30, 0x660, 0x6f0, 0x7c0, 0x966, 0x9e6, 0xa66, 0xae6, 0xb66, 0xbe6, 0xc66, 0xce6, 0xd66,
    0xde6, 0xe50, 0xed0, 0xf20, 0x1040, 0x1090, 0x17e0, 0x1810, 0x1946, 0x19d0, 0x1a80, 0x1a90,
    0x1b50, 0x1bb0, 0x1c40, 0x1c50, 0xa620, 0xa8d0, 0xa900, 0xa9d0, 0xa9f0, 0xaa50, 0xabf0, 0xff10,
    0x104a0, 0x10d30, 0x11066, 0x110f0, 0x11136, 0x111d0, 0x112f0, 0x11450, 0x114d0, 0x11650,
    0x116c0, 0x11730, 0x118e0, 0x11950, 0x11c50, 0x11d50, 0x11da0, 0x11f50, 0x16a60, 0x16ac0,
    0x16b50, 0x1d7ce, 0x1d7d8, 0x1d7e2, 0x1d7ec, 0x1d7f6, 0x1e140, 0x1e2f0, 0x1e4f0, 0x1e950,
    0x1fbf0,
];

fn python_number(value: &str) -> std::borrow::Cow<'_, str> {
    let value = value.trim();
    if value.is_ascii() && !value.contains('_') {
        return value.into();
    }
    let ascii: String = value
        .chars()
        .map(|ch| {
            let code = ch as u32;
            let index = DECIMAL_ZERO.partition_point(|&zero| zero <= code);
            if index > 0 {
                let offset = code - DECIMAL_ZERO[index - 1];
                if offset < 10 {
                    return (b'0' + offset as u8) as char;
                }
            }
            ch
        })
        .collect();
    let bytes = ascii.as_bytes();
    if bytes.iter().enumerate().any(|(i, &b)| {
        b == b'_'
            && (i == 0
                || !bytes[i - 1].is_ascii_digit()
                || !bytes.get(i + 1).is_some_and(u8::is_ascii_digit))
    }) {
        return ascii.into(); // Preserve an invalid underscore for the numeric parser to reject.
    }
    ascii.replace('_', "").into()
}

fn integer(value: &str) -> ResultS<i64> {
    python_number(value)
        .parse()
        .map_err(|_| format!("invalid literal for int() with base 10: '{value}'"))
}
fn timing(value: &str) -> ResultS<Option<f64>> {
    if value.is_empty() {
        return Ok(None);
    }
    let number: f64 = python_number(value)
        .parse()
        .map_err(|_| format!("could not convert string to float: '{value}'"))?;
    if !number.is_finite() || number < 0. {
        return Err("時間は0以上の有限値".into());
    }
    Ok(Some(number))
}

#[derive(Default)]
struct Observation {
    pid: String,
    mode: String,
    status: String,
    rule: String,
    case: String,
    declared: bool,
    wrong: bool,
    values: HashMap<&'static str, f64>,
}
impl Observation {
    fn value(&self, k: &str) -> Option<f64> {
        self.values.get(k).copied()
    }
    fn read_time(&mut self, row: &Row, k: &'static str) -> ResultS<()> {
        if let Some(n) = timing(field(row, k))? {
            self.values.insert(k, n);
        }
        Ok(())
    }
    fn read_count(&mut self, row: &Row, k: &'static str) -> ResultS<()> {
        let s = field(row, k);
        if !s.is_empty() {
            let text = python_number(s);
            let digits = text.strip_prefix(['+', '-']).unwrap_or(&text);
            if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
                return Err(format!("invalid literal for int() with base 10: '{s}'"));
            }
            let n: f64 = text.parse().map_err(|_| format!("invalid count {s:?}"))?;
            if !n.is_finite() {
                return Err("count too large to summarize".into());
            }
            if n < 0. {
                return Err(format!(
                    "{}は0以上",
                    if k == "regrips" { "持ち替え数" } else { k }
                ));
            }
            self.values.insert(k, if n == 0. { 0. } else { n });
        }
        Ok(())
    }
}

fn validate_order(times: &[Option<f64>]) -> ResultS<()> {
    let mut previous = None;
    for &current in times.iter().flatten() {
        if previous.is_some_and(|p| p > current) {
            return Err("段階の累積秒の前後関係が不正です".into());
        }
        previous = Some(current);
    }
    Ok(())
}
fn route_entry(row: &Row, entry: &mut Observation, group: i64, trial: i64) -> ResultS<()> {
    if !(1..=4).contains(&group) || !(1..=2).contains(&trial) {
        return Err("groupは1〜4、trialは1〜2".into());
    }
    if !ROUTE_STATUS.contains(&entry.status.as_str()) {
        return Err("未定義のstatus".into());
    }
    let case = if group < 3 { trial } else { 3 - trial };
    let fixed = (trial == 1) == (group == 1 || group == 3);
    entry.case = field(row, "case").into();
    entry.rule = field(row, "route").into();
    if entry.case != format!("R{case}") || entry.rule != if fixed { "fixed" } else { "free" } {
        return Err("割付表と盤面・規則が一致しません".into());
    }
    for name in TIMES {
        entry.read_time(row, name)?;
    }
    for name in COUNTS {
        entry.read_count(row, name)?;
    }
    if entry
        .value("memory_load")
        .is_some_and(|v| !(1.0..=7.0).contains(&v))
    {
        return Err("memory_loadは1〜7".into());
    }
    if entry.status == "setup_error" {
        return Ok(());
    }
    if entry.status == "order_error" && !fixed {
        return Err("順序違反は固定順だけで記録できます".into());
    }
    let [first, d, m, u, cross, solved, stop] = TIMES.map(|k| entry.value(k));
    if entry.status == "ok" {
        match (cross, solved, stop) {
            (Some(c), Some(s), None) => {
                entry.values.insert("corner_s", s - c);
            }
            _ => return Err("完遂にはクロスと6面完成の累積秒が必要。中断秒は空欄".into()),
        }
    } else if solved.is_some() {
        return Err("未完遂の6面完成秒は空欄".into());
    }
    if entry.status == "timeout" && stop.is_some_and(|s| s != 300.) {
        return Err("全体ルートの時間切れは300秒".into());
    }
    for layer in [d, m, u] {
        validate_order(&[first, layer, cross, solved, stop, Some(300.)])?;
    }
    if fixed && entry.status != "order_error" {
        validate_order(&[d, m, u])?;
    }
    Ok(())
}
fn choice_entry(
    row: &Row,
    entry: &mut Observation,
    group: i64,
    trial: i64,
    cases: &[Row],
) -> ResultS<()> {
    if !(1..=4).contains(&group) || !(1..=6).contains(&trial) {
        return Err("group は1〜4、trial は1〜6".into());
    }
    entry.case = format!("C{}", if group < 3 { trial } else { 7 - trial });
    let priority = [1, 4, 5].contains(&trial) != (group == 2 || group == 4);
    entry.rule = RULES[usize::from(!priority)].into();
    let choice = field(row, "choice");
    entry.read_time(row, "decision_s")?;
    entry.read_time(row, "execution_s")?;
    let d = entry.value("decision_s");
    let e = entry.value("execution_s");
    if !CHOICE_STATUS.contains(&entry.status.as_str()) {
        return Err("未定義のstatus".into());
    }
    if !["", "A", "B"].contains(&choice) {
        return Err("choiceは空欄、A、Bのいずれか".into());
    }
    entry.declared = !choice.is_empty();
    if entry.status != "setup_error" {
        if !entry.declared
            && (e.is_some()
                || ["ok", "execution_error", "execution_timeout"].contains(&entry.status.as_str()))
        {
            return Err("操作の記録には宣言したAまたはBが必要".into());
        }
        if d.is_some_and(|x| x > 60.) || e.is_some_and(|x| x > 30.) {
            return Err("制限時間は認識60秒、操作30秒".into());
        }
        if entry.status == "decision_timeout" && (entry.declared || d.is_some_and(|x| x != 60.)) {
            return Err("認識時間切れは未宣言の60秒".into());
        }
        if entry.status == "execution_timeout" && e.is_some_and(|x| x != 30.) {
            return Err("操作時間切れは宣言後30秒".into());
        }
    }
    entry.read_count(row, "regrips")?;
    let case = cases
        .iter()
        .find(|c| field(c, "case") == entry.case)
        .ok_or_else(|| format!("'{}'", entry.case))?;
    let before = integer(field(case, "before"))?;
    let a = integer(field(case, "after_A"))?;
    let b = integer(field(case, "after_B"))?;
    let correct_a = if priority { a > before } else { a >= b };
    entry.wrong = entry.declared && (choice == "A") != correct_a;
    if entry.status == "ok" {
        entry.values.insert(
            "gain",
            (i128::from(if choice == "A" { a } else { b }) - i128::from(before)) as f64,
        );
    }
    Ok(())
}

fn median(mut values: Vec<f64>) -> Option<f64> {
    values.sort_by(f64::total_cmp);
    let n = values.len();
    match n {
        0 => None,
        n if n % 2 == 1 => Some(values[n / 2]),
        _ => {
            let a = values[n / 2 - 1];
            let b = values[n / 2];
            let sum = a + b;
            Some(if sum.is_finite() {
                sum / 2.0
            } else {
                a / 2.0 + b / 2.0
            })
        }
    }
}
// Python's :g: six significant digits, exponent form below 1e-4 or from 1e6.
fn general(x: f64) -> String {
    let scientific = format!("{x:.5e}");
    let (digits, power) = scientific.split_once('e').unwrap();
    let power: i32 = power.parse().unwrap();
    let trim = |s: String| {
        if s.contains('.') {
            s.trim_end_matches('0').trim_end_matches('.').to_owned()
        } else {
            s
        }
    };
    if !(-4..6).contains(&power) {
        format!("{}e{power:+03}", trim(digits.to_owned()))
    } else {
        let precision = (5 - power) as usize;
        trim(format!("{x:.precision$}"))
    }
}
fn observed(rows: &[&Observation], key: &str) -> (String, usize) {
    let v: Vec<_> = rows.iter().filter_map(|r| r.value(key)).collect();
    let count = v.len();
    (
        median(v).map(general).unwrap_or_else(|| "未観測".into()),
        count,
    )
}

fn choice_report(rows: &[Observation], participants: usize) -> String {
    if rows.is_empty() {
        return "実機記録0件。時間・誤認率・条件差は算出できません。\n".into();
    }
    let mut out = format!("参加者{}人、記録{}件。\n", participants, rows.len());
    let mut modes = Vec::new();
    for r in rows {
        if !modes.contains(&r.mode.as_str()) {
            modes.push(r.mode.as_str());
        }
    }
    for mode in modes {
        writeln!(out, "{mode}").unwrap();
        let mut by_person: HashMap<&str, [Vec<f64>; 2]> = HashMap::new();
        for (i, rule) in RULES.iter().enumerate() {
            let group: Vec<_> = rows
                .iter()
                .filter(|r| r.mode == mode && r.rule == *rule)
                .collect();
            let valid: Vec<_> = group
                .iter()
                .copied()
                .filter(|r| r.status != "setup_error")
                .collect();
            let ok: Vec<_> = valid.iter().copied().filter(|r| r.status == "ok").collect();
            let declared = valid.iter().filter(|r| r.declared).count();
            let wrong = valid.iter().filter(|r| r.wrong).count();
            writeln!(
                out,
                "{rule}: 有効開始{}件、手順完遂{}件、宣言の誤認 {wrong}/{declared}、設営ミス{}件",
                valid.len(),
                ok.len(),
                group.len() - valid.len()
            )
            .unwrap();
            for status in [
                "execution_error",
                "decision_timeout",
                "execution_timeout",
                "stop",
            ] {
                writeln!(
                    out,
                    "  {status}: {}",
                    valid.iter().filter(|r| r.status == status).count()
                )
                .unwrap();
            }
            for (label, key) in [
                ("認識秒", "decision_s"),
                ("操作秒", "execution_s"),
                ("持ち替え", "regrips"),
                ("完成エッジ増加数", "gain"),
            ] {
                let (value, n) = observed(&ok, key);
                writeln!(out, "  完遂試行の{label} 中央値 {value} (n={n})").unwrap();
            }
            for r in ok {
                if let Some(t) = r.value("decision_s") {
                    by_person.entry(&r.pid).or_default()[i].push(t);
                }
            }
        }
        let diffs: Vec<_> = by_person
            .into_values()
            .filter_map(|[a, b]| Some(median(b)? - median(a)?))
            .collect();
        let n = diffs.len();
        if let Some(diff) = median(diffs) {
            writeln!(
                out,
                "両条件で完遂時の認識秒を記録した{n}人の個人内認識時間差（比較−優先）の中央値 {}秒",
                general(diff)
            )
            .unwrap();
        } else {
            out.push_str(
                "両条件で完遂時の認識秒を記録した参加者0人。個人内の時間差は算出できません。\n",
            );
        }
    }
    out
}
fn route_report(rows: &[Observation], participants: usize) -> String {
    if rows.is_empty() {
        return "全体ルートの実機記録0件。時間・暗記負荷・参照回数・条件差は未測定です。\n".into();
    }
    let mut out = format!("全体ルート参加者{participants}人、記録{}件。\n", rows.len());
    let groups: BTreeSet<_> = rows.iter().map(|r| (&r.mode, &r.case, &r.rule)).collect();
    for (mode, case, route) in groups {
        let group: Vec<_> = rows
            .iter()
            .filter(|r| (&r.mode, &r.case, &r.rule) == (mode, case, route))
            .collect();
        let valid: Vec<_> = group
            .iter()
            .copied()
            .filter(|r| r.status != "setup_error")
            .collect();
        let complete: Vec<_> = valid.iter().copied().filter(|r| r.status == "ok").collect();
        writeln!(
            out,
            "{mode} {case} {route}　有効開始{}件、クロス完成{}件",
            valid.len(),
            valid
                .iter()
                .filter(|r| r.value("cross_s").is_some())
                .count()
        )
        .unwrap();
        writeln!(
            out,
            "  {}",
            ROUTE_STATUS
                .iter()
                .map(|s| format!("{s} {}件", group.iter().filter(|r| r.status == *s).count()))
                .collect::<Vec<_>>()
                .join("、")
        )
        .unwrap();
        for (label, keys, subset) in [
            ("完遂時の累積秒", &TIMES[..6], &complete),
            ("完遂時のコーナー秒", &["corner_s"][..], &complete),
            (
                "有効試行の観測回数",
                &["regrips_e", "regrips_c", "errors_e", "errors_c", "lookups"][..],
                &valid,
            ),
            ("有効試行の主観評価", &["memory_load"][..], &valid),
        ] {
            let values: Vec<_> = keys
                .iter()
                .map(|k| {
                    let (v, n) = observed(subset, k);
                    if n == 0 {
                        format!("{k}={v}")
                    } else {
                        format!("{k}={v} (n={n})")
                    }
                })
                .collect();
            writeln!(out, "  {label}の中央値　{}", values.join("　")).unwrap();
        }
    }
    out
}

fn summarize(data: &[u8], route: bool, recipes_csv: &str) -> ResultS<String> {
    let check_header = |header: &[&str]| {
        if route {
            let unique: HashSet<_> = header.iter().copied().collect();
            let needed = "participant_id mode group trial case route status"
                .split_whitespace()
                .chain(TIMES)
                .chain(COUNTS[..4].iter().copied());
            if unique.contains("")
                || header.len() != unique.len()
                || !needed.into_iter().all(|s| unique.contains(s))
            {
                return Err("route-responses.csv の見出しを使ってください".into());
            }
        } else if !header.iter().copied().eq(CHOICE_HEADER.split_whitespace()) {
            return Err("CSVの見出しは responses.csv と同じ順序を使用してください".into());
        }
        Ok(())
    };
    let cases = recipes(recipes_csv)?;
    let mut people = HashMap::new();
    let mut seen = HashSet::new();
    let observations = load_csv(data, check_header, |_, row| {
        let pid = field(&row, "participant_id").trim();
        let mode = field(&row, "mode");
        let group = integer(field(&row, "group"))?;
        let trial = integer(field(&row, "trial"))?;
        if !["solo", "observer"].contains(&mode) {
            return Err("modeはsoloまたはobserver".into());
        }
        let allocation = (group, mode.to_owned());
        if pid.is_empty()
            || !seen.insert((pid.to_owned(), trial))
            || people
                .entry(pid.to_owned())
                .or_insert_with(|| allocation.clone())
                != &allocation
        {
            return Err("参加者記号が空欄、試行が重複、または割付が不一致".into());
        }
        let mut obs = Observation {
            pid: pid.to_owned(),
            mode: mode.to_owned(),
            status: field(&row, "status").into(),
            ..Default::default()
        };
        if route {
            route_entry(&row, &mut obs, group, trial)?;
        } else {
            choice_entry(&row, &mut obs, group, trial, &cases)?;
        }
        Ok(obs)
    })?;
    Ok(if route {
        route_report(&observations, people.len())
    } else {
        choice_report(&observations, people.len())
    })
}

/// Run the standalone field-study CLI, returning exactly the report printed to stdout.
pub fn run(args: &[String]) -> ResultS<String> {
    let mut args = args;
    let mut custom = None;
    let mut route_recipes = None;
    while let [rest @ .., flag, file] = args {
        let destination = match flag.as_str() {
            "--cases" => &mut custom,
            "--route-cases" => &mut route_recipes,
            _ => break,
        };
        if destination.is_some() {
            return Err(format!("duplicate option {flag}"));
        }
        *destination = Some(fs::read_to_string(file).map_err(|e| format!("{file}: {e}"))?);
        args = rest;
    }
    let recipes_csv = custom.as_deref().unwrap_or(CASES);
    match args {
        [command] if command == "verify" => {
            verify_recipes(recipes_csv, route_recipes.as_deref().unwrap_or(ROUTES))
        }
        [command, ..]
            if args.len() <= 2 && ["summary", "route-summary"].contains(&command.as_str()) =>
        {
            let route = command == "route-summary";
            let path = args.get(1).map(String::as_str).unwrap_or(if route {
                "field-study/route-responses.csv"
            } else {
                "field-study/responses.csv"
            });
            let bytes = if path == "-" {
                use std::io::Read;
                let mut data = Vec::new();
                std::io::stdin()
                    .lock()
                    .read_to_end(&mut data)
                    .map_err(|e| e.to_string())?;
                data
            } else {
                fs::read(path).map_err(|e| format!("{path}: {e}"))?
            };
            summarize(&bytes, route, recipes_csv)
        }
        _ => Err("usage: acm-cube study verify | summary [CSV] | route-summary [CSV]".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn accepts_python_decimal_digits_and_only_separators_between_digits() {
        assert_eq!(integer("１").unwrap(), 1);
        assert_eq!(integer(" ١_२ ").unwrap(), 12);
        assert_eq!(timing("１.５").unwrap(), Some(1.5));
        assert_eq!(timing("۱.۲_۵e+१").unwrap(), Some(12.5));
        for value in ["_1", "1__2", "1_", "1._2", "1e_2", "１．５", "²"] {
            assert!(timing(value).is_err(), "{value}");
            assert!(integer(value).is_err(), "{value}");
        }
    }

    #[test]
    fn line_numbers_follow_physical_records() {
        for newline in ["\n", "\r\n", "\r"] {
            let csv = format!("\u{feff}a,b{newline}ok,1{newline}\"quoted{newline}id\",2{newline}");
            let rows = load_csv(csv.as_bytes(), |_| Ok(()), |i, r| Ok((i, r))).unwrap();
            assert_eq!(rows.iter().map(|r| r.0).collect::<Vec<_>>(), vec![2, 4]);
        }
    }
    #[test]
    fn empty_and_recipes() {
        assert_eq!(
            verify_recipes(CASES, ROUTES).unwrap(),
            "二択8盤面と全体ルート2盤面の両手順を照合しました。\n"
        );
        assert!(
            summarize(CHOICE_HEADER.replace(' ', ",").as_bytes(), false, CASES)
                .unwrap()
                .contains("実機記録0件")
        );
        assert!(summarize(b"", true, CASES).is_err());
    }
    #[test]
    fn general_numbers() {
        for (v, out) in [
            (0., "0"),
            (-0., "-0"),
            (1.2345678, "1.23457"),
            (0.0001, "0.0001"),
            (0.00001234, "1.234e-05"),
            (999999.9, "1e+06"),
        ] {
            assert_eq!(general(v), out);
        }
    }
}
