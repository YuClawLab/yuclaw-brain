"""R03-44 yf (order §13/§14, XA-INT-TR-R). Worker check (Claude), not independent. FICTIONAL practice data only.
Forward navigation (question -> evidence -> /source) existed; the /source page named no research citing the document and a saved
citation association listed only funding-plan dependents. Now /source lists the saved question versions and associations citing these
exact bytes (linked; matched by sha256 only), and an association lists the versions of its question citing the same line, saying whether
each cites the pinned bytes or another version of the document. Read-only; nothing stored changes."""
import json
import pathlib
import re
import shutil
import tempfile
import unittest

from v9.delta import bindings as B, desk as K, practice as PR, source_view as SV

URL = "https://fictional.invalid/zznr/q3.htm"


def _page(d, sha, lang):
    raw = SV.v_source(d, lang, {"url": [URL], "sha": [sha], "lang": [lang]})
    return raw.decode("utf-8") if isinstance(raw, bytes) else raw


def _listed(raw):
    return list(zip(re.findall(r'data-cited-by-question="([^"]*)"', raw), [int(v) for v in re.findall(r'data-cited-by-version="(\d+)"', raw)]))


class ReverseFromSource(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name)
        o = PR.init(t / "w"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"]); self.q3, self.q3r = o["documents"]["zznr_q3.htm"], o["documents"]["zznr_q3_rev.htm"]
        src = self.root / PR.SRC; f = json.loads((src / "FETCH.json").read_text()); self.rev = next(x for x in f["documents"] if x["name"] == "zznr_q3_rev.htm")
        f["documents"] = [x for x in f["documents"] if x["name"] != "zznr_q3_rev.htm"]; (src / "FETCH.json").write_text(json.dumps(f))
        self.hold = t / "held"; self.hold.mkdir(); shutil.move(str(src / "zznr_q3_rev.htm"), self.hold / "zznr_q3_rev.htm")

    def tearDown(self):
        self.tmp.cleanup()

    def test_source_page_leads_back_to_citing_question_versions(self):
        for lang in ("en", "fr"):
            raw = _page(self.d, self.q3, lang)
            self.assertEqual(_listed(raw), [("ZZNR-T1", 1)])                                          # cb0937ea: no such section
            self.assertIn("/thesis?company=ZZNR&amp;tid=ZZNR-T1&amp;v=1", raw)
        d = self.root / "v10/sources/later"; d.mkdir(parents=True); shutil.copy(self.hold / "zznr_q3_rev.htm", d / "zznr_q3_rev.htm")
        (d / "FETCH.json").write_text(json.dumps({"documents": [dict(self.rev)]}))
        raw = _page(self.d, self.q3r, "en"); self.assertEqual(_listed(raw), []); self.assertIn('data-cited-by="0"', raw)
        p = {"schema": B.SCHEMA, "entity": "ZZNR", "source_url": URL, "document_class": "FICTIONAL quarterly report", "metric": "FICTIONAL mapping", "unit": "CAD millions", "scale": "1", "currency": "CAD",
             "observation": "2026-09-30", "measure": "DURATION", "available_at": "2026-11-05T12:00:00Z", "target_thesis": "ZZNR-T1", "target_path": "obligations.0.schedule.2027", "case_as_of": "2026-12-31",
             "pattern": r"Cash flows from operating activities\s+(\d+)"}
        r = B.dry_run(self.d, p); B.apply_isolated(self.d, p, r["preview_digest"])
        self.assertEqual(_listed(_page(self.d, self.q3r, "fr")), [("ZZNR-T1", 2)])
        self.assertEqual(_listed(_page(self.d, self.q3, "en")), [("ZZNR-T1", 2), ("ZZNR-T1", 1)])

    def test_association_lists_question_versions_and_their_document(self):
        from v9.delta import citedby as CBY                                                         # new in R03-44 (imported here so the test above fails on cb0937ea by behaviour)
        rec = {"id": "CC-X", "revision": 1, "body": {"question": {"tid": "ZZNR-T1", "version": 1}, "citation": {"fact_id": "fact:ZZNR:fixture", "sha256": self.q3}}}
        self.assertEqual(CBY.question_versions_for_context(self.d, rec), [])                        # the practice case carries no fact ids
        # a fact id recorded on the citation (fictional) makes the line traceable both ways
        from v9.delta import thesis as T
        st = T.ThesisStore(self.d.root / "theses"); cur = st.get("ZZNR-T1"); case = st.case(cur["spec"]["case"]["digest"])
        case["obligations"][0]["evidence"][0]["fact_id"] = "fact:ZZNR:fixture"; case.pop("case_digest", None)
        from v9.delta import changes as C
        C.intake(self.d.root, "ZZNR-T1", dict(case, version=2), note="FICTIONAL: fact id recorded")
        case3 = json.loads(json.dumps(case)); case3["obligations"][0]["evidence"][0]["sha256"] = self.q3r; C.intake(self.d.root, "ZZNR-T1", dict(case3, version=3), note="FICTIONAL: revised bytes cited")
        got = {(x["version"], x["state"], x["recorded_for"]) for x in CBY.question_versions_for_context(self.d, rec)}
        self.assertEqual(got, {(2, "CITES_PINNED_DOCUMENT", False), (3, "CITES_OTHER_DOCUMENT", False)})


if __name__ == "__main__":
    unittest.main()
