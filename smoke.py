"""Linux smoke test for a pinned CLP binary. Uses temporary archives and no network."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
FEATURES = ["timeout", "dequeue", "ack"]


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(args):
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter_ns()
    r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    duration = time.perf_counter_ns() - start
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace"))
    return r.stdout, dict(wall_ns=duration, child_cpu_s=round(
        after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime, 6),
        stdout_bytes=len(r.stdout))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clp_s", type=Path)
    ap.add_argument("--rust-bin", type=Path)
    a = ap.parse_args()
    exe = str(a.clp_s.resolve())
    src = ROOT / "fixtures/events.jsonl"
    rows = [json.loads(s) for s in src.read_text().splitlines()]
    ref = [sum(row.get("event") == f for row in rows) for f in FEATURES]
    report = dict(type="synthetic-integration-smoke", input_sha256=digest(src),
                  clp_s_sha256=digest(exe), input_rows=len(rows), features=FEATURES,
                  expected=ref, device_bytes_read=None, cache_regime="uncontrolled")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "archives"
        archive.mkdir()
        _, report["compress"] = run([exe, "c", str(archive), str(src)])
        report["archive_file_bytes"] = sum(p.stat().st_size for p in archive.rglob("*") if p.is_file())
        base = [exe, "s", str(archive)]
        for label, query in [("fused", " OR ".join("event: " + f for f in FEATURES)),
                             ("project_all", "*")]:
            data, m = run(base + [query, "--projection", "event"])
            projected = [json.loads(s) for s in data.splitlines()]
            scores = [sum(r.get("event") == f for r in projected) for f in FEATURES]
            if scores != ref:
                raise RuntimeError((label, scores, ref))
            report[label] = dict(**m, counts=scores)
        scalar = []
        for f, expected in zip(FEATURES, ref):
            data, m = run(base + ["event: " + f, "--count"])
            if sum(json.loads(line)["count"] for line in data.splitlines()) != expected:
                raise RuntimeError(("scalar mismatch", f, data, expected))
            scalar.append(dict(**m, count=expected))
        report["separate_counts"] = scalar
        if a.rust_bin:
            data, m = run([str(a.rust_bin.resolve()), exe, str(archive)])
            got = json.loads(data)
            if got["counts"] != ref:
                raise RuntimeError(("rust", got, ref))
            report["rust"] = dict(**m, output=got, binary_sha256=digest(a.rust_bin))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
