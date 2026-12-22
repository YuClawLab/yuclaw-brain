"""R03-52 xv (worker, Claude; developer evidence, not independent): v3/web/useful_blocks.py read the version from <package parent>/pyproject.toml
at IMPORT time. In the installed wheel there is no pyproject.toml, so importing it - and everything that imports it: every v3.web page
renderer, v3.web.evidence_packets (yuclaw export --page) and v4.memo.evidence_memo (yuclaw memo) - raised FileNotFoundError
(measured on the bc0b96a6 installed build: `python -I -c "from v3.web import render_scoreboard"`; R03-51 collection errors of
test_v5_closure, test_evidencebench_page, test_public_qa_20260915, test_site_static_surfaces). XV-PKG-VERSION-01.

Rule: in a source checkout the version still comes from pyproject.toml (unchanged); in an installation it comes from the metadata of the
distribution that installed THIS file; with neither, the text says it is unknown instead of raising.
Synthetic trees only: a minimal copy of v3/web/useful_blocks.py with (a) a pyproject.toml beside it, (b) a fake yuclaw-9.9.9 .dist-info whose
RECORD lists the copied file, (c) a fake dist-info that does NOT own the file, (d) nothing."""
import os
import pathlib
import shutil
import subprocess
import sys

import v3.web.useful_blocks as UB

SRC = pathlib.Path(UB.__file__).resolve()


def _tree(tmp, *, pyproject=None, dist=None, owns=True):
    root = tmp / "site"; (root / "v3" / "web").mkdir(parents=True)
    (root / "v3" / "__init__.py").write_text(""); (root / "v3" / "web" / "__init__.py").write_text("")
    shutil.copy2(SRC, root / "v3" / "web" / "useful_blocks.py")
    if pyproject:
        (root / "pyproject.toml").write_text(f'[project]\nname = "yuclaw"\nversion = "{pyproject}"\n')
    if dist:
        di = root / f"yuclaw-{dist}.dist-info"; di.mkdir()
        (di / "METADATA").write_text(f"Metadata-Version: 2.1\nName: yuclaw\nVersion: {dist}\n")
        (di / "RECORD").write_text(("v3/web/useful_blocks.py,,\n" if owns else "v9/other.py,,\n") + f"yuclaw-{dist}.dist-info/METADATA,,\n")
    return root


def _version(root):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env["PYTHONPATH"] = str(root)
    r = subprocess.run([sys.executable, "-s", "-B", "-c", "import v3.web.useful_blocks as U; print(U.VERSION)"], capture_output=True, text=True, timeout=120, cwd=str(root), env=env)
    return r.returncode, r.stdout.strip(), r.stderr[-600:]


def test_installed_copy_without_pyproject_takes_the_owning_distribution_version(tmp_path):
    rc, out, err = _version(_tree(tmp_path, dist="9.9.9"))
    assert rc == 0, err
    assert out == "v9.9.9"


def test_source_checkout_still_reads_pyproject(tmp_path):                         # nearby valid case (the checkout rule is unchanged)
    rc, out, err = _version(_tree(tmp_path, pyproject="8.8.8", dist="9.9.9"))
    assert rc == 0 and out == "v8.8.8", err


def test_a_distribution_that_does_not_own_the_file_is_not_used(tmp_path):
    rc, out, err = _version(_tree(tmp_path, dist="7.7.7", owns=False))
    assert rc == 0, err
    assert "7.7.7" not in out and "unknown" in out


def test_neither_pyproject_nor_metadata_reads_unknown_not_a_crash(tmp_path):
    rc, out, err = _version(_tree(tmp_path))
    assert rc == 0 and "unknown" in out, err
