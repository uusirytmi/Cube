mod experiment;
use acm_cube::bootstrap;
use acm_cube::{frames, normalized, parse_word, routes, selection, solver, State, Word, TOKENS};
use serde_json::{json, Value};
use std::io::{self, BufRead, Write};
use std::process::ExitCode;

fn coordinates(text: &str) -> Result<State, String> {
    if text.len() != 40 || !text.is_ascii() {
        return Err("expected 40 cubie coordinates".into());
    }
    let bytes: Vec<u8> = text
        .chars()
        .map(|ch| ch.to_digit(16).map(|x| x as u8).ok_or("non-hex coordinate"))
        .collect::<Result<_, _>>()?;
    let state = State {
        cp: bytes[0..8].try_into().unwrap(),
        co: bytes[8..16].try_into().unwrap(),
        ep: bytes[16..28].try_into().unwrap(),
        eo: bytes[28..40].try_into().unwrap(),
    };
    state.validate()?;
    Ok(state)
}

fn dispatch(command: &str, state: State, args: &Value) -> Result<Value, String> {
    let flag = args.get(0).and_then(Value::as_bool).unwrap_or(false);
    match command {
        "route_case" => acm_cube::measurement::route_case(state),
        "bootstrap" => {
            let (mt, delta, count): (Vec<u32>, Vec<i64>, usize) =
                serde_json::from_value(args.clone()).map_err(|e| e.to_string())?;
            Ok(json!(bootstrap::means(&mt, &delta, count)?))
        }
        "finalists" => {
            let edge: acm_cube::Phase =
                serde_json::from_value(args[0].clone()).map_err(|e| e.to_string())?;
            static ACTIONS: std::sync::LazyLock<std::collections::HashSet<([u8; 12], [u8; 12])>> =
                std::sync::LazyLock::new(|| {
                    acm_cube::tables::catalog(false, true)
                        .iter()
                        .map(|w| {
                            let effect = State::SOLVED.apply(w);
                            (effect.ep, effect.eo)
                        })
                        .collect()
                });
            for word in &edge {
                if word.iter().any(|&i| i >= 18) {
                    return Err("unknown move ID".into());
                }
                if word.len() != 1 {
                    let effect = State::SOLVED.apply(word);
                    if !ACTIONS.contains(&(effect.ep, effect.eo)) {
                        return Err("unknown projected edge action".into());
                    }
                }
            }
            Ok(json!(selection::finalists(state, &edge)))
        }
        "routes" | "selection" => {
            let choices = if command == "routes" {
                selection::compare_routes(state)
            } else {
                selection::compare(state, flag)
            };
            Ok(json!([choices.methods, choices.counts, choices.seconds]))
        }
        "base" | "cyclic" => Ok(json!(solver::solve(state, command == "cyclic"))),
        "frames" => Ok(json!(frames::best_frame_solution(state))),
        "score" => Ok(json!(solver::corner_score(&state.cp, &state.co))),
        "corners" => Ok(json!(solver::solve_corners(state, flag)?)),
        "edge_routes" => {
            let limit = args
                .get(1)
                .and_then(Value::as_u64)
                .ok_or("expected a route limit")?;
            let (paths, d) =
                routes::edge_routes(state, flag, limit.try_into().map_err(|_| "invalid limit")?)?;
            let routes: Vec<_> = paths.into_iter().map(|p| (p.edge, p.checkpoints)).collect();
            Ok(
                json!([routes,{"decisions": d.decisions, "position_candidates":d.position_candidates,"flip_candidates":d.flip_candidates}]),
            )
        }
        _ => Err(format!("unknown command {command:?}")),
    }
}

fn request(line: &str) -> Result<Value, String> {
    let (command, encoded, args): (String, String, Value) =
        serde_json::from_str(line).map_err(|e| e.to_string())?;
    dispatch(&command, coordinates(&encoded)?, &args)
}

const USAGE: &str = "usage: acm-cube solve SCRAMBLE | benchmark --seed N --count N --output DIR [--workers N] | study {verify|summary|route-summary} [CSV] | serve";

fn spelled(word: &[u8]) -> String {
    let names: Vec<_> = word.iter().map(|&id| TOKENS[id as usize]).collect();
    names.join(" ")
}

/// Print every route policy with the same per-macro HTM as the benchmarks,
/// plus the count after cancelling turns across macro boundaries.
fn solve_report(scramble: &[u8]) -> Result<String, String> {
    use std::fmt::Write as _;
    let state = State::SOLVED.apply(scramble);
    let results = selection::compare_routes(state);
    let mut out = String::new();
    for name in selection::ROUTE_METHODS {
        let (edge, corner) = &results.methods[name];
        let edge: Vec<Word> = edge.iter().map(|w| normalized(w)).collect();
        let corner: Vec<Word> = corner.iter().map(|w| normalized(w)).collect();
        let moves: Word = edge.iter().chain(&corner).flatten().copied().collect();
        if state.apply(&moves) != State::SOLVED {
            return Err(format!("{name} does not solve the scramble"));
        }
        let e_htm: usize = edge.iter().map(Vec::len).sum();
        let c_htm: usize = corner.iter().map(Vec::len).sum();
        let note = if name == "portfolio" {
            "; shortest of the three above"
        } else {
            ""
        };
        let _ = writeln!(
            out,
            "{name}  {} HTM (E {e_htm} + C {c_htm}; {} HTM joined across macros{note})",
            e_htm + c_htm,
            normalized(&moves).len(),
        );
        for (phase, macros) in [("E", &edge), ("C", &corner)] {
            let words: Vec<_> = macros.iter().map(|w| spelled(w)).collect();
            let listed = if words.is_empty() {
                "-".to_owned()
            } else {
                words.join(" / ")
            };
            let _ = writeln!(out, "  {phase}  {listed}");
        }
    }
    Ok(out)
}

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    match args.next().as_deref() {
        Some("benchmark") => experiment::run(args)?,
        Some("study") => print!("{}", acm_cube::study::run(&args.collect::<Vec<_>>())?),
        Some("serve") => {
            let mut out = io::BufWriter::new(io::stdout().lock());
            for line in io::stdin().lock().lines() {
                let answer = match request(&line?) {
                    Ok(value) => value,
                    Err(e) => json!({ "error": e }),
                };
                writeln!(out, "{answer}")?;
                out.flush()?;
            }
        }
        Some("solve") => {
            let scramble = args.collect::<Vec<_>>().join(" ");
            if scramble.trim().is_empty() {
                return Err(format!("solve needs a scramble such as \"R U\"\n{USAGE}").into());
            }
            print!("{}", solve_report(&parse_word(&scramble)?)?);
        }
        _ => return Err(USAGE.into()),
    }
    Ok(())
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("error: {error}");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn totals(report: &str) -> Vec<(usize, usize)> {
        report
            .lines()
            .filter(|line| !line.starts_with(' '))
            .map(|line| {
                let numbers: Vec<usize> = line
                    .split(|c: char| !c.is_ascii_digit())
                    .filter_map(|s| s.parse().ok())
                    .collect();
                assert_eq!(numbers[0], numbers[1] + numbers[2], "{line}");
                (numbers[0], numbers[3])
            })
            .collect()
    }

    #[test]
    fn solve_report_counts_each_policy_and_portfolio_is_shortest() {
        let report = solve_report(&parse_word("U2 R' F D' B2").unwrap()).unwrap();
        let counts = totals(&report);
        assert_eq!(counts.len(), selection::ROUTE_METHODS.len());
        for &(per_macro, joined) in &counts {
            assert!(joined <= per_macro);
        }
        let portfolio = counts.last().unwrap().0;
        assert!(counts.iter().all(|&(htm, _)| portfolio <= htm));
        assert!(report.contains("portfolio  "));
    }

    #[test]
    fn solve_report_marks_an_already_solved_scramble() {
        let report = solve_report(&parse_word("R R'").unwrap()).unwrap();
        assert!(totals(&report).iter().all(|&counts| counts == (0, 0)));
        assert!(report.contains("  E  -\n  C  -\n"));
    }
}
