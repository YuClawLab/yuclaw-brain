"""Receipts of route tests for the Protection page (R03-37 W05): an append-only file of the workspace, <desk>/protection_receipts.jsonl.

A receipt says what was checked, on which installed build, through which route, with which source modules and archived sources. It is written only by
the explicit command `protection-record`; opening a page never writes one. Nothing is deleted: a receipt that no longer fits the installed software or
its sources stays in the file as history. Who checked is what the receipt says about itself; this module cannot authenticate it."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import pathlib
import re

from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.protection-receipt/1"
FILE = "protection_receipts.jsonl"
FIELDS = {"schema", "observed_at", "build", "checked_by", "checks", "scope", "environment", "limits", "evidence"}
CHECK_FIELDS = {"check", "pass", "route", "modules", "sources", "reuse"}
MAX = 200_000
HERE = pathlib.Path(__file__).resolve().parent


def module_digests(names) -> dict:
    """sha256 of the installed source of each named module of this package; a module that does not exist has no digest."""
    out = {}
    for n in sorted(set(names)):
        p = HERE / f"{n}.py"
        out[n] = hashlib.sha256(p.read_bytes()).hexdigest() if re.fullmatch(r"[a-z0-9_]{1,40}", str(n)) and p.is_file() else None
    return out


def problem(d) -> str | None:
    """Why a receipt cannot be interpreted, or None."""
    if not isinstance(d, dict) or set(d) - FIELDS - {"prev", "digest"}:
        return "unknown fields"
    cs = d.get("checks")
    if not isinstance(cs, list) or not cs:
        return "expected {checks: [{check, pass, route}]}"
    for c in cs:
        if not isinstance(c, dict) or set(c) - CHECK_FIELDS or not isinstance(c.get("check"), str) or not isinstance(c.get("pass"), bool):
            return "a check needs its name and a true or false result"
        if not isinstance(c.get("modules", {}), dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in c.get("modules", {}).items()) or not isinstance(c.get("sources", []), list) or not all(isinstance(x, str) for x in c.get("sources", [])):
            return "modules are {name: sha256} and sources a list of sha256"
        if any(k in c and not isinstance(c[k], str) for k in ("route", "reuse")):
            return "route and reuse are text"
    return None


def record(desk_root, receipt: dict) -> dict:
    """Append one receipt. An identical repeat of the last one writes nothing."""
    why = problem(receipt) or (None if receipt.get("schema") == SCHEMA else f"schema must be {SCHEMA}")
    if why is None and not (isinstance(receipt.get("build"), dict) and receipt["build"].get("record_sha256") and isinstance(receipt.get("observed_at"), str)):
        why = "a receipt names the installed build (build.record_sha256) and when it was observed"
    if why:
        raise DeltaRefusal("PROTECTION_RECEIPT", why + "; nothing was written")
    if len(json.dumps(receipt).encode()) > MAX:
        raise DeltaRefusal("PROTECTION_RECEIPT", "too large; nothing was written")
    path = pathlib.Path(desk_root) / FILE; body = {k: v for k, v in receipt.items() if k not in ("prev", "digest")}
    from v9.delta import history_presence as HP
    HP.check(path)                                                         # R0340-HIST-01: O_CREAT below would otherwise start a replacement for a deleted file
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+", encoding="utf-8") as f:
        from v9.delta import jsonl_tail as JT
        fcntl.flock(f, fcntl.LOCK_EX)
        st_, why_ = parse(path.read_bytes())                                  # R0339-WB-JOURNAL: never append a receipt to a file that cannot be read as a chain
        if st_ != "OK":
            raise DeltaRefusal("PROTECTION_RECEIPT", f"the receipt file cannot be read ({why_}); nothing was written and the file is kept as it is")
        JT.seal(path)                                                          # R0338-IR-08: a torn last line is moved aside, never appended onto
        f.seek(0); lines = [x for x in JT.split(f.read()) if x.strip()]; last = json.loads(lines[-1]) if lines else {}     # R0338-IR-02: "\n" lines only
        if {k: v for k, v in last.items() if k not in ("prev", "digest")} == body:
            return {"state": "ALREADY_RECORDED", "receipts": len(lines)}
        rec = dict(body, prev=last.get("digest", "0" * 64)); rec["digest"] = hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()
        f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())
    return {"state": "RECORDED", "receipts": len(lines) + 1}


def parse(data: bytes):
    """("OK", [receipts]) or ("MALFORMED", reason). A broken chain or line makes the whole file unusable as support."""
    from v9.delta import jsonl_tail as JT
    out = []; prev = "0" * 64
    try:
        if data and not data.endswith(b"\n"):                               # R0338-IR-08: an interrupted append (no final newline) that is not a whole record is not read;
            try:                                                           # R0339-WB-JOURNAL: decided on bytes, so a write killed inside a multibyte character
                json.loads(data[data.rfind(b"\n") + 1:])                    # no longer makes every earlier receipt unreadable
            except ValueError:
                data = data[:data.rfind(b"\n") + 1]
        text = data.decode("utf-8"); lines = JT.split(text)
        for line in lines:
            if line.strip():
                r = json.loads(line)
                if r.get("prev") != prev or r.get("digest") != hashlib.sha256(json.dumps({k: v for k, v in r.items() if k != "digest"}, sort_keys=True).encode()).hexdigest():
                    return "MALFORMED", "the receipt file was changed outside the product"
                prev = r["digest"]; out.append(r)
    except (UnicodeDecodeError, ValueError, AttributeError):
        return "MALFORMED", "a receipt line cannot be read"
    return "OK", out
