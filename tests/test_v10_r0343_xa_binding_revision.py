"""R03-43 xa (order §07 binding case, zznr_q3 / zznr_q3_rev at one address). Worker check (Claude), not independent. FICTIONAL practice data.
1. A revision delivered at the same address without its own time inherited the time typed in the proposal for the EARLIER document: the
   preview said 'available 2026-11-05T12:00:00Z' and the saved case recorded the revision as available before its own recorded publication
   (2026-11-20T12:00:00Z). The availability is now never earlier than the bytes' recorded publication (watch_adapter.snapshot_available_at).
2. The preview token bound the proposal and the predicted outcome only: when the revision arrived with the SAME value, the old token applied
   the revision's bytes although the preview had shown the earlier document. The token now binds the previewed bytes and availability."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import bindings as B, desk as K, practice as PR, thesis as T

URL = "https://fictional.invalid/zznr/q3.htm"


def proposal(pattern=r"Cash flows from operating activities\s+(\d+)"):
    return {"schema": B.SCHEMA, "entity": "ZZNR", "source_url": URL, "document_class": "FICTIONAL quarterly report", "metric": "FICTIONAL mapping of a reported figure", "unit": "CAD millions", "scale": "1",
            "currency": "CAD", "observation": "2026-09-30", "measure": "DURATION", "available_at": "2026-11-05T12:00:00Z", "target_thesis": "ZZNR-T1",
            "target_path": "obligations.0.schedule.2027", "case_as_of": "2026-12-31", "pattern": pattern}


class SameAddressRevision(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name)
        o = PR.init(t / "w"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"]); self.q3, self.q3r = o["documents"]["zznr_q3.htm"], o["documents"]["zznr_q3_rev.htm"]
        src = self.root / PR.SRC; f = json.loads((src / "FETCH.json").read_text()); self.rev = next(x for x in f["documents"] if x["name"] == "zznr_q3_rev.htm")
        f["documents"] = [x for x in f["documents"] if x["name"] != "zznr_q3_rev.htm"]; (src / "FETCH.json").write_text(json.dumps(f))
        self.hold = t / "held"; self.hold.mkdir(); shutil.move(str(src / "zznr_q3_rev.htm"), self.hold / "zznr_q3_rev.htm")

    def tearDown(self):
        self.tmp.cleanup()

    def deliver(self):                                                   # the revision arrives as a later delivery log without its own time
        d = self.root / "v10/sources/later"; d.mkdir(parents=True); shutil.copy(self.hold / "zznr_q3_rev.htm", d / "zznr_q3_rev.htm")
        (d / "FETCH.json").write_text(json.dumps({"documents": [dict(self.rev)]}))

    def chron(self, r):
        return next(c for c in r["checks"] if c["check"] == "chronology")["available_at"]

    def test_revision_never_available_before_its_own_publication(self):
        r1 = B.dry_run(self.d, proposal()); self.assertEqual((r1["snapshot"]["sha256"], self.chron(r1)), (self.q3, "2026-11-05T12:00:00Z"))
        self.deliver(); r2 = B.dry_run(self.d, proposal())
        self.assertEqual(r2["snapshot"]["sha256"], self.q3r); self.assertEqual(self.chron(r2), "2026-11-20T12:00:00Z")          # 4cfc2a72: 2026-11-05T12:00:00Z
        a = B.apply_isolated(self.d, proposal(), r2["preview_digest"]); self.assertTrue(a["matches_preview"]); self.assertEqual(a["changed_theses"], ["ZZNR-T1"])
        st = T.ThesisStore(self.d.root / "theses"); case = st.case(st.get("ZZNR-T1")["spec"]["case"]["digest"])
        src = next(s for s in case["sources"] if s.get("sha256") == self.q3r)
        self.assertEqual(src["available_at"], "2026-11-20T12:00:00Z"); self.assertEqual(src.get("supersedes_sha256"), [self.q3])

    def test_same_value_other_bytes_makes_the_preview_stale(self):
        p = proposal(r"Cash and cash equivalents\s+(\d+)"); r1 = B.dry_run(self.d, p)
        st = T.ThesisStore(self.d.root / "theses"); v0 = st.get("ZZNR-T1")["version"]
        self.deliver(); r2 = B.dry_run(self.d, p)
        self.assertEqual(r1["predicted"], r2["predicted"])                                                   # the same value in both documents
        self.assertNotEqual(r1["preview_digest"], r2["preview_digest"])                                      # 4cfc2a72: equal
        with self.assertRaises(Exception) as cm:
            B.apply_isolated(self.d, p, r1["preview_digest"])
        self.assertEqual(getattr(cm.exception, "code", None), "BINDING_PREVIEW_STALE"); self.assertEqual(st.get("ZZNR-T1")["version"], v0)


if __name__ == "__main__":
    unittest.main()
