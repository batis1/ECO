use std::io::Write;
use std::process::{Command, Stdio};

#[test]
fn projection_stream_is_a_multiset() {
    let mut child = Command::new(env!("CARGO_BIN_EXE_reduce"))
        .arg(r#"[{"message":"x"},{"container_name":"worker"}]"#)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let payload = b"{\"message\":\"x\",\"container_name\":\"worker\"}\n";
    let mut input = child.stdin.take().unwrap();
    input.write_all(payload).unwrap();
    input.write_all(payload).unwrap();
    drop(input);
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    let data: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(data["counts"], serde_json::json!([2, 2]));
}

#[cfg(unix)]
#[test]
fn failed_backend_does_not_publish_a_valid_prefix() {
    let out = Command::new(env!("CARGO_BIN_EXE_reduce"))
        .args([r#"[{"message":"x"}]"#, "/bin/sh", "-c", "echo '{}'; exit 3"])
        .output().unwrap();
    assert!(!out.status.success());
    assert!(out.stdout.is_empty());
}
