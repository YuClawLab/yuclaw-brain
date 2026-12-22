"""R03-52 xp: tools/r0352/mac_folder_r0352.py (Mac folder generator) and mac_import_r0352.py (result importer), on Linux with a synthetic
wheel and a synthetic base candidate. Expected digests are computed here from the bytes written by the test, not read from the tool."""
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import stat
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(name):
    p = ROOT / "tools" / "r0352" / f"{name}.py"
    assert p.is_file(), f"{name}.py missing"
    s = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


def _wheel():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("v9/__init__.py", ""); z.writestr("yuclaw-9.1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: yuclaw\nVersion: 9.1.0\n")
        z.writestr("yuclaw-9.1.0.dist-info/RECORD", "")
    return b.getvalue()


def _base(tmp):
    c = tmp / "BASE"
    for rel, data in {"pins/runtime.lock": b"wheelhouse/x.whl --hash=sha256:00\n", "wheelhouse/x.whl": b"x", "examples/README.txt": b"fictional\n"}.items():
        (c / rel).parent.mkdir(parents=True, exist_ok=True); (c / rel).write_bytes(data)
    (c / "SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(c).as_posix()}\n" for p in sorted(c.rglob("*")) if p.is_file()))
    return c


def test_generates_exact_folder_and_refuses_bad_inputs(tmp_path):
    g = _load("mac_folder_r0352")
    wb = _wheel(); w = tmp_path / "w.whl"; w.write_bytes(wb); sha = hashlib.sha256(wb).hexdigest(); base = _base(tmp_path)
    out = tmp_path / "MAC folder é"
    assert g.main(["--wheel", str(w), "--expect-wheel-sha256", sha, "--base-candidate", str(base), "--source-commit", "HEAD", "--out", str(out)]) == 0
    assert stat.S_IMODE(out.stat().st_mode) == 0o700
    sums = dict(reversed(l.split("  ", 1)) for l in (out / "SHA256SUMS").read_text().splitlines())
    for rel, h in sums.items():
        assert hashlib.sha256((out / rel).read_bytes()).hexdigest() == h, rel
    assert hashlib.sha256((out / "wheel" / "yuclaw-9.1.0-py3-none-any.whl").read_bytes()).hexdigest() == sha
    need = {"install.sh", "mac_handoff/mac_check_r0352.py", "mac_handoff/mac_check_r0351.py", "mac_handoff/mac_check_r0350.py", "mac_handoff/mac_check_r0349.py",
            "mac_handoff/mac_import_r0352.py", "mac_handoff/preflight.py", "mac_handoff/MANUAL_CHECKLIST_R03_52.md", "mac_handoff/PDF_DEPENDENCY_OPTION_R03_52.md",
            "mac_handoff/test_v10_r0351_xp_reader_responses.py", "mac_handoff/data/r0343_xp01_calendar_export_x0.xlsx", "pins/runtime.lock", "wheelhouse/x.whl", "MAC_FOLDER.json"}
    assert need <= set(sums)
    assert (out / "install.sh").stat().st_mode & 0o100 and not (out / "MAC_FOLDER.json").stat().st_mode & 0o077
    cr = json.loads((out / "CANDIDATE.json").read_text()); pl = json.loads((out / "PAYLOAD.json").read_text())
    assert cr["wheel"] == {"file": "wheel/yuclaw-9.1.0-py3-none-any.whl", "sha256": sha}                    # the binding preflight.py checks
    assert [f["sha256"] for f in pl["files"] if f["path"] == "wheel/yuclaw-9.1.0-py3-none-any.whl"] == [sha]
    import subprocess, sys
    pf = subprocess.run([sys.executable, "-I", str(out / "mac_handoff" / "preflight.py"), "--candidate", str(out)], capture_output=True, text=True, timeout=300)
    assert json.loads(pf.stdout)["wheel"]["state"] == "MATCHES_CANDIDATE_RECORD", pf.stdout[-800:]
    meta = json.loads((out / "MAC_FOLDER.json").read_text()); assert meta["wheel"]["sha256"] == sha and meta["decision"] is None and len(meta["source_commit"]) == 40
    text = " ".join((out / "mac_handoff" / f).read_text() for f in ("MANUAL_CHECKLIST_R03_52.md", "PDF_DEPENDENCY_OPTION_R03_52.md")).lower()
    assert "sudo " not in text.replace("use sudo", "") and sha in (out / "mac_handoff" / "MANUAL_CHECKLIST_R03_52.md").read_text()
    # refusals: nothing written
    assert g.main(["--wheel", str(w), "--expect-wheel-sha256", sha, "--base-candidate", str(base), "--source-commit", "HEAD", "--out", str(out)]) == 2    # exists
    e = tmp_path / "empty"; e.mkdir()
    assert g.main(["--wheel", str(w), "--expect-wheel-sha256", sha, "--base-candidate", str(base), "--source-commit", "HEAD", "--out", str(e)]) == 2      # even empty
    n = tmp_path / "n1"
    assert g.main(["--wheel", str(w), "--expect-wheel-sha256", "0" * 64, "--base-candidate", str(base), "--source-commit", "HEAD", "--out", str(n)]) == 2
    assert g.main(["--wheel", str(w), "--expect-wheel-sha256", sha[:12], "--base-candidate", str(base), "--source-commit", "HEAD", "--out", str(n)]) == 2
    (base / "wheelhouse" / "x.whl").write_bytes(b"changed")
    assert g.main(["--wheel", str(w), "--expect-wheel-sha256", sha, "--base-candidate", str(base), "--source-commit", "HEAD", "--out", str(n)]) == 2
    assert not os.path.lexists(n) and not [p for p in tmp_path.iterdir() if p.name.startswith(".n1.partial")]


def test_importer_never_upgrades(tmp_path):
    i = _load("mac_import_r0352")
    meta = {"wheel": {"sha256": "a" * 64}}
    res = {"schema": "yuclaw.mac-check-r0352/1", "expect_wheel_sha256": "a" * 64, "steps": {"private_session": {"status": "PASS"}, "private_session_pdf": {"status": "NOT_RUN"}},
           "host": {"system": "Darwin"}, "who_ran_it": None, "claude_ran_this_on_a_mac": False, "manual_steps": {"MAN-X": {"status": "NOT_RUN"}}}
    assert i.classify(meta, res)["classification"] == "NOT_NATIVE"                  # nobody signed who ran it
    r = i.classify(meta, res | {"who_ran_it": "A.B. 2026-12-22 MacBook macOS 26"})
    assert r["classification"] == "NATIVE_MAC_RESULT" and r["owner_items_touched"]["G5.MAC-PDF-DEPENDENCY"] == "NOT_RUN" and r["decision"] is None
    assert i.classify(meta, res | {"host": {"system": "Linux"}, "who_ran_it": "x"})["classification"] == "NOT_NATIVE"
    assert i.classify(meta, res | {"expect_wheel_sha256": "b" * 64})["classification"] == "WRONG_WHEEL"
    assert i.classify(meta, res | {"steps": {"x": {"status": "PASSISH"}}})["classification"] == "MALFORMED"
