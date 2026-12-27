"""Build paired CLP-S layouts from the frozen near-mixed records (Linux)."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
MIB = 1 << 20
TARGETS = (8, 16, 32, 64)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def control(line):
    # Match serialized length, schema and filter fields, change only message content.
    prefix = b'{"cid":"ambient","mark":"ambient_ok","message":"'
    suffix = b'"}' + b"\n"
    if not (line.startswith(prefix) and line.endswith(suffix)):
        raise ValueError("unexpected background schema")
    return prefix + b"x" * (len(line) - len(prefix) - len(suffix)) + suffix


def materialize(root, blind, spec, tmp):
    cases = sorted(blind.glob("*.jsonl"))
    if [digest(p) for p in cases] != spec["blind_hashes"]:
        raise ValueError("incident input hash mismatch")
    oracle = {}
    paths = [tmp / f"block-{i}" for i in range(4)]
    fingerprints = []
    for i, (path, cut) in enumerate(zip(paths, spec["background_prefix_bytes"], strict=True)):
        with (root / f"background-{i}.jsonl").open("rb") as src, path.open("xb") as out:
            while src.tell() < cut:
                line = src.readline()
                if not line or src.tell() > cut:
                    raise ValueError("invalid background cut")
                control(line)
                out.write(line)
    handles = [p.open("ab") for p in paths]
    try:
        for case in cases:
            counts = Counter()
            with case.open("rb") as src:
                for i, line in enumerate(src):
                    row = json.loads(line)
                    if row["cid"] != case.stem:
                        raise ValueError("case key mismatch")
                    counts[row["mark"]] += 1
                    handles[i % 4].write(line)
            oracle[case.stem] = counts
    finally:
        for h in handles:
            h.close()
    for path in paths:
        fingerprints.append(dict(bytes=path.stat().st_size, sha256=digest(path)))
    return paths, fingerprints, oracle


def compress(clp, dest, inputs, target=None):
    loc = dest / "archives"
    loc.mkdir(parents=True)
    start = time.monotonic()
    for path in inputs:
        args = [clp, "c", "--single-file-archive"]
        if target:
            args += ["--target-encoded-size", str(target * MIB)]
        subprocess.run([*args, loc, path], check=True, stdout=subprocess.DEVNULL)
    elapsed = time.monotonic() - start
    files = sorted(loc.iterdir())
    if not files or (target is None and len(files) != len(inputs)):
        raise ValueError("unexpected archive count")
    # Only full scans are permitted. Existing worker requires a catalog.
    (dest / "catalog.json").write_text("[]")
    return dict(layout=dest.name, target_mib=target, ingest_s=elapsed,
                files=[dict(id=p.name, size=p.stat().st_size, sha256=digest(p)) for p in files])


def main():
    parser = argparse.ArgumentParser()
    for name in ("clp", "archives", "blind", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if os.geteuid() == 0:
        raise SystemExit("Build inputs as an unprivileged user")
    args.out.mkdir()
    manifests = ROOT / "results/resource/layouts.jsonl"
    spec, = [s for s in map(json.loads, manifests.read_text().splitlines()) if s["layout"] == "near-mixed"]
    with tempfile.TemporaryDirectory(dir=args.out) as td:
        paths, fingerprints, oracle = materialize(args.archives, args.blind, spec, Path(td))
        layouts = []
        def build(name, target=None):
            row = compress(args.clp, args.out / name, paths, target)
            layouts.append(row)
            print(name, len(row["files"]), sum(p["size"] for p in row["files"]), flush=True)
        build("original4")
        for n in TARGETS:
            build(f"native{n}", n)
        for path, cut in zip(paths, spec["background_prefix_bytes"], strict=True):
            alt = path.with_suffix(".control")
            with path.open("rb") as src, alt.open("xb") as dst:
                for line in src:
                    dst.write(control(line) if src.tell() <= cut else line)
            if alt.stat().st_size != path.stat().st_size:
                raise ValueError("control length mismatch")
            alt.replace(path)
        build("control4")
        meta = dict(clp_sha256=digest(args.clp), inputs=fingerprints, layouts=layouts,
                    control_sha256=[digest(p) for p in paths], oracle=oracle)
        (args.out / "manifest.json").write_text(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
