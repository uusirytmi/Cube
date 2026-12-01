//! Crash-recoverable publication of two separately named result files.
use super::Case;
use fs2::FileExt;
use serde_json::Value;
use std::error::Error;
use std::fs::{self, File, OpenOptions};
use std::io::{self, BufRead, BufReader, BufWriter, Write};
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

type Result<T> = std::result::Result<T, Box<dyn Error>>;
const FILES: [&str; 2] = ["cases.jsonl", "summary.json"];
const JOURNAL: &str = ".acm-benchmark-pending";
const PREFIX: &str = ".acm-staging-";

fn regular(path: &Path) -> Result<bool> {
    match path.symlink_metadata() {
        Ok(m) if m.is_file() => Ok(true),
        Ok(_) => Err(format!("refusing non-regular file {}", path.display()).into()),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(e.into()),
    }
}

// Existing v0.5 results may be replaced with a different workload. Recognize
// the public record format first so a couple of unrelated names is not enough.
fn check_previous(dir: &Path) -> Result<()> {
    let rows = regular(&dir.join(FILES[0]))?;
    let report = regular(&dir.join(FILES[1]))?;
    if !rows && !report {
        return Ok(());
    }
    if !rows || !report {
        return Err("incomplete existing results without a publication journal".into());
    }
    let summary: Value = serde_json::from_reader(File::open(dir.join(FILES[1]))?)?;
    let count = summary["count"]
        .as_u64()
        .ok_or("unrecognized summary.json")?;
    if count == 0
        || summary["verified"].as_u64() != Some(count)
        || !summary["methods"]["portfolio"].is_object()
    {
        return Err("unrecognized route benchmark summary.json".into());
    }
    let mut n = 0;
    for line in BufReader::new(File::open(dir.join(FILES[0]))?).lines() {
        n += 1;
        let row: Value = serde_json::from_str(&line?)?;
        if row["index"].as_u64() != Some(n)
            || !row["state"]["ep"].is_array()
            || !row["methods"]["portfolio"]["phase_e"].is_array()
            || !row["fixed_boundaries"].is_object()
        {
            return Err("unrecognized route benchmark cases.jsonl".into());
        }
    }
    if n != count {
        return Err("existing case count disagrees with summary".into());
    }
    Ok(())
}

fn cleanup(dir: &Path) -> io::Result<()> {
    for name in [FILES[0], FILES[1], "journal"] {
        match fs::remove_file(dir.join(name)) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => {}
            outcome => outcome?,
        }
    }
    fs::remove_dir(dir)
}

// Each rename is atomic. The stable advisory lock excludes other writers.
// The journal names the staging directory and survives until both renames.
// Sources that have disappeared were already installed before interruption.
fn recover(dir: &Path) -> Result<()> {
    let journal = dir.join(JOURNAL);
    if !regular(&journal)? {
        return Ok(());
    }
    let name = fs::read_to_string(&journal)?;
    let (pid, nonce) = name
        .strip_prefix(PREFIX)
        .and_then(|s| s.split_once('-'))
        .ok_or("invalid benchmark journal")?;
    if pid.parse::<u32>().is_err() || nonce.parse::<u128>().is_err() {
        return Err("invalid benchmark journal".into());
    }
    let stage = dir.join(name);
    if !stage.symlink_metadata()?.is_dir() {
        return Err("invalid journal staging directory".into());
    }
    // Inspect *both* targets before moving the first; never follow a symlink.
    for file in FILES {
        let staged = regular(&stage.join(file))?;
        let installed = regular(&dir.join(file))?;
        if !staged && !installed {
            return Err(format!("inconsistent benchmark publication for {file}").into());
        }
    }
    for file in FILES {
        let staged = stage.join(file);
        if regular(&staged)? {
            fs::rename(staged, dir.join(file))?;
        }
    }
    fs::remove_file(journal)?;
    cleanup(&stage)?;
    Ok(())
}

pub(super) fn save(output: &Path, cases: &[Case], summary: &Value) -> Result<()> {
    fs::create_dir_all(output)?;
    let nonce = SystemTime::now().duration_since(UNIX_EPOCH)?.as_nanos();
    let name = format!("{PREFIX}{}-{nonce}", std::process::id());
    let stage = output.join(&name);
    fs::create_dir(&stage)?;
    let mut journaled = false;
    let result = (|| -> Result<()> {
        let mut rows = BufWriter::new(File::create(stage.join(FILES[0]))?);
        for row in cases {
            serde_json::to_writer(&mut rows, row)?;
            writeln!(rows)?;
        }
        rows.flush()?;
        rows.get_ref().sync_all()?;
        drop(rows);
        let mut report = File::create(stage.join(FILES[1]))?;
        writeln!(report, "{}", serde_json::to_string_pretty(summary)?)?;
        report.sync_all()?;
        drop(report);

        let lock_path = output.join(".acm-benchmark.lock");
        regular(&lock_path)?;
        let lock = OpenOptions::new()
            .read(true)
            .write(true)
            .create(true)
            .truncate(false)
            .open(lock_path)?;
        lock.lock_exclusive()?;
        recover(output)?;
        check_previous(output)?;
        fs::write(stage.join("journal"), &name)?;
        fs::rename(stage.join("journal"), output.join(JOURNAL))?;
        journaled = true;
        recover(output)
    })();
    if !journaled {
        cleanup(&stage)?;
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resumes_pair_after_first_rename_and_limits_cleanup_to_its_own_files() {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let dir =
            std::env::temp_dir().join(format!("acm-publication-{}-{nonce}", std::process::id()));
        let name = format!("{PREFIX}1-1");
        let stage = dir.join(&name);
        fs::create_dir(&dir).unwrap();
        fs::create_dir(&stage).unwrap();
        fs::write(dir.join(FILES[0]), "new cases").unwrap();
        fs::write(dir.join(FILES[1]), "old summary").unwrap();
        fs::write(stage.join(FILES[1]), "new summary").unwrap();
        fs::write(dir.join(JOURNAL), name).unwrap();
        fs::write(dir.join("notes"), "keep").unwrap();

        recover(&dir).unwrap();
        recover(&dir).unwrap();
        assert_eq!(fs::read_to_string(dir.join(FILES[0])).unwrap(), "new cases");
        assert_eq!(
            fs::read_to_string(dir.join(FILES[1])).unwrap(),
            "new summary"
        );
        assert_eq!(fs::read_to_string(dir.join("notes")).unwrap(), "keep");
        assert!(!stage.exists());
        assert!(!dir.join(JOURNAL).exists());
        assert!(check_previous(&dir).is_err());
        fs::remove_dir_all(dir).unwrap();
    }
}
