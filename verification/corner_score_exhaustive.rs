//! Independent mathematical oracle for the post-cross score. Part of
//! `cargo test`; about 1 s in release and 6 s in debug builds. Run it alone with
//! cargo test --release --lib all_post_cross_corner_scores -- --nocapture

use super::corner_score;

fn permutation(mut rank: usize) -> [u8; 8] {
    let mut unused: Vec<u8> = (0..8).collect();
    std::array::from_fn(|_| {
        let index = rank % unused.len();
        rank /= unused.len();
        unused.remove(index)
    })
}

fn placement_groups(cp: &[u8; 8]) -> (usize, Vec<Vec<u8>>) {
    let mut odd = Vec::new();
    let mut even = Vec::new();
    let mut visited = [false; 8];
    for start in 0..8 {
        if visited[start] {
            continue;
        }
        let mut mask = 0u8;
        let mut slot = start;
        while !visited[slot] {
            visited[slot] = true;
            mask |= 1 << slot;
            slot = cp[slot] as usize;
        }
        if mask.count_ones() % 2 == 0 {
            even.push(mask);
        } else {
            odd.push(mask);
        }
    }
    let placements = (8 - odd.len()) / 2;
    // Each odd cycle can be placed by itself. Pair even cycles in all ways,
    // since placing a pair pools all twists from both cycles.
    fn pair(remaining: &[u8], groups: &mut Vec<u8>, outputs: &mut Vec<Vec<u8>>) {
        if remaining.is_empty() {
            outputs.push(groups.clone());
            return;
        }
        for i in 1..remaining.len() {
            groups.push(remaining[0] | remaining[i]);
            let mut other = remaining[1..].to_vec();
            other.remove(i - 1);
            pair(&other, groups, outputs);
            groups.pop();
        }
    }
    let mut outputs = Vec::new();
    pair(&even, &mut odd, &mut outputs);
    (placements, outputs)
}

fn orientations() -> Vec<([u8; 8], [u8; 256])> {
    (0..3usize.pow(7))
        .map(|mut code| {
            let mut co = [0; 8];
            for twist in &mut co[..7] {
                *twist = (code % 3) as u8;
                code /= 3;
            }
            co[7] = (3 - co[..7].iter().sum::<u8>() % 3) % 3;
            // For each subset of corners, add the twists of those slots directly.
            let sums = std::array::from_fn(|mask| {
                (0..8)
                    .filter(|i| mask & (1 << i) != 0)
                    .map(|i| co[i])
                    .sum::<u8>()
                    % 3
            });
            (co, sums)
        })
        .collect()
}

// Try each possible number of opposite-twist pairs. The remaining twists
// can only be repaired in equal-sign triples.
fn min_repairs(ones: usize, twos: usize) -> usize {
    (0..=ones.min(twos))
        .filter_map(|pairs| {
            let a = ones - pairs;
            let b = twos - pairs;
            (a % 3 == 0 && b % 3 == 0).then_some(pairs + a / 3 + b / 3)
        })
        .min()
        .unwrap()
}

#[test]
fn all_post_cross_corner_scores() {
    let states = orientations();
    let mut permutations = 0;
    let mut checked = 0;
    for rank in 0..40_320 {
        let cp = permutation(rank);
        let inversions: usize = (0..8)
            .map(|i| (i + 1..8).filter(|&j| cp[i] > cp[j]).count())
            .sum();
        if inversions % 2 == 1 {
            continue;
        }
        permutations += 1;
        let (placements, groupings) = placement_groups(&cp);
        for (co, sums) in &states {
            let repairs = groupings
                .iter()
                .map(|groups| {
                    let mut count = [0; 3];
                    for &group in groups {
                        count[sums[group as usize] as usize] += 1;
                    }
                    min_repairs(count[1], count[2])
                })
                .min()
                .unwrap();
            let expected = 9 * placements + 16 * repairs;
            assert_eq!(corner_score(&cp, co), expected, "cp={cp:?}, co={co:?}");
            checked += 1;
        }
    }
    assert_eq!(
        (permutations, states.len(), checked),
        (20_160, 2_187, 44_089_920)
    );
    println!(
        "{permutations} even permutations × {} twist patterns = {checked} matching scores",
        states.len()
    );
}
