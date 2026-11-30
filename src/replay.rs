//! Replay the 48 movable sticker colors independently of the cubie move tables.
use std::sync::LazyLock;

use crate::{Phase, State, TOKENS};

const CORNERS: [[u8; 3]; 8] = [
    *b"URF", *b"UFL", *b"ULB", *b"UBR", *b"DFR", *b"DLF", *b"DBL", *b"DRB",
];
const EDGES: [[u8; 2]; 12] = [
    *b"UR", *b"UF", *b"UL", *b"UB", *b"DR", *b"DF", *b"DL", *b"DB", *b"FR", *b"FL", *b"BL", *b"BR",
];
type Vector = [i8; 3];
type Colors = [u8; 48];

fn normal(face: u8) -> Vector {
    match face {
        b'R' => [1, 0, 0],
        b'L' => [-1, 0, 0],
        b'U' => [0, 1, 0],
        b'D' => [0, -1, 0],
        b'F' => [0, 0, 1],
        b'B' => [0, 0, -1],
        _ => unreachable!("unknown internal face name"),
    }
}

fn dot(a: Vector, b: Vector) -> i8 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

fn clockwise(v: Vector, axis: Vector) -> Vector {
    // Negative quarter turn about the face's outward unit normal.
    let along = dot(v, axis);
    let [x, y, z] = v;
    let [a, b, c] = axis;
    [
        along * a + y * c - z * b,
        along * b + z * a - x * c,
        along * c + x * b - y * a,
    ]
}

static STICKER_TURNS: LazyLock<[[usize; 48]; 18]> = LazyLock::new(|| {
    let mut stickers = Vec::with_capacity(48);
    for slot in CORNERS
        .iter()
        .map(|s| s.as_slice())
        .chain(EDGES.iter().map(|s| s.as_slice()))
    {
        let mut position = [0; 3];
        for &face in slot {
            let direction = normal(face);
            for i in 0..3 {
                position[i] += direction[i];
            }
        }
        for &face in slot {
            stickers.push((position, normal(face)));
        }
    }
    std::array::from_fn(|index| {
        let token = TOKENS[index].as_bytes();
        let axis = normal(token[0]);
        let turns = match token.get(1) {
            None => 1,
            Some(b'2') => 2,
            Some(b'\'') => 3,
            _ => unreachable!(),
        };
        let mut sources = [0; 48];
        for (source, &(mut position, mut direction)) in stickers.iter().enumerate() {
            if dot(position, axis) == 1 {
                for _ in 0..turns {
                    position = clockwise(position, axis);
                    direction = clockwise(direction, axis);
                }
            }
            let destination = stickers
                .iter()
                .position(|&s| s == (position, direction))
                .unwrap();
            sources[destination] = source;
        }
        sources
    })
});

fn paint<const N: usize, const F: usize>(
    output: &mut [u8],
    names: &[[u8; F]; N],
    perm: &[u8; N],
    ori: &[u8; N],
) {
    for (slot, faces) in output.chunks_exact_mut(F).enumerate() {
        let piece = &names[perm[slot] as usize];
        for (i, color) in faces.iter_mut().enumerate() {
            *color = piece[(i + F - ori[slot] as usize) % F];
        }
    }
}

fn colors(state: State) -> Colors {
    let mut facelets = [0; 48];
    paint(&mut facelets[..24], &CORNERS, &state.cp, &state.co);
    paint(&mut facelets[24..], &EDGES, &state.ep, &state.eo);
    facelets
}

fn replay_macro(state: &mut State, stickers: &mut Colors, word: &[u8]) -> Result<(), String> {
    for &token in word {
        let permutation = STICKER_TURNS
            .get(token as usize)
            .ok_or_else(|| format!("unknown face turn {token}"))?;
        *stickers = std::array::from_fn(|i| stickers[permutation[i]]);
    }
    *state = state.apply(word);
    if *stickers != colors(*state) {
        return Err("cubie and sticker models disagree".into());
    }
    Ok(())
}

fn complete_cross(state: State) -> bool {
    state.ep == State::SOLVED.ep && state.eo == State::SOLVED.eo
}

/// Verify each macro exit and return the E trace, including the initial state.
pub fn verified_traces(
    mut state: State,
    edge: &Phase,
    corner: &Phase,
) -> Result<Vec<State>, String> {
    state.validate()?;
    let mut stickers = colors(state);
    let mut trace = Vec::with_capacity(edge.len() + 1);
    trace.push(state);
    for (index, word) in edge.iter().enumerate() {
        replay_macro(&mut state, &mut stickers, word)
            .map_err(|e| format!("Phase E macro {}: {e}", index + 1))?;
        trace.push(state);
    }
    if !complete_cross(state) {
        return Err("Phase E did not complete the cross".into());
    }
    for (index, word) in corner.iter().enumerate() {
        replay_macro(&mut state, &mut stickers, word)
            .map_err(|e| format!("Phase C macro {}: {e}", index + 1))?;
        if !complete_cross(state) {
            return Err(format!("Phase C macro {} broke the cross", index + 1));
        }
    }
    if state != State::SOLVED {
        return Err("final state is unsolved".into());
    }
    Ok(trace)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parse_word;

    #[test]
    fn all_turns_from_oriented_pieces_agree_at_each_exit() {
        let scramble = parse_word("B L2 F D'").unwrap();
        let initial = State::SOLVED.apply(&scramble);
        let undo = parse_word("D F' L2 B'").unwrap();
        for token in 0..18 {
            let inverse = token - token % 3 + (2 - token % 3);
            let edge = vec![vec![token], vec![inverse], undo.clone()];
            let trace = verified_traces(initial, &edge, &vec![]).unwrap();
            assert_eq!(
                trace,
                vec![initial, initial.apply(&[token]), initial, State::SOLVED]
            );
        }
    }

    #[test]
    fn checks_initial_and_final_states_and_every_c_boundary() {
        let empty = vec![];
        let solved = State::SOLVED;
        assert_eq!(
            verified_traces(solved, &empty, &empty).unwrap(),
            vec![solved]
        );
        assert!(verified_traces(solved, &vec![vec![42]], &empty).is_err());
        assert!(verified_traces(solved.apply(&[0]), &empty, &vec![vec![2]]).is_err());
        assert!(verified_traces(solved, &empty, &vec![vec![0], vec![2]]).is_err());
        assert!(verified_traces(solved, &empty, &vec![vec![0, 2]]).is_ok());
        let beta = parse_word("R' D R U R' D' R U'").unwrap();
        assert!(verified_traces(solved.apply(&beta), &empty, &empty).is_err());
        let illegal = State {
            co: [255; 8],
            ..solved
        };
        assert!(verified_traces(illegal, &empty, &empty).is_err());
    }
}
