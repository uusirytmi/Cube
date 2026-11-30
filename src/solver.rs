//! Constructive edge and corner solvers using the ordered Python catalogs.

use std::collections::HashMap;
use std::sync::OnceLock;

use crate::{tables::catalog, Phase, State, Word, TOKENS};

pub struct Cycle {
    pub slots: [usize; 3],
    pub sources: [usize; 3],
    pub variants: Vec<([u8; 3], Word)>,
}

struct Repair {
    cost: usize,
    words: [Word; 2],
}

#[derive(Clone, Copy, Default)]
struct Choice {
    rank: u32,
    variant: u8,
}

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

fn build_operations(corners: bool, cyclic: bool) -> Operations {
    let modulus = if corners { 3 } else { 2 };
    let mut indices = HashMap::new();
    let mut cycles = Vec::new();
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
            cycles.push(Cycle {
                slots,
                sources,
                variants: Vec::new(),
            });
            cycles.len() - 1
        });
        cycles[index].variants.push((delta, word.clone()));
    }

    let mut repairs: HashMap<u32, Repair> = HashMap::new();
    for cycle in &cycles {
        let order = cycle
            .slots
            .map(|i| cycle.sources.iter().position(|&j| j == i).unwrap());
        let reverse = &cycles[indices[&(cycle.slots, order.map(|j| cycle.slots[j]))]];
        for (first_delta, first) in &cycle.variants {
            for (second_delta, second) in &reverse.variants {
                let mut key = 0;
                for j in 0..3 {
                    let delta = (first_delta[order[j]] + second_delta[j]) % modulus;
                    key |= (delta as u32) << (cycle.slots[j] * 2);
                }
                let cost = first.len() + second.len();
                if key != 0 && repairs.get(&key).map_or(true, |old| cost < old.cost) {
                    repairs.insert(
                        key,
                        Repair {
                            cost,
                            words: [first.clone(), second.clone()],
                        },
                    );
                }
            }
        }
    }
    // Each table entry is the ordinary ranking on one three-cycle. It depends
    // only on which destination slots would be fixed and the 3 source twists.
    let max_len = cycles
        .iter()
        .flat_map(|c| &c.variants)
        .map(|(_, w)| w.len())
        .max()
        .unwrap();
    fn gcd(a: usize, b: usize) -> usize {
        if b == 0 {
            a
        } else {
            gcd(b, a % b)
        }
    }
    let denominator = cycles
        .iter()
        .flat_map(|c| &c.variants)
        .map(|(_, w)| w.len())
        .fold(1, |common, len| common / gcd(common, len) * len);
    let mut by_transfer = [[[0; 7]; 12]; 12];
    let base = modulus as usize;
    let patterns = base.pow(3);
    let mut placements = Vec::new();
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
                    // The shipped catalogs peak at 227,039; a new one must not wrap.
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
        let effects = cycle
            .variants
            .iter()
            .map(|(_, w)| State::SOLVED.apply(w))
            .collect();
        placements.push(Placement { choices, effects });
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

pub(crate) fn parity_options(state: State) -> u32 {
    let mut odd = false;
    for (i, &piece) in state.ep.iter().enumerate() {
        for &other in &state.ep[i + 1..] {
            odd ^= piece > other;
        }
    }
    if !odd {
        return 0;
    }
    let mut best = None;
    let mut options = 0;
    for (i, name) in TOKENS.iter().enumerate() {
        if name.ends_with('2') {
            continue;
        }
        let candidate = state.apply(&[i as u8]);
        let mut seen = [false; 12];
        let mut odd_cycles = 0;
        for start in 0..12 {
            let mut index = start;
            let mut length = 0;
            while !seen[index] {
                seen[index] = true;
                index = candidate.ep[index] as usize;
                length += 1;
            }
            odd_cycles += length % 2;
        }
        let solved = (0..12)
            .filter(|&j| candidate.ep[j] as usize == j && candidate.eo[j] == 0)
            .count();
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

/// Cost estimate for *legal* post-cross corner coordinates.
fn corner_score_direct(cp: &[u8; 8], co: &[u8; 8]) -> usize {
    let mut visited = [false; 8];
    let mut odd = 0;
    let mut counts = [0; 3];
    let mut even = [0; 4];
    let mut even_count = 0;
    for start in 0..8 {
        if visited[start] {
            continue;
        }
        let mut i = start;
        let mut twist = 0;
        let mut length = 0;
        while !visited[i] {
            visited[i] = true;
            length += 1;
            twist += co[i] as usize;
            i = cp[i] as usize;
        }
        if length % 2 == 1 {
            odd += 1;
            counts[twist % 3] += 1;
        } else {
            even[even_count] = twist % 3;
            even_count += 1;
        }
    }

    fn groups(counts: [usize; 3]) -> usize {
        let pairs = counts[1] % 3;
        pairs + (counts[1] + counts[2] - 2 * pairs) / 3
    }
    let repairs = match even_count {
        0 => groups(counts),
        2 => {
            counts[(even[0] + even[1]) % 3] += 1;
            groups(counts)
        }
        4 => {
            // All three pairings of four even-length cycles.
            let mut best = 8;
            for (a, b, c) in [(1, 2, 3), (2, 1, 3), (3, 1, 2)] {
                let mut merged = counts;
                merged[(even[0] + even[a]) % 3] += 1;
                merged[(even[b] + even[c]) % 3] += 1;
                best = best.min(groups(merged));
            }
            best
        }
        _ => 8, // odd corner permutation has no full pairing
    };
    9 * ((8 - odd) / 2) + 16 * repairs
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
        let mut odd = Vec::new();
        let mut even = Vec::new();
        let mut seen = 0u8;
        for i in 0..8 {
            if seen & (1 << i) == 0 {
                let mut j = i;
                let mut mask = 0u8;
                while mask & (1 << j) == 0 {
                    mask |= 1 << j;
                    j = permutation[j] as usize;
                }
                seen |= mask;
                if mask.count_ones() % 2 == 0 {
                    even.push(mask);
                } else {
                    odd.push(mask);
                }
            }
        }
        if even.len() % 2 == 0 {
            let placements = (8 - odd.len()) / 2;
            let mut rule = if even.len() == 4 {
                // Only the 105 permutations of four disjoint swaps have
                // several pairings of even cycles to compare.
                Scoring {
                    groups: 0,
                    ..Scoring::default()
                }
            } else {
                if even.len() == 2 {
                    odd.push(even[0] | even[1]);
                }
                odd.sort_unstable();
                let groups = odd.len() as u8;
                let partition = *partitions.entry(odd.clone()).or_insert_with(|| {
                    sums.push(twist_sums(&odd));
                    (sums.len() - 1) as u16
                });
                Scoring {
                    penultimate: 0,
                    base: (9 * placements) as u8,
                    groups,
                    partition,
                }
            };
            rule.penultimate = permutation[6];
            by_permutation[perm_index(&permutation)] = rule;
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
    if scoring.groups == 0 || scoring.penultimate != cp[6] {
        return corner_score_direct(cp, co);
    }
    let base = scoring.base as usize;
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
