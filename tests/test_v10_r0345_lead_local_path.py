"""R03-45 lead (owner sheet item LOCAL-PATH-ON-PAGE; A15.05 privacy): the workbook page told the customer where to put workbooks by printing the
absolute folder, including the operating-system user name (R03-44 yq limit). It now prints the same folder as ~/… when it is under the home
folder (a shell expands ~ in the shown commands); a folder outside home is shown as it is. FICTIONAL practice workspace."""
import pathlib
import tempfile
import unittest
from unittest import mock


class WorkbookPageShowsNoHomePath(unittest.TestCase):
    def test_empty_inbox_message_and_commands_use_tilde(self):
        from v9.delta import desk as K, practice as PR, workbook_view as WV
        with tempfile.TemporaryDirectory() as td:
            home = pathlib.Path(td).resolve() / "home" / "someuser"
            home.mkdir(parents=True)
            o = PR.init(home / "w")
            d = K.Desk(o["desk"])
            with mock.patch.object(pathlib.Path, "home", classmethod(lambda cls: home)):
                for lang in ("en", "fr"):
                    page = WV.v_workbook(d, lang, "ZZNR", {})
                    page = page.decode() if isinstance(page, bytes) else page
                    self.assertNotIn(str(home), page, lang)
                    self.assertNotIn("someuser", page, lang)
                    self.assertIn("~/w", page, lang)

    def test_a_folder_outside_home_is_shown_unchanged(self):
        # R03-48 lead: the R03-45 expectation (absolute path shown outside home) is superseded by order R03-48 s21 ("prevent leaked
        # local pathnames"); the R03-45 assertion is kept here as the earlier behaviour and replaced by the R03-48 one.
        from v9.delta import workbook_view as WV
        with mock.patch.object(pathlib.Path, "home", classmethod(lambda cls: pathlib.Path("/nonexistent-home-r0345"))):
            self.assertEqual(WV.shown_path("/srv/data/inbox"), "WORKSPACE/inbox")          # R03-45 expected "/srv/data/inbox"
        self.assertTrue(WV.shown_path(pathlib.Path.home() / "a" / "b").startswith("~/"))


if __name__ == "__main__":
    unittest.main()
