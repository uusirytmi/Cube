mod experiment;
use acm_cube::bootstrap;
use acm_cube::{frames, parse_word, routes, selection, solver, State, TOKENS};
use serde_json::{json, Value};
use std::io::{self, BufRead, Write};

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

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    match args.next().as_deref() {
        Some("benchmark") => experiment::run(args)?,
        Some("study") => print!("{}", acm_cube::study::run(&args.collect::<Vec<_>>())?),
        Some("serve") => {
            let mut out = io::BufWriter::new(io::stdout().lock());
            for line in io::stdin().lock().lines() {
                let answer = match request(&line?) { Ok(value) => value, Err(e) => json!({"error":e}) };
                writeln!(out, "{answer}")?;
                out.flush()?;
            }
        }
        Some("solve") => {
            let word = parse_word(&args.collect::<Vec<_>>().join(" "))?;
            let results = selection::compare_routes(State::SOLVED.apply(&word));
            for name in selection::ROUTE_METHODS {
                let (edge,corner) = &results.methods[name];
                println!("{name}");
                for (phase, macros) in [("E",edge),("C",corner)] {
                    let words: Vec<_> = macros.iter().map(|w| acm_cube::normalized(w).into_iter()
                        .map(|id| TOKENS[id as usize]).collect::<Vec<_>>().join(" ")).collect();
                    println!("  {phase}  {}",words.join(" / "));
                }
            }
        }
        _ => return Err("usage: acm-cube solve [scramble] | benchmark --seed N --count N --output DIR [--workers N] | study {verify|summary|route-summary} [CSV] | serve".into()),
    }
    Ok(())
}
