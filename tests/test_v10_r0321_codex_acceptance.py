"""Regression cases for three independently reproduced R03-21 acceptance defects.
All artifacts, links and interpreters are disposable and contain only fictional bytes.
"""
import hashlib, io, json, os, pathlib, shutil, subprocess, sys, zipfile
import pytest
from v9.delta import xlupdate as X, workbook_view as WV
from v9.delta.contracts import DeltaRefusal

HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(pathlib.Path(__file__).resolve().parents[1] / "tools/candidate_handoff")))

@pytest.mark.parametrize("layer", ["out", "workbooks", "desk"])
def test_recorded_copy_refuses_parent_link_even_with_matching_bytes(tmp_path, layer):
    desk = tmp_path / "desk"; out = desk / "workbooks/out"; out.mkdir(parents=True)
    raw = b"fictional matching bytes"; (out / "copy.xlsx").write_bytes(raw)
    target = {"out": out, "workbooks": out.parent, "desk": desk}[layer]
    outside = tmp_path / "outside"; target.rename(outside); target.symlink_to(outside, target_is_directory=True)
    rec = {"copy": str(out / "copy.xlsx"), "copy_sha256": hashlib.sha256(raw).hexdigest()}
    with pytest.raises(DeltaRefusal) as exc: WV.verified_copy(rec, out)
    assert exc.value.code == "COPY_VERIFY_AFTER_WRITE"
    assert WV._copy_ok(rec) is False


def test_regular_copy_still_verified_and_bounded(tmp_path):
    out = tmp_path / "copies é"; out.mkdir(); p = out / "copy.xlsx"; p.write_bytes(b"fictional")
    r = {"copy": str(p), "copy_sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    assert WV.verified_copy(r, out) == b"fictional" and WV._copy_ok(r)
    assert X._read_nofollow(p, max_bytes=3) is None
    p.unlink(); os.mkfifo(p); assert X._read_nofollow(p) is None


def _wheel(path, name, module):
    dist = name + "-1.0.dist-info"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(module + "/__init__.py", "VALUE = 1\n")
        z.writestr(dist + "/METADATA", "Metadata-Version: 2.1\nName: " + name + "\nVersion: 1.0\nRequires-Python: >=3.10\n")
        z.writestr(dist + "/RECORD", "")
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def candidate(tmp_path):
    c = tmp_path / "candidate"; (c / "wheel").mkdir(parents=True); (c / "wheelhouse").mkdir(); (c / "pins").mkdir()
    fn = "wheel/yuclaw-1.0-py3-none-any.whl"; h = _wheel(c / fn, "yuclaw", "fictional_yuclaw")
    (c / "CANDIDATE.json").write_text(json.dumps({"wheel": {"file": fn, "sha256": h}}))
    (c / "PAYLOAD.json").write_text(json.dumps({"files": [{"path": fn, "sha256": h}]}))
    lock = []
    for name in ("openpyxl", "et_xmlfile"):
        n = name + "-1.0-py3-none-any.whl"; h2 = _wheel(c / "wheelhouse" / n, name, "fictional_" + name)
        lock.append("wheelhouse/" + n + " --hash=sha256:" + h2)
    (c / "pins/runtime.lock").write_text("\n".join(lock) + "\n")
    return c, fn, h


def preflight(c, *extra):
    p = subprocess.run([sys.executable, "-I", str(HELPERS / "preflight.py"), "--candidate", str(c), *map(str, extra)], capture_output=True, text=True, timeout=30)
    return p.returncode, json.loads(p.stdout)


@pytest.mark.parametrize("bad", ["hash_with_decoy", "wrong_path", "duplicate_path", "missing_payload", "conflicting_records", "duplicate_key"])
def test_wheel_binding_is_structured_and_unambiguous(candidate, bad):
    c, fn, h = candidate
    if bad == "hash_with_decoy":
        for name in ("CANDIDATE.json", "PAYLOAD.json"):
            d = json.loads((c / name).read_text().replace(h, "0" * 64)); d["note"] = h; (c / name).write_text(json.dumps(d))
    elif bad == "wrong_path":
        d = json.loads((c / "CANDIDATE.json").read_text()); d["wheel"]["file"] = "wheel/other.whl"; (c / "CANDIDATE.json").write_text(json.dumps(d))
    elif bad == "duplicate_path":
        d = json.loads((c / "PAYLOAD.json").read_text()); d["files"] *= 2; (c / "PAYLOAD.json").write_text(json.dumps(d))
    elif bad == "missing_payload": (c / "PAYLOAD.json").unlink()
    elif bad == "conflicting_records": (c / "PAYLOAD.json").write_text((c / "PAYLOAD.json").read_text().replace(h, "0" * 64))
    elif bad == "duplicate_key": (c / "CANDIDATE.json").write_text('{"wheel":{"file":' + json.dumps(fn) + ',"sha256":"' + "0" * 64 + '","sha256":"' + h + '"}}')
    rc, r = preflight(c); assert rc != 0 and r.get("result") != "MINIMAL_RUNTIME_INSTALLABLE_OFFLINE", (bad, r)


def test_correct_wheel_record_passes(candidate):
    c, _, _ = candidate; rc, r = preflight(c); assert rc == 0 and r["wheel"]["state"] == "MATCHES_CANDIDATE_RECORD"


@pytest.mark.parametrize("bad", ["unavailable", "changed", "missing", "extra_module"])
def test_installed_runtime_must_match_candidate_bytes(candidate, tmp_path, bad):
    c, _, _ = candidate; v = tmp_path / "venv"
    if bad != "unavailable":
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(v)], check=True, capture_output=True)
        py = str(v / "bin/python")
        site = pathlib.Path(subprocess.check_output([py, "-I", "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"], text=True).strip())
        for w in list((c / "wheel").glob("*.whl")) + list((c / "wheelhouse").glob("*.whl")):
            with zipfile.ZipFile(w) as z: z.extractall(site)
        rc, r = preflight(c, "--venv", v); assert rc == 0, r
        p = site / "fictional_yuclaw/__init__.py"
        if bad == "changed": p.write_text("VALUE = 2\n")
        elif bad == "missing": p.unlink()
        else: (p.parent / "injected.py").write_text("EXTRA = True\n")
    rc, r = preflight(c, "--venv", v); assert rc != 0 and r.get("result") == "BLOCKED", r
