"""Independent engine probes for degenerate ranges and absent results."""
import json
from pathlib import Path
import sys

from benchmark import TEST
from optimizer import Query, Snapshot
from prepare import rows


def main(root, clp):
    rule = json.loads((root/"results/policy.json").read_text())["rule"]
    for name in TEST:
        db = Snapshot(root/name, clp)
        data = [(r["event"], r["size"]) for r in rows(root/(name+".zip"), name)]
        n = len(data)
        probes = [Query("E999999999",1,n,0), Query(data[0][0],n+1,n+2,0)]
        for i in (1,n//16,n//16+1,n//2,n):
            event, size = data[i-1]
            probes.extend([Query(event,i,i,size), Query(event,i,i,size+1)])
        for q in probes:
            expected = sum(k == q.event and b >= q.min_size for k,b in data[q.lo-1:q.hi])
            for m in ("adaptive","native","aggregate"):
                r = db.execute(q,m,rule)
                if r["value"] != expected:
                    raise ValueError((name,q,m,expected,r))
        print(name,len(probes)*3,"correct",flush=True)


if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
