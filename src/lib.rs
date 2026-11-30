//! Fixed-centre cube coordinates; the permutation at a slot names its source.
use std::sync::LazyLock;

pub mod bootstrap;
pub mod frames;
pub mod measurement;
pub mod replay;
pub mod routes;
pub mod selection;
pub mod solver;
pub mod study;
pub mod tables;

pub type Word = Vec<u8>;
pub type Phase = Vec<Word>;
pub const TOKENS: [&str; 18] = [
    "U", "U2", "U'", "R", "R2", "R'", "F", "F2", "F'", "D", "D2", "D'", "L", "L2", "L'", "B", "B2",
    "B'",
];

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct State {
    pub cp: [u8; 8],
    pub co: [u8; 8],
    pub ep: [u8; 12],
    pub eo: [u8; 12],
}

impl State {
    pub const SOLVED: Self = Self {
        cp: [0, 1, 2, 3, 4, 5, 6, 7],
        co: [0; 8],
        ep: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
        eo: [0; 12],
    };

    pub fn validate(&self) -> Result<(), &'static str> {
        fn parity<const N: usize>(sequence: &[u8; N]) -> Option<bool> {
            let mut seen = 0u16;
            let mut odd = false;
            for &piece in sequence {
                if piece as usize >= N || seen & (1 << piece) != 0 {
                    return None;
                }
                odd ^= (seen >> (piece + 1)).count_ones() % 2 != 0;
                seen |= 1 << piece;
            }
            Some(odd)
        }
        let cp = parity(&self.cp).ok_or("invalid corner permutation")?;
        let ep = parity(&self.ep).ok_or("invalid edge permutation")?;
        if cp != ep {
            return Err("permutation parities disagree");
        }
        if self.co.iter().any(|&x| x > 2) || self.co.iter().sum::<u8>() % 3 != 0 {
            return Err("invalid corner twists");
        }
        if self.eo.iter().any(|&x| x > 1) || self.eo.iter().sum::<u8>() % 2 != 0 {
            return Err("invalid edge flips");
        }
        Ok(())
    }

    /// Enforce the contract of the public solvers, which assume a legal state.
    #[track_caller]
    pub(crate) fn assert_legal(&self) {
        if let Err(reason) = self.validate() {
            panic!("illegal cube state: {reason}");
        }
    }

    #[inline]
    pub fn compose(&self, turn: &Self) -> Self {
        Self {
            cp: std::array::from_fn(|i| self.cp[turn.cp[i] as usize]),
            co: std::array::from_fn(|i| (self.co[turn.cp[i] as usize] + turn.co[i]) % 3),
            ep: std::array::from_fn(|i| self.ep[turn.ep[i] as usize]),
            eo: std::array::from_fn(|i| self.eo[turn.ep[i] as usize] ^ turn.eo[i]),
        }
    }

    pub fn apply(&self, word: &[u8]) -> Self {
        word.iter()
            .fold(*self, |state, &token| state.compose(&TURNS[token as usize]))
    }
}

pub static TURNS: LazyLock<[State; 18]> = LazyLock::new(|| {
    std::array::from_fn(|i| {
        let q = QUARTERS[i / 3];
        match i % 3 {
            0 => q,
            1 => q.compose(&q),
            _ => q.compose(&q).compose(&q),
        }
    })
});

pub fn normalized(word: &[u8]) -> Word {
    let mut stack: Vec<(usize, [u8; 2])> = Vec::new();
    for &token in word {
        let face = (token / 3) as usize;
        let axis = face % 3;
        if stack.last().map(|x| x.0) != Some(axis) {
            stack.push((axis, [0; 2]));
        }
        let powers = &mut stack.last_mut().unwrap().1;
        powers[face / 3] = (powers[face / 3] + token % 3 + 1) % 4;
        if *powers == [0, 0] {
            stack.pop();
        }
    }
    let mut result = Word::with_capacity(word.len());
    for (axis, powers) in stack {
        for (side, power) in powers.into_iter().enumerate() {
            if power > 0 {
                result.push(((side * 3 + axis) * 3) as u8 + power - 1);
            }
        }
    }
    result
}

pub fn parse_word(input: &str) -> Result<Word, String> {
    input
        .split_whitespace()
        .map(|s| {
            TOKENS
                .iter()
                .position(|&t| t == s)
                .map(|id| id as u8)
                .ok_or_else(|| format!("unknown move {s:?}"))
        })
        .collect()
}

const QUARTERS: [State; 6] = [
    State {
        // U
        cp: [3, 0, 1, 2, 4, 5, 6, 7],
        co: [0, 0, 0, 0, 0, 0, 0, 0],
        ep: [3, 0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11],
        eo: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    },
    State {
        // R
        cp: [4, 1, 2, 0, 7, 5, 6, 3],
        co: [2, 0, 0, 1, 1, 0, 0, 2],
        ep: [8, 1, 2, 3, 11, 5, 6, 7, 4, 9, 10, 0],
        eo: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    },
    State {
        // F
        cp: [1, 5, 2, 3, 0, 4, 6, 7],
        co: [1, 2, 0, 0, 2, 1, 0, 0],
        ep: [0, 9, 2, 3, 4, 8, 6, 7, 1, 5, 10, 11],
        eo: [0, 1, 0, 0, 0, 1, 0, 0, 1, 1, 0, 0],
    },
    State {
        // D
        cp: [0, 1, 2, 3, 5, 6, 7, 4],
        co: [0, 0, 0, 0, 0, 0, 0, 0],
        ep: [0, 1, 2, 3, 5, 6, 7, 4, 8, 9, 10, 11],
        eo: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    },
    State {
        // L
        cp: [0, 2, 6, 3, 4, 1, 5, 7],
        co: [0, 1, 2, 0, 0, 2, 1, 0],
        ep: [0, 1, 10, 3, 4, 5, 9, 7, 8, 2, 6, 11],
        eo: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    },
    State {
        // B
        cp: [0, 1, 3, 7, 4, 5, 2, 6],
        co: [0, 0, 1, 2, 0, 0, 2, 1],
        ep: [0, 1, 2, 11, 4, 5, 6, 10, 8, 9, 3, 7],
        eo: [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 1],
    },
];
