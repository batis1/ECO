use serde_json::{json, Value};
use std::error::Error;
use std::io::{BufRead, BufReader};
use std::process::{Command, Stdio};
use std::time::Instant;

// Fixed feature catalog for the baseline smoke test. Every occurrence counts.
const FEATURES: [&str; 3] = ["timeout", "dequeue", "ack"];
fn reduce(input: impl BufRead) -> Result<[u64; 3], Box<dyn Error>> {
    let mut counts = [0; 3];
    for line in input.lines() {
        let row: Value = serde_json::from_str(&line?)?;
        if let Some(i) = FEATURES.iter().position(|&f| row.get("event").and_then(Value::as_str) == Some(f)) {
            counts[i] += 1;
        }
    }
    Ok(counts)
}
fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = std::env::args_os().collect();
    if args.len() != 3 {
        return Err("usage: archive-triage-baseline CLP_S ARCHIVE_DIR".into());
    }
    let query = "event: timeout OR event: dequeue OR event: ack";
    let started = Instant::now();
    let mut child = Command::new(&args[1]).arg("s").arg(&args[2]).arg(query)
        .args(["--projection", "event"]).stdout(Stdio::piped()).spawn()?;
    let result = reduce(BufReader::new(child.stdout.take().ok_or("missing stdout")?));
    if result.is_err() { let _ = child.kill(); }
    if !child.wait()?.success() { return Err("CLP search failed".into()); }
    println!("{}", json!({"strategy":"fused-or-projection","features":FEATURES,
        "counts":result?,"wall_ns_including_child_and_reduce":started.elapsed().as_nanos() as u64}));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn preserves_duplicates_and_handles_missing() {
        let input = b"{\"event\":\"ack\"}\n{\"event\":\"ack\"}\n{}\n{\"event\":null}\n";
        assert_eq!(reduce(&input[..]).unwrap(), [0, 0, 2]);
    }
    #[test]
    fn malformed_input_is_not_absence() { assert!(reduce(&b"not-json\n"[..]).is_err()); }
}
