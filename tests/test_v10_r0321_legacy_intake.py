"""R03-21 W01: the legacy (template-1 and mapped) workbook copy workflow reads the inbox through the bounded, descriptor-relative
intake, binds preview -> confirmation -> copy to the bytes actually read, and never follows a replaced pathname to report a
post-write observation or serve a download.

Runs on a SYNTHETIC workspace built in a temp dir (tests/ym_fx_g1.py, R03-44 ym; it replaced an isolated copy of the real desk and
ledger): ZZAE-T1 (fictional; the stand-in for the real AEM workbook example) with a template-1 workbook from thesis v1 in the
inbox and a source-corrected v2, so the copy workflow has cells to carry over. Every confirmation here is a FICTIONAL test
confirmation in that workspace. The canary files are owned fictional
bytes outside the inbox; a test fails if any of their bytes reaches a page, a download, a record or an output."""
import errno
import hashlib
import http.client
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import urllib.parse
import zipfile

import pytest

from v9.delta import owner_auth as OA, xlupdate as X
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g1 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g1 as YF

WB = YF.WB                                                      # ZZAE_thesis_inputs_FICTIONAL_customer.xlsx (synthetic)
CANARY = b"R0321-CANARY-7f3a"                                   # never legitimately in any page or output
ROOT_UID0 = hasattr(os, "geteuid") and os.geteuid() == 0
# the legacy contract's bounds; on a runtime without them the same numbers are used, so a missing bound fails as a defect, not as an AttributeError
LIMITS = getattr(X, "LIMITS", {"file_bytes": 25_000_000, "uncompressed_bytes": 250_000_000, "ratio_floor_bytes": 10_000_000})


@pytest.fixture
def iso(tmp_path):
    YF.workbook_root(tmp_path)                                                       # synthetic desk + research/ledger (no real record)
    (tmp_path / "ISOLATED_FICTIONAL_TEST_COPY.txt").write_text("synthetic workspace for R03-21 tests; every confirmation here is FICTIONAL\n")
    out = tmp_path / "outside"; out.mkdir()
    good = (tmp_path / "desk/workbooks/inbox" / WB).read_bytes()
    (out / "canary.xlsx").write_bytes(_with_member(good, "docProps/canary.txt", CANARY, compress=zipfile.ZIP_STORED))   # stored: the literal bytes travel with any copy      # a VALID workbook carrying the canary: following it would succeed
    (out / "dir.xlsx").mkdir(); CANARY_SHA["c"] = hashlib.sha256((out / "canary.xlsx").read_bytes()).hexdigest()[:16]
    return tmp_path


def _with_member(data: bytes, name: str, payload: bytes, *, compress=zipfile.ZIP_DEFLATED) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(data)); bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for i in src.infolist():
            z.writestr(i, src.read(i.filename))
        z.writestr(zipfile.ZipInfo(name), payload, compress_type=compress)
    return bio.getvalue()


@pytest.fixture
def srv(iso):
    from v9.delta import web
    (iso / "srvout").mkdir(); s = web.DeltaServer(str(iso / "research/ledger"), str(iso / "srvout"), port=0, desk_dir=str(iso / "desk"))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()


def _req(s, method, path, form=None, timeout=60):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=timeout); h = {"Host": "127.0.0.1"}
    if form is not None:
        h["Content-Type"] = "application/x-www-form-urlencoded"
    c.request(method, path, body=urllib.parse.urlencode(form) if form is not None else None, headers=h); r = c.getresponse()
    return r.status, r.read()


def _preview(s, wb=WB, lang="en", mapping=None):
    f = {"csrf": s.csrf, "company": "ZZAE", "tid": "ZZAE-T1", "wb": wb} | ({"mapping": mapping} if mapping else {})
    st, b = _req(s, "POST", f"/workbook/preview?lang={lang}", f)
    m = re.search(rb'name="op" value="([^"]+)"', b)
    return st, b.decode(), (m.group(1).decode() if m else None)


def _inbox(iso):
    return iso / "desk/workbooks/inbox"


def _out_files(iso):
    o = iso / "desk/workbooks/out"
    return sorted(p.name for p in o.iterdir()) if o.exists() else []


def _desk(iso):
    from v9.delta import desk as K
    return K.Desk(iso / "desk")


CANARY_SHA = {}


def _no_canary(*blobs):
    for b in blobs:
        b = b if isinstance(b, bytes) else str(b).encode()
        assert CANARY not in b and not any(h.encode() in b for h in CANARY_SHA.values())


# ---------------------------------------------------------------- intake: what the legacy flow may read
def _hostile(iso, kind):
    """Replace the inbox entry WB (or the inbox folder) with a hostile kind; return the name the request uses."""
    ib = _inbox(iso); p = ib / WB; p.unlink()
    if kind == "file_symlink":
        p.symlink_to(iso / "outside/canary.xlsx")
    elif kind == "dangling":
        p.symlink_to(iso / "outside/missing.xlsx")
    elif kind == "dir_symlink":                                   # the inbox folder itself points outside
        shutil.copy(iso / "outside/canary.xlsx", iso / "outside" / WB); shutil.rmtree(ib); ib.symlink_to(iso / "outside", target_is_directory=True)
    elif kind == "directory":
        p.mkdir()
    elif kind == "fifo":
        os.mkfifo(p)
    elif kind == "unreadable":
        shutil.copy(iso / "outside/canary.xlsx", p); os.chmod(p, 0)
    return WB


KINDS = ["file_symlink", "dangling", "dir_symlink", "directory", "fifo"] + ([] if ROOT_UID0 else ["unreadable"])


@pytest.mark.parametrize("kind", KINDS)
def test_cli_refuses_hostile_inbox_entries_without_following_or_blocking(iso, kind):
    """xl-propose / xl-approve take an inbox-relative --workbook name (their documented boundary); a link, folder, pipe or
    unreadable entry is refused with a typed code, within seconds, and no canary byte reaches stdout, stderr or a file."""
    name = _hostile(iso, kind); before = _out_files(iso)
    for cmd in (["xl-propose", "--out", str(iso / "draft.zip")], ["xl-approve"]):
        r = subprocess.run([sys.executable, "-m", "v9.delta", cmd[0], "--desk", str(iso / "desk"), "--company", "ZZAE", "--thesis", "ZZAE-T1", "--workbook", name] + cmd[1:],
                           capture_output=True, timeout=30)
        assert r.returncode != 0 and re.search(rb"WB_INVALID|WB_LIMIT", r.stderr), (kind, cmd[0], r.returncode, r.stderr[-400:])
        _no_canary(r.stdout, r.stderr)
    assert not (iso / "draft.zip").exists() and _out_files(iso) == before
    assert (iso / "outside/canary.xlsx").read_bytes().count(CANARY) == 1


@pytest.mark.parametrize("kind", [k for k in KINDS if k != "fifo"])        # the pipe case is exercised through the CLI (a blocked read would hang a server thread)
def test_served_pages_refuse_hostile_entries_in_both_languages(srv, iso, kind):
    name = _hostile(iso, kind)
    for lang, nxt in (("en", "Put a regular .xlsx file"), ("fr", "Placez un fichier .xlsx ordinaire")):
        st, body, op = _preview(srv, name, lang)
        assert op is None and re.search(r"WB_INVALID|WB_LIMIT", body) and nxt in body, (kind, lang, body[-600:])
        _no_canary(body)
        for path in (f"/workbook?company=ZZAE&tid=ZZAE-T1&wb={urllib.parse.quote(name)}&lang={lang}", f"/workbook/map?company=ZZAE&tid=ZZAE-T1&wb={urllib.parse.quote(name)}&lang={lang}"):
            st, b = _req(srv, "GET", path); _no_canary(b)
            assert b"WB_INVALID" in b or b"WB_LIMIT" in b, (kind, path, st, b[-400:])
        st, b = _req(srv, "GET", f"/workbook/draft?company=ZZAE&tid=ZZAE-T1&wb={urllib.parse.quote(name)}&lang={lang}"); _no_canary(b)
        assert not b.startswith(b"PK"), (kind, st)
    assert _out_files(iso) == [] and not X.ApprovalStore(iso / "desk/workbooks/approvals").approvals()


def test_traversal_names_are_refused_before_any_open(srv, iso, monkeypatch):
    opened = []; real = os.open
    monkeypatch.setattr(os, "open", lambda p, *a, **k: (opened.append(str(p)), real(p, *a, **k))[1])
    for bad in ("../outside/canary.xlsx", "..", "/etc/passwd.xlsx", ".hidden.xlsx", "a/b.xlsx"):
        st, body, op = _preview(srv, bad); assert op is None and "not allowed" in body, bad
    assert not any("canary" in o or "passwd" in o for o in opened)


# ---------------------------------------------------------------- bounds derived from the legacy contract
def test_exact_limit_accepted_and_one_byte_over_refused_before_reading(iso, monkeypatch):
    from v9.delta import workbook_view as WV
    d = _desk(iso); data = (_inbox(iso) / WB).read_bytes()
    monkeypatch.setitem(LIMITS, "file_bytes", len(data))
    assert WV.build(d, "ZZAE", "ZZAE-T1", WB)[0] == data                             # exactly at the limit: accepted, every byte read
    (_inbox(iso) / "ZZAE_over.xlsx").write_bytes(data + b"\0")
    reads = []; real = os.read
    monkeypatch.setattr(os, "read", lambda fd, n: (reads.append(n), real(fd, n))[1])
    with pytest.raises(DeltaRefusal) as ei:
        WV.build(d, "ZZAE", "ZZAE-T1", "ZZAE_over.xlsx")
    assert ei.value.code == "WB_LIMIT" and reads == []                              # refused from the file size, nothing read


def test_default_file_limit_refuses_a_large_sparse_file_without_reading_it(iso, monkeypatch):
    from v9.delta import workbook_view as WV
    p = _inbox(iso) / "ZZAE_huge.xlsx"
    with open(p, "wb") as fh:
        fh.truncate(LIMITS["file_bytes"] + 1)
    reads = []; real = os.read
    monkeypatch.setattr(os, "read", lambda fd, n: (reads.append(n), real(fd, n))[1])
    with pytest.raises(DeltaRefusal) as ei:
        WV.build(_desk(iso), "ZZAE", "ZZAE-T1", p.name)
    assert ei.value.code == "WB_LIMIT" and sum(reads) == 0


def test_decompression_bound_refuses_before_the_parser(iso, monkeypatch):
    """A part that inflates far beyond the declared ratio is refused from the zip directory; openpyxl never parses it."""
    from v9.delta import workbook_view as WV
    import openpyxl
    data = (_inbox(iso) / WB).read_bytes()
    bomb = _with_member(data, "xl/media/r0321_inflate.bin", b"\0" * (LIMITS["ratio_floor_bytes"] + 4_000_000))
    (_inbox(iso) / "ZZAE_inflate.xlsx").write_bytes(bomb)
    parsed = []; real = openpyxl.load_workbook
    monkeypatch.setattr(openpyxl, "load_workbook", lambda *a, **k: (parsed.append(1), real(*a, **k))[1])
    with pytest.raises(DeltaRefusal) as ei:
        WV.build(_desk(iso), "ZZAE", "ZZAE-T1", "ZZAE_inflate.xlsx")
    assert ei.value.code == "WORKBOOK_LIMIT" and parsed == []
    ok = _with_member(data, "xl/media/r0321_small.bin", os.urandom(200_000), compress=zipfile.ZIP_STORED)    # an ordinary extra part stays accepted
    (_inbox(iso) / "ZZAE_extra.xlsx").write_bytes(ok)
    assert WV.build(_desk(iso), "ZZAE", "ZZAE-T1", "ZZAE_extra.xlsx")[0] == ok


def test_replacement_during_the_read_refuses(iso, monkeypatch):
    """Deterministic hook: the first chunk read swaps the inbox entry for other bytes (a rename over it). The read is refused
    as changed; nothing is previewed from mixed bytes."""
    from v9.delta import workbook_view as WV
    data = (_inbox(iso) / WB).read_bytes(); other = _with_member(data, "docProps/other.txt", b"other")
    real = os.read; fired = []

    def swapping_read(fd, n):
        b = real(fd, n)
        if not fired:
            fired.append(1); tmp = _inbox(iso) / ".swap.tmp"; tmp.write_bytes(other); os.replace(tmp, _inbox(iso) / WB)
        return b
    monkeypatch.setattr(os, "read", swapping_read)
    with pytest.raises(DeltaRefusal) as ei:
        WV.build(_desk(iso), "ZZAE", "ZZAE-T1", WB)
    assert fired and ei.value.code == "WB_STALE"


# ---------------------------------------------------------------- binding: preview -> confirmation -> copy
def test_replacement_between_preview_and_confirmation_requires_a_new_preview(srv, iso):
    st, body, op = _preview(srv); assert op
    data = (_inbox(iso) / WB).read_bytes(); (_inbox(iso) / WB).write_bytes(_with_member(data, "docProps/x.txt", b"edited"))
    for lang, word in (("en", "press Preview this copy"), ("fr", "appuyez sur Prévisualiser cette copie")):
        st, b = _req(srv, "POST", f"/workbook/confirm?lang={lang}", {"csrf": srv.csrf, "op": op})
        assert st == 409 and b"OWNER_ACTION_STALE" in b and word.encode() in b, (lang, st, b[-500:])
    assert _out_files(iso) == [] and not X.ApprovalStore(iso / "desk/workbooks/approvals").approvals()
    (_inbox(iso) / WB).write_bytes(data)                                            # restoring the previewed bytes lets the same confirmation proceed
    st, b = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op}); assert st == 200 and b"Copy created" in b


def test_symlink_swapped_in_between_preview_and_confirmation_is_not_followed(srv, iso):
    st, body, op = _preview(srv); assert op
    (_inbox(iso) / WB).unlink(); (_inbox(iso) / WB).symlink_to(iso / "outside/canary.xlsx")
    st, b = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op})
    assert st == 409 and b"WB_INVALID" in b; _no_canary(b)
    assert _out_files(iso) == [] and not X.ApprovalStore(iso / "desk/workbooks/approvals").approvals()


# ---------------------------------------------------------------- after the copy: observation, verification, retry, download
def _confirm_with_hook(srv, iso, monkeypatch, hook, lang="en"):
    """Preview, then confirm while `hook` runs after the copy is written and recorded (inside recalculation, the next step)."""
    st, body, op = _preview(srv, lang=lang); assert op
    real = X.recalc; ran = []

    def recalc(blob, workdir, **k):
        if not ran:
            ran.append(1); hook()
        return real(blob, workdir, **k)
    monkeypatch.setattr(X, "recalc", recalc)
    st, b = _req(srv, "POST", f"/workbook/confirm?lang={lang}", {"csrf": srv.csrf, "op": op})
    monkeypatch.setattr(X, "recalc", real)
    return st, b.decode(), op


@pytest.mark.parametrize("swap", ["symlink", "deleted", "other_bytes"])
def test_original_replaced_after_the_copy_is_reported_not_followed(srv, iso, monkeypatch, swap):
    p = _inbox(iso) / WB; data = p.read_bytes(); h = hashlib.sha256(data).hexdigest()

    def hook():
        p.unlink()
        if swap == "symlink":
            p.symlink_to(iso / "outside/canary.xlsx")
        elif swap == "other_bytes":
            p.write_bytes(_with_member(data, "docProps/x.txt", b"edited after the copy"))
    st, page, op = _confirm_with_hook(srv, iso, monkeypatch, hook)
    canary_h = hashlib.sha256((iso / "outside/canary.xlsx").read_bytes()).hexdigest()
    assert st == 200 and "Copy created" in page, page[-800:]                        # the copy was written: that is not a failed copy
    assert canary_h[:16] not in page and "Your original is unchanged at" not in page
    assert "could not be confirmed unchanged" in page or "changed after the copy was written" in page, page[-800:]
    st_ = X.ApprovalStore(iso / "desk/workbooks/approvals"); assert len(st_.applications()) == 1
    ops = (iso / "desk").rglob("*.jsonl"); _no_canary(*[q.read_bytes() for q in ops])
    p.unlink(missing_ok=True); p.write_bytes(data)                                  # retry with the original back: the same copy, no duplicate
    st, body, op2 = _preview(srv); assert "already created" in body
    st, b = _req(srv, "POST", "/workbook/confirm?lang=fr", {"csrf": srv.csrf, "op": op2}); assert st == 200 and "Copie créée" in b.decode() and h[:16] in b.decode()
    assert len(st_.applications()) == 1 and len([n for n in _out_files(iso) if n.endswith(".xlsx")]) == 1


def test_copy_replaced_after_writing_is_a_verification_failure_not_a_success(srv, iso, monkeypatch):
    out = iso / "desk/workbooks/out"

    def hook():
        c = next(out.glob("*.xlsx")); c.unlink(); c.symlink_to(iso / "outside/canary.xlsx")
    real_confirm = X.confirm_copy

    def confirm(*a, **k):                                                            # the copy is swapped right after it was written and recorded
        r = real_confirm(*a, **k); hook(); return r
    monkeypatch.setattr(X, "confirm_copy", confirm)
    st, body, op = _preview(srv); st, b = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op})
    monkeypatch.setattr(X, "confirm_copy", real_confirm)
    page = b.decode(); _no_canary(b)
    assert st == 409 and "COPY_VERIFY_AFTER_WRITE" in page and "Copy created" not in page, page[-800:]
    _no_canary(*[q.read_bytes() for q in (iso / "desk").rglob("*.jsonl")])
    st_ = X.ApprovalStore(iso / "desk/workbooks/approvals"); n_app = len(st_.applications())
    st, b = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op}); _no_canary(b)       # retry: refused, never a second copy
    assert st == 409 and len(st_.applications()) == n_app and len([n for n in _out_files(iso) if n.endswith(".xlsx")]) == 1


def test_download_handler_does_not_follow_a_link_in_the_copies_folder(srv, iso):
    out = iso / "desk/workbooks/out"; out.mkdir(parents=True, exist_ok=True)
    fake = f"ZZAE__yuclaw_{'a' * 12}__copy-{'b' * 16}.xlsx"; (out / fake).symlink_to(iso / "outside/canary.xlsx")
    st, b = _req(srv, "GET", f"/workbook/copy?company=ZZAE&tid=ZZAE-T1&f={urllib.parse.quote(fake)}&lang=en")
    _no_canary(b); assert st != 200 or not b.startswith(b"PK"), st


def test_valid_confirmation_still_creates_one_usable_copy_and_preserves_the_original(srv, iso):
    p = _inbox(iso) / WB; orig = p.read_bytes()
    st, body, op = _preview(srv); st, b = _req(srv, "POST", "/workbook/confirm?lang=en", {"csrf": srv.csrf, "op": op}); page = b.decode()
    assert st == 200 and "Copy created" in page and "Your original is unchanged at" in page and hashlib.sha256(orig).hexdigest()[:16] in page
    href = re.search(r'href="(/workbook/copy[^"]+)"', page).group(1).replace("&amp;", "&"); st, blob = _req(srv, "GET", href)
    assert st == 200 and blob[:2] == b"PK" and p.read_bytes() == orig
    r = X.ApprovalStore(iso / "desk/workbooks/approvals").applications()[0]; assert hashlib.sha256(blob).hexdigest() == r["copy_sha256"]


def test_cli_confirm_reports_the_original_observation(iso):
    base = [sys.executable, "-m", "v9.delta", "xl-approve", "--desk", str(iso / "desk"), "--company", "ZZAE", "--thesis", "ZZAE-T1", "--workbook", WB]
    o = json.loads(subprocess.run(base, capture_output=True, text=True, timeout=120).stdout)
    w = json.loads(subprocess.run(base + ["--confirm", o["confirmation_code"]], capture_output=True, text=True, timeout=300).stdout)
    assert w["original_after"] == "UNCHANGED" and w["original_sha256_after"] == hashlib.sha256((_inbox(iso) / WB).read_bytes()).hexdigest()


# Codex R03-21 follow-up: pin output directories for the whole write, not just the filename.
def test_output_directory_link_before_confirmation_never_writes_outside(srv, iso):
    st, body, op = _preview(srv); assert op
    out = iso / 'desk/workbooks/out'; out.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(out); out.symlink_to(iso / 'outside', target_is_directory=True)
    before = {p.name: p.read_bytes() for p in (iso / 'outside').iterdir() if p.is_file()}
    st, b = _req(srv, 'POST', '/workbook/confirm?lang=en', {'csrf': srv.csrf, 'op': op})
    assert st == 409 and b'OUTPUT_EXISTS' in b
    assert before == {p.name: p.read_bytes() for p in (iso / 'outside').iterdir() if p.is_file()}
    assert not X.ApprovalStore(iso / 'desk/workbooks/approvals').applications()


def test_output_directory_swapped_during_copy_cannot_redirect_write(srv, iso, monkeypatch):
    st, body, op = _preview(srv); assert op
    out = iso / 'desk/workbooks/out'; moved = iso / 'pinned-original-out'
    before = {p.name: p.read_bytes() for p in (iso / 'outside').iterdir() if p.is_file()}
    real = X._verify_copy; fired = []
    def replace_directory(*a, **kw):
        result = real(*a, **kw)
        if not fired:
            fired.append(True); out.rename(moved); out.symlink_to(iso / 'outside', target_is_directory=True)
        return result
    monkeypatch.setattr(X, '_verify_copy', replace_directory)
    st, b = _req(srv, 'POST', '/workbook/confirm?lang=en', {'csrf': srv.csrf, 'op': op})
    assert fired and st == 409 and b'COPY_VERIFY_AFTER_WRITE' in b
    assert before == {p.name: p.read_bytes() for p in (iso / 'outside').iterdir() if p.is_file()}
    assert not X.ApprovalStore(iso / 'desk/workbooks/approvals').applications()
