"""Independent, untimed CLP diagnostics for one case. Never fit a policy here."""
import json
from pathlib import Path
import subprocess
import sys

from build import ROOT
sys.path.insert(0, str(ROOT / "resource"))
from policies import marks


def main(clp, base, additional):
    feats = marks(6, "error")
    for name in ("native16", "mixed16", "native64", "group64"):
        root = base if name.startswith("native") else additional
        counts = json.loads((root / "manifest.json").read_text())["oracle"]["i4"]
        archives = root / name / "archives"
        q = "cid: i4 AND (" + " OR ".join("mark: " + f for f in feats) + ")"
        for exists in (False, True):
            query = q + (" AND container_name: *" if exists else "")
            p = subprocess.run([clp, "s", archives, query, "--count"],
                               check=True, capture_output=True, text=True, timeout=60)
            matches = sum(json.loads(line)["count"] for line in p.stdout.splitlines())
            if matches != sum(counts.get(k, 0) for k in feats):
                raise ValueError("count mismatch")
            print(json.dumps(dict(layout=name, exists=exists, archives=len(list(archives.iterdir())),
                                  schema_skips=p.stderr.count("No matching schemas for query"),
                                  matches=matches)), flush=True)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
