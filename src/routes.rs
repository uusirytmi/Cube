//! Physical-frame edge routes used by the fixed-order and dynamic policies.

use crate::solver::{operations, parity_turn, Cycle};
use crate::{normalized, Phase, State, Word, TOKENS};
use std::cmp::{Ordering, Reverse};
use std::collections::HashMap;
use std::sync::OnceLock;

pub const ROUTE_LIMIT: usize = 4;
// EDGES = UR UF UL UB | DR DF DL DB | FR FL BL BR. White is D.
const YELLOW: u16 = 0x00f;
const WHITE: u16 = 0x0f0;
const MIDDLE: u16 = 0xf00;
const ALL: u16 = WHITE | MIDDLE | YELLOW;

#[derive(Debug, Clone)]
pub struct EdgeRoute {
    pub edge: Phase,
    pub checkpoints: Vec<usize>,
}

#[derive(Debug, Default, PartialEq, Eq, Clone, Copy)]
pub struct RouteDiagnostics {
    pub decisions: usize,
    pub position_candidates: usize,
    pub flip_candidates: usize,
}

fn contains(mask: u16, slot: usize) -> bool {
    mask & (1 << slot) != 0
}

fn done(state: &State, goal: u16) -> bool {
    (0..12).all(|i| !contains(goal, i) || (state.ep[i] as usize == i && state.eo[i] == 0))
}

struct Flip {
    pair: [usize; 2],
    cost: usize,
    words: [Word; 2],
}

struct Permitted {
    cycles: Vec<Cycle>,
    flips: Vec<Flip>,
}

fn word_cmp(left: &Word, right: &Word) -> Ordering {
    left.iter()
        .map(|&m| TOKENS[m as usize])
        .cmp(right.iter().map(|&m| TOKENS[m as usize]))
}

fn build_permitted(locked: u16) -> Permitted {
    let cycles: Vec<Cycle> = operations(false, true)
        .cycles
        .iter()
        .filter(|c| !c.slots.iter().any(|&i| contains(locked, i)))
        .map(|c| Cycle {
            slots: c.slots,
            sources: c.sources,
            variants: c
                .variants
                .iter()
                .map(|(d, w)| (*d, normalized(w)))
                .collect(),
        })
        .collect();
    let by_permutation: HashMap<_, _> = cycles.iter().map(|c| ((c.slots, c.sources), c)).collect();
    let mut flips: Vec<Flip> = Vec::new();
    let mut flip_index = HashMap::new();
    for c in &cycles {
        let order = c
            .slots
            .map(|i| c.sources.iter().position(|&j| j == i).unwrap());
        let reverse = by_permutation[&(c.slots, order.map(|j| c.slots[j]))];
        for (delta, first) in &c.variants {
            for (undo_delta, second) in &reverse.variants {
                let mut changed = (0..3).filter(|&i| delta[order[i]] != undo_delta[i]);
                let Some(a) = changed.next() else { continue };
                // An even edge flip on at most three slots changes exactly two.
                let pair = [c.slots[a], c.slots[changed.next().unwrap()]];
                let cost = first.len() + second.len();
                if let Some(&index) = flip_index.get(&pair) {
                    let old: &mut Flip = &mut flips[index];
                    let order = cost
                        .cmp(&old.cost)
                        .then_with(|| word_cmp(first, &old.words[0]))
                        .then_with(|| word_cmp(second, &old.words[1]));
                    if order.is_lt() {
                        old.cost = cost;
                        old.words = [first.clone(), second.clone()];
                    }
                } else {
                    flip_index.insert(pair, flips.len());
                    flips.push(Flip {
                        pair,
                        cost,
                        words: [first.clone(), second.clone()],
                    });
                }
            }
        }
    }
    Permitted { cycles, flips }
}

fn permitted(locked: u16) -> &'static Permitted {
    static UNLOCKED: OnceLock<Permitted> = OnceLock::new();
    static AFTER_WHITE: OnceLock<Permitted> = OnceLock::new();
    static AFTER_MIDDLE: OnceLock<Permitted> = OnceLock::new();
    let cache = match locked {
        0 => &UNLOCKED,
        WHITE => &AFTER_WHITE,
        _ => {
            debug_assert_eq!(locked, WHITE | MIDDLE);
            &AFTER_MIDDLE
        }
    };
    cache.get_or_init(|| build_permitted(locked))
}

#[derive(Copy, Clone, PartialEq, Eq)]
struct Rank {
    gain: usize,
    cost: usize,
    correct: usize,
    target: usize,
    all: usize,
}

impl Ord for Rank {
    fn cmp(&self, other: &Self) -> Ordering {
        // These small rational scores have the same ordering as Python floats.
        (
            self.gain * other.cost,
            self.correct,
            self.target,
            self.all,
            Reverse(self.cost),
        )
            .cmp(&(
                other.gain * self.cost,
                other.correct,
                other.target,
                other.all,
                Reverse(other.cost),
            ))
    }
}

impl PartialOrd for Rank {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

fn choices(
    state: &State,
    goal: u16,
    locked: u16,
    limit: usize,
    counts: &mut RouteDiagnostics,
) -> Vec<&'static [Word]> {
    counts.decisions += 1;
    let allowed = permitted(locked);
    let displaced = (0..12)
        .filter(|&i| state.ep[i] as usize != i)
        .fold(0u16, |mask, i| mask | (1 << i));
    let mut ranked: Vec<(Rank, &[Word])> = Vec::new();
    if displaced & goal != 0 {
        for c in &allowed.cycles {
            if !c.slots.iter().all(|&i| contains(displaced, i)) {
                continue;
            }
            let fixed = [0, 1, 2].map(|j| state.ep[c.sources[j]] as usize == c.slots[j]);
            let target = [0, 1, 2].map(|j| fixed[j] && contains(goal, c.slots[j]));
            let num_target = target.iter().filter(|&&b| b).count();
            if num_target == 0 {
                continue;
            }
            let num_fixed = fixed.iter().filter(|&&b| b).count();
            counts.position_candidates += c.variants.len();
            let mut best = None;
            for (change, word) in &c.variants {
                let oriented = [0, 1, 2].map(|j| state.eo[c.sources[j]] == change[j]);
                let correct = (0..3).filter(|&j| target[j] && oriented[j]).count();
                let all_correct = (0..3).filter(|&j| fixed[j] && oriented[j]).count();
                let rank = Rank {
                    gain: num_target + 2 * correct,
                    cost: word.len(),
                    correct,
                    target: num_target,
                    all: num_fixed + 2 * all_correct,
                };
                if best.as_ref().map_or(true, |(old, _)| rank > *old) {
                    best = Some((rank, std::slice::from_ref(word)));
                }
            }
            ranked.push(best.expect("a directed cycle has orientation variants"));
        }
    } else {
        for flip in &allowed.flips {
            let [a, b] = flip.pair;
            let gain = usize::from(contains(goal, a)) + usize::from(contains(goal, b));
            if gain == 0 || state.eo[a] == 0 || state.eo[b] == 0 {
                continue;
            }
            counts.flip_candidates += 1;
            let rank = Rank {
                gain,
                cost: flip.cost,
                correct: gain,
                target: 0,
                all: 0,
            };
            ranked.push((rank, &flip.words));
        }
    }
    assert!(
        !ranked.is_empty(),
        "no improving edge action for this state"
    );
    // Stable sort retains the first catalog entry on exact ranking ties.
    ranked.sort_by_key(|&(rank, _)| Reverse(rank));
    ranked
        .into_iter()
        .take(limit)
        .map(|(_, words)| words)
        .collect()
}

#[derive(Clone)]
struct Path {
    state: State,
    words: Phase,
    marks: Vec<usize>,
}

impl Path {
    fn advance(&mut self, step: &[Word]) {
        for word in step {
            self.state = self.state.apply(word);
            self.words.push(word.clone());
        }
    }
}

fn finish(
    mut path: Path,
    goals: &[u16],
    mut alternatives: Option<(&mut Vec<Path>, usize)>,
    counts: &mut RouteDiagnostics,
) -> EdgeRoute {
    while path.marks.len() < goals.len() {
        let stage = path.marks.len();
        if done(&path.state, goals[stage]) {
            path.marks.push(path.words.len());
            continue;
        }
        let locked = goals[..stage].iter().fold(0, |mask, &goal| mask | goal);
        let capacity = alternatives
            .as_ref()
            .map_or(0, |(list, max)| *max - list.len());
        let options = choices(&path.state, goals[stage], locked, capacity + 1, counts);
        if let Some((list, _)) = alternatives.as_mut() {
            for step in &options[1..] {
                let mut other = path.clone();
                other.advance(step);
                list.push(other);
            }
        }
        path.advance(options[0]);
    }
    EdgeRoute {
        edge: path.words,
        checkpoints: path.marks,
    }
}

/// Return the greedy route then its earliest alternatives, each greedily completed.
pub fn edge_routes(
    state: State,
    fixed: bool,
    limit: usize,
) -> Result<(Vec<EdgeRoute>, RouteDiagnostics), &'static str> {
    state.validate()?;
    if limit == 0 {
        return Err("limit must be positive");
    }
    Ok(build_routes(state, fixed, limit))
}

pub(crate) fn build_routes(
    state: State,
    fixed: bool,
    limit: usize,
) -> (Vec<EdgeRoute>, RouteDiagnostics) {
    let goals: &[u16] = if fixed {
        &[WHITE, MIDDLE, YELLOW]
    } else {
        &[ALL]
    };
    let marks = vec![0; goals.iter().take_while(|&&g| done(&state, g)).count()];
    let mut parity = parity_turn(state);
    if !parity.is_empty() && done(&state, WHITE) {
        parity = vec![0]; // U: preserve an already completed D cross and middle.
    }
    let mut path = Path {
        state,
        words: Vec::new(),
        marks,
    };
    if !parity.is_empty() {
        path.advance(&[parity]);
    }
    let mut alternatives = Vec::new();
    let mut counts = RouteDiagnostics::default();
    let first = finish(
        path,
        goals,
        Some((&mut alternatives, limit - 1)),
        &mut counts,
    );
    let mut routes = vec![first];
    for other in alternatives {
        routes.push(finish(other, goals, None, &mut counts));
    }
    (routes, counts)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn moves(text: &str) -> Word {
        crate::parse_word(text).unwrap()
    }

    #[test]
    fn matches_python_routes_on_a_branch_with_flip_repairs() {
        // Recorded with acm.routes.edge_routes(state, fixed=..., limit=2).
        // Both arms expand a second branch before replaying its greedy tail.
        let state = State::SOLVED.apply(&moves("R B D2 L' F U"));
        let cases = [
            (
                true,
                [
                    "F'|F' R F R'|F' D2 F' R F R' D2 F|B U B U' B2|L' U2 F' U F U L|B L' B' L|B' R' U' R U B|F R U R' U' F'",
                    "F'|R' B R B'|F' R F R'|B L B L' B2|B L' U' L U B'|B' U2 F' U F U B|L F U F' U' L'|R' U' R U' R' U2 R",
                ],
                &[4, 6, 8][..],
                (11, 388, 2),
            ),
            (
                false,
                [
                    "F'|B U B U' B2|L' D' L' D L2|L B D' B D B2 L'|L2 U' R U' R U R2 U L2|B' R B' R' B2|B' U' B U",
                    "F'|L2 F L' F' L'|R B D R D' R' B' R'|L B D' B D B2 L'|L2 U' R U' R U R2 U L2|F' R' F R|R2 D R D' R",
                ],
                &[7][..],
                (9, 696, 2),
            ),
        ];
        for (fixed, expected, marks, diagnostics) in cases {
            let (routes, counts) = edge_routes(state, fixed, 2).unwrap();
            assert_eq!(routes.len(), 2);
            for (route, words) in routes.iter().zip(expected) {
                assert_eq!(route.edge, words.split('|').map(moves).collect::<Phase>());
                assert_eq!(route.checkpoints, marks);
            }
            assert_eq!(
                (
                    counts.decisions,
                    counts.position_candidates,
                    counts.flip_candidates
                ),
                diagnostics
            );
        }
    }
}
