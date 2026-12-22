"""R03-52 xp: tools/candidate_handoff/mac_check_r0352.py on Linux (Claude has no Mac; these are NOT Mac results).
ENG-R0352-21: the private session is judged on the non-PDF classes and the PDF class is recorded SEPARATELY (absent pdftotext = NOT_RUN,
never a pass, and no longer blocks the private-launcher observation). Package validation happens before anything is installed: exact digest,
the folder's SHA256SUMS, zip CRC, safe names, RECORD + METADATA. Off a Mac every step is NOT_RUN and nothing is written into a non-empty folder."""
import hashlib
import importlib.util
import io
import json
import pathlib
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = ROOT / "tools" / "candidate_handoff" / "mac_check_r0352.py"


def _mod():
    assert P.is_file(), "mac_check_r0352.py missing"
    spec = importlib.util.spec_from_file_location("mac_check_r0352", P); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def _wheel(extra=None) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("v9/__init__.py", "")
        z.writestr("yuclaw-9.1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: yuclaw\nVersion: 9.1.0\n")
        z.writestr("yuclaw-9.1.0.dist-info/RECORD", "v9/__init__.py,,\n")
        for n, d in (extra or {}).items():
            z.writestr(n, d)
    return b.getvalue()


def _folder(tmp_path, wheel: bytes):
    c = tmp_path / "MAC"; (c / "wheel").mkdir(parents=True); (c / "wheel" / "yuclaw-9.1.0-py3-none-any.whl").write_bytes(wheel)
    (c / "install.sh").write_text("#!/bin/sh\n")
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(c).as_posix()}" for p in sorted(c.rglob("*")) if p.is_file()]
    (c / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    return c, hashlib.sha256(wheel).hexdigest()


def test_private_session_judged_without_pdf_and_pdf_recorded_separately():
    m = _mod()
    rep = {"imports": {k: {"status": "OK"} for k in m.NON_PDF} | {"pdf": {"status": "NOT_RUN_TOOL_ABSENT"}}, "reader_check": {"available": True, "via_launcher": True},
           "after_go_outbound": {"tcp": "DENIED errno 1", "unix": "DENIED errno 1"}, "check_script_listeners_received": {"tcp": 0, "unix": 0},
           "lock_mechanism": "macos-seatbelt-server/1"}
    assert m.eval_session_nonpdf(rep)["status"] == "PASS"
    assert m.eval_session_pdf(rep)["status"] == "NOT_RUN"                            # never a pass
    assert m.eval_session_pdf(rep | {"imports": rep["imports"] | {"pdf": {"status": "OK"}}})["status"] == "PASS"
    bad = rep | {"imports": rep["imports"] | {"csv": {"status": "REFUSED"}}}
    assert m.eval_session_nonpdf(bad)["status"] == "FAIL" and "csv" in m.eval_session_nonpdf(bad)["failed_classes"]
    leak = rep | {"check_script_listeners_received": {"tcp": 1, "unix": 0}}
    assert m.eval_session_nonpdf(leak)["status"] == "FAIL"
    assert set(m.STEPS) >= {"private_session", "private_session_pdf", "package_validation", "write_scope"}


def test_package_validation_before_install(tmp_path):
    m = _mod()
    c, sha = _folder(tmp_path / "a", _wheel())
    assert m.validate_package(c, sha)["status"] == "PASS"
    assert m.validate_package(c, "0" * 64)["reason"].startswith("WHEEL_DIGEST_MISMATCH")
    (c / "install.sh").write_text("#!/bin/sh\necho changed\n")                       # another listed file changed
    assert "differ from SHA256SUMS" in m.validate_package(c, sha)["reason"]
    c2, sha2 = _folder(tmp_path / "b", _wheel({"../evil.py": "x"}))
    assert "failed validation" in m.validate_package(c2, sha2)["reason"]
    raw = bytearray(_wheel()); i = raw.find(b"Name: yuclaw"); raw[i] ^= 0x20         # CRC no longer matches the stored data
    c3, sha3 = _folder(tmp_path / "c", bytes(raw))
    assert m.validate_package(c3, sha3)["status"] == "FAIL"


def test_off_a_mac_nothing_installed_and_nonempty_work_untouched(tmp_path, capsys):
    m = _mod()
    c, sha = _folder(tmp_path / "a", _wheel())
    w = tmp_path / "work"; w.mkdir(); (w / "keep.txt").write_text("keep")
    assert m.main(["--candidate", str(c), "--expect-wheel-sha256", sha, "--work", str(w)]) == 2
    assert sorted(p.name for p in w.iterdir()) == ["keep.txt"]                        # nothing written into a folder that was not new
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1]); assert out["automated_result"] == "FAIL" and out["exit_code"] == 2
    w2 = tmp_path / "new"
    assert m.main(["--candidate", str(c), "--expect-wheel-sha256", sha, "--work", str(w2)]) == 2
    r = json.loads((w2 / "MAC_CHECK_R0352.json").read_text())
    assert all(v["status"] == "NOT_RUN" for v in r["steps"].values()) and r["claude_ran_this_on_a_mac"] is False and r["who_ran_it"] is None
    assert all(v["status"] == "NOT_RUN" and v["observation"] is None for v in r["manual_steps"].values())
    with pytest.raises(SystemExit):
        m.parse_args(["--candidate", str(c), "--expect-wheel-sha256", sha[:16], "--work", str(w2)])   # a prefix is never accepted


def test_predecessors_unchanged_and_imported():
    src = P.read_text()
    assert "prev_module" in src and 'mac_check_r0351.py' in src
    for f in ("mac_check_r0349.py", "mac_check_r0350.py", "mac_check_r0351.py"):
        assert (P.parent / f).is_file()
