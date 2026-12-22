"""R03-43 xf3 (IR43-S3-03): with evidence_roots configured (desk/changes/watch_config.json), the binding preview, its simulation and the
apply step read the same evidence roots (the importer's), so the preview's sentence "These are the bytes and the time the apply step records"
is true; apply refuses (BINDING_PREVIEW_STALE, nothing written) when the bytes it would record are not the previewed bytes.

Expected outcomes were written first (evidence_r0343_*/xf3/EXPECTED_XF3.json). FICTIONAL practice workspace (ZZNR); no network. Worker check
(Claude). Fails on 36ad8d6f: the preview named the default folder's revision (and predicted SOURCE_PENDING) while apply recorded the
configured folder's first delivery (matches_preview False)."""
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import binding_view as BV, bindings as B, desk as K, practice as PR, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

URL = "https://fictional.invalid/zznr/q3.htm"
PROP = {"entity": "ZZNR", "source_url": URL, "document_class": "FICTIONAL quarterly report", "metric": "FICTIONAL mapping of a reported figure", "unit": "CAD millions", "scale": "1",
        "currency": "CAD", "observation": "2026-09-30", "measure": "DURATION", "available_at": "2026-11-05T12:00:00Z", "target_thesis": "ZZNR-T1", "target_path": "obligations.0.schedule.2027",
        "case_as_of": "2026-12-31", "pattern": r"Cash flows from operating activities\s+(\d+)"}


class BindingRoots(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf3_bind_")); self.addCleanup(shutil.rmtree, self.tmp, True)
        o = PR.init(self.tmp / "w"); root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"]); src = root / PR.SRC
        fetch = json.loads((src / "FETCH.json").read_text()); q3 = next(x for x in fetch["documents"] if x["name"] == "zznr_q3.htm")
        self.alt = root / "alt_sources" / "first_delivery"; self.alt.mkdir(parents=True); shutil.copy(src / "zznr_q3.htm", self.alt / "zznr_q3.htm")
        (self.alt / "FETCH.json").write_text(json.dumps({"documents": [q3]}, indent=1))
        self.first = hashlib.sha256((src / "zznr_q3.htm").read_bytes()).hexdigest()
        (pathlib.Path(o["desk"]) / "changes").mkdir(exist_ok=True)
        (pathlib.Path(o["desk"]) / "changes/watch_config.json").write_text(json.dumps({"evidence_roots": ["../alt_sources"]}))
        self.p = BV._proposal(dict(PROP))

    def test_reviewer_case_preview_and_apply_read_the_same_bytes(self):
        pv = B.dry_run(self.d, self.p)
        self.assertEqual(pv["status"], "PREDICTED"); self.assertEqual(pv["snapshot"]["sha256"], self.first)         # the configured folder's bytes
        for lang in ("en", "fr"):
            self.assertIn(f'data-preview-sha256="{self.first}"', BV._previewed_bytes(pv, lang))
        v0 = TV.store_for(self.d).get("ZZNR-T1")["version"]
        res = B.apply_isolated(self.d, self.p, pv["preview_digest"])
        self.assertTrue(res["matches_preview"]); self.assertEqual(res["outcome"], pv["predicted"])
        cur = TV.store_for(self.d).get("ZZNR-T1"); case = TV.store_for(self.d).case(cur["spec"]["case"]["digest"])
        if cur["version"] != v0:                                                                    # whatever was recorded is the previewed document
            self.assertIn(self.first, [s_.get("sha256") for s_ in case.get("sources") or []])
            self.assertTrue(all(s_.get("sha256") == self.first for s_ in case.get("sources") or [] if s_.get("url") == URL or s_.get("source_url") == URL))

    def test_apply_refuses_when_the_bytes_would_differ(self):
        pv = B.dry_run(self.d, self.p); v0 = TV.store_for(self.d).get("ZZNR-T1")["version"]
        (self.alt / "zznr_q3.htm").write_bytes((self.alt / "zznr_q3.htm").read_bytes().replace(b"operating activities", b"operating  activities"))   # other bytes now
        with self.assertRaises(DeltaRefusal) as cm:
            B.apply_isolated(self.d, self.p, pv["preview_digest"])
        self.assertEqual(cm.exception.code, "BINDING_PREVIEW_STALE")
        self.assertEqual(TV.store_for(self.d).get("ZZNR-T1")["version"], v0)
        self.assertFalse((pathlib.Path(self.d.root) / "changes" / "source_rules.json").exists() and URL in (pathlib.Path(self.d.root) / "changes" / "source_rules.json").read_text())

    def test_without_configured_roots_unchanged(self):
        (pathlib.Path(self.d.root) / "changes/watch_config.json").unlink()
        pv = B.dry_run(self.d, self.p); self.assertEqual(pv["status"], "PREDICTED")
        self.assertEqual(B._roots(self.d)[-1], str((pathlib.Path(self.d.root).parent / "v10" / "sources").resolve()))


if __name__ == "__main__":
    unittest.main()
