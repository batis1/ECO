import json
from pathlib import Path
import random
import tempfile
import unittest

from audit import audit, HERE, load
from benchmark import TEST
from optimizer import partition, choose, Query, Snapshot, sha
from prepare import summarize


class OptimizerTests(unittest.TestCase):
    def test_differential_randomized(self):
        rng = random.Random(7104)
        for _ in range(40):
            parts = {}
            for i in range(300):
                key = str(rng.randrange(16))
                parts.setdefault(key, []).append(dict(seq=i+1,event=f"E{rng.randrange(7)}",size=rng.randrange(0,50)))
            entries = [dict(id=k,stats=summarize(p)) for k,p in parts.items()]
            for _ in range(100):
                lo = rng.randint(1,310)
                q = Query("E"+str(rng.randrange(9)),lo,rng.randint(lo,311),rng.randrange(55))
                def plain(keys):
                    return sum(r["event"] == q.event and q.lo <= r["seq"] <= q.hi and r["size"] >= q.min_size
                               for k in keys for r in parts[k])
                exact = plain(parts)
                for use_counts in (True, False):
                    known, ids = partition(entries, q, use_counts)
                    self.assertEqual(known + plain(ids), exact)

    def test_query_validation(self):
        for args in [("E1 OR E2",1,2,3),("E1",0,7,2),("E3",2,1,0),("E3",1,3,-1),("E4",1,True,0)]:
            with self.assertRaises(ValueError):
                Query(*args)

    def test_cutoffs(self):
        rule = dict(full_at=.5,scope_one=True)
        for n, expected in [(0,"metadata"), (1,"scoped"), (7,"batch"), (8,"native"), (16,"native")]:
            self.assertEqual(choose(list(range(n)),16,rule),expected)

    def test_archive_and_index_drift(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"shards").mkdir()
            (root/"single").mkdir()
            (root/"fake").touch()
            files = ["shards/A","single/B","index.json"]
            for name in files:
                (root/name).write_text("[]")
            meta = dict(binary=sha(root/"fake"), seal={name:sha(root/name) for name in files})
            (root/"manifest.json").write_text(json.dumps(meta))
            self.assertIsNone(Snapshot(root,root/"fake").cache)
            (root/"index.json").write_text("damaged")
            db = Snapshot(root,root/"fake")
            db.count = lambda *args: 37
            r = db.execute(Query("E1",1,3,0),"adaptive",{})
            self.assertEqual((r["value"],r["plan"]), (37,"fallback"))
            (root/"shards/A").unlink()
            with self.assertRaises(ValueError):
                db.check()
            with self.assertRaises(ValueError):
                Snapshot(root,root/"fake")

    def test_heldout_integrity(self):
        audit(HERE/"heldout")
        for name in TEST:
            primary, a = load(HERE/"heldout",name)
            stress, b = load(HERE/"stress",name)
            self.assertEqual(primary["seal"],stress["seal"])
            self.assertEqual((len(a),len(b)),(80,120))
            for cells in (a,b):
                for (q, method), rows in cells.items():
                    self.assertEqual(len(rows),5)
                    self.assertEqual(len({r["plan"] for r in rows}),1)
                    if method=="adaptive" and rows[0]["plan"]=="native":
                        self.assertEqual(rows[0]["known"],0)

    def test_capped_replay(self):
        truth = {}
        for folder in ("heldout","stress"):
            for name in TEST:
                meta,_ = load(HERE/folder,name)
                for k, v in meta["answers"].items():
                    for method in ("adaptive","native"):
                        truth[name,k,method] = v
        self.assertEqual(len(truth),480)
        for r in map(json.loads,(HERE/"pressure.jsonl").read_text().splitlines()):
            self.assertEqual((r["max_bytes"],r["swap_bytes"]),(96<<20,0))
            self.assertEqual(truth.pop((r["dataset"],r["qid"],r["method"])),r["value"])
        self.assertFalse(truth)


if __name__=="__main__":
    unittest.main()
