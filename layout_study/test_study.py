import json
from pathlib import Path
import tempfile
import unittest

from analyze import HERE, checked, read, summary
from build import control
from drift import Coverage
from order import cluster, interleave
from run import classify, validate, validate_catalog
from build import digest


class StudyTests(unittest.TestCase):
    def test_index_requires_matching_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            loc = Path(d) / "archives"
            loc.mkdir()
            (loc / "a").touch()
            catalog = loc.parent / "catalog.json"
            catalog.write_text("[]")
            with self.assertRaises(ValueError):
                validate_catalog(loc, {"catalog_hash":digest(catalog)})
            catalog.write_text(json.dumps([dict(id="a", owners={}, labels={})]))
            spec = {"catalog_hash":digest(catalog)}
            validate_catalog(loc, spec)
            (loc / "b").touch()
            with self.assertRaises(ValueError):
                validate_catalog(loc, spec)
            catalog.write_text("[]")
            with self.assertRaises(ValueError):
                validate_catalog(loc, spec)

    def test_overlap_invariants(self):
        reference = json.loads((HERE / "primary.json").read_text())
        for phase, n in (("overlap", 60), ("policy", 45)):
            meta = json.loads((HERE / (phase + "-manifest.json")).read_text())
            self.assertEqual(meta["oracle"], reference["oracle"])
            self.assertEqual(meta["clp_sha256"], reference["clp_sha256"])
            for layout in meta["layouts"]:
                self.assertEqual(layout["source_bytes"], 214291453)
                self.assertEqual(len(layout["files"]), 18)
                self.assertEqual(sum(layout["moved"].values()), 0 if layout["layout"] == "clean" else 72)
            rows = checked(phase)
            self.assertEqual(len(rows), n)
            self.assertTrue(all(r["status"] == "exact" for r in rows))

    def test_policy_candidates_and_invocations(self):
        candidates = dict(all=1, errors1=2, errors3=4, errors6=7, spread=13)
        for row in checked("policy"):
            n = candidates[row["layout"]]
            for job in row["result"]["jobs"]:
                if row["mode"] != "fused":
                    self.assertEqual(job["candidates"], n)
                self.assertEqual(len(job["calls_ms"]), n if row["mode"]=="mark_index" else 1)
                if row["mode"] == "one_or_scan":
                    self.assertEqual(job["actual"], "mark_index" if n == 1 else "fused")

    def test_incomplete_or_drifted_input(self):
        c = Coverage({"frontend_error"})
        c.observe(dict(mark="frontend_error", container_name="frontend"))
        self.assertFalse(c.allows(["frontend_error"], complete=False))
        self.assertFalse(c.allows(["other_error"], complete=True))
        self.assertTrue(c.allows(["frontend_error"], complete=True))
        c.observe(dict(mark="frontend_error"))
        self.assertFalse(c.allows(["frontend_error"], complete=True))
        rows = read(HERE / "drift.jsonl")
        self.assertEqual([r["selected"] for r in rows], [2] * 4)
        self.assertEqual([r["exists"] for r in rows], [2, 1, 2, 2])
        self.assertEqual([r["service"] for r in rows], [2, 1, 1, 1])

    def test_source_contract(self):
        wanted = {"frontend_error"}
        for service in (None, "", "cartservice"):
            with self.assertRaises(ValueError):
                validate({"mark": "frontend_error", "container_name": service}, wanted)
        validate({"mark": "frontend_error", "container_name": "frontend"}, wanted)

    def test_stable_partition(self):
        a = b'{"cid":"ambient","mark":"ambient_ok","message":"hello"}\n' * 6
        b = b'{"cid":"x","container_name":"s"}\n' * 5
        with tempfile.TemporaryDirectory() as d:
            p, m, x, y = [Path(d) / name for name in "pmxy"]
            p.write_bytes(a + b)
            interleave(p, len(a), m)
            self.assertNotEqual(m.read_bytes(), a + b)
            cluster(m, x, y)
            self.assertEqual((x.read_bytes(), y.read_bytes()), (a, b))

    def test_padded_control(self):
        line = b'{"cid":"ambient","mark":"ambient_ok","message":"hello world!"}\n'
        other = control(line)
        self.assertEqual(len(other), len(line))
        self.assertEqual(json.loads(other)["message"], "x" * 12)
        with self.assertRaises(ValueError):
            control(b'{"cid":"incident"}\n')

    def test_batches_and_inventory(self):
        a, b = [json.loads((HERE / f"{key}.json").read_text()) for key in ("primary", "additional")]
        for field in ("inputs", "oracle", "clp_sha256"):
            self.assertEqual(a[field], b[field])
        rows = checked("screen") + checked("repeat") + checked("order")
        self.assertEqual(len(rows), 87)
        self.assertEqual(sum(x["status"] == "exact" for x in rows), 51)
        self.assertEqual(sum(x["status"] == "oom" for x in rows), 36)
        self.assertTrue(all(not x["pre_resident"] for x in rows))

    def test_no_partial_answers(self):
        r = next(row for row in checked("order") if row["status"] == "exact")
        oracle = json.loads((HERE / "primary.json").read_text())["oracle"]
        r["result"]["jobs"].pop()
        self.assertEqual(classify(r, oracle), "wrong")
        r["result"]["jobs"].clear()
        self.assertEqual(classify(r, oracle), "wrong")

    def test_diagnostic_ablation(self):
        d = read(HERE / "diagnostics.jsonl")
        self.assertEqual(len(d), 8)
        self.assertEqual({x["matches"] for x in d}, {131})
        self.assertTrue(all(x["schema_skips"] == 0 for x in d if not x["exists"]))
        self.assertEqual({x["layout"]: x["schema_skips"] for x in d if x["exists"]},
                         dict(native16=68, mixed16=0, native64=15, group64=19))

    def test_failed_cells_do_not_claim_latency(self):
        groups = list(summary(checked("order")))
        self.assertEqual(len(groups), 12)
        self.assertTrue(all(r["trials"] == 3 for r in groups))
        self.assertTrue(all(r["ms"] is None for r in groups if r["oom"] == 3))


if __name__ == "__main__":
    unittest.main()
