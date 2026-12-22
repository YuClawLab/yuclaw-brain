"""R03-43 xf1 — IR43-S1-07: a revision delivered at the same address that the workspace source index does not (yet) record must not take
the availability typed for the EARLIER document. Practice workspace (FICTIONAL), same steps as test_v10_r0343_xa_binding_revision plus: the
revision's bytes are removed from the source index before delivery (lead/review/set1/probe_06). efa46508: the dry run's chronology said
available 2026-11-05T12:00:00Z (the earlier document's time) for bytes first seen 2026-11-21. Now: not recorded (None), stated in EN and FR;
the importer leaves it NEEDS_INTERPRETATION. Worker check (Claude), not independent."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import binding_view as BV, bindings as B, desk as K, practice as PR, srcindex as SI, watch_adapter as WA

URL = "https://fictional.invalid/zznr/q3.htm"


def proposal():
    return {"schema": B.SCHEMA, "entity": "ZZNR", "source_url": URL, "document_class": "FICTIONAL quarterly report", "metric": "FICTIONAL mapping of a reported figure", "unit": "CAD millions", "scale": "1",
            "currency": "CAD", "observation": "2026-09-30", "measure": "DURATION", "available_at": "2026-11-05T12:00:00Z", "target_thesis": "ZZNR-T1",
            "target_path": "obligations.0.schedule.2027", "case_as_of": "2026-12-31", "pattern": r"Cash flows from operating activities\s+(\d+)"}


class UnindexedSameAddressRevision(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name)
        o = PR.init(t / "w"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"]); self.q3, self.q3r = o["documents"]["zznr_q3.htm"], o["documents"]["zznr_q3_rev.htm"]
        src = self.root / PR.SRC; f = json.loads((src / "FETCH.json").read_text()); self.rev = next(x for x in f["documents"] if x["name"] == "zznr_q3_rev.htm")
        f["documents"] = [x for x in f["documents"] if x["name"] != "zznr_q3_rev.htm"]; (src / "FETCH.json").write_text(json.dumps(f))
        self.hold = t / "held"; self.hold.mkdir(); shutil.move(str(src / "zznr_q3_rev.htm"), self.hold / "zznr_q3_rev.htm")
        ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text())
        (idx.get("documents") or {}).pop(self.q3r, None); ip.write_text(json.dumps(idx))                    # the revision is not in the source index

    def tearDown(self):
        self.tmp.cleanup()

    def deliver(self, **times):
        d = self.root / "v10/sources/later"; d.mkdir(parents=True); shutil.copy(self.hold / "zznr_q3_rev.htm", d / "zznr_q3_rev.htm")
        (d / "FETCH.json").write_text(json.dumps({"documents": [dict(self.rev, **times)]}))

    def chron(self, r):
        return next(c for c in r["checks"] if c["check"] == "chronology")

    def test_first_document_keeps_the_typed_time(self):
        r1 = B.dry_run(self.d, proposal())
        self.assertEqual((r1["snapshot"]["sha256"], self.chron(r1)["available_at"]), (self.q3, "2026-11-05T12:00:00Z"))

    def test_unindexed_revision_has_no_inherited_time(self):
        self.deliver(); r2 = B.dry_run(self.d, proposal()); c = self.chron(r2)
        self.assertEqual(r2["snapshot"]["sha256"], self.q3r)
        self.assertIsNone(c["available_at"])                                                                 # efa46508: 2026-11-05T12:00:00Z
        self.assertEqual((c["relation"], c["after_cutoff"], c["earlier_versions"]), ("AVAILABILITY_NOT_RECORDED", None, [self.q3]))
        self.assertEqual((r2["predicted"]["state"], r2["predicted"]["drafts"]), ("NEEDS_INTERPRETATION", []))                     # efa46508: COMPUTED_DRAFT
        en = BV._chronology_note(r2, "en"); fr = BV._chronology_note(r2, "fr")
        self.assertIn('data-chronology="AVAILABILITY_NOT_RECORDED"', en); self.assertIn("is not attributed to a revision", en); self.assertNotIn("2026-11-05", en)
        self.assertIn("n’est pas attribuée à une révision", fr); self.assertNotIn("&#x27;", fr); self.assertIn(" :", fr)

    def test_revision_with_its_own_delivery_time_uses_it(self):
        self.deliver(available_at="2026-11-20T12:00:00Z"); r2 = B.dry_run(self.d, proposal())
        self.assertEqual(self.chron(r2)["available_at"], "2026-11-20T12:00:00Z")

    def test_library_rule(self):
        snap = {"sha256": "b" * 64, "available_at": None, "retrieved_at": "2026-11-21T01:00:00Z"}
        self.assertEqual(WA.snapshot_available_at(self.d.root, snap, "2026-11-05T12:00:00Z"), "2026-11-05T12:00:00Z")          # only version known: unchanged
        self.assertIsNone(WA.snapshot_available_at(self.d.root, snap, "2026-11-05T12:00:00Z", earlier=["a" * 64]))              # efa46508: no such rule


if __name__ == "__main__":
    unittest.main()
