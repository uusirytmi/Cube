//! Constructive edge and corner solvers using the ordered Python catalogs.

use std::collections::HashMap;
use std::sync::OnceLock;

use crate::{tables::catalog, Phase, State, Word, TOKENS};

pub struct Cycle {
    pub slots: [usize; 3],
    pub sources: [usize; 3],
    pub variants: Vec<([u8; 3], Word)>,
}

pub(crate) struct Repair {
    pub(crate) cost: usize,
    pub(crate) words: [Word; 2],
}

#[derive(Clone, Copy, Default)]
struct Choice {
    rank: u32,
    variant: u8,
}

#[derive(Default)]
struct Placement {
    choices: Vec<Choice>,
    effects: Vec<State>,
}

pub struct Operations {
    // Bits identify the directed cycles that send a source slot to a destination.
    by_transfer: [[[u64; 7]; 12]; 12],
    placements: Vec<Placement>,
    pub cycles: Vec<Cycle>,
    repairs: HashMap<u32, Repair>,
}

fn coordinates(state: &State, corners: bool) -> (&[u8], &[u8]) {
    if corners {
        (&state.cp, &state.co)
    } else {
        (&state.ep, &state.eo)
    }
}

/// Combine a directed three-cycle and its inverse permutation. The key packs
/// the resulting orientation changes in two bits per slot. Keep first-seen
/// effect order for route branching; the basic solver only looks up by key.
pub(crate) fn orientation_repairs(
    cycles: &[Cycle],
    modulus: u8,
    lexical_ties: bool,
) -> Vec<(u32, Repair)> {
    let by_permutation: HashMap<_, _> = cycles.iter().map(|c| ((c.slots, c.sources), c)).collect();
    let mut repairs = Vec::new();
    let mut positions = HashMap::new();
    for c in cycles {
        let order = c
            .slots
            .map(|i| c.sources.iter().position(|&j| j == i).unwrap());
        let reverse = by_permutation[&(c.slots, order.map(|j| c.slots[j]))];
        for (delta, first) in &c.variants {
            for (undo, second) in &reverse.variants {
                let mut key = 0;
                for j in 0..3 {
                    let twist = (delta[order[j]] + undo[j]) % modulus;
                    key |= (twist as u32) << (c.slots[j] * 2);
                }
                if key == 0 {
                    continue;
                }
                let cost = first.len() + second.len();
                let witness = || Repair {
                    cost,
                    words: [first.clone(), second.clone()],
                };
                if let Some(&index) = positions.get(&key) {
                    let (_, old): &mut (u32, Repair) = &mut repairs[index];
                    // Each word has its own boundary in Python tuple comparison.
                    let compare_words = |a: &Word, b: &Word| {
                        a.iter()
                            .map(|&m| TOKENS[m as usize])
                            .cmp(b.iter().map(|&m| TOKENS[m as usize]))
                    };
                    if cost < old.cost
                        || (cost == old.cost
                            && lexical_ties
                            && compare_words(first, &old.words[0])
                                .then_with(|| compare_words(second, &old.words[1]))
                                .is_lt())
                    {
                        *old = witness();
                    }
                } else {
                    positions.insert(key, repairs.len());
                    repairs.push((key, witness()));
                }
            }
        }
    }
    repairs
}

fn build_operations(corners: bool, cyclic: bool) -> Operations {
    let modulus = if corners { 3 } else { 2 };
    let mut indices = HashMap::new();
    let mut cycles = Vec::new();
    let mut placements = Vec::new();
    for word in catalog(corners, cyclic) {
        let state = State::SOLVED.apply(word);
        let (perm, ori) = coordinates(&state, corners);
        let mut moved = (0..perm.len()).filter(|&i| perm[i] as usize != i);
        let slots: [usize; 3] =
            std::array::from_fn(|_| moved.next().expect("expected a three-cycle"));
        assert!(moved.next().is_none());
        let sources = slots.map(|i| perm[i] as usize);
        let delta = slots.map(|i| ori[i]);
        let index = *indices.entry((slots, sources)).or_insert_with(|| {
            placements.push(Placement::default());
            cycles.push(Cycle {
                slots,
                sources,
                variants: Vec::new(),
            });
            cycles.len() - 1
        });
        cycles[index].variants.push((delta, word.clone()));
        placements[index].effects.push(state);
    }

    let repairs = orientation_repairs(&cycles, modulus, false)
        .into_iter()
        .collect();
    // Each table entry is the ordinary ranking on one three-cycle. It depends
    // only on which destination slots would be fixed and the 3 source twists.
    fn gcd(a: usize, b: usize) -> usize {
        if b == 0 {
            a
        } else {
            gcd(b, a % b)
        }
    }
    let mut max_len = 0;
    let mut denominator = 1;
    for (_, word) in cycles.iter().flat_map(|c| &c.variants) {
        let len = word.len();
        max_len = max_len.max(len);
        denominator = denominator / gcd(denominator, len) * len;
    }
    let mut by_transfer = [[[0; 7]; 12]; 12];
    let base = modulus as usize;
    let patterns = base.pow(3);
    for (i, cycle) in cycles.iter().enumerate() {
        for j in 0..3 {
            by_transfer[cycle.sources[j]][cycle.slots[j]][i / 64] |= 1 << (i % 64);
        }
        let mut choices = vec![Choice::default(); 8 * patterns];
        for mask in 1usize..8 {
            let fixed = mask.count_ones() as usize;
            for pattern in 0..patterns {
                let orientation = [
                    pattern % base,
                    pattern / base % base,
                    pattern / (base * base),
                ];
                let best = &mut choices[mask * patterns + pattern];
                for (variant, (change, word)) in cycle.variants.iter().enumerate() {
                    let oriented = (0..3)
                        .filter(|&j| {
                            mask & (1 << j) != 0
                                && (orientation[j] + change[j] as usize) % base == 0
                        })
                        .count();
                    // Encode (gain / raw length, oriented, fixed, -raw length)
                    // exactly using the common denominator of the catalog.
                    let scaled = (fixed + 2 * oriented) * denominator / word.len();
                    let rank = ((scaled * 4 + oriented) * 4 + fixed) * (max_len + 1) + max_len
                        - word.len();
                    // A larger catalog must not silently change candidate ordering by wrapping.
                    let rank = u32::try_from(rank).expect("placement rank exceeds u32");
                    if rank > best.rank {
                        *best = Choice {
                            rank,
                            variant: variant as u8,
                        };
                    }
                }
            }
        }
        placements[i].choices = choices;
    }
    Operations {
        cycles,
        repairs,
        by_transfer,
        placements,
    }
}

pub fn operations(corners: bool, cyclic: bool) -> &'static Operations {
    static TABLES: [OnceLock<Operations>; 4] = [
        OnceLock::new(),
        OnceLock::new(),
        OnceLock::new(),
        OnceLock::new(),
    ];
    TABLES[corners as usize * 2 + cyclic as usize].get_or_init(|| build_operations(corners, cyclic))
}

fn place(mut state: State, corners: bool, cyclic: bool) -> (State, Phase) {
    let modulus = if corners { 3 } else { 2 };
    let mut result = Vec::new();
    let ops = operations(corners, cyclic);
    loop {
        let (perm, ori) = coordinates(&state, corners);
        if perm.iter().enumerate().all(|(i, &p)| i == p as usize) {
            return (state, result);
        }
        let mut candidates = [0u64; 7];
        for (src, &piece) in perm.iter().enumerate() {
            if src != piece as usize {
                let transfer = &ops.by_transfer[src][piece as usize];
                for (out, mask) in candidates.iter_mut().zip(transfer) {
                    *out |= mask;
                }
            }
        }
        let mut best = 0;
        let mut selected = None;
        // Visit only actions that place some piece, in catalog insertion order.
        for (chunk, mut bits) in candidates.into_iter().enumerate() {
            while bits != 0 {
                let i = chunk * 64 + bits.trailing_zeros() as usize;
                bits &= bits - 1;
                let cycle = &ops.cycles[i];
                if cycle.slots.iter().any(|&s| perm[s] as usize == s) {
                    continue;
                }
                let mut fixed = 0;
                for j in 0..3 {
                    fixed |= ((perm[cycle.sources[j]] as usize == cycle.slots[j]) as usize) << j;
                }
                let [a, b, c] = cycle.sources.map(|s| ori[s] as usize);
                let index = ((fixed * modulus + c) * modulus + b) * modulus + a;
                let choice = ops.placements[i].choices[index];
                if choice.rank > best {
                    best = choice.rank;
                    selected = Some((i, choice.variant as usize));
                }
            }
        }
        let (i, variant) = selected.expect("expected an even permutation of the phase pieces");
        state = state.compose(&ops.placements[i].effects[variant]);
        result.push(ops.cycles[i].variants[variant].1.clone());
    }
}

#[derive(Clone)]
struct Plan {
    cost: usize,
    repairs: Vec<u32>,
}

// Two bits per slot encode its required orientation change. All groups
// contain the first defect. Pairs precede triples, in lexicographic slot order.
fn partition(
    key: u32,
    slots: usize,
    corners: bool,
    ops: &Operations,
    memo: &mut HashMap<u32, Option<Plan>>,
) -> Option<Plan> {
    if key == 0 {
        return Some(Plan {
            cost: 0,
            repairs: Vec::new(),
        });
    }
    if let Some(plan) = memo.get(&key) {
        return plan.clone();
    }
    let first = key.trailing_zeros() as usize / 2;
    let field = |i: usize| key & (3 << (2 * i));
    let head = field(first);
    let mut best: Option<Plan> = None;
    let mut consider = |group: u32| {
        if let Some(repair) = ops.repairs.get(&group) {
            if let Some(tail) = partition(key ^ group, slots, corners, ops, memo) {
                let cost = repair.cost + tail.cost;
                if best.as_ref().map_or(true, |p| cost < p.cost) {
                    let mut repairs = vec![group];
                    repairs.extend(tail.repairs);
                    best = Some(Plan { cost, repairs });
                }
            }
        }
    };
    for b in first + 1..slots {
        if field(b) != 0 {
            consider(head | field(b));
        }
    }
    if corners {
        for b in first + 1..slots {
            if field(b) != 0 {
                for c in b + 1..slots {
                    if field(c) != 0 {
                        consider(head | field(b) | field(c));
                    }
                }
            }
        }
    }
    memo.insert(key, best.clone());
    best
}

fn orient(ori: &[u8], corners: bool, cyclic: bool) -> Phase {
    let modulus = if corners { 3 } else { 2 };
    let mut key = 0;
    for (slot, &value) in ori.iter().enumerate() {
        key |= (((modulus - value) % modulus) as u32) << (2 * slot);
    }
    if key == 0 {
        return Vec::new();
    }
    let ops = operations(corners, cyclic);
    let plan = partition(key, ori.len(), corners, ops, &mut HashMap::new())
        .expect("orientation sum must vanish");
    plan.repairs
        .into_iter()
        .flat_map(|k| ops.repairs[&k].words.clone())
        .collect()
}

/// Slot masks of a cubie permutation's disjoint cycles.
fn permutation_cycles(perm: &[u8]) -> impl Iterator<Item = u16> + '_ {
    let mut unseen = (1u16 << perm.len()) - 1;
    std::iter::from_fn(move || {
        if unseen == 0 {
            return None;
        }
        let before = unseen;
        let mut slot = unseen.trailing_zeros() as usize;
        while unseen & (1 << slot) != 0 {
            unseen ^= 1 << slot;
            slot = perm[slot] as usize;
        }
        Some(before ^ unseen)
    })
}

pub(crate) fn parity_options(state: State) -> u32 {
    if crate::permutation_parity(&state.ep) != Some(true) {
        return 0;
    }
    let mut best = None;
    let mut options = 0;
    for (i, name) in TOKENS.iter().enumerate() {
        if name.ends_with('2') {
            continue;
        }
        let candidate = state.apply(&[i as u8]);
        let odd_cycles = permutation_cycles(&candidate.ep)
            .filter(|mask| mask.count_ones() % 2 != 0)
            .count();
        let solved = (0..12).filter(|&j| candidate.edge_solved(j)).count();
        let rank = (odd_cycles, solved);
        if best.map_or(true, |old| rank > old) {
            best = Some(rank);
            options = 0;
        }
        if best == Some(rank) {
            options |= 1 << i;
        }
    }
    options
}

pub fn parity_turn(state: State) -> Word {
    let options = parity_options(state);
    if options == 0 {
        Vec::new()
    } else {
        vec![options.trailing_zeros() as u8]
    }
}

/// Solve corners after Phase E, rejecting a malformed or incomplete boundary.
pub fn solve_corners(state: State, cyclic: bool) -> Result<Phase, &'static str> {
    state.validate()?;
    if state.ep != State::SOLVED.ep || state.eo != State::SOLVED.eo {
        return Err("Phase C requires all edges in their solved positions and orientations");
    }
    Ok(finish_corners(state, cyclic))
}

pub(crate) fn finish_corners(state: State, cyclic: bool) -> Phase {
    let (placed, mut result) = place(state, true, cyclic);
    result.extend(orient(&placed.co, true, cyclic));
    result
}

/// Solve a legal state as raw edge and corner macros.
///
/// # Panics
/// If `state` fails [`State::validate`].
pub fn solve(state: State, cyclic: bool) -> (Phase, Phase) {
    state.assert_legal();
    solve_with_turn(state, cyclic, parity_turn(state))
}

pub(crate) fn solve_with_turn(state: State, cyclic: bool, turn: Word) -> (Phase, Phase) {
    let (mut boundary, placements) = place(state.apply(&turn), false, cyclic);
    let mut edges = Vec::new();
    if !turn.is_empty() {
        edges.push(turn);
    }
    edges.extend(placements);
    for word in orient(&boundary.eo, false, cyclic) {
        boundary = boundary.apply(&word);
        edges.push(word);
    }
    (edges, finish_corners(boundary, cyclic))
}

// Score cycle partitions once, independent of orientation. On an even
// permutation its first six slots determine both remaining slots.
fn perm_index(cp: &[u8; 8]) -> usize {
    (cp[0] as usize)
        | (cp[1] as usize) << 3
        | (cp[2] as usize) << 6
        | (cp[3] as usize) << 9
        | (cp[4] as usize) << 12
        | (cp[5] as usize) << 15
}

#[derive(Clone, Copy, Default)]
struct Scoring {
    penultimate: u8,
    odd_score: u8,
    base: u8,
    groups: u8,
    partition: u16,
}

struct TwistSums {
    first: [u32; 81],
    last: [u32; 81],
    first_mask: u64,
}

struct ScoreTables {
    by_permutation: Vec<Scoring>,
    sums: Vec<TwistSums>,
}

fn twist_sums(groups: &[u8]) -> TwistSums {
    // Each three-bit lane holds one group's sum modulo three. Two such
    // partial sums can be added without carrying into adjacent groups.
    let half = |start: usize| {
        std::array::from_fn(|mut code| {
            let mut trits = [0u32; 4];
            for trit in &mut trits {
                *trit = (code % 3) as u32;
                code /= 3;
            }
            let mut packed = 0;
            for (group, &mask) in groups.iter().enumerate() {
                let mut sum = 0;
                for (i, value) in trits.iter().enumerate() {
                    if mask & (1 << (start + i)) != 0 {
                        sum += value;
                    }
                }
                packed |= (sum % 3) << (3 * group);
            }
            packed
        })
    };
    let first_mask = u64::from_le_bytes(std::array::from_fn(|i| {
        if groups[0] & (1 << i) != 0 {
            255
        } else {
            0
        }
    }));
    TwistSums {
        first: half(0),
        last: half(4),
        first_mask,
    }
}

fn build_scores() -> ScoreTables {
    let mut by_permutation = vec![Scoring::default(); 1 << 18];
    let mut sums = Vec::new();
    let mut partitions = HashMap::new();
    // Enumerate all permutations in lexicographic order; cycle parity below
    // selects the 20,160 applicable to a post-cross corner state.
    let mut permutation = State::SOLVED.cp;
    loop {
        let (mut odd, even): (Vec<u8>, Vec<u8>) = permutation_cycles(&permutation)
            .map(|mask| mask as u8)
            .partition(|mask| mask.count_ones() % 2 != 0);
        let placements = (8 - odd.len()) / 2;
        let rule = &mut by_permutation[perm_index(&permutation)];
        if even.len() % 2 != 0 {
            // A partial route can leave odd parity. The original heuristic
            // assigns eight repair groups when an even cycle is unpaired.
            rule.odd_score = (9 * placements + 16 * 8) as u8;
        } else {
            rule.penultimate = permutation[6];
            rule.base = (9 * placements) as u8;
            // Four disjoint swaps need three different pairings at query time.
            // All other even permutations have a unique grouping.
            if even.len() < 4 {
                if even.len() == 2 {
                    odd.push(even[0] | even[1]);
                }
                odd.sort_unstable();
                rule.groups = odd.len() as u8;
                rule.partition = *partitions.entry(odd.clone()).or_insert_with(|| {
                    sums.push(twist_sums(&odd));
                    (sums.len() - 1) as u16
                });
            }
        }
        let Some(i) = (0..7).rev().find(|&i| permutation[i] < permutation[i + 1]) else {
            break;
        };
        let j = (i + 1..8)
            .rev()
            .find(|&j| permutation[j] > permutation[i])
            .unwrap();
        permutation.swap(i, j);
        permutation[i + 1..].reverse();
    }
    ScoreTables {
        by_permutation,
        sums,
    }
}

/// Projected HTM for legal post-cross corners; identical to evaluating the
/// twists directly on each odd cycle and each pair of even cycles.
pub fn corner_score(cp: &[u8; 8], co: &[u8; 8]) -> usize {
    static TABLES: OnceLock<ScoreTables> = OnceLock::new();
    let tables = TABLES.get_or_init(build_scores);
    let scoring = tables.by_permutation[perm_index(cp)];
    if scoring.penultimate != cp[6] {
        return scoring.odd_score as usize;
    }
    let base = scoring.base as usize;
    if scoring.groups == 0 {
        // Four disjoint swaps: pair the swap containing slot 0 with each of
        // the other three. If one pair has zero twist, its complement does
        // too. Otherwise a single opposite-twist repair is necessary.
        let first = co[0] + co[cp[0] as usize];
        let balanced = (1..8).any(|i| {
            let mate = cp[i] as usize;
            i < mate && (first + co[i] + co[mate]) % 3 == 0
        });
        return base + 16 * usize::from(!balanced);
    }
    if scoring.groups == 1 {
        return base;
    }
    let sums = &tables.sums[scoring.partition as usize];
    let corners = u64::from_le_bytes(*co);
    if scoring.groups == 2 {
        // Since total twist vanishes, the two groups are either both
        // balanced or one opposite-twist pair.
        let sum = (corners & sums.first_mask).wrapping_mul(0x0101010101010101) >> 56;
        return base + 16 * usize::from(sum % 3 != 0);
    }
    // Dot product with [1,3,9,27] in each four-byte half. Every possible
    // partial sum fits in its byte, so the high byte is the base-three index.
    let code = |half: u32| (half.wrapping_mul(0x0103091b) >> 24) as usize;
    let packed = sums.first[code(corners as u32)] + sums.last[code((corners >> 32) as u32)];
    let lanes = 0x249249u32;
    let low = packed & lanes;
    let mid = (packed >> 1) & lanes;
    let high = (packed >> 2) & lanes;
    // The lane totals are 0..4. Counts equal to 1 mod 3 occur at 1 and 4.
    let ones = ((low & !mid) | high).count_ones() as usize;
    let twos = (mid & !low).count_ones() as usize;
    let pairs = ones % 3;
    base + 16 * (pairs + (ones + twos - 2 * pairs) / 3)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parse_word;

    #[test]
    fn repair_catalogs_cover_edge_pairs_and_corner_pairs_and_triples() {
        for cyclic in [false, true] {
            assert_eq!(operations(false, cyclic).repairs.len(), 66);
            assert_eq!(operations(true, cyclic).repairs.len(), 168);
        }
    }

    #[test]
    fn placement_ranks_reach_the_derived_catalog_bounds() {
        for cyclic in [false, true] {
            for (corners, bound) in [(false, 47_691), (true, 227_031)] {
                let maximum = operations(corners, cyclic)
                    .placements
                    .iter()
                    .flat_map(|p| &p.choices)
                    .map(|c| c.rank)
                    .max();
                assert_eq!(maximum, Some(bound));
            }
        }
    }

    #[test]
    fn python_catalog_order_and_repair_ties() {
        // Python solver on a scramble that takes different equal-cost branches
        // under the two catalogs. Compare raw words, before normalization.
        let state = State::SOLVED.apply(&parse_word("U2 R' F D' B2 L U F2 R").unwrap());
        let cases: [(bool, &[&str], &[&str]); 2] = [
            (
                false,
                &[
                    "D2 R D' R' D D2",
                    "D' R U' R U R' R' D",
                    "B2 D' R D R' B2",
                    "U' F' L F L' U",
                    "F' U U' R U R' U' F",
                    "F' U U F' U' F U' F",
                ],
                &[
                    "U U R' D R U' R' D' R U'",
                    "D R' D R U R' D' R U' D'",
                    "B R' F R B' R' F' R",
                    "B2 U' R U L U' R' U L' B2",
                ],
            ),
            (
                true,
                &[
                    "D2 R D' R' D D2",
                    "D' R U' R U R' R' D",
                    "U' U' F U F' U",
                    "U B2 D' R D R' B2 U'",
                    "L F L' F'",
                    "F F U' F' U F'",
                ],
                &[
                    "L B' R B L' B' R' B",
                    "D' R' U' R D R' U R",
                    "F L B L' F' L B' L'",
                    "B D' R U' R' D R U R' B'",
                ],
            ),
        ];
        for (cyclic, edge, corner) in cases {
            let phase = |names: &[&str]| {
                names
                    .iter()
                    .map(|s| parse_word(s).unwrap())
                    .collect::<Phase>()
            };
            let solution = solve(state, cyclic);
            assert_eq!(solution, (phase(edge), phase(corner)));
            let boundary = solution.0.iter().fold(state, |s, w| s.apply(w));
            assert_eq!(solve_corners(boundary, cyclic).unwrap(), solution.1);
            assert_eq!(
                solution.1.iter().fold(boundary, |s, w| s.apply(w)),
                State::SOLVED
            );
        }
    }

    #[test]
    fn score_pairs_even_cycles_and_handles_twists_in_place() {
        let swaps = [1, 0, 3, 2, 5, 4, 7, 6];
        assert_eq!(corner_score(&swaps, &[1, 0, 1, 0, 2, 0, 2, 0]), 36);
        assert_eq!(
            corner_score(&State::SOLVED.cp, &[1, 1, 1, 2, 2, 2, 0, 0]),
            32
        );
    }
}

#[cfg(test)]
#[path = "../verification/corner_score_exhaustive.rs"]
mod corner_score_exhaustive;
