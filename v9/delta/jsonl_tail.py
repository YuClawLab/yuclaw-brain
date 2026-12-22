"""R03-38 W11 (R0338-TORN-01): an append killed part-way leaves a last line with no newline that is not a whole record.

Readers ignore exactly that last line; the next writer, under its own store lock, moves the partial bytes to a quarantine file beside
the journal and continues. Nothing else is skipped: a damaged line anywhere else is still refused (or read) exactly as each store did
before, so the content and digests of an undamaged journal are unchanged. (The research store has done this since R03-14.)

R0338-IR-02: a record is one "\n"-terminated line. str.splitlines() also breaks on U+2028, U+2029, U+0085, \x0b, \x0c and \x1c-\x1e,
which a stored text may hold raw (records are written with ensure_ascii=False), so one such note made the whole journal unreadable.
Every journal reader splits on "\n" only (split()). Records are written exactly as before.
R0338-IR-06: interrupted bytes moved aside get a name of their own (content digest, exclusive create): never overwritten.
R0339-WB-JOURNAL: a damaged committed line (anywhere but an interrupted last line) is a typed refusal (JOURNAL_DAMAGED, with its line number),
never a skipped record and never an untyped error; a line that is valid JSON but not a record object is damaged too, last or not; seal() refuses
to append to a journal whose committed lines cannot all be read (nothing is written over damage); bytes that are not UTF-8 in the committed
part are a typed refusal; an interrupted last line is cut on bytes before decoding, so a write killed inside a multibyte character no
longer makes the earlier records unreadable."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib


def torn_tail(path) -> dict | None:
    p = pathlib.Path(path)
    if not p.exists():
        return None
    b = p.read_bytes()
    if not b or b.endswith(b"\n"):
        return None
    off = b.rfind(b"\n") + 1
    try:
        json.loads(b[off:]); whole = True
    except ValueError:
        whole = False
    return {"offset": off, "bytes": len(b) - off, "whole": whole}


def split(text: str) -> list[str]:
    """The lines of a journal text, split on "\n" only (a trailing "\r" is dropped as str.splitlines() did; no empty last line)."""
    if not text:
        return []
    out = text.split("\n")
    if out[-1] == "":
        out.pop()
    return [x[:-1] if x.endswith("\r") else x for x in out]


def damaged(name: str, n: int, what: str = "is not a whole record"):
    from v9.delta.contracts import DeltaRefusal
    return DeltaRefusal("JOURNAL_DAMAGED", f"{name}: record line {n} {what}; nothing was skipped or written and the journal is kept as it is")


def record_of(line: str, n: int, name: str) -> dict:
    """One committed line as a record object, or JOURNAL_DAMAGED (never skipped)."""
    try:
        r = json.loads(line)
    except ValueError:
        r = None
    if not isinstance(r, dict):
        raise damaged(name, n)
    return r


def records(path) -> list[dict]:
    """Every whole record of an append-only journal (blank lines skipped, a torn last line ignored, any other unreadable line refused)."""
    p = pathlib.Path(path)
    return [record_of(x, i + 1, p.name) for i, x in enumerate(lines(p)) if x.strip()]


def quarantine(path, offset: int, data: bytes, stamp: str | None = None) -> pathlib.Path:
    """Keep interrupted bytes beside the journal under a name no other quarantine file has (never overwritten)."""
    p = pathlib.Path(path)
    stamp = stamp or datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = f"{p.name}.interrupted-{stamp}-{offset}-{hashlib.sha256(data).hexdigest()[:12]}"
    for n in range(1, 10_000):
        q = p.parent / (base if n == 1 else f"{base}-{n}")
        try:
            with open(q, "xb") as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
            return q
        except FileExistsError:
            continue
    raise OSError(f"no free quarantine name beside {p.name}")


def lines(path) -> list[str]:
    """The journal's lines without a torn last line (UTF-8)."""
    p = pathlib.Path(path)
    from v9.delta import history_presence as HP
    HP.check(p)                                                           # R0340-HIST-01: an interrupted-save copy shows saved records this file no longer has
    if not p.exists():
        return []
    b = p.read_bytes(); t = torn_tail(p)
    if t and not t["whole"]:
        b = b[:t["offset"]]
    try:
        return split(b.decode("utf-8"))
    except UnicodeDecodeError as exc:                                     # R0339-WB-JOURNAL: typed, with the line it is on
        raise damaged(p.name, b[:exc.start].count(b"\n") + 1, "is not UTF-8 text") from None


def seal(path) -> dict | None:
    """Before an append, under the caller's lock: end a whole last line, or move a partial one aside (never deleted)."""
    p = pathlib.Path(path)
    from v9.delta import history_presence as HP
    HP.check(p)                                                           # R0340-HIST-01: never start a replacement for a journal that is shown to have existed
    if p.exists():
        records(p)                                                        # R0339-WB-JOURNAL: never append to a journal with a damaged committed line
    t = torn_tail(p)
    if t is None:
        return None
    if t["whole"]:
        with open(p, "ab") as f:
            f.write(b"\n")
    else:
        quarantine(p, t["offset"], p.read_bytes()[t["offset"]:]); os.truncate(p, t["offset"])
    return t
