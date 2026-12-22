"""R03-42 wi: recipient replay of project packages (order §10 A13.01-A13.03). Fictional practice workspaces only.

R0342-WI-08  a carried source revision (B2 record) whose stated child value was edited, with the package rehashed, was still shown REPRODUCED:
             its check was structural only. It now cross-checks every value it states for a child carried in the same package.
R0342-WI-10  /project/received in French showed the English reason for a pinned plan version that is not in the package.
R0342-WI-09  a project member absent from a package that does not declare it excluded (e.g. a partial package whose exclusion list was
             stripped) gave arithmetic NOT_REPRODUCED with no difference listed, so the recipient page named nothing. The missing member is
             now listed (code PROJECT_OBJECT_MISSING) and named on /project/received in EN and FR.
Both tests fail on 3dee21eb and pass after. Unsigned packages: a consistent forgery of every part is NOT detected (documented limit).
"""
import copy
import hashlib
import io
import json
import pathlib
import tempfile
import unittest
import zipfile

from v9.delta import desk as K, paycal as PC, ppackage as PP, practice as PR, research as R, rproject as P, srcrev as SR

ZDT = (2026, 1, 1, 0, 0, 0)


def _files(data):
    z = zipfile.ZipFile(io.BytesIO(data)); return {i.filename: z.read(i.filename) for i in z.infolist()}


def _zip(files):
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for n in ["MANIFEST.json"] + sorted(k for k in files if k != "MANIFEST.json"):
            z.writestr(zipfile.ZipInfo(n, date_time=ZDT), files[n])
    return bio.getvalue()


def _rehash(files, name, obj):
    files = dict(files); files[name] = json.dumps(obj, sort_keys=True).encode(); m = json.loads(files["MANIFEST.json"])
    m["components"][name]["sha256"] = hashlib.sha256(files[name]).hexdigest(); files["MANIFEST.json"] = json.dumps(m, sort_keys=True).encode(); return files


class SourceRevisionRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "a"); d = K.Desk(o["desk"]); f = PR.seed_f15(d, o["root"])
        SR.save(d, SR.preview_document(d, f["documents"]["s0"], f["documents"]["s1"], project=f["project"])); cls.data = PP.export3(d, P.get(d, f["project"]))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def sv_row(self, data):
        v = PP.verify3(data); self.assertEqual(v["integrity"]["state"], "SELF_CONSISTENT")
        return next(r for r in v["drafts16"]["rows"] if r["kind"] == "SOURCE_REVISION")

    def edited(self, fn):
        fz = _files(self.data); d16 = json.loads(fz[PP.DRAFTS16]); sv = next(r for r in d16["records"] if r["kind"] == "SOURCE_REVISION"); fn(sv["body"]["partition"])
        return _zip(_rehash(fz, PP.DRAFTS16, d16))

    def test_as_made_is_reproduced(self):
        self.assertEqual(self.sv_row(self.data)["state"], "REPRODUCED")

    def test_wi08_an_edited_citation_value_is_not_reproduced(self):
        def fn(part):
            x = next(x for x in part if x.get("kind") == "CITATION_CONTEXT" and x["derived"].get("value") == "28"); x["derived"]["value"] = "27"
        row = self.sv_row(self.edited(fn))
        self.assertEqual(row["state"], "NOT_REPRODUCED")                                           # 3dee21eb: REPRODUCED
        self.assertEqual([(x["stated"], x["carried"]) for x in row["disagreements"]], [("27", "28")])

    def test_wi08_an_edited_plan_change_is_not_reproduced(self):
        def fn(part):
            x = next(x for x in part if x.get("kind") == "FUNDING_PLAN" and any(c.get("new") == "28" for c in x.get("changes") or []))
            next(c for c in x["changes"] if c.get("new") == "28")["new"] = "26"
        row = self.sv_row(self.edited(fn)); self.assertEqual(row["state"], "NOT_REPRODUCED")             # 3dee21eb: REPRODUCED
        self.assertTrue(any(x.get("item") == "DUE" and x["stated"] == "26" for x in row["disagreements"]))


class ReceivedRunsPage(unittest.TestCase):
    def test_wi08_disagreement_is_shown_and_wi10_reason_is_french(self):
        from v9.delta import financing_view as FV
        rows = [{"record": "SV-1@1", "kind": "SOURCE_REVISION", "state": "NOT_REPRODUCED", "disagreements": [{"key": "CC-1@1", "child": "CC-3@1", "stated": "27", "carried": "28"}]},
                {"record": "NT-1@1", "kind": "NOTE", "what": "FUNDING_BRIEF", "state": "NOT_REPRODUCIBLE_PLAN_MISSING", "plan": "FP-1@1", "missing": "FP-1@1", "why": "the plan version this record was saved on is not in this package"}]
        en, fr = FV.received_runs_html("en", rows), FV.received_runs_html("fr", rows)
        self.assertIn("the record states 27, the carried child holds 28", en); self.assertIn("l’enregistrement indique 27, l’élément transmis contient 28", fr)   # 3dee21eb: not shown
        self.assertNotIn("is not in this package", fr); self.assertIn("n’est pas dans ce dossier", fr)                                              # 3dee21eb: English in French


class StrippedExclusions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "a"); self.d = d = K.Desk(o["desk"])
        cal = lambda items: {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL wi", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}
        rc = lambda amt, fx=None: dict({"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": "2027-01-10", "label": "receipt"}, **({"currency": "CAD", "fx": {"rate": fx, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": "from_per_to"}} if fx else {}))
        pay = lambda amt: {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": amt, "use": "debt", "date": "2027-01-20", "label": "payment"}
        r = P.create(d, name="wi stripped (fictional)", question="q", cutoff=""); self.ids = {}
        for k, c in (("ORD", cal([rc("100"), pay("100.01")])), ("NONTERM", cal([rc("10", "3"), pay("1")]))):
            sc = PC.save(d, c, project=r["id"], name=k); self.ids[k] = f'{sc["id"]}@{sc["revision"]}'; r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": k})
        part = PP.export3(d, r, exclude=[self.ids["NONTERM"]]); fz = _files(part); m = json.loads(fz["MANIFEST.json"])
        m = {k: v for k, v in m.items() if k not in ("exclusions", "completeness")}; m["required_semantics"] = [s for s in m["required_semantics"] if s != PP.EXCLUSIONS_SEMANTICS]
        self.stripped = _zip(dict(fz, **{"MANIFEST.json": json.dumps(m, sort_keys=True).encode()}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_wi09_the_absent_member_is_named(self):
        v = PP.verify3(self.stripped); a = v["arithmetic"]; sid = self.ids["NONTERM"].split("@")[0]
        self.assertEqual(a["state"], "NOT_REPRODUCED"); self.assertIsNone(v.get("completeness"))
        self.assertEqual([(x["code"], x["key"]) for x in a["differences"]], [("PROJECT_OBJECT_MISSING", f"SCHEDULE {sid}")])   # 3dee21eb: []
        self.assertEqual(a.get("code"), "PROJECT_OBJECT_MISSING")

    def test_wi09_the_received_page_names_it_in_both_languages(self):
        from v9.delta import financing_view as FV
        inbox = self.d.root / "packages/inbox"; inbox.mkdir(parents=True, exist_ok=True); (inbox / "stripped.zip").write_bytes(self.stripped); sid = self.ids["NONTERM"].split("@")[0]
        for lang, words in (("en", "not in this package and is not declared excluded"), ("fr", "n’est pas dans ce dossier et n’est pas déclaré exclu")):
            page = FV.v_received(self.d, lang, {"f": ["stripped.zip"], "lang": [lang]}, "x"); page = page.decode() if isinstance(page, bytes) else page
            self.assertIn(f'data-missing-member="SCHEDULE {sid}"', page); self.assertIn(words, page)                              # 3dee21eb: nothing named
            self.assertNotIn(self.tmp.name, page)


if __name__ == "__main__":
    unittest.main()
