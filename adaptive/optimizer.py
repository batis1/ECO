"""Exact aggregate planning for immutable CLP-S snapshots, using only the stock CLI."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fingerprint(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


@dataclass(frozen=True)
class Query:
    event: str
    lo: int
    hi: int
    min_size: int

    def __post_init__(self):
        if not re.fullmatch(r"E[0-9]+", self.event) or not all(
                type(v) is int for v in (self.lo, self.hi, self.min_size)):
            raise ValueError("expected a numeric event code and integer bounds")
        if self.lo < 1 or self.hi < self.lo or self.min_size < 0:
            raise ValueError("invalid range")

    @classmethod
    def parse(cls, fields):
        return cls(*(fields[k] for k in ("event", "lo", "hi", "min_size")))


def partition(entries, query, aggregate):
    """Use a count only when both inclusive predicates hold for every row of that event."""
    known, residual = 0, []
    for entry in entries:
        s = entry["stats"].get(query.event)
        if s is None:
            continue
        n, first, last, shortest, longest = s
        if first > query.hi or last < query.lo or longest < query.min_size:
            continue
        if aggregate and query.lo <= first and last <= query.hi and shortest >= query.min_size:
            known += n
        else:
            residual.append(entry["id"])
    return known, residual


def choose(ids, total, rule):
    if not ids:
        return "metadata"
    if len(ids) == 1 and rule["scope_one"]:
        return "scoped"
    if len(ids) / total >= rule["full_at"]:
        return "native"
    return "batch"


class Snapshot:
    """Open a sealed, local, read-only corpus. Never read oracle answers."""
    def __init__(self, folder, clp):
        self.folder, self.clp = Path(folder).resolve(), Path(clp).resolve()
        self.arc = self.folder / "shards"
        self.single = self.folder / "single"
        self.idx = self.folder / "index.json"
        meta = json.loads((self.folder / "manifest.json").read_text())
        if sha(self.clp) != meta["binary"]:
            raise ValueError("binary changed")
        self.seal = meta["seal"]
        self.stamp = self.state()
        expected = set(self.seal) - {"index.json"}
        if self.stamp.keys() != expected or any(sha(self.folder/k) != self.seal[k] for k in expected):
            raise ValueError("archive snapshot incomplete or changed")
        self.names = {p.name for p in self.arc.iterdir()}
        if not self.names or len(list(self.single.iterdir())) != 1:
            raise ValueError("empty or ambiguous snapshot")
        self.cache = self.index()

    def state(self):
        return {f"{directory.name}/{p.name}":fingerprint(p)
                for directory in (self.arc, self.single) for p in directory.iterdir()}

    def check(self):
        if self.state() != self.stamp:
            raise ValueError("archive changed during session")

    def index(self):
        try:
            raw = self.idx.read_bytes()
            if hashlib.sha256(raw).hexdigest() != self.seal.get("index.json"):
                return None
            entries = json.loads(raw)
            if len(entries) != len(self.names) or {e["id"] for e in entries} != self.names:
                return None
            return entries
        except (OSError, KeyError, TypeError, ValueError):
            return None

    def count(self, directory, q, allowed, one=None):
        # This benchmark maps source ordinal to Unix seconds. CLP's bounds take milliseconds.
        predicate = f"event: {q.event} AND size >= {q.min_size}"
        cmd = [self.clp, "s", directory, predicate, "--tge", str(1000*q.lo), "--tle", str(1000*q.hi), "--count"]
        if one:
            cmd.extend(["--archive-id", one])
        res = subprocess.run(cmd, capture_output=True, timeout=15, check=True)
        seen = set()
        total = 0
        for line in res.stdout.splitlines():
            record = json.loads(line)
            name, count = record["archive_id"], record["count"]
            if name not in allowed or name in seen or type(count) is not int or count < 0:
                raise ValueError("invalid CLP response")
            total += count
            seen.add(name)
        return total

    def execute(self, q, method, rule=None):
        t = time.perf_counter_ns()
        if method not in ("single", "native", "prune", "aggregate", "adaptive", "scope"):
            raise ValueError(method)
        plan, known, ids = method, 0, []
        if method not in ("single", "native"):
            if self.cache is None:
                plan = "fallback"
            else:
                known, ids = partition(self.cache, q, method != "prune")
                if method == "adaptive":
                    plan = choose(ids, len(self.cache), rule)
                elif not ids:
                    plan = "metadata"
                elif method == "scope" and len(ids) == 1:
                    plan = "scoped"
                else:
                    plan = "batch"
        planned = time.perf_counter_ns()
        if plan in ("native", "fallback"):
            known = 0
            result = self.count(self.arc, q, self.names)
        elif plan == "single":
            result = self.count(self.single, q, {p.name for p in self.single.iterdir()})
        elif plan == "metadata":
            result = known
        elif plan == "scoped":
            result = known + self.count(self.arc, q, set(ids), ids[0])
        else:
            # One process for the selected subset. Include directory creation and cleanup.
            with tempfile.TemporaryDirectory(prefix="clp-subset-") as d:
                for name in ids:
                    (Path(d)/name).symlink_to(self.arc/name)
                result = known + self.count(d, q, set(ids))
        return dict(value=result, plan=plan, residual=len(ids), known=known,
                    plan_us=(planned-t)/1e3, us=(time.perf_counter_ns()-t)/1e3)
