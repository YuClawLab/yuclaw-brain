"""One availability rule for every as-of question.

Time fields mean different things and are never interchanged:
  period        what the value is about (reporting period, or the legal/economic effective date of a term). A future
                maturity (period end 2032-11-01) is valid as soon as the term itself was public.
  available_at  when the information became PUBLIC (filing acceptance, release time). For a DERIVED value it can be no
                earlier than the latest available_at of everything it was derived from (recursively).
  observed_at   when YUCLAW retrieved the source or performed the derivation.
  recorded_at   when the journal event was written.

Precision: an available_at at 00:00:00Z whose source publication time is UNKNOWN has DATE precision; for cutoff
comparisons it counts as available at the END of that UTC day (it cannot be shown to precede the cutoff earlier).
A fact is eligible for a cutoff only if its effective availability (own and all inputs, with precision) is <= cutoff and
every input exists. Unknown inputs make the derived value ineligible, never silently eligible."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from v9.delta.store import current

FMT = "%Y-%m-%dT%H:%M:%SZ"


def _p(ts: str) -> datetime:
    return datetime.strptime(ts, FMT).replace(tzinfo=timezone.utc)


def _f(dt: datetime) -> str:
    return dt.strftime(FMT)


def comparable(fact: dict, sources: dict | None = None) -> tuple[str, str]:
    """(comparable timestamp, precision). DATE precision moves to 23:59:59 of that day."""
    ts = fact["available_at"]; src = (sources or {}).get(fact.get("source_id"), {})
    if ts.endswith("T00:00:00Z") and src.get("published_at_status", "UNKNOWN") != "OBSERVED":
        return _f(_p(ts) + timedelta(days=1) - timedelta(seconds=1)), "DATE"
    return ts, "TIMESTAMP"


def effective(facts: dict, fact_id: str, sources: dict | None = None, _stack=()) -> dict:
    """{'available': comparable ts or None, 'binding': fact id that sets it, 'missing': [...], 'precision': ...}"""
    if fact_id in _stack:
        return {"available": None, "binding": None, "missing": [f"cycle at {fact_id}"], "precision": None}
    f = facts.get(fact_id)
    if f is None:
        return {"available": None, "binding": None, "missing": [fact_id], "precision": None}
    own, prec = comparable(f, sources); best = {"available": own, "binding": fact_id, "missing": [], "precision": prec}
    for d in f.get("derived_from") or []:
        e = effective(facts, d, sources, _stack + (fact_id,))
        best["missing"] += e["missing"]
        if e["available"] and e["available"] > best["available"]:
            best.update(available=e["available"], binding=e["binding"], precision=e["precision"])
    if best["missing"]:
        best["available"] = None
    return best


def violations(fact_records: list[dict], source_records: list[dict] | None = None) -> list[dict]:
    """Current DERIVED facts whose recorded available_at precedes an input's availability."""
    facts = {f["fact_id"]: f for f in fact_records}; srcs = {s["source_id"]: s for s in (source_records or [])}; out = []
    for f in current(fact_records, "fact_id"):
        if not f.get("derived_from"):
            continue
        e = effective(facts, f["fact_id"], srcs); own, _ = comparable(f, srcs)
        if e["available"] is None or e["available"] > own:
            out.append({"fact_id": f["fact_id"], "recorded_available_at": f["available_at"], "effective_available": e["available"], "binding_input": e["binding"], "missing": e["missing"]})
    return out


def _same_day(e: dict, cutoff: str) -> bool:
    """R03-52 xr (L-CHRONO-CONSISTENCY): the binding availability is a DATE (time unknown) on the cutoff's own UTC day. Read as the whole
    UTC day it would be eligible; with its time unknown it is not established at the cutoff. Owner rule G6.SAME-DAY-SOURCE is open, so the
    information set takes the conservative reading (as srcrev.availability and source_chrono.eligibility do) and same_day_unknown() names it."""
    return e.get("precision") == "DATE" and bool(e.get("available")) and e["available"][:10] == str(cutoff)[:10]


def eligible(fact_records: list[dict], cutoff: str, source_records: list[dict] | None = None) -> list[dict]:
    """The information set at `cutoff`: current (non-superseded) facts whose effective availability is <= cutoff (a DATE-precision
    availability on the cutoff's own day is not established: see same_day_unknown)."""
    facts = {f["fact_id"]: f for f in fact_records}; srcs = {s["source_id"]: s for s in (source_records or [])}
    return [f for f in current(fact_records, "fact_id") if (e := effective(facts, f["fact_id"], srcs))["available"] and e["available"] <= cutoff and not _same_day(e, cutoff)]


def same_day_unknown(fact_records: list[dict], cutoff: str, source_records: list[dict] | None = None) -> list[dict]:
    """The facts left out of eligible() only because their availability is a date without a time on the cutoff's day, with both readings."""
    from v9.delta import source_chrono as SC
    facts = {f["fact_id"]: f for f in fact_records}; srcs = {s["source_id"]: s for s in (source_records or [])}; out = []
    for f in current(fact_records, "fact_id"):
        e = effective(facts, f["fact_id"], srcs)
        if e["available"] and e["available"] <= cutoff and _same_day(e, cutoff):
            out.append({"fact_id": f["fact_id"], "binding": e["binding"], "available": e["available"], "precision": "DATE",
                        "readings": {"UTC_CALENDAR_DAY": "ELIGIBLE", "TIME_UNKNOWN": "NOT_ELIGIBLE"}, "owner_rule": SC.owner_rule()})
    return out


def source_available(s: dict) -> tuple[str, str]:
    """Public availability of a source: observed publication time; else its filing date (DATE precision, end of day) when
    the record states 'filed YYYY-MM-DD'; else when YUCLAW first had it (available_as_of: retrieval — later, never earlier)."""
    import re
    if s.get("published_at") and s.get("published_at_status") == "OBSERVED":
        return s["published_at"], "TIMESTAMP"
    m = re.search(r"filed (\d{4}-\d{2}-\d{2})", s.get("notes") or "")
    if m:
        return m.group(1) + "T23:59:59Z", "DATE"
    return s["available_as_of"], "RETRIEVAL"


def check_new_derived(rec: dict, existing_facts: list[dict]) -> str | None:
    """Store guard: a new DERIVED fact may not claim availability before any of its known inputs (any recorded version)."""
    if not rec.get("derived_from"):
        return None
    latest = {}
    for f in existing_facts:
        if f["fact_id"] in rec["derived_from"] and (f["fact_id"] not in latest or f["available_at"] > latest[f["fact_id"]]):
            latest[f["fact_id"]] = f["available_at"]
    late = sorted((ts, fid) for fid, ts in latest.items() if ts > rec["available_at"])
    if late:
        return f"available_at {rec['available_at']} precedes input {late[-1][1]} available {late[-1][0]}"
    return None


CASE_META = ("revision", "corrections", "supersedes_version", "built_at", "built_by")


def case_cutoff_audit(case: dict) -> dict:
    """Hindsight audit of one stored case (R03-10): every citation inside the case (any `available_at` under the case
    body, and every entry of `sources`) must be public by the case's information cutoff. Correction metadata (revision,
    corrections) is exempt — it is ABOUT a later time by design. A violation is reported, never repaired here: the
    value may well have been public earlier in another document, but the case does not cite that document.
    Returns {"cutoff", "status": CLEAN | CITES_AFTER_CUTOFF | NO_CUTOFF, "violations": [{path, available_at, url, fact_id}]}."""
    cut = str(case.get("information_cutoff") or "")
    if not cut:
        a = str(case.get("as_of") or "")
        cut = a + "T23:59:59Z" if len(a) == 10 else a
    if not cut:
        return {"cutoff": None, "status": "NO_CUTOFF", "violations": []}
    if len(cut) == 10:                                                        # a bare-date cutoff is the end of that day
        cut += "T23:59:59Z"
    out = []

    raw_cut = str(case.get("information_cutoff") or case.get("as_of") or "")

    def late(ts):
        ts = str(ts)
        from v9.delta import source_chrono as SC                          # R03-42 wc (R0342-WC-CHRONO-01): instants, not text order ('…59.5Z' is after '…59Z')
        a_ = SC.may_be_after(ts, raw_cut)                                  # IR42-02: a citation not established before the cutoff is flagged
        if a_ is not None:
            return a_
        return (ts[:10] + "T23:59:59Z" if len(ts) == 10 else ts) > cut

    def walk(o, path):
        if isinstance(o, dict):
            if o.get("available_at") and late(o["available_at"]):
                out.append({"path": path or "$", "available_at": str(o["available_at"]), "url": o.get("url"), "fact_id": o.get("fact_id")})
            for k, v in o.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
    walk({k: v for k, v in case.items() if k not in CASE_META}, "")
    return {"cutoff": cut, "status": "CITES_AFTER_CUTOFF" if out else "CLEAN", "violations": out}      # shape unchanged: stored inside comparison digests (bridge.py)


AUDIT_SAME_DAY_READING = ("R03-52 xr: the case cutoff audit reads a citation recorded as a DATE on a bare-date cutoff's own day as within the cutoff "
                          "(whole UTC calendar day). That is one reading of the open owner rule G6.SAME-DAY-SOURCE; the read-time surfaces apply the "
                          "time-unknown reading. The audit is stored inside comparison and package digests, so it is not re-read here; see same_day_citations().")


def same_day_citations(case: dict) -> list:
    """R03-52 xr: citations the audit counts as within the cutoff only under the UTC-calendar-day reading (date-only, on the cutoff's day,
    bare-date cutoff). Read-time only; never stored, never part of a digest."""
    raw = cutoff_as_given(case); out = []
    if len(raw) != 10:
        return out

    def walk(o, path):
        if isinstance(o, dict):
            a = o.get("available_at")
            if isinstance(a, str) and len(a) == 10 and a == raw:
                out.append({"path": path or "$", "available_at": a, "readings": {"UTC_CALENDAR_DAY": "WITHIN_CUTOFF", "TIME_UNKNOWN": "NOT_ESTABLISHED_BEFORE"}})
            for k, v in o.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
    walk({k: v for k, v in case.items() if k not in CASE_META}, "")
    return out


SAME_DAY_NOTE = {"en": "{n} citation(s) of this case are recorded as a date only, on the cutoff’s own day ({c}). The cutoff check counts them as within the cutoff (whole UTC calendar day); with their time unknown they are not established at the cutoff. Which reading applies is owner rule G6.SAME-DAY-SOURCE, not decided.",
                 "fr": "{n} citation(s) de ce dossier ne sont enregistrées que comme une date, le jour même de la date limite ({c}). La vérification de la date limite les compte comme antérieures (jour civil UTC entier)\u00a0; leur heure étant inconnue, elles ne sont pas établies à la date limite. La lecture applicable relève de la règle du propriétaire G6.SAME-DAY-SOURCE, non tranchée."}


def same_day_note(items: list, cutoff: str, lang: str) -> str:
    """R03-52 xr: the sentence that states the audit's reading where the answer depends on owner rule G6 (empty when nothing does)."""
    if not items:
        return ""
    return SAME_DAY_NOTE["fr" if lang == "fr" else "en"].format(n=len(items), c=cutoff)


AUDIT_RULE = "R03-42 (IR42-02): a citation is flagged unless it is established at or before the cutoff; AFTER_CUTOFF = established after it, NOT_ESTABLISHED_BEFORE = its time overlaps the cutoff (order unknown)"


def cutoff_as_given(case: dict) -> str:
    """IR42-204: the case's cutoff as written (a bare date keeps its whole-day reading); case_cutoff_audit()["cutoff"] is normalised."""
    return str(case.get("information_cutoff") or case.get("as_of") or "")


def violation_relations(case: dict, audit: dict | None = None) -> dict:
    """IR42-214: for each flagged citation path, AFTER_CUTOFF or NOT_ESTABLISHED_BEFORE (its time only overlaps the cutoff). Kept out of
    the audit itself so stored audits and the digests that contain them are unchanged."""
    from v9.delta import source_chrono as SC
    raw = cutoff_as_given(case); a = audit or case_cutoff_audit(case)
    return {v["path"]: ("AFTER_CUTOFF" if SC.after(v["available_at"], raw) is not False else "NOT_ESTABLISHED_BEFORE") for v in a["violations"]}
