"""R03-44 yz: internal review set 2 (Claude, not independent) IR44-S2-11 — /protection lists project Sources pages only through the page's own
bounded read (protection_view._store -> local_file: no symbolic or hard link, inside the workspace, size limit), never through ResearchStore.
Opening the page writes nothing. Worker check (Claude). FICTIONAL practice workspace. On 2153a40e a project whose journal is a symbolic link to
a file outside the workspace is listed (logs/tests_before_2153a40e_protection.log)."""
import os
import pathlib
import re
import shutil
import tempfile
import unittest
from unittest import mock

from v9.delta import desk as K, practice as PR, protection_view as PV, research as R, rproject as RP


def _sec(html):
    return re.search(r'<section data-protection="source-status">(.*?)</section>', html, re.S).group(1)


def _tree(root):
    return sorted((r, tuple(sorted(ds)), tuple(sorted((f, os.path.getmtime(os.path.join(r, f))) for f in fs))) for r, ds, fs in os.walk(root))


class ProjectListBoundary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(self.tmp.name + "/w"); self.root = pathlib.Path(o["desk"]); self.d = K.Desk(o["desk"])
        RP.create(self.d, name="Outside-journal project (FICTIONAL)", question="q")
        self.j = self.root / "review" / "research.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def page(self, lang):
        return PV.v_protection(self.d, lang, {}).decode("utf-8")

    def test_regular_journal_lists_the_project_and_writes_nothing(self):
        before = _tree(self.root)
        for lang in ("en", "fr"):
            self.assertIn("Outside-journal project (FICTIONAL)", _sec(self.page(lang)))
        self.assertEqual(_tree(self.root), before)

    def test_symlinked_journal_lists_no_project(self):
        out = pathlib.Path(self.tmp.name) / "outside_research.jsonl"; shutil.move(str(self.j), out); os.symlink(out, self.j)
        before = _tree(self.root)
        for lang in ("en", "fr"):
            sec = _sec(self.page(lang))
            self.assertNotIn("Outside-journal project", sec, lang)                       # 2153a40e: listed (read through ResearchStore)
            self.assertIn('data-project-list="UNAVAILABLE"', sec)
            self.assertIn("n’est pas affichée" if lang == "fr" else "is not shown", sec)
            if lang == "fr":
                self.assertNotIn("'", re.sub(r"<[^>]+>", "", sec))
        self.assertEqual(_tree(self.root), before)

    def test_hard_linked_journal_lists_no_project(self):
        other = pathlib.Path(self.tmp.name) / "hard.jsonl"; os.link(self.j, other)
        self.assertNotIn("Outside-journal project", _sec(self.page("en")))

    def test_research_store_is_never_used(self):
        with mock.patch.object(R.ResearchStore, "__init__", side_effect=AssertionError("ResearchStore used")):
            self.assertIn("Outside-journal project (FICTIONAL)", _sec(self.page("en")))


if __name__ == "__main__":
    unittest.main()
