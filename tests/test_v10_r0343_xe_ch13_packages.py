"""R03-43 xe (order §09 A13.01-A13.03, CH13): an intended partial export versus a component removed together with its manifest entry.

Case package (v9/delta/package.py, yuclaw.case.package/1-/5): every writer since /1 lists EVERY component of its schema in the manifest,
carried (sha256) or {"omitted": true}; thesis_bundle.zip is required. Before (4cfc2a72): a component removed together with its manifest
entry replayed REPRODUCED (R03-42 wk CH13 'MISSED'), and thesis_bundle.zip removed (or declared omitted) crashed with KeyError. Now: a
manifest that does not account for a component, or omits the required bundle, is refused PACKAGE_INCOMPLETE; verify() reports what the
sender declared omitted ('omitted', 'completeness') and says an unsigned manifest cannot show whether an omission was intended.
Project package (ppackage /3): drafts16.json is optional; the writer declares 'yuclaw.project-package-drafts/16' (and the semantics of the
records it carries) only with it. Before: drafts16.json and its manifest entry removed -> SELF_CONSISTENT / REPRODUCED. Now: refused
PACKAGE_COMPONENT_MISSING when a semantic that only drafts16 carries is still declared.
NOT detectable from the package alone (unsigned, by design; owner P1-P3): the entry rewritten as {"omitted": true}, or every trace removed
consistently. ExternalInventory shows that an inventory/digest obtained separately from the sender detects both.
Expected outcomes first: evidence xe/EXPECTED/CASE_PACKAGE_CH13_EXPECTED.json. FICTIONAL practice data. worker check (Claude).
"""
import hashlib
import io
import json
import pathlib
import tempfile
import unittest
import zipfile

from v9.delta import desk as K, package as PK, package_sources as PKS, ppackage as PP, practice as PR, rproject as P, srcrev as SR
from v9.delta.contracts import DeltaRefusal

ZDT = (2026, 1, 1, 0, 0, 0)


def _parts(b):
    z = zipfile.ZipFile(io.BytesIO(b)); return {n: z.read(n) for n in z.namelist()}


def _zip(parts):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, b in parts.items():
            z.writestr(zipfile.ZipInfo(n, date_time=ZDT), b)
    return buf.getvalue()


def _edit(data, drop=(), fn=lambda m: None):
    p = {k: v for k, v in _parts(data).items() if k not in drop}; m = json.loads(p["MANIFEST.json"]); fn(m); p["MANIFEST.json"] = json.dumps(m).encode(); return _zip(p)


def _code(fn, *a):
    try:
        fn(*a)
    except DeltaRefusal as exc:
        return exc.code
    return None


class CasePackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "c"); cls.d = K.Desk(o["desk"])
        cls.data = PK.from_desk(cls.d, "ZZNR-T1"); cls.man = json.loads(_parts(cls.data)["MANIFEST.json"])
        cls.victim = "controls.json"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_as_made_reports_declared_omissions(self):
        v = PK.verify(self.data); om = sorted(k for k, x in self.man["components"].items() if x.get("omitted"))
        self.assertEqual(v["result"], "REPRODUCED"); self.assertEqual(v["omitted"], om)
        self.assertEqual(v["completeness"]["state"], "SENDER_DECLARED_OMISSIONS" if om else "ALL_COMPONENTS_CARRIED"); self.assertIn("cannot show whether it was intended", v["completeness"]["rule"])

    def test_intended_partial_by_the_writer(self):
        p = _parts(self.data); spec = json.loads(zipfile.ZipFile(io.BytesIO(p["thesis_bundle.zip"])).read("spec.json"))
        objs = {k: {kk: vv for kk, vv in json.loads(v).items() if kk != "schema"} for k, v in p.items() if k not in ("MANIFEST.json", "thesis_bundle.zip", self.victim)}
        objs["thesis_bundle.zip"] = p["thesis_bundle.zip"]
        part = PK.build(objs, entity=self.man["entity"], thesis_id=self.man["thesis_id"], thesis_version=self.man["thesis_version"], spec_schema=spec["schema"])
        v = PK.verify(part); self.assertEqual(v["result"], "REPRODUCED"); self.assertIn(self.victim, v["omitted"])

    def test_ch13_component_and_entry_removed_is_refused(self):
        bad = _edit(self.data, drop=[self.victim], fn=lambda m: m["components"].pop(self.victim))
        self.assertEqual(_code(PK.verify, bad), "PACKAGE_INCOMPLETE")                                   # 4cfc2a72: REPRODUCED
        self.assertEqual(PK.compatibility_check(bad)["verdict"], "REFUSED")

    def test_bundle_removed_or_declared_omitted_is_a_typed_refusal(self):
        for fn in (lambda m: m["components"].pop("thesis_bundle.zip"), lambda m: m["components"]["thesis_bundle.zip"].update(omitted=True, sha256=None)):
            self.assertEqual(_code(PK.verify, _edit(self.data, drop=["thesis_bundle.zip"], fn=fn)), "PACKAGE_INCOMPLETE")   # 4cfc2a72: KeyError

    def test_existing_refusals_kept(self):
        self.assertEqual(_code(PK.verify, _zip({k: v for k, v in _parts(self.data).items() if k != self.victim})), "PACKAGE_INCOMPLETE")
        self.assertEqual(_code(PK.verify, _edit(self.data, fn=lambda m: m.update(schema="yuclaw.case.package/6", reader_min="yuclaw.case.package/6"))), "UNSUPPORTED_PACKAGE_VERSION")
        self.assertEqual(_code(PK.verify, self.data[: len(self.data) // 2]), "PACKAGE_UNREADABLE")

    def test_rewritten_as_omitted_is_not_detectable_from_the_package_alone(self):
        forged = _edit(self.data, drop=[self.victim], fn=lambda m: m["components"].__setitem__(self.victim, {"schema": m["components"][self.victim]["schema"], "omitted": True}))
        v = PK.verify(forged); self.assertEqual(v["result"], "REPRODUCED"); self.assertIn(self.victim, v["omitted"])   # documented limit: unsigned
        self.assertTrue(v["authenticity"].startswith("UNSIGNED"))

    def test_sources_check_does_not_call_an_omission_a_format_without_requirements(self):
        p = _parts(self.data)
        if "evidence.json" not in p:
            self.skipTest("this fixture carries no evidence requirements")
        spec = json.loads(zipfile.ZipFile(io.BytesIO(p["thesis_bundle.zip"])).read("spec.json"))
        objs = {k: {kk: vv for kk, vv in json.loads(v).items() if kk != "schema"} for k, v in p.items() if k not in ("MANIFEST.json", "thesis_bundle.zip", "evidence.json")}
        objs["thesis_bundle.zip"] = p["thesis_bundle.zip"]
        part = PK.build(objs, entity=self.man["entity"], thesis_id=self.man["thesis_id"], thesis_version=self.man["thesis_version"], spec_schema=spec["schema"])
        r = PKS.check(part)["source_availability"]
        self.assertEqual(r["state"], "EVIDENCE_REQUIREMENTS_OMITTED_BY_SENDER")                         # 4cfc2a72: NO_EVIDENCE_REQUIREMENTS_IN_THIS_PACKAGE ('the format carries none')


class ExternalInventory(unittest.TestCase):
    """What an unsigned package cannot establish alone, an inventory or digest obtained separately from the sender can (recipient-side check)."""

    def test_external_inventory_and_digest_detect_what_the_package_cannot(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "c"); d = K.Desk(o["desk"]); data = PK.from_desk(d, "ZZNR-T1")
            m = json.loads(_parts(data)["MANIFEST.json"]); inventory = {k: x["sha256"] for k, x in m["components"].items() if not x.get("omitted")}; trusted = hashlib.sha256(data).hexdigest()
            forged = _edit(data, drop=["controls.json"], fn=lambda mm: mm["components"].__setitem__("controls.json", {"schema": mm["components"]["controls.json"]["schema"], "omitted": True}))
            self.assertEqual(PK.verify(forged)["result"], "REPRODUCED")                               # the package alone: self-consistent
            got = {k: x["sha256"] for k, x in json.loads(_parts(forged)["MANIFEST.json"])["components"].items() if not x.get("omitted")}
            self.assertEqual(sorted(set(inventory) - set(got)), ["controls.json"])                    # the separate inventory names the missing component
            self.assertNotEqual(hashlib.sha256(forged).hexdigest(), trusted); self.assertEqual(hashlib.sha256(data).hexdigest(), trusted)


class ProjectPackageDrafts16(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "a"); d = K.Desk(o["desk"]); f = PR.seed_f15(d, o["root"])
        SR.save(d, SR.preview_document(d, f["documents"]["s0"], f["documents"]["s1"], project=f["project"])); cls.data = PP.export3(d, P.get(d, f["project"]))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_as_made(self):
        v = PP.verify3(self.data); self.assertEqual(v["integrity"]["state"], "SELF_CONSISTENT"); self.assertNotEqual(v["drafts16"].get("state"), "NONE")

    def test_drafts16_and_its_entry_removed_is_refused(self):
        for drop_sem in (False, True):
            def fn(m, drop_sem=drop_sem):
                m["components"].pop(PP.DRAFTS16)
                if drop_sem:
                    m["required_semantics"] = [s for s in m["required_semantics"] if s != "yuclaw.project-package-drafts/16"]
            v = PP.verify3(_edit(self.data, drop=[PP.DRAFTS16], fn=fn))
            self.assertEqual((v["integrity"]["state"], v["integrity"].get("code")), ("REFUSED", "PACKAGE_COMPONENT_MISSING"))   # 4cfc2a72: SELF_CONSISTENT / REPRODUCED
            self.assertEqual(v["arithmetic"]["state"], "NOT_RUN")


if __name__ == "__main__":
    unittest.main()
