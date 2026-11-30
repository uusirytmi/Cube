//! Relabel both slots and stickers with each proper rotation in catalog order.

use std::collections::VecDeque;
use std::sync::OnceLock;

use crate::{
    normalized,
    solver::{parity_options, solve_with_turn},
    Phase, State,
};

const FACES: &[u8; 6] = b"URFDLB";
const CORNERS: [&[u8]; 8] = [
    b"URF", b"UFL", b"ULB", b"UBR", b"DFR", b"DLF", b"DBL", b"DRB",
];
const EDGES: [&[u8]; 12] = [
    b"UR", b"UF", b"UL", b"UB", b"DR", b"DF", b"DL", b"DB", b"FR", b"FL", b"BL", b"BR",
];

struct Frame {
    backwards: [u8; 18],
    corners: [(usize, u8); 8],
    edges: [(usize, u8); 12],
}

fn face_id(c: u8) -> usize {
    FACES.iter().position(|&f| c == f).unwrap()
}

fn slot_map<const N: usize>(names: &[&[u8]; N], rename: &[usize; 6]) -> [(usize, u8); N] {
    std::array::from_fn(|old| {
        let renamed: Vec<_> = names[old]
            .iter()
            .map(|&f| FACES[rename[face_id(f)]])
            .collect();
        let new = names
            .iter()
            .position(|slot| renamed.iter().all(|face| slot.contains(face)))
            .unwrap();
        let offset = names[new].iter().position(|&f| f == renamed[0]).unwrap();
        (new, offset as u8)
    })
}

fn frames() -> &'static [Frame] {
    static FRAMES: OnceLock<Vec<Frame>> = OnceLock::new();
    FRAMES.get_or_init(|| {
        // Follow the two rotation generators and breadth-first traversal of
        // acm.catalog.rotated_words. Frame order resolves equal HTM totals.
        let rotations = [[2, 1, 3, 5, 4, 0], [0, 5, 1, 3, 2, 4]];
        let identity = [0, 1, 2, 3, 4, 5];
        let mut seen = vec![identity];
        let mut queue = VecDeque::from([identity]);
        let mut frames = Vec::new();
        while let Some(rename) = queue.pop_front() {
            let backwards = std::array::from_fn(|t| {
                let original = rename.iter().position(|&i| i == t / 3).unwrap();
                (original * 3 + t % 3) as u8
            });
            frames.push(Frame {
                backwards,
                corners: slot_map(&CORNERS, &rename),
                edges: slot_map(&EDGES, &rename),
            });
            for rotation in rotations {
                let rotated = rename.map(|i| rotation[i]);
                if !seen.contains(&rotated) {
                    seen.push(rotated);
                    queue.push_back(rotated);
                }
            }
        }
        assert_eq!(frames.len(), 24);
        frames
    })
}

fn remap<const N: usize>(
    perm: &[u8; N],
    ori: &[u8; N],
    slots: &[(usize, u8); N],
    modulus: u8,
) -> ([u8; N], [u8; N]) {
    let mut new_perm = [0; N];
    let mut new_ori = [0; N];
    for i in 0..N {
        let (slot, slot_offset) = slots[i];
        let (piece, piece_offset) = slots[perm[i] as usize];
        new_perm[slot] = piece as u8;
        new_ori[slot] = (ori[i] + slot_offset + modulus - piece_offset) % modulus;
    }
    (new_perm, new_ori)
}

pub fn frame_state(index: usize, state: State) -> State {
    let frame = &frames()[index];
    let (cp, co) = remap(&state.cp, &state.co, &frame.corners, 3);
    let (ep, eo) = remap(&state.ep, &state.eo, &frame.edges, 2);
    State { cp, co, ep, eo }
}

pub fn original_words(index: usize, mut phases: (Phase, Phase)) -> (Phase, Phase) {
    let frame = &frames()[index];
    for word in phases.0.iter_mut().chain(&mut phases.1) {
        for turn in word {
            *turn = frame.backwards[*turn as usize];
        }
    }
    phases
}

/// # Panics
/// If `state` fails [`State::validate`].
pub fn best_frame_solution(state: State) -> (usize, (Phase, Phase)) {
    state.assert_legal();
    let mut best = None;
    let mut shortest = usize::MAX;
    // A relabeling preserves cycle lengths and the number of solved edges.
    // The same physical turns tie in every frame; only their local order changes.
    let parity = parity_options(state);
    for (i, frame) in frames().iter().enumerate() {
        let turn: Vec<_> = frame
            .backwards
            .iter()
            .position(|p| parity & (1 << p) != 0)
            .map(|token| token as u8)
            .into_iter()
            .collect();
        let phases = solve_with_turn(frame_state(i, state), true, turn);
        let htm = phases
            .0
            .iter()
            .chain(&phases.1)
            .map(|w| normalized(w).len())
            .sum();
        if htm < shortest {
            shortest = htm;
            best = Some((i, phases));
        }
    }
    best.unwrap()
}

pub fn solve_frames(state: State) -> (Phase, Phase) {
    let (frame, phases) = best_frame_solution(state);
    original_words(frame, phases)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parse_word;

    #[test]
    fn python_winning_frame_and_frame_back_translation() {
        let state = State::SOLVED.apply(&parse_word("U2 R' F D' B2 L U F2 R").unwrap());
        let (frame, solution) = best_frame_solution(state);
        assert_eq!(frame, 6);
        let (edge, corner) = original_words(frame, solution);
        let expected_edge = [
            "D2 R D' R' D D2",
            "D F2 L D' L' D F2 D'",
            "U' U' F U F' U",
            "D B' U' L U L' B D'",
            "F' R F R'",
            "D R' D' R",
        ];
        let expected_corner = [
            "F D F' U F D' F' U'",
            "U2 F R' F' L' F R F' L U2",
            "D2 F2 U L' D L U' L' D' L F2 D2",
        ];
        let words = |s: &[&str]| s.iter().map(|w| parse_word(w).unwrap()).collect::<Phase>();
        assert_eq!(edge, words(&expected_edge));
        assert_eq!(corner, words(&expected_corner));
        for i in 0..24 {
            for token in 0..18 {
                let original = original_words(i, (vec![vec![token]], vec![])).0;
                assert_eq!(
                    frame_state(i, state.apply(&original[0])),
                    frame_state(i, state).apply(&[token])
                );
            }
        }
    }
}
