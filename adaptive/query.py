"""Run a single count query against a prepared, sealed corpus."""
import argparse
import json
from pathlib import Path

from optimizer import Query, Snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("clp", type=Path)
    parser.add_argument("event", help="Loghub event code, e.g. E168")
    parser.add_argument("lo", type=int, help="first record ordinal, inclusive from 1")
    parser.add_argument("hi", type=int, help="last record ordinal, inclusive")
    parser.add_argument("--min-size", type=int, default=0, help="minimum UTF-8 content bytes")
    parser.add_argument("--policy", type=Path, default=Path(__file__).parent/"heldout/policy.json")
    parser.add_argument("--verify", action="store_true", help="compare with native CLP")
    a = parser.parse_args()
    q = Query(a.event, a.lo, a.hi, a.min_size)
    db = Snapshot(a.folder, a.clp)
    rule = json.loads(a.policy.read_text())["rule"]
    db.check()
    r = db.execute(q, "adaptive", rule)
    if a.verify:
        actual = db.execute(q, "native")
        if actual["value"] != r["value"]:
            raise RuntimeError("disagreement with stock CLP")
        r["native_us"] = actual["us"]
    db.check()
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
