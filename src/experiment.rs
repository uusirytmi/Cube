//! Standalone v0.5 route benchmark, including CPython-compatible case sampling.
mod publication;
mod summary;

use acm_cube::bootstrap::Random;
use acm_cube::measurement::route_case;
use acm_cube::selection::ROUTE_METHODS;
use acm_cube::State;
use serde_json::{json, Value};
use std::error::Error;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Instant;

const USAGE: &str = "acm-cube benchmark --seed INT --count N --output DIR [--workers 1..4]";

/// Parse the magnitude into the same 32-bit seed array used by CPython.
fn seed_words(input: &str) -> Result<(Value, Vec<u32>), String> {
    let input = input.trim();
    let magnitude = input.strip_prefix(['+', '-']).unwrap_or(input);
    let mut words = vec![0u32];
    let mut previous_digit = false;
    let mut digits = String::new();
    for ch in magnitude.bytes() {
        if ch == b'_' && previous_digit {
            previous_digit = false;
            continue;
        }
        if !ch.is_ascii_digit() {
            return Err("invalid integer seed".into());
        }
        previous_digit = true;
        digits.push(ch as char);
        let mut carry = (ch - b'0') as u64;
        for limb in &mut words {
            let value = (*limb as u64) * 10 + carry;
            *limb = value as u32;
            carry = value >> 32;
        }
        if carry != 0 {
            words.push(carry as u32);
        }
    }
    if !previous_digit {
        return Err("invalid integer seed".into());
    }
    let digits = digits.trim_start_matches('0');
    let canonical = if digits.is_empty() {
        "0".into()
    } else if input.starts_with('-') {
        format!("-{digits}")
    } else {
        digits.to_owned()
    };
    Ok((
        serde_json::from_str(&canonical).map_err(|e| e.to_string())?,
        words,
    ))
}

fn below(rng: &mut Random, n: u32) -> u8 {
    // random.Random._randbelow_with_getrandbits uses bit_length(n), even for powers of two.
    loop {
        let draw = rng.next_u32() >> n.leading_zeros();
        if draw < n {
            return draw as u8;
        }
    }
}

fn case_seed(rng: &mut Random) -> u64 {
    // CPython fills the low 32-bit word before drawing the upper 21 bits.
    let low = rng.next_u32() as u64;
    low | (((rng.next_u32() >> 11) as u64) << 32)
}

fn draw_state(seed: u64) -> State {
    let key = [seed as u32, (seed >> 32) as u32];
    let mut rng = Random::seeded(if key[1] == 0 { &key[..1] } else { &key });
    let mut s = State::SOLVED;
    let mut odd = false;
    for perm in [&mut s.cp[..], &mut s.ep[..]] {
        for i in (1..perm.len()).rev() {
            let j = below(&mut rng, (i + 1) as u32) as usize;
            perm.swap(i, j);
            odd ^= i != j;
        }
    }
    if odd {
        s.ep.swap(0, 1);
    }
    for value in &mut s.co[..7] {
        *value = below(&mut rng, 3);
    }
    s.co[7] = (3 - s.co[..7].iter().sum::<u8>() % 3) % 3;
    for value in &mut s.eo[..11] {
        *value = below(&mut rng, 2);
    }
    s.eo[11] = s.eo[..11].iter().sum::<u8>() % 2;
    s
}

struct Case {
    index: usize,
    seed: u64,
    state: State,
    case: Value,
}

fn sample(seeds: &[u64], workers: usize) -> Result<Vec<Case>, String> {
    let next = AtomicUsize::new(0);
    let mut cases = std::thread::scope(|scope| {
        let mut handles = Vec::new();
        for _ in 0..workers.min(seeds.len()) {
            handles.push(scope.spawn(|| {
                let mut results = vec![];
                loop {
                    let i = next.fetch_add(1, Ordering::Relaxed);
                    let Some(&seed) = seeds.get(i) else { break };
                    let state = draw_state(seed);
                    let case = route_case(state)
                        .map_err(|e| format!("case {} (seed {}): {e}", i + 1, seed))?;
                    results.push(Case {
                        index: i + 1,
                        seed,
                        state,
                        case,
                    });
                }
                Ok::<_, String>(results)
            }));
        }
        let mut all = Vec::with_capacity(seeds.len());
        for handle in handles {
            all.extend(handle.join().map_err(|_| "benchmark worker panicked")??);
        }
        Ok::<_, String>(all)
    })?;
    cases.sort_unstable_by_key(|row| row.index);
    Ok(cases)
}

// v0.5 uses JSON insertion order in its archived case files. All keys below
// are schema constants; individual values are serialized by serde_json.
fn object<'a>(pairs: impl IntoIterator<Item = (&'a str, String)>) -> String {
    let fields: Vec<_> = pairs
        .into_iter()
        .map(|(key, value)| format!(r#""{key}":{value}"#))
        .collect();
    format!("{{{}}}", fields.join(","))
}

fn ordered(value: &Value, keys: &[&str]) -> String {
    object(keys.iter().map(|&key| (key, value[key].to_string())))
}

impl Case {
    fn json_line(&self) -> String {
        let data = &self.case;
        let state = &self.state;
        let coordinates = object([
            ("cp", json!(state.cp).to_string()),
            ("co", json!(state.co).to_string()),
            ("ep", json!(state.ep).to_string()),
            ("eo", json!(state.eo).to_string()),
        ]);
        let metrics = ["phase_e", "phase_c", "e_htm", "c_htm", "htm", "qtm"];
        let methods =
            object(ROUTE_METHODS.map(|name| (name, ordered(&data["methods"][name], &metrics))));
        let suffixes = [
            "expanded",
            "corner_solves",
            "decisions",
            "position_candidates",
            "flip_candidates",
            "routes",
        ];
        let names: Vec<_> = ["fixed", "dynamic"]
            .into_iter()
            .flat_map(|arm| suffixes.map(|key| format!("{arm}_{key}")))
            .collect();
        let diagnostics = object(
            names
                .iter()
                .map(|key| (key.as_str(), data["diagnostics"][key].to_string())),
        );
        object([
            ("index", self.index.to_string()),
            ("case_seed", self.seed.to_string()),
            ("state", coordinates),
            ("methods", methods),
            (
                "fixed_boundaries",
                ordered(&data["fixed_boundaries"], &["d", "d_middle", "all_edges"]),
            ),
            (
                "fixed_dynamic_edges_differ",
                data["fixed_dynamic_edges_differ"].to_string(),
            ),
            ("diagnostics", diagnostics),
        ])
    }
}

pub fn run(args: impl Iterator<Item = String>) -> Result<(), Box<dyn Error>> {
    let mut args = args;
    let (mut seed, mut count, mut output) = (None, None, None);
    let mut workers = 1;
    while let Some(option) = args.next() {
        if option == "-h" || option == "--help" {
            println!("{USAGE}");
            return Ok(());
        }
        let (key, joined) = option
            .split_once('=')
            .map_or((option.as_str(), None), |(k, v)| (k, Some(v)));
        let val = match joined {
            Some(v) => v.to_owned(),
            None => args.next().ok_or(USAGE)?,
        };
        match key {
            "--seed" => seed = Some(seed_words(&val)?),
            "--count" => count = Some(val.parse::<usize>()?),
            "--workers" => workers = val.parse::<usize>()?,
            "--output" => output = Some(PathBuf::from(val)),
            _ => return Err(format!("unknown option {key}. Usage: {USAGE}").into()),
        }
    }
    let (seed, key) = seed.ok_or(USAGE)?;
    let count = count.ok_or(USAGE)?;
    let output = output.ok_or(USAGE)?;
    if count == 0 || !(1..=4).contains(&workers) {
        return Err("count must be positive and workers must be between 1 and 4".into());
    }
    let mut rng = Random::seeded(&key);
    let seeds: Vec<_> = (0..count).map(|_| case_seed(&mut rng)).collect();
    let started = Instant::now();
    let cases = sample(&seeds, workers)?;
    let elapsed = started.elapsed().as_secs_f64();
    let summary = summary::summary(&cases, &seed, workers, elapsed)?;
    publication::save(&output, &cases, &summary)?;
    println!("{}", serde_json::to_string_pretty(&summary)?);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn seeded_case_matches_cpython() {
        let seed = case_seed(&mut Random::seeded(&[0]));
        assert_eq!(seed, 3_469_980_719_646_669);
        assert_eq!(
            draw_state(seed),
            State {
                cp: [6, 5, 2, 3, 7, 1, 4, 0],
                co: [0, 1, 2, 0, 2, 2, 0, 2],
                ep: [0, 1, 8, 7, 9, 6, 3, 5, 2, 4, 11, 10],
                eo: [0, 1, 1, 0, 1, 1, 1, 0, 0, 0, 0, 1],
            }
        );
        let input = "-1237940039285380274899124962";
        let (value, words) = seed_words(input).unwrap();
        assert_eq!(value.to_string(), input);
        assert_eq!(
            case_seed(&mut Random::seeded(&words)),
            7_248_470_830_486_045
        );
    }
}
