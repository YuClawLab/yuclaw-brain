"""Chronology of sources and observations (V10 R03-12 W8). Time fields stay separate: reporting period, publication or filing availability,
retrieval, derivative creation and research cutoff. A diagnostic is a new versioned record and never changes a case, a cutoff or an earlier audit.

Eligibility needs publication evidence. A period label, a retrieval time or a file date never stands in for it. A date without a time is not ordered
against a timestamp on the same day. Relationships between documents come from recorded evidence or are labelled as a draft hypothesis."""
from __future__ import annotations

import datetime as _dt
import re as _re

SCHEMA = "yuclaw.chronology-diagnostic/1"
DIAGNOSTIC_VERSION = 1
RELATIONS = ("DUPLICATE_COPY", "AMENDMENT", "RESTATEMENT", "LATER_COMPARATIVE", "NEW_PERIOD_DISCLOSURE", "RELATIONSHIP_UNKNOWN")
WHY = {"ELIGIBLE": "PUBLIC_BY_THE_CUTOFF", "NOT_YET_PUBLIC": "LATER_EVIDENCE", "AVAILABILITY_UNKNOWN": "UNAVAILABLE_OR_AMBIGUOUS_PUBLICATION_EVIDENCE"}
# R03-52 xr (L-CHRONO-CONSISTENCY, MASTER §6/§9): a publication recorded as a DATE with no time on a bare-date cutoff's own day. The
# owner rule G6.SAME-DAY-SOURCE (UTC calendar day vs time unknown) is NOT decided. eligibility() read it as the whole UTC day (ELIGIBLE)
# while srcrev.availability() read it as time unknown (UNKNOWN), and neither page said so. Every read-time surface now applies the
# conservative reading (not known at the cutoff) and names both readings and the open owner rule; nothing stored is rewritten. The
# case cutoff audit (chronology.case_cutoff_audit, may_be_after) is digest-bound inside stored comparisons and is not changed here:
# it states its own reading in chronology.AUDIT_SAME_DAY_READING.
SAME_DAY_RULE = "G6.SAME-DAY-SOURCE"


def owner_rule() -> dict:
    """The open owner rule this answer depends on (a fresh dict: callers may add to it)."""
    return {"id": SAME_DAY_RULE, "decision": None, "applied": "TIME_UNKNOWN"}


def _has_time(s) -> bool:
    return isinstance(s, str) and "T" in s


# R03-42 wc (R0342-WC-CHRONO-01/-02): one reading of a recorded time for every cutoff comparison. Text comparison ordered
# '23:59:59.5Z' before '23:59:59Z' and compared offsets by their local wall-clock text; Python 3.10 could not read a fraction that
# is not 3 or 6 digits. An instant is read exactly (offset applied, a fraction beyond microseconds rounded UP, so 'after the
# cutoff' is never lost); a minute-precision time is the minute it names (12:00Z is 12:00:00..12:00:59, as srcrev already read it).
_INSTANT_RE = _re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})$")
_DATE_RE = _re.compile(r"^\d{4}-\d{2}-\d{2}$")
UTC = _dt.timezone.utc


def utc_instant(text) -> "_dt.datetime | None":
    """The UTC instant a recorded time text names (its first moment), or None when the text is not an instant with Z or an offset.
    Same answer on every supported Python (no datetime.fromisoformat)."""
    m = _INSTANT_RE.match(text) if isinstance(text, str) else None
    if not m:
        return None
    y, mo, d, h, mi, s_, frac, z = m.groups()
    try:
        t = _dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(s_ or 0), tzinfo=UTC)
    except ValueError:                                                     # 30 February, hour 24: not a time
        return None
    if frac:
        us = int((frac + "000000")[:6]) + (1 if frac[6:].strip("0") else 0)
        t += _dt.timedelta(microseconds=us)
    if z != "Z":
        sign = 1 if z[0] == "+" else -1; oh, om = int(z[1:3]), int(z[4:6])
        if oh > 23 or om > 59:
            return None
        t -= sign * _dt.timedelta(hours=oh, minutes=om)
    return t


def instant_bounds(text) -> "tuple | None":
    """(earliest, latest) UTC instant a recorded time can be: equal for a time with seconds; 59 seconds apart for a minute-precision time."""
    t = utc_instant(text)
    if t is None:
        return None
    return t, t + (_dt.timedelta(seconds=59) if _INSTANT_RE.match(text).group(6) is None else _dt.timedelta(0))


def real_date(text) -> bool:
    if not (isinstance(text, str) and _DATE_RE.match(text)):
        return False
    try:
        _dt.date.fromisoformat(text); return True
    except ValueError:
        return False


def after(ts, cutoff) -> "bool | None":
    """Is a recorded time later than a cutoff? A bare-date cutoff covers its whole UTC day; a bare-date time is that UTC day (unchanged rule).
    None when either side cannot be read; the caller decides what an unreadable time means (it is never 'not after' by text order)."""
    def lo_hi(x, end_of_day):
        if real_date(x):
            d0 = _dt.datetime.fromisoformat(x + "T00:00:00").replace(tzinfo=UTC)
            return (d0, d0 + _dt.timedelta(days=1) - _dt.timedelta(microseconds=1)) if end_of_day else (d0, d0)
        return instant_bounds(x)
    c = lo_hi(cutoff, True); t = lo_hi(ts, False)
    if c is None or t is None:
        return None
    return t[0] > c[1]


def may_be_after(ts, cutoff) -> "bool | None":
    """R03-42 IR42-02: for an audit that must not miss a late citation. True when the recorded time is not established to be at or
    before the cutoff: its LATEST reading (a bare date = the end of its UTC day; a minute-precision time = its last second) is later
    than the cutoff's EARLIEST reading (a bare-date cutoff = the end of its UTC day, as it always was; a minute-precision cutoff = its
    first second). A time that overlaps the cutoff is flagged, as eligibility() answers AVAILABILITY_UNKNOWN for it. None when unreadable."""
    def lo_hi(x):
        if real_date(x):
            d0 = _dt.datetime.fromisoformat(x + "T00:00:00").replace(tzinfo=UTC); e = d0 + _dt.timedelta(days=1) - _dt.timedelta(microseconds=1)
            return e, e
        return instant_bounds(x)
    c = lo_hi(cutoff); t = lo_hi(ts)
    if c is None or t is None:
        return None
    return t[1] > c[0]


def cutoff_later(a, b) -> "bool | None":
    """R03-43 xa (IR42-09): is information cutoff `a` later than cutoff `b`? Each cutoff is the LAST moment it covers (a bare date: the end
    of its UTC day; a minute-precision time: its last second), read as UTC instants. None when either cannot be read."""
    def end(x):
        if real_date(x):
            return _dt.datetime.fromisoformat(x + "T00:00:00").replace(tzinfo=UTC) + _dt.timedelta(days=1) - _dt.timedelta(microseconds=1)
        b_ = instant_bounds(x)
        return b_[1] if b_ else None
    ea, eb = end(str(a)), end(str(b))
    if ea is None or eb is None:
        return None
    return ea > eb


def later_than(ts, cutoff) -> bool:
    """R03-42 wc: after() with the earlier text comparison kept only for a time or cutoff that cannot be read (unchanged there)."""
    a_ = after(ts, cutoff)
    return (str(ts) > str(cutoff)) if a_ is None else a_


def eligibility(*, cutoff: str, published: str | None, precision: str | None = None, period_end: str | None = None, retrieved: str | None = None, derivative_created: str | None = None) -> dict:
    """ELIGIBLE, NOT_YET_PUBLIC or AVAILABILITY_UNKNOWN for one source at one cutoff, keeping every time field as stated."""
    rec = {"schema": SCHEMA, "diagnostic_version": DIAGNOSTIC_VERSION, "cutoff": cutoff, "period_end": period_end, "published": published, "publication_precision": precision or (None if not published else ("TIMESTAMP" if _has_time(published) else "DATE")), "retrieved": retrieved, "derivative_created": derivative_created}
    if not published:
        return rec | {"state": "AVAILABILITY_UNKNOWN", "reason": "NO_PUBLICATION_EVIDENCE", "message": WHY["AVAILABILITY_UNKNOWN"]}
    if precision == "DATE" and _has_time(published) and real_date(published[:10]):
        published = published[:10]                                         # a stated DATE precision keeps its date reading
    pb, cb = instant_bounds(published), instant_bounds(cutoff)
    if pb is None and not real_date(published):                            # R03-42 wc: unreadable text is not a date and never eligible
        return rec | {"state": "AVAILABILITY_UNKNOWN", "reason": "UNREADABLE_PUBLICATION_TIME", "message": WHY["AVAILABILITY_UNKNOWN"]}
    if cb is None and not real_date(cutoff):
        return rec | {"state": "AVAILABILITY_UNKNOWN", "reason": "UNREADABLE_CUTOFF", "message": WHY["AVAILABILITY_UNKNOWN"]}
    if pb or cb:                                                           # R03-42 wc: instants compared in UTC, exactly (offsets, fractions)
        if pb and cb:
            st = "ELIGIBLE" if pb[1] <= cb[0] else "NOT_YET_PUBLIC" if pb[0] > cb[1] else None
            if st is None:
                return rec | {"state": "AVAILABILITY_UNKNOWN", "reason": "PUBLICATION_TIME_OVERLAPS_THE_CUTOFF", "message": WHY["AVAILABILITY_UNKNOWN"]}
            return rec | {"state": st, "reason": None, "message": WHY[st]}
        if pb:                                                             # an instant against a date cutoff (the whole UTC day)
            st = "ELIGIBLE" if pb[1].date().isoformat() <= cutoff else "NOT_YET_PUBLIC" if pb[0].date().isoformat() > cutoff else None
            if st is None:
                return rec | {"state": "AVAILABILITY_UNKNOWN", "reason": "PUBLICATION_TIME_OVERLAPS_THE_CUTOFF", "message": WHY["AVAILABILITY_UNKNOWN"]}
            return rec | {"state": st, "reason": None, "message": WHY[st]}
        cday = cb[0].date().isoformat()                                    # a date against an instant cutoff: compared with the cutoff's UTC day
        if published < cday:
            return rec | {"state": "ELIGIBLE", "reason": None, "message": WHY["ELIGIBLE"]}
        if published > cday:
            return rec | {"state": "NOT_YET_PUBLIC", "reason": None, "message": WHY["NOT_YET_PUBLIC"]}
        return rec | {"state": "AVAILABILITY_UNKNOWN", "reason": "SAME_DAY_WITHOUT_TIME_PRECISION", "message": WHY["AVAILABILITY_UNKNOWN"]}
    pday, cday = published[:10], cutoff[:10]; date_only = rec["publication_precision"] == "DATE" or not _has_time(published)
    if pday < cday:
        st = "ELIGIBLE"
    elif pday > cday:
        st = "NOT_YET_PUBLIC"
    elif date_only and _has_time(cutoff):
        return rec | {"state": "AVAILABILITY_UNKNOWN", "reason": "SAME_DAY_WITHOUT_TIME_PRECISION", "message": WHY["AVAILABILITY_UNKNOWN"]}
    elif date_only:                                                        # R03-52 xr: a bare date on a bare-date cutoff's day (owner rule open)
        return rec | {"state": "AVAILABILITY_UNKNOWN", "reason": "SAME_DAY_WITHOUT_TIME_PRECISION", "message": WHY["AVAILABILITY_UNKNOWN"],
                      "readings": {"UTC_CALENDAR_DAY": "ELIGIBLE", "TIME_UNKNOWN": "AVAILABILITY_UNKNOWN"}, "owner_rule": owner_rule()}
    elif not _has_time(cutoff):
        st = "ELIGIBLE"
    else:
        st = "ELIGIBLE" if published <= cutoff else "NOT_YET_PUBLIC"
    return rec | {"state": st, "reason": None, "message": WHY[st]}


def relate(a: dict, b: dict, *, declared: dict | None = None, hypothesis: str | None = None) -> dict:
    """How document b relates to earlier document a. Observed from identical bytes or a recorded form; declared with its citation; otherwise unknown or a labelled hypothesis."""
    out = {"schema": SCHEMA + "#relation", "diagnostic_version": DIAGNOSTIC_VERSION, "a": a.get("sha256") or a.get("id"), "b": b.get("sha256") or b.get("id")}
    if a.get("sha256") and a.get("sha256") == b.get("sha256"):
        return out | {"relationship": "DUPLICATE_COPY", "basis": "OBSERVED_IDENTICAL_BYTES"}
    if str(b.get("form") or "").endswith("/A"):
        return out | {"relationship": "AMENDMENT", "basis": "OBSERVED_RECORDED_FORM", "amends": declared.get("amends") if declared else None}
    if declared:
        if declared.get("relationship") not in RELATIONS or not declared.get("citation"):
            return out | {"relationship": "RELATIONSHIP_UNKNOWN", "basis": "DECLARATION_WITHOUT_A_CITATION_IS_NOT_USED"}
        return out | {"relationship": declared["relationship"], "basis": "DECLARED_WITH_CITATION", "citation": declared["citation"]}
    if hypothesis:
        return out | {"relationship": "RELATIONSHIP_UNKNOWN", "basis": "DRAFT_HYPOTHESIS", "hypothesis": hypothesis}
    if b.get("period_end") and a.get("period_end") and b["period_end"] > a["period_end"]:
        return out | {"relationship": "NEW_PERIOD_DISCLOSURE", "basis": "OBSERVED_LATER_REPORTING_PERIOD"}
    return out | {"relationship": "RELATIONSHIP_UNKNOWN", "basis": "NO_RECORDED_EVIDENCE"}


def as_of(series: list, cutoff: str) -> dict:
    """The historical view: only documents available at the cutoff. Later documents are named as excluded, never mixed in."""
    rows = [dict(d, chronology=eligibility(cutoff=cutoff, published=d.get("published"), precision=d.get("precision"), period_end=d.get("period_end"), retrieved=d.get("retrieved"))) for d in series]
    admitted = [r for r in rows if r["chronology"]["state"] == "ELIGIBLE"]
    latest = {}
    for r in sorted(admitted, key=lambda x: str(x.get("published"))):
        latest[(r.get("metric"), r.get("period_end"))] = r
    return {"view": "AS_OF", "cutoff": cutoff, "answer": {f"{k[0]}|{k[1]}": v.get("value") for k, v in latest.items()}, "admitted": [r["id"] for r in admitted], "not_available": [{"id": r["id"], "state": r["chronology"]["state"]} for r in rows if r["chronology"]["state"] != "ELIGIBLE"]}


def current_view(series: list, relations: list | None = None) -> dict:
    """The present view, labelled as such. A restatement is shown beside the original; neither is rewritten."""
    latest = {}; history = {}
    for r in sorted(series, key=lambda x: str(x.get("published"))):
        k = (r.get("metric"), r.get("period_end")); history.setdefault(k, []).append({"id": r["id"], "value": r.get("value"), "published": r.get("published")}); latest[k] = r
    return {"view": "CURRENT", "answer": {f"{k[0]}|{k[1]}": v.get("value") for k, v in latest.items()}, "history": {f"{k[0]}|{k[1]}": v for k, v in history.items() if len(v) > 1}, "relations": relations or []}
