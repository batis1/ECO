"""Exercise a conservative ingest-time proof and counterexamples on actual CLP-S."""
from dataclasses import dataclass, field
import json
from pathlib import Path
import subprocess
import sys
import tempfile


@dataclass
class Coverage:
    """Sufficient conditions for the study's exact, normalized lowercase mark vocabulary."""
    targets: set
    seen: set = field(default_factory=set)
    unsafe: set = field(default_factory=set)

    def observe(self, record):
        mark = record.get("mark")
        if not isinstance(mark, str) or not mark.isascii() or mark != mark.lower():
            self.unsafe.update(self.targets)
        elif mark in self.targets:
            self.seen.add(mark)
            if record.get("container_name") != mark.rsplit("_", 1)[0]:
                self.unsafe.add(mark)

    def allows(self, requested, *, complete):
        return bool(complete and requested and set(requested) <= self.seen - self.unsafe)


def count(clp, archives, q):
    p = subprocess.run([clp, "s", archives, q, "--count"], check=True,
                       capture_output=True, text=True, timeout=10)
    return sum(json.loads(x)["count"] for x in p.stdout.splitlines())


def demo(clp):
    event = dict(cid="i0", mark="frontend_error")
    good = dict(event, container_name="frontend")
    for condition, extra in [("consistent", good), ("absent", event),
                             ("null", dict(event, container_name=None)),
                             ("different", dict(event, container_name="cartservice"))]:
        with tempfile.TemporaryDirectory() as temp:
            src = Path(temp) / "test.jsonl"
            archives = Path(temp) / "archives"
            proof = Coverage({"frontend_error"})
            with src.open("w") as out:
                for row in (good, extra, dict(good, cid="i1")):
                    proof.observe(row)
                    print(json.dumps(row), file=out)
            subprocess.run([clp, "c", "--single-file-archive", archives, src],
                           check=True, stdout=subprocess.DEVNULL, timeout=10)
            q = "cid: i0 AND mark: frontend_error"
            allow = proof.allows(["frontend_error"], complete=True)
            original = count(clp, archives, q)
            exists = count(clp, archives, q + " AND container_name: *")
            service = count(clp, archives, q + " AND container_name: frontend")
            chosen = exists if allow else original
            if original != 2 or chosen != 2:
                raise ValueError("unsafe count")
            print(json.dumps(dict(condition=condition, original=original, exists=exists,
                                  service=service, use_guard=allow, selected=chosen)))


if __name__ == "__main__":
    demo(Path(sys.argv[1]))
