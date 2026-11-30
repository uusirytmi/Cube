//! Statistics for a set of paired, verified physical-frame route experiments.

use super::Case;
use acm_cube::bootstrap::{means, Random};
use acm_cube::selection::ROUTE_METHODS;
use serde_json::{json, Map, Value};
use std::collections::BTreeMap;

const BOOTSTRAP_SEED: u32 = 3107;
const REPLICATES: usize = 4000;

struct Metrics {
    e_htm: i64,
    c_htm: i64,
    htm: i64,
    qtm: i64,
}

fn integer(object: &Value, key: &str) -> Result<i64, String> {
    object[key]
        .as_i64()
        .ok_or_else(|| format!("missing integer {key} in verified case"))
}

fn average(sum: i64, count: usize) -> Value {
    // statistics.mean on integer inputs returns an integer for an integral mean.
    if sum % count as i64 == 0 {
        json!(sum / count as i64)
    } else {
        json!(sum as f64 / count as f64)
    }
}

fn method_summary(rows: &[Metrics]) -> Value {
    let n = rows.len();
    let mut htm: Vec<_> = rows.iter().map(|c| c.htm).collect();
    htm.sort_unstable();
    let median = if n % 2 == 0 {
        json!((htm[n / 2 - 1] + htm[n / 2]) as f64 / 2.0)
    } else {
        json!(htm[n / 2])
    };
    json!({
        "verified": n,
        "mean": {
            "e_htm": average(rows.iter().map(|c| c.e_htm).sum(), n),
            "c_htm": average(rows.iter().map(|c| c.c_htm).sum(), n),
            "htm": average(htm.iter().sum(), n),
            "qtm": average(rows.iter().map(|c| c.qtm).sum(), n)
        },
        "htm": {
            "min": htm[0], "median": median, "p95": htm[(0.95 * n as f64).ceil() as usize - 1],
            "max": htm[n-1], "at_most_60": htm.iter().filter(|&&h| h <= 60).count()
        }
    })
}

fn paired(control: &[Metrics], candidate: &[Metrics], mt_state: &[u32]) -> Result<Value, String> {
    let n = control.len();
    let difference: Vec<_> = control
        .iter()
        .zip(candidate)
        .map(|(a, b)| b.htm - a.htm)
        .collect();
    let interval = if n == 1 {
        Value::Null
    } else {
        let samples = means(mt_state, &difference, REPLICATES)?;
        // Same evaluation order as statistics.quantiles(..., n=40, method="inclusive").
        let quantile = |i: usize| {
            let index = i * (samples.len() - 1);
            let j = index / 40;
            let remainder = index % 40;
            (samples[j] * (40 - remainder) as f64 + samples[j + 1] * remainder as f64) / 40.0
        };
        json!([quantile(1), quantile(39)])
    };
    let edge = control
        .iter()
        .zip(candidate)
        .map(|(a, b)| b.e_htm - a.e_htm)
        .sum();
    let corner = control
        .iter()
        .zip(candidate)
        .map(|(a, b)| b.c_htm - a.c_htm)
        .sum();
    Ok(json!({
        "mean_delta_htm": average(difference.iter().sum(), n), "ci95_mean_delta_htm": interval,
        "mean_delta_e_htm": average(edge, n), "mean_delta_c_htm": average(corner, n),
        "shorter": difference.iter().filter(|&&d| d < 0).count(),
        "tied": difference.iter().filter(|&&d| d == 0).count(),
        "longer": difference.iter().filter(|&&d| d > 0).count()
    }))
}

pub(super) fn summary(
    cases: &[Case],
    seed: &Value,
    workers: usize,
    elapsed: f64,
) -> Result<Value, String> {
    let n = cases.len();
    if n == 0 {
        return Err("count must be positive".into());
    }
    let mut rows: [Vec<Metrics>; 4] = std::array::from_fn(|_| Vec::with_capacity(n));
    let mut diagnostics: BTreeMap<&str, u64> = BTreeMap::new();
    let mut timings: BTreeMap<&str, f64> = BTreeMap::new();
    let mut checkpoints = [0i64; 3];
    let stages = ["d", "d_middle", "all_edges"];
    let mut differs = 0usize;
    for Case { case, .. } in cases {
        for (list, name) in rows.iter_mut().zip(ROUTE_METHODS) {
            let m = &case["methods"][name];
            list.push(Metrics {
                e_htm: integer(m, "e_htm")?,
                c_htm: integer(m, "c_htm")?,
                htm: integer(m, "htm")?,
                qtm: integer(m, "qtm")?,
            });
        }
        for (total, name) in checkpoints.iter_mut().zip(stages) {
            *total += integer(&case["fixed_boundaries"], name)?;
        }
        differs += usize::from(
            case["fixed_dynamic_edges_differ"]
                .as_bool()
                .ok_or("missing route comparison")?,
        );
        for (key, value) in case["diagnostics"]
            .as_object()
            .ok_or("missing diagnostics")?
        {
            *diagnostics.entry(key).or_default() +=
                value.as_u64().ok_or("invalid diagnostic count")?;
        }
        for (key, value) in case["seconds"].as_object().ok_or("missing timings")? {
            *timings.entry(key).or_default() +=
                value.as_f64().ok_or("invalid diagnostic timing")?;
        }
    }
    let methods: Map<_, _> = ROUTE_METHODS
        .into_iter()
        .zip(&rows)
        .map(|(name, data)| (name.to_owned(), method_summary(data)))
        .collect();
    let mt_state = Random::seeded(&[BOOTSTRAP_SEED]).state();
    let mut comparisons = Map::new();
    for (a, b) in [(0, 1), (0, 2), (0, 3), (1, 2)] {
        let name = format!("{}_minus_{}", ROUTE_METHODS[b], ROUTE_METHODS[a]);
        comparisons.insert(name, paired(&rows[a], &rows[b], &mt_state)?);
    }
    let boundary_means: Map<_, _> = stages
        .into_iter()
        .zip(checkpoints)
        .map(|(key, sum)| (key.to_owned(), average(sum, n)))
        .collect();
    for seconds in timings.values_mut() {
        *seconds = format!("{seconds:.6}")
            .parse::<f64>()
            .map_err(|e| e.to_string())?;
    }
    let elapsed = format!("{elapsed:.3}")
        .parse::<f64>()
        .map_err(|e| e.to_string())?;
    Ok(json!({
        "seed": seed, "count": n, "verified": n, "workers": workers, "methods": methods,
        "paired_htm": comparisons,
        "ci": {"method": "paired percentile bootstrap of mean HTM difference, pointwise 95% for each comparison",
               "replicates": REPLICATES, "seed": BOOTSTRAP_SEED},
        "fixed_boundaries_verified": n, "mean_fixed_boundary_macro_index": boundary_means,
        "fixed_dynamic_edges_differ": differs, "diagnostics": diagnostics, "worker_seconds_sum": timings,
        "elapsed_seconds": elapsed, "timing_scope": "elapsed_seconds is wall time for solving and replay; worker_seconds_sum adds measured stage durations across cases and workers",
        "backend": "rust"
    }))
}
