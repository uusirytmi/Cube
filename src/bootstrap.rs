//! CPython's integer-seeded MT19937 for reproducible samples and paired intervals.
pub struct Random {
    mt: [u32; 624],
    index: usize,
}

impl Random {
    /// CPython seeds from the absolute value, split into little-endian 32-bit limbs.
    pub fn seeded(key: &[u32]) -> Self {
        assert!(!key.is_empty());
        let mut mt = [0u32; 624];
        mt[0] = 19_650_218;
        for i in 1..624 {
            let v = mt[i - 1];
            mt[i] = (v ^ (v >> 30))
                .wrapping_mul(1_812_433_253)
                .wrapping_add(i as u32);
        }
        let mut i = 1;
        let mut j = 0;
        for _ in 0..624.max(key.len()) {
            let v = mt[i - 1];
            mt[i] = (mt[i] ^ (v ^ (v >> 30)).wrapping_mul(1_664_525))
                .wrapping_add(key[j])
                .wrapping_add(j as u32);
            i += 1;
            if i == 624 {
                mt[0] = mt[623];
                i = 1;
            }
            j = (j + 1) % key.len();
        }
        for _ in 1..624 {
            let v = mt[i - 1];
            mt[i] = (mt[i] ^ (v ^ (v >> 30)).wrapping_mul(1_566_083_941)).wrapping_sub(i as u32);
            i += 1;
            if i == 624 {
                mt[0] = mt[623];
                i = 1;
            }
        }
        mt[0] = 1 << 31;
        Self { mt, index: 624 }
    }

    pub fn state(&self) -> Vec<u32> {
        self.mt.iter().copied().chain([self.index as u32]).collect()
    }

    pub fn next_u32(&mut self) -> u32 {
        let mt = &mut self.mt;
        if self.index == mt.len() {
            for i in 0..624 {
                let joined = (mt[i] & 0x80000000) | (mt[(i + 1) % 624] & 0x7fffffff);
                mt[i] = mt[(i + 397) % 624]
                    ^ (joined >> 1)
                    ^ if joined & 1 == 1 { 0x9908b0df } else { 0 };
            }
            self.index = 0;
        }
        let mut value = mt[self.index];
        self.index += 1;
        value ^= value >> 11;
        value ^= (value << 7) & 0x9d2c5680;
        value ^= (value << 15) & 0xefc60000;
        value ^ (value >> 18)
    }
}

pub fn means(state: &[u32], delta: &[i64], samples: usize) -> Result<Vec<f64>, String> {
    if state.len() != 625 || state[624] > 624 || delta.is_empty() {
        return Err("invalid MT19937 state or empty population".into());
    }
    let mut rng = Random {
        mt: state[..624].try_into().unwrap(),
        index: state[624] as usize,
    };
    let n = delta.len() as f64;
    let mut result = Vec::with_capacity(samples);
    for _ in 0..samples {
        let sum: i128 = (0..delta.len())
            .map(|_| {
                let high = (rng.next_u32() >> 5) as u64;
                let low = (rng.next_u32() >> 6) as u64;
                let uniform = ((high << 26 | low) as f64) / 9007199254740992.0;
                delta[(uniform * n) as usize] as i128
            })
            .sum();
        result.push(sum as f64 / n);
    }
    result.sort_unstable_by(f64::total_cmp);
    Ok(result)
}
