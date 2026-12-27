import itertools,json,unittest
from pathlib import Path
from policies import SERVICES,marks

D=Path(__file__).resolve().parents[1]/"results/resource"
def load(name):return json.loads((D/name).read_text())
def rows(name):return [json.loads(l) for l in (D/name).read_text(encoding="utf-8-sig").splitlines()]
class RecordedEvidence(unittest.TestCase):
    def test_registered_cells(self):
        trials=rows("trials.jsonl")
        keys=("layout","split","mode","kind","width","cores","concurrency","warm","repeat","contract")
        self.assertEqual(len({tuple(r[k] for k in keys) for r in trials}),311)
        self.assertEqual(len(trials),311)
        self.assertTrue(all(r["contract"] in ("count","presence") and type(r["warm"]) is bool for r in trials))
        self.assertEqual(sum(r["warm"] for r in trials),18)
    def test_blind_evidence(self):
        state=load("ingest-state.json")
        self.assertEqual(len(set(state["seen"])),6)
        for name in ["trials.jsonl","reshape.jsonl","confirm.jsonl"]:
            for r in rows(name):
                self.assertEqual(r["max_bytes"],96<<20)
                self.assertEqual(r["cpu_max"],f'{100000*r["cores"]} 100000')
                if r["exit"]:
                    self.assertIsNone(r["result"])
                    continue
                self.assertTrue(r["correct"])
                for j in r["result"]["jobs"]:
                    vals=[state["counts"][j["cid"]].get(k,0) for k in marks(r["width"],r["kind"])]
                    self.assertEqual(j["vector"],vals if r["contract"]=="count" else [int(bool(v)) for v in vals])
    def test_correlation(self):
        for r in rows("correlation.jsonl"):
            self.assertEqual(r["result"]["correct"],8)
            self.assertEqual(r["result"]["calls"],16-int(8*r["joint"]) if r["early"] else 16)
    def test_prior_semantics(self):
        a=load("audit.json")
        for name in ("campaign/trials.jsonl","gate-final.jsonl","memory.jsonl"):
            self.assertEqual(a[name]["original_only"]+a[name]["rerun_only"],0)
        self.assertTrue(a["checks"]["same_controlled_predictions"])
    def test_sealed_sources(self):
        manifests=rows("layouts.jsonl")
        self.assertEqual(len({tuple(r["blind_hashes"]) for r in manifests}),1)
        self.assertEqual(len(set(manifests[0]["blind_hashes"])),6)
        self.assertEqual(len({tuple(r["background_prefix_bytes"]) for r in manifests if r["layout"].startswith("near")}),1)
if __name__=="__main__":unittest.main()
