"""R03-15 S5: reference package /3 (K12, R15-L01/L03/L04) on fictional records."""
import io
import json
import pathlib
import tempfile
import unittest
import zipfile
from unittest import mock

from v9.delta import citectx as CX, ctxbind as CB, fplan as F, pcheck as CK, pfork as PF, ppackage as PP, research as R, rproject as P

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0315/FIXTURE_CONTRACT_R03_15_v1.json").read_text())["fixtures"]
F6 = CB.FIXTURE_HTML.encode()


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def rezip(data, edit):
    """Rewrite one component and recompute every outer hash (a consistent tamper)."""
    z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist()}; m = json.loads(parts.pop("MANIFEST.json"))
    for name in list(parts):
        o = json.loads(parts[name]); o2 = edit(name, o)
        if o2 is not None:
            parts[name] = PP._j(o2); m["components"][name]["sha256"] = PP._sha(parts[name])
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as z2:
        z2.writestr("MANIFEST.json", PP._j(m))
        for n, b in parts.items():
            z2.writestr(n, b)
    return bio.getvalue()


class Package3(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Desk(pathlib.Path(self.tmp.name) / "desk"); self.d.root.mkdir(); R.mark_isolated(self.d.root, "test")
        self.ev = pathlib.Path(self.tmp.name) / "evidence"; self.ev.mkdir(); (self.ev / "f6.htm").write_bytes(F6)
        self.patch = mock.patch.object(CX, "_raw", lambda desk, sha, budget=None: F6); self.patch.start(); self.patch_open = mock.patch.object(CX, "_open", lambda desk, sha, budget=None: (F6, "VERIFIED")); self.patch_open.start(); self.addCleanup(self.patch_open.stop)   # R03-17a: check() reads through _open
        self.proj = P.create(self.d, name="K12", question="q")
        for k in ("K05", "K07:unfunded", "K09"):
            p = F.fixture(k); F.save(self.d, p, F.preview(p)["token"], project=self.proj["id"])
        pr = CB.propose(F6, 0, 1, 1)
        prop = {"state": "PROPOSED", "question": {"tid": "ZZ-T1", "version": 1}, "citation": {"fact_id": "fact:ZZ:subb.restricted", "sha256": pr["locator"]["doc_sha256"], "value": "60", "unit": "USD_million", "quote": "Subsidiary B restricted cash"}, "proposal": pr, "dei_mapping": {}}
        self.cc = CX.save(self.d, CX.draft(prop, {"entity": {"name": "Parent A", "consolidation": "CONSOLIDATED"}, "currency": "CAD", "period": {"type": "POINT", "end": "2026-09-30"}}, use_source_mapping=False), project=self.proj["id"])
        self.data = PP.export3(self.d, P.get(self.d, self.proj["id"]))

    def tearDown(self):
        self.patch.stop(); self.tmp.cleanup()

    def test_round_trip_without_and_with_bytes(self):
        e = C["K12"]["expected"]
        v0 = PP.verify3(self.data)
        self.assertEqual(v0["package_schema"], PP.SCHEMA3); self.assertEqual(v0["plans"]["state"], "REPRODUCED"); self.assertEqual(v0["authenticity"].split(":")[0], "UNSIGNED")
        self.assertEqual(v0["associations"]["rows"][0]["recipient_state"], "NOT_CHECKED_HERE"); self.assertEqual(v0["associations"]["rows"][0]["shown_as"], "AUTHOR_ASSERTED")
        k05 = next(r for r in v0["plans"]["rows"] if "ZZ Example Co|equipment" in r["restricted_lots"]); self.assertTrue(k05)                       # restrictions survive the trip
        unf = [r for r in v0["plans"]["rows"] if "AFTER_HORIZON" in r["unresolved"] or r["claim_reasons"]]; self.assertTrue(unf)              # unresolved states survive
        v1 = PP.verify3(self.data, self.ev)
        row = v1["associations"]["rows"][0]; self.assertEqual(row["recipient_state"], "CONFLICT"); self.assertIn("currency", row["conflicts"]); self.assertIn("entity", row["conflicts"])
        self.assertEqual(e["with_exact_fixture_bytes"], "context CONFLICT reproduced")

    def test_k12_label_tamper_with_recomputed_hashes(self):
        def edit(name, o):
            if name == "citations.json":
                for a in o["associations"]:
                    a["author_state"] = "SUPPORTED"
                return o
            if name == "context.json":
                for r in o["requirements"]:
                    r["exported_result"] = "MATCHED"
                return o
        bad = rezip(self.data, edit)
        v0 = PP.verify3(bad); self.assertEqual(v0["integrity"]["state"], "SELF_CONSISTENT"); self.assertEqual(v0["associations"]["rows"][0]["recipient_state"], "NOT_CHECKED_HERE")
        self.assertEqual(v0["associations"]["rows"][0]["author_state"], "SUPPORTED"); self.assertFalse(v0["associations"]["rows"][0]["author_state_trusted"])
        v1 = PP.verify3(bad, self.ev); self.assertEqual(v1["associations"]["rows"][0]["recipient_state"], "CONFLICT"); self.assertFalse(v1["associations"]["rows"][0]["agrees_with_author"])
        self.assertTrue(v1["authenticity"].startswith("UNSIGNED"))

    def test_refusals_before_processing(self):
        def with_member(name, data=b"x"):
            z = zipfile.ZipFile(io.BytesIO(self.data)); bio = io.BytesIO()
            with zipfile.ZipFile(bio, "w") as z2:
                for n in z.namelist():
                    z2.writestr(n, z.read(n))
                z2.writestr(name, data)
            return bio.getvalue()
        for nm in ("../outside.json", "/etc/hostname", "plans.JSON", "run.sh", "C:\\x.json"):
            self.assertEqual(PP.verify3(with_member(nm))["integrity"]["state"], "REFUSED", nm)
        # Unicode-normalized collision: a fullwidth-letter duplicate of a component name
        self.assertEqual(PP.verify3(with_member("ｐlans.json"))["integrity"]["state"], "REFUSED")
        # symlink member
        z = zipfile.ZipFile(io.BytesIO(self.data)); bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as z2:
            for n in z.namelist():
                z2.writestr(n, z.read(n))
            zi = zipfile.ZipInfo("link"); zi.external_attr = (0o120777 << 16); z2.writestr(zi, "/etc/passwd")
        self.assertEqual(PP.verify3(bio.getvalue())["integrity"]["code"], "PACKAGE_INVALID")
        unk = rezip(self.data, lambda n, o: (o["records"].append({"kind": "REVIEW_SESSION", "id": "RS-1", "revision": 1, "name": "x", "body": {}}) or o) if n == "plans.json" else None)
        self.assertEqual(PP.verify3(unk)["integrity"]["code"], "PACKAGE_TYPE")
        auth = rezip(self.data, lambda n, o: (o.update({"approved": True}) or o) if n == "lineage.json" else None)
        self.assertEqual(PP.verify3(auth)["integrity"]["code"], "PACKAGE_AUTHORITY")
        outside = rezip(self.data, lambda n, o: (o.update({"note_path": "/home/someone/secret.htm"}) or o) if n == "lineage.json" else None)
        self.assertEqual(PP.verify3(outside)["integrity"]["code"], "PACKAGE_PATH")

    def test_unknown_required_semantics_and_old_reader(self):
        z = zipfile.ZipFile(io.BytesIO(self.data)); parts = {n: z.read(n) for n in z.namelist()}; m = json.loads(parts["MANIFEST.json"]); m["required_semantics"].append("yuclaw.pik-semantics/1")
        bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as z2:
            z2.writestr("MANIFEST.json", PP._j(m))
            for n, b in parts.items():
                if n != "MANIFEST.json":
                    z2.writestr(n, b)
        r = PP.verify3(bio.getvalue()); self.assertEqual(r["integrity"]["code"], "PACKAGE_SCHEMA_UNSUPPORTED"); self.assertIn("pik", r["integrity"]["reason"])
        r2 = PP.verify2(self.data); self.assertEqual(r2["integrity"]["state"], "REFUSED"); self.assertEqual(r2["integrity"]["code"], "PACKAGE_SCHEMA_UNSUPPORTED")   # the /2 reader refuses /3

    def test_fork_lineage_round_trip(self):
        ck, proj = CK.checkpoint_and_attach(self.d, P.get(self.d, self.proj["id"]), note="k12")
        pv = PF.preview(self.d, ck, name="K12 fork"); res = PF.fork(self.d, ck, name="K12 fork", token=pv["token"])
        data = PP.export3(self.d, P.get(self.d, res["project"])); v = PP.verify3(data)
        self.assertEqual(v["lineage"]["forked_from"]["txn"], res["txn"]); self.assertEqual(v["lineage"]["forked_from"]["fork_state"], "COMPLETE")
        self.assertEqual(len(v["plans"]["rows"]), 3); self.assertEqual(v["plans"]["state"], "REPRODUCED")
        acts = sum(r["actions"] for r in v["plans"]["rows"]); self.assertEqual(acts, sum(len(F.fixture(k)["actions"]) for k in ("K05", "K07:unfunded", "K09")))


if __name__ == "__main__":
    unittest.main()
