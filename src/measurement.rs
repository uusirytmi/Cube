//! Verified per-macro measurements shared by the solver report and the v0.5 benchmark.

use crate::replay::verified_traces;
use crate::selection::{compare_routes, ROUTE_METHODS};
use crate::{normalized, Phase, State, TOKENS};
use serde::{Serialize, Serializer};
use serde_json::{json, Value};
use std::collections::BTreeMap;

#[derive(PartialEq, Serialize)]
pub struct MethodRecord {
    pub phase_e: Vec<String>,
    pub phase_c: Vec<String>,
    pub e_htm: i64,
    pub c_htm: i64,
    pub htm: i64,
    pub qtm: i64,
}

pub fn measure(
    state: State,
    phases: &(Phase, Phase),
) -> Result<(MethodRecord, Vec<State>), String> {
    let edge: Phase = phases.0.iter().map(|word| normalized(word)).collect();
    let corner: Phase = phases.1.iter().map(|word| normalized(word)).collect();
    let trace = verified_traces(state, &edge, &corner)?;
    let e_htm = edge.iter().map(Vec::len).sum::<usize>() as i64;
    let c_htm = corner.iter().map(Vec::len).sum::<usize>() as i64;
    let htm = e_htm + c_htm;
    let halves = edge
        .iter()
        .chain(&corner)
        .flatten()
        .filter(|&&token| TOKENS[token as usize].ends_with('2'))
        .count() as i64;
    let spell = |phase: &Phase| {
        phase
            .iter()
            .map(|word| {
                word.iter()
                    .map(|&t| TOKENS[t as usize])
                    .collect::<Vec<_>>()
                    .join(" ")
            })
            .collect()
    };
    Ok((
        MethodRecord {
            phase_e: spell(&edge),
            phase_c: spell(&corner),
            e_htm,
            c_htm,
            htm,
            qtm: htm + halves,
        },
        trace,
    ))
}

#[derive(Serialize)]
pub struct Boundaries {
    pub d: usize,
    pub d_middle: usize,
    pub all_edges: usize,
}

fn fixed_boundaries(trace: &[State]) -> Result<Boundaries, String> {
    let first_stable = |stage: &str, slots: std::ops::Range<usize>| {
        let mut first = None;
        for (index, state) in trace.iter().enumerate() {
            if slots.clone().all(|i| state.edge_solved(i)) {
                first.get_or_insert(index);
            } else if let Some(earlier) = first {
                return Err(format!(
                    "fixed {stage} completed at {earlier}, broken at macro {index}"
                ));
            }
        }
        first.ok_or_else(|| format!("fixed {stage} never completed"))
    };
    Ok(Boundaries {
        d: first_stable("d", 4..8)?,
        d_middle: first_stable("d_middle", 4..12)?,
        all_edges: first_stable("all_edges", 0..12)?,
    })
}

// Archive insertion order is part of the v0.5 JSONL format.
fn ordered_methods<S: Serializer>(
    methods: &BTreeMap<&str, MethodRecord>,
    serializer: S,
) -> Result<S::Ok, S::Error> {
    serializer.collect_map(ROUTE_METHODS.map(|arm| (arm, &methods[arm])))
}

fn ordered_counts<S: Serializer>(
    counts: &BTreeMap<String, usize>,
    serializer: S,
) -> Result<S::Ok, S::Error> {
    let fields = [
        "expanded",
        "corner_solves",
        "decisions",
        "position_candidates",
        "flip_candidates",
        "routes",
    ];
    let keys = ["fixed", "dynamic"]
        .into_iter()
        .flat_map(|arm| fields.map(|key| format!("{arm}_{key}")));
    serializer.collect_map(keys.map(|key| {
        let value = counts[&key];
        (key, value)
    }))
}

#[derive(Serialize)]
pub struct RouteRecord {
    #[serde(serialize_with = "ordered_methods")]
    pub methods: BTreeMap<&'static str, MethodRecord>,
    pub fixed_boundaries: Boundaries,
    pub fixed_dynamic_edges_differ: bool,
    #[serde(serialize_with = "ordered_counts")]
    pub diagnostics: BTreeMap<String, usize>,
}

pub fn measure_routes(state: State) -> Result<(RouteRecord, BTreeMap<String, f64>), String> {
    state.validate()?;
    let selection = compare_routes(state);
    let mut methods = BTreeMap::new();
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
        methods.insert(name, row);
    }
    let portfolio = &methods["portfolio"];
    let arms = [&methods["baseline"], &methods["fixed"], &methods["dynamic"]];
    if !arms.contains(&portfolio) || arms.iter().any(|arm| arm.htm < portfolio.htm) {
        return Err("portfolio must select a shortest measured candidate".into());
    }
    let edges = |s: &State| (s.ep, s.eo);
    Ok((
        RouteRecord {
            methods,
            fixed_boundaries: fixed_boundaries(&fixed)?,
            fixed_dynamic_edges_differ: fixed.iter().map(edges).ne(dynamic.iter().map(edges)),
            diagnostics: selection.counts,
        },
        selection.seconds,
    ))
}

/// Wire response includes measured durations; archived case rows omit them.
pub fn route_case(state: State) -> Result<Value, String> {
    let (record, seconds) = measure_routes(state)?;
    let mut wire = json!(record);
    wire["seconds"] = json!(seconds);
    Ok(wire)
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
            json!(fixed_boundaries(&[shifted, solved]).unwrap()),
            json!({"d": 1, "d_middle": 1, "all_edges": 1})
        );
        assert!(fixed_boundaries(&[solved, shifted, solved]).is_err());
    }
}
