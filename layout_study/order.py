"""Break the original ordering, then physically isolate schemas at ingestion."""
import argparse
import json
from pathlib import Path
import tempfile
import time

from build import ROOT, compress, digest, materialize


def interleave(path, cut, out):
    size = path.stat().st_size
    if not 0 < cut < size:
        raise ValueError("expected background and incident records")
    with path.open("rb") as bg, path.open("rb") as incident, out.open("xb") as dest:
        incident.seek(cut)
        while bg.tell() < cut:
            dest.write(bg.readline())
            while (incident.tell() - cut) * cut < (size - cut) * bg.tell():
                dest.write(incident.readline())
    if out.stat().st_size != size:
        raise ValueError("lost input bytes")


def cluster(path, left, right):
    with path.open("rb") as src, left.open("xb") as a, right.open("xb") as b:
        for line in src:
            (b if "container_name" in json.loads(line) else a).write(line)


def main():
    parser = argparse.ArgumentParser()
    for key in ("clp", "archives", "blind", "first", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    original = json.loads((args.first / "manifest.json").read_text())
    args.out.mkdir()
    specs = (ROOT / "results/resource/layouts.jsonl").read_text().splitlines()
    spec, = [s for s in map(json.loads, specs) if s["layout"] == "near-mixed"]
    with tempfile.TemporaryDirectory(dir=args.out) as td:
        paths, fingerprints, oracle = materialize(args.archives, args.blind, spec, Path(td))
        if fingerprints != original["inputs"] or oracle != original["oracle"]:
            raise ValueError("changed source")
        mixed, grouped = [], []
        cost = 0
        for p, cut in zip(paths, spec["background_prefix_bytes"], strict=True):
            m = p.with_suffix(".mixed")
            interleave(p, cut, m)
            mixed.append(m)
            a, b = p.with_suffix(".left"), p.with_suffix(".right")
            start = time.monotonic()
            cluster(m, a, b)
            cost += time.monotonic() - start
            grouped.extend([a, b])
            # Grouping must recover *exactly* the original two streams, in order.
            with p.open("rb") as src:
                for piece in (a, b):
                    with piece.open("rb") as pf:
                        for chunk in iter(lambda: pf.read(1 << 20), b""):
                            if chunk != src.read(len(chunk)):
                                raise ValueError("unstable grouping or schema drift")
                if src.read(1):
                    raise ValueError("truncated grouping")
            p.unlink()
        layouts = []
        for name, sources, target in [("mixed16", mixed, 16), ("group64", grouped, 64)]:
            row = compress(args.clp, args.out / name, sources, target)
            row["partition_s"] = cost if sources is grouped else 0
            layouts.append(row)
            print(name, len(row["files"]), row["ingest_s"], flush=True)
        meta = dict(clp_sha256=digest(args.clp), inputs=fingerprints, layouts=layouts, oracle=oracle)
        (args.out / "manifest.json").write_text(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
