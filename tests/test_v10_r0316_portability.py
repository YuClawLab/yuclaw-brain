"""R03-16 S5 (R16-L01, L02; F14): new draft records fork and round-trip with rewritten references; packages carry them in a declared
component; recipients recompute views, diffs and sensitivity rows; raw workbook bytes and export trust anchors never travel; a tampered
label with recomputed outer hashes cannot replace the recomputation. Uses the fictional practice workspace (Routes R, E, W)."""
import hashlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

from v9.delta import desk as K, fplan as F, pcheck as CK, pfork as PF, ppackage as PP, research as R, rproject as P, rtypes as RT, srcrev as SR, wbfund as WB, workbook_view as WV

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Practice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); ws = pathlib.Path(cls.tmp.name) / "ws"
        r = subprocess.run([sys.executable, "-m", "v9.delta", "practice-init", str(ws), "--financing", "--funding"], capture_output=True, text=True, cwd=str(ROOT), env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"})
        assert r.returncode == 0, r.stderr[-500:]
        cls.d = K.Desk(ws / "desk"); cls.st = R.ResearchStore(cls.d.root); cls.seeds = json.loads(r.stdout)["funding_projects"]
        # a committed source revision, a saved sensitivity run, a company link and a consumed workbook export
        rr = cls.seeds["R"]; cc = rr["association"]
        pv = SR.preview(cls.d, cls.st.get(cc, 1), cls.st.get(cc, 2)); cls.rev = SR.save(cls.d, pv, project=rr["project"])
        plan7 = cls.st.history(rr["sensitivity_plan"])[-1]; s = F.plan_body(plan7)["sensitivity"]; axes = [(a["name"], a["values"]) for a in s["axes"]]
        res = SR.sensitivity(F.plan_body(plan7), axes, SR.apply_spec(s), cap=6)
        cls.st.save("SENSITIVITY", {"schema": SR.SENS_SCHEMA, "plan": {"id": plan7["id"], "revision": plan7["revision"]}, "project": rr["project"], **{k: res[k] for k in ("axes", "order", "total", "cap", "cursor", "tested", "untested", "matters", "complete")}}, name="sens")
        from v9.delta import etf_view as EV
        ee = cls.seeds["E"]; EV.post(cls.d, "/project/etf/save", {"pid": ee["project"], "fund": "PARENT", "company": "Q", "plan": ee["plan"], "cutoff": "2027-01-15"}, {}, "en", "x")
        ww = cls.seeds["W"]; plan9 = cls.st.history(ww["plan"])[-1]; ex = WB.export(cls.d, plan9, project=ww["project"], editable=["EQ10"])
        data = (WB._folder(cls.d) / ex["body"]["file"]).read_bytes()
        import re
        z = zipfile.ZipFile(io.BytesIO(data)); bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as o:
            for i in z.infolist():
                b = z.read(i.filename)
                if i.filename == "xl/worksheets/sheet1.xml":
                    b = re.sub(rb'(<c r="E3"[^>]*>)<v>[^<]*</v>', rb"\g<1><v>12</v>", b)
                o.writestr(i.filename, b)
        ins = WB.inspect(cls.d, bio.getvalue(), "edit12.xlsx", project=ww["project"]); cls.wb = WB.save(cls.d, ins, ins["preview_id"], project=ww["project"])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def fork(self, pid):
        ck, _p = CK.checkpoint_and_attach(self.d, P.get(self.d, pid), note="fork"); pv = PF.preview(self.d, ck, name=f"fork of {pid}")
        res = PF.fork(self.d, ck, name=f"fork of {pid}", token=pv["token"]); return pv, res

    def test_new_kinds_are_declared_and_discovered(self):
        disc = RT.discover([self.st.path]); chk = RT.check(disc)
        self.assertEqual(chk["state"], "ALL_DECLARED", chk["undeclared"])
        for k in ("SOURCE_REVISION", "REVISION_TXN", "SENSITIVITY", "ETF_HOLDINGS", "COMPANY_LINK", "FUNDING_EXPORT"):
            self.assertIn(k, disc["from_stores"], k); self.assertNotEqual(RT.rule(k), "UNDECLARED")

    def test_fork_round_trips_revision_sensitivity_and_rewrites_references(self):
        pv, res = self.fork(self.seeds["R"]["project"]); kinds = {r["kind"] for r in pv["closure"]["records"]}
        self.assertTrue({"SOURCE_REVISION", "SENSITIVITY", "CITATION_CONTEXT", "FUNDING_PLAN"} <= kinds, kinds)
        v = PF.verify(self.d, res); self.assertEqual(v["state"], "PASS", [r for r in v["rows"] if not (r["projection_equal"] and r["references_rewritten"])])
        sr_new = res["id_map"][[k for k in res["id_map"] if k.startswith("SV-")][0]]; b = self.st.get(*sr_new.split("@")) if False else self.st.get(sr_new.split("@")[0])["body"]
        self.assertTrue(all(f'{c["id"]}@{c["revision"]}' in res["id_map"].values() for c in b["children"]))
        child = self.st.get(b["children"][0]["id"])["body"]; self.assertNotIn("revision_txn", child); self.assertTrue(child["fork"]["source_revision_txn"])

    def test_fork_of_etf_links_keeps_them_current(self):
        pv, res = self.fork(self.seeds["E"]["project"]); self.assertEqual(PF.verify(self.d, res)["state"], "PASS")
        from v9.delta import etf_view as EV
        h = EV.v_etf(self.d, "en", {"pid": [res["project"]]}, "x"); h = h.decode() if isinstance(h, bytes) else h
        self.assertIn('data-link-state="CURRENT"', h); self.assertNotIn('data-link-state="STALE"', h)

    def test_workbook_export_is_referenced_never_copied_and_raw_bytes_never_travel(self):
        pv, res = self.fork(self.seeds["W"]["project"]); rows = {(r["kind"], r["rule"]) for r in pv["closure"]["records"]}
        self.assertIn(("FUNDING_EXPORT", "REFERENCE"), rows); self.assertNotIn(("FUNDING_EXPORT", "COPY"), rows)
        data = PP.export3(self.d, P.get(self.d, self.seeds["W"]["project"]))
        z = zipfile.ZipFile(io.BytesIO(data)); blob = b"".join(z.read(n) for n in z.namelist())
        self.assertFalse(any(n.endswith(".xlsx") for n in z.namelist())); self.assertNotIn(b"<worksheet", blob); self.assertNotIn(b"PK\x03\x04", blob)
        self.assertNotIn(str(self.d.root).encode(), blob)
        self.assertIn(b'"input_file_sha256"', blob)                               # digest provenance travels, not bytes

    def test_package_drafts_are_declared_rechecked_and_tamper_resistant(self):
        data = PP.export3(self.d, P.get(self.d, self.seeds["E"]["project"]))
        m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
        self.assertIn("yuclaw.project-package-drafts/16", m["required_semantics"]); self.assertIn(PP.DRAFTS16, m["components"])
        v = PP.verify3(data); self.assertEqual(v["drafts16"]["state"], "REPRODUCED", v["drafts16"])
        z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist()}; d16 = json.loads(parts[PP.DRAFTS16])
        for r in d16["records"]:
            if r["kind"] == "COMPANY_LINK":
                r["body"]["view_digest"] = "0" * 64; r["body"]["relationship"] = "NO_TRACED_LINK"
        parts[PP.DRAFTS16] = json.dumps(d16).encode(); m["components"][PP.DRAFTS16]["sha256"] = hashlib.sha256(parts[PP.DRAFTS16]).hexdigest(); parts["MANIFEST.json"] = json.dumps(m).encode()
        bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as o:
            for n, b in parts.items():
                o.writestr(n, b)
        v2 = PP.verify3(bio.getvalue()); row = next(x for x in v2["drafts16"]["rows"] if x["kind"] == "COMPANY_LINK")
        self.assertEqual(row["state"], "NOT_REPRODUCED"); self.assertEqual(row["recipient_relationship"], "DIRECT")

    def test_revision_package_rechecks_the_diff(self):
        data = PP.export3(self.d, P.get(self.d, self.seeds["R"]["project"])); v = PP.verify3(data)
        rows = [x for x in v["drafts16"]["rows"] if x["kind"] in ("SOURCE_REVISION", "SENSITIVITY")]
        self.assertTrue(rows and all(x["state"] == "REPRODUCED" for x in rows), rows)


if __name__ == "__main__":
    unittest.main()
