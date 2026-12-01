//! Ordered v0.5 macro witnesses. The binary data contain move sequences only.
//! `tools/export_tables.py --check` compares the data against the reference.

use crate::{State, Word};
use std::collections::HashMap;
use std::sync::OnceLock;

struct Reader<'a>(&'a [u8]);

impl<'a> Reader<'a> {
    fn new(bytes: &'a [u8], magic: &[u8]) -> Self {
        Self(bytes.strip_prefix(magic).expect("wrong ACM table version"))
    }

    fn take(&mut self, n: usize) -> &'a [u8] {
        let (head, tail) = self.0.split_at(n);
        self.0 = tail;
        head
    }

    fn count(&mut self) -> usize {
        let pair = self.take(2);
        u16::from_le_bytes([pair[0], pair[1]]) as usize
    }

    fn word(&mut self) -> (bool, &'a [u8]) {
        let length = self.take(1)[0];
        (length & 128 != 0, self.take((length & 127) as usize))
    }
}

/// Raw words in first-discovery order. Cyclic cores add all shifts of α or β.
pub fn catalog(corners: bool, cyclic: bool) -> &'static [Word] {
    static CATALOGS: OnceLock<[Vec<Word>; 4]> = OnceLock::new();
    let catalogs = CATALOGS.get_or_init(|| {
        let mut input = Reader::new(include_bytes!("data/cycles.bin"), b"ACMC\x01");
        let result = std::array::from_fn(|_| {
            (0..input.count())
                .map(|_| input.word().1.to_vec())
                .collect()
        });
        assert!(input.0.is_empty(), "extra bytes in cycle catalog");
        result
    });
    &catalogs[corners as usize * 2 + cyclic as usize]
}

#[derive(Clone, Debug)]
pub struct Candidate {
    pub word: Word,
    pub effect: State,
}

type CandidateGroups = HashMap<([u8; 12], [u8; 12]), Vec<Candidate>>;

/// Normalized witnesses of a directed edge cycle. Equal-length words follow
/// the Python reference's lexical ordering of face-turn strings.
pub fn candidates(effect: &State, include_pure: bool) -> Option<&'static [Candidate]> {
    static ALPHA: OnceLock<CandidateGroups> = OnceLock::new();
    static WITH_PURE: OnceLock<CandidateGroups> = OnceLock::new();
    let cache = if include_pure { &WITH_PURE } else { &ALPHA };
    let groups = cache.get_or_init(|| {
        let mut input = Reader::new(include_bytes!("data/edge_candidates.bin"), b"ACME\x01");
        let count = input.count();
        let mut groups = HashMap::with_capacity(count);
        for _ in 0..count {
            let size = input.count();
            let mut group = Vec::with_capacity(size);
            for _ in 0..size {
                let (pure, word) = input.word();
                if include_pure || !pure {
                    group.push(Candidate {
                        effect: State::SOLVED.apply(word),
                        word: word.to_vec(),
                    });
                }
            }
            let key = (group[0].effect.ep, group[0].effect.eo);
            groups.insert(key, group);
        }
        assert_eq!(groups.len(), count, "duplicate edge action");
        assert!(input.0.is_empty(), "extra bytes in edge candidates");
        groups
    });
    groups.get(&(effect.ep, effect.eo)).map(Vec::as_slice)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::TOKENS;

    #[test]
    fn catalog_sizes_and_ordered_candidates() {
        for cyclic in [false, true] {
            assert_eq!(catalog(false, cyclic).len(), 1760);
            assert_eq!(catalog(true, cyclic).len(), 1008);
        }
        let mut alpha = 0;
        let mut mixed = 0;
        for word in catalog(false, true) {
            let key = State::SOLVED.apply(word);
            let group = candidates(&key, true).unwrap();
            for candidate in group {
                assert_eq!(candidate.effect.ep, key.ep);
                assert_eq!(candidate.effect.eo, key.eo);
            }
            for adjacent in group.windows(2) {
                let a = &adjacent[0].word;
                let b = &adjacent[1].word;
                assert!(
                    a.len() < b.len()
                        || (a.len() == b.len()
                            && a.iter()
                                .map(|&m| TOKENS[m as usize])
                                .le(b.iter().map(|&m| TOKENS[m as usize])))
                );
            }
            alpha += candidates(&key, false).unwrap().len();
            mixed += group.len();
        }
        assert_eq!((alpha, mixed), (22800, 24072));
    }
}
