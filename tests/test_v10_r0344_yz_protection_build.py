"""R03-44 yz: internal review set 2 (Claude, not independent) IR44-S2-09/10 — the /protection build check reads the RECORD file itself (a
deleted product file counts as differing and missing on Python 3.10 AND 3.12; Distribution.files drops it on 3.12), compares the explicit
product roots protection_answers.CODE_ROOTS (v3, v4, v8, v9, yuclaw_py), does not compare the generic top-level tools/ package, and states
that scope on the page EN/FR. Worker check (Claude). FICTIONAL installed site in a temporary folder (no install).
On 2153a40e: deleted file -> MATCHES_RECORD on 3.12; overwritten tools/__init__.py -> MODIFIED (logs/tests_before_2153a40e_build.log)."""
import base64
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from importlib import metadata as M
from unittest import mock

from v9.delta import protection_answers as PA

PY310 = "/nonexistent/yuclaw-test-home/.local/bin/python3.10"
ROOT = pathlib.Path(PA.__file__).resolve().parents[2]


def _h(b):
    return base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b"=").decode()


def make_site(site: pathlib.Path) -> pathlib.Path:
    """A fictional installed 'yuclaw' with three in-scope files, one generic tools/ file and one launcher script, plus its RECORD."""
    files = {"v3/a.py": b"A = 1\n", "v8/b.py": b"B = 2\n", "v9/delta/protection_answers.py": b"# fictional\n", "tools/__init__.py": b"", "../../../bin/yuclaw": b"#!/bin/sh\n"}
    di = site / "yuclaw-0.0.1-yz.dist-info"; di.mkdir(parents=True)
    (di / "METADATA").write_text("Metadata-Version: 2.1\nName: yuclaw\nVersion: 0.0.1-yz\n")
    rows = [f"{p},sha256={_h(b)},{len(b)}" for p, b in files.items()] + ["v9/delta/__pycache__/protection_answers.cpython-312.pyc,,", "yuclaw-0.0.1-yz.dist-info/METADATA,sha256=" + _h((di / "METADATA").read_bytes()) + ",1",
                                                                     "yuclaw-0.0.1-yz.dist-info/RECORD,,"]
    (di / "RECORD").write_text("\n".join(rows) + "\n")
    for p, b in files.items():
        if not p.startswith(".."):
            (site / p).parent.mkdir(parents=True, exist_ok=True); (site / p).write_bytes(b)
    return site / "v9/delta/protection_answers.py"


CHILD = ("import json, sys; sys.path.insert(0, sys.argv[1]); from importlib import metadata as M; from v9.delta import protection_answers as PA; "
         "d = next(M.distributions(path=[sys.argv[2]], name='yuclaw')); r = PA.code_match(d, here=sys.argv[3]); print(json.dumps({k: r.get(k) for k in ('match', 'files', 'differing', 'missing')}))")


class BuildCheckScope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.site = pathlib.Path(self.tmp.name) / "site"; self.here = make_site(self.site)

    def tearDown(self):
        self.tmp.cleanup()

    def match(self):
        PA._HASH_CACHE.clear()
        return PA.code_match(next(M.distributions(path=[str(self.site)], name="yuclaw")), here=self.here)

    def test_unmodified_site_and_scope(self):
        r = self.match()
        self.assertEqual((r["match"], r["files"], r["differing"], r["missing"]), ("MATCHES_RECORD", 3, 0, 0))
        self.assertEqual(r["scope"], ["v3", "v4", "v8", "v9", "yuclaw_py"]); self.assertEqual(r["not_compared"], {"tools": 1, "metadata_and_scripts": 2})

    def test_deleted_product_file_is_modified_and_missing(self):
        (self.site / "v8/b.py").unlink()
        r = self.match()
        self.assertEqual((r["match"], r["files"], r["differing"], r["missing"]), ("MODIFIED", 3, 1, 1))     # 2153a40e on 3.12: MATCHES_RECORD, 2 files

    @unittest.skipUnless(os.path.exists(PY310), "python3.10 not present")
    def test_deleted_product_file_same_answer_on_python_3_10(self):
        (self.site / "v8/b.py").unlink()
        out = subprocess.run([PY310, "-I", "-B", "-c", CHILD, str(ROOT), str(self.site), str(self.here)], capture_output=True, text=True, timeout=120, cwd=self.tmp.name)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        self.assertEqual(json.loads(out.stdout), {"match": "MODIFIED", "files": 3, "differing": 1, "missing": 1})

    def test_generic_tools_package_overwritten_by_another_install_is_not_compared(self):
        (self.site / "tools/__init__.py").write_bytes(b"# another distribution's tools package (FICTIONAL)\n")
        r = self.match()
        self.assertEqual((r["match"], r["differing"]), ("MATCHES_RECORD", 0))                          # 2153a40e: MODIFIED

    def test_a_changed_in_scope_file_is_still_modified(self):
        (self.site / "v3/a.py").write_bytes(b"A = 2\n")
        self.assertEqual((self.match()["match"], self.match()["missing"]), ("MODIFIED", 0))

    def test_page_states_the_compared_scope_en_fr(self):
        from v9.delta import desk as K, practice as PR, protection_view as PV
        ins = {"state": "OBSERVED", "version": "0.0.1-yz", "record_sha256": "a" * 64, **self.match()}
        o = PR.init(self.tmp.name + "/w"); d = K.Desk(o["desk"])
        with mock.patch.object(PV, "installed", return_value=ins):
            for lang, words in (("en", ("Compared:", "v3/, v4/, v8/, v9/, yuclaw_py/", "(3 files, 0 of them missing)", "Not compared: tools/ (1 files)", "not looked at")),
                                ("fr", ("Comparé", "v3/, v4/, v8/, v9/, yuclaw_py/", "(3 fichiers, dont 0 manquant(s))", "Non comparé", "tools/ (1 fichiers)", "ne sont pas examinés"))):
                h = PV.v_protection(d, lang, {}).decode("utf-8")
                dd = re.search(r'<dd data-answer="this_build"[^>]*>(.*?)</dd>', h, re.S).group(1)
                for w_ in words:
                    self.assertIn(w_, re.sub(r"<[^>]+>", "", dd), (lang, w_))      # R03-49 lead: the folder names are now <code> (R0349-LEAD-PKG-FOLDERS-01); same words
                if lang == "fr":
                    t_ = re.sub(r"<[^>]+>", "", dd); self.assertNotIn("'", t_); self.assertNotIn(" :", t_)


if __name__ == "__main__":
    unittest.main()
