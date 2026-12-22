"""R03-44 lead: IR43-S6-06 — a named pipe two levels below a linked history folder (theses/cases/<x>.json under a linked theses/) is listed
under not_opened, as it is in a plain folder. Found with stat only; never opened. FICTIONAL folders."""
import os
import pathlib
import tempfile
import unittest

from v9.delta import rollback as RB


@unittest.skipUnless(hasattr(os, "mkfifo"), "named pipes")
class LinkedFolderPipe(unittest.TestCase):
    def test_pipe_below_a_linked_history_folder_is_listed(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td) / "desk"; other = pathlib.Path(td) / "elsewhere" / "theses"
            (other / "cases").mkdir(parents=True); root.mkdir()
            os.symlink(other, root / "theses", target_is_directory=True)
            os.mkfifo(other / "cases" / "x.json")
            self.assertIn("theses/cases/x.json", RB._not_regular(root))

    def test_plain_folder_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td) / "desk"; (root / "theses" / "cases").mkdir(parents=True)
            os.mkfifo(root / "theses" / "cases" / "x.json")
            self.assertEqual(RB._not_regular(root), ["theses/cases/x.json"])


if __name__ == "__main__":
    unittest.main()
