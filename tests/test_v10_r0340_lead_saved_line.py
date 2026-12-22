"""R03-40 lead — journey finding: a stored-data refusal page built by a view that caught the refusal itself (HISTORY_MISSING on /projects and
the project create POST) had no measured 'Was anything saved?' line, unlike the pages answered by web._guarded (R03-39 W02 contract: what
failed, saved?, next action; saved? measured, never a bare claim). FICTIONAL practice data in temp dirs only (author check, not Codex).
Before (a6c292be): no data-saved element on these pages."""
import html
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0340_wa_restart import Base, tree  # noqa: E402
from v9.delta.web import READ  # noqa: E402


class SavedLine(Base):
    def test_get_history_missing_en_fr(self):
        self.lose_research(); self.server()
        for lang in ("en", "fr"):
            s, h = self.go(f"/projects?lang={lang}")
            self.assertEqual(s, 404); self.assertIn('data-refusal="HISTORY_MISSING"', h)
            self.assertEqual(h.count("data-saved"), 1, h[:3000])
            self.assertIn(html.escape(READ["saved"][lang]), h); self.assertIn(html.escape(READ["get"][lang]), h)
            i = h.index("data-saved"); self.assertGreater(i, h.index('data-refusal="HISTORY_MISSING"'))   # after the refusal element
            self.assertIn('data-next-action="HISTORY_MISSING"', h); self.assertIn('data-restart-link="1"', h)

    def test_post_measured_nothing_saved(self):
        self.lose_research(); self.server(); before = tree(self.ws)
        s, h = self.go("/projects/create?lang=en", {"lang": "en", "name": "x", "question": "q"})
        self.assertGreaterEqual(s, 400); self.assertIn('data-refusal="HISTORY_MISSING"', h)
        self.assertIn("data-saved", h); self.assertIn("the workspace files are as they were before this request", h)
        self.assertEqual(tree(self.ws), before)

    def test_ordinary_refusal_unchanged(self):
        self.server()
        s, h = self.go("/project?pid=PJ-404&lang=en")
        self.assertNotIn("data-saved", h)   # a record that is not there is not a stored-data failure page


if __name__ == "__main__":
    unittest.main()
