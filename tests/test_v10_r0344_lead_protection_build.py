"""R03-44 lead: internal review set 1 IR44-S1-05 — the build check compares every hashed package file, not only v9/delta. FICTIONAL package."""
import base64
import hashlib
import pathlib
import tempfile
import unittest

from v9.delta import protection_answers as PA


def _h(p):
    return base64.urlsafe_b64encode(hashlib.sha256(p.read_bytes()).digest()).rstrip(b"=").decode()


class _Hash:
    def __init__(self, v):
        self.mode, self.value = "sha256", v


class _F:
    def __init__(self, rel, v):
        self.rel, self.hash = rel, _Hash(v)

    def __str__(self):
        return self.rel


class BuildCheckScope(unittest.TestCase):
    def test_a_changed_engine_dependency_outside_v9_delta_is_modified(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            (root / "v9/delta").mkdir(parents=True); (root / "v8/workbench").mkdir(parents=True)
            me = root / "v9/delta/protection_answers.py"; me.write_text("# fictional\n")
            dep = root / "v8/workbench/money.py"; dep.write_text("# original\n"); orig = _h(dep); dep.write_text("# changed after install\n")

            class Dist:
                files = [_F("v9/delta/protection_answers.py", _h(me)), _F("v8/workbench/money.py", orig)]

                def locate_file(self, f):
                    return root / str(f)

            r = PA.code_match(Dist(), here=me)
            self.assertEqual((r["match"], r["files"], r["differing"]), ("MODIFIED", 2, 1))
            dep.write_text("# original\n")
            self.assertEqual(PA.code_match(Dist(), here=me)["match"], "MATCHES_RECORD")


if __name__ == "__main__":
    unittest.main()
