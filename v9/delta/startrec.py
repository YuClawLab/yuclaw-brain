"""How this server was started, and what a workspace asks for at start (R03-52 xp: XP-START-KIND-01 for FN-01, XP-PRIVATE-DEFAULT-01 for
owner item G3.OUTBOUND-DEFAULT).

Four things are kept apart and shown on AI Protection:
  requested   what the start asked for: the default profile, or the private profile / outbound lock, and BY WHAT (command line,
              environment, this workspace's start setting, nothing);
  effective   what is actually in force in this running server (from the lock's own live self-check and the reader's last check);
  refused     an earlier start that was refused (kept in the workspace's start record, so the next ordinary start can say so; a refused
              private start never falls back by itself and is never shown as private);
  setting     the workspace's own start setting (desk/START_DEFAULTS.json), written only when a NEW synthetic installation is created with
              `practice-init --private-by-default`. The release default is unchanged: a workspace without the file starts as before.

Stored formats are new (nothing older changes): desk/START_DEFAULTS.json (yuclaw.start-defaults/1) and desk/START_RECORD.json
(yuclaw.start-record/1, the last RECORD_KEEP REFUSED attempts, path-free reasons, atomic replace; written only when a start is refused —
a successful start writes nothing into the workspace). An unreadable start setting refuses the start
(START_DEFAULTS_UNREADABLE) rather than guessing a profile."""
from __future__ import annotations

import copy
import datetime
import json
import os
import pathlib
import re
import threading

from v9.delta.contracts import DeltaRefusal

DEFAULTS_SCHEMA = "yuclaw.start-defaults/1"
RECORD_SCHEMA = "yuclaw.start-record/1"
DEFAULTS_FILE = "START_DEFAULTS.json"
RECORD_FILE = "START_RECORD.json"
RECORD_KEEP = 20
MAX_BYTES = 64 * 1024
BY = ("COMMAND_LINE", "ENVIRONMENT", "WORKSPACE_SETTING", "NONE")
_lock = threading.Lock()
CURRENT: dict = {}


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path: pathlib.Path):
    """Bounded regular-file read without following a link; None when absent; ValueError when unreadable as a JSON object."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ValueError(f"cannot be opened ({exc.strerror})") from None
    try:
        st = os.fstat(fd)
        if not (st.st_mode & 0o170000 == 0o100000) or st.st_size > MAX_BYTES:
            raise ValueError("not a small regular file")
        raw = os.read(fd, MAX_BYTES + 1)
    finally:
        os.close(fd)
    try:
        v = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("not readable JSON") from None
    if not isinstance(v, dict):
        raise ValueError("not a JSON object")
    return v


def workspace_default(desk_dir) -> dict | None:
    """The workspace's start setting, or None when it has none. Raises DeltaRefusal(START_DEFAULTS_UNREADABLE) when the file exists but
    is not exactly a valid setting (the start is refused; nothing is assumed)."""
    if not desk_dir:
        return None
    from v9.delta import netlock as NL
    try:
        v = _read_json(pathlib.Path(desk_dir) / DEFAULTS_FILE)
        if v is None:
            return None
        if v.get("schema") != DEFAULTS_SCHEMA or v.get("default_profile") not in NL.PROFILES or set(v) - {"schema", "default_profile", "set_at", "set_by"}:
            raise ValueError("not a valid start setting")
    except ValueError as exc:
        raise DeltaRefusal("START_DEFAULTS_UNREADABLE", f"this workspace's start setting ({DEFAULTS_FILE} in its desk folder) is {exc}; nothing was started. "
                           "Restore it, or remove it to use the ordinary default, or start with an explicit --profile") from None
    return {"profile": v["default_profile"], "set_at": str(v.get("set_at") or "")[:40], "set_by": str(v.get("set_by") or "")[:80]}


def write_default(desk_dir, profile: str, set_by: str) -> dict:
    """Write the start setting of a NEW workspace (practice-init --private-by-default). Never overwrites an existing setting."""
    from v9.delta import netlock as NL
    if profile not in NL.PROFILES:
        raise DeltaRefusal("PROFILE_UNKNOWN", f"unknown profile {profile!r}")
    p = pathlib.Path(desk_dir) / DEFAULTS_FILE
    rec = {"schema": DEFAULTS_SCHEMA, "default_profile": profile, "set_at": _now(), "set_by": set_by[:80]}
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False)
    return {"profile": profile, "set_at": rec["set_at"], "set_by": rec["set_by"]}


def resolve(flag_profile: str | None, egress_lock_flag, desk_dir) -> dict:
    """What this start asks for, and by what. The command line wins, then YUCLAW_PROFILE, then the workspace setting; otherwise the
    ordinary default. YUCLAW_EGRESS_LOCK=1 / --egress-lock ask for the lock in the default profile."""
    ws = workspace_default(desk_dir)
    if flag_profile is not None:
        prof, by = flag_profile, "COMMAND_LINE"
    elif os.environ.get("YUCLAW_PROFILE"):
        prof, by = os.environ["YUCLAW_PROFILE"], "ENVIRONMENT"
    elif ws is not None:
        prof, by = ws["profile"], "WORKSPACE_SETTING"
    else:
        prof, by = "default", "NONE"
    lock_by = "COMMAND_LINE" if egress_lock_flag else ("ENVIRONMENT" if os.environ.get("YUCLAW_EGRESS_LOCK") == "1" else None)
    return {"requested_profile": prof, "requested_by": by, "egress_lock_requested_by": lock_by, "workspace_default": ws}


def _safe_reason(msg: str) -> str:
    s = re.sub(r"(?:[A-Za-z]:)?(?:/|\\)[^\s'\"(),;]+", "[path]", str(msg or ""))
    return s[:300]


def _append(desk_dir, entry: dict):
    if not desk_dir:
        return
    d = pathlib.Path(desk_dir)
    try:
        cur = _read_json(d / RECORD_FILE)
    except ValueError:
        cur = None                                                                 # an unreadable record is replaced, never merged
    atts = [a for a in ((cur or {}).get("attempts") or []) if isinstance(a, dict)][-(RECORD_KEEP - 1):] if isinstance(cur, dict) and cur.get("schema") == RECORD_SCHEMA else []
    out = {"schema": RECORD_SCHEMA, "attempts": atts + [entry]}
    tmp = d / f".{RECORD_FILE}.{os.getpid()}.tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
        os.replace(tmp, d / RECORD_FILE)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def begin(req: dict, desk_dir) -> None:
    with _lock:
        CURRENT.clear(); CURRENT.update(copy.deepcopy(req) | {"desk": str(desk_dir) if desk_dir else None, "outcome": "STARTING", "at": _now()})


def started(effective: dict) -> dict:
    """Record the effective state of THIS start (memory only; nothing is written into the workspace)."""
    with _lock:
        locked = bool(effective.get("locked")); prof = CURRENT.get("requested_profile") or "default"
        outcome = "PRIVATE_EFFECTIVE" if prof == "private" and locked else ("LOCKED_EFFECTIVE" if locked else "ORDINARY")
        CURRENT.update({"outcome": outcome, "effective": copy.deepcopy(effective), "started_at": _now()})
        entry = {"at": CURRENT["started_at"], "requested_profile": prof, "requested_by": CURRENT.get("requested_by"), "egress_lock_requested_by": CURRENT.get("egress_lock_requested_by"),
                 "outcome": outcome, "code": None, "reason": None}
        CURRENT["started_entry"] = entry
    # R03-52 xp (suite on 1fa209df, test_v10_r0321_recovery): a SUCCESSFUL start writes nothing into the workspace (starting and reading
    # never rewrite the desk); it is kept in memory only. Only a refused start is written, so the next start can say so.
    return current()


def refused(code: str, msg: str, req: dict | None = None, desk_dir=None) -> None:
    """Record a refused start (path-free reason) in the workspace's start record. Nothing else is written; the refusal is then raised."""
    with _lock:
        r = req or CURRENT
        entry = {"at": _now(), "requested_profile": r.get("requested_profile"), "requested_by": r.get("requested_by"), "egress_lock_requested_by": r.get("egress_lock_requested_by"),
                 "outcome": "REFUSED", "code": str(code)[:60], "reason": _safe_reason(msg)}
        desk = desk_dir if desk_dir is not None else CURRENT.get("desk")
        CURRENT.update({"outcome": "REFUSED"}) if not req else None
    _append(desk, entry)


def current() -> dict:
    with _lock:
        return copy.deepcopy(CURRENT)


def history(desk_dir) -> dict:
    """The workspace's start record (read only, bounded): {"state": OK|MISSING|UNREADABLE, "attempts": [...]}."""
    try:
        v = _read_json(pathlib.Path(desk_dir) / RECORD_FILE)
    except ValueError:
        return {"state": "UNREADABLE", "attempts": []}
    if v is None:
        return {"state": "MISSING", "attempts": []}
    if v.get("schema") != RECORD_SCHEMA or not isinstance(v.get("attempts"), list):
        return {"state": "UNREADABLE", "attempts": []}
    return {"state": "OK", "attempts": [a for a in v["attempts"] if isinstance(a, dict)][-RECORD_KEEP:]}


def last_refused(desk_dir) -> dict | None:
    """The most recent refused start that came AFTER the last successful start before this one (i.e. what happened just before this
    session), or None."""
    atts = history(desk_dir)["attempts"]; cur = current()
    me = cur.get("started_at")
    prior = [a for a in atts if a.get("at") and (me is None or str(a["at"]) <= str(me))]
    if prior and prior[-1].get("outcome") != "REFUSED" and prior[-1].get("at") == me:
        prior = prior[:-1]                                                         # this start's own entry
    last = None
    for a in reversed(prior):
        if a.get("outcome") == "REFUSED":
            last = a; break
        break
    return copy.deepcopy(last) if last else None
