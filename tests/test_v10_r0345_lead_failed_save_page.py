"""R03-45 lead (R0345-ZC-05, found by worker zc): when saving a confirmation fails unexpectedly (here: the disk is full), the plain
failure page did not say whether anything was saved. It now says so from a before/after comparison of the workspace (never a bare
claim), in the page's language, still without any private detail. FICTIONAL practice workspace (zc authority fixture)."""
import contextlib
import io
import unittest
from unittest import mock

try:
    from tests.test_v10_r0345_zc_authority import Base, MARK, item
except ImportError:                                                                # installed-run layout
    from test_v10_r0345_zc_authority import Base, MARK, item


class FailedSaveSaysNothingWasSaved(Base):
    def test_disk_full_page_says_nothing_was_saved_en_fr(self):
        from v9.delta import content_review as CR, jsonl_tail as JT
        for lang, want in (("en", "Nothing was saved"), ("fr", "Rien n’a été enregistré")):
            r = CR.save(self.d, item(f"FULL{lang.upper()}"), project=self.pid); op, _ = self.preview(r["id"], lang=lang)
            with mock.patch.object(JT, "seal", side_effect=OSError(28, f"No space left on device: {self.ws}/{MARK}")), contextlib.redirect_stderr(io.StringIO()):
                st, h, _ = self.post("/project/content/confirm", {"op": op}, lang=lang)
            self.assertGreaterEqual(st, 500, lang)
            self.assertIn("data-saved", h, lang); self.assertIn(want, h, lang)
            self.assertNotIn(MARK, h); self.assertNotIn(str(self.ws), h); self.assertEqual(self.decisions(), 0)


if __name__ == "__main__":
    unittest.main()
