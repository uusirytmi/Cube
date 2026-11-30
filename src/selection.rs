//! Choose edge witnesses by the corners they leave at the phase boundary.

use std::collections::{BTreeMap, HashMap};
use std::time::Instant;

use crate::frames::{best_frame_solution, frame_state, original_words};
use crate::routes::{build_routes, ROUTE_LIMIT};
use crate::solver::{corner_score, finish_corners};
use crate::tables::{candidates, Candidate};
use crate::{normalized, Phase, State, Word};

const BEAM_WIDTH: usize = 16;
const EXTRA_HTM: usize = 2;
pub const SELECTION_METHODS: [&str; 5] = [
    "baseline",
    "edge_only",
    "equal_cost",
    "lookahead",
    "with_pure",
];
pub const ROUTE_METHODS: [&str; 4] = ["baseline", "fixed", "dynamic", "portfolio"];

#[derive(Default)]
pub struct Selections {
    pub methods: BTreeMap<&'static str, (Phase, Phase)>,
    pub counts: BTreeMap<String, usize>,
    pub seconds: BTreeMap<String, f64>,
}

// Every path at a given depth has the same edge coordinates. Keeping just the
// corner coordinates here is equivalent to deduplicating full Python States.
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
struct Corners(u64);

impl Corners {
    fn of(state: &State) -> Self {
        // Eight independent bytes, each containing a piece index and 8 × twist.
        Self(u64::from_ne_bytes(state.cp) | (u64::from_ne_bytes(state.co) << 3))
    }

    fn cp(self) -> [u8; 8] {
        (self.0 & 0x0707_0707_0707_0707).to_ne_bytes()
    }

    fn co(self) -> [u8; 8] {
        ((self.0 >> 3) & 0x0303_0303_0303_0303).to_ne_bytes()
    }

    fn compose(self, next: Self) -> Self {
        #[cfg(target_arch = "x86_64")]
        if std::arch::is_x86_feature_detected!("ssse3") {
            // SAFETY: runtime detection above guarantees the shuffle instruction.
            return Self(unsafe { shuffle_corners(self.0, next.0) });
        }
        self.compose_scalar(next)
    }

    fn compose_scalar(self, next: Self) -> Self {
        let from = self.0.to_ne_bytes();
        Self(u64::from_ne_bytes(next.0.to_ne_bytes().map(|target| {
            let byte = from[(target & 7) as usize] + (target & 24);
            byte.min(byte.wrapping_sub(24))
        })))
    }

    fn at_cross(self) -> State {
        State {
            cp: self.cp(),
            co: self.co(),
            ..State::SOLVED
        }
    }
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "ssse3")]
/// Permute eight packed bytes and add their destination twists.
///
/// # Safety
/// The caller must have checked SSSE3 support on this CPU. All operands are
/// integer values in registers; the intrinsic does not dereference pointers.
unsafe fn shuffle_corners(from: u64, next: u64) -> u64 {
    use std::arch::x86_64::*;
    let to = _mm_cvtsi64_si128(next as i64);
    let indices = _mm_and_si128(to, _mm_set1_epi8(7));
    let twists = _mm_and_si128(to, _mm_set1_epi8(24));
    let pieces = _mm_shuffle_epi8(_mm_cvtsi64_si128(from as i64), indices);
    let sum = _mm_add_epi8(pieces, twists);
    // Subtraction wraps on bytes below 24. Taking the unsigned minimum
    // reduces each twist modulo three, preserving the low piece bits.
    _mm_cvtsi128_si64(_mm_min_epu8(sum, _mm_sub_epi8(sum, _mm_set1_epi8(24)))) as u64
}

struct Step {
    original: Candidate,
    single_turn: bool,
    suffix: Corners,
}

fn steps(edge: &Phase) -> Vec<Step> {
    let mut suffix = Corners::of(&State::SOLVED);
    let mut result = Vec::with_capacity(edge.len());
    for word in edge.iter().rev() {
        let effect = State::SOLVED.apply(word);
        let original = Candidate {
            word: normalized(word),
            effect,
        };
        result.push(Step {
            original,
            single_turn: word.len() == 1,
            suffix,
        });
        suffix = Corners::of(&effect).compose(suffix);
    }
    result.reverse();
    result
}

impl Step {
    fn options(&self, equal_cost: bool, include_pure: bool) -> Vec<&Candidate> {
        let original = &self.original;
        let mut result = vec![original];
        if !self.single_turn {
            let length = original.word.len();
            for candidate in candidates(&original.effect, include_pure) {
                let size = candidate.word.len();
                if size > length + EXTRA_HTM {
                    break;
                }
                if (!equal_cost || size == length)
                    && (candidate.effect != original.effect || size < length)
                {
                    result.push(candidate);
                }
            }
        }
        result
    }
}

#[derive(Clone)]
struct Path<'a> {
    corners: Corners,
    edge: Vec<&'a Word>,
    cost: usize,
}

impl<'a> Path<'a> {
    fn new(initial: State) -> Self {
        Self {
            corners: Corners::of(&initial),
            edge: Vec::new(),
            cost: 0,
        }
    }

    fn push(&mut self, candidate: &'a Candidate) {
        self.corners = self.corners.compose(Corners::of(&candidate.effect));
        self.edge.push(&candidate.word);
        self.cost += candidate.word.len();
    }
}

fn original_path(initial: State, steps: &[Step]) -> Path<'_> {
    let mut path = Path::new(initial);
    for step in steps {
        path.push(&step.original);
    }
    path
}

struct Child {
    corners: Corners,
    cost: usize,
    parent: usize,
    candidate: usize,
}

fn beam<'a>(
    initial: State,
    steps: &'a [Step],
    equal_cost: bool,
    include_pure: bool,
    expanded: &mut usize,
) -> Vec<Path<'a>> {
    let mut paths = vec![Path::new(initial)];
    let mut positions = Vec::new();
    let mut children: Vec<Child> = Vec::new();
    for step in steps {
        let options = step.options(equal_cost, include_pure);
        let expansions = paths.len() * options.len();
        *expanded += expansions;
        if options.len() == 1 {
            // The only witness is the original step already used to predict
            // the suffix. Predictions stay the same and every cost grows by
            // the same amount, so the previous ordering still holds.
            for path in &mut paths {
                path.push(options[0]);
            }
            continue;
        }
        children.clear();
        children.reserve(expansions);
        // At most one slot per child, with load at most one half. Positions
        // point into the insertion-ordered list used for the stable tie break.
        let capacity = (2 * expansions).next_power_of_two();
        let shift = 64 - capacity.trailing_zeros();
        positions.clear();
        positions.resize(capacity, usize::MAX);
        for (p, path) in paths.iter().enumerate() {
            for (c, candidate) in options.iter().enumerate() {
                let corners = path.corners.compose(Corners::of(&candidate.effect));
                let cost = path.cost + candidate.word.len();
                let child = Child {
                    corners,
                    cost,
                    parent: p,
                    candidate: c,
                };
                // Multiplicative hashing projects all eight corner bytes into
                // the top bits. Check the entire state on a collision.
                let hash = corners.0.wrapping_mul(0x9e37_79b9_7f4a_7c15);
                let mut bucket = (hash >> shift) as usize;
                loop {
                    let index = positions[bucket];
                    if index == usize::MAX {
                        positions[bucket] = children.len();
                        children.push(child);
                        break;
                    }
                    let old = &mut children[index];
                    if old.corners == corners {
                        if cost < old.cost {
                            *old = child;
                        }
                        break;
                    }
                    bucket = (bucket + 1) & (capacity - 1);
                }
            }
        }
        let mut ranked: Vec<_> = children
            .iter()
            .enumerate()
            .map(|(index, child)| {
                let end = child.corners.compose(step.suffix);
                (
                    child.cost + corner_score(&end.cp(), &end.co()),
                    child.cost,
                    index,
                )
            })
            .collect();
        // Only the top paths need their witness histories copied. The index
        // makes Python's stable tie break explicit for both selection and sort.
        if ranked.len() > BEAM_WIDTH {
            ranked.select_nth_unstable(BEAM_WIDTH);
            ranked.truncate(BEAM_WIDTH);
        }
        ranked.sort_unstable();
        paths = ranked
            .into_iter()
            .map(|(_, _, index)| {
                let child = &children[index];
                let prefix = &paths[child.parent].edge;
                let mut edge = Vec::with_capacity(prefix.len() + 1);
                edge.extend_from_slice(prefix);
                edge.push(&options[child.candidate].word);
                Path {
                    corners: child.corners,
                    edge,
                    cost: child.cost,
                }
            })
            .collect();
    }
    paths
}

fn phase_length(phase: &Phase) -> usize {
    phase.iter().map(|w| normalized(w).len()).sum()
}

/// Baseline witnesses, followed by the alpha beam in its deterministic order.
/// The expansion count can be added to the caller's existing diagnostics.
///
/// # Panics
/// If `state` fails [`State::validate`].
pub fn finalists(state: State, edge: &Phase) -> (Vec<Phase>, usize) {
    state.assert_legal();
    let steps = steps(edge);
    let mut expanded = 0;
    let original = original_path(state, &steps);
    let paths = beam(state, &steps, false, false, &mut expanded);
    let words = std::iter::once(original)
        .chain(paths)
        .map(|path| path.edge.into_iter().cloned().collect())
        .collect();
    (words, expanded)
}

#[derive(Clone)]
struct Answer {
    cost: usize,
    phases: (Phase, Phase),
}

#[derive(Default)]
struct Completions {
    cache: HashMap<Corners, (Phase, usize)>,
    solves: usize,
}

impl Completions {
    // A losing candidate needs only its cost; materialize complete owned
    // words when it becomes the best so far. Ties retain the earlier answer.
    fn consider(&mut self, best: &mut Option<Answer>, path: &Path<'_>) {
        let (corner, corner_cost) = self.cache.entry(path.corners).or_insert_with(|| {
            self.solves += 1;
            let words = finish_corners(path.corners.at_cross(), true);
            let length = phase_length(&words);
            (words, length)
        });
        let cost = path.cost + *corner_cost;
        if best.as_ref().map_or(true, |old| cost < old.cost) {
            let edge = path.edge.iter().map(|w| (*w).clone()).collect();
            *best = Some(Answer {
                cost,
                phases: (edge, corner.clone()),
            });
        }
    }

    fn improve(&mut self, fallback: Answer, paths: Vec<Path<'_>>) -> Answer {
        let mut best = Some(fallback);
        for path in &paths {
            self.consider(&mut best, path);
        }
        best.unwrap()
    }
}

/// # Panics
/// If `state` fails [`State::validate`]. [`solve_selected`] and
/// [`compare_routes`] share this contract.
pub fn compare(state: State, include_pure: bool) -> Selections {
    state.assert_legal();
    let mut out = Selections::default();
    let start = Instant::now();
    let (frame, (edge, corner)) = best_frame_solution(state);
    let baseline_end = Instant::now();
    let initial = frame_state(frame, state);
    let steps = steps(&edge);
    let original = original_path(initial, &steps);
    let mut shortest = Path::new(initial);
    for step in &steps {
        let options = step.options(false, false);
        let cheapest = options.into_iter().min_by_key(|c| c.word.len()).unwrap();
        shortest.push(cheapest);
    }
    let corner_length = phase_length(&corner);
    let mut completions = Completions::default();
    completions
        .cache
        .insert(original.corners, (corner.clone(), corner_length));
    let baseline = Answer {
        cost: original.cost + corner_length,
        phases: (edge, corner),
    };
    let mut edge_only = None;
    completions.consider(&mut edge_only, &shortest);
    let edge_only = edge_only.unwrap();
    let mut expanded = 0;
    let equal = completions.improve(
        baseline.clone(),
        beam(initial, &steps, true, false, &mut expanded),
    );
    let fallback = if edge_only.cost < equal.cost {
        &edge_only
    } else {
        &equal
    };
    let lookahead = completions.improve(
        fallback.clone(),
        beam(initial, &steps, false, false, &mut expanded),
    );
    let alpha_end = Instant::now();
    let pure = include_pure.then(|| {
        completions.improve(
            lookahead.clone(),
            beam(initial, &steps, false, true, &mut expanded),
        )
    });
    let pure_end = Instant::now();
    for (name, answer) in [
        ("baseline", baseline),
        ("edge_only", edge_only),
        ("equal_cost", equal),
        ("lookahead", lookahead),
    ] {
        out.methods
            .insert(name, original_words(frame, answer.phases));
    }
    if let Some(answer) = pure {
        out.methods
            .insert("with_pure", original_words(frame, answer.phases));
    }
    out.counts.insert("expanded".into(), expanded);
    out.counts
        .insert("corner_solves".into(), completions.solves);
    out.seconds.insert(
        "baseline_seconds".into(),
        (baseline_end - start).as_secs_f64(),
    );
    out.seconds.insert(
        "selection_seconds".into(),
        (alpha_end - baseline_end).as_secs_f64(),
    );
    out.seconds
        .insert("pure_seconds".into(), (pure_end - alpha_end).as_secs_f64());
    out
}

pub fn solve_selected(state: State, include_pure: bool) -> (Phase, Phase) {
    let key = if include_pure {
        "with_pure"
    } else {
        "lookahead"
    };
    compare(state, include_pure).methods.remove(key).unwrap()
}

fn best_order(state: State, fixed: bool) -> (Answer, BTreeMap<String, usize>) {
    let (routes, diagnostics) = build_routes(state, fixed, ROUTE_LIMIT);
    let mut completions = Completions::default();
    let mut expanded = 0;
    let mut best = None;
    for route in &routes {
        let steps = steps(&route.edge);
        completions.consider(&mut best, &original_path(state, &steps));
        for path in beam(state, &steps, false, false, &mut expanded) {
            completions.consider(&mut best, &path);
        }
    }
    let counts = BTreeMap::from([
        ("expanded".into(), expanded),
        ("corner_solves".into(), completions.solves),
        ("routes".into(), routes.len()),
        ("decisions".into(), diagnostics.decisions),
        (
            "position_candidates".into(),
            diagnostics.position_candidates,
        ),
        ("flip_candidates".into(), diagnostics.flip_candidates),
    ]);
    (best.unwrap(), counts)
}

pub fn compare_routes(state: State) -> Selections {
    let mut out = Selections::default();
    let start = Instant::now();
    let baseline = solve_selected(state, false);
    out.seconds
        .insert("baseline_seconds".into(), start.elapsed().as_secs_f64());
    let mut best_cost = phase_length(&baseline.0) + phase_length(&baseline.1);
    let mut best_method = "baseline";
    out.methods.insert("baseline", baseline);
    for (name, fixed) in [("fixed", true), ("dynamic", false)] {
        let start = Instant::now();
        let (answer, counts) = best_order(state, fixed);
        out.seconds
            .insert(format!("{name}_seconds"), start.elapsed().as_secs_f64());
        if answer.cost < best_cost {
            best_cost = answer.cost;
            best_method = name;
        }
        out.methods.insert(name, answer.phases);
        for (key, value) in counts {
            out.counts.insert(format!("{name}_{key}"), value);
        }
    }
    out.methods
        .insert("portfolio", out.methods[best_method].clone());
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parse_word;

    #[test]
    fn partial_route_preserves_reference_finalist_order() {
        let state = State::SOLVED.apply(&parse_word("R U").unwrap());
        let route = vec![parse_word("U").unwrap(), parse_word("U' R U R'").unwrap()];
        let (paths, expansions) = finalists(state, &route);
        assert_eq!((expansions, paths.len()), (11, 11));
        assert_eq!(paths[0], route);
        assert_eq!(paths[1][1], parse_word("B' U' R U R' B").unwrap());
        assert_eq!(paths[2][1], parse_word("L U' R U R' L'").unwrap());
        assert_eq!(paths[3], route);
    }

    #[test]
    fn packed_and_portable_corner_actions_agree_with_cubies() {
        let mut seed = 0x01ac_600d_u32;
        let mut next_turn = || {
            seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
            ((seed >> 8) % 18) as u8
        };
        for sample in 0..256 {
            let scramble: Word = (0..24).map(|_| next_turn()).collect();
            let state = State::SOLVED.apply(&scramble);
            let suffix: Word = (0..sample % 17).map(|_| next_turn()).collect();
            let suffix = State::SOLVED.apply(&suffix);
            for token in 0..18 {
                let turn = State::SOLVED.apply(&[token]);
                for action in [turn, turn.compose(&suffix)] {
                    let expected = state.compose(&action);
                    let from = Corners::of(&state);
                    let next = Corners::of(&action);
                    for result in [from.compose(next), from.compose_scalar(next)] {
                        assert_eq!(result.cp(), expected.cp);
                        assert_eq!(result.co(), expected.co);
                    }
                }
            }
        }
    }
}
