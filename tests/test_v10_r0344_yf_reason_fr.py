"""R03-44 yf — the importer's predicted reason is shown in French on French pages (binding preview and delivered-evidence table). Worker check
(Claude). FICTIONAL practice fixture (shared with test_v10_r0344_yf_alturl). Expected: evidence yf/EXPECTED/EXPECTED_REASON_FR.md.
cb0937ea: the binding page printed every predicted reason in English on the French page; the inbox table had no French for the recovery
reason; the R03-44 mirror reasons are new."""
import pathlib
import sys
import unittest

from v9.delta import binding_view as BV, bindings as B, inbox_view as IV

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0344_yf_alturl as AU  # noqa: E402


class FrenchReasons(AU._Base):
    def test_mirror_reason_in_french_keeps_identifiers(self):
        self.deliver("rev", AU.URL); r = B.dry_run(self.d, AU.proposal(AU.URL))
        fr = BV._dry_html(self.d, r, "fr", None, {}); self.assertIn("ébauche calculée à partir de la copie trouvée", fr)            # cb0937ea: English on the French page
        B.apply_isolated(self.d, AU.proposal(AU.URL), r["preview_digest"]); self.deliver("mirror", AU.MIRROR, retrieved="2026-11-23T01:00:00Z")
        pm = B.dry_run(self.d, AU.proposal(AU.MIRROR)); reason = pm["predicted"]["reason"]
        en = BV._dry_html(self.d, pm, "en", None, {}); self.assertIn(reason.split(":")[0], en)
        fr = BV._dry_html(self.d, pm, "fr", None, {})
        self.assertNotIn("the same bytes", fr); self.assertNotIn("another address", fr)
        self.assertIn("mêmes octets", fr); self.assertIn(AU.URL, fr); self.assertIn("version 2" if "version 2" in fr else "v2", fr)

    def test_inbox_table_reasons(self):
        rt = IV.reason_text
        s = "the same bytes (0123456789ab…) are already in the current case v3, recorded from https://x.invalid/a: another address for the same document creates no new version; nothing recomputed"
        self.assertEqual(rt(s, "en"), s)
        f = rt(s, "fr"); self.assertIn("0123456789ab…", f); self.assertIn("v3", f); self.assertIn("https://x.invalid/a", f); self.assertNotIn("same bytes", f)
        f = rt("these bytes from this address are already in the current case v4 of every bound thesis; nothing recomputed, no new version", "fr"); self.assertIn("v4", f); self.assertNotIn("bytes", f)
        f = rt("an earlier interrupted import of this snapshot produced this case version; completed once", "fr"); self.assertIn("interrompue", f)
        self.assertEqual(rt("an unknown English reason", "fr"), "an unknown English reason")                                      # never invented


if __name__ == "__main__":
    unittest.main()
