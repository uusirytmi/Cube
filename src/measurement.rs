//! Measure the four route policies on a single freshly solved state.

use crate::replay::verified_traces;
use crate::selection::{compare_routes, ROUTE_METHODS};
use crate::{normalized, Phase, State, TOKENS};
use serde_json::{json, Map, Value};

fn phase_strings(phase: &Phase) -> Vec<String> {
    phase
        .iter()
        .map(|word| {
            word.iter()
                .map(|&token| TOKENS[token as usize])
                .collect::<Vec<_>>()
                .join(" ")
        })
        .collect()
}

fn measure(state: State, phases: &(Phase, Phase)) -> Result<(Value, Vec<State>), String> {
    let edge: Phase = phases.0.iter().map(|word| normalized(word)).collect();
    let corner: Phase = phases.1.iter().map(|word| normalized(word)).collect();
    let trace = verified_traces(state, &edge, &corner)?;
    let e_htm: usize = edge.iter().map(Vec::len).sum();
    let c_htm: usize = corner.iter().map(Vec::len).sum();
    let htm = e_htm + c_htm;
    let halves = edge
        .iter()
        .chain(&corner)
        .flatten()
        .filter(|&&token| TOKENS[token as usize].ends_with('2'))
        .count();
    let row = json!({
        "phase_e": phase_strings(&edge), "phase_c": phase_strings(&corner),
        "e_htm": e_htm, "c_htm": c_htm, "htm": htm, "qtm": htm + halves,
    });
    Ok((row, trace))
}

fn fixed_boundaries(trace: &[State]) -> Result<Value, String> {
    let mut result = Map::new();
    // UR..UB are 0..4, DR..DB are 4..8, and FR..BR are 8..12.
    for (stage, slots) in [("d", 4..8), ("d_middle", 4..12), ("all_edges", 0..12)] {
        let mut first = None;
        for (index, state) in trace.iter().enumerate() {
            if slots
                .clone()
                .all(|i| state.ep[i] == i as u8 && state.eo[i] == 0)
            {
                first.get_or_insert(index);
            } else if let Some(earlier) = first {
                return Err(format!(
                    "fixed {stage} completed at {earlier}, broken at macro {index}"
                ));
            }
        }
        result.insert(
            stage.into(),
            json!(first.ok_or_else(|| format!("fixed {stage} never completed"))?),
        );
    }
    Ok(Value::Object(result))
}

/// Return the verified records and observed search counters/timers. The caller
/// supplies its own seed, case number, and original state when saving a sample.
pub fn route_case(state: State) -> Result<Value, String> {
    state.validate()?;
    let selection = compare_routes(state);
    let mut results = Map::new();
    let mut fixed = Vec::new();
    let mut dynamic = Vec::new();
    for name in ROUTE_METHODS {
        let (row, trace) =
            measure(state, &selection.methods[name]).map_err(|err| format!("{name}: {err}"))?;
        match name {
            "fixed" => fixed = trace,
            "dynamic" => dynamic = trace,
            _ => {}
        }
        results.insert(name.into(), row);
    }

    let portfolio = &results["portfolio"];
    let arms = [&results["baseline"], &results["fixed"], &results["dynamic"]];
    if !arms.contains(&portfolio)
        || arms
            .iter()
            .any(|arm| arm["htm"].as_u64() < portfolio["htm"].as_u64())
    {
        return Err("portfolio must select a shortest measured candidate".into());
    }
    let edge_coords = |s: &State| (s.ep, s.eo);
    let differs = fixed
        .iter()
        .map(edge_coords)
        .ne(dynamic.iter().map(edge_coords));
    Ok(json!({
        "methods": results, "fixed_boundaries": fixed_boundaries(&fixed)?,
        "fixed_dynamic_edges_differ": differs, "diagnostics": selection.counts,
        "seconds": selection.seconds,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parse_word;

    #[test]
    fn fixed_check_detects_temporary_layer_break_at_a_macro_exit() {
        let solved = State::SOLVED;
        let shifted = solved.apply(&parse_word("D").unwrap());
        assert_eq!(
            fixed_boundaries(&[shifted, solved]).unwrap(),
            json!({"d": 1, "d_middle": 1, "all_edges": 1})
        );
        assert!(fixed_boundaries(&[solved, shifted, solved]).is_err());
    }
}
