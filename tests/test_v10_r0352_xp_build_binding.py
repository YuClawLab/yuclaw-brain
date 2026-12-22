"""R03-52 xp (XP-BUILD-BINDING-01; lead order XS-R-03, found by xs as V7): AI Protection bound a recorded rehearsal to the digest of the
installed RECORD file, which depends on the folder (direct_url.json names the wheel's location; scripts name the interpreter). The SAME
wheel installed in another folder (for example on the owner's Mac) was therefore shown as WRONG_BUILD. Now the binding uses the
folder-independent identity (build_identity: the wheel digest the installer recorded, and the installed content digest); a different
wheel still shows WRONG_BUILD.

Real installs, no fakes: this test packs the checkout's own v9 package into a wheel (RECORD hashes computed here), copies that wheel to
two different folders, installs each copy with pip (--no-index --no-deps --target) into two different folders, and asks the INSTALLED code
in a separate interpreter (-I, the install first on sys.path, nothing from this checkout) for its identity and for the rehearsal state.
The expected states are written by hand: same wheel -> SUPPORTED / SAME; one changed packaged file -> WRONG_BUILD / OTHER."""
import base64
import datetime
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

import pytest

import v9 as _v9

# R03-52 xv: the folder holding the IMPORTED product packages (v3/v4/v8/v9): the checkout in the developer suite, site-packages in the
# installed suite. Packing <tests>/.. instead gave an installed workspace a wheel with no packages, so pip installed nothing into the
# target and the child imported the interpreter's own installed copy (the import-origin assertion caught it: harness, not product).
ROOT = pathlib.Path(_v9.__file__).resolve().parents[1]


def _b64(b: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b"=").decode()


def _wheel(path: pathlib.Path, tweak: bool = False) -> str:
    files = {}
    skip = re.compile(r"^(v8/V8-[^/]*|v8/scope|v8/policy|v9/V9-[^/]*|v9/policy)(/|$)")          # pyproject's wheel excludes
    for top in ("v3", "v4", "v8", "v9"):                                                        # pyproject's wheel packages
        for p in sorted((ROOT / top).rglob("*")):
            rel = p.relative_to(ROOT).as_posix()
            if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc") and not skip.match(rel):
                files[rel] = p.read_bytes()
    if tweak:
        files["v9/delta/README_BUILD_TWEAK.txt"] = b"a different wheel\n"
    di = "yuclaw-9.1.0.dist-info"
    files[f"{di}/METADATA"] = b"Metadata-Version: 2.1\nName: yuclaw\nVersion: 9.1.0\n"
    files[f"{di}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: r0352-xp-test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    assert any(k.startswith("v9/delta/") for k in files), f"no product files packed from {ROOT}"
    rec = "".join(f"{k},{_b64(v)},{len(v)}\n" for k, v in files.items()) + f"{di}/RECORD,,\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
        z.writestr(f"{di}/RECORD", rec)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _install(whl: pathlib.Path, target: pathlib.Path):
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--no-index", "--quiet", "--disable-pip-version-check", "--target", str(target), str(whl)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-1500:]


ASK = r'''
import json, sys
target, root, mode, dep = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
sys.path.insert(0, target); sys.path.append(dep)                                   # the installed build first; openpyxl's folder last
from v9.delta import protection_view as PV
assert PV.__file__.startswith(target), PV.__file__
b = PV.installed()
if mode == "identity":
    print(json.dumps(b))
else:
    r = PV.rehearsal(root, b)
    print(json.dumps({"state": r["state"], "binding": r.get("build_binding"), "match": b.get("match")}))
'''


def _ask(target, root, mode):
    import openpyxl
    dep = str(pathlib.Path(openpyxl.__file__).resolve().parents[1])
    r = subprocess.run([sys.executable, "-I", "-B", "-c", ASK, str(target), str(root), mode, dep], capture_output=True, text=True, timeout=300, cwd=str(target))
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def installs(tmp_path_factory):
    t = tmp_path_factory.mktemp("bind")
    sha = _wheel(t / "build" / "yuclaw-9.1.0-py3-none-any.whl")
    a = t / "copy one" / "yuclaw-9.1.0-py3-none-any.whl"; b = t / "copy deux é" / "yuclaw-9.1.0-py3-none-any.whl"
    for c in (a, b):
        c.parent.mkdir(parents=True); shutil.copyfile(t / "build" / "yuclaw-9.1.0-py3-none-any.whl", c)
    other = t / "other" / "yuclaw-9.1.0-py3-none-any.whl"; sha_other = _wheel(other, tweak=True)
    assert sha_other != sha
    _install(a, t / "site A"); _install(b, t / "site B é"); _install(other, t / "site C")
    return {"t": t, "sha": sha, "A": t / "site A", "B": t / "site B é", "C": t / "site C"}


def _desk(root: pathlib.Path, build: dict):
    root.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (root / "controls_evidence.json").write_text(json.dumps({"observed_at": now, "checked_by": "worker", "checks": [{"check": "synthetic route check", "pass": True}],
                                                             "build": build}), encoding="utf-8")
    return root


def test_same_wheel_in_two_folders_is_the_same_build(installs):
    ia = _ask(installs["A"], installs["t"], "identity"); ib = _ask(installs["B"], installs["t"], "identity")
    assert ia["match"] == ib["match"] == "MATCHES_RECORD"
    assert ia["record_sha256"] != ib["record_sha256"]                                 # the folder-dependent digest differs (the defect's cause)
    root = _desk(installs["t"] / "desk-A", ia)                                          # a rehearsal recorded on install A ...
    for site in ("A", "B"):                                                             # ... counts for the same wheel in either folder
        got = _ask(installs[site], root, "rehearsal")
        assert (got["state"], got["binding"]) == ("SUPPORTED", "SAME"), (site, got)
    assert ia.get("wheel_sha256") == ib.get("wheel_sha256") == installs["sha"]         # digest of the wheel file, computed by this test
    assert ia.get("content_sha256") and ia["content_sha256"] == ib["content_sha256"]


def test_cli_installed_output_as_the_receipt_build_also_binds(installs):
    """A rehearsal whose build is the nested `installed` command output (identity.wheel_sha256) binds the same way."""
    ia = _ask(installs["A"], installs["t"], "identity")
    nested = {"record_sha256": ia["record_sha256"], "identity": {"wheel_sha256": ia["wheel_sha256"], "content_sha256": ia["content_sha256"]}}
    got = _ask(installs["B"], _desk(installs["t"] / "desk-nested", nested), "rehearsal")
    assert (got["state"], got["binding"]) == ("SUPPORTED", "SAME"), got


def test_a_different_wheel_is_still_the_wrong_build(installs):
    ia = _ask(installs["A"], installs["t"], "identity")
    got = _ask(installs["C"], _desk(installs["t"] / "desk-C", ia), "rehearsal")
    assert (got["state"], got["binding"]) == ("WRONG_BUILD", "OTHER"), got
    ic = _ask(installs["C"], installs["t"], "identity")                                # and contradicting identities never bind
    mixed = dict(ia, content_sha256=ic["content_sha256"])
    got = _ask(installs["B"], _desk(installs["t"] / "desk-mixed", mixed), "rehearsal")
    assert (got["state"], got["binding"]) == ("WRONG_BUILD", "OTHER"), got
