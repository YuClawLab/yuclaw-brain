"""R03-48 lead (LOCAL-PATH-ON-PAGE under order s21 "prevent leaked local pathnames"): the workbook page showed the absolute folder of a
workspace outside the home folder (the lead's page sweep: /tmp/.../practice/desk/workbooks/inbox). It now shows WORKSPACE/desk/...;
under the home folder the ~/ form (R03-45) is unchanged."""
import pathlib
import tempfile
import unittest

from v9.delta import workbook_view as WV


class ShownPath(unittest.TestCase):
    def test_outside_home_has_no_absolute_path(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as t:
            p = pathlib.Path(t) / "practice" / "desk" / "workbooks" / "inbox"; p.mkdir(parents=True)
            s = WV.shown_path(p)
            self.assertEqual(s, "WORKSPACE/desk/workbooks/inbox")
            self.assertNotIn(t, s); self.assertFalse(s.startswith("/"))

    def test_under_home_unchanged(self):
        self.assertEqual(WV.shown_path(pathlib.Path.home() / "x" / "desk"), "~/x/desk")

    def test_no_anchor(self):
        self.assertEqual(WV.shown_path("/srv/data/other"), "WORKSPACE/other")


if __name__ == "__main__":
    unittest.main()
