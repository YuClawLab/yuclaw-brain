"""Record contracts of the delta layer: Source, Fact, Obligation, Assumption, ModelRevision, ChangeProposal,
ReviewDecision, CostEvent, TaskSetup. Validators return (record, []) or (None, reasons) — reasons, never exceptions —
so a caller can show every problem at once. Hashes establish byte integrity only; source entailment and reviewer
trust are separate fields that this module never fills in."""
from __future__ import annotations

import re
from decimal import Decimal

from v3.receipts.contracts import ContractError, canonical_json, digest
from v8.workbench import money
from v9.brief.contracts import check_decimal_string, record_identity, _s, _enum, _ts, _int, _bool, _list, _ident, _hex

SCHEMA = "yuclaw.delta/1"
MODEL_SCHEMA = "yuclaw.delta.cash-bridge/1"
KINDS = ("TaskSetup", "Source", "Fact", "Obligation", "Assumption", "ModelRevision", "ChangeProposal", "ReviewDecision", "CostEvent", "CounterevidenceReport", "ExportRecord",
         "Registrant", "SuccessionEvent", "FactReview", "ReviewQueue", "WatchIntake", "ProposalWithdrawal", "ProvenanceNote")
EPISTEMIC = ("OBSERVED", "DERIVED", "ASSUMED", "UNKNOWN")
SUPPORT_REVIEW = ("UNREVIEWED", "PARSER_EXTRACTED", "MODEL_EXTRACTED", "OWNER_REVIEWED", "DISPUTED")
RIGHTS = ("FICTIONAL", "SEC_PUBLIC_FILING", "COMPANY_PRESS_RELEASE", "CUSTOMER_LICENSED", "OPERATOR_OWN_TEXT", "UNKNOWN")
TEXT_RIGHTS = ("FICTIONAL", "SEC_PUBLIC_FILING", "OPERATOR_OWN_TEXT")   # the only rights classes whose text may travel in a packet
PERIOD_TYPES = ("FY", "H", "Q", "TTM", "POINT", "CUSTOM")
FACT_STAGES = ("REPORTED", "ANNOUNCED", "PRICED", "ISSUED", "ESTIMATE", "CONDITIONAL", "CONTRACT_VALUE", "TERMS")
NON_OBSERVATION_STAGES = ("ANNOUNCED", "PRICED", "ESTIMATE", "CONDITIONAL", "CONTRACT_VALUE")
STAGES = ("INTENT", "ANNOUNCED", "CONTRACT", "CONDITIONAL", "DELIVERY", "RECOGNIZED_REVENUE", "CASH_SETTLED")
OBLIGATION_KINDS = ("DEBT", "CONVERTIBLE", "LEASE", "PURCHASE_COMMITMENT", "CUSTOMER_CONTRACT", "WARRANT", "GUARANTEE", "OTHER")
DECISIONS = ("approve", "reject", "request_more_evidence")
PROPOSAL_STATES = ("REVIEW_REQUIRED", "APPROVED", "REJECTED", "APPLIED", "SUPERSEDED", "INVALIDATED")
COST_OUTCOMES = ("COMMITTED", "DUPLICATE", "REFUSED", "FAILED", "READ", "ABORTED_BUDGET")
EGRESS = ("NONE", "PERMITTED_PROVIDERS_ONLY")
LANGS = ("en", "fr")
MONEY_UNIT = "USD_million"
SHARE_UNIT = "million_shares"
FOREIGN_MONEY_UNITS = ("CAD_million", "EUR_million", "GBP_million", "NOK_million", "BRL_million")
UNITS = (MONEY_UNIT, SHARE_UNIT, "MW", "GPU_count", "count", "percent", "ratio", "USD", "CAD", "USD_thousand", "USD_billion", "barrel", "boe", "mcf") + FOREIGN_MONEY_UNITS
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_TICKER = re.compile(r"^[A-Z][A-Z0-9.-]{0,9}$")
_CIK = re.compile(r"^[0-9]{10}$")
_ACCESSION = re.compile(r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")
_SLOT = re.compile(r"^(Y[1-3]\.[a-z_]{3,48}|opening_cash)$")
FIELD_MAX = 2000
SHORT_MAX = 240


class DeltaRefusal(ContractError):
    """A refusal with a stable machine code first (e.g. 'STALE_BASELINE: …')."""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        super().__init__(f"{code}: {detail}" if detail else code)


def identity(rec: dict) -> str:
    return record_identity(rec, exclude=("record_id",))


def _period(v, field, reasons, *, required=True):
    if v is None:
        if required:
            reasons.append(f"{field}: required")
        return None
    if not isinstance(v, dict):
        reasons.append(f"{field}: object {{label,type,start,end}} required"); return None
    out = {"label": _s(v.get("label"), f"{field}.label", SHORT_MAX, reasons),
           "type": _enum(v.get("type"), f"{field}.type", PERIOD_TYPES, reasons),
           "start": _s(v.get("start"), f"{field}.start", 10, reasons, required=False),
           "end": _s(v.get("end"), f"{field}.end", 10, reasons, required=False)}
    for k in ("start", "end"):
        if out[k] is not None and not re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", out[k]):
            reasons.append(f"{field}.{k}: YYYY-MM-DD required")
    if out["start"] and out["end"] and out["start"] > out["end"]:
        reasons.append(f"{field}: start after end")
    return out


def _value(v, field, reasons, *, epistemic):
    """A value is a decimal string or None. None is only legal when the epistemic status is UNKNOWN, and UNKNOWN
    may not carry a value: a missing amount is never zero and a known amount is never 'unknown'."""
    if v is None:
        if epistemic != "UNKNOWN":
            reasons.append(f"{field}: missing value must be marked epistemic=UNKNOWN (never implied zero)")
        return None
    if epistemic == "UNKNOWN":
        reasons.append(f"{field}: epistemic=UNKNOWN cannot carry a value")
    return check_decimal_string(v, field, reasons)


def _locator(v, field, reasons):
    if not isinstance(v, dict):
        reasons.append(f"{field}: object with at least one of page, table_cell, quote, byte_start/byte_end, xbrl_concept required"); return None
    out = {"page": _int(v.get("page"), f"{field}.page", reasons, lo=1, required=False),
           "table_cell": _s(v.get("table_cell"), f"{field}.table_cell", SHORT_MAX, reasons, required=False),
           "quote": _s(v.get("quote"), f"{field}.quote", FIELD_MAX, reasons, required=False),
           "byte_start": _int(v.get("byte_start"), f"{field}.byte_start", reasons, required=False),
           "byte_end": _int(v.get("byte_end"), f"{field}.byte_end", reasons, required=False),
           "xbrl_concept": _s(v.get("xbrl_concept"), f"{field}.xbrl_concept", SHORT_MAX, reasons, required=False)}
    if (out["byte_start"] is None) != (out["byte_end"] is None):
        reasons.append(f"{field}: byte_start and byte_end go together")
    if out["byte_start"] is not None and out["byte_end"] is not None and out["byte_end"] <= out["byte_start"]:
        reasons.append(f"{field}: byte_end must exceed byte_start")
    if all(out[k] is None for k in out):
        reasons.append(f"{field}: an exact locator is required (page, table cell, quote, byte range or XBRL concept)")
    return out


def _unit(v, field, reasons, *, allowed=UNITS):
    return _enum(v, field, allowed, reasons)


def _currency(v, field, reasons, *, required):
    if v is None:
        if required:
            reasons.append(f"{field}: required")
        return None
    try:
        return money.validate_currency(v, field)
    except ContractError as exc:
        reasons.append(str(exc)); return None


def _money_unit_needs_currency(unit) -> bool:
    return unit is not None and (unit.startswith("USD") or unit == "CAD" or unit in FOREIGN_MONEY_UNITS)


# ------------------------------------------------------------------ TaskSetup
def check_task(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["task: object required"]
    t = {"kind": "TaskSetup", "schema": SCHEMA}
    t["task_id"] = _ident(raw.get("task_id"), "task_id", r)
    t["customer_label"] = _s(raw.get("customer_label"), "customer_label", SHORT_MAX, r)
    iss = _list(raw.get("issuers"), "issuers", r, maxlen=29, required=True) or []
    for x in iss:
        if not isinstance(x, str) or not _TICKER.match(x):
            r.append(f"issuers: ticker {x!r} is not an uppercase symbol")
    if len(set(iss)) != len(iss):
        r.append("issuers: duplicate ticker (one issuer once)")
    if len(iss) > 10:
        r.append("issuers: at most 10 deep model cases per task (order §2)")
    t["issuers"] = iss
    t["as_of"] = _ts(raw.get("as_of"), "as_of", r)
    mm = raw.get("model_mapping", "canonical")
    if mm != "canonical":
        if not isinstance(mm, dict) or not mm:
            r.append("model_mapping: 'canonical' or {slot: named_range} required")
        else:
            for k, v in mm.items():
                if not _SLOT.match(str(k)):
                    r.append(f"model_mapping: unknown slot {k!r}")
                if not isinstance(v, str) or not re.match(r"^[A-Za-z_][A-Za-z0-9_.]{0,63}$", v):
                    r.append(f"model_mapping.{k}: a named range is required (cell references and formulas are not accepted)")
    t["model_mapping"] = mm
    t["source_rights_policy"] = _list(raw.get("source_rights_policy"), "source_rights_policy", r, required=True) or []
    for x in t["source_rights_policy"]:
        if x not in RIGHTS:
            r.append(f"source_rights_policy: unknown rights class {x!r}")
    st = raw.get("local_storage_policy")
    if not isinstance(st, dict):
        r.append("local_storage_policy: object {root, egress} required"); st = {}
    t["local_storage_policy"] = {"root": _s(st.get("root"), "local_storage_policy.root", 1024, r),
                                 "egress": _enum(st.get("egress"), "local_storage_policy.egress", EGRESS, r)}
    pp = _list(raw.get("permitted_providers"), "permitted_providers", r, maxlen=2, required=False) or []
    if len(pp) > 2:
        r.append("permitted_providers: at most two model providers (order §4)")
    for p in pp:
        if not isinstance(p, dict) or not _ident(p.get("name"), "permitted_providers.name", r) or not _s(p.get("model_version"), "permitted_providers.model_version", SHORT_MAX, r):
            r.append("permitted_providers: each entry needs name and pinned model_version")
    t["permitted_providers"] = pp
    if t["local_storage_policy"]["egress"] == "NONE" and any(not p.get("local", False) for p in pp if isinstance(p, dict)):
        r.append("permitted_providers: egress NONE allows local providers only (set local: true or change egress)")
    b = raw.get("budget")
    if not isinstance(b, dict):
        r.append("budget: object {max_cost_usd, max_operations, max_egress_bytes} required"); b = {}
    t["budget"] = {"max_cost_usd": check_decimal_string(b.get("max_cost_usd"), "budget.max_cost_usd", r),
                   "max_operations": _int(b.get("max_operations"), "budget.max_operations", r, lo=1),
                   "max_egress_bytes": _int(b.get("max_egress_bytes"), "budget.max_egress_bytes", r, lo=0)}
    t["language"] = _enum(raw.get("language", "en"), "language", LANGS, r)
    t["created_at"] = _ts(raw.get("created_at"), "created_at", r)
    if r:
        return None, r
    t["record_id"] = identity(t)
    return t, []


# ------------------------------------------------------------------ Source
def check_source(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["source: object required"]
    s = {"kind": "Source", "schema": SCHEMA}
    s["source_id"] = _ident(raw.get("source_id"), "source_id", r)
    s["title"] = _s(raw.get("title"), "title", SHORT_MAX, r)
    s["issuer"] = _s(raw.get("issuer"), "issuer", 20, r)
    s["url"] = _s(raw.get("url"), "url", 1024, r, required=False)
    if s["url"] is not None and not s["url"].startswith("https://"):
        r.append("url: https required")
    s["form"] = _s(raw.get("form"), "form", 20, r, required=False)
    s["accession"] = _s(raw.get("accession"), "accession", 20, r, required=False)
    if s["accession"] is not None and not _ACCESSION.match(s["accession"]):
        r.append("accession: 0000000000-00-000000 form required")
    s["rights"] = _enum(raw.get("rights"), "rights", RIGHTS, r)
    s["fictional"] = _bool(raw.get("fictional"), "fictional", r)
    if s["rights"] == "FICTIONAL" and s["fictional"] is False:
        r.append("fictional: a FICTIONAL source must say so")
    if s["fictional"] is True and s["rights"] != "FICTIONAL":
        r.append("rights: fictional material carries rights=FICTIONAL")
    # publication time, observation time and economic period are different fields; publication may be UNKNOWN
    s["published_at"] = _ts(raw.get("published_at"), "published_at", r, required=False)
    s["published_at_status"] = "OBSERVED" if s["published_at"] else "UNKNOWN"
    s["observed_at"] = _ts(raw.get("observed_at"), "observed_at", r)
    s["available_as_of"] = _ts(raw.get("available_as_of"), "available_as_of", r)
    if s["published_at"] and s["available_as_of"] and s["available_as_of"] < s["published_at"]:
        r.append("available_as_of: cannot precede published_at (an announced future document is not an observed one)")
    s["version"] = _int(raw.get("version", 1), "version", r, lo=1, hi=999)
    s["supersedes"] = _ident(raw.get("supersedes"), "supersedes", r, required=False)
    s["sha256"] = _hex(raw.get("sha256"), "sha256", r, required=False)
    s["bytes"] = _int(raw.get("bytes"), "bytes", r, required=False)
    text = raw.get("text")
    if text is not None:
        if not isinstance(text, str) or len(text.encode("utf-8")) > 1 << 20:
            r.append("text: UTF-8 text up to 1 MiB"); text = None
        elif s["rights"] not in TEXT_RIGHTS:
            r.append(f"text: rights {s['rights']} do not permit storing source text in the ledger; store a locator only")
        else:
            import hashlib
            h = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if s["sha256"] is None:
                s["sha256"] = h; s["bytes"] = len(text.encode("utf-8"))
            elif s["sha256"] != h:
                r.append("sha256: does not match the text bytes (SOURCE_BYTES_CHANGED)")
    s["text"] = text
    s["notes"] = _s(raw.get("notes"), "notes", FIELD_MAX, r, required=False)
    if r:
        return None, r
    s["record_id"] = identity(s)
    return s, []


# ------------------------------------------------------------------ Fact / Obligation
def _measurement(raw, f, r, *, allow_derived=True):
    f["entity"] = _s(raw.get("entity"), "entity", 20, r)
    f["metric"] = _s(raw.get("metric"), "metric", SHORT_MAX, r)
    f["period"] = _period(raw.get("period"), "period", r)
    f["epistemic"] = _enum(raw.get("epistemic"), "epistemic", EPISTEMIC, r)
    if f["epistemic"] == "ASSUMED":
        r.append("epistemic: a fact is OBSERVED, DERIVED or UNKNOWN; assumptions are Assumption records")
    if f["epistemic"] == "DERIVED" and not allow_derived:
        r.append("epistemic: DERIVED not allowed here")
    f["value"] = _value(raw.get("value"), "value", r, epistemic=f["epistemic"])
    f["low"] = check_decimal_string(raw.get("low"), "low", r, required=False)
    f["high"] = check_decimal_string(raw.get("high"), "high", r, required=False)
    if (f["low"] is None) != (f["high"] is None):
        r.append("low/high: a range needs both bounds")
    if f["low"] is not None and f["high"] is not None and Decimal(f["low"]) > Decimal(f["high"]):
        r.append("low/high: low exceeds high")
    f["unit"] = _unit(raw.get("unit"), "unit", r)
    f["currency"] = _currency(raw.get("currency"), "currency", r, required=_money_unit_needs_currency(f["unit"]))
    if f["unit"] is not None and not _money_unit_needs_currency(f["unit"]) and f["currency"] is not None:
        r.append("currency: only money units carry a currency")
    f["source_id"] = _ident(raw.get("source_id"), "source_id", r)
    f["source_version"] = _int(raw.get("source_version", 1), "source_version", r, lo=1, hi=999)
    f["locator"] = _locator(raw.get("locator"), "locator", r)
    f["available_at"] = _ts(raw.get("available_at"), "available_at", r)
    f["observed_at"] = _ts(raw.get("observed_at"), "observed_at", r)
    f["support_review_status"] = _enum(raw.get("support_review_status", "UNREVIEWED"), "support_review_status", SUPPORT_REVIEW, r)
    f["derived_from"] = _list(raw.get("derived_from"), "derived_from", r, maxlen=64, required=False) or []
    if f["epistemic"] == "DERIVED" and not f["derived_from"]:
        r.append("derived_from: a DERIVED value names the records it was derived from")
    if f["epistemic"] != "DERIVED" and f["derived_from"]:
        r.append("derived_from: only DERIVED values have derivations")
    f["notes"] = _s(raw.get("notes"), "notes", FIELD_MAX, r, required=False)
    if raw.get("stage") is not None:                    # transaction/disclosure stage of the value (omitted when absent: old record ids unchanged)
        f["stage"] = _enum(raw.get("stage"), "stage", FACT_STAGES, r)
    if raw.get("supersedes") is not None:               # a corrected draft replaces an earlier draft record; the earlier one is kept (append-only)
        f["supersedes"] = _ident(raw.get("supersedes"), "supersedes", r)
        f["supersede_reason"] = _s(raw.get("supersede_reason"), "supersede_reason", FIELD_MAX, r)
    if raw.get("reporting_cik") is not None:            # the SEC registrant whose filing reported the value (identity ≠ ticker)
        rc = raw.get("reporting_cik")
        if not isinstance(rc, str) or not _CIK.match(rc):
            r.append("reporting_cik: 10-digit CIK string required")
        f["reporting_cik"] = rc


def check_fact(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["fact: object required"]
    f = {"kind": "Fact", "schema": SCHEMA, "fact_id": _ident(raw.get("fact_id"), "fact_id", r)}
    _measurement(raw, f, r)
    if r:
        return None, r
    f["record_id"] = identity(f)
    return f, []


def check_obligation(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["obligation: object required"]
    o = {"kind": "Obligation", "schema": SCHEMA, "obligation_id": _ident(raw.get("obligation_id"), "obligation_id", r)}
    o["entity"] = _s(raw.get("entity"), "entity", 20, r)
    o["counterparty"] = _s(raw.get("counterparty"), "counterparty", SHORT_MAX, r)
    o["payer"] = _s(raw.get("payer"), "payer", SHORT_MAX, r)
    o["payee"] = _s(raw.get("payee"), "payee", SHORT_MAX, r)
    o["obligation_kind"] = _enum(raw.get("obligation_kind"), "obligation_kind", OBLIGATION_KINDS, r)
    o["stage"] = _enum(raw.get("stage"), "stage", STAGES, r)
    o["unit"] = _unit(raw.get("unit"), "unit", r)
    o["currency"] = _currency(raw.get("currency"), "currency", r, required=_money_unit_needs_currency(o["unit"]))
    amounts = {}
    for k in ("ceiling", "committed", "drawn_or_recognized", "realized_cash"):
        a = raw.get("amounts", {}).get(k) if isinstance(raw.get("amounts"), dict) else None
        if a is None:
            amounts[k] = {"value": None, "epistemic": "UNKNOWN"}
        elif isinstance(a, dict):
            ep = _enum(a.get("epistemic"), f"amounts.{k}.epistemic", EPISTEMIC, r)
            amounts[k] = {"value": _value(a.get("value"), f"amounts.{k}.value", r, epistemic=ep), "epistemic": ep}
        else:
            r.append(f"amounts.{k}: object {{value, epistemic}} required")
    o["amounts"] = amounts
    c, d = amounts.get("ceiling", {}).get("value"), amounts.get("drawn_or_recognized", {}).get("value")
    if c is not None and d is not None and Decimal(d) > Decimal(c):
        r.append("amounts: drawn_or_recognized exceeds ceiling (ceiling vs drawdown confusion?)")
    cs = raw.get("contingent_shares")
    if cs is None:
        o["contingent_shares"] = None
    elif isinstance(cs, dict):
        o["contingent_shares"] = {"max_shares": check_decimal_string(cs.get("max_shares"), "contingent_shares.max_shares", r),
                                  "unit": _enum(cs.get("unit"), "contingent_shares.unit", (SHARE_UNIT,), r),
                                  "conditions": _list(cs.get("conditions"), "contingent_shares.conditions", r, required=True) or [],
                                  "vested": _bool(cs.get("vested", False), "contingent_shares.vested", r),
                                  "status": "CONDITIONAL"}
        if not o["contingent_shares"]["conditions"]:
            r.append("contingent_shares.conditions: a conditional share grant lists its conditions")
    else:
        r.append("contingent_shares: object required")
    o["conditions"] = _list(raw.get("conditions"), "conditions", r, maxlen=64, required=False) or []
    o["cancellation_terms"] = _s(raw.get("cancellation_terms"), "cancellation_terms", FIELD_MAX, r, required=False)
    dts = raw.get("dates") if isinstance(raw.get("dates"), dict) else {}
    o["dates"] = {k: _s(dts.get(k), f"dates.{k}", 10, r, required=False) for k in ("start", "end", "maturity")}
    for k, v in o["dates"].items():
        if v is not None and not re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", v):
            r.append(f"dates.{k}: YYYY-MM-DD required")
    if dts.get("maturity_month") is not None:            # the source states only the month ("November 2030"); the day stays unknown
        mm = _s(dts.get("maturity_month"), "dates.maturity_month", 7, r)
        if mm is not None and not re.match(r"^[0-9]{4}-[0-9]{2}$", mm):
            r.append("dates.maturity_month: YYYY-MM required")
        if o["dates"]["maturity"] is not None:
            r.append("dates.maturity_month: only when the exact maturity date is unknown")
        o["dates"]["maturity_month"] = mm
    o["source_id"] = _ident(raw.get("source_id"), "source_id", r)
    o["source_version"] = _int(raw.get("source_version", 1), "source_version", r, lo=1, hi=999)
    o["locator"] = _locator(raw.get("locator"), "locator", r)
    o["available_at"] = _ts(raw.get("available_at"), "available_at", r)
    o["observed_at"] = _ts(raw.get("observed_at"), "observed_at", r)
    o["support_review_status"] = _enum(raw.get("support_review_status", "UNREVIEWED"), "support_review_status", SUPPORT_REVIEW, r)
    o["notes"] = _s(raw.get("notes"), "notes", FIELD_MAX, r, required=False)
    if raw.get("supersedes") is not None:
        o["supersedes"] = _ident(raw.get("supersedes"), "supersedes", r)
        o["supersede_reason"] = _s(raw.get("supersede_reason"), "supersede_reason", FIELD_MAX, r)
    if r:
        return None, r
    o["dedup_key"] = digest({"entity": o["entity"], "counterparty": o["counterparty"], "kind": o["obligation_kind"], "ceiling": c, "dates": o["dates"], "payer": o["payer"], "payee": o["payee"]})
    o["record_id"] = identity(o)
    return o, []


# ------------------------------------------------------------------ Assumption
def _assumption_fields(raw, a, r):
    slot = _s(raw.get("slot"), "slot", 64, r)
    if slot is not None and not _SLOT.match(slot):
        r.append(f"slot: {slot!r} is not a cash-bridge slot (Y1..Y3.<name> or opening_cash)")
    a["slot"] = slot
    a["epistemic"] = _enum(raw.get("epistemic"), "epistemic", EPISTEMIC, r)
    a["value"] = _value(raw.get("value"), "value", r, epistemic=a["epistemic"])
    a["unit"] = _enum(raw.get("unit"), "unit", (MONEY_UNIT, SHARE_UNIT), r)
    a["currency"] = _currency(raw.get("currency"), "currency", r, required=a["unit"] == MONEY_UNIT)
    a["period"] = _s(raw.get("period"), "period", SHORT_MAX, r)
    a["source_ids"] = _list(raw.get("source_ids"), "source_ids", r, maxlen=32, required=False) or []
    a["fact_ids"] = _list(raw.get("fact_ids"), "fact_ids", r, maxlen=32, required=False) or []
    if a["epistemic"] in ("OBSERVED", "DERIVED") and not a["fact_ids"]:
        r.append("fact_ids: an OBSERVED or DERIVED assumption names the facts it rests on")


def check_assumption_core(raw) -> tuple[dict | None, list[str]]:
    """The economic identity of an input (what enters model digests): slot, epistemic, value, unit, currency, period, sources, facts."""
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["assumption: object required"]
    a: dict = {}
    _assumption_fields(raw, a, r)
    return (None, r) if r else (a, [])


def check_assumption(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["assumption: object required"]
    a = {"kind": "Assumption", "schema": SCHEMA}
    a["assumption_id"] = _ident(raw.get("assumption_id"), "assumption_id", r)
    _assumption_fields(raw, a, r)
    if a["epistemic"] == "ASSUMED" and not a["source_ids"] and not raw.get("rationale"):
        r.append("rationale: an ASSUMED value needs a documented rationale or source")
    a["owner"] = _s(raw.get("owner"), "owner", SHORT_MAX, r)
    a["rationale"] = _s(raw.get("rationale"), "rationale", FIELD_MAX, r, required=False)
    a["review_trigger"] = _s(raw.get("review_trigger"), "review_trigger", FIELD_MAX, r, required=False)
    if r:
        return None, r
    a["record_id"] = identity(a)
    return a, []


def assumption_core(a: dict) -> dict:
    """The part of an assumption that enters the model digest (identity of the economic input, not its bookkeeping)."""
    return {k: a[k] for k in ("slot", "epistemic", "value", "unit", "currency", "period", "source_ids", "fact_ids")}


# ------------------------------------------------------------------ ModelRevision / ChangeProposal / ReviewDecision
def check_revision(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["revision: object required"]
    m = {"kind": "ModelRevision", "schema": SCHEMA, "model_schema": MODEL_SCHEMA}
    m["revision_id"] = _ident(raw.get("revision_id"), "revision_id", r)
    m["task_id"] = _ident(raw.get("task_id"), "task_id", r)
    m["entity"] = _s(raw.get("entity"), "entity", 20, r)
    m["parent_revision_id"] = _ident(raw.get("parent_revision_id"), "parent_revision_id", r, required=False)
    yrs = _list(raw.get("years"), "years", r, maxlen=3, required=True) or []
    if len(yrs) != 3:
        r.append("years: exactly three annual period labels")
    m["years"] = yrs
    asm = raw.get("assumptions")
    if not isinstance(asm, dict) or not asm:
        r.append("assumptions: {assumption_id: Assumption} required"); asm = {}
    out = {}
    for aid, a in asm.items():
        rec, why = check_assumption(dict(a, assumption_id=aid))
        if rec is None:
            r.extend(f"assumptions.{aid}: {w}" for w in why)
        else:
            out[aid] = rec
    slots = [a["slot"] for a in out.values()]
    if len(set(slots)) != len(slots):
        r.append("assumptions: two assumptions bind the same slot")
    m["assumptions"] = out
    m["calculator_version"] = _s(raw.get("calculator_version"), "calculator_version", 64, r)
    m["outputs"] = raw.get("outputs") if isinstance(raw.get("outputs"), dict) else None
    if m["outputs"] is None:
        r.append("outputs: computed outputs required (use model.compute)")
    m["unknowns"] = _list(raw.get("unknowns"), "unknowns", r, maxlen=200, required=False) or []
    m["created_at"] = _ts(raw.get("created_at"), "created_at", r)
    m["created_by"] = _s(raw.get("created_by"), "created_by", SHORT_MAX, r)
    m["reason"] = _s(raw.get("reason"), "reason", FIELD_MAX, r)
    m["applied_proposal_id"] = _ident(raw.get("applied_proposal_id"), "applied_proposal_id", r, required=False)
    if r:
        return None, r
    m["input_digest"] = digest({aid: assumption_core(a) for aid, a in sorted(out.items())})
    m["output_digest"] = digest(m["outputs"])
    m["record_id"] = identity(m)
    return m, []


def check_proposal(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["proposal: object required"]
    p = {"kind": "ChangeProposal", "schema": SCHEMA}
    p["proposal_id"] = _ident(raw.get("proposal_id"), "proposal_id", r)
    p["task_id"] = _ident(raw.get("task_id"), "task_id", r)
    p["baseline_revision_id"] = _ident(raw.get("baseline_revision_id"), "baseline_revision_id", r)
    p["baseline_digest"] = _hex(raw.get("baseline_digest"), "baseline_digest", r)
    p["baseline_input_digest"] = _hex(raw.get("baseline_input_digest"), "baseline_input_digest", r)
    ch = _list(raw.get("changes"), "changes", r, maxlen=64, required=True) or []
    changes = []
    for i, c in enumerate(ch):
        if not isinstance(c, dict):
            r.append(f"changes[{i}]: object required"); continue
        aid = _ident(c.get("assumption_id"), f"changes[{i}].assumption_id", r)
        before = c.get("before"); after = c.get("after")
        if not isinstance(after, dict):
            r.append(f"changes[{i}].after: Assumption required"); continue
        rec, why = check_assumption_core(after)
        if rec is None:
            r.extend(f"changes[{i}].after: {w}" for w in why); continue
        changes.append({"assumption_id": aid, "before": before, "after": rec, "owner": _s(c.get("owner"), f"changes[{i}].owner", SHORT_MAX, r),
                        "fact_ids": _list(c.get("fact_ids"), f"changes[{i}].fact_ids", r, required=False) or [],
                        "rationale": _s(c.get("rationale"), f"changes[{i}].rationale", FIELD_MAX, r, required=False)})
    if len({c["assumption_id"] for c in changes}) != len(changes):
        r.append("changes: an assumption appears twice")
    p["changes"] = changes
    p["source_versions"] = raw.get("source_versions") if isinstance(raw.get("source_versions"), dict) else {}
    p["after_outputs"] = raw.get("after_outputs") if isinstance(raw.get("after_outputs"), dict) else None
    if p["after_outputs"] is None:
        r.append("after_outputs: required")
    p["effects"] = raw.get("effects") if isinstance(raw.get("effects"), dict) else {}
    p["unknowns"] = _list(raw.get("unknowns"), "unknowns", r, maxlen=200, required=False) or []
    p["counterevidence"] = raw.get("counterevidence") if isinstance(raw.get("counterevidence"), dict) else None
    if isinstance(raw.get("recomputation"), dict):          # omitted when absent: existing proposal identities unchanged
        p["recomputation"] = raw["recomputation"]
    p["state"] = _enum(raw.get("state", "REVIEW_REQUIRED"), "state", PROPOSAL_STATES, r)
    p["evidence_support"] = "HUMAN_REVIEW_REQUIRED"
    p["created_at"] = _ts(raw.get("created_at"), "created_at", r)
    p["actor"] = _s(raw.get("actor"), "actor", SHORT_MAX, r)
    p["as_of"] = _ts(raw.get("as_of"), "as_of", r)
    if r:
        return None, r
    p["affected_assumptions"] = sorted(c["assumption_id"] for c in changes)
    p["input_digest"] = digest([{"assumption_id": c["assumption_id"], "after": c["after"]} for c in changes])
    p["output_digest"] = digest(p["after_outputs"])
    # arithmetic identity: baseline + typed inputs + outputs. Rationale wording is NOT part of it (bull/bear text cannot move numbers).
    p["arithmetic_digest"] = digest({"baseline": p["baseline_input_digest"], "inputs": p["input_digest"], "outputs": p["output_digest"]})
    p["record_id"] = identity(p)
    p["proposal_digest"] = p["record_id"]
    return p, []


def check_review(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["review: object required"]
    d = {"kind": "ReviewDecision", "schema": SCHEMA}
    d["decision_id"] = _ident(raw.get("decision_id"), "decision_id", r)
    d["proposal_id"] = _ident(raw.get("proposal_id"), "proposal_id", r)
    d["proposal_digest"] = _hex(raw.get("proposal_digest"), "proposal_digest", r)
    d["baseline_digest"] = _hex(raw.get("baseline_digest"), "baseline_digest", r)
    d["reviewer_label"] = _s(raw.get("reviewer_label"), "reviewer_label", SHORT_MAX, r)
    d["decision"] = _enum(raw.get("decision"), "decision", DECISIONS, r)
    d["reason"] = _s(raw.get("reason"), "reason", FIELD_MAX, r)
    d["decided_at"] = _ts(raw.get("decided_at"), "decided_at", r)
    d["review_minutes"] = check_decimal_string(raw.get("review_minutes"), "review_minutes", r, required=False)
    d["authentication"] = _authentication(raw, r)   # a label is not authority; only owner_auth.require() produces this record
    if r:
        return None, r
    d["record_id"] = identity(d)
    return d, []



AUTH_METHODS = ("LOCAL_CONFIRMED_WEB", "LOCAL_CONFIRMED_TERMINAL", "FIXTURE_FICTIONAL")
OWNER_METHODS = ("LOCAL_CONFIRMED_WEB", "LOCAL_CONFIRMED_TERMINAL")


def _authentication(raw, r):
    """The owner_auth.require() confirmation record, or NOT_IMPLEMENTED (legacy / unconfirmed). It is a confirmation,
    not an authentication: `authenticated` is always false (single-user workflow without a password)."""
    a = raw.get("authentication")
    if a is None or a == "NOT_IMPLEMENTED":
        return "NOT_IMPLEMENTED"
    if not isinstance(a, dict) or a.get("method") not in AUTH_METHODS or not all(isinstance(a.get(k), str) and a.get(k) for k in ("op_id", "workspace_id", "payload_digest", "operation", "principal")) \
            or a.get("authenticated") is not False:
        r.append("authentication: malformed confirmation record"); return "NOT_IMPLEMENTED"
    return {k: a[k] for k in ("method", "principal", "authenticated", "workspace_id", "op_id", "operation", "payload_digest")}

# ------------------------------------------------------------------ CostEvent
def check_cost(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["cost: object required"]
    c = {"kind": "CostEvent", "schema": SCHEMA}
    c["cost_id"] = _ident(raw.get("cost_id"), "cost_id", r)
    c["task_id"] = _ident(raw.get("task_id"), "task_id", r, required=False)
    c["operation"] = _s(raw.get("operation"), "operation", SHORT_MAX, r)
    c["op_id"] = _ident(raw.get("op_id"), "op_id", r)
    c["attempts"] = _int(raw.get("attempts"), "attempts", r, lo=1)
    c["retries"] = _int(raw.get("retries", 0), "retries", r, lo=0, hi=2)
    c["provider"] = _s(raw.get("provider"), "provider", SHORT_MAX, r, required=False)
    c["model_version"] = _s(raw.get("model_version"), "model_version", SHORT_MAX, r, required=False)
    c["prompt_version"] = _s(raw.get("prompt_version"), "prompt_version", SHORT_MAX, r, required=False)
    c["sdk_version"] = _s(raw.get("sdk_version"), "sdk_version", SHORT_MAX, r, required=False)
    c["cost_usd"] = check_decimal_string(raw.get("cost_usd"), "cost_usd", r, required=False)      # None = NOT_MEASURED, never 0
    c["human_minutes"] = check_decimal_string(raw.get("human_minutes"), "human_minutes", r, required=False)
    c["bytes_egressed"] = _int(raw.get("bytes_egressed"), "bytes_egressed", r, required=False)
    c["outcome"] = _enum(raw.get("outcome"), "outcome", COST_OUTCOMES, r)
    c["started_at"] = _ts(raw.get("started_at"), "started_at", r)
    c["finished_at"] = _ts(raw.get("finished_at"), "finished_at", r, required=False)
    c["customer_delivery_work"] = _bool(raw.get("customer_delivery_work", False), "customer_delivery_work", r)
    c["notes"] = _s(raw.get("notes"), "notes", FIELD_MAX, r, required=False)
    if r:
        return None, r
    c["record_id"] = identity(c)
    return c, []


# ------------------------------------------------------------------ identity: registrants, succession, primary-source verification
VERIFICATION_KINDS = ("PRIMARY_SOURCE_VERIFIED", "ISSUER_COPY_TEXT_EQUIVALENT", "NOT_VERIFIED")
REGISTRANT_ROLES = ("PREDECESSOR_REGISTRANT", "SUCCESSOR_REGISTRANT", "REGISTRANT", "DEBT_PRIMARY_OBLIGOR", "PARENT_GUARANTOR")


def _date(v, field, r, *, required=True):
    x = _s(v, field, 10, r, required=required)
    if x is not None and not re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", x):
        r.append(f"{field}: YYYY-MM-DD required")
    return x


def check_registrant(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["registrant: object required"]
    g = {"kind": "Registrant", "schema": SCHEMA}
    g["registrant_id"] = _ident(raw.get("registrant_id"), "registrant_id", r)
    g["cik"] = _s(raw.get("cik"), "cik", 10, r)
    if g["cik"] is not None and not _CIK.match(g["cik"]):
        r.append("cik: 10 digits")
    if g["registrant_id"] and g["cik"] and g["registrant_id"] != f"cik:{g['cik']}":
        r.append("registrant_id: must be cik:<10-digit CIK>")
    g["legal_name"] = _s(raw.get("legal_name"), "legal_name", SHORT_MAX, r)
    g["sec_name"] = _s(raw.get("sec_name"), "sec_name", SHORT_MAX, r, required=False)
    g["jurisdiction"] = _s(raw.get("jurisdiction"), "jurisdiction", 60, r, required=False)
    g["tickers"] = _list(raw.get("tickers"), "tickers", r, maxlen=8, required=False) or []
    roles = _list(raw.get("roles"), "roles", r, maxlen=8, required=True) or []
    for x in roles:
        if not isinstance(x, dict) or x.get("role") not in REGISTRANT_ROLES:
            r.append(f"roles: each {{role in {REGISTRANT_ROLES}, from, to, scope}}"); continue
        _date(x.get("from"), "roles.from", r, required=False); _date(x.get("to"), "roles.to", r, required=False)
    g["roles"] = roles
    g["source_ids"] = _list(raw.get("source_ids"), "source_ids", r, maxlen=16, required=True) or []
    if r:
        return None, r
    g["record_id"] = identity(g)
    return g, []


def check_succession(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["succession: object required"]
    e = {"kind": "SuccessionEvent", "schema": SCHEMA}
    e["event_id"] = _ident(raw.get("event_id"), "event_id", r)
    e["event_type"] = _enum(raw.get("event_type"), "event_type", ("REDOMICILIATION_MERGER", "HOLDING_COMPANY_REORGANIZATION", "MERGER", "NAME_CHANGE"), r)
    e["ticker"] = _s(raw.get("ticker"), "ticker", 10, r)
    for k in ("predecessor_cik", "successor_cik"):
        e[k] = _s(raw.get(k), k, 10, r)
        if e[k] is not None and not _CIK.match(e[k]):
            r.append(f"{k}: 10 digits")
    if e["predecessor_cik"] and e["predecessor_cik"] == e["successor_cik"]:
        r.append("successor_cik: must differ from predecessor_cik")
    e["effective_date"] = _date(raw.get("effective_date"), "effective_date", r)
    e["common_exchange_ratio"] = check_decimal_string(raw.get("common_exchange_ratio"), "common_exchange_ratio", r)
    e["securities_scope"] = _s(raw.get("securities_scope"), "securities_scope", FIELD_MAX, r)
    dt = raw.get("debt_treatment")
    if not isinstance(dt, dict) or not dt.get("primary_obligor_cik") or not dt.get("guarantor_cik"):
        r.append("debt_treatment: {primary_obligor_cik, guarantor_cik, instrument, note} required (obligor and guarantor are not interchangeable)"); dt = {}
    e["debt_treatment"] = dt
    rs = _list(raw.get("reporting_scope"), "reporting_scope", r, maxlen=16, required=True) or []
    e["reporting_scope"] = rs
    e["source"] = raw.get("source") if isinstance(raw.get("source"), dict) else None
    if not e["source"] or not e["source"].get("accession") or not e["source"].get("sha256"):
        r.append("source: {accession, url, sha256, retrieved_at} required")
    e["verification"] = _enum(raw.get("verification"), "verification", VERIFICATION_KINDS, r)
    e["owner_reviewed"] = False                       # primary-source verification is not owner review and not an evaluation label
    e["evaluation_label"] = None
    e["notes"] = _list(raw.get("notes"), "notes", r, maxlen=32, required=False) or []
    if r:
        return None, r
    e["record_id"] = identity(e)
    return e, []


# ------------------------------------------------------------------ FactReview (owner support review, append-only)
FACT_REVIEW_DECISIONS = ("CONFIRMED", "CORRECTED", "REJECTED", "UNRESOLVABLE")
ERROR_CODES = ("WRONG_VALUE", "WRONG_UNIT", "WRONG_SCALE", "WRONG_CURRENCY", "WRONG_PERIOD", "WRONG_ENTITY", "WRONG_LOCATOR", "NOT_SUPPORTED_BY_SOURCE",
               "STAGE_CONFUSION", "GROSS_NET_CONFUSION", "CONDITIONAL_AS_CURRENT", "DUPLICATE", "OTHER")


def check_fact_review(raw) -> tuple[dict | None, list[str]]:
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["fact review: object required"]
    v = {"kind": "FactReview", "schema": SCHEMA}
    v["review_id"] = _ident(raw.get("review_id"), "review_id", r)
    v["fact_id"] = _ident(raw.get("fact_id"), "fact_id", r)
    v["fact_record_id"] = _hex(raw.get("fact_record_id"), "fact_record_id", r)          # binds the exact fact bytes reviewed
    v["decision"] = _enum(raw.get("decision"), "decision", FACT_REVIEW_DECISIONS, r)
    v["corrected_value"] = check_decimal_string(raw.get("corrected_value"), "corrected_value", r, required=False)
    if v["decision"] == "CORRECTED" and v["corrected_value"] is None and not raw.get("corrected_fields"):
        r.append("corrected_value or corrected_fields: a correction states what is correct")
    if v["decision"] != "CORRECTED" and (v["corrected_value"] is not None or raw.get("corrected_fields")):
        r.append("corrected_value: only a CORRECTED review carries a correction")
    cf = raw.get("corrected_fields")
    v["corrected_fields"] = cf if isinstance(cf, dict) else None
    v["error_codes"] = _list(raw.get("error_codes"), "error_codes", r, maxlen=8, required=False) or []
    for c in v["error_codes"]:
        if c not in ERROR_CODES:
            r.append(f"error_codes: unknown {c!r}")
    if v["decision"] in ("CORRECTED", "REJECTED") and not v["error_codes"]:
        r.append("error_codes: a correction or rejection names the error class (error taxonomy)")
    v["reviewer_label"] = _s(raw.get("reviewer_label"), "reviewer_label", SHORT_MAX, r)
    v["reviewer_role"] = _enum(raw.get("reviewer_role"), "reviewer_role", ("OWNER", "DELEGATE", "TEST_FIXTURE"), r)
    v["reason"] = _s(raw.get("reason"), "reason", FIELD_MAX, r)
    v["review_minutes"] = check_decimal_string(raw.get("review_minutes"), "review_minutes", r, required=False)
    v["decided_at"] = _ts(raw.get("decided_at"), "decided_at", r)
    v["authentication"] = _authentication(raw, r)
    real = isinstance(v["authentication"], dict) and v["authentication"]["method"] in OWNER_METHODS
    if v["reviewer_role"] == "OWNER" and not real:
        r.append("reviewer_role OWNER requires an explicitly confirmed owner decision (a declared role is not authority)")
    v["owner_confirmed"] = v["reviewer_role"] == "OWNER" and real
    v["counts_as_evaluation_label"] = False          # R03-8: a fact decision is not an evaluation label; labels are a separate owner operation (EVALUATION_LABEL)
    if r:
        return None, r
    v["record_id"] = identity(v)
    return v, []


def check_withdrawal(raw) -> tuple[dict | None, list[str]]:
    """A drafter withdraws their own draft proposal (e.g. superseded by a corrected draft). Not a review decision."""
    r: list[str] = []
    if not isinstance(raw, dict):
        return None, ["withdrawal: object required"]
    w = {"kind": "ProposalWithdrawal", "schema": SCHEMA}
    w["withdrawal_id"] = _ident(raw.get("withdrawal_id"), "withdrawal_id", r)
    w["proposal_id"] = _ident(raw.get("proposal_id"), "proposal_id", r)
    w["superseded_by"] = _ident(raw.get("superseded_by"), "superseded_by", r, required=False)
    w["reason"] = _s(raw.get("reason"), "reason", FIELD_MAX, r)
    w["withdrawn_by_role"] = _enum(raw.get("withdrawn_by_role"), "withdrawn_by_role", ("DRAFTER",), r)
    w["withdrawn_at"] = _ts(raw.get("withdrawn_at"), "withdrawn_at", r)
    if r:
        return None, r
    w["record_id"] = identity(w)
    return w, []


CHECKERS = {"TaskSetup": check_task, "Source": check_source, "Fact": check_fact, "Obligation": check_obligation,
            "Assumption": check_assumption, "ModelRevision": check_revision, "ChangeProposal": check_proposal,
            "ReviewDecision": check_review, "CostEvent": check_cost,
            "Registrant": check_registrant, "SuccessionEvent": check_succession, "FactReview": check_fact_review, "ProposalWithdrawal": check_withdrawal}
ID_FIELD = {"TaskSetup": "task_id", "Source": "source_id", "Fact": "fact_id", "Obligation": "obligation_id", "Assumption": "assumption_id",
            "ModelRevision": "revision_id", "ChangeProposal": "proposal_id", "ReviewDecision": "decision_id", "CostEvent": "cost_id",
            "CounterevidenceReport": "report_id", "ExportRecord": "export_id",
            "Registrant": "registrant_id", "SuccessionEvent": "event_id", "FactReview": "review_id", "ReviewQueue": "queue_id", "WatchIntake": "intake_id", "ProposalWithdrawal": "withdrawal_id", "ProvenanceNote": "note_id"}


def check(kind: str, raw) -> tuple[dict | None, list[str]]:
    if kind in CHECKERS:
        return CHECKERS[kind](raw)
    if kind in ("CounterevidenceReport", "ExportRecord", "ReviewQueue", "WatchIntake", "ProvenanceNote"):
        if not isinstance(raw, dict) or not isinstance(raw.get(ID_FIELD[kind]), str):
            return None, [f"{kind}: object with {ID_FIELD[kind]} required"]
        rec = dict(raw, kind=kind, schema=SCHEMA); rec.pop("record_id", None); rec["record_id"] = identity(rec)
        return rec, []
    return None, [f"unknown record kind {kind!r}"]


__all__ = ["SCHEMA", "MODEL_SCHEMA", "KINDS", "EPISTEMIC", "DeltaRefusal", "check", "check_task", "check_source", "check_fact", "check_obligation",
           "check_assumption", "check_assumption_core", "check_revision", "check_proposal", "check_review", "check_cost", "assumption_core", "identity", "canonical_json", "digest", "ID_FIELD"]


# R0338-UNSIGNED-01: every package reader states this, whatever the result; a package rebuilt with every hash updated is still unsigned
AUTHENTICITY_UNSIGNED = "UNSIGNED: the hashes are self-consistent integrity metadata; they do not establish who made this package or what they intended"


# ---------------------------------------------------------------- R03-39 W02/W06: stored-data failures, saved formats, messages
# Stable, language-independent codes for a stored record or a desk file that cannot be read. They are separate from integrity failures
# (a digest or chain that does not match: *_INTEGRITY / "chain broken" / "digest mismatch"), from an unsupported version
# (UNSUPPORTED_VERSION), from a missing source document (SOURCE_MISSING) and from a feature this build does not model (UNSUPPORTED_FEATURE).
READ_FAILURES = {"E_CHAIN": 503, "RECORD_MISSING": 404, "RECORD_ACCESS_DENIED": 503, "RECORD_ENCODING": 503, "RECORD_MALFORMED": 503, "JOURNAL_DAMAGED": 503, "HISTORY_MISSING": 404, "HISTORY_INCOMPLETE": 503, "HISTORY_OTHER_WORKSPACE": 503, "HISTORY_MARKER_MISSING": 503}   # R03-39: a damaged saved line is a stored-data failure, not a bad request
UNSUPPORTED_VERSION = "UNSUPPORTED_VERSION"

# Saved formats and the versions THIS build reads. A record that names a later version of a known family is refused explicitly with
# UNSUPPORTED_VERSION before anything is calculated or saved; one with no recognisable family stays the reader's own refusal.
FORMATS = {
    "thesis.spec": ("yuclaw.thesis.spec/", ("yuclaw.thesis.spec/1", "yuclaw.thesis.spec/2", "yuclaw.thesis.spec/3", "yuclaw.thesis.spec/4")),
    "payment-calendar": ("yuclaw.payment-calendar/", ("yuclaw.payment-calendar/1", "yuclaw.payment-calendar/2", "yuclaw.payment-calendar/3", "yuclaw.payment-calendar/4")),   # /3: R03-40 wc (R0340-WC-P1); /4: R03-48 wf (opt-in opening conversion)
    "dated-ledger": ("yuclaw.dated-ledger/", ("yuclaw.dated-ledger/1", "yuclaw.dated-ledger/2")),
    "fplan.semantics": ("yuclaw.fplan-semantics/", ("yuclaw.fplan-semantics/1", "yuclaw.fplan-semantics/2", "yuclaw.fplan-semantics/3", "yuclaw.fplan-semantics/4", "yuclaw.fplan-semantics/4.1")),   # /4.1: R03-49 wf stated reading rules
    "funding-plan": ("yuclaw.funding-plan/", ("yuclaw.funding-plan/1",)),
    "content-review-item": ("yuclaw.content-review-item/", ("yuclaw.content-review-item/1",)),
    "content-decision-receipt": ("yuclaw.content-decision-receipt/", ("yuclaw.content-decision-receipt/1",)),
    "scenario": ("yuclaw.delta.scenario/", ("yuclaw.delta.scenario/1", "yuclaw.delta.scenario/2", "yuclaw.delta.scenario/3")),
    # R03-40 wa: an explicit, confirmed restart of a history shown to be lost (history_restart.py). A separate file beside the journal; builds
    # before R03-40 never read it (they read the journal exactly as before).
    "history-restart": ("yuclaw.history-restart/", ("yuclaw.history-restart/1",)),
}
FORMATS["research-project"] = ("yuclaw.research-project/", ("yuclaw.research-project/1",))          # R03-40 wc: a later project body is named, never opened as /1
FORMATS["funding-brief"] = ("yuclaw.funding-brief/", ("yuclaw.funding-brief/1",))                 # R03-40 wc: a later saved brief is listed as such, never dropped
FORMATS["etf-holdings"] = ("yuclaw.etf-holdings/", ("yuclaw.etf-holdings/1",))                    # R03-40 wc: a later snapshot is named, its date/basis/coverage not shown as /1
FORMATS["company-etf-link"] = ("yuclaw.company-etf-link/", ("yuclaw.company-etf-link/1",))        # R03-40 wc: a later link is named, never shown as a current /1 relationship
FORMAT_WORDS = {"thesis.spec": ("saved question", "question enregistrée"), "payment-calendar": ("payment calendar", "calendrier de paiements"),
                "dated-ledger": ("dated ledger", "registre daté"), "fplan.semantics": ("funding plan", "plan de financement"), "funding-plan": ("funding plan", "plan de financement"),
                "content-review-item": ("content review item", "texte à revoir"), "content-decision-receipt": ("content decision", "décision sur un texte"), "scenario": ("saved scenario", "scénario enregistré"),
                "history-restart": ("history restart acknowledgement", "reprise d’historique")}
FORMAT_WORDS.update({"research-project": ("research project", "projet de recherche"), "funding-brief": ("saved funding brief", "note de financement enregistrée"), "etf-holdings": ("holdings snapshot", "relevé d’avoirs"), "company-etf-link": ("company-to-fund link", "lien entreprise-fonds")})   # R03-40 wc


def later_version(family: str, schema) -> bool:
    """True when `schema` names a version of `family` that this build does not implement (a later build wrote it)."""
    prefix, known = FORMATS[family]
    return isinstance(schema, str) and schema.startswith(prefix) and schema not in known


def require_supported(family: str, schema, what: str = "") -> None:
    """Refuse a record of a later version of a known saved format, before calculation or save (R03-39 W06)."""
    if later_version(family, schema):
        prefix, known = FORMATS[family]
        raise DeltaRefusal(UNSUPPORTED_VERSION, f"{what or FORMAT_WORDS[family][0]} is saved as {schema!r}, a later version than this build reads "
                                                f"({', '.join(known)}); it was not opened, calculated or changed. Open it with the build that saved it, or a later one")


# French meaning of refusal codes that reach customer pages (R03-39 W02/T7). Keyed by the stable code; the code itself is never translated.
# View modules keep their own tables (project_view, funding_view, …); desk.refusal_text() consults them first, then this one, then the family.
REFUSALS_FR = {
    "RECORD_MISSING": "Un fichier dont cette page a besoin est introuvable.",
    "RECORD_ACCESS_DENIED": "Un fichier dont cette page a besoin ne peut pas être lu (droits d’accès).",
    "RECORD_ENCODING": "Un fichier dont cette page a besoin contient des octets qui ne sont pas du texte UTF-8 valide.",
    "RECORD_MALFORMED": "Un fichier dont cette page a besoin n’est pas un JSON (ou une archive) valide.",
    "ETF_NOT_AVAILABLE_AT_CUTOFF": "Les avoirs du fonds maintenant enregistrés ne sont pas établis comme publiés à la date limite de recherche. Rien n’a été enregistré.",
    "SCENARIO_BASE_MISSING": "Cet enregistrement n’indique pas de quelle version enregistrée il part. Ouvrez la dernière version et enregistrez de nouveau à partir de celle-ci. Rien n’a été enregistré.",
    "CALENDAR_NEWER_SAVED": "Une révision plus récente de ce calendrier a été enregistrée après l’ouverture de cette page. Rien n’a été enregistré.",
    "CALENDAR_BASE_MISSING": "Cet enregistrement n’indique pas de quelle révision enregistrée il part. Rien n’a été enregistré.",
    "SCENARIO_NEWER_SAVED": "Une version plus récente de ce scénario a été enregistrée après l’ouverture de cette page. Rien n’a été enregistré.",
    "JOURNAL_DAMAGED": "Un historique enregistré de cet espace contient une ligne endommagée. Rien n’a été écrit dans ce fichier et aucune ligne n’a été ignorée.",
    "HISTORY_OTHER_WORKSPACE": "L’historique de recherche de cet espace contient des enregistrements faits dans un autre espace de travail. Il n’a pas été lu comme celui de cet espace et rien n’a été enregistré.",   # R03-52 xr
    "HISTORY_MARKER_MISSING": "Un petit fichier de l’historique de recherche de cet espace (review/research.head.json ou review/research.identity.json) est absent ; sans lui, les enregistrements de cet historique ne peuvent pas être montrés complets. Le fichier d’historique n’a pas été modifié ni lu comme complet, et rien n’a été enregistré.",   # R03-52 xr
    UNSUPPORTED_VERSION: "Cet enregistrement a été créé par une version plus récente de YUCLAW, que cette version ne sait pas lire. Il n’a été ni ouvert, ni calculé, ni modifié.",
    "DESK": "Élément inconnu ou non autorisé dans ce bureau.",
    "CASE": "Le dossier de financement de cette société n’est pas valide.",
    "SCENARIO_STORE": "Cette demande sur un scénario est refusée.",            # R0339-IR-06: neutral; the cause is in the translated detail
    "SCENARIO_UNKNOWN": "Ce scénario enregistré est introuvable.",
    # R03-48 wf: stated allocation (yuclaw.cash-allocation/1) and stated debt terms (yuclaw.debt-terms/1); nothing is saved by either
    "ALLOC_INPUT": "Cette affectation indiquée n’est pas valide. Rien n’a été calculé ni enregistré.",
    "ALLOC_PRECISION": "Un montant de cette affectation n’a pas de décimale finie ; rien n’est arrondi, donc aucune réponse n’est donnée.",
    "ALLOC_LIMIT": "La limite de recherche de l’affectation est dépassée. Rien n’a été cherché.",
    "ALLOC_UNDATED": "Un élément sans date ne peut pas être affecté. Indiquez sa date ; aucune règle pour les éléments sans date n’est supposée ici.",
    "ALLOC_SCOPE": "Cette trace par réserve couvre les plans avec réserves, encaissements datés, obligations datées et virements seulement.",
    "ALLOC_INVARIANT": "Une réserve ne se rapproche pas ; aucun résultat n’est affiché.",
    "DEBT_TERMS_INPUT": "Ces modalités de dette indiquées ne sont pas valides. Rien n’a été calculé ni enregistré.",
    "DEBT_TERMS_LIMIT": "La limite des modalités de dette est dépassée. Rien n’a été calculé.",
    "DEBT_TERMS_INVARIANT": "Une obligation apparaîtrait deux fois ou disparaîtrait ; aucun résultat n’est affiché.",
    "SEARCH_INPUT": "Cette recherche n’est pas valide (variables, options ou champs). Rien n’a été cherché.",
    "SEARCH_LIMIT": "Trop de combinaisons à tester ; listez moins d’options. Rien n’a été cherché.",
    "UNDATED_BOUND_INPUT": "Une limite indiquée pour un encaissement sans date n’est pas un nombre. Rien n’a été calculé.",
    "DILUTION_INPUT": "Ces modalités de bons de souscription ou de conversion ne sont pas valides. Rien n’a été calculé.",
    # R03-49 wd: saved financing terms of a plan version (yuclaw.plan-financing-terms/1)
    "FTERMS_STALE_PLAN": "Le plan a une version plus récente que celle sur laquelle ces modalités ont été prévisualisées. Rien n’a été enregistré.",
    "FTERMS_STALE_TARGET": "Des modalités plus récentes ont été enregistrées pour ce plan après cet aperçu. Rien n’a été enregistré.",
    "FTERMS_STALE_PREVIEW": "Cet aperçu ne correspond plus à ces modalités, à cette version du plan ou aux modalités qu’il remplace. Rien n’a été enregistré.",
    "FSTRESS_INPUT": "Cette mise sous tension du plan n’est pas valide. Rien n’a été calculé.",
    "FSTRESS_LIMIT": "La limite de la mise sous tension du plan est dépassée. Rien n’a été cherché.",
    "CALENDAR_FX_STRICT": "Selon la règle stricte choisie, une unité d’élément ou un taux de change de ce calendrier est contradictoire. Rien n’a été enregistré.",
    # R03-47 codes that reached pages without a French meaning (FrenchCodeInventory failed on 30f57341); classified by R03-48 wf
    "PAIR_STALE": "Le plan a changé depuis l’ouverture de cette page. Rien n’a été calculé.",
    "PAIR_SAME": "Les deux encaissements choisis sont identiques. Rien n’a été calculé.",
    "PAIR_SOURCE": "Une source liée à ce plan n’est pas confirmée. Rien n’a été calculé.",
    "PAIR_RECEIPT": "Cet encaissement ne peut pas servir à la recherche sur deux encaissements. Rien n’a été calculé.",
    "PAIR_LIMIT": "Les listes donnent plus de 64 paires. Rien n’a été calculé.",
    "FUNDING_PLAN": "Ce plan de financement n’appartient pas à ce projet ou n’est plus actuel.",
    "DEFERRED_OFFLINE": "Le mode hors ligne ne permet que les dépôts déjà en cache ; rien n’a été téléchargé.",
    "SCENARIO_INPUT": "Saisie du scénario non valide. Rien n’a été calculé ni enregistré.",
    "SCENARIO_NAME": "Nom de scénario non valide. Rien n’a été enregistré.",
    "SCENARIO_SCHEMA": "Ce scénario enregistré est d’un format que cette version ne lit pas.",
    "SCENARIO_SELECTION": "Sélection de scénarios non valide.",
    "SCENARIO_PATHS": "Un chemin d’hypothèse est inconnu pour ce dossier. Rien n’a été calculé.",
    "SCENARIO_PARENT_MISSING": "La version d’origine de ce scénario est introuvable. Rien n’a été enregistré.",
    "SCENARIO_REVISION_STALE": "Une version plus récente de ce scénario existe ; ouvrez-la avant d’enregistrer. Rien n’a été enregistré.",
    "SCENARIO_REVISION_EXISTS": "Cette version du scénario existe déjà. Rien n’a été enregistré.",
    "SCENARIO_UNIT_NEEDED": "Indiquez l’unité de ce scénario dans l’aperçu converti ; rien n’est supposé.",
    "SCENARIO_SHARES": "Le nombre d’actions du dossier n’est pas utilisable. Rien n’a été calculé.",
    "RESEARCH_UNKNOWN": "Cet enregistrement de recherche est introuvable.",
    "RESEARCH_SCHEMA": "Le journal de recherche contient un enregistrement d’un format que cette version ne lit pas ; il est refusé, pas ignoré.",
    "RESEARCH_KIND": "Cet enregistrement n’est pas du type attendu ici.",
    "RESEARCH_TOO_LARGE": "Cet enregistrement dépasse la taille permise. Rien n’a été enregistré.",
    "RESEARCH_REVISION_EXISTS": "Cette révision existe déjà. Rien n’a été enregistré.",
    "THESIS": "La question enregistrée ne peut pas être utilisée.",
    "THESIS_SPEC": "Cette question enregistrée n’est pas une spécification valide.",
    "THESIS_INPUT": "Saisie de la question non valide. Rien n’a été enregistré.",
    "THESIS_BASELINE": "Le scénario de base de cette question est introuvable ou a changé.",
    "THESIS_SOURCE": "Une source citée par cette question ne peut pas être utilisée.",
    "THESIS_UNRESOLVED": "Une donnée de cette question n’est pas résolue ; rien n’a été calculé.",
    "THESIS_RELEASE": "Une condition de libération de cette question n’est pas valide.",
    "THESIS_UNSUPPORTED_TEMPLATE": "Ce modèle de question n’est pas pris en charge.",
    "THESIS_UNSUPPORTED_OPERATOR": "Cet opérateur de comparaison n’est pas pris en charge.",
    "THESIS_UNSUPPORTED_TEXT": "Ce texte n’est pas pris en charge dans une question.",
    "QUESTION": "Cette question ne peut pas être utilisée.",
    "QUESTION_STALE": "Cette question a changé depuis l’ouverture de la page ; ouvrez la dernière version. Rien n’a été enregistré.",
    "QUESTION_NOT_DRAFT": "Seul un brouillon peut être modifié ici. Rien n’a été enregistré.",
    "QUESTION_REBASE": "Cette question ne peut pas être reportée sur ce dossier. Rien n’a été enregistré.",
    "QUESTION_REBASE_VERSION": "La version demandée de la question est introuvable.",
    "SOURCE": "Le document source ne peut pas être utilisé.",
    "SOURCE_MISSING": "Le document source n’est pas présent dans l’archive locale.",
    "SOURCE_INDEX": "L’index des sources locales ne peut pas être lu.",
    "SOURCE_UNAVAILABLE": "Cette cellule ne peut pas être lue. Le projet est inchangé.",
    "PASSAGE_NOT_FOUND": "Le passage cité n’a pas été retrouvé dans le document archivé.",
    "QUOTE_NOT_IN_SOURCE": "La citation ne figure pas dans le document archivé.",
    "NO_DOCUMENT": "Aucun document archivé ne correspond à cette référence.",
    "CALENDAR_INPUT": "Saisie du calendrier non valide. Rien n’a été enregistré.",
    "CALENDAR_LIMIT": "La limite du calendrier est dépassée (36 mois, 200 événements). Rien n’a été enregistré.",
    "LEDGER_INPUT": "Saisie du registre daté non valide. Rien n’a été calculé ni enregistré.",
    "LEDGER_LEVER": "Ce levier ne s’applique pas à ce registre daté. Rien n’a été calculé.",
    "LEDGER_LIMIT": "La limite du registre daté est dépassée. Rien n’a été calculé.",
    "LEDGER_INVARIANT": "Le registre daté n’est pas cohérent ; rien n’a été calculé.",
    "STRESS": "Ce test de résistance ne peut pas être effectué.",
    "STRESS_LEVER": "Ce levier n’est pas permis dans ce test. Rien n’a été calculé.",
    "STRESS_LIMIT": "La limite du test est dépassée. Rien n’a été calculé.",
    "STRESS_AXES": "Les axes du test ne sont pas valides. Rien n’a été calculé.",
    "STRESS_STALE": "La question a changé depuis le test ; refaites-le. Rien n’a été enregistré.",
    "STRESS_CELL": "Cette cellule du test est inconnue.",
    "CALC_PRECISION": "Une valeur de ce calcul ne peut pas être traitée exactement : rien n’est arrondi, donc aucune réponse n’est donnée.",   # R0339-IR-10: neutral; the cause is in the detail
    "WB_INVALID": "Ce classeur n’est pas valide. Rien n’a été enregistré.",
    "WB_FORBIDDEN": "Ce classeur modifie une cellule qui ne doit pas l’être. Rien n’a été enregistré.",
    "WB_LIMIT": "Ce classeur dépasse les limites permises. Rien n’a été enregistré.",
    "WB_NUMBER": "Une valeur du classeur n’est pas un nombre valide. Rien n’a été enregistré.",
    "WB_STALE": "Le classeur ne correspond plus à l’aperçu ; inspectez-le de nouveau. Rien n’a été enregistré.",
    "WB_RETURN": "Ce classeur ne peut pas servir de scénario. Rien n’a été enregistré.",
    "WB_NOT_SAVABLE": "Ce classeur ne peut pas être enregistré dans cet état. Rien n’a été enregistré.",
    "WB_UNKNOWN_EXPORT": "Ce classeur ne correspond à aucun export de ce bureau. Rien n’a été enregistré.",
    "WB_INTERRUPTED": "Un enregistrement précédent a été interrompu ; rien n’a été enregistré cette fois.",
    "WORKBOOK_TYPE": "Seuls les fichiers .xlsx sont lus.",
    "WORKBOOK_LIMIT": "Ce classeur dépasse les limites permises. Rien n’a été lu.",
    "WORKBOOK_PERIOD_IDENTITY": "Les périodes de ce classeur ne correspondent pas à celles du dossier. Rien n’a été enregistré.",
    "STALE_WORKBOOK": "Ce classeur ne correspond plus à la question ; exportez-en un nouveau.",
    "TEMPLATE_UNSUPPORTED_CASE": "Ce modèle de classeur ne couvre qu’un compte de trésorerie non affecté ; ce dossier reste dans le modèle YUCLAW.",
    "TEMPLATE_UNKNOWN": "Modèle de classeur inconnu.",
    "TEMPLATE_INVALID": "Ce modèle de classeur n’est pas valide.",
    "MAPPING_INVALID": "Cette correspondance de cellules n’est pas valide. Rien n’a été enregistré.",
    "MAPPING_STALE": "Cette correspondance ne correspond plus au classeur ; refaites-la.",
    "PACKAGE_INVALID": "Ce dossier reçu n’est pas valide. Rien n’a été importé.",
    "PACKAGE_INTEGRITY": "L’intégrité de ce dossier reçu ne se vérifie pas (une empreinte ne correspond pas). Rien n’a été importé.",
    "PACKAGE_SCHEMA_UNSUPPORTED": "Ce dossier reçu est d’un format ou d’une version que cette version ne lit pas. Rien n’a été importé.",
    "PACKAGE_TOO_LARGE": "Ce dossier reçu dépasse la taille permise. Rien n’a été lu.",
    "PACKAGE_UNREADABLE": "Ce dossier reçu ne peut pas être lu. Rien n’a été importé.",
    "PACKAGE_COMPONENT_MISSING": "Un élément requis manque dans ce dossier reçu. Rien n’a été importé.",
    "PACKAGE_COMPONENT_CHANGED": "Un élément de ce dossier reçu a été modifié. Rien n’a été importé.",
    "PACKAGE_INCOMPLETE": "Ce dossier reçu est incomplet. Rien n’a été importé.",
    "UNSUPPORTED_PACKAGE_VERSION": "Ce dossier reçu demande une version plus récente du lecteur. Rien n’a été rejoué.",
    "UNSUPPORTED_ENGINE_VERSION": "Ce dossier reçu utilise une version de calcul que ce lecteur ne connaît pas. Rien n’a été rejoué.",
    "UNSUPPORTED_COMPONENT": "Un élément de ce dossier reçu est d’un format non pris en charge. Rien n’a été rejoué.",
    "PACKAGE_ALTERED": "Un élément de ce dossier reçu ne correspond pas à son empreinte enregistrée. Rien n’a été calculé ni importé.",
    "PACKAGE_CONTENT": "Ce dossier reçu contient des fichiers inattendus ou dépasse la taille permise. Rien n’a été calculé ni importé.",
    "SEMANTICS_UNSUPPORTED": "Ce dossier reçu utilise des règles que ce lecteur n’applique pas. Rien n’a été calculé.",
    "NOT_A_ZIP": "Ce fichier n’est pas une archive .zip lisible.",
    "ARCHIVE_UNREADABLE": "Cette archive ne peut pas être lue.",
    "CONTENT_ITEM": "Ce texte proposé n’est pas valide. Rien n’a été enregistré.",
    "CONTENT_STALE": "Ce brouillon a été modifié après son ouverture ; ouvrez la dernière version et décidez de nouveau.",
    "BOARD_NOTE": "Note du tableau non valide. Rien n’a été enregistré.",
    "BOARD_COLUMN": "Colonne du tableau non valide. Rien n’a été enregistré.",
    "COMPARE_SELECTION": "Sélection à comparer non valide.",
    "NOTEBOOK_INPUT": "Saisie du carnet non valide. Rien n’a été enregistré.",
    "PRIORITY_INPUT": "Saisie de l’analyse de priorité non valide. Rien n’a été enregistré.",
    "CORRECTION_PREVIEW_STALE": "La correction a changé depuis l’aperçu ; prévisualisez de nouveau. Rien n’a été appliqué.",
    "OWNER_CONFIRMATION_REQUIRED": "Une confirmation distincte est nécessaire ; rien n’a été enregistré.",
    "OWNER_ACTION_STALE": "Les données ont changé après l’aperçu ; ouvrez la dernière version. Rien n’a été enregistré.",
    "NOT_AN_ISOLATED_WORKSPACE": "Ce bureau n’est pas une copie isolée : rien n’a été enregistré.",
    "OPERATION_UNKNOWN": "Opération inconnue.",
    "PREPARATION_MARKER_UNREADABLE": "Le marqueur de préparation de cet espace (ISOLATED_WORKSPACE.json) ne peut pas être utilisé.",   # R0340-ERR-01: the next action is desk.NEXT_ACTION
    "SRCREV_REFERENCE": "Référence non valide\u00a0: elle s’écrit IDENTIFIANT@RÉVISION. Rien n’a été écrit.",
    "INPUT_INVALID": "Saisie non valide.",
    # R03-40 wd
    "SOURCE_CUTOFF": "La date limite de recherche n’est pas valide.",
    # R03-40 wa
    "HISTORY_MISSING": "Un historique enregistré de cet espace est absent, alors que d’autres enregistrements montrent qu’il existait. Il n’a pas été lu comme un historique vide et rien n’a été enregistré.",
    "E_CHAIN": "Le registre des faits de cet espace (delta.jsonl) ne suit plus sa chaîne d’empreintes\u00a0: un enregistrement a été modifié, retiré ou déplacé, ou une ligne est endommagée. Rien n’en a été lu et rien n’a été écrit.",
    "HISTORY_RESTART_UNKNOWN": "Ce n’est pas un historique enregistré de cet espace. Rien n’a été écrit.",
    "HISTORY_RESTART_ALREADY": "Cet historique a déjà été repris pour ces preuves. Rien de plus n’a été écrit.",
    "HISTORY_RESTART_NOT_NEEDED": "Il ne manque actuellement aucun enregistrement à cet historique. Rien n’a été écrit.",
    "HISTORY_RESTART_NAME": "Le nom du fichier n’a pas été saisi exactement. Rien n’a été écrit.",
    "HISTORY_RESTART_STALE": "Les preuves ont changé depuis l’ouverture de l’aperçu. Rouvrez l’aperçu. Rien n’a été écrit.",
    "HISTORY_RESTART_NOT_WRITTEN": "La reprise n’a pas pu être enregistrée ou n’a pas pris effet. Rien n’a été repris et l’historique reste refusé.",
    "HISTORY_INCOMPLETE": "Un historique enregistré de cet espace ne contient plus des enregistrements que d’autres enregistrements montrent qu’il contenait. Il n’a pas été lu comme complet et rien n’a été enregistré.",
    "HISTORY_RESTART_IMPOSSIBLE": "Cet historique ne peut pas être repris ici\u00a0: même avec une reprise enregistrée, sa lecture serait encore refusée. Rien n’a été écrit.",
    "HISTORY_RESTART_CHANGED": "La reprise a été enregistrée, mais l’historique a changé entre-temps et reste refusé. Rouvrez l’aperçu.",
    # R03-40 wc
    "PACKAGE_BLOCKED": "Ce projet ne peut pas être mis en dossier complet\u00a0: un enregistrement requis ne peut pas être transmis tel quel. Rien n’a été exporté ni enregistré.",
    "PACKAGE_EXCLUSION_NOT_NEEDED": "Seul un enregistrement qui bloque le dossier peut en être exclu. Rien n’a été exporté.",
    "PACKAGE_EXCLUSION_INPUT": "Un enregistrement à exclure s’écrit IDENTIFIANT@RÉVISION. Rien n’a été exporté.",
    "CALENDAR_QUOTATION_CONTRACT": "Un taux coté en devise de l’élément par devise du calendrier ne s’enregistre que sous le contrat de calcul exact (payment-calendar/3). Rien n’a été enregistré.",
    # R03-40 wb: customer-reachable codes that had only the generic or family sentence (generated from evidence wb/tools/fr_entries.py)
    "ACCEPT_REQUIRES_OWNER": "Accepter une lecture est une décision du propriétaire, prise par les écrans de revue existants\u00a0; cet espace n’enregistre que des brouillons. Rien n’a été enregistré.",
    "BINDING": "Cette proposition de liaison n’est pas complète ou pas valide. Rien n’a été enregistré.",
    "BINDING_EXISTS": "Une règle désigne déjà exactement ce document\u00a0; la liaison existante est conservée. Rien n’a été enregistré.",
    "BINDING_PREVIEW_STALE": "Cet aperçu ne correspond plus aux données. Rien n’a été enregistré.",
    "EVIDENCE_PREVIEW_STALE": "Cet aperçu du changement de preuve ne correspond plus au document, au dossier ou au résultat prévu. Rien n’a été enregistré.",   # R03-49 wr
    "EVIDENCE_NOTHING_TO_CONFIRM": "Aucun changement de preuve n’attend de confirmation pour ce document. Rien n’a été enregistré.",   # R03-49 wr
    "CITECTX_ABSTAIN": "Aucune association ne peut être rédigée pour cette citation. Rien n’a été enregistré.",
    "CITECTX_CONFLICT": "L’énoncé contredit le document\u00a0; une association contradictoire n’est pas enregistrée depuis cette page. Rien n’a été enregistré.",
    "CONTEXT_INPUT": "Le contexte demandé n’est pas valide\u00a0: le type de période doit être INSTANT ou DURATION. Rien n’a été enregistré.",
    "PROPOSAL_DOCUMENT": "Ce document n’est pas une empreinte sha256 valide ou n’est pas dans l’archive vérifiée de cet espace.",
    "PROPOSAL_SCHEMA": "La proposition contient des champs ou des valeurs que cette page n’accepte pas. Rien n’a été exécuté.",
    "PROVIDER_NO_DOCUMENT": "Aucun document fictif d’entraînement ne convient à cet exemple\u00a0; rien n’a été vérifié.",
    "SOURCE_CONTEXT_MISMATCH": "Le contexte source de la proposition ne correspond pas au dossier de la question. Rien n’a été enregistré.",
    "SOURCE_REQUEST": "Cette demande de source est incomplète\u00a0: indiquez l’entité, la mesure, la période et un type de source de la liste. Rien n’a été enregistré.",
    "SRCREV_PARTITION_NOT_CLOSED": "Chaque élément touché par cette révision de source doit recevoir une disposition. Rien n’a été prévisualisé ni écrit.",
    "SRCREV_TIME": "Une date ou une heure de cette révision n’a pas la forme attendue. Rien n’a été écrit.",
    "ROUTE_AUTHORITY": "Une proposition ne peut pas se déclarer elle-même acceptée\u00a0: accepter un fait est une étape de revue distincte. Rien n’a été enregistré.",
    "ROUTE_BINDING": "Cette demande de revue est incomplète ou a été modifiée après sa liaison. Rien n’a été enregistré.",
    "ROUTE_UNSUPPORTED": "Ce type de proposition, de tâche ou d’état n’est pas pris en charge. Rien n’a été enregistré.",
    "REVIEW_ACTION": "Cette action de revue n’est pas valide pour cette question. Rien n’a été enregistré.",
    "REVIEW_OVERLAY": "Un enregistrement de revue désigne un groupe inconnu\u00a0; l’espace de revue ne peut pas être affiché.",
    "CASE_CITES_AFTER_CUTOFF": "Ce dossier cite des sources disponibles après la date limite d’information de la question. Rien n’a été enregistré.",
    "CHANGES": "Cette fiche de changement est introuvable.",
    "CONDITION_CHANGED": "Les deux versions de la question ne posent pas la même condition\u00a0; une proposition ne compare qu’une condition. Rien n’a été enregistré.",
    "CORRECTION_EMPTY": "Le dossier proposé est identique au dossier enregistré\u00a0: il n’y a rien à proposer. Rien n’a été enregistré.",
    "CORRECTION_ENTITY": "Une correction reste sur une seule entité\u00a0; une autre entité demande un nouveau dossier. Rien n’a été enregistré.",
    "CORRECTION_IDENTITY": "Cet identifiant de question existe déjà\u00a0; une correction séparée doit avoir une identité nouvelle. Rien n’a été enregistré.",
    "CORRECTION_INCOMPLETE": "Cette correction n’a pas de source de remplacement fiable\u00a0; elle ne peut pas être appliquée comme preuve propre. Rien n’a été enregistré.",
    "DERIVED_BEFORE_INPUTS": "Une valeur dérivée serait publique avant les valeurs dont elle dépend. Rien n’a été enregistré.",
    "DERIVED_INPUT_NOT_PREVIEWED": "Un montant dérivé n’est enregistré qu’à partir d’un aperçu de ses opérandes. Rien n’a été enregistré.",
    "DERIVED_INPUT_STALE": "Le pont ou les opérandes du montant dérivé ont changé après l’aperçu. Rien n’a été enregistré.",
    "DUPLICATE_ID": "Cet identifiant est déjà enregistré. Rien n’a été enregistré.",
    "DUPLICATE_OBLIGATION": "Cette obligation est déjà enregistrée (même entité, contrepartie, type, plafond et dates)\u00a0; un même contrat n’est pas compté deux fois. Rien n’a été enregistré.",
    "FUTURE_TIMESTAMP": "Une date d’observation, de création ou de décision est postérieure au moment de l’enregistrement. Rien n’a été enregistré.",
    "INVALID_RECORD": "Cet enregistrement n’est pas valide pour le registre. Rien n’a été enregistré.",
    "NOT_APPROVED": "Cette proposition n’est pas approuvée, ou son approbation ne correspond plus\u00a0; rien n’a été appliqué.",
    "OP_ID": "L’identifiant d’opération n’est pas valide (8 à 128 caractères A-Z a-z 0-9 . _\u00a0: -). Rien n’a été enregistré.",
    "E_OP_CONFLICT": "Cet identifiant d’opération a déjà servi pour un contenu différent. Rien n’a été enregistré.",
    "STALE_FACT_REVIEW": "La revue porte sur une autre version du fait que celle du registre. Rien n’a été enregistré.",
    "STALE_SOURCES": "Le dossier de la question a changé après la rédaction de cette proposition\u00a0; rien n’a été appliqué.",
    "SUPPORT_AUTHORITY": "Un dossier d’appui ne peut pas enregistrer un changement appliqué. Rien n’a été enregistré.",
    "UNKNOWN_FACT": "Ce fait est introuvable dans le registre. Rien n’a été enregistré.",
    "UNKNOWN_PROPOSAL": "Cette proposition est introuvable.",
    "UNKNOWN_SUPERSEDED_RECORD": "L’enregistrement que celui-ci doit remplacer est introuvable. Rien n’a été enregistré.",
    "UNKNOWN_SUPERSEDED_SOURCE": "La source que celle-ci doit remplacer est introuvable. Rien n’a été enregistré.",
    "OWNER_OPERATION": "Cette opération n’a pas de confirmation du propriétaire prévue sur cette page. Rien n’a été enregistré.",
    "OWNER_PACKET": "Aucun enregistrement de revue n’existe encore pour cette question\u00a0; le dossier de revue n’a pas été produit.",
    "OWNER_PENDING_LIMIT": "Trop de confirmations sont en attente. Rien n’a été enregistré.",
    "E_TORN_TAIL": "Une écriture interrompue a laissé une fin de ligne incomplète dans le registre de cet espace. Rien n’y a été écrit.",
    "E_SHORT_WRITE": "L’écriture dans le registre n’a pas pu être terminée (écriture partielle)\u00a0; l’enregistrement n’est pas annoncé comme fait.",
    "CONTENT_DECISIONS_CHANGED": "L’historique des décisions sur les textes ne correspond pas à ses propres empreintes\u00a0; rien n’en est lu.",
    "NOTEBOOK": "Ce carnet (ou cette version) est introuvable ou n’est pas intact.",
    "ACCRETION_RANGE": "Cette date est hors de la table de désactualisation de l’instrument\u00a0; rien n’est extrapolé ni calculé.",
    "BRIDGE_ENDPOINT": "Une des versions comparées ne peut pas être évaluée\u00a0; le pont n’est pas calculé.",
    "BRIDGE_LIMIT": "Trop de groupes d’hypothèses pour ce pont\u00a0; rien n’a été calculé.",
    "BRIDGE_ORDER": "L’ordre déclaré doit nommer chaque groupe une seule fois\u00a0; rien n’a été calculé.",
    "BRIDGE_UNRESOLVED": "Avec ces hypothèses mélangées, la marge déterminante n’est pas établie\u00a0; le pont n’est pas calculé.",
    "COMPARE_LIMIT": "Trop de combinaisons demandées pour cette comparaison\u00a0; rien n’a été évalué.",
    "CONTRACTUAL_NOT_DEFERRABLE": "Une obligation contractuelle ou sourcée ne peut pas être modifiée ni reportée par un levier de redressement\u00a0; rien n’a été calculé.",
    "COVERAGE_ARITHMETIC": "Les catégories de ce fonds ne totalisent pas 100\u00a0; rien n’est normalisé ni calculé.",
    "CURRENCY_MISMATCH": "Ce montant n’est pas dans la devise exigée par cet élément du modèle\u00a0; aucune conversion implicite n’est faite.",
    "DUPLICATE_SLOT": "Un même élément du modèle est renseigné deux fois\u00a0; rien n’a été calculé.",
    "FPLAN_PRECISION": "Un montant intermédiaire n’a pas de forme décimale exacte selon le contrat de calcul exact\u00a0; rien n’a été arrondi ni présenté.",
    "FX_RATE_INVALID": "Ce taux de change n’est pas un nombre positif exact\u00a0; rien n’est converti.",
    "FX_RATE_CONFLICT": "Deux taux de la même paire de devises à la même date sont en désaccord\u00a0; rien n’a été enregistré.",   # R03-51 xf (XF-FX-CONFLICT-01)
    "FX_RATE_REQUIRED": "Un taux daté et sa source sont nécessaires\u00a0; aucun taux implicite ou «\u00a0le plus récent\u00a0» n’est utilisé, rien n’est converti.",
    "INCOMPLETE_MODEL": "Des éléments du modèle ne sont pas renseignés\u00a0; rien n’a été calculé.",
    "INVERSE_BOUNDS": "Les bornes ou la limite d’évaluations de cette recherche ne sont pas valides\u00a0; rien n’a été calculé.",
    "INVERSE_DOMAIN": "Les montants à tester ne sont pas valides\u00a0; rien n’a été calculé.",
    "NEGATIVE_UNSIGNED_INPUT": "Cette valeur ne peut pas être négative\u00a0; rien n’a été calculé.",
    "NONFINITE_OUTPUT": "Le calcul a produit une valeur non finie\u00a0; aucun résultat n’est présenté.",
    "NONPOSITIVE_SHARES": "Le nombre d’actions doit être strictement positif\u00a0; rien n’a été calculé.",
    "NOTEBOOK_ARITHMETIC": "Les catégories de ce carnet ne totalisent pas la répartition indiquée\u00a0; rien n’est normalisé ni enregistré.",
    "NOTEBOOK_WEIGHTS": "Les pondérations de ce carnet ne sont pas valides\u00a0; rien n’est normalisé ni enregistré.",
    "PRIORITY_EMPTY": "Cette question n’a aucune question ouverte à analyser.",
    "PRIORITY_HORIZON": "L’horizon des variantes diffère de celui de cette question\u00a0: elles ne sont pas comparables.",
    "PRIORITY_MIXED_UNITS": "Les variantes et cette question ne sont pas dans la même unité\u00a0: elles ne peuvent pas être comparées.",
    "PRIORITY_POLICY": "Cette politique de financement n’est pas celle que cette question prend en charge.",
    "QINV_MODEL": "Le modèle n’accepte pas cette valeur ici, ou la condition ne varie pas en ligne droite sur cet intervalle\u00a0; aucune réponse n’est donnée.",
    "QINV_UNKNOWN": "La condition ne peut pas être décidée quelque part dans l’intervalle\u00a0; aucune réponse n’est donnée.",
    "RECONCILIATION": "Le registre recalculé ne se rapproche pas (paiements effacés ou solde final incohérent)\u00a0; aucun résultat n’est présenté.",
    "RESTRICTED_DOUBLE_SPEND": "Une réserve affectée serait dépensée deux fois\u00a0; rien n’a été calculé.",
    "UNIT_MISMATCH": "Ce montant n’est pas dans l’unité exigée par cet élément du modèle\u00a0; rien n’est converti ni calculé.",
    "UNKNOWN_SLOT": "Cet élément du modèle est inconnu\u00a0; rien n’a été calculé.",
    "SCENARIO_PACKAGE": "Le dossier ou le calcul a changé depuis l’enregistrement de cette version\u00a0; aucun dossier de scénario n’a été produit.",
    "APPROVAL_ALREADY_USED": "Cette approbation a déjà servi pour une autre copie\u00a0; une approbation ne s’applique qu’une fois. Rien n’a été écrit.",
    "APPROVAL_EXISTS": "Une approbation avec cet identifiant existe déjà. Rien n’a été écrit.",
    "APPROVAL_MISMATCH": "Cette approbation ne correspond pas à ce classeur, cette correspondance, ces périodes, ce dossier ou cette sortie. Rien n’a été écrit.",
    "APPROVAL_NOT_CONFIRMED": "Une approbation réelle de classeur doit porter une confirmation locale explicite du propriétaire\u00a0; les approbations héritées, importées ou forgées sont refusées. Rien n’a été écrit.",
    "COPY_VERIFY_AFTER_WRITE": "La copie a été écrite, mais le fichier présent sous ce nom ne correspond plus à ce qui a été écrit\u00a0; aucune application réussie n’est annoncée.",
    "COPY_VERIFY_FAILED": "La copie écrite ne se vérifie pas\u00a0; aucune application réussie n’est enregistrée.",
    "FIXTURE_STORE": "Ce registre d’approbations ne convient pas à cette action (registre FICTIF de démonstration ou registre réel). Rien n’a été écrit.",
    "NO_CELL_CHANGE": "Ce changement ne modifie aucune cellule d’entrée du classeur\u00a0: il n’y a rien à reporter. Rien n’a été écrit.",
    "ORIGINAL_CHANGED": "Les octets du classeur d’origine ne correspondent plus à ceux de la proposition, ou ont changé pendant l’application. Le classeur d’origine n’a pas été modifié\u00a0; aucune copie n’est annoncée.",
    "OUTPUT_EXISTS": "Le fichier de sortie existe déjà ou le dossier de sortie n’est pas sûr\u00a0; rien n’est écrasé.",
    "PERIOD_BASIS_CHANGED": "Les intervalles du classeur ne sont plus ceux du dossier. Rien n’a été écrit.",
    "PERIOD_IDENTITY_INCONSISTENT": "Les périodes du classeur ou du dossier ne sont pas cohérentes entre elles. Rien n’a été écrit.",
    "PERIOD_MISMATCH": "Les périodes du classeur diffèrent de celles de la question. Rien n’a été écrit.",
    "PROPOSAL_ALTERED": "Cette proposition ne correspond pas à son empreinte enregistrée. Rien n’a été écrit.",
    "TARGET_IS_FORMULA": "Une cellule visée contient une formule\u00a0; l’application sur copie n’écrit que des valeurs. Rien n’a été écrit.",
    "TEMPLATE_CELL_MISSING": "Une cellule nommée attendue par le modèle de classeur est absente. Rien n’a été écrit.",
    "TEMPLATE_CELL_NOT_SINGLE": "Une cellule nommée du modèle de classeur ne désigne pas une seule cellule. Rien n’a été écrit.",
    "TEMPLATE_PERIOD": "Une clé de période ne peut pas servir dans un nom défini du classeur. Rien n’a été écrit.",
    "TEMPLATE_PRECISION": "Des valeurs exactes ne peuvent pas être tenues par un nombre de tableur sans arrondi\u00a0; le classeur n’a pas été écrit (le résultat YUCLAW reste exact).",
    "WRONG_MAPPING": "Une cellule du classeur ne correspond pas à ce que la proposition attend. Rien n’a été écrit.",
    "XLSX_FORMULA": "Le classeur produit contient une formule inattendue\u00a0; il n’a pas été livré.",
    "EXPORT_FORMULA": "Cette formule n’est pas une formule d’application autorisée\u00a0; rien n’a été exporté.",
    "EXPORT_IN_PUBLIC_TREE": "Ce dossier de sortie est dans le dépôt public\u00a0; rien n’a été exporté.",
    "EXPORT_PATH": "Ce chemin de sortie n’est pas valide (chemin absolu sans «\u00a0..\u00a0», dans un dossier existant)\u00a0; rien n’a été exporté.",
    "IMPORT_FORMAT": "Le format d’importation doit être json ou csv\u00a0; rien n’a été lu.",
    "IMPORT_LIMIT": "Ce modèle dépasse 200 000 caractères\u00a0; rien n’a été lu.",
    "BRIEF_EXPORT": "Cette note contient des champs d’autorité ou des chemins locaux qui ne peuvent pas être exportés\u00a0; rien n’a été exporté.",
    "MEMBER_TOO_LARGE": "Un élément de ce dossier dépasse la taille permise\u00a0; rien n’a été lu.",
    "UNEXPECTED_MEMBER": "Ce dossier contient un élément inattendu\u00a0; rien n’a été lu.",
    "PACKAGE": "Ce dossier de cas est incomplet ou contient des éléments inattendus\u00a0; rien n’a été exporté.",
    "PACKAGE_AUTHORITY": "Des champs d’autorité (confirmations, approbations, décisions du propriétaire) ne voyagent jamais dans un dossier\u00a0; rien n’a été exporté ni importé.",
    "PACKAGE_PATH": "Des chemins locaux absolus ne voyagent jamais dans un dossier et ne sont jamais lus\u00a0; rien n’a été exporté ni importé.",
    "PACKAGE_TYPE": "Ce dossier contient des types d’enregistrement qui ne peuvent pas voyager\u00a0; rien n’a été exporté ni importé.",
    "PREPARATION_EXPORT_UNSUPPORTED": "Cet ancien format ne peut pas porter le statut de préparation de recherche\u00a0; rien n’a été exporté.",
    "OPERATION": "Ce suivi d’opération a reçu une valeur inconnue\u00a0; l’opération n’est pas enregistrée.",
    "OPERATION_IDENTITY": "Le processus ne correspond plus à l’identité enregistrée de l’opération\u00a0; rien n’a été signalé.",
    "OPERATION_NOT_RUNNING": "Cette opération n’est pas en cours\u00a0; seule une opération en cours de ce bureau peut être annulée.",
    "FORK_INTERRUPTED_TEST": "Interruption de test\u00a0: la bifurcation a été arrêtée volontairement par un test\u00a0; elle n’est pas annoncée comme faite.",
    "WATCH_LIMIT": "Le nombre de rapports à importer doit être entre 1 et la limite du lot\u00a0; rien n’a été importé.",
    "WATCH_RULES": "Le fichier de règles de veille est d’un format non pris en charge ou incomplet\u00a0; rien n’a été importé.",
    "WORKSPACE_IN_PUBLIC_TREE": "Cet espace de travail est dans le dépôt public\u00a0; un espace privé doit être ailleurs.",
    "WORKSPACE_MISSING": "Cet espace de travail est introuvable\u00a0; rien n’a été créé.",
    "WORKSPACE_PATH": "Le chemin de l’espace de travail doit être absolu et sans «\u00a0..\u00a0».",
    "EVIDENCE": "Choisissez une question pour afficher ses preuves.",
    "BOARD_COLUMNS": "Un tableau compare entre 1 et le nombre maximal de brouillons\u00a0; rien n’a été enregistré.",
    "BOARD_NAME": "Donnez un nom au tableau\u00a0; rien n’a été enregistré.",
    "CONTENT_ITEM_EXISTS": "Ce texte existe déjà dans ce projet\u00a0; rien n’a été enregistré.",
    # R03-40 wb end
    # R03-41 wa
    "PACKAGE_QUOTATION_CONTRACT": "Ce format de dossier (/1 ou /2) ne peut pas déclarer un taux coté from_per_to (devise de l’élément par devise du calendrier, divisé), que les versions de YUCLAW antérieures à R03-38 multiplieraient\u00a0; rien n’a été exporté.",
    "ROLLBACK_TARGET": "Cette version cible n’est pas une des versions dont la lecture des enregistrements a été établie\u00a0; rien n’a été vérifié.",
    "ROLLBACK_WORKSPACE": "Ce dossier n’est pas un espace de travail YUCLAW lisible\u00a0; rien n’a été vérifié.",
    "ROLLBACK_UNREADABLE": "Un fichier d’historique de cet espace de travail ne peut pas être lu\u00a0; rien n’a été vérifié.",
    # R03-42 wh
    "CONTENT_FIELD_TOO_LONG": "Une entrée (titre, portée, hypothèse, point non résolu ou passage cité) dépasse la limite de 20\u00a0000\u00a0caractères\u00a0; le message nomme laquelle. Rien n’a été enregistré.",
    "CONTENT_TEXT_TOO_LONG": "Ce texte dépasse la limite de 20\u00a0000\u00a0caractères par langue (texte proposé et texte en usage ensemble)\u00a0; rien n’a été enregistré.",
    # R03-42 wc
    "EDIT_NOT_FROM_LATEST": "Une version plus récente de cet enregistrement a été enregistrée après le début de votre modification\u00a0; rien n’a été enregistré.",
    # R03-42 wi
    "WB_RETURN_STALE": "Le calendrier a été révisé après l’exportation de ce classeur\u00a0; rien n’a été enregistré.",
    # R03-42 wj (R0342-WJ-ERR-02): the out-of-date form page (web.FORM_EXPIRED) states the same in full
    "FORM_EXPIRED": "Ce formulaire n’est plus à jour (il a été ouvert avant le dernier démarrage de YUCLAW)\u00a0; rien n’a été enregistré.",
    # R03-43 xw
    "WB_UNIT_MISMATCH": "Les montants du classeur et l’élément associé du calendrier ne sont pas dans la même devise ou la même unité\u00a0; aucun nombre n’est lu dans une autre devise ou une autre échelle, et rien n’a été exporté ni enregistré.",
    # R03-43 xh
    "CONTENT_SOURCE_NOT_CITED": "Ce texte ne cite aucune source ayant cette empreinte\u00a0; seuls les documents qu’il cite peuvent être ouverts d’ici. Rien n’a été lu ni enregistré.",
    # R03-43 lead (xe FPLAN_PICK: a compare request naming a version that is not a plan of this project)
    "FPLAN_PICK": "Cette version ne correspond à aucun plan de financement de ce projet\u00a0; rien n’a été comparé ni enregistré.",
    # R03-43 xn (R0343-XN-PRIV-01): the language switch of a page answering a form (POST /lang/switch) names a page it cannot reopen
    "LANG_SWITCH_TARGET": "Cette page ne peut pas être rouverte dans l’autre langue depuis ce formulaire\u00a0; rien n’a été enregistré.",
    # R03-43 xc
    "ROLLBACK_SNAPSHOT": "Cette copie de l’espace de travail ne peut pas être vérifiée (dossier absent ou illisible, fichier d’historique qui n’est pas un fichier ordinaire, empreinte enregistrée non valide, ou même dossier que l’espace de travail)\u00a0; rien n’a été vérifié.",
    # R03-43 xf2
    "ROLLBACK_SNAPSHOT_LINK": "Un fichier d’historique de la copie est un lien symbolique, un lien physique vers un fichier de cet espace de travail, ou se trouve dans cet espace de travail\u00a0: une copie doit contenir ses propres fichiers\u00a0; rien n’a été vérifié.",
    # R03-44 yj (YJ-404-01): an address that is no page (web._not_found)
    "PAGE_NOT_FOUND": "Cette page n’existe pas à cette adresse (lien mal saisi ou périmé)\u00a0; rien n’a été lu ni enregistré.",
    # R03-45 za: rollback-check named a known build with another identity (candidate suffix or wheel digest)
    "ROLLBACK_TARGET_IDENTITY": "L’identité de la version cible ne correspond pas à celle qui a été observée (identifiant de candidat ou empreinte du paquet différents)\u00a0; rien n’a été vérifié.",
}

# The page's family of a code (its first word) when the code itself has no French entry: a French sentence, never an English detail alone.
FAMILY_FR = {"SCENARIO": "Ce scénario est refusé.", "THESIS": "Cette question est refusée.", "QUESTION": "Cette question est refusée.", "CALENDAR": "Ce calendrier de paiements est refusé.",
             "LEDGER": "Ce registre daté est refusé.", "STRESS": "Ce test est refusé.", "WB": "Ce classeur est refusé.", "WORKBOOK": "Ce classeur est refusé.", "TEMPLATE": "Ce modèle est refusé.",
             "PACKAGE": "Ce dossier est refusé. Rien n’a été importé.", "RESEARCH": "Cet enregistrement de recherche est refusé.", "FPLAN": "Ce plan de financement est refusé.",
             "FIN": "Cette saisie de financement est refusée.", "SOURCE": "Cette source est refusée.", "CONTENT": "Ce texte est refusé.", "BOARD": "Ce tableau est refusé.",
             "OWNER": "Cette décision est refusée ; rien n’a été enregistré.", "PROJECT": "Cette action sur le projet est refusée.", "ETF": "Cette donnée de fonds est refusée.",
             "PRIORITY": "Cette analyse est refusée.", "CORRECTION": "Cette correction est refusée.", "MAPPING": "Cette correspondance est refusée.", "NOTEBOOK": "Cette saisie du carnet est refusée.",
             "SRCREV": "Cette révision de source est refusée.", "SENS": "Cette analyse de sensibilité est refusée.", "INVERSE": "Cette recherche est refusée.", "QINV": "Cette recherche est refusée.",
             "UNSUPPORTED": "Ce contenu est d’un format ou d’une version non pris en charge."}
GENERIC_FR = "Cette opération est refusée."

# English/French detail texts that carry identifiers: translated with the identifier kept as written (the identifier is data, not language).
DETAIL_FR = [(r"^the (\S+) holdings now on file are not shown to be published by the research cutoff \((\w+)\); nothing was saved$",
              lambda m: f"les avoirs de {m.group(1)} maintenant enregistrés ne sont pas établis comme publiés à la date limite de recherche ({m.group(2)})\u00a0; rien n’a été enregistré"),   # R0339-IR-01
             (r"^a newer revision \(r(\d+)\) of this calendar was saved after this page was opened; open the latest revision and save again from there; nothing was saved$",
              lambda m: f"une révision plus récente (r{m.group(1)}) de ce calendrier a été enregistrée après l’ouverture de cette page\u00a0; ouvrez la dernière révision et enregistrez de nouveau à partir de celle-ci\u00a0; rien n’a été enregistré"),
             (r"^this save does not say which saved revision it started from; open the latest revision and save again from there; nothing was saved$",
              lambda m: "cet enregistrement n’indique pas de quelle révision enregistrée il part\u00a0; ouvrez la dernière révision et enregistrez de nouveau à partir de celle-ci\u00a0; rien n’a été enregistré"),
             (r"^this save does not say which saved version it started from; open the latest version and save again from there; nothing was saved$", lambda m: "cet enregistrement n’indique pas de quelle version enregistrée il part\u00a0; ouvrez la dernière version et enregistrez de nouveau à partir de celle-ci\u00a0; rien n’a été enregistré"),  # R0339-IR-08
             # R0339-IR-06/10: every fixed SCENARIO_STORE and CALC_PRECISION detail in French
             (r"^assumptions\ must\ be\ an\ object$", lambda m: "les hypothèses doivent être un objet"),
             (r"^assumptions\ too\ large$", lambda m: "les hypothèses sont trop volumineuses"),
             (r"^bad\ scenario\ id$", lambda m: "identifiant de scénario non valide"),
             (r"^contract\ must\ be\ exact\ or\ legacy$", lambda m: "le contrat doit être « exact » ou « legacy »"),
             (r"^no\ free\ scenario\ id;\ nothing\ was\ saved$", lambda m: "aucun identifiant de scénario libre\u00a0; rien n’a été enregistré"),
             (r"^note\ too\ long$", lambda m: "la note est trop longue"),
             (r"^scenario\ journal\ chain\ broken$", lambda m: "la chaîne du journal des scénarios est rompue"),
             (r"^scenario\ name:\ 1–80\ letters,\ digits,\ spaces\ and\ \.\ ,\ '\ \(\ \)\ \&\ /\ \+\ \-$", lambda m: "nom du scénario\u00a0: 1 à 80 lettres, chiffres, espaces et . , ' ( ) & / + -"),
             (r"^scenario name: 1–80 letters, digits, spaces and \. , ' ’ « » “ ” : ; ! \? \( \) & / \+ - — \(no < > \" or invisible characters\)$",      # R03-52 xj
              lambda m: "nom du scénario\u00a0: 1 à 80 lettres, chiffres, espaces et . , ' ’ « » “ ” : ; ! ? ( ) & / + - — (pas de < > \" ni de caractère invisible)"),
             (r"^unknown\ version$", lambda m: "version inconnue"),
             (r"^a\ binary\ floating\-point\ value\ is\ not\ an\ exact\ amount$", lambda m: "une valeur binaire à virgule flottante n’est pas un montant exact"),
             (r"^a\ boolean\ is\ not\ an\ amount$", lambda m: "une valeur booléenne n’est pas un montant"),
             (r"^a\ rational\ amount\ has\ a\ zero\ denominator$", lambda m: "un montant rationnel a un dénominateur nul"),
             (r"^the\ amount\ is\ too\ large\ or\ too\ small\ to\ calculate\ with$", lambda m: "le montant est trop grand ou trop petit pour être calculé"),
             (r"^a\ ledger\ amount\ has\ no\ exact\ decimal\ form\ under\ dated\-ledger/2;\ nothing\ was\ rounded$", lambda m: "un montant du registre n’a pas de forme décimale exacte selon dated-ledger/2\u00a0; rien n’a été arrondi"),
             (r"^an\ amount\ in\ this\ calculation\ \(e\.g\.\ a\ coupon\ or\ a\ currency\ conversion\)\ has\ no\ terminating\ decimal;\ under\ the\ exact\ calendar\ contract\ nothing\ is\ rounded,\ so\ no\ answer\ is\ given$", lambda m: "un montant de ce calcul (par exemple un coupon ou une conversion de devise) n’a pas de décimale finie\u00a0; selon le contrat exact du calendrier rien n’est arrondi, donc aucune réponse n’est donnée"),
             (r"^an\ amount\ in\ this\ calculation\ \(e\.g\.\ a\ coupon\ or\ a\ currency\ conversion\)\ has\ no\ terminating\ decimal;\ under\ the\ exact\ calendar\ contract\ nothing\ is\ rounded,\ so\ no\ value\ is\ exported$", lambda m: "un montant de ce calcul (par exemple un coupon ou une conversion de devise) n’a pas de décimale finie\u00a0; selon le contrat exact du calendrier rien n’est arrondi, donc aucune valeur n’est exportée"),
             (r"^(-?\d+)/(\d+) has no terminating decimal form; nothing was rounded$", lambda m: f"{m.group(1)}/{m.group(2)} n’a pas de forme décimale finie\u00a0; rien n’a été arrondi"),
             (r"^a newer version \(v(\d+)\) of this scenario was saved after this page was opened; open the latest version and save again from there; nothing was saved$",
              lambda m: f"une version plus récente (v{m.group(1)}) de ce scénario a été enregistrée après l’ouverture de cette page\u00a0; ouvrez la dernière version et enregistrez de nouveau à partir de celle-ci\u00a0; rien n’a été enregistré"),
             (r"^(\S+): record line (\d+) (is not a whole record|is not UTF-8 text); nothing was skipped or written and the journal is kept as it is$",
              lambda m: f"{m.group(1)}\u00a0: la ligne {m.group(2)} " + ("n’est pas un enregistrement complet" if m.group(3).startswith("is not a whole") else "n’est pas du texte UTF-8") + "\u00a0; rien n’a été ignoré ni écrit et le fichier est conservé tel quel"),
             (r"^a component does not match its recorded hash$", lambda m: "un élément ne correspond pas à son empreinte enregistrée"),
             (r"^unexpected files or size$", lambda m: "fichiers inattendus ou taille dépassée"), (r"^not a scenario package this reader knows$", lambda m: "ce n’est pas un dossier de scénario que ce lecteur connaît"),
             (r"^(\S+) does not match its manifest hash$", lambda m: f"{m.group(1)} ne correspond pas à l’empreinte de son manifeste"),
             (r"^no draft research record (\S+)( revision (\d+))?$", lambda m: f"aucun enregistrement de recherche « {m.group(1)} »" + (f" (révision {m.group(3)})" if m.group(3) else "")),
             (r"^unknown scenario$", lambda m: "scénario inconnu"), (r"^unknown company$", lambda m: "société inconnue"), (r"^not a listed file$", lambda m: "ce fichier n’est pas dans la liste de la société"),
             (r"^no scenario case$", lambda m: "aucun dossier de scénario pour cette société"), (r"^scenario journal chain broken$", lambda m: "la chaîne du journal des scénarios est rompue (un enregistrement a été modifié ou endommagé) ; rien n’a été lu ni écrit"),
             (r"^no thesis (\S+)$", lambda m: f"aucune question « {m.group(1)} »"), (r"^(\S+): no version (\d+)$", lambda m: f"« {m.group(1)} » : aucune version {m.group(2)}"),
             (r"^(\S+) v(\d+): stored digest mismatch$", lambda m: f"« {m.group(1)} » v{m.group(2)} : l’empreinte enregistrée ne correspond pas au contenu (vérification d’intégrité)"),
             (r"^not a financing case$", lambda m: "ce n’est pas un dossier de financement"), (r"^path outside desk$", lambda m: "chemin hors du bureau"),
             (r"^the company catalog of this workspace is missing, unreadable or malformed; nothing was changed$", lambda m: "le catalogue des sociétés de cet espace est absent, illisible ou mal formé ; rien n’a été modifié"),
             (r"^assumptions too large$", lambda m: "hypothèses trop volumineuses"), (r"^assumptions must be an object$", lambda m: "les hypothèses doivent être un objet JSON"),
             (r"^assumptions are not valid JSON$", lambda m: "les hypothèses ne sont pas du JSON valide"),
             (r"^a reference must be written as ID@REVISION \((.*)\)$", lambda m: f"reçu\u00a0: «\u00a0{m.group(1)}\u00a0»"),
             (r"^not a readable package \(truncated or not a zip\)$", lambda m: "le fichier n’est pas une archive lisible (tronquée ou pas au format zip)"),
             # R03-40 wd
             (r"^a research cutoff must be a calendar date written YYYY-MM-DD; nothing was checked$", lambda m: "une date limite de recherche doit être une date écrite AAAA-MM-JJ\u00a0; rien n’a été vérifié"),
             # R03-40 wc
             (r"^this project cannot be packaged complete: (.+); nothing was exported or saved\. Correct the record, or select it explicitly to prepare a partial package that lists it as excluded$",
              lambda m: f"ce projet ne peut pas être mis en dossier complet\u00a0: {m.group(1)}\u00a0; rien n’a été exporté ni enregistré. Corrigez l’enregistrement, ou sélectionnez-le explicitement pour préparer un dossier partiel qui le liste comme exclu"),
             (r"^(.+) can be packaged as it is or is not a member of this project; only a record that blocks the package can be excluded; nothing was exported$",
              lambda m: f"{m.group(1)} peut être mis en dossier tel quel ou n’est pas membre de ce projet\u00a0; seul un enregistrement qui bloque le dossier peut en être exclu\u00a0; rien n’a été exporté"),
             (r"^an excluded record must be written as ID@REVISION, not (.*); nothing was exported$", lambda m: f"un enregistrement à exclure s’écrit IDENTIFIANT@RÉVISION, pas {m.group(1)}\u00a0; rien n’a été exporté"),
             (r"^a checkpoint package cannot leave records out; nothing was exported$", lambda m: "un dossier de point de contrôle ne peut pas exclure d’enregistrement\u00a0; rien n’a été exporté"),
             (r"^it uses (\S+), which cannot be packaged \((\S+) (\S+)\)$", lambda m: f"il utilise {m.group(1)}, qui ne peut pas être mis en dossier ({m.group(2)} {m.group(3)})"),
             (r"^the package's exclusions and their required semantic disagree; nothing was replayed$", lambda m: "les exclusions du dossier et leur sémantique requise ne concordent pas\u00a0; rien n’a été rejoué"),
             (r"^the package's list of excluded records is not complete or not in the declared form; nothing was replayed$", lambda m: "la liste des enregistrements exclus du dossier est incomplète ou n’a pas la forme déclarée\u00a0; rien n’a été rejoué"),
             (r"^a record the manifest lists as excluded is also carried; nothing was replayed$", lambda m: "un enregistrement que le manifeste déclare exclu est aussi transmis\u00a0; rien n’a été rejoué"),
             # R03-40 wa: HISTORY_MISSING / HISTORY_INCOMPLETE (history_presence); the file names are data and stay as written
             (r"^(\S+) is missing although (.+?)( \(and (\d+) more piece\(s\) of evidence\))?; it was not read as an empty history and nothing was saved; restore the file from a copy, then try again$",
              lambda m: _hist_fr(m, "missing")),
             (r"^(\S+) lacks saved records although (.+?)( \(and (\d+) more piece\(s\) of evidence\))?; it was not read as complete and nothing was saved; restore the complete file from a copy, then try again$",
              lambda m: _hist_fr(m, "incomplete")),
             (r"^delta\.jsonl: record (\S+) does not continue the digest chain \(a record was changed, removed or reordered\); no record was read from it and nothing was written$",
              lambda m: f"delta.jsonl\u00a0: l’enregistrement {m.group(1)} ne suit pas la chaîne d’empreintes (un enregistrement a été modifié, retiré ou déplacé)\u00a0; rien n’en a été lu et rien n’a été écrit"),
             (r"^delta\.jsonl: the line at byte (\S+) is not a whole record; no record was read from it and nothing was written$",
              lambda m: f"delta.jsonl\u00a0: la ligne à l’octet {m.group(1)} n’est pas un enregistrement complet\u00a0; rien n’en a été lu et rien n’a été écrit"),
             # R03-48 wf (payment-calendar/4: opt-in conversion of an account opening in another currency)
             (r"^(\S+): the opening is stated in (\S+); under payment-calendar/4 it needs a dated rate and its source \(opening_fx\); nothing is counted without conversion$",
              lambda m: f"{m.group(1)}\u00a0: l’ouverture est indiquée en {m.group(2)}\u00a0; au format payment-calendar/4, elle exige un taux daté et sa source (opening_fx)\u00a0; rien n’est compté sans conversion"),
             (r"^(\S+): the opening rate must say how it is quoted: to_per_from \((\S+) per (\S+)\) or from_per_to \((\S+) per (\S+)\)$",
              lambda m: f"{m.group(1)}\u00a0: le taux d’ouverture doit indiquer son sens de cotation\u00a0: to_per_from ({m.group(2)} par {m.group(3)}) ou from_per_to ({m.group(4)} par {m.group(5)})"),
             (r"^(\S+): it moves cash in an account stated in another currency; under payment-calendar/4 state the item's own currency$",
              lambda m: f"{m.group(1)}\u00a0: il déplace de la trésorerie d’un compte indiqué dans une autre devise\u00a0; au format payment-calendar/4, indiquez la devise de l’élément"),
             # R03-40 wc (addendum: payment-calendar/3)
             (r"^(.+): a rate quoted from_per_to \(item currency per (\S+), divided\) is saved only under the exact calendar contract \(payment-calendar/3\), so that earlier versions of YUCLAW, which would multiply it, refuse it instead\. Convert this calendar to the exact contract first, or state the rate as to_per_from\. Nothing was saved$",
              lambda m: f"{m.group(1)}\u00a0: un taux coté from_per_to (devise de l’élément par {m.group(2)}, divisé) ne s’enregistre que sous le contrat de calcul exact (payment-calendar/3), afin que les versions antérieures de YUCLAW, qui le multiplieraient, le refusent. Convertissez d’abord ce calendrier au contrat exact, ou indiquez le taux en to_per_from. Rien n’a été enregistré"),
             # R03-40 wa: explicit history restart (history_restart.py)
             (r"^this is not a saved history of this workspace; nothing was written$", lambda m: "ce n’est pas un historique enregistré de cet espace\u00a0; rien n’a été écrit"),
             (r"^(\S+) was already restarted for this evidence; nothing more was written$", lambda m: f"{m.group(1)} a déjà été repris pour ces preuves\u00a0; rien de plus n’a été écrit"),
             (r"^(\S+) is not missing any saved record now; nothing was written$", lambda m: f"il ne manque actuellement aucun enregistrement à {m.group(1)}\u00a0; rien n’a été écrit"),
             (r"^the file name was not retyped exactly as (\S+); nothing was written$", lambda m: f"le nom du fichier n’a pas été saisi exactement comme {m.group(1)}\u00a0; rien n’a été écrit"),
             (r"^the evidence for (\S+) changed after the preview was opened; open the preview again; nothing was written$",
              lambda m: f"les preuves concernant {m.group(1)} ont changé depuis l’ouverture de l’aperçu\u00a0; rouvrez l’aperçu\u00a0; rien n’a été écrit"),
             (r"^the restart of (\S+) could not be recorded \(the folder cannot be written\); nothing was restarted and the history is still refused$",
              lambda m: f"la reprise de {m.group(1)} n’a pas pu être enregistrée (le dossier ne peut pas être écrit)\u00a0; rien n’a été repris et l’historique reste refusé"),
             (r"^the restart of (\S+) did not take effect, so (it was not kept|(\S+) authorises nothing); nothing was restarted and the history is still refused$",   # IR40-01
              lambda m: f"la reprise de {m.group(1)} n’a pas pris effet\u00a0; " + ("elle n’a pas été conservée" if m.group(3) is None else f"{m.group(3)} n’autorise rien")
              + "\u00a0; rien n’a été repris et l’historique reste refusé"),
             (r"^(\S+) cannot be restarted here: even with a restart recorded, reading it would still be refused \(([A-Z0-9_]+)\); put the complete file back from a copy or backup instead; nothing was written$",   # RS-01..03
              lambda m: f"{m.group(1)} ne peut pas être repris ici\u00a0: même avec une reprise enregistrée, sa lecture serait encore refusée ({m.group(2)})\u00a0; remettez plutôt le fichier complet en place depuis une copie ou une sauvegarde\u00a0; rien n’a été écrit"),
             (r"^the restart of (\S+) was recorded in (\S+), but the history changed meanwhile and is still refused; open the preview again$",
              lambda m: f"la reprise de {m.group(1)} a été enregistrée dans {m.group(2)}, mais l’historique a changé entre-temps et reste refusé\u00a0; rouvrez l’aperçu"),
             (r"^(\S+): a restart was being recorded at the same time; open the preview again; nothing more was written$",
              lambda m: f"{m.group(1)}\u00a0: une reprise était enregistrée au même moment\u00a0; rouvrez l’aperçu\u00a0; rien de plus n’a été écrit"),
             # R03-40 wb
             (r"^(\S+) \(this workspace's research-preparation marker\) (cannot be read|carries an unknown preparation status); the marker was not changed(; nothing was exported|; nothing was saved)?$",
              lambda m: f"{m.group(1)} " + ("ne peut pas être lu" if m.group(2) == "cannot be read" else "indique un statut de préparation inconnu") + "\u00a0; le marqueur n’a pas été modifié"
              + {"; nothing was exported": "\u00a0; rien n’a été exporté", "; nothing was saved": "\u00a0; rien n’a été enregistré"}.get(m.group(3) or "", "")),
             # R03-40 wb: their fixed and identifier-bearing details (generated from evidence wb/tools/fr_entries.py)
             (r"^acceptance is an owner action through the existing review mechanisms; this workspace records drafts only$", lambda m: f"l’acceptation est une décision du propriétaire prise par les écrans de revue existants\u00a0; cet espace n’enregistre que des brouillons"),
             (r"^a rule already names this exact document; the existing binding is kept$", lambda m: f"une règle désigne déjà exactement ce document\u00a0; la liaison existante est conservée"),
             (r"^this preview no longer matches; open a fresh dry run$", lambda m: f"cet aperçu ne correspond plus\u00a0; ouvrez un nouvel essai sans écriture"),
             (r"^give the board a name$", lambda m: f"donnez un nom au tableau"),
             (r"^choose between 1 and (\d+) drafts to compare$", lambda m: f"choisissez entre 1 et {m.group(1)} brouillons à comparer"),
             (r"^at most (\d+) input groups$", lambda m: f"au plus {m.group(1)} groupes d’hypothèses"),
             (r"^the declared order must list each group once$", lambda m: f"l’ordre déclaré doit nommer chaque groupe une seule fois"),
             (r"^the mixed inputs leave the binding margin unresolved$", lambda m: f"les hypothèses mélangées laissent la marge déterminante non résolue"),
             (r"^refused$", lambda m: f"refusé"),
             (r"^no change card (\S+)$", lambda m: f"aucune fiche de changement {m.group(1)}"),
             (r"^(\d+) combinations requested; at most (\d+) are evaluated$", lambda m: f"{m.group(1)} combinaisons demandées\u00a0; au plus {m.group(2)} sont évaluées"),
             (r"^the decision history does not match its own digests; nothing is read from it$", lambda m: f"l’historique des décisions ne correspond pas à ses propres empreintes\u00a0; rien n’en est lu"),
             (r"^(\S+) already exists in this project: open it and edit its draft$", lambda m: f"{m.group(1)} existe déjà dans ce projet\u00a0: ouvrez-le et modifiez son brouillon"),
             (r"^period kind must be INSTANT or DURATION$", lambda m: f"le type de période doit être INSTANT ou DURATION"),
             (r"^(\S+) is not a declared discretionary payment; contractual obligations cannot be postponed$", lambda m: f"{m.group(1)} n’est pas un paiement discrétionnaire déclaré\u00a0; les obligations contractuelles ne peuvent pas être reportées"),
             (r"^(\S+): (\S+) is a contractual / sourced obligation input and cannot be changed by a recovery lever$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} est une donnée d’obligation contractuelle ou sourcée et ne peut pas être modifiée par un levier de redressement"),
             (r"^output directory changed during copy; no successful application is recorded$", lambda m: f"le dossier de sortie a changé pendant la copie\u00a0; aucune application réussie n’est enregistrée"),
             (r"^output bytes changed during copy; no successful application is recorded$", lambda m: f"le contenu de sortie a changé pendant la copie\u00a0; aucune application réussie n’est enregistrée"),
             (r"^the proposed case is identical to the stored case; there is nothing to propose$", lambda m: f"le dossier proposé est identique au dossier enregistré\u00a0; il n’y a rien à proposer"),
             (r"^this proposal has no reliable replacement source; it cannot be applied as clean evidence$", lambda m: f"cette proposition n’a pas de source de remplacement fiable\u00a0; elle ne peut pas être appliquée comme preuve propre"),
             (r"^(\S+) already exists; a separate identity must be new$", lambda m: f"{m.group(1)} existe déjà\u00a0; une identité séparée doit être nouvelle"),
             (r"^a derived amount is saved only from a preview of its operands; preview again \(nothing was saved\)$", lambda m: f"un montant dérivé n’est enregistré qu’à partir d’un aperçu de ses opérandes\u00a0; prévisualisez de nouveau (rien n’a été enregistré)"),
             (r"^the derived amount's bridge or operands changed after the preview; preview again \(nothing was saved\)$", lambda m: f"le pont ou les opérandes du montant dérivé ont changé après l’aperçu\u00a0; prévisualisez de nouveau (rien n’a été enregistré)"),
             (r"^(\S+) '(.+?)' already recorded \(append a new id or a new version\)$", lambda m: f"{m.group(1)} «\u00a0{m.group(2)}\u00a0» déjà enregistré (ajoutez un nouvel identifiant ou une nouvelle version)"),
             (r"^choose a question$", lambda m: f"choisissez une question"),
             (r"^absolute path without traversal segments required$", lambda m: f"un chemin absolu sans «\u00a0..\u00a0» est requis"),
             (r"^an interrupted write left a torn tail; run recover\(\) first$", lambda m: f"une écriture interrompue a laissé une fin de ligne incomplète"),
             (r"^op_id '(.+?)' already used for different content$", lambda m: f"l’identifiant d’opération «\u00a0{m.group(1)}\u00a0» a déjà servi pour un contenu différent"),
             (r"^identifier of 8–128 characters \[A-Za-z0-9\._:-\] required$", lambda m: f"identifiant de 8 à 128 caractères [A-Za-z0-9._:-] requis"),
             (r"^(\d+) of (\d+) bytes$", lambda m: f"{m.group(1)} octets écrits sur {m.group(2)}"),
             (r"^this desk's approval store is not a fixture store: real approvals are the owner's action$", lambda m: f"le registre d’approbations de ce bureau n’est pas un registre de démonstration\u00a0: les approbations réelles sont une décision du propriétaire"),
             (r"^this desk's approval store is a FICTIONAL fixture store: use xl-approve-fixture$", lambda m: f"le registre d’approbations de ce bureau est un registre FICTIF de démonstration\u00a0: utilisez xl-approve-fixture"),
             (r"^This desk's approval store is a FICTIONAL fixture store: use the fixture command instead\.$", lambda m: f"le registre d’approbations de ce bureau est un registre FICTIF de démonstration\u00a0: utilisez la commande de démonstration"),
             (r"^Le registre d'approbations de ce bureau est un registre FICTIF de démonstration : utilisez la commande de démonstration\.$", lambda m: f"le registre d’approbations de ce bureau est un registre FICTIF de démonstration\u00a0: utilisez la commande de démonstration"),
             (r"^fixture stores take FICTIONAL approvals \(xl-approve-fixture\), not owner confirmations$", lambda m: f"un registre de démonstration prend des approbations FICTIVES (xl-approve-fixture), pas des confirmations du propriétaire"),
             (r"^this store holds fictional fixture approvals only \(label must start with FICTIONAL\)$", lambda m: f"ce registre ne contient que des approbations fictives de démonstration (le libellé doit commencer par FICTIONAL)"),
             (r"^fictional approvals belong in a fixture store$", lambda m: f"les approbations fictives vont dans un registre de démonstration"),
             (r"^test interruption after (\d+) copies$", lambda m: f"interruption de test après {m.group(1)} copies"),
             (r"^an intermediate amount has no exact decimal form under the exact calculation contract \(for example a non-terminating division\); nothing was rounded and nothing was reported$", lambda m: f"un montant intermédiaire n’a pas de forme décimale exacte selon le contrat de calcul exact (par exemple une division non finie)\u00a0; rien n’a été arrondi ni présenté"),
             (r"^a dated rate and its source are required; no implicit or latest rate is used$", lambda m: f"un taux daté et sa source sont requis\u00a0; aucun taux implicite ou «\u00a0le plus récent\u00a0» n’est utilisé"),
             (r"^format must be json or csv$", lambda m: f"le format doit être json ou csv"),
             (r"^template above 200,000 characters; nothing was read$", lambda m: f"modèle de plus de 200 000 caractères\u00a0; rien n’a été lu"),
             (r"^unbound slots \(bind a value or an explicit UNKNOWN\): (.+)$", lambda m: f"éléments non renseignés (indiquez une valeur ou un INCONNU explicite)\u00a0: {m.group(1)}"),
             (r"^(.+?): a whole number is required$", lambda m: f"{m.group(1)}\u00a0: un nombre entier est requis"),
             (r"^(.+?): (.+?) is not a non-negative whole number written with ASCII digits$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas un entier positif ou nul écrit avec les chiffres ASCII"),
             (r"^(.+?): (.+?) is negative; a non-negative whole number is required$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} est négatif\u00a0; un entier positif ou nul est requis"),
             (r"^the range has (\d+) permitted amounts; between 1 and (\d+) are supported$", lambda m: f"l’intervalle compte {m.group(1)} montants permis\u00a0; entre 1 et {m.group(2)} sont pris en charge"),
             (r"^the evaluation cap must be a positive whole number of at most (\d+)$", lambda m: f"la limite d’évaluations doit être un entier positif d’au plus {m.group(1)}"),
             (r"^lower bound (\S+) exceeds upper bound (\S+)$", lambda m: f"la borne inférieure {m.group(1)} dépasse la borne supérieure {m.group(2)}"),
             (r"^the domain (\S+)\.\.(\S+) has (\d+) values; at most (\d+)$", lambda m: f"le domaine {m.group(1)}..{m.group(2)} compte {m.group(3)} valeurs\u00a0; au plus {m.group(4)}"),
             (r"^French input: separate the values with ';' \(a comma is a decimal sign and is not guessed\)$", lambda m: f"saisie en français\u00a0: séparez les valeurs par «\u00a0;\u00a0» (la virgule est le séparateur décimal et n’est pas devinée)"),
             (r"^the listed domain is empty: give at least one whole number$", lambda m: f"la liste est vide\u00a0: indiquez au moins un nombre entier"),
             (r"^(\d+) values were submitted; at most (\d+) \(and (\d+) distinct\)$", lambda m: f"{m.group(1)} valeurs soumises\u00a0; au plus {m.group(2)} (et {m.group(3)} distinctes)"),
             (r"^(\d+) distinct values; at most (\d+)$", lambda m: f"{m.group(1)} valeurs distinctes\u00a0; au plus {m.group(2)}"),
             (r"^the step must be at least one cent and every bound a whole number of cents; nothing is rounded$", lambda m: f"le pas doit être d’au moins un centime et chaque borne un nombre entier de centimes\u00a0; rien n’est arrondi"),
             (r"^a step below one unit needs a plan under the exact calculation contract; save a new version of this plan first$", lambda m: f"un pas inférieur à une unité exige un plan selon le contrat de calcul exact\u00a0; enregistrez d’abord une nouvelle version de ce plan"),
             (r"^(\S+) is negative; candidate amounts are non-negative whole numbers$", lambda m: f"{m.group(1)} est négatif\u00a0; les montants testés sont des entiers positifs ou nuls"),
             (r"^(\S+) has a fractional part; only whole numbers in the plan's money unit are supported \(no fractional currency, no rounding\)$", lambda m: f"{m.group(1)} a une partie fractionnaire\u00a0; seuls les entiers dans l’unité monétaire du plan sont pris en charge (pas de fraction de devise, pas d’arrondi)"),
             (r"^(\S+) is not a whole number written with ASCII digits 0-9$", lambda m: f"{m.group(1)} n’est pas un nombre entier écrit avec les chiffres ASCII 0-9"),
             (r"^(.+?): write a non-negative amount with ASCII digits and a decimal point$", lambda m: f"{m.group(1)}\u00a0: écrivez un montant positif ou nul avec des chiffres ASCII et un point décimal"),
             (r"^give either a step or a list of values, not both$", lambda m: f"indiquez soit un pas, soit une liste de valeurs, pas les deux"),
             (r"^give either a range \(lower and upper bound\) or a list of values, not both$", lambda m: f"indiquez soit un intervalle (bornes inférieure et supérieure), soit une liste de valeurs, pas les deux"),
             (r"^no intact notebook (\S+) v(\d+)$", lambda m: f"aucun carnet intact {m.group(1)} v{m.group(2)}"),
             (r"^give a weight for every selected fund or for none$", lambda m: f"donnez une pondération pour chaque fonds choisi, ou pour aucun"),
             (r"^weights must be non-negative$", lambda m: f"les pondérations doivent être positives ou nulles"),
             (r"^declare the total the weights must sum to$", lambda m: f"déclarez le total que les pondérations doivent atteindre"),
             (r"^weights sum to (\S+), not the declared (\S+); nothing is normalized$", lambda m: f"les pondérations totalisent {m.group(1)}, pas le total déclaré {m.group(2)}\u00a0; rien n’est normalisé"),
             (r"^decision is (\S+)$", lambda m: f"la décision est {m.group(1)}"),
             (r"^no approval is recorded for this exact proposal$", lambda m: f"aucune approbation n’est enregistrée pour cette proposition exacte"),
             (r"^the filing change moves no template input$", lambda m: f"le changement du dépôt ne modifie aucune entrée du modèle"),
             (r"^(\S+) is (\S+); only a running operation of this desk can be canceled$", lambda m: f"{m.group(1)} est {m.group(2)}\u00a0; seule une opération en cours de ce bureau peut être annulée"),
             (r"^(\S+): the process no longer matches the recorded identity; nothing was signalled$", lambda m: f"{m.group(1)}\u00a0: le processus ne correspond plus à l’identité enregistrée\u00a0; rien n’a été signalé"),
             (r"^the original workbook bytes changed during apply$", lambda m: f"le contenu du classeur d’origine a changé pendant l’application"),
             (r"^the workbook bytes differ from the proposal's baseline$", lambda m: f"le contenu du classeur diffère de la base de la proposition"),
             (r"^original bytes changed during apply$", lambda m: f"le contenu d’origine a changé pendant l’application"),
             (r"^output directory must contain only real directories, never links$", lambda m: f"le dossier de sortie ne doit contenir que de vrais dossiers, jamais de liens"),
             (r"^(\S+) is not a readable regular file; nothing is overwritten$", lambda m: f"{m.group(1)} n’est pas un fichier ordinaire lisible\u00a0; rien n’est écrasé"),
             (r"^(\S+) has no web confirmation route$", lambda m: f"{m.group(1)} n’a pas de page de confirmation"),
             (r"^unknown operation (\S+)$", lambda m: f"opération inconnue {m.group(1)}"),
             (r"^no review records for (\S+) (\S+)$", lambda m: f"aucun enregistrement de revue pour {m.group(1)} {m.group(2)}"),
             (r"^too many pending confirmations; wait a few minutes$", lambda m: f"trop de confirmations en attente\u00a0; attendez quelques minutes"),
             (r"^a case package needs the thesis bundle$", lambda m: f"un dossier de cas a besoin de l’ensemble de la question"),
             (r"^(\S+) cannot carry the research-preparation status; use the current project package \(/3\), which does\. Nothing was exported$", lambda m: f"{m.group(1)} ne peut pas porter le statut de préparation de recherche\u00a0; utilisez le dossier de projet actuel (/3), qui le porte. Rien n’a été exporté"),
             (r"^this thesis has no open questions to analyse$", lambda m: f"cette question enregistrée n’a aucune question ouverte à analyser"),
             (r"^the proposal does not match its digest$", lambda m: f"la proposition ne correspond pas à son empreinte"),
             (r"^not a document sha256$", lambda m: f"ce n’est pas une empreinte sha256 de document"),
             (r"^the document is not in this workspace's verified archive$", lambda m: f"le document n’est pas dans l’archive vérifiée de cet espace"),
             (r"^at: a position in the text view \(a whole number\)$", lambda m: f"at\u00a0: une position dans la vue texte (un nombre entier)"),
             (r"^(\S+): text of at most (\d+) characters$", lambda m: f"{m.group(1)}\u00a0: texte d’au plus {m.group(2)} caractères"),
             (r"^no fictional practice document fits this example$", lambda m: f"aucun document fictif d’entraînement ne convient à cet exemple"),
             (r"^no fictional practice document contains instruction-like text$", lambda m: f"aucun document fictif d’entraînement ne contient de texte ressemblant à une instruction"),
             (r"^the condition does not change in straight lines here$", lambda m: f"la condition ne varie pas en ligne droite ici"),
             (r"^the condition cannot be decided somewhere in the range$", lambda m: f"la condition ne peut pas être décidée quelque part dans l’intervalle"),
             (r"^payments changed in total: a lever may move an obligation, never erase it$", lambda m: f"le total des paiements a changé\u00a0: un levier peut déplacer une obligation, jamais l’effacer"),
             (r"^action must be one of (.+)$", lambda m: f"l’action doit être l’une de\u00a0: {m.group(1)}"),
             (r"^(\S+): no such open question$", lambda m: f"{m.group(1)}\u00a0: aucune question ouverte de ce nom"),
             (r"^(\S+): choose one of the supported readings$", lambda m: f"{m.group(1)}\u00a0: choisissez l’une des lectures prises en charge"),
             (r"^source_digest must be a sha256$", lambda m: f"source_digest doit être une empreinte sha256"),
             (r"^a metric span request needs its unit and period$", lambda m: f"une demande de mesure a besoin de son unité et de sa période"),
             (r"^request altered after it was bound$", lambda m: f"demande modifiée après sa liaison"),
             (r"^the case or the calculation changed since this version was saved; save a new version, then make the package from it$", lambda m: f"le dossier ou le calcul a changé depuis l’enregistrement de cette version\u00a0; enregistrez une nouvelle version, puis produisez le dossier à partir de celle-ci"),
             (r"^choose one of the listed kinds of source$", lambda m: f"choisissez l’un des types de source proposés"),
             (r"^a source request needs an entity, a metric and a period$", lambda m: f"une demande de source a besoin d’une entité, d’une mesure et d’une période"),
             (r"^(.+?) is not an instant with an explicit offset \(e\.g\. 2027-01-05T21:15:00-05:00 or \.\.\.Z\)$", lambda m: f"{m.group(1)} n’est pas un instant avec un décalage explicite (par exemple 2027-01-05T21:15:00-05:00 ou …Z)"),
             (r"^(\S+): measurement dates stay calendar dates \(YYYY-MM-DD\), never an invented midnight instant$", lambda m: f"{m.group(1)}\u00a0: une date de mesure reste une date du calendrier (AAAA-MM-JJ), jamais un instant de minuit inventé"),
             (r"^the review binds different fact bytes than the ledger holds$", lambda m: f"la revue porte sur un contenu de fait différent de celui du registre"),
             (r"^the thesis case changed after this proposal was drafted; draft a new proposal$", lambda m: f"le dossier de la question a changé après la rédaction de cette proposition\u00a0; rédigez une nouvelle proposition"),
             (r"^a support packet cannot record an applied change$", lambda m: f"un dossier d’appui ne peut pas enregistrer un changement appliqué"),
             (r"^(\S+) holds a formula; apply-to-copy writes literals only$", lambda m: f"{m.group(1)} contient une formule\u00a0; l’application sur copie n’écrit que des valeurs"),
             (r"^period key (\S+) cannot be used in a defined name$", lambda m: f"la clé de période {m.group(1)} ne peut pas servir dans un nom défini"),
             (r"^these exact values cannot be held by a spreadsheet number without rounding: (.+); the workbook was not written \(the YUCLAW result stays exact\)$", lambda m: f"ces valeurs exactes ne peuvent pas être tenues par un nombre de tableur sans arrondi\u00a0: {m.group(1)}\u00a0; le classeur n’a pas été écrit (le résultat YUCLAW reste exact)"),
             (r"^limit must be 1\.\.(\d+)$", lambda m: f"la limite doit être entre 1 et {m.group(1)}"),
             (r"^an absolute workspace path is required$", lambda m: f"un chemin d’espace absolu est requis"),
             (r"^path traversal segments refused$", lambda m: f"les segments «\u00a0..\u00a0» sont refusés"),
             (r"^generated workbook unexpectedly contains a formula$", lambda m: f"le classeur produit contient une formule inattendue"),
             (r"^not an application formula \(defined names, cell references, arithmetic and MIN/MAX/IF/SUM/ROUND/ABS only\)$", lambda m: f"ce n’est pas une formule d’application (noms définis, références de cellules, arithmétique et MIN/MAX/IF/SUM/ROUND/ABS seulement)"),
             (r"^the statement conflicts with the document \((.+)\); a conflicting association is not saved from this page; nothing was saved$", lambda m: f"l’énoncé contredit le document ({m.group(1)})\u00a0; une association contradictoire n’est pas enregistrée depuis cette page\u00a0; rien n’a été enregistré"),
             (r"^(\S+): (\S+) given, (\S+) required$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} indiqué, {m.group(3)} requis"),
             (r"^(\S+): USD required for a USD_million slot \(got (\S+)\); convert with a dated FX rate first$", lambda m: f"{m.group(1)}\u00a0: USD requis pour un élément en USD_million ({m.group(2)} reçu)\u00a0; convertissez d’abord avec un taux de change daté"),
             (r"^(\S+) bound twice \((\S+), (\S+)\)$", lambda m: f"{m.group(1)} renseigné deux fois ({m.group(2)}, {m.group(3)})"),
             (r"^approval (\S+) was already used for (.+)$", lambda m: f"l’approbation {m.group(1)} a déjà servi pour {m.group(2)}"),
             (r"^approval (\S+) already binds a different workbook, mapping or output$", lambda m: f"l’approbation {m.group(1)} porte déjà sur un autre classeur, une autre correspondance ou une autre sortie"),
             (r"^a real workbook approval must carry an explicit local owner confirmation for this store \(legacy, imported or forged approvals are refused\)$", lambda m: f"une approbation réelle de classeur doit porter une confirmation locale explicite du propriétaire pour ce registre (les approbations héritées, importées ou forgées sont refusées)"),
             (r"^(\S+) differs between the two specs: a proposal compares one condition$", lambda m: f"{m.group(1)} diffère entre les deux versions\u00a0: une proposition compare une seule condition"),
             (r"^a correction stays on one entity \((\S*) → (\S*)\); a different entity is a new case$", lambda m: f"une correction reste sur une seule entité ({m.group(1)} → {m.group(2)})\u00a0; une autre entité est un nouveau dossier"),
             (r"^(\S+) (\S+): categories sum to (\S+), not 100$", lambda m: f"{m.group(1)} {m.group(2)}\u00a0: les catégories totalisent {m.group(3)}, pas 100"),
             (r"^(\S+): categories (\S+) do not add to the allocation (\S+)$", lambda m: f"{m.group(1)}\u00a0: les catégories {m.group(2)} ne totalisent pas la répartition {m.group(3)}"),
             (r"^the domain horizon (.+) differs from this thesis (.+): not comparable$", lambda m: f"l’horizon des variantes {m.group(1)} diffère de celui de cette question {m.group(2)}\u00a0: non comparable"),
             (r"^the domain is in (\S+) but this thesis is in (\S+): the alternatives cannot be compared$", lambda m: f"les variantes sont en {m.group(1)} mais cette question est en {m.group(2)}\u00a0: elles ne peuvent pas être comparées"),
             (r"^(\S+) is not the supported financing policy of this thesis$", lambda m: f"{m.group(1)} n’est pas la politique de financement prise en charge par cette question"),
             (r"^restricted pool (\S+) would be spent twice \((\S+) > (\S+)\)$", lambda m: f"la réserve affectée {m.group(1)} serait dépensée deux fois ({m.group(2)} > {m.group(3)})"),
             (r"^(\S+) maps to (\S+), proposal says (\S+)$", lambda m: f"{m.group(1)} correspond à {m.group(2)}, la proposition indique {m.group(3)}"),
             (r"^(\S+) holds (\S+), proposal expected (\S+)$", lambda m: f"{m.group(1)} contient {m.group(2)}, la proposition attendait {m.group(3)}"),
             (r"^not a readable \.xlsx package$", lambda m: f"ce fichier n’est pas un paquet .xlsx lisible"),
             (r"^no \[Content_Types\]\.xml$", lambda m: f"le fichier ne contient pas la partie [Content_Types].xml d’un classeur"),
             (r"^workbook periods differ from the thesis periods$", lambda m: f"les périodes du classeur diffèrent de celles de la question"),
             (r"^the submitted form is incomplete or not valid \((.*)\); nothing was saved$", lambda m: f"le formulaire envoyé est incomplet ou non valide\u00a0; rien n’a été enregistré — détail technique (en anglais)\u00a0: {m.group(1)}"),
             (r"^(\S+) exists and was not started by this approval; nothing is overwritten$", lambda m: f"{m.group(1)} existe et n’a pas été commencé par cette approbation\u00a0; rien n’est écrasé"),
             (r"^(.*?)\ (.*?)\ is\ the\ cited\ value\ of\ (.*?)\ v(.*?);\ a\ sourced\ amount\ changes\ only\ through\ its\ source\ revision\.\ Remove\ its\ source\ in\ the\ plan\ editor\ to\ edit\ it\ as\ an\ assumption;\ nothing\ was\ exported$", lambda m: f"{m.group(1)} {m.group(2)} est la valeur citée de {m.group(3)} v{m.group(4)}\u00a0; un montant sourcé ne change que par la révision de sa source. Retirez sa source dans l’éditeur du plan pour le modifier comme hypothèse\u00a0; rien n’a été exporté"),
             (r"^the\ dated\ exchange,\ share\ class\ and\ trading\ currency\ must\ be\ stated\ before\ a\ line\ is\ admitted\ \(trading\ currency\ says\ nothing\ about\ underlying\ currency\ or\ hedging\)$", lambda m: f"la bourse, la catégorie de parts et la devise de négociation datées doivent être indiquées avant qu’une ligne soit admise (la devise de négociation ne dit rien de la devise sous-jacente ni de la couverture)"),
             (r"^the\ new\ association\ is\ the\ same\ version\ as\ \(or\ states\ exactly\ the\ same\ snapshot\ as\)\ the\ association\ now\ cited:\ there\ is\ nothing\ to\ revise\ and\ nothing\ was\ written$", lambda m: f"la nouvelle association est la même version que l’association actuellement citée (ou indique exactement le même relevé)\u00a0: il n’y a rien à réviser et rien n’a été écrit"),
             (r"^a\ newer\ version\ \(v(.*?)\)\ of\ this\ scenario\ exists,\ so\ an\ earlier\ version\ cannot\ be\ saved\ converted;\ open\ the\ latest\ version\ and\ preview\ again;\ nothing\ was\ saved$", lambda m: f"une version plus récente (v{m.group(1)}) de ce scénario existe, donc une version antérieure ne peut pas être enregistrée convertie\u00a0; ouvrez la dernière version et prévisualisez de nouveau\u00a0; rien n’a été enregistré"),
             (r"^the\ file\ is\ not\ in\ the\ supported\ sponsor\ holdings\ layout\ \(date\ line,\ 'Ticker,'\ header\ with\ Name,\ Asset\ Class,\ Weight\ \(%\),\ Exchange\ and\ Currency\ columns\)$", lambda m: f"le fichier n’est pas dans la présentation d’avoirs de promoteur prise en charge (ligne de date, en-tête «\u00a0Ticker,\u00a0» avec les colonnes Name, Asset Class, Weight (%), Exchange et Currency)"),
             (r"^(.*?)\ is\ saved\ as\ (.*?),\ a\ later\ version\ than\ this\ build\ reads\ \((.*?)\);\ it\ was\ not\ opened,\ calculated\ or\ changed\.\ Open\ it\ with\ the\ build\ that\ saved\ it,\ or\ a\ later\ one$", lambda m: f"{m.group(1)} est enregistré au format {m.group(2)}, une version plus récente que celles que cette version lit ({m.group(3)})\u00a0; il n’a été ni ouvert, ni calculé, ni modifié. Ouvrez-le avec la version qui l’a enregistré, ou une plus récente"),
             (r"^a\ newer\ revision\ \(r(.*?)\)\ of\ this\ calendar\ was\ saved\ after\ this\ page\ was\ opened;\ open\ the\ latest\ revision\ and\ save\ again\ from\ there;\ nothing\ was\ saved$", lambda m: f"une révision plus récente (r{m.group(1)}) de ce calendrier a été enregistrée après l’ouverture de cette page\u00a0; ouvrez la dernière révision et enregistrez de nouveau depuis celle-ci\u00a0; rien n’a été enregistré"),
             (r"^a\ pinned\ source\ of\ this\ text\ is\ changed,\ missing\ or\ unreadable\ here;\ it\ cannot\ be\ accepted\ until\ the\ source\ is\ restored\ or\ the\ draft\ re\-cites\ it$", lambda m: f"une source épinglée de ce texte est modifiée, absente ou illisible ici\u00a0; il ne peut pas être accepté tant que la source n’est pas rétablie ou que le brouillon ne la cite pas de nouveau"),
             (r"^(.*?):\ the\ (.*?)\ (.*?)\ must\ be\ a\ decimal\ with\ at\ most\ 12\ digits\ after\ the\ point\ and\ at\ most\ (.*?)\ digits\ in\ all,\ written\ without\ an\ exponent;\ nothing\ was\ converted$", lambda m: f"{m.group(1)}\u00a0: la valeur «\u00a0{m.group(2)}\u00a0» {m.group(3)} doit être un décimal d’au plus 12 chiffres après la virgule et d’au plus {m.group(4)} chiffres en tout, écrit sans exposant\u00a0; rien n’a été converti"),
             (r"^a\ newer\ version\ \(v(.*?)\)\ of\ this\ scenario\ was\ saved\ after\ this\ page\ was\ opened;\ open\ the\ latest\ version\ and\ save\ again\ from\ there;\ nothing\ was\ saved$", lambda m: f"une version plus récente (v{m.group(1)}) de ce scénario a été enregistrée après l’ouverture de cette page\u00a0; ouvrez la dernière version et enregistrez de nouveau depuis celle-ci\u00a0; rien n’a été enregistré"),
             (r"^two\ package\ members\ claim\ the\ same\ plan\ version;\ nothing\ was\ replayed\ \(a\ version\ is\ never\ substituted\ by\ another\ member\ with\ the\ same\ id\)$", lambda m: f"deux membres du dossier revendiquent la même version de plan\u00a0; rien n’a été rejoué (une version n’est jamais remplacée par un autre membre de même identifiant)"),
             (r"^(.*?):\ the\ rate\ does\ not\ say\ how\ it\ is\ quoted;\ state\ (.*?)\ \((.*?)\ per\ item\ currency,\ multiplied\)\ or\ (.*?)\ \(item\ currency\ per\ (.*?),\ divided\)\.\ Nothing\ was\ saved$", lambda m: f"{m.group(1)}\u00a0: le taux ne dit pas comment il est coté\u00a0; indiquez {m.group(2)} ({m.group(3)} par devise de l’élément, multiplié) ou {m.group(4)} (devise de l’élément par {m.group(5)}, divisé). Rien n’a été enregistré"),
             (r"^(.*?)\ v(.*?)\ \(case\ v(.*?)\)\ is\ on\ a\ different\ period\ basis\ than\ this\ workbook\ —\ a\ re\-based\ horizon,\ not\ a\ correction,\ so\ no\ cell\ can\ be\ carried\ over:\ (.*?)$", lambda m: f"{m.group(1)} v{m.group(2)} (dossier v{m.group(3)}) est sur une autre base de périodes que ce classeur — un horizon redéfini, pas une correction, donc aucune cellule ne peut être reportée\u00a0: {m.group(4)}"),
             (r"^this\ older\ scenario\ does\ not\ say\ in\ which\ unit\ its\ amounts\ were\ entered,\ and\ its\ case\ has\ changed\.\ State\ the\ unit;\ nothing\ is\ assumed$", lambda m: f"cet ancien scénario ne dit pas dans quelle unité ses montants ont été saisis, et son dossier a changé. Indiquez l’unité\u00a0; rien n’est supposé"),
             (r"^required\ semantics\ this\ reader\ does\ not\ implement:\ (.*?);\ nothing\ was\ imported\ \(no\ action,\ restriction\ or\ unresolved\ field\ is\ dropped\)$", lambda m: f"sémantiques requises que ce lecteur ne met pas en œuvre\u00a0: {m.group(1)}\u00a0; rien n’a été importé (aucune action, restriction ou champ non résolu n’est abandonné)"),
             (r"^(.*?)\ has\ more\ precision\ than\ this\ cell\ allows\ \((.*?)\);\ enter\ a\ literal\ value\ with\ at\ most\ (.*?)\ decimals\ in\ a\ fresh\ input\ \(nothing\ is\ rounded\)$", lambda m: f"{m.group(1)} a plus de décimales que cette cellule n’en permet ({m.group(2)})\u00a0; saisissez une valeur littérale d’au plus {m.group(3)} décimales dans une nouvelle donnée (rien n’est arrondi)"),
             (r"^a\ newer\ version\ \(v(.*?)\)\ of\ this\ scenario\ was\ saved\ after\ this\ preview;\ open\ the\ latest\ version\ and\ preview\ again;\ nothing\ was\ saved$", lambda m: f"une version plus récente (v{m.group(1)}) de ce scénario a été enregistrée après cet aperçu\u00a0; ouvrez la dernière version et prévisualisez de nouveau\u00a0; rien n’a été enregistré"),
             (r"^INPUTS_SHEET_MOVED:\ this\ workbook\ has\ no\ sheet\ named\ Inputs;\ if\ you\ moved\ the\ input\ table,\ map\ it\ explicitly\ \(workbook\ mapping\)$", lambda m: f"INPUTS_SHEET_MOVED\u00a0: ce classeur n’a pas de feuille nommée Inputs\u00a0; si vous avez déplacé le tableau des données, associez-le explicitement (correspondance de classeur)"),
             (r"^this\ export\ already\ produced\ a\ draft\ from\ a\ different\ edit;\ export\ a\ fresh\ workbook\ for\ another\ edit\ \(nothing\ was\ created\)$", lambda m: f"cet export a déjà produit un brouillon à partir d’une autre modification\u00a0; exportez un nouveau classeur pour une autre modification (rien n’a été créé)"),
             (r"^only\ a\ solved\ value\ that\ holds\ can\ be\ saved\ as\ a\ draft\ \(a\ strict\ condition\ needs\ a\ permitted\ increment\);\ nothing\ was\ saved$", lambda m: f"seule une valeur trouvée qui tient peut être enregistrée comme brouillon (une condition stricte exige un pas permis)\u00a0; rien n’a été enregistré"),
             (r"^(.*?):\ a\ mixed\ settlement\ must\ say\ whether\ its\ fixed\ split\ is\ a\ hypothetical\ scenario\ or\ source\-stated\ \(with\ its\ reference\)$", lambda m: f"{m.group(1)}\u00a0: un règlement mixte doit dire si sa répartition fixe est un scénario hypothétique ou indiquée par une source (avec sa référence)"),
             (r"^the\ plan,\ its\ source\ states\ or\ the\ search\ request\ changed\ since\ the\ result\ was\ shown;\ search\ again\ \(nothing\ was\ saved\)$", lambda m: f"le plan, l’état de ses sources ou la demande de recherche ont changé depuis l’affichage du résultat\u00a0; relancez la recherche (rien n’a été enregistré)"),
             (r"^(.*?):\ a\ mixed\ settlement's\ amounts\ are\ sourced\ per\ part\ \(cash,\ shares,\ stated\ total\);\ choose\ the\ association\ of\ each\ part$", lambda m: f"{m.group(1)}\u00a0: les montants d’un règlement mixte sont sourcés par partie (trésorerie, actions, total indiqué)\u00a0; choisissez l’association de chaque partie"),
             (r"^(.*?)\ is\ a\ conversion,\ which\ has\ no\ cash\ event\ of\ its\ own;\ name\ its\ component\ explicitly\ \(e\.g\.\ (.*?):interest\);\ nothing\ was\ run$", lambda m: f"{m.group(1)} est une conversion, qui n’a pas d’événement de trésorerie propre\u00a0; nommez sa composante explicitement (par exemple {m.group(2)}:interest)\u00a0; rien n’a été exécuté"),
             (r"^(.*?):\ the\ issuer\ of\ the\ cited\ value\ could\ not\ be\ established\ from\ its\ question;\ it\ cannot\ be\ marked\ as\ the\ cited\ value$", lambda m: f"{m.group(1)}\u00a0: l’émetteur de la valeur citée n’a pas pu être établi à partir de sa question\u00a0; elle ne peut pas être marquée comme valeur citée"),
             (r"^state\ the\ plan's\ entity\ basis\ \(the\ legal\ entity\ whose\ payments\ are\ listed\);\ cash\ is\ never\ assumed\ to\ belong\ to\ it$", lambda m: f"indiquez l’entité de référence du plan (l’entité juridique dont les paiements sont listés)\u00a0; la trésorerie n’est jamais supposée lui appartenir"),
             (r"^this\ workbook\ already\ matches\ (.*?)\ v(.*?)\ and\ no\ earlier\ version\ of\ (.*?)\ is\ a\ correction\ of\ it:\ there\ is\ nothing\ to\ carry\ over$", lambda m: f"ce classeur correspond déjà à {m.group(1)} v{m.group(2)} et aucune version antérieure de {m.group(3)} n’en est une correction\u00a0: il n’y a rien à reporter"),
             (r"^the\ package\ would\ inflate\ to\ (.*?)\ bytes\ from\ (.*?)\ \(over\ the\ declared\ size\ or\ compression\-ratio\ limit\);\ nothing\ was\ parsed$", lambda m: f"le paquet se décompresserait en {m.group(1)} octets à partir de {m.group(2)} (au-delà de la taille déclarée ou du taux de compression)\u00a0; rien n’a été analysé"),
             (r"^this\ saved\ question\ uses\ an\ earlier\ calculation\ contract;\ save\ a\ new\ version\ under\ the\ full\ exact\ contract\ first$", lambda m: f"cette question enregistrée utilise un ancien contrat de calcul\u00a0; enregistrez d’abord une nouvelle version selon le contrat exact complet"),
             (r"^the\ new\ document\ is\ the\ same\ bytes\ as\ the\ document\ now\ cited:\ there\ is\ nothing\ to\ revise\ and\ nothing\ was\ written$", lambda m: f"le nouveau document a les mêmes octets que le document actuellement cité\u00a0: il n’y a rien à réviser et rien n’a été écrit"),
             (r"^no\ trusted\ local\ export\ record\ has\ this\ workbook's\ export\ id\ \(a\ workbook\ cannot\ create\ one\);\ nothing\ was\ created$", lambda m: f"aucun enregistrement d’export local de confiance n’a l’identifiant d’export de ce classeur (un classeur ne peut pas en créer un)\u00a0; rien n’a été créé"),
             (r"^this\ amount\ is\ stated\ by\ a\ source\ or\ its\ origin\ is\ not\ recorded;\ only\ an\ assumption\ or\ your\ own\ input\ may\ vary$", lambda m: f"ce montant est indiqué par une source, ou son origine n’est pas enregistrée\u00a0; seule une hypothèse ou votre propre donnée peut varier"),
             (r"^the\ English\ and\ French\ versions\ do\ not\ state\ the\ same\ numbers\ or\ dates;\ correct\ the\ draft\ before\ accepting\ it$", lambda m: f"les versions anglaise et française n’indiquent pas les mêmes nombres ou dates\u00a0; corrigez le brouillon avant de l’accepter"),
             (r"^amount\ sources\ need\ the\ current\ rules:\ tick\ 'read\ under\ the\ current\ rules'\ \(migrate\)\ first;\ nothing\ was\ run$", lambda m: f"les sources de montant exigent les règles actuelles\u00a0: cochez d’abord «\u00a0lire selon les règles actuelles\u00a0» (migration)\u00a0; rien n’a été exécuté"),
             (r"^the\ recorded\ publication\ of\ a\ cited\ document\ changed\ since\ the\ preview;\ preview\ again\ \(nothing\ was\ written\)$", lambda m: f"la publication enregistrée d’un document cité a changé depuis l’aperçu\u00a0; prévisualisez de nouveau (rien n’a été écrit)"),
             (r"^this\ template\ models\ one\ unrestricted\ cash\ account;\ cases\ with\ restricted\ accounts\ stay\ in\ the\ YUCLAW\ model$", lambda m: f"ce modèle représente un seul compte de trésorerie non affecté\u00a0; les dossiers avec des comptes affectés restent dans le modèle YUCLAW"),
             (r"^CHRONOLOGY_CASH_DATE_CONFLICT:\ (.*?):\ the\ action\ is\ dated\ (.*?)\ but\ its\ (.*?)\ is\ (.*?);\ the\ cash\ date\ is\ the\ settlement\ date$", lambda m: f"CHRONOLOGY_CASH_DATE_CONFLICT\u00a0: {m.group(1)}\u00a0: l’action est datée du {m.group(2)}, mais sa date de {m.group(3)} est {m.group(4)}\u00a0; la date de trésorerie est la date de règlement"),
             (r"^(.*?):\ exercise\ and\ expiry\ belong\ to\ an\ equity\ receipt\ from\ an\ exercised\ right\ or\ to\ a\ conversion,\ not\ to\ a\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: l’exercice et l’expiration appartiennent à une rentrée en actions issue d’un droit exercé ou à une conversion, pas à un élément {m.group(2)}"),
             (r"^the\ records\ changed\ since\ the\ preview\ \(source,\ value,\ unit,\ period,\ proposal\ or\ workbook\):\ review\ again$", lambda m: f"les enregistrements ont changé depuis l’aperçu (source, valeur, unité, période, proposition ou classeur)\u00a0: revoyez-les"),
             (r"^the\ base\ case\ is\ (.*?):\ a\ minimal\-change\ search\ needs\ a\ base\ that\ holds\ \(a\ failed\ base\ is\ not\ a\ new\ stress\)$", lambda m: f"le dossier de base est {m.group(1)}\u00a0: une recherche de changement minimal exige une base qui tient (une base en échec n’est pas un nouveau test de résistance)"),
             (r"^(.*?):\ an\ explicit\ owner\ confirmation\ of\ this\ exact\ payload\ is\ required;\ a\ declared\ role\ is\ not\ authority$", lambda m: f"{m.group(1)}\u00a0: une confirmation explicite du propriétaire pour ce contenu exact est requise\u00a0; un rôle déclaré n’est pas une autorité"),
             (r"^the\ preview\ does\ not\ match\ this\ plan\ or\ its\ target;\ preview\ again\ before\ saving\ \(nothing\ was\ saved\)$", lambda m: f"l’aperçu ne correspond pas à ce plan ou à sa cible\u00a0; prévisualisez de nouveau avant d’enregistrer (rien n’a été enregistré)"),
             (r"^(.*?):\ the\ amount\ (.*?)\ is\ not\ the\ cited\ value\ (.*?);\ enter\ the\ cited\ value\ or\ untick\ 'amount\ is\ the\ cited\ value'$", lambda m: f"{m.group(1)}\u00a0: le montant {m.group(2)} n’est pas la valeur citée {m.group(3)}\u00a0; saisissez la valeur citée ou décochez «\u00a0le montant est la valeur citée\u00a0»"),
             (r"^the\ observations\ or\ the\ operation\ changed\ after\ this\ preview;\ review\ the\ new\ preview\ before\ saving$", lambda m: f"les observations ou l’opération ont changé après cet aperçu\u00a0; vérifiez le nouvel aperçu avant d’enregistrer"),
             (r"^the\ file,\ the\ edit\ or\ a\ dependency\ differs\ from\ the\ preview;\ preview\ again\ \(nothing\ was\ created\)$", lambda m: f"le fichier, la modification ou une dépendance diffère de l’aperçu\u00a0; prévisualisez de nouveau (rien n’a été créé)"),
             (r"^(.*?):\ a\ (.*?)\ has\ no\ sourced\ action\ amount\ \(a\ transfer\ uses\ its\ own\ 'amount\ is\ the\ cited\ value'\ control\)$", lambda m: f"{m.group(1)}\u00a0: un élément {m.group(2)} n’a pas de montant d’action sourcé (un virement utilise sa propre case «\u00a0le montant est la valeur citée\u00a0»)"),
             (r"^no\ pending\ confirmation\ with\ this\ id\ for\ this\ workspace\ \(expired,\ restarted\ or\ never\ previewed\)$", lambda m: f"aucune confirmation en attente avec cet identifiant pour cet espace (expirée, serveur redémarré ou jamais prévisualisée)"),
             (r"^the\ question\ or\ the\ search\ changed\ since\ the\ result\ was\ shown;\ search\ again\ \(nothing\ was\ saved\)$", lambda m: f"la question ou la recherche a changé depuis l’affichage du résultat\u00a0; relancez la recherche (rien n’a été enregistré)"),
             (r"^the\ upper\ limit\ must\ not\ be\ below\ the\ lower\ limit,\ and\ a\ permitted\ increment\ must\ be\ positive$", lambda m: f"la limite haute ne doit pas être inférieure à la limite basse, et un pas permis doit être positif"),
             (r"^sources:\ each\ needs\ a\ document,\ dates\ as\ YYYY\-MM\-DD\ and\ a\ sha256\ when\ the\ bytes\ are\ archived$", lambda m: f"sources\u00a0: chacune exige un document, des dates au format AAAA-MM-JJ et un sha256 quand les octets sont archivés"),
             (r"^same\ entity/counterparty/kind/ceiling/dates\ as\ (.*?)\ —\ the\ same\ contract\ may\ not\ be\ counted\ twice$", lambda m: f"même entité, contrepartie, nature, plafond et dates que {m.group(1)} — le même contrat ne peut pas être compté deux fois"),
             (r"^MIXED_SPLIT_INCONSISTENT:\ (.*?):\ cash\ (.*?)\ \+\ shares\ (.*?)\ =\ (.*?),\ not\ the\ stated\ total\ (.*?);\ nothing\ is\ rebalanced$", lambda m: f"MIXED_SPLIT_INCONSISTENT\u00a0: {m.group(1)}\u00a0: trésorerie {m.group(2)} + actions {m.group(3)} = {m.group(4)}, pas le total indiqué {m.group(5)}\u00a0; rien n’est rééquilibré"),
             (r"^condition\ name\ (.*?):\ a\ letter,\ then\ letters,\ digits\ or\ _\ \(16\ characters\ at\ most\),\ each\ name\ once$", lambda m: f"nom de condition {m.group(1)}\u00a0: une lettre, puis des lettres, chiffres ou _ (16 caractères au plus), chaque nom une seule fois"),
             (r"^the\ inspected\ bytes\ are\ not\ available;\ inspect\ the\ returned\ file\ again\ \(nothing\ was\ created\)$", lambda m: f"les octets inspectés ne sont pas disponibles\u00a0; inspectez de nouveau le fichier retourné (rien n’a été créé)"),
             (r"^(.*?)\ lies\ inside\ the\ public\ repository\ (.*?);\ private\ workspaces\ live\ outside\ it\ \(or\ under\ internal/\)$", lambda m: f"{m.group(1)} se trouve dans le dépôt public {m.group(2)}\u00a0; les espaces privés sont hors de celui-ci (ou sous internal/)"),
             (r"^(.*?):\ an\ item\ whose\ source\ context\ was\ detached\ is\ an\ unsupported\ assumption,\ not\ a\ SOURCE\ item$", lambda m: f"{m.group(1)}\u00a0: un élément dont le contexte de source a été détaché est une hypothèse non étayée, pas un élément SOURCE"),
             (r"^the\ new\ document\ is\ not\ verifiable\ in\ this\ workspace's\ source\ archive\ \(nothing\ is\ fetched\)$", lambda m: f"le nouveau document n’est pas vérifiable dans l’archive de sources de cet espace (rien n’est téléchargé)"),
             (r"^price\ unit\ must\ be\ '(.*?)\ per\ share'\ \(the\ alternative's\ currency\);\ got\ (.*?)\.\ Nothing\ is\ converted\.$", lambda m: f"l’unité de prix doit être «\u00a0{m.group(1)} per share\u00a0» (la devise de l’option)\u00a0; reçu\u00a0: {m.group(2)}. Rien n’est converti."),
             (r"^(.*?):\ (.*?)\ is\ not\ the\ cited\ value\ (.*?)\ of\ (.*?)@(.*?)\ \(it\ is\ (.*?)\);\ enter\ the\ cited\ value\ or\ remove\ the\ association$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas la valeur citée {m.group(3)} de {m.group(4)}@{m.group(5)} (c’est {m.group(6)})\u00a0; saisissez la valeur citée ou retirez l’association"),
             (r"^(.*?):\ (.*?)\ amount\ in\ a\ (.*?)\ calendar\ needs\ a\ dated\ rate\ and\ its\ source;\ nothing\ is\ converted\ silently$", lambda m: f"{m.group(1)}\u00a0: un montant en {m.group(2)} dans un calendrier en {m.group(3)} exige un taux daté et sa source\u00a0; rien n’est converti sans le dire"),
             (r"^an\ inverse\ domain\ with\ a\ permitted\ step\ is\ carried\ but\ not\ declared;\ nothing\ was\ replayed$", lambda m: f"un domaine inverse avec un pas permis est transporté mais pas déclaré\u00a0; rien n’a été rejoué"),
             (r"^the\ selected\ order\ (.*?)\ \((.*?)\)\ contradicts\ the\ stated\ edge\(s\):\ (.*?);\ nothing\ was\ calculated\ or\ saved$", lambda m: f"l’ordre choisi {m.group(1)} ({m.group(2)}) contredit le ou les ordres indiqués\u00a0: {m.group(3)}\u00a0; rien n’a été calculé ni enregistré"),
             (r"^(.*?)\ \((.*?)\)\ and\ (.*?)\ \((.*?)\)\ are\ on\ different\ dates;\ a\ same\-day\ order\ cannot\ relate\ them;\ nothing\ was\ run$", lambda m: f"{m.group(1)} ({m.group(2)}) et {m.group(3)} ({m.group(4)}) sont à des dates différentes\u00a0; un ordre du même jour ne peut pas les relier\u00a0; rien n’a été exécuté"),
             (r"^the\ stated\ order\ names\ (.*?),\ which\ is\ not\ an\ item\ or\ component\ of\ this\ plan;\ nothing\ was\ run$", lambda m: f"l’ordre indiqué nomme {m.group(1)}, qui n’est ni un élément ni une composante de ce plan\u00a0; rien n’a été exécuté"),
             (r"^the\ research\-preparation\ status\ and\ its\ required\ semantic\ disagree;\ nothing\ was\ replayed$", lambda m: f"l’état de préparation de recherche et la sémantique qu’il exige ne concordent pas\u00a0; rien n’a été rejoué"),
             (r"^the\ relationship\ type\ is\ computed\ from\ the\ dated\ documents;\ a\ submitted\ type\ is\ refused$", lambda m: f"le type de relation est calculé à partir des documents datés\u00a0; un type soumis est refusé"),
             (r"^the\ store\ or\ the\ closure\ changed\ since\ the\ preview;\ preview\ again\ \(nothing\ was\ written\)$", lambda m: f"le registre ou la fermeture a changé depuis l’aperçu\u00a0; prévisualisez de nouveau (rien n’a été écrit)"),
             (r"^(.*?):\ conversion\ form\ must\ be\ PRICE\ \(per\ share\)\ or\ PER_1000\ \(shares\ per\ 1,000\ of\ principal\)$", lambda m: f"{m.group(1)}\u00a0: la forme de conversion doit être PRICE (par action) ou PER_1000 (actions par 1 000 de principal)"),
             (r"^(.*?):\ amount\ sources,\ event\ support\ and\ a\ stated\ total\ need\ semantics\ (.*?)\ or\ (.*?);\ nothing\ was\ run$", lambda m: f"{m.group(1)}\u00a0: les sources de montant, l’étayage des événements et un total indiqué exigent la sémantique {m.group(2)} ou {m.group(3)}\u00a0; rien n’a été exécuté"),
             (r"^only\ a\ THRESHOLD_FOUND\ result\ can\ be\ saved\ as\ a\ draft\ \(this\ one\ is\ (.*?)\);\ nothing\ was\ made$", lambda m: f"seul un résultat THRESHOLD_FOUND peut être enregistré comme brouillon (celui-ci est {m.group(1)})\u00a0; rien n’a été produit"),
             (r"^the\ project\ or\ a\ selected\ row\ changed\ after\ this\ preview;\ preview\ this\ selection\ again$", lambda m: f"le projet ou une ligne sélectionnée a changé après cet aperçu\u00a0; prévisualisez de nouveau cette sélection"),
             (r"^the\ alternative's\ unit\ (.*?)\ differs\ from\ the\ calendar\ unit\ (.*?);\ nothing\ is\ rescaled\ silently$", lambda m: f"l’unité de l’option {m.group(1)} diffère de l’unité du calendrier {m.group(2)}\u00a0; rien n’est remis à l’échelle sans le dire"),
             (r"^condition\ (.*?)\ is\ used\ but\ not\ declared;\ declare\ it\ with\ a\ state\ \(TRUE,\ FALSE\ or\ UNKNOWN\)$", lambda m: f"la condition {m.group(1)} est utilisée mais pas déclarée\u00a0; déclarez-la avec un état (TRUE, FALSE ou UNKNOWN)"),
             (r"^this\ preview\ no\ longer\ matches\ the\ case\ or\ the\ saved\ scenario;\ open\ the\ preview\ again$", lambda m: f"cet aperçu ne correspond plus au dossier ou au scénario enregistré\u00a0; ouvrez de nouveau l’aperçu"),
             (r"^texts\.(.*?):\ proposed\ text\ is\ required;\ current\ text\ may\ be\ empty\ when\ nothing\ exists\ yet$", lambda m: f"texts.{m.group(1)}\u00a0: le texte proposé est requis\u00a0; le texte actuel peut être vide s’il n’existe encore rien"),
             (r"^(.*?):\ a\ fixed\ stated\ cash\ amount\ needs\ its\ origin\ \(SOURCE\ with\ reference,\ or\ ASSUMPTION\)$", lambda m: f"{m.group(1)}\u00a0: un montant de trésorerie fixe indiqué exige son origine (SOURCE avec référence, ou ASSUMPTION)"),
             (r"^(.*?):\ a\ sourced\ (.*?)\ must\ be\ a\ positive\ amount\ \(zero\ or\ a\ sign\ is\ not\ a\ cited\ action\ amount\)$", lambda m: f"{m.group(1)}\u00a0: un élément {m.group(2)} sourcé doit être un montant positif (zéro ou un signe n’est pas un montant d’action cité)"),
             (r"^(.*?):\ the\ cited\ value\ is\ (.*?)'s\ \((.*?)\);\ this\ item\ belongs\ to\ (.*?);\ nothing\ is\ carried\ across\ issuers$", lambda m: f"{m.group(1)}\u00a0: la valeur citée est celle de {m.group(2)} ({m.group(3)})\u00a0; cet élément appartient à {m.group(4)}\u00a0; rien n’est reporté d’un émetteur à l’autre"),
             (r"^a\ referenced\ input\ changed\ since\ the\ preview\ \((.*?)\);\ preview\ again\ \(nothing\ was\ written\)$", lambda m: f"une donnée référencée a changé depuis l’aperçu ({m.group(1)})\u00a0; prévisualisez de nouveau (rien n’a été écrit)"),
             (r"^(.*?):\ say\ why\ the\ spending\ is\ discretionary\ \(contractual\ obligations\ cannot\ be\ deferred\)$", lambda m: f"{m.group(1)}\u00a0: dites pourquoi la dépense est discrétionnaire (les obligations contractuelles ne peuvent pas être reportées)"),
             (r"^the\ stress\ request\ is\ bound\ to\ another\ thesis\ or\ case\ version\ \(create\ a\ new\ request\)$", lambda m: f"la demande de test de résistance est liée à une autre version de la question ou du dossier (créez une nouvelle demande)"),
             (r"^approval\ (.*?)\ binds\ a\ different\ (.*?)\ \(an\ approval\ cannot\ be\ replayed\ onto\ another\ proposal\)$", lambda m: f"l’approbation {m.group(1)} porte sur un autre élément\u00a0: {m.group(2)} (une approbation ne peut pas être rejouée sur une autre proposition)"),
             (r"^the\ case's\ share\ count\ is\ missing,\ not\ a\ number\ or\ negative;\ nothing\ was\ calculated$", lambda m: f"le nombre d’actions du dossier manque, n’est pas un nombre ou est négatif\u00a0; rien n’a été calculé"),
             (r"^this\ draft\ was\ edited\ after\ you\ opened\ it;\ open\ the\ latest\ version\ and\ decide\ again$", lambda m: f"ce brouillon a été modifié après son ouverture\u00a0; ouvrez la dernière version et décidez de nouveau"),
             (r"^(.*?)\ has\ a\ newer\ revision\ \((.*?)\)\ than\ the\ one\ searched\ \((.*?)\);\ search\ again\ \(nothing\ was\ saved\)$", lambda m: f"{m.group(1)} a une révision plus récente ({m.group(2)}) que celle recherchée ({m.group(3)})\u00a0; relancez la recherche (rien n’a été enregistré)"),
             (r"^fixed\ value\ (.*?)\ for\ (.*?)\ is\ not\ one\ of\ its\ listed\ values\ \(no\ untested\ point\ is\ introduced\)$", lambda m: f"la valeur fixe {m.group(1)} pour {m.group(2)} n’est pas une de ses valeurs listées (aucun point non testé n’est introduit)"),
             (r"^approval\ (.*?)\ does\ not\ bind\ this\ workbook,\ mapping,\ period\ identity,\ case\ or\ output\ \((.*?)\)$", lambda m: f"l’approbation {m.group(1)} ne porte pas sur ce classeur, cette correspondance, cette identité de périodes, ce dossier ou ce résultat ({m.group(2)})"),
             (r"^(.*?):\ write\ the\ number\ with\ ASCII\ digits\ 0\-9\ \(no\ other\ digits\ or\ invisible\ characters\)$", lambda m: f"{m.group(1)}\u00a0: écrivez le nombre avec les chiffres ASCII 0 à 9 (aucun autre chiffre ni caractère invisible)"),
             (r"^(.*?):\ a\ transfer\ either\ RETAINs\ its\ restrictions\ or\ RELEASEs\ them\ under\ a\ stated\ basis$", lambda m: f"{m.group(1)}\u00a0: un virement CONSERVE ses restrictions (RETAIN) ou les LIBÈRE (RELEASE) selon une base indiquée"),
             (r"^(.*?):\ the\ cited\ value\ \((.*?),\ unit\ (.*?)\)\ is\ not\ in\ the\ plan's\ money\ unit\ (.*?);\ nothing\ is\ converted$", lambda m: f"{m.group(1)}\u00a0: la valeur citée ({m.group(2)}, unité {m.group(3)}) n’est pas dans l’unité monétaire du plan {m.group(4)}\u00a0; rien n’est converti"),
             (r"^(.*?)\ runs\ only\ in\ a\ workspace\ marked\ (.*?);\ this\ desk\ has\ no\ marker,\ so\ nothing\ was\ written$", lambda m: f"{m.group(1)} ne s’exécute que dans un espace marqué {m.group(2)}\u00a0; ce bureau n’a pas ce marqueur, donc rien n’a été écrit"),
             (r"^the\ earlier\-plan\-version\ declaration\ and\ plans\.json\ disagree;\ nothing\ was\ replayed$", lambda m: f"la déclaration des versions de plan antérieures et plans.json ne concordent pas\u00a0; rien n’a été rejoué"),
             (r"^source\ revisions\ are\ proposed\ only\ in\ an\ isolated\ \(fictional\ or\ copied\)\ workspace$", lambda m: f"les révisions de source ne sont proposées que dans un espace isolé (fictif ou copié)"),
             (r"^two\ members\ differ\ only\ by\ letter\ case\ or\ Unicode\ normalization;\ nothing\ was\ read$", lambda m: f"deux membres ne diffèrent que par la casse ou la normalisation Unicode\u00a0; rien n’a été lu"),
             (r"^the\ saved\ amounts\ are\ in\ (.*?)\ and\ the\ case\ is\ in\ (.*?);\ a\ currency\ is\ never\ converted\ here$", lambda m: f"les montants enregistrés sont en {m.group(1)} et le dossier en {m.group(2)}\u00a0; une devise n’est jamais convertie ici"),
             (r"^a\ referenced\ input\ changed\ since\ the\ preview;\ preview\ again\ \(nothing\ was\ written\)$", lambda m: f"une donnée référencée a changé depuis l’aperçu\u00a0; prévisualisez de nouveau (rien n’a été écrit)"),
             (r"^(.*?):\ an\ item\ is\ either\ bound\ to\ one\ saved\ association\ version\ or\ detached,\ not\ both$", lambda m: f"{m.group(1)}\u00a0: un élément est soit lié à une version d’association enregistrée, soit détaché, pas les deux"),
             (r"^(.*?):\ record\ line\ (.*?)\ (.*?);\ nothing\ was\ skipped\ or\ written\ and\ the\ journal\ is\ kept\ as\ it\ is$", lambda m: f"{m.group(1)}\u00a0: la ligne d’enregistrement {m.group(2)} {m.group(3)}\u00a0; rien n’a été sauté ni écrit et le journal est conservé tel quel"),
             (r"^a\ project\ holds\ at\ most\ (.*?)\ references;\ (.*?)\ was\ not\ added\ and\ the\ project\ is\ unchanged$", lambda m: f"un projet contient au plus {m.group(1)} références\u00a0; {m.group(2)} n’a pas été ajouté et le projet est inchangé"),
             (r"^(.*?):\ an\ editable\ input\ holds\ a\ formula\ \((.*?)\);\ its\ cached\ value\ is\ never\ taken\ as\ input$", lambda m: f"{m.group(1)}\u00a0: une donnée modifiable contient une formule ({m.group(2)})\u00a0; sa valeur en cache n’est jamais prise comme donnée"),
             (r"^(.*?):\ a\ SOURCE\ term\ needs\ its\ reference\ \(document\ and\ location,\ or\ a\ saved\ binding\)$", lambda m: f"{m.group(1)}\u00a0: une modalité SOURCE exige sa référence (document et emplacement, ou une association enregistrée)"),
             (r"^(.*?):\ changing\ restrictions\ needs\ a\ source\ rule\ \(basis\ SOURCE,\ reference,\ new\ uses\)$", lambda m: f"{m.group(1)}\u00a0: modifier les restrictions exige une règle sourcée (base SOURCE, référence, nouveaux usages)"),
             (r"^a\ project\ holds\ at\ most\ (.*?)\ questions;\ (.*?)\ was\ not\ added\ and\ the\ project\ is\ unchanged$", lambda m: f"un projet contient au plus {m.group(1)} questions\u00a0; {m.group(2)} n’a pas été ajouté et le projet est inchangé"),
             (r"^(.*?):\ write\ dated\ amounts\ as\ 2028\-03\-01:4;\ 2029\-03\-01:4\ \(payment\ days\ as\ 3\-1,\ 9\-1\)$", lambda m: f"{m.group(1)}\u00a0: écrivez les montants datés ainsi\u00a0: 2028-03-01:4; 2029-03-01:4 (jours de paiement comme 3-1, 9-1)"),
             (r"^a\ stated\ same\-day\ order\ needs\ its\ basis:\ SOURCE\ \(with\ reference\)\ or\ ASSUMPTION$", lambda m: f"un ordre du même jour indiqué exige sa base\u00a0: SOURCE (avec référence) ou ASSUMPTION"),
             (r"^(.*?):\ a\ transfer\ must\ retain\ its\ restrictions\ or\ change\ them\ under\ a\ recorded\ rule$", lambda m: f"{m.group(1)}\u00a0: un virement doit conserver ses restrictions ou les modifier selon une règle enregistrée"),
             (r"^(.*?):\ a\ date\ is\ required\ \(a\ release\ with\ an\ unknown\ date\ must\ say\ what\ is\ unknown\)$", lambda m: f"{m.group(1)}\u00a0: une date est requise (une libération à date inconnue doit dire ce qui est inconnu)"),
             (r"^(.*?)\ is\ declared\ in\ the\ manifest\ but\ absent\ from\ the\ package;\ nothing\ was\ replayed$", lambda m: f"{m.group(1)} est déclaré dans le manifeste mais absent du dossier\u00a0; rien n’a été rejoué"),
             (r"^(.*?):\ a\ release\ needs\ its\ basis:\ SOURCE\ \(with\ reference\),\ HYPOTHETICAL\ or\ UNKNOWN$", lambda m: f"{m.group(1)}\u00a0: une libération exige sa base\u00a0: SOURCE (avec référence), HYPOTHETICAL ou UNKNOWN"),
             (r"^(.*?):\ the\ cited\ value\ must\ come\ from\ the\ association\ version\ the\ item\ is\ bound\ to$", lambda m: f"{m.group(1)}\u00a0: la valeur citée doit provenir de la version d’association à laquelle l’élément est lié"),
             (r"^the\ mapping\ was\ made\ for\ different\ workbook\ bytes;\ check\ it\ against\ this\ file$", lambda m: f"la correspondance a été faite pour d’autres octets de classeur\u00a0; vérifiez-la avec ce fichier"),
             (r"^a\ proposal\ cannot\ declare\ itself\ (.*?);\ accepting\ a\ fact\ is\ a\ separate\ review\ step$", lambda m: f"une proposition ne peut pas se déclarer elle-même «\u00a0{m.group(1)}\u00a0»\u00a0; accepter un fait est une étape de revue distincte"),
             (r"^name\ the\ unresolved\ field,\ the\ document\ needed\ and\ the\ result\ it\ could\ affect$", lambda m: f"nommez le champ non résolu, le document nécessaire et le résultat qu’il pourrait modifier"),
             (r"^money\ unit\ (.*?)\ is\ not\ supported;\ use\ e\.g\.\ 'USD\ millions'\ \(CAD,\ USD,\ EUR\ or\ GBP\)$", lambda m: f"l’unité monétaire {m.group(1)} n’est pas prise en charge\u00a0; utilisez par exemple «\u00a0USD millions\u00a0» (CAD, USD, EUR ou GBP)"),
             (r"^that\ case\ cites\ documents\ after\ its\ own\ cutoff;\ it\ cannot\ be\ a\ rebase\ target$", lambda m: f"ce dossier cite des documents postérieurs à sa propre date limite\u00a0; il ne peut pas être une cible de report"),
             (r"^forbidden\ content\ (.*?)\ \(macros,\ external\ links,\ connections\ or\ embedded\ objects\)$", lambda m: f"contenu interdit {m.group(1)} (macros, liens externes, connexions ou objets incorporés)"),
             (r"^record\ types\ that\ may\ not\ travel\ in\ a\ package\ \(registry\ rule\ is\ not\ COPY\):\ (.*?)$", lambda m: f"types d’enregistrement qui ne peuvent pas voyager dans un dossier (la règle du registre n’est pas COPY)\u00a0: {m.group(1)}"),
             (r"^(.*?):\ declared\ but\ not\ used\ by\ any\ listed\ action\ \(it\ could\ not\ change\ anything\)$", lambda m: f"{m.group(1)}\u00a0: déclarée(s) mais utilisée(s) par aucune action listée (cela ne pourrait rien changer)"),
             (r"^(.*?):\ in\ French\ write\ the\ decimal\ with\ a\ comma\ \(19,6\);\ a\ point\ is\ not\ accepted$", lambda m: f"{m.group(1)}\u00a0: en français, écrivez le décimal avec une virgule (19,6)\u00a0; le point n’est pas accepté"),
             (r"^(.*?):\ a\ transfer\ between\ currencies\ is\ not\ supported;\ no\ conversion\ is\ assumed$", lambda m: f"{m.group(1)}\u00a0: un virement entre devises n’est pas pris en charge\u00a0; aucune conversion n’est supposée"),
             (r"^transfers:\ year,\ from\ and\ to\ must\ name\ a\ period\ and\ two\ different\ accounts$", lambda m: f"transfers\u00a0: l’année, le départ et l’arrivée doivent nommer une période et deux comptes différents"),
             (r"^(.*?)\ v(.*?)\ is\ not\ a\ recorded\ thesis\ version\ \(no\ substitution\ with\ the\ current\ one\)$", lambda m: f"{m.group(1)} v{m.group(2)} n’est pas une version enregistrée de la question (aucune substitution par la version actuelle)"),
             (r"^(.*?):\ put\ (.*?)\ \+\ convert\ (.*?)\ >\ 1\ —\ the\ same\ notes\ cannot\ be\ both\ repaid\ and\ converted$", lambda m: f"{m.group(1)}\u00a0: remboursement anticipé {m.group(2)} + conversion {m.group(3)} > 1 — les mêmes billets ne peuvent pas être à la fois remboursés et convertis"),
             (r"^(.*?)\ combinations\ exceed\ the\ declared\ bound;\ narrow\ the\ axes\ \(nothing\ was\ run\)$", lambda m: f"{m.group(1)} combinaisons dépassent la limite déclarée\u00a0; réduisez les axes (rien n’a été exécuté)"),
             (r"^a\ listed\ inverse\ domain\ is\ carried\ but\ not\ declared;\ nothing\ was\ replayed$", lambda m: f"un domaine inverse listé est transporté mais pas déclaré\u00a0; rien n’a été rejoué"),
             (r"^an\ input\ changed\ after\ this\ preview;\ review\ the\ new\ preview\ before\ saving$", lambda m: f"une donnée a changé après cet aperçu\u00a0; vérifiez le nouvel aperçu avant d’enregistrer"),
             (r"^(.*?):\ amounts\ and\ prices\ are\ positive;\ the\ kind\ of\ event\ gives\ the\ direction$", lambda m: f"{m.group(1)}\u00a0: les montants et les prix sont positifs\u00a0; la nature de l’événement donne le sens"),
             (r"^(.*?):\ a\ chronology\ is\ a\ list\ of\ dated\ corporate\ events\ of\ a\ financing\ action$", lambda m: f"{m.group(1)}\u00a0: une chronologie est une liste d’événements de société datés d’une action de financement"),
             (r"^(.*?):\ an\ unknown\ release\ must\ state\ the\ assumed\ date\ of\ its\ hypothetical\ run$", lambda m: f"{m.group(1)}\u00a0: une libération inconnue doit indiquer la date supposée de son exécution hypothétique"),
             (r"^(.*?)\ is\ not\ a\ readable\ regular\ file\ \(a\ link,\ folder\ or\ pipe\ is\ never\ opened\)$", lambda m: f"{m.group(1)} n’est pas un fichier ordinaire lisible (un lien, un dossier ou un tube n’est jamais ouvert)"),
             (r"^not\ a\ (.*?)\ workbook\ \(an\ unsupported\ template\ is\ refused;\ no\ unit\ is\ assumed\)$", lambda m: f"ce n’est pas un classeur {m.group(1)} (un modèle non pris en charge est refusé\u00a0; aucune unité n’est supposée)"),
             (r"^no\ cell\ at\ table\ (.*?),\ row\ (.*?),\ column\ (.*?)\ in\ this\ document;\ nothing\ was\ proposed$", lambda m: f"aucune cellule au tableau {m.group(1)}, ligne {m.group(2)}, colonne {m.group(3)} dans ce document\u00a0; rien n’a été proposé"),
             (r"^the\ company\ catalog\ of\ this\ workspace\ is\ malformed;\ nothing\ was\ changed$", lambda m: f"le catalogue des sociétés de cet espace est mal formé\u00a0; rien n’a été modifié"),
             (r"^(.*?):\ a\ source\ reference\ is\ one\ saved\ association\ version\ \(id\ and\ revision\)$", lambda m: f"{m.group(1)}\u00a0: une référence de source est une version d’association enregistrée (identifiant et révision)"),
             (r"^a\ conditional\ example\ is\ not\ saved\ as\ a\ plan\ version;\ nothing\ was\ saved$", lambda m: f"un exemple conditionnel n’est pas enregistré comme version de plan\u00a0; rien n’a été enregistré"),
             (r"^the\ proposal\ or\ the\ check\ changed\ since\ it\ was\ shown;\ nothing\ was\ saved$", lambda m: f"la proposition ou la vérification a changé depuis son affichage\u00a0; rien n’a été enregistré"),
             (r"^window_end\ is\ not\ an\ available\ single\-year\ period\ on\ or\ after\ the\ start$", lambda m: f"window_end n’est pas une période d’un an disponible égale ou postérieure au début"),
             (r"^fund\ (.*?):\ ticker,\ exchange,\ share\ class\ and\ trading\ currency\ are\ required$", lambda m: f"fonds {m.group(1)}\u00a0: le symbole, la bourse, la catégorie de parts et la devise de négociation sont requis"),
             (r"^receiving\ account\ (.*?)\ is\ not\ an\ account\ of\ this\ calendar;\ nothing\ was\ run$", lambda m: f"le compte de réception {m.group(1)} n’est pas un compte de ce calendrier\u00a0; rien n’a été exécuté"),
             (r"^(.*?):\ (.*?)\ is\ not\ a\ non\-negative\ amount\ \(digits\ and\ an\ optional\ decimal\ point\)$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas un montant positif ou nul (des chiffres et un point décimal facultatif)"),
             (r"^(.*?)\ has\ a\ newer\ revision\ \((.*?)\)\ than\ the\ one\ previewed\ \((.*?)\);\ nothing\ was\ saved$", lambda m: f"{m.group(1)} a une révision plus récente ({m.group(2)}) que celle prévisualisée ({m.group(3)})\u00a0; rien n’a été enregistré"),
             (r"^this\ workbook\ is\ not\ linked\ to\ an\ export,\ so\ no\ scenario\ can\ be\ built$", lambda m: f"ce classeur n’est lié à aucun export, donc aucun scénario ne peut être construit"),
             (r"^the\ file\ says\ (.*?)\ but\ its\ trusted\ export\ record\ is\ (.*?);\ nothing\ was\ created$", lambda m: f"le fichier indique {m.group(1)}, mais son enregistrement d’export de confiance est {m.group(2)}\u00a0; rien n’a été créé"),
             (r"^the\ selection\ did\ not\ reproduce\ its\ tested\ status;\ nothing\ was\ saved$", lambda m: f"la sélection n’a pas reproduit son statut testé\u00a0; rien n’a été enregistré"),
             (r"^the\ closure\ has\ unresolved\ or\ refused\ records:\ (.*?);\ nothing\ was\ written$", lambda m: f"la fermeture contient des enregistrements non résolus ou refusés\u00a0: {m.group(1)}\u00a0; rien n’a été écrit"),
             (r"^the\ plan\ currency\ differs\ from\ its\ money\ unit;\ one\ currency\ per\ plan$", lambda m: f"la devise du plan diffère de son unité monétaire\u00a0; une seule devise par plan"),
             (r"^prerequisites\ apply\ to\ cash\ receipts\ \(DEBT,\ EQUITY\);\ (.*?)\ has\ no\ receipt$", lambda m: f"les préalables s’appliquent aux rentrées de trésorerie (DEBT, EQUITY)\u00a0; {m.group(1)} n’a pas de rentrée"),
             (r"^the\ project\ changed\ after\ this\ preview;\ preview\ this\ selection\ again$", lambda m: f"le projet a changé après cet aperçu\u00a0; prévisualisez de nouveau cette sélection"),
             (r"^no\ declared\ conditions:\ declare\ at\ least\ one\ condition\ or\ value\ list$", lambda m: f"aucune condition déclarée\u00a0: déclarez au moins une condition ou une liste de valeurs"),
             (r"^the\ selection\ did\ not\ reproduce\ its\ tested\ result;\ nothing\ was\ made$", lambda m: f"la sélection n’a pas reproduit son résultat testé\u00a0; rien n’a été produit"),
             (r"^(.*?)\ must\ follow\ (.*?)\ but\ the\ compiled\ order\ does\ not;\ nothing\ was\ reported$", lambda m: f"{m.group(1)} doit suivre {m.group(2)}, mais l’ordre compilé ne le fait pas\u00a0; rien n’a été présenté"),
             (r"^the\ document\ or\ the\ snapshot\ changed\ since\ the\ difference\ was\ shown$", lambda m: f"le document ou le relevé a changé depuis l’affichage de la différence"),
             (r"^a\ scenario\ selects\ exactly\ one\ recorded\ reading\ per\ chosen\ question$", lambda m: f"un scénario choisit exactement une lecture enregistrée par question choisie"),
             (r"^(.*?):\ a\ deferral\ is\ a\ negative\ 'add'\ to\ the\ spending\ line\ in\ the\ window$", lambda m: f"{m.group(1)}\u00a0: un report est un «\u00a0add\u00a0» négatif sur la ligne de dépense dans la fenêtre"),
             (r"^this\ workbook\ was\ exported\ from\ project\ (.*?),\ not\ (.*?);\ nothing\ was\ created$", lambda m: f"ce classeur a été exporté du projet {m.group(1)}, pas de {m.group(2)}\u00a0; rien n’a été créé"),
             (r"^this\ draft\ was\ edited\ after\ you\ opened\ it;\ open\ the\ latest\ version$", lambda m: f"ce brouillon a été modifié après son ouverture\u00a0; ouvrez la dernière version"),
             (r"^that\ set\ was\ not\ tested\ as\ a\ feasible\ selection;\ nothing\ was\ saved$", lambda m: f"cet ensemble n’a pas été testé comme une sélection réalisable\u00a0; rien n’a été enregistré"),
             (r"^(.*?):\ a\ revolving\ facility\ needs\ its\ stated\ reborrowing\ rule\ and\ basis$", lambda m: f"{m.group(1)}\u00a0: une facilité renouvelable exige sa règle de réemprunt indiquée et sa base"),
             (r"^the\ package\ contains\ a\ VBA\ project;\ macros\ are\ never\ opened\ or\ run$", lambda m: f"le paquet contient un projet VBA\u00a0; les macros ne sont jamais ouvertes ni exécutées"),
             (r"^(.*?):\ approvals\ are\ owner\ actions\ recorded\ elsewhere,\ never\ in\ a\ lever$", lambda m: f"{m.group(1)}\u00a0: les approbations sont des actions du propriétaire enregistrées ailleurs, jamais dans un levier"),
             (r"^that\ document\ is\ not\ in\ this\ desk's\ archive;\ nothing\ was\ proposed$", lambda m: f"ce document n’est pas dans l’archive de ce bureau\u00a0; rien n’a été proposé"),
             (r"^this\ preview\ no\ longer\ matches\ the\ proposal;\ open\ a\ fresh\ preview$", lambda m: f"cet aperçu ne correspond plus à la proposition\u00a0; ouvrez un nouvel aperçu"),
             (r"^the\ alternative\ is\ in\ (.*?)\ and\ the\ calendar\ in\ (.*?);\ nothing\ is\ converted$", lambda m: f"l’option est en {m.group(1)} et le calendrier en {m.group(2)}\u00a0; rien n’est converti"),
             (r"^the\ draft\ did\ not\ reproduce\ the\ selected\ result;\ nothing\ was\ made$", lambda m: f"le brouillon n’a pas reproduit le résultat choisi\u00a0; rien n’a été produit"),
             (r"^this\ request\ was\ quarantined\ after\ an\ interruption;\ preview\ again$", lambda m: f"cette demande a été mise en quarantaine après une interruption\u00a0; prévisualisez de nouveau"),
             (r"^choose\ one\ exact\ cell\ of\ an\ archived\ document;\ nothing\ was\ saved$", lambda m: f"choisissez une cellule précise d’un document archivé\u00a0; rien n’a été enregistré"),
             (r"^same\-day\ order\ must\ be\ UNKNOWN,\ RECEIPTS_FIRST\ or\ PAYMENTS_FIRST$", lambda m: f"l’ordre du même jour doit être UNKNOWN, RECEIPTS_FIRST ou PAYMENTS_FIRST"),
             (r"^operator\ (.*?)\ is\ not\ supported\ \(AND,\ OR\ only\);\ nothing\ was\ evaluated$", lambda m: f"l’opérateur {m.group(1)} n’est pas pris en charge (AND, OR seulement)\u00a0; rien n’a été évalué"),
             (r"^the\ link,\ the\ document\ or\ the\ holdings\ changed\ since\ the\ preview$", lambda m: f"le lien, le document ou les avoirs ont changé depuis l’aperçu"),
             (r"^(.*?)\ distinct\ \(entity,\ permitted\-use\)\ lots\ exceed\ (.*?);\ nothing\ was\ run$", lambda m: f"{m.group(1)} lots distincts (entité, usage permis) dépassent {m.group(2)}\u00a0; rien n’a été exécuté"),
             (r"^(.*?):\ a\ transfer\ in\ (.*?)\ is\ refused\ in\ this\ (.*?)\ plan;\ nothing\ is\ converted$", lambda m: f"{m.group(1)}\u00a0: un virement en {m.group(2)} est refusé dans ce plan en {m.group(3)}\u00a0; rien n’est converti"),
             (r"^that\ set\ was\ not\ tested\ as\ meeting\ the\ target;\ nothing\ was\ made$", lambda m: f"cet ensemble n’a pas été testé comme atteignant la cible\u00a0; rien n’a été produit"),
             (r"^context\.json:\ unknown\ requirement\ fields\ (.*?);\ nothing\ was\ imported$", lambda m: f"context.json\u00a0: champs d’exigence inconnus {m.group(1)}\u00a0; rien n’a été importé"),
             (r"^(.*?):\ an\ external\ relationship\ target\ is\ refused\ and\ never\ resolved$", lambda m: f"{m.group(1)}\u00a0: une cible de relation externe est refusée et jamais résolue"),
             (r"^already\ under\ the\ exact\ calendar\ contract\ \(payment\-calendar/2\)$", lambda m: f"déjà sous le contrat de calendrier exact (payment-calendar/2)"),
             (r"^the\ range\ has\ (.*?)\ permitted\ amounts;\ between\ 1\ and\ (.*?)\ are\ supported$", lambda m: f"l’intervalle compte {m.group(1)} montants permis\u00a0; de 1 à {m.group(2)} sont pris en charge"),
             (r"^the\ evaluation\ cap\ must\ be\ a\ positive\ whole\ number\ of\ at\ most\ (.*?)$", lambda m: f"le plafond d’évaluations doit être un nombre entier positif d’au plus {m.group(1)}"),
             (r"^members\ that\ are\ not\ declared\ components\ \(never\ read\ or\ run\):\ (.*?)$", lambda m: f"membres qui ne sont pas des composantes déclarées (jamais lus ni exécutés)\u00a0: {m.group(1)}"),
             (r"^uncompressed\ size\ or\ compression\ ratio\ over\ the\ declared\ limit$", lambda m: f"taille décompressée ou taux de compression au-delà de la limite déclarée"),
             (r"^map\ at\ least\ one\ cell\ to\ a\ calendar\ item;\ nothing\ was\ exported$", lambda m: f"associez au moins une cellule à un élément du calendrier\u00a0; rien n’a été exporté"),
             (r"^(.*?):\ a\ stated\ total\ principal\ belongs\ to\ a\ mixed\ settlement\ only$", lambda m: f"{m.group(1)}\u00a0: un principal total indiqué n’appartient qu’à un règlement mixte"),
             (r"^(.*?):\ the\ confirmation\ does\ not\ match\ this\ operation\ or\ workspace$", lambda m: f"{m.group(1)}\u00a0: la confirmation ne correspond pas à cette opération ou à cet espace"),
             (r"^the\ workbook\ or\ the\ selected\ cells\ changed\ after\ this\ preview$", lambda m: f"le classeur ou les cellules choisies ont changé après cet aperçu"),
             (r"^(.*?):\ write\ an\ exact\ number\ with\ digits\ 0\-9\ \(and\ a\ decimal\ point\)$", lambda m: f"{m.group(1)}\u00a0: écrivez un nombre exact avec les chiffres 0 à 9 (et un point décimal)"),
             (r"^fund\ (.*?):\ split\ adjustment:\ the\ quotation\ is\ not\ in\ the\ document$", lambda m: f"fonds {m.group(1)}\u00a0: ajustement de fractionnement\u00a0: la citation n’est pas dans le document"),
             (r"^(.*?):\ 'add'\ needs\ an\ existing\ value\ \(a\ missing\ input\ is\ not\ zero\)$", lambda m: f"{m.group(1)}\u00a0: «\u00a0add\u00a0» exige une valeur existante (une donnée manquante n’est pas zéro)"),
             (r"^(.*?)\ citation\(s\)\ after\ the\ information\ cutoff\ (.*?),\ e\.g\.\ (.*?)\ available\ (.*?)$", lambda m: f"{m.group(1)} citation(s) postérieure(s) à la date limite d’information {m.group(2)}, par exemple {m.group(3)} disponible le {m.group(4)}"),
             (r"^(.*?):\ (.*?)\ is\ not\ one\ of\ the\ stated\ alternatives\ (.*?);\ nothing\ was\ saved$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas une des variantes indiquées {m.group(3)}\u00a0; rien n’a été enregistré"),
             (r"^currency\ (.*?)\ differs\ from\ the\ money\ unit\ (.*?);\ nothing\ is\ converted$", lambda m: f"la devise {m.group(1)} diffère de l’unité monétaire {m.group(2)}\u00a0; rien n’est converti"),
             (r"^record\ types\ without\ a\ portable\ rule:\ (.*?);\ nothing\ was\ imported$", lambda m: f"types d’enregistrement sans règle portable\u00a0: {m.group(1)}\u00a0; rien n’a été importé"),
             (r"^the\ comparison\ changed\ since\ it\ was\ shown;\ nothing\ was\ saved$", lambda m: f"la comparaison a changé depuis son affichage\u00a0; rien n’a été enregistré"),
             (r"^this\ preview\ no\ longer\ matches\ its\ inputs;\ nothing\ was\ saved$", lambda m: f"cet aperçu ne correspond plus à ses données\u00a0; rien n’a été enregistré"),
             (r"^a\ draft\ research\ record\ cannot\ carry\ authority\-like\ fields:\ (.*?)$", lambda m: f"un brouillon d’enregistrement de recherche ne peut pas porter de champs semblables à une autorité\u00a0: {m.group(1)}"),
             (r"^no\ saved\ stress\ request\ with\ that\ id\ for\ this\ thesis\ version$", lambda m: f"aucune demande de test de résistance enregistrée avec cet identifiant pour cette version de la question"),
             (r"^test\ interruption\ after\ the\ staged\ child,\ before\ consumption$", lambda m: f"interruption de test après l’enfant préparé, avant sa consommation"),
             (r"^(.*?):\ no\ supported\ alternative\ is\ recorded;\ it\ stays\ unresolved$", lambda m: f"{m.group(1)}\u00a0: aucune variante étayée n’est enregistrée\u00a0; la question reste non résolue"),
             (r"^choose\ one\ of\ the\ four\ decisions;\ nothing\ is\ chosen\ for\ you$", lambda m: f"choisissez une des quatre décisions\u00a0; rien n’est choisi à votre place"),
             (r"^(.*?)\ external\ link\ part\(s\);\ links\ are\ not\ followed\ or\ refreshed$", lambda m: f"{m.group(1)} partie(s) de lien externe\u00a0; les liens ne sont ni suivis ni actualisés"),
             (r"^(.*?)\ would\ both\ retire\ the\ same\ principal\ \((.*?)\);\ choose\ one\ branch$", lambda m: f"{m.group(1)} retireraient le même principal ({m.group(2)})\u00a0; choisissez une seule branche"),
             (r"^gate\ (.*?)\ refers\ back\ to\ itself\ through\ (.*?);\ nothing\ was\ evaluated$", lambda m: f"la condition {m.group(1)} se réfère à elle-même par {m.group(2)}\u00a0; rien n’a été évalué"),
             (r"^this\ reader\ understands\ (.*?),\ (.*?)\ and\ (.*?),\ not\ (.*?);\ nothing\ was\ imported$", lambda m: f"ce lecteur comprend {m.group(1)}, {m.group(2)} et {m.group(3)}, pas {m.group(4)}\u00a0; rien n’a été importé"),
             (r"^a\ project\ holds\ at\ most\ (.*?)\ references;\ the\ cell\ was\ not\ added$", lambda m: f"un projet contient au plus {m.group(1)} références\u00a0; la cellule n’a pas été ajoutée"),
             (r"^(.*?)\ →\ (.*?):\ not\ a\ template\ input\ and\ calendar\ item\ of\ this\ project$", lambda m: f"{m.group(1)} → {m.group(2)}\u00a0: ce n’est pas une donnée du modèle et un élément du calendrier de ce projet"),
             (r"^choose\ at\ least\ one\ changed\ input;\ not\ changed\ or\ unknown:\ (.*?)$", lambda m: f"choisissez au moins une donnée modifiée\u00a0; non modifiées ou inconnues\u00a0: {m.group(1)}"),
             (r"^(.*?):\ the\ rate\ must\ say\ how\ it\ is\ quoted:\ (.*?)\ \((.*?)\ per\ (.*?)\)\ or\ (.*?)\ \((.*?)\ per\ (.*?)\)$", lambda m: f"{m.group(1)}\u00a0: le taux doit dire comment il est coté\u00a0: {m.group(2)} ({m.group(3)} par {m.group(4)}) ou {m.group(5)} ({m.group(6)} par {m.group(7)})"),
             (r"^(.*?):\ (.*?)\ (.*?)\ instances\ span\ more\ than\ (.*?)\ months;\ nothing\ was\ expanded$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} occurrences ({m.group(3)}) couvrent plus de {m.group(4)} mois\u00a0; rien n’a été développé"),
             (r"^(.*?)\.(.*?):\ the\ only\ sourced\ field\ is\ the\ association's\ cited\ value$", lambda m: f"{m.group(1)}.{m.group(2)}\u00a0: le seul champ sourcé est la valeur citée de l’association"),
             (r"^(.*?):\ the\ confirmed\ payload\ differs\ from\ what\ is\ being\ written$", lambda m: f"{m.group(1)}\u00a0: le contenu confirmé diffère de ce qui est en cours d’écriture"),
             (r"^the\ proposal\ changed\ since\ it\ was\ shown;\ nothing\ was\ saved$", lambda m: f"la proposition a changé depuis son affichage\u00a0; rien n’a été enregistré"),
             (r"^the\ snapshot\ changed\ since\ it\ was\ shown;\ nothing\ was\ saved$", lambda m: f"le relevé a changé depuis son affichage\u00a0; rien n’a été enregistré"),
             (r"^fund\ (.*?):\ fee:\ the\ quotation\ showing\ (.*?)%\ is\ not\ in\ the\ document$", lambda m: f"fonds {m.group(1)}\u00a0: frais\u00a0: la citation indiquant {m.group(2)} % n’est pas dans le document"),
             (r"^unsupported\ research\ record\ schema\ (.*?)\ \(refused,\ not\ skipped\)$", lambda m: f"format d’enregistrement de recherche non pris en charge {m.group(1)} (refusé, pas ignoré)"),
             (r"^above\ (.*?)\ bytes\ \(an\ explicit\ refusal;\ the\ cap\ is\ not\ removed\)$", lambda m: f"plus de {m.group(1)} octets (un refus explicite\u00a0; la limite n’est pas levée)"),
             (r"^that\ comparison\ is\ no\ longer\ available;\ nothing\ was\ saved$", lambda m: f"cette comparaison n’est plus disponible\u00a0; rien n’a été enregistré"),
             (r"^a\ comparison\ holds\ the\ baseline\ and\ at\ most\ (.*?)\ alternatives$", lambda m: f"une comparaison contient le scénario de base et au plus {m.group(1)} options"),
             (r"^(.*?):\ a\ release\ states\ the\ new\ permitted\ uses\ \(a\ list\ or\ ANY\)$", lambda m: f"{m.group(1)}\u00a0: une libération indique les nouveaux usages permis (une liste ou ANY)"),
             (r"^settlement\ execution\ did\ not\ settle;\ nothing\ was\ reported$", lambda m: f"l’exécution du règlement n’a pas abouti\u00a0; rien n’a été présenté"),
             (r"^this\ plan\ is\ already\ under\ the\ exact\ calculation\ contract$", lambda m: f"ce plan est déjà sous le contrat de calcul exact"),
             (r"^write\ each\ condition\ as\ name=TRUE,\ FALSE\ or\ UNKNOWN,\ not\ (.*?)$", lambda m: f"écrivez chaque condition sous la forme nom=TRUE, FALSE ou UNKNOWN, pas {m.group(1)}"),
             (r"^advance\ moves\ 0\ <\ amount\ ≤\ the\ receipt\ to\ an\ earlier\ date$", lambda m: f"l’avancement déplace un montant (0 < montant ≤ la rentrée) à une date antérieure"),
             (r"^reschedule\ moves\ 0\ <\ amount\ ≤\ the\ payment\ to\ a\ LATER\ date$", lambda m: f"le report déplace un montant (0 < montant ≤ le paiement) à une date POSTÉRIEURE"),
             (r"^earlier\ plan\ versions\ are\ malformed;\ nothing\ was\ replayed$", lambda m: f"les versions de plan antérieures sont mal formées\u00a0; rien n’a été rejoué"),
             (r"^this\ reader\ understands\ (.*?)\ only,\ not\ (.*?);\ nothing\ was\ imported$", lambda m: f"ce lecteur ne comprend que {m.group(1)}, pas {m.group(2)}\u00a0; rien n’a été importé"),
             (r"^this\ reader\ understands\ (.*?)\ and\ (.*?),\ not\ (.*?);\ nothing\ was\ imported$", lambda m: f"ce lecteur comprend {m.group(1)} et {m.group(2)}, pas {m.group(3)}\u00a0; rien n’a été importé"),
             (r"^only\ authored\ drafts\ \(Q\-…\)\ can\ be\ revised\ from\ the\ editor$", lambda m: f"seuls les brouillons rédigés (Q-…) peuvent être révisés depuis l’éditeur"),
             (r"^choose\ two\ different\ listed\ variables\ and\ a\ listed\ result$", lambda m: f"choisissez deux variables listées différentes et un résultat listé"),
             (r"^a\ source\ hash\ must\ be\ 64\ lowercase\ hexadecimal\ characters$", lambda m: f"une empreinte de source doit compter 64 caractères hexadécimaux minuscules"),
             (r"^release_assumptions:\ unknown\ condition\ or\ prerequisite\ (.*?):\ (.*?)$", lambda m: f"release_assumptions\u00a0: condition ou préalable inconnu {m.group(1)}\u00a0: {m.group(2)}"),
             (r"^(.*?)\ refused:\ only\ \.xlsx\ \(no\ macro\-enabled\ or\ legacy\ formats\)$", lambda m: f"{m.group(1)} refusé\u00a0: seulement .xlsx (aucun format avec macros ni ancien format)"),
             (r"^select\ at\ least\ one\ open\ question\ with\ recorded\ readings$", lambda m: f"sélectionnez au moins une question ouverte avec des lectures enregistrées"),
             (r"^stated\ order\ (.*?):\ write\ one\ per\ line\ as\ LATER\ after\ EARLIER$", lambda m: f"ordre indiqué {m.group(1)}\u00a0: écrivez un ordre par ligne sous la forme POSTÉRIEUR after ANTÉRIEUR"),
             (r"^the\ confirmation\ window\ passed;\ preview\ the\ action\ again$", lambda m: f"le délai de confirmation est passé\u00a0; prévisualisez de nouveau l’action"),
             (r"^the\ result\ changed\ since\ it\ was\ shown;\ nothing\ was\ saved$", lambda m: f"le résultat a changé depuis son affichage\u00a0; rien n’a été enregistré"),
             (r"^the\ packet\ changed\ since\ it\ was\ shown;\ nothing\ was\ saved$", lambda m: f"le dossier a changé depuis son affichage\u00a0; rien n’a été enregistré"),
             (r"^(.*?):\ a\ condition\ takes\ the\ values\ false,\ true\ in\ that\ order$", lambda m: f"{m.group(1)}\u00a0: une condition prend les valeurs false, true dans cet ordre"),
             (r"^(.*?);\ nothing\ was\ merged\ or\ saved:\ test\ again\ from\ the\ start$", lambda m: f"{m.group(1)}\u00a0; rien n’a été fusionné ni enregistré\u00a0: testez de nouveau depuis le début"),
             (r"^two\ members\ differ\ only\ by\ case\ or\ Unicode\ normalization$", lambda m: f"deux membres ne diffèrent que par la casse ou la normalisation Unicode"),
             (r"^say\ what\ must\ be\ corrected,\ or\ why\ the\ text\ is\ rejected$", lambda m: f"indiquez ce qui doit être corrigé, ou pourquoi le texte est rejeté"),
             (r"^(.*?):\ total_principal\ is\ sourced\ only\ on\ a\ mixed\ settlement$", lambda m: f"{m.group(1)}\u00a0: total_principal n’est sourcé que pour un règlement mixte"),
             (r"^the\ stated\ same\-day\ order\ is\ a\ cycle:\ (.*?);\ nothing\ was\ run$", lambda m: f"l’ordre du même jour indiqué forme un cycle\u00a0: {m.group(1)}\u00a0; rien n’a été exécuté"),
             (r"^(.*?):\ only\ a\ transfer\ may\ have\ an\ unknown\ prerequisite\ here$", lambda m: f"{m.group(1)}\u00a0: seul un virement peut avoir ici un préalable inconnu"),
             (r"^the\ check\ changed\ since\ it\ was\ shown;\ nothing\ was\ saved$", lambda m: f"la vérification a changé depuis son affichage\u00a0; rien n’a été enregistré"),
             (r"^this\ alternative\ has\ a\ newer\ version;\ nothing\ was\ saved$", lambda m: f"cette option a une version plus récente\u00a0; rien n’a été enregistré"),
             (r"^the\ brief\ changed\ since\ it\ was\ shown;\ nothing\ was\ saved$", lambda m: f"la fiche a changé depuis son affichage\u00a0; rien n’a été enregistré"),
             (r"^the\ permitted\ increment\ must\ be\ a\ whole\ number\ of\ cents$", lambda m: f"le pas permis doit être un nombre entier de centimes"),
             (r"^fund\ (.*?):\ period\ end:\ the\ quotation\ is\ not\ in\ the\ document$", lambda m: f"fonds {m.group(1)}\u00a0: fin de période\u00a0: la citation n’est pas dans le document"),
             (r"^fund\ (.*?):\ fee\ period:\ the\ quotation\ is\ not\ in\ the\ document$", lambda m: f"fonds {m.group(1)}\u00a0: période des frais\u00a0: la citation n’est pas dans le document"),
             (r"^this\ record's\ unit\ is\ known;\ there\ is\ nothing\ to\ choose$", lambda m: f"l’unité de cet enregistrement est connue\u00a0; il n’y a rien à choisir"),
             (r"^(.*?)/(.*?)\ has\ no\ terminating\ decimal\ form;\ nothing\ was\ rounded$", lambda m: f"{m.group(1)}/{m.group(2)} n’a pas d’écriture décimale finie\u00a0; rien n’a été arrondi"),
             (r"^a\ financing\ draft\ cannot\ carry\ authority\-like\ fields:\ (.*?)$", lambda m: f"un brouillon de financement ne peut pas porter de champs semblables à une autorité\u00a0: {m.group(1)}"),
             (r"^(.*?):\ a\ transfer\ names\ its\ source\ and\ destination\ accounts$", lambda m: f"{m.group(1)}\u00a0: un virement nomme ses comptes de départ et d’arrivée"),
             (r"^condition\ (.*?):\ state\ must\ be\ TRUE,\ FALSE\ or\ UNKNOWN,\ not\ (.*?)$", lambda m: f"condition {m.group(1)}\u00a0: l’état doit être TRUE, FALSE ou UNKNOWN, pas {m.group(2)}"),
             (r"^the\ evaluation\ limit\ must\ be\ a\ whole\ number\ from\ 1\ to\ (.*?)$", lambda m: f"la limite d’évaluations doit être un nombre entier de 1 à {m.group(1)}"),
             (r"^(.*?)\ is\ at\ version\ (.*?):\ reopen\ the\ latest\ draft\ and\ revise\ it$", lambda m: f"{m.group(1)} est à la version {m.group(2)}\u00a0: rouvrez le dernier brouillon et révisez-le"),
             (r"^interest_case\ must\ be\ reference,\ low,\ high\ or\ contract$", lambda m: f"interest_case doit être reference, low, high ou contract"),
             (r"^include:\ (.*?)\ is\ not\ a\ listed\ action\ of\ this\ plan\ revision$", lambda m: f"include\u00a0: {m.group(1)} n’est pas une action listée de cette révision du plan"),
             (r"^choose\ two\ different\ named\ axes\ of\ the\ saved\ domain\ \((.*?)\)$", lambda m: f"choisissez deux axes nommés différents du domaine enregistré ({m.group(1)})"),
             (r"^(.*?):\ a\ date\ is\ required,\ or\ say\ what\ is\ unknown\ about\ it$", lambda m: f"{m.group(1)}\u00a0: une date est requise, ou dites ce qui en est inconnu"),
             (r"^no\ association\ can\ be\ drafted:\ (.*?)\ —\ (.*?);\ nothing\ was\ saved$", lambda m: f"aucune association ne peut être rédigée\u00a0: {m.group(1)} — {m.group(2)}\u00a0; rien n’a été enregistré"),
             (r"^(.*?)\ (.*?)\ already\ recorded\ \(append\ a\ new\ id\ or\ a\ new\ version\)$", lambda m: f"{m.group(1)} {m.group(2)} est déjà enregistré (ajoutez un nouvel identifiant ou une nouvelle version)"),
             (r"^money\ unit\ (.*?)\ is\ not\ supported;\ use\ e\.g\.\ 'USD\ millions'$", lambda m: f"l’unité monétaire {m.group(1)} n’est pas prise en charge\u00a0; utilisez par exemple «\u00a0USD millions\u00a0»"),
             (r"^(.*?):\ authority\-like\ fields\ are\ refused,\ never\ imported:\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: les champs semblables à une autorité sont refusés, jamais importés\u00a0: {m.group(2)}"),
             (r"^the\ draft\ version\ is\ missing\ or\ is\ not\ a\ whole\ number$", lambda m: f"la version du brouillon manque ou n’est pas un nombre entier"),
             (r"^statement\ lines\ are\ typed\ again\ from\ the\ new\ document$", lambda m: f"les lignes du relevé sont saisies de nouveau à partir du nouveau document"),
             (r"^(.*?)\ revision\ (.*?)\ already\ exists:\ revise\ the\ latest\ revision$", lambda m: f"{m.group(1)} révision {m.group(2)} existe déjà\u00a0: révisez la dernière révision"),
             (r"^that\ cell\ cannot\ be\ read\ \((.*?)\);\ the\ project\ is\ unchanged$", lambda m: f"cette cellule ne peut pas être lue ({m.group(1)})\u00a0; le projet est inchangé"),
             (r"^no\ disposition\ for\ (.*?);\ nothing\ was\ previewed\ or\ written$", lambda m: f"aucune décision pour {m.group(1)}\u00a0; rien n’a été prévisualisé ni écrit"),
             (r"^(.*?):\ amounts\ are\ positive;\ the\ kind\ gives\ the\ direction$", lambda m: f"{m.group(1)}\u00a0: les montants sont positifs\u00a0; la nature donne le sens"),
             (r"^the\ proposed\ case\ does\ not\ match\ the\ proposal\ digest$", lambda m: f"le dossier proposé ne correspond pas à l’empreinte de la proposition"),
             (r"^statement\ line\ (.*?):\ TYPE\ \|\ weight\ %\ \|\ label\ \|\ quotation$", lambda m: f"ligne de relevé {m.group(1)}\u00a0: TYPE | pondération % | libellé | citation"),
             (r"^(.*?)\ events\ exceed\ (.*?)\ for\ one\ alternative;\ nothing\ was\ run$", lambda m: f"{m.group(1)} événements dépassent {m.group(2)} pour une option\u00a0; rien n’a été exécuté"),
             (r"^(.*?):\ amount\ source\ target\ must\ be\ one\ of\ (.*?)\ for\ a\ (.*?)\ \(not\ (.*?)\)$", lambda m: f"{m.group(1)}\u00a0: la cible d’une source de montant doit être l’une des suivantes\u00a0: {m.group(2)} pour un élément {m.group(3)} (pas {m.group(4)})"),
             (r"^state\ the\ same\-day\ ordering\ convention\ explicitly\ \((.*?)\)$", lambda m: f"indiquez explicitement la convention d’ordre du même jour ({m.group(1)})"),
             (r"^the\ chosen\ document\ is\ the\ saved\ snapshot's\ own\ file$", lambda m: f"le document choisi est le fichier même du relevé enregistré"),
             (r"^include\ (.*?):\ name\ declared\ conditions\ \(false/true\)\ only$", lambda m: f"include {m.group(1)}\u00a0: nommez seulement des conditions déclarées (false/true)"),
             (r"^(.*?):\ state\ the\ lever's\ origin\ \((.*?)\)\ and\ its\ note\ or\ source$", lambda m: f"{m.group(1)}\u00a0: indiquez l’origine du levier ({m.group(2)}) et sa note ou sa source"),
             (r"^the\ workbook\ is\ over\ (.*?)\ bytes\ \(refused,\ not\ truncated\)$", lambda m: f"le classeur dépasse {m.group(1)} octets (refusé, pas tronqué)"),
             (r"^an\ item\ needs\ a\ key\ \(A\-Z,\ 0\-9,\ \.\ _\ \-\)\ and\ a\ kind\ \((.*?)\)$", lambda m: f"un élément exige une clé (A-Z, 0-9, . _ -) et une nature ({m.group(1)})"),
             (r"^(.*?):\ permitted\ uses\ must\ be\ a\ list,\ 'ANY'\ or\ 'UNKNOWN'$", lambda m: f"{m.group(1)}\u00a0: les usages permis doivent être une liste, «\u00a0ANY\u00a0» ou «\u00a0UNKNOWN\u00a0»"),
             (r"^(.*?):\ amount\ sources\ must\ be\ a\ list\ of\ at\ most\ (.*?)\ entries$", lambda m: f"{m.group(1)}\u00a0: les sources de montant doivent être une liste d’au plus {m.group(2)} entrées"),
             (r"^(.*?):\ state\ the\ fee\ as\ an\ amount\ or\ a\ percent,\ not\ both$", lambda m: f"{m.group(1)}\u00a0: indiquez les frais en montant ou en pourcentage, pas les deux"),
             (r"^(.*?):\ local\ absolute\ paths\ are\ refused\ and\ never\ read:\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: les chemins locaux absolus sont refusés et jamais lus\u00a0: {m.group(2)}"),
             (r"^holdings\ date:\ the\ quotation\ is\ not\ in\ the\ document$", lambda m: f"date des avoirs\u00a0: la citation n’est pas dans le document"),
             (r"^window_start\ is\ not\ an\ available\ single\-year\ period$", lambda m: f"window_start n’est pas une période d’un an disponible"),
             (r"^unsupported\ scenario\ schema\ (.*?)\ \(refused,\ not\ skipped\)$", lambda m: f"format de scénario non pris en charge {m.group(1)} (refusé, pas ignoré)"),
             (r"^(.*?):\ a\ transfer\ needs\ two\ different\ declared\ accounts$", lambda m: f"{m.group(1)}\u00a0: un virement exige deux comptes déclarés différents"),
             (r"^declare\ one\ currency\ and\ unit\ for\ the\ whole\ ledger$", lambda m: f"déclarez une seule devise et une seule unité pour tout le registre"),
             (r"^unknown\ required\ components\ (.*?);\ nothing\ was\ imported$", lambda m: f"composantes requises inconnues {m.group(1)}\u00a0; rien n’a été importé"),
             (r"^(.*?)\ is\ now\ at\ revision\ (.*?);\ the\ preview\ showed\ revision\ (.*?)$", lambda m: f"{m.group(1)} est maintenant à la révision {m.group(2)}\u00a0; l’aperçu montrait la révision {m.group(3)}"),
             (r"^this\ is\ not\ a\ numeric\ input\ listed\ in\ the\ question$", lambda m: f"ce n’est pas une donnée numérique listée dans la question"),
             (r"^weight\ basis:\ the\ quotation\ is\ not\ in\ the\ document$", lambda m: f"base de pondération\u00a0: la citation n’est pas dans le document"),
             (r"^set:\ (.*?)\ is\ not\ a\ listed\ action\ of\ this\ plan\ revision$", lambda m: f"set\u00a0: {m.group(1)} n’est pas une action listée de cette révision du plan"),
             (r"^choose\ at\ least\ one\ listed\ amount\ to\ make\ editable$", lambda m: f"choisissez au moins un montant listé à rendre modifiable"),
             (r"^schedule\ variant\ (.*?):\ (.*?)\ is\ not\ a\ scheduled\ obligation$", lambda m: f"variante d’échéancier {m.group(1)}\u00a0: {m.group(2)} n’est pas une obligation inscrite à l’échéancier"),
             (r"^not\ a\ saved\ ETF\ return\ comparison\ of\ this\ project$", lambda m: f"ce n’est pas une comparaison de rendements de FNB enregistrée dans ce projet"),
             (r"^terms\ not\ defined\ for\ (.*?):\ (.*?);\ nothing\ was\ interpreted$", lambda m: f"modalités non définies pour {m.group(1)}\u00a0: {m.group(2)}\u00a0; rien n’a été interprété"),
             (r"^(.*?)\ is\ not\ a\ number\ under\ the\ English\ rule\ \(1,234\.5\)$", lambda m: f"{m.group(1)} n’est pas un nombre selon la règle anglaise (1,234.5)"),
             (r"^use\ condition\ names,\ AND,\ OR\ and\ parentheses\ only$", lambda m: f"utilisez seulement des noms de conditions, AND, OR et des parenthèses"),
             (r"^already\ under\ the\ exact\ contract\ \(dated\-ledger/2\)$", lambda m: f"déjà sous le contrat exact (dated-ledger/2)"),
             (r"^(.*?)\ is\ at\ revision\ (.*?):\ revise\ from\ the\ latest\ revision$", lambda m: f"{m.group(1)} est à la révision {m.group(2)}\u00a0: révisez depuis la dernière révision"),
             (r"^bound\ case\ (.*?)\ is\ not\ stored\ with\ the\ thesis\ journal$", lambda m: f"le dossier lié {m.group(1)} n’est pas enregistré avec le journal de la question"),
             (r"^(.*?)\ is\ over\ the\ (.*?)\-byte\ limit\ \(refused,\ not\ truncated\)$", lambda m: f"{m.group(1)} dépasse la limite de {m.group(2)} octets (refusé, pas tronqué)"),
             (r"^alternative\ line\ (.*?)\ needs\ four\ parts\ separated\ by\ \|$", lambda m: f"la ligne d’option {m.group(1)} exige quatre parties séparées par |"),
             (r"^CHRONOLOGY_ORDER:\ (.*?):\ settlement\ (.*?)\ is\ after\ expiry\ (.*?)$", lambda m: f"CHRONOLOGY_ORDER\u00a0: {m.group(1)}\u00a0: le règlement {m.group(2)} est postérieur à l’expiration {m.group(3)}"),
             (r"^(.*?):\ two\ amount\ sources\ for\ (.*?);\ one\ source\ per\ amount$", lambda m: f"{m.group(1)}\u00a0: deux sources de montant pour {m.group(2)}\u00a0; une seule source par montant"),
             (r"^(.*?)\ is\ not\ a\ number\ under\ the\ French\ rule\ \(1\ 234,5\)$", lambda m: f"{m.group(1)} n’est pas un nombre selon la règle française (1 234,5)"),
             (r"^(.*?)\ and\ (.*?)\ resolve\ to\ the\ same\ event;\ nothing\ was\ run$", lambda m: f"{m.group(1)} et {m.group(2)} désignent le même événement\u00a0; rien n’a été exécuté"),
             (r"^gate\ nesting\ deeper\ than\ (.*?);\ nothing\ was\ evaluated$", lambda m: f"imbrication des conditions plus profonde que {m.group(1)}\u00a0; rien n’a été évalué"),
             (r"^(.*?)\ values\ were\ submitted;\ at\ most\ (.*?)\ \(and\ (.*?)\ distinct\)$", lambda m: f"{m.group(1)} valeurs ont été soumises\u00a0; au plus {m.group(2)} (et {m.group(3)} distinctes)"),
             (r"^(.*?):\ amount\ missing\ \(a\ missing\ input\ is\ never\ zero\)$", lambda m: f"{m.group(1)}\u00a0: montant manquant (une donnée manquante n’est jamais zéro)"),
             (r"^advance\ applies\ to\ a\ dated\ receipt\ of\ the\ ledger$", lambda m: f"l’avancement s’applique à une rentrée datée du registre"),
             (r"^source\ status\ declaration\ and\ component\ disagree$", lambda m: f"la déclaration d’état des sources et la composante ne concordent pas"),
             (r"^the\ statement's\ quotation\ is\ not\ in\ the\ document$", lambda m: f"la citation de l’énoncé n’est pas dans le document"),
             (r"^transfers:\ (.*?)\ may\ not\ move\ funds\ to\ (.*?)\ \(permitted:\ (.*?)\)$", lambda m: f"transfers\u00a0: {m.group(1)} ne peut pas transférer de fonds vers {m.group(2)} (permis\u00a0: {m.group(3)})"),
             (r"^(.*?):\ transfers/uses\ exceed\ the\ reserved\ balance\ in\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: les virements ou usages dépassent le solde réservé en {m.group(2)}"),
             (r"^choose\ a\ question\ and\ a\ calendar\ in\ this\ project$", lambda m: f"choisissez une question et un calendrier de ce projet"),
             (r"^(.*?)\ combinations\ requested;\ at\ most\ (.*?)\ are\ evaluated$", lambda m: f"{m.group(1)} combinaisons demandées\u00a0; au plus {m.group(2)} sont évaluées"),
             (r"^this\ point\ did\ not\ reproduce;\ nothing\ was\ saved$", lambda m: f"ce point n’a pas été reproduit\u00a0; rien n’a été enregistré"),
             (r"^fictional\ authority\ outside\ a\ fixture\ workspace$", lambda m: f"autorité fictive hors d’un espace de jeu de données fictif"),
             (r"^(.*?):\ additional\ operating\ cash\ is\ a\ positive\ 'add'$", lambda m: f"{m.group(1)}\u00a0: la trésorerie d’exploitation supplémentaire est un «\u00a0add\u00a0» positif"),
             (r"^(.*?):\ XML\ part\ over\ (.*?)\ bytes\ \(refused,\ not\ truncated\)$", lambda m: f"{m.group(1)}\u00a0: partie XML de plus de {m.group(2)} octets (refusée, pas tronquée)"),
             (r"^declare\ one\ currency\ and\ unit\ for\ the\ calendar$", lambda m: f"déclarez une seule devise et une seule unité pour le calendrier"),
             (r"^write\ the\ explanation\ first;\ nothing\ was\ saved$", lambda m: f"rédigez d’abord l’explication\u00a0; rien n’a été enregistré"),
             (r"^texts:\ give\ the\ English\ and\ the\ French\ version$", lambda m: f"textes\u00a0: donnez la version anglaise et la version française"),
             (r"^(.*?):\ origin\ must\ be\ SOURCE,\ ASSUMPTION\ or\ UNKNOWN$", lambda m: f"{m.group(1)}\u00a0: l’origine doit être SOURCE, ASSUMPTION ou UNKNOWN"),
             (r"^CHRONOLOGY_ORDER:\ (.*?):\ exercise\ (.*?)\ is\ after\ expiry\ (.*?)$", lambda m: f"CHRONOLOGY_ORDER\u00a0: {m.group(1)}\u00a0: l’exercice {m.group(2)} est postérieur à l’expiration {m.group(3)}"),
             (r"^(.*?)\ sets\ exceed\ the\ cap\ of\ (.*?);\ nothing\ was\ searched$", lambda m: f"{m.group(1)} ensembles dépassent le plafond de {m.group(2)}\u00a0; rien n’a été recherché"),
             (r"^unsupported\ semantic\ version\ (.*?);\ nothing\ was\ run$", lambda m: f"version sémantique non prise en charge {m.group(1)}\u00a0; rien n’a été exécuté"),
             (r"^drafts\ are\ saved\ only\ in\ an\ isolated\ workspace$", lambda m: f"les brouillons ne sont enregistrés que dans un espace isolé"),
             (r"^a\ project\ needs\ a\ name\ and\ a\ research\ question$", lambda m: f"un projet exige un nom et une question de recherche"),
             (r"^cutoff\ must\ be\ a\ date\ in\ YYYY\-MM\-DD\ form,\ not\ (.*?)$", lambda m: f"la date limite doit être une date au format AAAA-MM-JJ, pas {m.group(1)}"),
             (r"^four\-case\ attribution\ needs\ a\ capex\ input\ for\ (.*?)$", lambda m: f"l’attribution en quatre cas exige une donnée d’investissement pour {m.group(1)}"),
             (r"^bound\ case\ (.*?)\ on\ disk\ does\ not\ match\ its\ address$", lambda m: f"le dossier lié {m.group(1)} sur disque ne correspond pas à son adresse"),
             (r"^the\ exported\ file\ no\ longer\ matches\ its\ record$", lambda m: f"le fichier exporté ne correspond plus à son enregistrement"),
             (r"^give\ the\ calendar\ a\ name;\ nothing\ was\ created$", lambda m: f"donnez un nom au calendrier\u00a0; rien n’a été créé"),
             (r"^(.*?)\ events\ exceed\ the\ limit\ of\ (.*?);\ nothing\ was\ run$", lambda m: f"{m.group(1)} événements dépassent la limite de {m.group(2)}\u00a0; rien n’a été exécuté"),
             (r"^holdings\ date\ (.*?)\ differs\ from\ (.*?)\ in\ the\ quotation$", lambda m: f"la date des avoirs {m.group(1)} diffère de la date {m.group(2)} de la citation"),
             (r"^each\ alternative\ appears\ once\ in\ a\ comparison$", lambda m: f"chaque option figure une seule fois dans une comparaison"),
             (r"^give\ the\ comparison\ a\ name;\ nothing\ was\ saved$", lambda m: f"donnez un nom à la comparaison\u00a0; rien n’a été enregistré"),
             (r"^precedence\ entries\ are\ \[later_id,\ earlier_id\]$", lambda m: f"les entrées de préséance sont [identifiant_postérieur, identifiant_antérieur]"),
             (r"^(.*?)\ unknown\ conditions;\ at\ most\ (.*?)\ can\ be\ explored$", lambda m: f"{m.group(1)} conditions inconnues\u00a0; au plus {m.group(2)} peuvent être explorées"),
             (r"^(.*?)\ is\ at\ version\ (.*?):\ rebase\ from\ the\ latest\ draft$", lambda m: f"{m.group(1)} est à la version {m.group(2)}\u00a0: reportez depuis le dernier brouillon"),
             (r"^fund\ (.*?):\ (.*?):\ the\ quotation\ is\ not\ in\ the\ document$", lambda m: f"fonds {m.group(1)}\u00a0: {m.group(2)}\u00a0: la citation n’est pas dans le document"),
             (r"^proposal\ type\ (.*?)\ is\ not\ supported\ \(supported:\ (.*?)\)$", lambda m: f"le type de proposition {m.group(1)} n’est pas pris en charge (pris en charge\u00a0: {m.group(2)})"),
             (r"^schedule_variant\ is\ not\ defined\ for\ this\ case$", lambda m: f"schedule_variant n’est pas défini pour ce dossier"),
             (r"^fixed\ axis\ (.*?)\ is\ not\ another\ axis\ of\ the\ domain$", lambda m: f"l’axe fixe {m.group(1)} n’est pas un autre axe du domaine"),
             (r"^a\ held\-fund\ position\ names\ the\ fund\ it\ holds$", lambda m: f"une position en fonds détenu nomme le fonds détenu"),
             (r"^(.*?):\ receipt\ account\ must\ be\ a\ declared\ account$", lambda m: f"{m.group(1)}\u00a0: le compte de réception doit être un compte déclaré"),
             (r"^(.*?):\ give\ a\ date\ or\ a\ window\ \[earliest,\ latest\]$", lambda m: f"{m.group(1)}\u00a0: donnez une date ou une fenêtre [au plus tôt, au plus tard]"),
             (r"^(.*?)\ is\ present\ but\ not\ declared\ in\ the\ manifest$", lambda m: f"{m.group(1)} est présent mais pas déclaré dans le manifeste"),
             (r"^invalid\ or\ mismatched\ source\ status\ snapshot$", lambda m: f"instantané d’état des sources non valide ou discordant"),
             (r"^that\ cell\ is\ already\ on\ this\ project's\ shelf$", lambda m: f"cette cellule est déjà sur l’étagère de ce projet"),
             (r"^choose\ at\ most\ (.*?)\ observations;\ (.*?)\ were\ selected$", lambda m: f"choisissez au plus {m.group(1)} observations\u00a0; {m.group(2)} ont été choisies"),
             (r"^(.*?):\ conversion\ year\ must\ not\ be\ after\ maturity$", lambda m: f"{m.group(1)}\u00a0: l’année de conversion ne doit pas être postérieure à l’échéance"),
             (r"^(.*?):\ (.*?)\ is\ restricted\ and\ has\ no\ release\ path\ to\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} est affecté et n’a pas de voie de libération vers {m.group(3)}"),
             (r"^a\ holdings\ snapshot\ states\ its\ weight_basis$", lambda m: f"un relevé d’avoirs indique sa base de pondération (weight_basis)"),
             (r"^a\ plan\ cannot\ carry\ authority\-like\ fields:\ (.*?)$", lambda m: f"un plan ne peut pas porter de champs semblables à une autorité\u00a0: {m.group(1)}"),
             (r"^(.*?):\ a\ source\-stated\ split\ needs\ its\ reference$", lambda m: f"{m.group(1)}\u00a0: une répartition indiquée par une source exige sa référence"),
             (r"^(.*?):\ chronology\ events\ are\ (.*?),\ each\ at\ most\ once$", lambda m: f"{m.group(1)}\u00a0: les événements de chronologie sont {m.group(2)}, chacun au plus une fois"),
             (r"^(.*?):\ kind\ must\ be\ receipt,\ payment\ or\ transfer$", lambda m: f"{m.group(1)}\u00a0: la nature doit être receipt, payment ou transfer"),
             (r"^deferral\ applies\ to\ a\ payment\ of\ the\ ledger$", lambda m: f"le report s’applique à un paiement du registre"),
             (r"^choose\ at\ least\ one\ cell;\ nothing\ was\ added$", lambda m: f"choisissez au moins une cellule\u00a0; rien n’a été ajouté"),
             (r"^line\ (.*?):\ the\ quotation\ is\ not\ in\ the\ document$", lambda m: f"ligne {m.group(1)}\u00a0: la citation n’est pas dans le document"),
             (r"^(.*?)\ is\ not\ a\ holdings\ snapshot\ of\ this\ project$", lambda m: f"{m.group(1)} n’est pas un relevé d’avoirs de ce projet"),
             (r"^(.*?):\ transfers\ exceed\ the\ reserved\ balance\ in\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: les virements dépassent le solde réservé en {m.group(2)}"),
             (r"^(.*?):\ this\ cell\ does\ not\ accept\ negative\ values$", lambda m: f"{m.group(1)}\u00a0: cette cellule n’accepte pas de valeurs négatives"),
             (r"^this\ checkpoint\ belongs\ to\ another\ project$", lambda m: f"ce point de contrôle appartient à un autre projet"),
             (r"^(.*?)\.(.*?):\ support\ basis\ must\ be\ SOURCE\ or\ ASSUMED$", lambda m: f"{m.group(1)}.{m.group(2)}\u00a0: la base d’étayage doit être SOURCE ou ASSUMED"),
             (r"^(.*?)\ cannot\ come\ after\ itself;\ nothing\ was\ run$", lambda m: f"{m.group(1)} ne peut pas suivre lui-même\u00a0; rien n’a été exécuté"),
             (r"^only\ NO_NEW_FINANCING_INFLOWS\ is\ supported$", lambda m: f"seul NO_NEW_FINANCING_INFLOWS est pris en charge"),
             (r"^authority\-like\ fields\ cannot\ be\ exported:\ (.*?)$", lambda m: f"les champs semblables à une autorité ne peuvent pas être exportés\u00a0: {m.group(1)}"),
             (r"^(.*?):\ local\ paths\ are\ refused\ and\ never\ read:\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: les chemins locaux sont refusés et jamais lus\u00a0: {m.group(2)}"),
             (r"^terminal\ (.*?)\ ≠\ opening\ \+\ receipts\ −\ payments\ (.*?)$", lambda m: f"ressources finales {m.group(1)} ≠ ouverture + rentrées − paiements {m.group(2)}"),
             (r"^window_start\ leaves\ fewer\ than\ three\ years$", lambda m: f"window_start laisse moins de trois ans"),
             (r"^this\ thesis\ has\ fewer\ than\ two\ domain\ axes$", lambda m: f"cette question a moins de deux axes de domaine"),
             (r"^refused:\ authority\ fields\ (.*?)\ /\ local\ paths\ (.*?)$", lambda m: f"refusé\u00a0: champs d’autorité {m.group(1)} / chemins locaux {m.group(2)}"),
             (r"^(.*?):\ recurrence\ must\ be\ monthly\ or\ quarterly$", lambda m: f"{m.group(1)}\u00a0: la récurrence doit être mensuelle ou trimestrielle"),
             (r"^window\ year\ (.*?)\ must\ be\ a\ single\-year\ period$", lambda m: f"l’année de fenêtre {m.group(1)} doit être une période d’un an"),
             (r"^op_id\ (.*?)\ already\ used\ for\ different\ content$", lambda m: f"l’identifiant d’opération {m.group(1)} est déjà utilisé pour un autre contenu"),
             (r"^share\ unit\ (.*?)\ is\ not\ supported;\ use\ one\ of\ (.*?)$", lambda m: f"l’unité d’actions {m.group(1)} n’est pas prise en charge\u00a0; utilisez l’une des suivantes\u00a0: {m.group(2)}"),
             (r"^(.*?):\ event\ support\ is\ (.*?)\ on\ a\ financing\ action$", lambda m: f"{m.group(1)}\u00a0: l’étayage d’un événement porte sur {{occurrence, date}} d’une action de financement"),
             (r"^the\ evaluation\ cap\ must\ be\ between\ 1\ and\ (.*?)$", lambda m: f"le plafond d’évaluations doit être compris entre 1 et {m.group(1)}"),
             (r"^unexpected\ text\ after\ the\ gate\ expression$", lambda m: f"texte inattendu après l’expression de conditions"),
             (r"^symlink\ member\ (.*?)\ refused;\ nothing\ was\ read$", lambda m: f"membre lien symbolique {m.group(1)} refusé\u00a0; rien n’a été lu"),
             (r"^local\ absolute\ paths\ cannot\ be\ exported:\ (.*?)$", lambda m: f"les chemins locaux absolus ne peuvent pas être exportés\u00a0: {m.group(1)}"),
             (r"^(.*?):\ write\ the\ number\ with\ ASCII\ digits\ 0\-9$", lambda m: f"{m.group(1)}\u00a0: écrivez le nombre avec les chiffres ASCII 0 à 9"),
             (r"^(.*?):\ (.*?)\ is\ sourced\ only\ on\ a\ mixed\ settlement$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est sourcé que pour un règlement mixte"),
             (r"^(.*?):\ the\ evidence\ association\ (.*?)\ v(.*?)\ is\ missing$", lambda m: f"{m.group(1)}\u00a0: l’association de preuve {m.group(2)} v{m.group(3)} est absente"),
             (r"^a\ fork\ needs\ a\ name;\ nothing\ was\ written$", lambda m: f"une bifurcation exige un nom\u00a0; rien n’a été écrit"),
             (r"^at\ most\ (.*?)\ next\ actions;\ nothing\ was\ added$", lambda m: f"au plus {m.group(1)} prochaines actions\u00a0; rien n’a été ajouté"),
             (r"^only\ authored\ drafts\ can\ be\ rebased\ here$", lambda m: f"seuls les brouillons rédigés peuvent être reportés ici"),
             (r"^the\ reading\ in\ context\ was\ not\ confirmed$", lambda m: f"la lecture en contexte n’a pas été confirmée"),
             (r"^operator\ (.*?)\ is\ not\ supported\ \(supported:\ (.*?)\)$", lambda m: f"l’opérateur {m.group(1)} n’est pas pris en charge (pris en charge\u00a0: {m.group(2)})"),
             (r"^template\ (.*?)\ is\ not\ supported\ \(supported:\ (.*?)\)$", lambda m: f"le modèle {m.group(1)} n’est pas pris en charge (pris en charge\u00a0: {m.group(2)})"),
             (r"^(.*?)\ changed\ while\ being\ read;\ open\ it\ again$", lambda m: f"{m.group(1)} a changé pendant sa lecture\u00a0; ouvrez-le de nouveau"),
             (r"^choose\ between\ 1\ and\ (.*?)\ drafts\ to\ compare$", lambda m: f"choisissez entre 1 et {m.group(1)} brouillons à comparer"),
             (r"^a\ bridge\ takes\ exactly\ two\ observations$", lambda m: f"un pont prend exactement deux observations"),
             (r"^(.*?):\ a\ recurrence\ needs\ a\ known\ first\ date$", lambda m: f"{m.group(1)}\u00a0: une récurrence exige une première date connue"),
             (r"^name\ the\ company\ or\ fund\ and\ the\ record$", lambda m: f"nommez la société ou le fonds et l’enregistrement"),
             (r"^no\ earlier\ case\ version\ to\ compare\ with$", lambda m: f"aucune version antérieure du dossier à comparer"),
             (r"^the\ statement's\ document\ is\ not\ on\ file$", lambda m: f"le document de l’énoncé n’est pas archivé"),
             (r"^statement\ (.*?):\ the\ document\ is\ not\ on\ file$", lambda m: f"énoncé {m.group(1)}\u00a0: le document n’est pas archivé"),
             (r"^case\ unit\ '(.*?)'\ has\ no\ currency\ and\ scale$", lambda m: f"l’unité du dossier «\u00a0{m.group(1)}\u00a0» n’a ni devise ni échelle"),
             (r"^fund\ (.*?):\ the\ chosen\ cell\ is\ not\ a\ number$", lambda m: f"fonds {m.group(1)}\u00a0: la cellule choisie n’est pas un nombre"),
             (r"^fund\ (.*?):\ the\ fee\ is\ not\ a\ decimal\ number$", lambda m: f"fonds {m.group(1)}\u00a0: les frais ne sont pas un nombre décimal"),
             (r"^(.*?):\ a\ source\ release\ needs\ its\ reference$", lambda m: f"{m.group(1)}\u00a0: une libération sourcée exige sa référence"),
             (r"^(.*?)\ dated\ events\ exceed\ (.*?);\ nothing\ was\ run$", lambda m: f"{m.group(1)} événements datés dépassent {m.group(2)}\u00a0; rien n’a été exécuté"),
             (r"^fund\ (.*?):\ (.*?)\ differs\ from\ (.*?)\ in\ the\ quotation$", lambda m: f"fonds {m.group(1)}\u00a0: {m.group(2)} diffère de {m.group(3)} dans la citation"),
             (r"^(.*?)\ is\ not\ a\ company\ link\ of\ this\ project$", lambda m: f"{m.group(1)} n’est pas un lien d’entreprise de ce projet"),
             (r"^bound\ case\ (.*?)\ does\ not\ match\ its\ address$", lambda m: f"le dossier lié {m.group(1)} ne correspond pas à son adresse"),
             (r"^a\ calendar\ needs\ at\ least\ one\ account$", lambda m: f"un calendrier exige au moins un compte"),
             (r"^(.*?):\ choose\ 1–(.*?)\ of\ its\ (.*?)\ recorded\ readings$", lambda m: f"{m.group(1)}\u00a0: choisissez de 1 à {m.group(2)} de ses {m.group(3)} lectures enregistrées"),
             (r"^(.*?):\ the\ cited\ association\ (.*?)\ v(.*?)\ is\ missing$", lambda m: f"{m.group(1)}\u00a0: l’association citée {m.group(2)} v{m.group(3)} est absente"),
             (r"^the\ mapping\ does\ not\ match\ its\ digest$", lambda m: f"la correspondance ne correspond pas à son empreinte"),
             (r"^unsafe\ member\ path\ (.*?);\ nothing\ was\ read$", lambda m: f"chemin de membre non sûr {m.group(1)}\u00a0; rien n’a été lu"),
             (r"^(.*?):\ undeclared\ or\ unsupported\ component$", lambda m: f"{m.group(1)}\u00a0: composante non déclarée ou non prise en charge"),
             (r"^unknown\ proposal\ fields\ are\ refused:\ (.*?)$", lambda m: f"les champs de proposition inconnus sont refusés\u00a0: {m.group(1)}"),
             (r"^carried\ inputs\ contain\ an\ unknown\ key$", lambda m: f"les données reportées contiennent une clé inconnue"),
             (r"^sensitivity\ grid\ limited\ to\ 400\ cells$", lambda m: f"la grille de sensibilité est limitée à 400 cellules"),
             (r"^export\ the\ latest\ version\ of\ the\ plan$", lambda m: f"exportez la dernière version du plan"),
             (r"^column\ (.*?):\ choose\ a\ record\ and\ version$", lambda m: f"colonne {m.group(1)}\u00a0: choisissez un enregistrement et une version"),
             (r"^a\ holdings\ snapshot\ states\ its\ as_of$", lambda m: f"un relevé d’avoirs indique sa date (as_of)"),
             (r"^line\ (.*?):\ position\ type\ must\ be\ one\ of\ (.*?)$", lambda m: f"ligne {m.group(1)}\u00a0: le type de position doit être l’un des suivants\u00a0: {m.group(2)}"),
             (r"^(.*?):\ an\ obligation\ needs\ a\ declared\ use$", lambda m: f"{m.group(1)}\u00a0: une obligation exige un usage déclaré"),
             (r"^(.*?):\ choose\ a\ saved\ association\ version$", lambda m: f"{m.group(1)}\u00a0: choisissez une version d’association enregistrée"),
             (r"^at\ most\ (.*?)\ listed\ options\ \(2\^(.*?)\ =\ (.*?)\ sets\)$", lambda m: f"au plus {m.group(1)} options listées (2^{m.group(2)} = {m.group(3)} ensembles)"),
             (r"^gate\ text\ longer\ than\ 400\ characters$", lambda m: f"texte de conditions de plus de 400 caractères"),
             (r"^no\ pending\ confirmation\ with\ this\ id$", lambda m: f"aucune confirmation en attente avec cet identifiant"),
             (r"^(.*?):\ local\ absolute\ paths\ are\ refused:\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: les chemins locaux absolus sont refusés\u00a0: {m.group(2)}"),
             (r"^(.*?):\ give\ an\ exact\ decimal\ string,\ not\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: donnez une chaîne décimale exacte, pas {m.group(2)}"),
             (r"^safe\ workbook\ opening\ is\ unavailable$", lambda m: f"l’ouverture sûre des classeurs n’est pas disponible"),
             (r"^(.*?):\ spaces\ are\ not\ grouping\ in\ English$", lambda m: f"{m.group(1)}\u00a0: en anglais, les espaces ne séparent pas les milliers"),
             (r"^(.*?):\ (.*?)\ is\ not\ a\ date\ in\ YYYY\-MM\-DD\ form$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas une date au format AAAA-MM-JJ"),
             (r"^schedule\ variant\ (.*?):\ unknown\ account\ (.*?)$", lambda m: f"variante d’échéancier {m.group(1)}\u00a0: compte inconnu {m.group(2)}"),
             (r"^(.*?)\ lies\ inside\ the\ public\ repository\ (.*?)$", lambda m: f"{m.group(1)} se trouve dans le dépôt public {m.group(2)}"),
             (r"^the\ checkpoint\ is\ not\ in\ this\ store$", lambda m: f"ce point de contrôle n’est pas dans ce registre"),
             (r"^(.*?):\ a\ SOURCE\ item\ needs\ its\ reference$", lambda m: f"{m.group(1)}\u00a0: un élément SOURCE exige sa référence"),
             (r"^only\ a\ semantics/1\ plan\ is\ migrated$", lambda m: f"seul un plan semantics/1 est migré"),
             (r"^choose\ one\ or\ two\ inputs\ \(at\ most\ (.*?)\)$", lambda m: f"choisissez une ou deux données (au plus {m.group(1)})"),
             (r"^mixing\ AND\ and\ OR\ needs\ parentheses$", lambda m: f"mélanger AND et OR exige des parenthèses"),
             (r"^the\ domain\ (.*?)\.\.(.*?)\ has\ (.*?)\ values;\ at\ most\ (.*?)$", lambda m: f"le domaine {m.group(1)}..{m.group(2)} compte {m.group(3)} valeurs\u00a0; au plus {m.group(4)}"),
             (r"^account\ key\ missing\ or\ duplicated:\ (.*?)$", lambda m: f"clé de compte manquante ou en double\u00a0: {m.group(1)}"),
             (r"^(.*?):\ restriction_basis\ must\ be\ one\ of\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: restriction_basis doit être l’une des valeurs suivantes\u00a0: {m.group(2)}"),
             (r"^unknown\ member\ kind\ or\ missing\ id:\ (.*?)$", lambda m: f"nature de membre inconnue ou identifiant manquant\u00a0: {m.group(1)}"),
             (r"^(.*?)\ is\ not\ a\ saved\ sensitivity\ run\ of\ (.*?)$", lambda m: f"{m.group(1)} n’est pas une analyse de sensibilité enregistrée de {m.group(2)}"),
             (r"^unknown\ calculation\ contract\ marker$", lambda m: f"marqueur de contrat de calcul inconnu"),
             (r"^(.*?):\ pinned\ thesis\ version\ unavailable$", lambda m: f"{m.group(1)}\u00a0: la version épinglée de la question n’est pas disponible"),
             (r"^set\ (.*?):\ (.*?)\ is\ not\ a\ declared\ value\ list$", lambda m: f"set {m.group(1)}\u00a0: {m.group(2)} n’est pas une liste de valeurs déclarée"),
             (r"^(.*?):\ fractions\ must\ be\ between\ 0\ and\ 1$", lambda m: f"{m.group(1)}\u00a0: les fractions doivent être comprises entre 0 et 1"),
             (r"^(.*?):\ receipt\ needs\ a\ declared\ account$", lambda m: f"{m.group(1)}\u00a0: une rentrée exige un compte déclaré"),
             (r"^no\ association\ can\ be\ drafted:\ (.*?)\ —\ (.*?)$", lambda m: f"aucune association ne peut être rédigée\u00a0: {m.group(1)} — {m.group(2)}"),
             (r"^not\ a\ dated\ record\ of\ this\ project$", lambda m: f"ce n’est pas un enregistrement daté de ce projet"),
             (r"^no\ 'Fund\ Holdings\ as\ of'\ date\ line$", lambda m: f"aucune ligne de date «\u00a0Fund Holdings as of\u00a0»"),
             (r"^(.*?):\ the\ fee\ exceeds\ the\ gross\ amount$", lambda m: f"{m.group(1)}\u00a0: les frais dépassent le montant brut"),
             (r"^(.*?)\.(.*?):\ basis\ must\ be\ SOURCE\ or\ ASSUMED$", lambda m: f"{m.group(1)}.{m.group(2)}\u00a0: la base doit être SOURCE ou ASSUMED"),
             (r"^fund\ (.*?):\ the\ document\ is\ not\ on\ file$", lambda m: f"fonds {m.group(1)}\u00a0: le document n’est pas archivé"),
             (r"^unknown\ operation\ (.*?);\ choose\ one\ of\ (.*?)$", lambda m: f"opération inconnue {m.group(1)}\u00a0; choisissez l’une des suivantes\u00a0: {m.group(2)}"),
             (r"^distributions\ must\ not\ be\ negative$", lambda m: f"les distributions ne doivent pas être négatives"),
             (r"^(.*?):\ a\ (.*?)\ lever\ may\ change\ only\ (.*?)\ \(not\ (.*?)\)$", lambda m: f"{m.group(1)}\u00a0: un levier {m.group(2)} ne peut modifier que {m.group(3)} (pas {m.group(4)})"),
             (r"^no\ counterexample\ for\ this\ thesis$", lambda m: f"aucun contre-exemple pour cette question"),
             (r"^condition\ (.*?):\ basis\ must\ be\ one\ of\ (.*?)$", lambda m: f"condition {m.group(1)}\u00a0: la base doit être l’une des suivantes\u00a0: {m.group(2)}"),
             (r"^branch\ cap\ must\ be\ between\ 1\ and\ (.*?)$", lambda m: f"le plafond de branches doit être compris entre 1 et {m.group(1)}"),
             (r"^(.*?):\ state\ the\ allowed\ uses\ \(a\ list\)$", lambda m: f"{m.group(1)}\u00a0: indiquez les usages permis (une liste)"),
             (r"^(.*?):\ kind\ must\ be\ receipt\ or\ payment$", lambda m: f"{m.group(1)}\u00a0: la nature doit être receipt ou payment"),
             (r"^the\ model\ does\ not\ accept\ (.*?)\ here:\ (.*?)$", lambda m: f"le modèle n’accepte pas {m.group(1)} ici\u00a0: {m.group(2)}"),
             (r"^carried\ inputs\ are\ not\ valid\ JSON$", lambda m: f"les données reportées ne sont pas un JSON valide"),
             (r"^opening_reserved:\ unknown\ account$", lambda m: f"opening_reserved\u00a0: compte inconnu"),
             (r"^transfers\.amount\ must\ be\ positive$", lambda m: f"transfers.amount doit être positif"),
             (r"^(.*?):\ unexpected\ relationship\ target\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: cible de relation inattendue {m.group(2)}"),
             (r"^at\ most\ (.*?)\ tasks;\ nothing\ was\ added$", lambda m: f"au plus {m.group(1)} tâches\u00a0; rien n’a été ajouté"),
             (r"^(.*?):\ kind\ and\ status\ must\ be\ stated$", lambda m: f"{m.group(1)}\u00a0: la nature et le statut doivent être indiqués"),
             (r"^(.*?):\ a\ payment\ needs\ a\ declared\ use$", lambda m: f"{m.group(1)}\u00a0: un paiement exige un usage déclaré"),
             (r"^(.*?):\ state\ how\ many\ times\ it\ recurs$", lambda m: f"{m.group(1)}\u00a0: indiquez combien de fois il se répète"),
             (r"^(.*?):\ price\ per\ share\ cannot\ be\ zero$", lambda m: f"{m.group(1)}\u00a0: le prix par action ne peut pas être nul"),
             (r"^redemption_basis\ must\ be\ one\ of\ (.*?)$", lambda m: f"redemption_basis doit être l’une des valeurs suivantes\u00a0: {m.group(1)}"),
             (r"^at\ most\ (.*?)\ alternatives\ in\ one\ run$", lambda m: f"au plus {m.group(1)} options par exécution"),
             (r"^pool\ key\ missing\ or\ duplicated:\ (.*?)$", lambda m: f"clé de groupe manquante ou en double\u00a0: {m.group(1)}"),
             (r"^(.*?):\ interest\ basis\ must\ be\ one\ of\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: la base d’intérêts doit être l’une des suivantes\u00a0: {m.group(2)}"),
             (r"^CHRONOLOGY_ORDER:\ (.*?):\ (.*?)\ (.*?)\ is\ after\ (.*?)\ (.*?)$", lambda m: f"CHRONOLOGY_ORDER\u00a0: {m.group(1)}\u00a0: {m.group(2)} {m.group(3)} est postérieur à {m.group(4)} {m.group(5)}"),
             (r"^event\ id\ missing\ or\ duplicated:\ (.*?)$", lambda m: f"identifiant d’événement manquant ou en double\u00a0: {m.group(1)}"),
             (r"^(.*?)\ \(occurrence\ (.*?)\)\ not\ in\ text\ view\ (.*?)$", lambda m: f"{m.group(1)} (occurrence {m.group(2)}) absent de la vue texte {m.group(3)}"),
             (r"^(.*?):\ between\ 1\ and\ (.*?)\ distinct\ values$", lambda m: f"{m.group(1)}\u00a0: entre 1 et {m.group(2)} valeurs distinctes"),
             (r"^unsupported\ source\ index\ schema\ (.*?)$", lambda m: f"format d’index de sources non pris en charge {m.group(1)}"),
             (r"^(.*?)\ is\ not\ a\ term\ of\ a\ (.*?)\ alternative$", lambda m: f"{m.group(1)} n’est pas une modalité d’une option {m.group(2)}"),
             (r"^a\ template\ must\ be\ a\ JSON\ object$", lambda m: f"un modèle doit être un objet JSON"),
             (r"^(.*?)\ outside\ the\ accretion\ table\ (.*?)\.\.(.*?)$", lambda m: f"{m.group(1)} est hors du tableau d’accroissement {m.group(2)}..{m.group(3)}"),
             (r"^item\ id\ missing\ or\ duplicated:\ (.*?)$", lambda m: f"identifiant d’élément manquant ou en double\u00a0: {m.group(1)}"),
             (r"^no\ such\ thesis\ for\ this\ company$", lambda m: f"aucune question enregistrée de ce nom pour cette société"),
             (r"^a\ holdings\ snapshot\ states\ its\ (.*?)$", lambda m: f"un relevé d’avoirs indique son champ {m.group(1)}"),
             (r"^choose\ how\ to\ read\ the\ document$", lambda m: f"choisissez comment lire le document"),
             (r"^test\ interruption\ after\ (.*?)\ copies$", lambda m: f"interruption de test après {m.group(1)} copies"),
             (r"^(.*?):\ facility\ kind\ must\ be\ one\ of\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: la nature de la facilité doit être l’une des suivantes\u00a0: {m.group(2)}"),
             (r"^conversion\ price\ cannot\ be\ zero$", lambda m: f"le prix de conversion ne peut pas être nul"),
             (r"^(.*?):\ (.*?)\ is\ sourced\ but\ has\ no\ amount$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} est sourcé mais n’a pas de montant"),
             (r"^(.*?):\ (.*?)\ is\ not\ a\ non\-negative\ amount$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas un montant positif ou nul"),
             (r"^(.*?):\ a\ transfer\ changed\ total\ cash$", lambda m: f"{m.group(1)}\u00a0: un virement a modifié la trésorerie totale"),
             (r"^select\ at\ least\ one\ observation$", lambda m: f"sélectionnez au moins une observation"),
             (r"^lever\ kind\ (.*?)\ is\ not\ supported\ \((.*?)\)$", lambda m: f"la nature de levier {m.group(1)} n’est pas prise en charge ({m.group(2)})"),
             (r"^a\ lever\ needs\ an\ id\ and\ a\ label$", lambda m: f"un levier exige un identifiant et un libellé"),
             (r"^max_seconds\ must\ be\ in\ \(0,\ 120\]$", lambda m: f"max_seconds doit être dans (0, 120]"),
             (r"^(.*?):\ DTDs\ and\ entities\ are\ refused$", lambda m: f"{m.group(1)}\u00a0: les DTD et les entités sont refusées"),
             (r"^no\ calendar\ item\ is\ mapped\ to:\ (.*?)$", lambda m: f"aucun élément du calendrier n’est associé à\u00a0: {m.group(1)}"),
             (r"^more\ than\ (.*?)\ parts\ in\ the\ package$", lambda m: f"plus de {m.group(1)} parties dans le paquet"),
             (r"^(.*?):\ convertible\ without\ maturity$", lambda m: f"{m.group(1)}\u00a0: convertible sans échéance"),
             (r"^(.*?):\ give\ English\ and\ French\ text$", lambda m: f"{m.group(1)}\u00a0: donnez le texte anglais et le texte français"),
             (r"^(.*?):\ share\ policy\ must\ be\ one\ of\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: la politique d’actions doit être l’une des suivantes\u00a0: {m.group(2)}"),
             (r"^(.*?):\ names\ no\ declared\ instrument$", lambda m: f"{m.group(1)}\u00a0: ne nomme aucun instrument déclaré"),
             (r"^(.*?):\ window\ earliest\ after\ latest$", lambda m: f"{m.group(1)}\u00a0: le début de la fenêtre est après sa fin"),
             (r"^(.*?):\ give\ an\ exact\ decimal\ string$", lambda m: f"{m.group(1)}\u00a0: donnez une chaîne décimale exacte"),
             (r"^not\ an\ observation\ reference:\ (.*?)$", lambda m: f"ce n’est pas une référence d’observation\u00a0: {m.group(1)}"),
             (r"^distributions:\ unknown\ period\ (.*?)$", lambda m: f"distributions\u00a0: période inconnue {m.group(1)}"),
             (r"^no\ such\ export\ in\ this\ project$", lambda m: f"aucun export de ce nom dans ce projet"),
             (r"^alternative\ refers\ to\ no\ item\ (.*?)$", lambda m: f"l’option ne renvoie à aucun élément {m.group(1)}"),
             (r"^at\ most\ (.*?)\ alternatives\ per\ task$", lambda m: f"au plus {m.group(1)} options par tâche"),
             (r"^at\ most\ (.*?)\ changes\ in\ one\ batch$", lambda m: f"au plus {m.group(1)} modifications par lot"),
             (r"^(.*?):\ schedule\ period\ not\ in\ case$", lambda m: f"{m.group(1)}\u00a0: la période de l’échéancier n’est pas dans le dossier"),
             (r"^(.*?)\ is\ not\ a\ content\ review\ item$", lambda m: f"{m.group(1)} n’est pas un élément de revue des textes"),
             (r"^the\ fund's\ ticker\ is\ required$", lambda m: f"le symbole du fonds est requis"),
             (r"^position\ type\ must\ be\ one\ of\ (.*?)$", lambda m: f"le type de position doit être l’un des suivants\u00a0: {m.group(1)}"),
             (r"^(.*?):\ action\ kind\ must\ be\ one\ of\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: la nature de l’action doit être l’une des suivantes\u00a0: {m.group(2)}"),
             (r"^(.*?)\ unknown\ conditions;\ at\ most\ (.*?)$", lambda m: f"{m.group(1)} conditions inconnues\u00a0; au plus {m.group(2)}"),
             (r"^at\ most\ (.*?)\ events\ and\ (.*?)\ accounts$", lambda m: f"au plus {m.group(1)} événements et {m.group(2)} comptes"),
             (r"^(.*?):\ not\ a\ verified\ catalog\ fund$", lambda m: f"{m.group(1)}\u00a0: ce n’est pas un fonds vérifié du catalogue"),
             (r"^(.*?):\ unknown\ confirmation\ method$", lambda m: f"{m.group(1)}\u00a0: méthode de confirmation inconnue"),
             (r"^(.*?):\ text\ of\ at\ most\ (.*?)\ characters$", lambda m: f"{m.group(1)}\u00a0: texte d’au plus {m.group(2)} caractères"),
             (r"^unknown\ research\ record\ kind\ (.*?)$", lambda m: f"nature d’enregistrement de recherche inconnue {m.group(1)}"),
             (r"^(.*?)\ is\ not\ a\ correction\ proposal$", lambda m: f"{m.group(1)} n’est pas une proposition de correction"),
             (r"^cell\ (.*?)\ has\ no\ evaluated\ result$", lambda m: f"la cellule {m.group(1)} n’a pas de résultat évalué"),
             (r"^unsupported\ change\ operation\ (.*?)$", lambda m: f"opération de modification non prise en charge {m.group(1)}"),
             (r"^(.*?):\ forbidden\ relationship\ type$", lambda m: f"{m.group(1)}\u00a0: type de relation interdit"),
             (r"^not\ an\ export\ of\ this\ project$", lambda m: f"ce n’est pas un export de ce projet"),
             (r"^(.*?):\ not\ an\ open\ question\ of\ (.*?)\ v(.*?)$", lambda m: f"{m.group(1)}\u00a0: ce n’est pas une question ouverte de {m.group(2)} v{m.group(3)}"),
             (r"^weight\ basis\ must\ be\ one\ of\ (.*?)$", lambda m: f"la base de pondération doit être l’une des suivantes\u00a0: {m.group(1)}"),
             (r"^coupon_basis\ must\ be\ one\ of\ (.*?)$", lambda m: f"coupon_basis doit être l’une des valeurs suivantes\u00a0: {m.group(1)}"),
             (r"^fees\ exceed\ the\ gross\ amount$", lambda m: f"les frais dépassent le montant brut"),
             (r"^(.*?):\ names\ no\ declared\ facility$", lambda m: f"{m.group(1)}\u00a0: ne nomme aucune facilité déclarée"),
             (r"^(.*?):\ fee\ timing\ must\ be\ one\ of\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: le moment des frais doit être l’un des suivants\u00a0: {m.group(2)}"),
             (r"^(.*?):\ id\ missing\ or\ duplicated:\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: identifiant manquant ou en double\u00a0: {m.group(2)}"),
             (r"^(.*?)\ needs\ at\ least\ one\ argument$", lambda m: f"{m.group(1)} exige au moins un argument"),
             (r"^unexpected\ manifest\ fields:\ (.*?)$", lambda m: f"champs de manifeste inattendus\u00a0: {m.group(1)}"),
             (r"^(.*?)\ (.*?)\ is\ already\ in\ this\ project$", lambda m: f"{m.group(1)} {m.group(2)} est déjà dans ce projet"),
             (r"^share_price\ must\ be\ positive$", lambda m: f"share_price doit être positif"),
             (r"^not\ a\ sensitivity\ variable:\ (.*?)$", lambda m: f"ce n’est pas une variable de sensibilité\u00a0: {m.group(1)}"),
             (r"^at\ most\ (.*?)\ declared\ conditions$", lambda m: f"au plus {m.group(1)} conditions déclarées"),
             (r"^release_assumptions\.(.*?)\.(.*?):\ give\ (.*?)$", lambda m: f"release_assumptions.{m.group(1)}.{m.group(2)}\u00a0: donnez {{met: true|false, date?}}"),
             (r"^(.*?):\ the\ editable\ cell\ is\ empty$", lambda m: f"{m.group(1)}\u00a0: la cellule modifiable est vide"),
             (r"^not\ a\ dated\-evidence\ record$", lambda m: f"ce n’est pas un enregistrement de preuve datée"),
             (r"^fund\ (.*?):\ split:\ unknown\ value$", lambda m: f"fonds {m.group(1)}\u00a0: fractionnement\u00a0: valeur inconnue"),
             (r"^not\ a\ financing\ alternative$", lambda m: f"ce n’est pas une option de financement"),
             (r"^(.*?):\ at\ most\ (.*?)\ values\ per\ input$", lambda m: f"{m.group(1)}\u00a0: au plus {m.group(2)} valeurs par donnée"),
             (r"^missing\ closing\ parenthesis$", lambda m: f"parenthèse fermante manquante"),
             (r"^named\ gate\ (.*?)\ is\ not\ declared$", lambda m: f"la condition nommée {m.group(1)} n’est pas déclarée"),
             (r"^additional\ cash\ is\ positive$", lambda m: f"la trésorerie supplémentaire est positive"),
             (r"^the\ document\ is\ not\ on\ file$", lambda m: f"le document n’est pas archivé"),
             (r"^uncompressed\ size\ too\ large$", lambda m: f"taille décompressée trop grande"),
             (r"^this\ operation\ is\ refused:\ (.*?)$", lambda m: f"cette opération est refusée\u00a0: {m.group(1)}"),
             (r"^(.*?):\ unknown\ period\ or\ account$", lambda m: f"{m.group(1)}\u00a0: période ou compte inconnu"),
             (r"^set\ (.*?):\ field\ must\ be\ one\ of\ (.*?)$", lambda m: f"set {m.group(1)}\u00a0: le champ doit être l’un des suivants\u00a0: {m.group(2)}"),
             (r"^max_evaluations\ must\ be\ 1\.\.(.*?)$", lambda m: f"max_evaluations doit être compris entre 1 et {m.group(1)}"),
             (r"^(.*?):\ reading\ numbers\ expected$", lambda m: f"{m.group(1)}\u00a0: numéros de lecture attendus"),
             (r"^no\ thesis\ for\ this\ company$", lambda m: f"aucune question enregistrée pour cette société"),
             (r"^fund\ (.*?):\ choose\ a\ value\ cell$", lambda m: f"fonds {m.group(1)}\u00a0: choisissez une cellule de valeur"),
             (r"^(.*?):\ (.*?)\ is\ not\ a\ decimal\ weight$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas une pondération décimale"),
             (r"^at\ most\ (.*?)\ (.*?);\ nothing\ was\ run$", lambda m: f"au plus {m.group(1)} {m.group(2)}\u00a0; rien n’a été exécuté"),
             (r"^incomplete\ gate\ expression$", lambda m: f"expression de conditions incomplète"),
             (r"^(.*?)\ distinct\ values;\ at\ most\ (.*?)$", lambda m: f"{m.group(1)} valeurs distinctes\u00a0; au plus {m.group(2)}"),
             (r"^not\ a\ dated\ account\ ledger$", lambda m: f"ce n’est pas un registre de comptes daté"),
             (r"^(.*?)\ is\ not\ a\ workbook\ mapping$", lambda m: f"{m.group(1)} n’est pas une correspondance de classeur"),
             (r"^cutoff\ must\ be\ an\ ISO\ date$", lambda m: f"la date limite doit être une date ISO"),
             (r"^(.*?)\ is\ not\ a\ funding\ plan\ of\ (.*?)$", lambda m: f"{m.group(1)} n’est pas un plan de financement de {m.group(2)}"),
             (r"^(.*?)\ v(.*?):\ stored\ digest\ mismatch$", lambda m: f"{m.group(1)} v{m.group(2)}\u00a0: l’empreinte enregistrée ne concorde pas"),
             (r"^not\ a\ thesis\ specification$", lambda m: f"ce n’est pas une spécification de question"),
             (r"^at\ most\ (.*?)\ linked\ questions$", lambda m: f"au plus {m.group(1)} questions liées"),
             (r"^(.*?)\ v(.*?):\ no\ recorded\ reading\ (.*?):(.*?)$", lambda m: f"{m.group(1)} v{m.group(2)}\u00a0: aucune lecture enregistrée {m.group(3)}:{m.group(4)}"),
             (r"^no\ item\ (.*?)\ in\ this\ calendar$", lambda m: f"aucun élément {m.group(1)} dans ce calendrier"),
             (r"^not\ a\ content\ review\ item(.*?)$", lambda m: f"ce n’est pas un élément de revue des textes{m.group(1)}"),
             (r"^workbook\ name\ not\ allowed$", lambda m: f"nom de classeur non permis"),
             (r"^no\ holdings\ snapshot\ for\ (.*?)$", lambda m: f"aucun relevé d’avoirs pour {m.group(1)}"),
             (r"^directory\ (.*?)\ does\ not\ exist$", lambda m: f"le dossier {m.group(1)} n’existe pas"),
             (r"^condition\ must\ be\ >=\ or\ >$", lambda m: f"la condition doit être >= ou >"),
             (r"^unsupported\ gate\ element\ (.*?)$", lambda m: f"élément de condition non pris en charge {m.group(1)}"),
             (r"^(.*?)\ has\ (.*?)\ arguments;\ at\ most\ (.*?)$", lambda m: f"{m.group(1)} a {m.group(2)} arguments\u00a0; au plus {m.group(3)}"),
             (r"^at\ most\ (.*?)\ unknown\ releases$", lambda m: f"au plus {m.group(1)} libérations inconnues"),
             (r"^no\ readable\ MANIFEST\.json$", lambda m: f"aucun MANIFEST.json lisible"),
             (r"^anchor\ (.*?)\ not\ in\ text\ view\ (.*?)$", lambda m: f"ancre {m.group(1)} absente de la vue texte {m.group(2)}"),
             (r"^(.*?)\.(.*?)\ must\ be\ between\ 0\ and\ 1$", lambda m: f"{m.group(1)}.{m.group(2)} doit être compris entre 0 et 1"),
             (r"^(.*?)\ is\ not\ a\ document\ sha256$", lambda m: f"{m.group(1)} n’est pas un sha256 de document"),
             (r"^no\ intact\ stress\ request\ (.*?)$", lambda m: f"aucune demande de test de résistance intacte {m.group(1)}"),
             (r"^unsupported\ rules\ schema\ (.*?)$", lambda m: f"format de règles non pris en charge {m.group(1)}"),
             (r"^at\ most\ (.*?)\ notes\ per\ board$", lambda m: f"au plus {m.group(1)} notes par tableau"),
             (r"^this\ bridge\ is\ refused:\ (.*?)$", lambda m: f"ce pont est refusé\u00a0: {m.group(1)}"),
             (r"^versions\ must\ be\ numbers$", lambda m: f"les versions doivent être des nombres"),
             (r"^not\ a\ return\ observation$", lambda m: f"ce n’est pas une observation de rendement"),
             (r"^(.*?):\ timing\ must\ be\ one\ of\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: le moment doit être l’un des suivants\u00a0: {m.group(2)}"),
             (r"^unknown\ fixture\ variant\ (.*?)$", lambda m: f"variante de jeu de données fictif inconnue\u00a0: {m.group(1)}"),
             (r"^(.*?):\ origin\ must\ be\ one\ of\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: l’origine doit être l’une des suivantes\u00a0: {m.group(2)}"),
             (r"^a\ fund\ is\ selected\ twice$", lambda m: f"un fonds est sélectionné deux fois"),
             (r"^(.*?):\ unknown\ question\ kind\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: nature de question inconnue {m.group(2)}"),
             (r"^(.*?)\ (.*?)\ is\ not\ in\ this\ project$", lambda m: f"{m.group(1)} {m.group(2)} n’est pas dans ce projet"),
             (r"^record\ body\ above\ (.*?)\ bytes$", lambda m: f"contenu d’enregistrement de plus de {m.group(1)} octets"),
             (r"^give\ the\ scenario\ a\ name$", lambda m: f"donnez un nom au scénario"),
             (r"^a\ source\ URL\ is\ required$", lambda m: f"une URL de source est requise"),
             (r"^at\ most\ (.*?)\ recovery\ levers$", lambda m: f"au plus {m.group(1)} leviers de redressement"),
             (r"^unknown\ rows\ selected:\ (.*?)$", lambda m: f"lignes inconnues sélectionnées\u00a0: {m.group(1)}"),
             (r"^not\ a\ holdings\ snapshot$", lambda m: f"ce n’est pas un relevé d’avoirs"),
             (r"^unknown\ evidence\ folder$", lambda m: f"dossier de preuves inconnu"),
             (r"^at\ most\ (.*?)\ listed\ options$", lambda m: f"au plus {m.group(1)} options listées"),
             (r"^no\ payment\ (.*?)\ in\ this\ run$", lambda m: f"aucun paiement {m.group(1)} dans cette exécution"),
             (r"^unknown\ operation\ kind\ (.*?)$", lambda m: f"nature d’opération inconnue {m.group(1)}"),
             (r"^unknown\ assumption\(s\):\ (.*?)$", lambda m: f"hypothèse(s) inconnue(s)\u00a0: {m.group(1)}"),
             (r"^forbidden\ content\ type\ (.*?)$", lambda m: f"type de contenu interdit {m.group(1)}"),
             (r"^(.*?)\ is\ not\ an\ OOXML\ number$", lambda m: f"{m.group(1)} n’est pas un nombre OOXML"),
             (r"^not\ a\ payment\ calendar$", lambda m: f"ce n’est pas un calendrier de paiements"),
             (r"^(.*?)\ cannot\ be\ edited\ here$", lambda m: f"{m.group(1)} ne peut pas être modifié ici"),
             (r"^fund\ (.*?):\ (.*?):\ unknown\ value$", lambda m: f"fonds {m.group(1)}\u00a0: {m.group(2)}\u00a0: valeur inconnue"),
             (r"^(.*?):\ (.*?)\ is\ not\ a\ percentage$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas un pourcentage"),
             (r"^not\ a\ workbook\ mapping$", lambda m: f"ce n’est pas une correspondance de classeur"),
             (r"^unsafe\ path\ in\ package$", lambda m: f"chemin non sûr dans le dossier"),
             (r"^duplicate\ member\ names$", lambda m: f"noms de membres en double"),
             (r"^(.*?):\ no\ holder\ put\ exists$", lambda m: f"{m.group(1)}\u00a0: aucune option de vente du porteur n’existe"),
             (r"^duplicate\ member\ paths$", lambda m: f"chemins de membres en double"),
             (r"^the\ evaluation\ cap\ is\ (.*?)$", lambda m: f"le plafond d’évaluations est {m.group(1)}"),
             (r"^at\ most\ (.*?)\ input\ groups$", lambda m: f"au plus {m.group(1)} groupes de données"),
             (r"^year\ (.*?)\ is\ in\ no\ period$", lambda m: f"l’année {m.group(1)} n’appartient à aucune période"),
             (r"^give\ 1\ to\ (.*?)\ statements$", lambda m: f"donnez de 1 à {m.group(1)} énoncés"),
             (r"^copy\ name\ not\ allowed$", lambda m: f"nom de copie non permis"),
             (r"^compare\ one\ to\ (.*?)\ plans$", lambda m: f"comparez de un à {m.group(1)} plans"),
             (r"^unsupported\ template\ (.*?)$", lambda m: f"modèle non pris en charge {m.group(1)}"),
             (r"^no\ intact\ notebook\ (.*?)\ v(.*?)$", lambda m: f"aucun carnet intact {m.group(1)} v{m.group(2)}"),
             (r"^choose\ a\ document\ pin$", lambda m: f"choisissez un document épinglé"),
             (r"^not\ a\ terminal\ state\ (.*?)$", lambda m: f"ce n’est pas un état final\u00a0: {m.group(1)}"),
             (r"^manifest\ unreadable:\ (.*?)$", lambda m: f"manifeste illisible\u00a0: {m.group(1)}"),
             (r"^scale\ must\ be\ one\ of\ (.*?)$", lambda m: f"l’échelle doit être l’une des suivantes\u00a0: {m.group(1)}"),
             (r"^(.*?)\ must\ not\ be\ negative$", lambda m: f"{m.group(1)} ne doit pas être négatif"),
             (r"^test\ interruption\ at\ (.*?)$", lambda m: f"interruption de test à {m.group(1)}"),
             (r"^statement\ (.*?):\ (.*?)\ is\ not\ (.*?)$", lambda m: f"énoncé {m.group(1)}\u00a0: {m.group(2)} n’est pas {m.group(3)}"),
             (r"^kind\ must\ be\ one\ of\ (.*?)$", lambda m: f"la nature doit être l’une des suivantes\u00a0: {m.group(1)}"),
             (r"^at\ most\ (.*?)\ named\ gates$", lambda m: f"au plus {m.group(1)} conditions nommées"),
             (r"^(.*?):\ not\ an\ ISO\ date\ \((.*?)\)$", lambda m: f"{m.group(1)}\u00a0: ce n’est pas une date ISO ({m.group(2)})"),
             (r"^(.*?):\ not\ a\ TSX/CAD\ line$", lambda m: f"{m.group(1)}\u00a0: ce n’est pas une ligne TSX/CAD"),
             (r"^(.*?):\ unexpected\ fields\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: champs inattendus {m.group(2)}"),
             (r"^(.*?)\ is\ now\ at\ revision\ (.*?)$", lambda m: f"{m.group(1)} est maintenant à la révision {m.group(2)}"),
             (r"^solve\ range\ is\ empty$", lambda m: f"l’intervalle de résolution est vide"),
             (r"^not\ an\ \.xlsx\ package$", lambda m: f"ce n’est pas un paquet .xlsx"),
             (r"^bad\ catalog\ pointer$", lambda m: f"pointeur de catalogue non valide"),
             (r"^(.*?):\ (.*?)\ is\ not\ an\ amount$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas un montant"),
             (r"^(.*?):\ (.*?)\ is\ not\ a\ mapping$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas une table de correspondance"),
             (r"^unsafe\ member\ path\ (.*?)$", lambda m: f"chemin de membre non sûr {m.group(1)}"),
             (r"^sheet\ part\ (.*?)\ missing$", lambda m: f"la partie de feuille {m.group(1)} manque"),
             (r"^(.*?)\ is\ not\ in\ the\ plan$", lambda m: f"{m.group(1)} n’est pas dans le plan"),
             (r"^(.*?):\ (.*?)\ is\ not\ a\ number$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas un nombre"),
             (r"^no\ internal\ record$", lambda m: f"aucun enregistrement interne"),
             (r"^not\ a\ funding\ plan$", lambda m: f"ce n’est pas un plan de financement"),
             (r"^not\ a\ dated\ ledger$", lambda m: f"ce n’est pas un registre daté"),
             (r"^select\ 1\ to\ (.*?)\ funds$", lambda m: f"sélectionnez de 1 à {m.group(1)} fonds"),
             (r"^unknown\ component\ (.*?)$", lambda m: f"composante inconnue {m.group(1)}"),
             (r"^unknown\ issue\(s\):\ (.*?)$", lambda m: f"émission(s) inconnue(s)\u00a0: {m.group(1)}"),
             (r"^unknown\ scale\ rule$", lambda m: f"règle d’échelle inconnue"),
             (r"^(.*?):\ no\ changed\ input$", lambda m: f"{m.group(1)}\u00a0: aucune donnée modifiée"),
             (r"^nothing\ to\ save\ \((.*?)\)$", lambda m: f"rien à enregistrer ({m.group(1)})"),
             (r"^the\ note\ is\ empty$", lambda m: f"la note est vide"),
             (r"^a\ note\ targets\ a\ (.*?)$", lambda m: f"une note vise un des éléments suivants\u00a0: {m.group(1)}"),
             (r"^(.*?):\ not\ a\ number\ \((.*?)\)$", lambda m: f"{m.group(1)}\u00a0: ce n’est pas un nombre ({m.group(2)})"),
             (r"^(.*?)\ is\ not\ a\ project$", lambda m: f"{m.group(1)} n’est pas un projet"),
             (r"^(.*?):(.*?):\ unknown\ group\ (.*?)$", lambda m: f"{m.group(1)}:{m.group(2)}\u00a0: groupe inconnu {m.group(3)}"),
             (r"^(.*?):\ unknown\ period\ (.*?)$", lambda m: f"{m.group(1)}\u00a0: période inconnue {m.group(2)}"),
             (r"^limit\ must\ be\ 1\.\.(.*?)$", lambda m: f"la limite doit être comprise entre 1 et {m.group(1)}"),
             (r"^(.*?):\ (.*?)\ is\ not\ finite$", lambda m: f"{m.group(1)}\u00a0: {m.group(2)} n’est pas fini"),
             (r"^duplicate\ period$", lambda m: f"période en double"),
             (r"^no\ review\ packet$", lambda m: f"aucun dossier de revue"),
             (r"^(.*?)\ has\ versions\ 1–(.*?)$", lambda m: f"{m.group(1)} a les versions 1 à {m.group(2)}"),
             (r"^unknown\ fixture\ (.*?)$", lambda m: f"jeu de données fictif inconnu\u00a0: {m.group(1)}"),
             (r"^no\ tested\ point\ (.*?)$", lambda m: f"aucun point testé {m.group(1)}"),
             (r"^no\ MANIFEST\.json$", lambda m: f"aucun MANIFEST.json"),
             (r"^not\ valid\ JSON:\ (.*?)$", lambda m: f"JSON non valide\u00a0: {m.group(1)}"),
             (r"^bad\ case\ address$", lambda m: f"adresse de dossier non valide"),
             (r"^inputs\ missing:\ (.*?)$", lambda m: f"données manquantes\u00a0: {m.group(1)}"),
             (r"^more\ than\ (.*?)\ parts$", lambda m: f"plus de {m.group(1)} parties"),
             (r"^(.*?)\ is\ out\ of\ range$", lambda m: f"{m.group(1)} est hors limites"),
             (r"^unknown\ purpose\ (.*?)$", lambda m: f"objet inconnu {m.group(1)}"),
             (r"^(.*?)\ is\ not\ a\ board$", lambda m: f"{m.group(1)} n’est pas un tableau"),
             (r"^unknown\ action\ (.*?)$", lambda m: f"action inconnue {m.group(1)}"),
             (r"^not\ an\ output:\ (.*?)$", lambda m: f"ce n’est pas un résultat\u00a0: {m.group(1)}"),
             (r"^not\ a\ (.*?)\ workbook$", lambda m: f"ce n’est pas un classeur {m.group(1)}"),
             (r"^symlink\ member\ (.*?)$", lambda m: f"membre lien symbolique {m.group(1)}"),
             (r"^unknown\ status\ (.*?)$", lambda m: f"statut inconnu {m.group(1)}"),
             (r"^choose\ one\ of\ (.*?)$", lambda m: f"choisissez une des valeurs suivantes\u00a0: {m.group(1)}"),
             (r"^no\ such\ thesis$", lambda m: f"aucune question enregistrée de ce nom"),
             (r"^unknown\ export$", lambda m: f"export inconnu"),
             (r"^not\ a\ notebook$", lambda m: f"ce n’est pas un carnet"),
             (r"^unknown\ phase\ (.*?)$", lambda m: f"phase inconnue {m.group(1)}"),
             (r"^(.*?):\ not\ a\ number$", lambda m: f"{m.group(1)}\u00a0: ce n’est pas un nombre"),
             (r"^choose\ a\ kind$", lambda m: f"choisissez une nature"),
             (r"^not\ a\ context$", lambda m: f"ce n’est pas un contexte"),
             (r"^empty\ amount$", lambda m: f"montant vide"),
             (r"^no\ plan\ yet$", lambda m: f"aucun plan pour l’instant"),
             (r"^no\ thesis$", lambda m: f"aucune question enregistrée"),
             (r"^no\ brief$", lambda m: f"aucune fiche"),
             # R03-40 wb end
                          # R03-41 wa
             (r"^(.+): the /1 or /2 project package cannot declare a rate quoted from_per_to \(item currency per calendar currency, divided\), and versions of YUCLAW before R03-38 would multiply it; use the current project package \(/3\), which declares it so that they refuse it\. Nothing was exported$",
              lambda m: f"{m.group(1)}\u00a0: le dossier de projet /1 ou /2 ne peut pas déclarer un taux coté from_per_to (devise de l’élément par devise du calendrier, divisé), et les versions de YUCLAW antérieures à R03-38 le multiplieraient\u00a0; utilisez le dossier de projet actuel (/3), qui le déclare afin qu’elles le refusent. Rien n’a été exporté"),
             (r"^(.+) is not a build whose reading of saved records is established \(known: (.+)\); nothing was checked$",
              lambda m: f"{m.group(1)} n’est pas une version dont la lecture des enregistrements est établie (connues\u00a0: {m.group(2)})\u00a0; rien n’a été vérifié"),
             (r"^(.+) is not a readable YUCLAW workspace \((.+)\); nothing was checked$",
              lambda m: f"{m.group(1)} n’est pas un espace de travail YUCLAW lisible (aucun fichier desk/DESK.json)\u00a0; rien n’a été vérifié"),
             ]


# R03-40 wb: next actions (desk.next_action), per language; a language is absent where that language's message already says what to do.
ACTIONS = {
    # R03-48 wf
    "ALLOC_INPUT": {"en": "State the allocation rule and its basis (a source with its reference, or an assumption), then show the plan again.", "fr": "Indiquez la règle d’affectation et sa base (une source avec sa référence, ou une hypothèse), puis affichez de nouveau le plan."},
    "ALLOC_PRECISION": {"en": "Use amounts with a terminating decimal, or keep the plan's own answer.", "fr": "Utilisez des montants à décimale finie, ou gardez la réponse du plan."},
    "ALLOC_LIMIT": {"en": "State a larger step or a lower limit and search again.", "fr": "Indiquez un pas plus grand ou une limite plus basse, puis relancez la recherche."},
    "ALLOC_UNDATED": {"en": "Give the item a date in the plan, then show the allocation again.", "fr": "Donnez une date à l’élément dans le plan, puis affichez de nouveau l’affectation."},
    "ALLOC_SCOPE": {"en": "Read the plan's own answer: the pool trace covers pools, dated receipts, dated obligations and transfers only.", "fr": "Lisez la réponse du plan : la trace par réserve couvre seulement les réserves, encaissements datés, obligations datées et virements."},
    "ALLOC_INVARIANT": {"en": "Report this case; the plan's own answer is unchanged.", "fr": "Signalez ce cas ; la réponse du plan est inchangée."},
    "DEBT_TERMS_INPUT": {"en": "Correct the stated debt terms (instrument, event, dates, basis) and run the comparison again.", "fr": "Corrigez les modalités de dette indiquées (instrument, événement, dates, base) et relancez la comparaison."},
    "DEBT_TERMS_LIMIT": {"en": "State fewer instruments, links or events and run again.", "fr": "Indiquez moins d’instruments, de liens ou d’événements, puis relancez."},
    "DEBT_TERMS_INVARIANT": {"en": "Report this case; the plan's own answer is unchanged.", "fr": "Signalez ce cas ; la réponse du plan est inchangée."},
    "FTERMS_STALE_PLAN": {"en": "Open the latest revision of the plan, preview the terms again and save.", "fr": "Ouvrez la dernière version du plan, prévisualisez de nouveau les modalités, puis enregistrez."},
    "FTERMS_STALE_TARGET": {"en": "Open the saved terms of this plan, apply your change to them and preview again.", "fr": "Ouvrez les modalités enregistrées de ce plan, appliquez-y votre changement, puis prévisualisez de nouveau."},
    "FTERMS_STALE_PREVIEW": {"en": "Preview the terms again, then save.", "fr": "Prévisualisez de nouveau les modalités, puis enregistrez."},
    "FSTRESS_INPUT": {"en": "Name each item by its id, list its levels and run again.", "fr": "Nommez chaque élément par son identifiant, listez ses niveaux, puis relancez."},
    "FSTRESS_LIMIT": {"en": "Lower the number of simultaneous failures or list fewer levels, then run again.", "fr": "Réduisez le nombre de défaillances simultanées ou listez moins de niveaux, puis relancez."},
    "SEARCH_INPUT": {"en": "Name each item by its id, list its values separated by ';' and run again.", "fr": "Nommez chaque élément par son identifiant, listez ses valeurs séparées par « ; », puis relancez."},
    "SEARCH_LIMIT": {"en": "List fewer values (at most 4096 combinations) and run again.", "fr": "Listez moins de valeurs (au plus 4096 combinaisons), puis relancez."},
    "UNDATED_BOUND_INPUT": {"en": "Write each limit as a number, for example 15 or 15.5.", "fr": "Écrivez chaque limite sous forme de nombre, par exemple 15 ou 15,5."},
    "PAIR_STALE": {"en": "Open the latest revision of the plan and run the search again.", "fr": "Ouvrez la dernière version du plan et relancez la recherche."},
    "PAIR_SAME": {"en": "Choose two different receipts.", "fr": "Choisissez deux encaissements différents."},
    "PAIR_SOURCE": {"en": "Check the plan's linked sources first, then run the search again.", "fr": "Vérifiez d’abord les sources liées au plan, puis relancez la recherche."},
    "PAIR_RECEIPT": {"en": "Choose two dated, unrestricted assumed receipts of the plan's entity and unit.", "fr": "Choisissez deux encaissements supposés, datés, sans restriction, de l’entité et de l’unité du plan."},
    "PAIR_LIMIT": {"en": "Shorten the two lists to 64 pairs or fewer.", "fr": "Raccourcissez les deux listes à 64 paires ou moins."},
    "FUNDING_PLAN": {"en": "Choose a current plan of this project.", "fr": "Choisissez un plan actuel de ce projet."},
    "DEFERRED_OFFLINE": {"en": "Use a filing already in the local cache, or turn offline mode off to fetch it.", "fr": "Utilisez un dépôt déjà en cache local, ou désactivez le mode hors ligne pour le télécharger."},
    "ACCEPT_REQUIRES_OWNER": {"en": "Record the acceptance through the owner review pages (preview, then a separate confirmation).", "fr": "Enregistrez l’acceptation par les pages de revue du propriétaire (aperçu, puis confirmation distincte)."},
    "BINDING": {"en": "Correct the listed fields of the proposal and preview it again.", "fr": "Corrigez les champs indiqués de la proposition, puis prévisualisez-la de nouveau."},
    "BINDING_EXISTS": {"en": "Open the existing binding instead of adding another rule for the same document.", "fr": "Ouvrez la liaison existante au lieu d’ajouter une autre règle pour le même document."},
    "BINDING_PREVIEW_STALE": {"fr": "Ouvrez un nouvel aperçu (essai sans écriture), vérifiez-le, puis appliquez-le."},
    "EVIDENCE_PREVIEW_STALE": {"en": "Open a fresh preview of the change, check it, then confirm.", "fr": "Ouvrez un nouvel aperçu du changement, vérifiez-le, puis confirmez."},   # R03-49 wr
    "EVIDENCE_NOTHING_TO_CONFIRM": {"en": "Open the document’s preview to see whether a change is pending.", "fr": "Ouvrez l’aperçu du document pour voir si un changement est en attente."},   # R03-49 wr
    "CITECTX_ABSTAIN": {"en": "Choose another cell or source passage, or keep the citation without an association.", "fr": "Choisissez une autre cellule ou un autre passage source, ou gardez la citation sans association."},
    "CITECTX_CONFLICT": {"en": "Check the cited value and unit against the document, then cite the cell that states it.", "fr": "Vérifiez la valeur et l’unité citées dans le document, puis citez la cellule qui les indique."},
    "CONTEXT_INPUT": {"en": "Choose INSTANT or DURATION as the period kind and preview again.", "fr": "Choisissez INSTANT ou DURATION comme type de période, puis prévisualisez de nouveau."},
    "PROPOSAL_DOCUMENT": {"en": "Choose a document from this workspace's archive list.", "fr": "Choisissez un document de la liste d’archive de cet espace."},
    "PROPOSAL_SCHEMA": {"en": "Correct the proposal (only the listed fields, within their length limits) and check it again.", "fr": "Corrigez la proposition (seulement les champs prévus, dans leurs limites de longueur), puis vérifiez-la de nouveau."},
    "PROVIDER_NO_DOCUMENT": {"en": "Add a fictional practice document that fits this example (practice-init), or choose another example.", "fr": "Ajoutez un document fictif d’entraînement qui convient (practice-init), ou choisissez un autre exemple."},
    "SOURCE_CONTEXT_MISMATCH": {"en": "Draft the proposal again from the current question and its sources.", "fr": "Rédigez de nouveau la proposition à partir de la question actuelle et de ses sources."},
    "SOURCE_REQUEST": {"en": "Fill in the entity, the metric and the period, choose a listed kind of source, and save again.", "fr": "Renseignez l’entité, la mesure et la période, choisissez un type de source de la liste, puis enregistrez de nouveau."},
    "SRCREV_PARTITION_NOT_CLOSED": {"en": "Give every listed item a disposition, then preview again.", "fr": "Donnez une disposition à chaque élément indiqué, puis prévisualisez de nouveau."},
    "SRCREV_TIME": {"fr": "Écrivez un instant avec son décalage horaire (par exemple 2027-01-05T21:15:00-05:00 ou …Z)\u00a0; une date de mesure reste une date AAAA-MM-JJ."},
    "ROUTE_AUTHORITY": {"en": "Submit the proposal as a draft; accept the fact separately in the fact review.", "fr": "Soumettez la proposition comme brouillon\u00a0; acceptez le fait séparément dans la revue des faits."},
    "ROUTE_BINDING": {"en": "Start the request again from the source page so that it is bound to the current document.", "fr": "Recommencez la demande depuis la page de la source pour qu’elle soit liée au document actuel."},
    "ROUTE_UNSUPPORTED": {"en": "Choose one of the supported kinds listed in the message.", "fr": "Choisissez l’un des types pris en charge indiqués dans le message."},
    "REVIEW_ACTION": {"en": "Reload the review page and choose one of the offered actions and readings.", "fr": "Rechargez la page de revue et choisissez l’une des actions et lectures proposées."},
    "REVIEW_OVERLAY": {"en": "The review records may come from a later build: open this workspace with the build that wrote them, or restore the review journal from your backup.", "fr": "Les enregistrements de revue viennent peut-être d’une version plus récente\u00a0: ouvrez cet espace avec la version qui les a écrits, ou restaurez le journal de revue depuis votre sauvegarde."},
    "CASE_CITES_AFTER_CUTOFF": {"en": "Remove the citations that became available after the cutoff, or save a question with a later cutoff.", "fr": "Retirez les citations disponibles après la date limite, ou enregistrez une question avec une date limite plus tardive."},
    "CHANGES": {"en": "Open the list of changes and choose a card from it.", "fr": "Ouvrez la liste des changements et choisissez-y une fiche."},
    "CONDITION_CHANGED": {"en": "Compare two versions that ask the same condition, or start a new comparison for the new condition.", "fr": "Comparez deux versions qui posent la même condition, ou commencez une nouvelle comparaison pour la nouvelle condition."},
    "CORRECTION_EMPTY": {"en": "Change at least one value of the case before proposing a correction.", "fr": "Modifiez au moins une valeur du dossier avant de proposer une correction."},
    "CORRECTION_ENTITY": {"en": "Keep the correction on the same entity, or create a new case for the other entity.", "fr": "Gardez la correction sur la même entité, ou créez un nouveau dossier pour l’autre entité."},
    "CORRECTION_IDENTITY": {"en": "Apply the correction again; a new identity is chosen for it.", "fr": "Appliquez de nouveau la correction\u00a0; une nouvelle identité lui est attribuée."},
    "CORRECTION_INCOMPLETE": {"en": "Add a reliable replacement source to the correction, then preview it again.", "fr": "Ajoutez une source de remplacement fiable à la correction, puis prévisualisez-la de nouveau."},
    "DERIVED_BEFORE_INPUTS": {"en": "Record the inputs first, or give the derived value a publication time no earlier than its inputs.", "fr": "Enregistrez d’abord les valeurs d’entrée, ou donnez à la valeur dérivée une date de publication qui n’est pas antérieure à celles-ci."},
    "DERIVED_INPUT_NOT_PREVIEWED": {"fr": "Prévisualisez de nouveau le montant dérivé, puis enregistrez depuis cet aperçu."},
    "DERIVED_INPUT_STALE": {"fr": "Prévisualisez de nouveau le montant dérivé, puis enregistrez depuis ce nouvel aperçu."},
    "DUPLICATE_ID": {"fr": "Utilisez un nouvel identifiant, ou une nouvelle version de l’enregistrement existant."},
    "DUPLICATE_OBLIGATION": {"en": "Keep the existing obligation, or record this one as superseding it.", "fr": "Gardez l’obligation existante, ou enregistrez celle-ci comme la remplaçant."},
    "FUTURE_TIMESTAMP": {"en": "Enter the actual time of the observation, creation or decision (no placeholder dates).", "fr": "Indiquez la date réelle de l’observation, de la création ou de la décision (pas de date fictive)."},
    "INVALID_RECORD": {"en": "Correct the listed fields and try again.", "fr": "Corrigez les champs indiqués, puis réessayez."},
    "NOT_APPROVED": {"en": "Record an approval for this exact proposal (preview, then confirmation), then apply it.", "fr": "Enregistrez une approbation pour cette proposition exacte (aperçu, puis confirmation), puis appliquez-la."},
    "OP_ID": {"en": "Reload the page and submit again.", "fr": "Rechargez la page, puis soumettez de nouveau."},
    "E_OP_CONFLICT": {"en": "Reload the page and submit again; a new operation identifier is issued.", "fr": "Rechargez la page, puis soumettez de nouveau\u00a0; un nouvel identifiant d’opération est attribué."},
    "STALE_FACT_REVIEW": {"en": "Reload the fact review queue and decide on the current fact.", "fr": "Rechargez la file de revue des faits et décidez sur le fait actuel."},
    "STALE_SOURCES": {"fr": "Rédigez une nouvelle proposition à partir du dossier actuel."},
    "SUPPORT_AUTHORITY": {"en": "Save the support packet without an applied change; apply changes through the owner review.", "fr": "Enregistrez le dossier d’appui sans changement appliqué\u00a0; appliquez les changements par la revue du propriétaire."},
    "UNKNOWN_FACT": {"en": "Reload the page and choose a fact from the list.", "fr": "Rechargez la page et choisissez un fait de la liste."},
    "UNKNOWN_PROPOSAL": {"en": "Open the list of proposals and choose one from it.", "fr": "Ouvrez la liste des propositions et choisissez-en une."},
    "UNKNOWN_SUPERSEDED_RECORD": {"en": "Choose an existing record to supersede, or save this one as new.", "fr": "Choisissez un enregistrement existant à remplacer, ou enregistrez celui-ci comme nouveau."},
    "UNKNOWN_SUPERSEDED_SOURCE": {"en": "Choose an existing source to supersede, or record this one as a new source.", "fr": "Choisissez une source existante à remplacer, ou enregistrez celle-ci comme nouvelle source."},
    "OWNER_OPERATION": {"en": "Use the page made for this decision (its preview leads to the confirmation).", "fr": "Utilisez la page prévue pour cette décision (son aperçu mène à la confirmation)."},
    "OWNER_PACKET": {"en": "Record at least one review for this question, then build the packet again.", "fr": "Enregistrez au moins une revue pour cette question, puis produisez de nouveau le dossier."},
    "OWNER_PENDING_LIMIT": {"fr": "Attendez quelques minutes (les aperçus non confirmés expirent), puis réessayez."},
    "E_CHAIN": {"en": "Nothing was written to it. Keep a copy of the ledger file as it is, restore it from your backup, then try again.", "fr": "Gardez une copie du fichier du registre tel quel, restaurez-le depuis votre sauvegarde, puis réessayez."},
    "E_TORN_TAIL": {"en": "Nothing was written to it. Keep a copy of the ledger file as it is, restore it from your backup (or remove only the incomplete last line), then try again.", "fr": "Gardez une copie du fichier du registre tel quel, restaurez-le depuis votre sauvegarde (ou retirez seulement la dernière ligne incomplète), puis réessayez."},
    "E_SHORT_WRITE": {"en": "Check the free disk space, then open the list of saved records before trying again.", "fr": "Vérifiez l’espace disque libre, puis ouvrez la liste des enregistrements avant de réessayer."},
    "CONTENT_DECISIONS_CHANGED": {"en": "Keep a copy of the decision history as it is and restore it from your backup, then open this page again.", "fr": "Gardez une copie de l’historique des décisions tel quel, restaurez-le depuis votre sauvegarde, puis rouvrez cette page."},
    "NOTEBOOK": {"en": "Open the notebook list and choose a saved version.", "fr": "Ouvrez la liste des carnets et choisissez une version enregistrée."},
    "ACCRETION_RANGE": {"en": "Use a date within the instrument's accretion table.", "fr": "Utilisez une date comprise dans la table de désactualisation de l’instrument."},
    "BRIDGE_ENDPOINT": {"en": "Open each compared version on its own to see why it does not evaluate, then compare again.", "fr": "Ouvrez chaque version comparée seule pour voir pourquoi elle ne s’évalue pas, puis comparez de nouveau."},
    "BRIDGE_LIMIT": {"en": "Group the inputs into fewer groups and try again.", "fr": "Regroupez les hypothèses en moins de groupes, puis réessayez."},
    "BRIDGE_ORDER": {"en": "List each group exactly once in the order and try again.", "fr": "Nommez chaque groupe exactement une fois dans l’ordre, puis réessayez."},
    "BRIDGE_UNRESOLVED": {"en": "Compare versions whose inputs all resolve, or resolve the open input first.", "fr": "Comparez des versions dont toutes les hypothèses sont résolues, ou résolvez d’abord l’hypothèse ouverte."},
    "COMPARE_LIMIT": {"en": "Choose fewer drafts or readings and compare again.", "fr": "Choisissez moins de brouillons ou de lectures, puis comparez de nouveau."},
    "CONTRACTUAL_NOT_DEFERRABLE": {"en": "Apply the lever to a declared discretionary payment instead.", "fr": "Appliquez plutôt le levier à un paiement discrétionnaire déclaré."},
    "COVERAGE_ARITHMETIC": {"en": "Correct the fund's categories so that they add to 100.", "fr": "Corrigez les catégories du fonds pour qu’elles totalisent 100."},
    "CURRENCY_MISMATCH": {"fr": "Convertissez d’abord le montant avec un taux daté et sa source."},
    "DUPLICATE_SLOT": {"en": "Keep one assumption for this item and remove the other.", "fr": "Gardez une seule hypothèse pour cet élément et retirez l’autre."},
    "FPLAN_PRECISION": {"en": "Change the input that causes the non-terminating amount (for example a rate or a split), then run the plan again.", "fr": "Modifiez la donnée qui produit le montant non décimal fini (par exemple un taux ou une répartition), puis relancez le plan."},
    "FX_RATE_INVALID": {"en": "Enter the dated rate as a positive exact number, with its source.", "fr": "Saisissez le taux daté comme nombre positif exact, avec sa source."},
    "FX_RATE_CONFLICT": {"en": "Keep one rate per currency pair and date (the reverse quotation of the same rate is accepted), then preview again.",
                         "fr": "Gardez un seul taux par paire de devises et par date (la cotation inverse du même taux est acceptée), puis prévisualisez de nouveau."},
    "FX_RATE_REQUIRED": {"en": "Enter the dated rate and its source.", "fr": "Saisissez le taux daté et sa source."},
    "INCOMPLETE_MODEL": {"fr": "Renseignez une valeur, ou un INCONNU explicite, pour chaque élément indiqué."},
    "INVERSE_BOUNDS": {"en": "Correct the bounds or the cap as described and search again.", "fr": "Corrigez les bornes ou la limite comme indiqué, puis relancez la recherche."},
    "INVERSE_DOMAIN": {"en": "Correct the amounts as described and search again.", "fr": "Corrigez les montants comme indiqué, puis relancez la recherche."},
    "NEGATIVE_UNSIGNED_INPUT": {"en": "Enter a zero or positive value.", "fr": "Saisissez une valeur nulle ou positive."},
    "NONFINITE_OUTPUT": {"en": "Check the inputs for an extreme or zero divisor value and calculate again.", "fr": "Vérifiez les données (valeur extrême ou diviseur nul), puis recalculez."},
    "NONPOSITIVE_SHARES": {"en": "Enter a share count greater than zero.", "fr": "Saisissez un nombre d’actions supérieur à zéro."},
    "NOTEBOOK_ARITHMETIC": {"en": "Correct the categories so that they add to the allocation.", "fr": "Corrigez les catégories pour qu’elles totalisent la répartition."},
    "NOTEBOOK_WEIGHTS": {"en": "Give each selected fund a non-negative weight so that the weights add up to the declared total.", "fr": "Donnez une pondération positive ou nulle à chaque fonds choisi (ou à aucun) et déclarez le total qu’elles doivent atteindre."},
    "PRIORITY_EMPTY": {"en": "Add an open question to this thesis, or open another thesis.", "fr": "Ajoutez une question ouverte à cette question enregistrée, ou ouvrez-en une autre."},
    "PRIORITY_HORIZON": {"en": "Use alternatives with the same horizon as this question.", "fr": "Utilisez des variantes ayant le même horizon que cette question."},
    "PRIORITY_MIXED_UNITS": {"en": "Use alternatives in the same unit as this question.", "fr": "Utilisez des variantes dans la même unité que cette question."},
    "PRIORITY_POLICY": {"en": "Use the financing policy supported by this question.", "fr": "Utilisez la politique de financement prise en charge par cette question."},
    "QINV_MODEL": {"en": "Choose a narrower range or another variable.", "fr": "Choisissez un intervalle plus étroit ou une autre variable."},
    "QINV_UNKNOWN": {"en": "Choose a narrower range, or resolve the unknown input first.", "fr": "Choisissez un intervalle plus étroit, ou résolvez d’abord la donnée inconnue."},
    "RECONCILIATION": {"en": "Check the levers: a lever may move a payment, never erase it.", "fr": "Vérifiez les leviers\u00a0: un levier peut déplacer un paiement, jamais l’effacer."},
    "RESTRICTED_DOUBLE_SPEND": {"en": "Use the restricted pool in one lever only, within its amount.", "fr": "N’utilisez la réserve affectée que dans un seul levier, dans la limite de son montant."},
    "UNIT_MISMATCH": {"en": "Enter the amount in the unit the item requires.", "fr": "Saisissez le montant dans l’unité exigée par cet élément."},
    "UNKNOWN_SLOT": {"en": "Reload the page and choose an item from the list.", "fr": "Rechargez la page et choisissez un élément de la liste."},
    "SCENARIO_PACKAGE": {"fr": "Enregistrez une nouvelle version du scénario, puis produisez le dossier à partir de celle-ci."},
    "APPROVAL_ALREADY_USED": {"en": "Preview the change again and confirm a new approval for the new copy.", "fr": "Prévisualisez de nouveau le changement et confirmez une nouvelle approbation pour la nouvelle copie."},
    "APPROVAL_EXISTS": {"en": "Preview the change again; a new approval is created on confirmation.", "fr": "Prévisualisez de nouveau le changement\u00a0; une nouvelle approbation est créée à la confirmation."},
    "APPROVAL_MISMATCH": {"en": "Preview the change again from the current workbook and confirm that preview.", "fr": "Prévisualisez de nouveau le changement à partir du classeur actuel et confirmez cet aperçu."},
    "APPROVAL_NOT_CONFIRMED": {"en": "Preview the change and confirm it on this desk.", "fr": "Prévisualisez le changement et confirmez-le sur ce bureau."},
    "COPY_VERIFY_AFTER_WRITE": {"en": "Do not use the file now at that name; preview and confirm again to make a new verified copy.", "fr": "N’utilisez pas le fichier présent sous ce nom\u00a0; prévisualisez et confirmez de nouveau pour obtenir une nouvelle copie vérifiée."},
    "COPY_VERIFY_FAILED": {"en": "Do not use the copy; check the output folder and preview again.", "fr": "N’utilisez pas la copie\u00a0; vérifiez le dossier de sortie, puis prévisualisez de nouveau."},
    "FIXTURE_STORE": {"en": "Use the action that matches this store: fictional fixture approvals for a fixture store, owner confirmations for a real one.", "fr": "Utilisez l’action qui correspond à ce registre\u00a0: approbations FICTIVES pour un registre de démonstration, confirmations du propriétaire pour un registre réel."},
    "NO_CELL_CHANGE": {"en": "Nothing needs carrying over; choose another version if you expected a change.", "fr": "Rien n’est à reporter\u00a0; choisissez une autre version si vous attendiez un changement."},
    "ORIGINAL_CHANGED": {"en": "Close any program that edits the workbook, then preview the change again from its current bytes.", "fr": "Fermez tout programme qui modifie le classeur, puis prévisualisez de nouveau le changement à partir de son contenu actuel."},
    "OUTPUT_EXISTS": {"en": "Move or rename the existing output file (or choose another output), then try again.", "fr": "Déplacez ou renommez le fichier de sortie existant (ou choisissez une autre sortie), puis réessayez."},
    "PERIOD_BASIS_CHANGED": {"en": "Start a new workbook from the current template for this question.", "fr": "Commencez un nouveau classeur à partir du modèle actuel de cette question."},
    "PERIOD_IDENTITY_INCONSISTENT": {"en": "Export a new workbook from the current question and enter the changes there.", "fr": "Exportez un nouveau classeur à partir de la question actuelle et saisissez-y les changements."},
    "PERIOD_MISMATCH": {"en": "Export a new workbook from the current question and enter the changes there.", "fr": "Exportez un nouveau classeur à partir de la question actuelle et saisissez-y les changements."},
    "PROPOSAL_ALTERED": {"en": "Discard this proposal and draft it again.", "fr": "Abandonnez cette proposition et rédigez-la de nouveau."},
    "TARGET_IS_FORMULA": {"en": "Map the item to an input cell that holds a value, then preview again.", "fr": "Associez l’élément à une cellule d’entrée qui contient une valeur, puis prévisualisez de nouveau."},
    "TEMPLATE_CELL_MISSING": {"en": "Use a workbook made from the current template, or map the moved table.", "fr": "Utilisez un classeur produit avec le modèle actuel, ou cartographiez le tableau déplacé."},
    "TEMPLATE_CELL_NOT_SINGLE": {"en": "Use a workbook made from the current template, or map the moved table.", "fr": "Utilisez un classeur produit avec le modèle actuel, ou cartographiez le tableau déplacé."},
    "TEMPLATE_PERIOD": {"en": "Export the workbook again from the current question.", "fr": "Exportez de nouveau le classeur à partir de la question actuelle."},
    "TEMPLATE_PRECISION": {"en": "Use the exact YUCLAW result, or change the inputs so that each value fits a spreadsheet number.", "fr": "Utilisez le résultat exact de YUCLAW, ou modifiez les données pour que chaque valeur tienne dans un nombre de tableur."},
    "WRONG_MAPPING": {"en": "Preview the change again from the current workbook.", "fr": "Prévisualisez de nouveau le changement à partir du classeur actuel."},
    "XLSX_FORMULA": {"en": "Try again; if it repeats, report it with the diagnostic code.", "fr": "Réessayez\u00a0; si cela se répète, signalez-le avec le code de diagnostic."},
    "EXPORT_FORMULA": {"en": "Report it with the diagnostic code; the workbook was not exported.", "fr": "Signalez-le avec le code de diagnostic\u00a0; le classeur n’a pas été exporté."},
    "EXPORT_IN_PUBLIC_TREE": {"en": "Start the workbench with an output folder outside the public repository.", "fr": "Lancez l’atelier avec un dossier de sortie hors du dépôt public."},
    "EXPORT_PATH": {"en": "Start the workbench with an existing absolute output folder.", "fr": "Lancez l’atelier avec un dossier de sortie absolu existant."},
    "IMPORT_FORMAT": {"en": "Choose json or csv.", "fr": "Choisissez json ou csv."},
    "IMPORT_LIMIT": {"en": "Split the template into smaller parts and import each.", "fr": "Découpez le modèle en parties plus petites et importez chacune."},
    "BRIEF_EXPORT": {"en": "Remove the listed authority fields or local paths from the brief, then export again.", "fr": "Retirez de la note les champs d’autorité ou chemins locaux indiqués, puis exportez de nouveau."},
    "MEMBER_TOO_LARGE": {"en": "Ask the sender for a package within the size limit.", "fr": "Demandez à l’expéditeur un dossier dans la limite de taille."},
    "UNEXPECTED_MEMBER": {"en": "Ask the sender for an unmodified package.", "fr": "Demandez à l’expéditeur un dossier non modifié."},
    "PACKAGE": {"en": "Build the package again from the project page.", "fr": "Produisez de nouveau le dossier depuis la page du projet."},
    "PACKAGE_AUTHORITY": {"en": "Remove the listed fields from the records (or ask the sender for a package without them), then try again.", "fr": "Retirez les champs indiqués des enregistrements (ou demandez à l’expéditeur un dossier sans eux), puis réessayez."},
    "PACKAGE_PATH": {"en": "Remove the local paths from the records (or ask the sender for a package without them), then try again.", "fr": "Retirez les chemins locaux des enregistrements (ou demandez à l’expéditeur un dossier sans eux), puis réessayez."},
    "PACKAGE_TYPE": {"en": "Remove the listed record types from the project (or ask the sender for a current package), then try again.", "fr": "Retirez du projet les types d’enregistrement indiqués (ou demandez à l’expéditeur un dossier actuel), puis réessayez."},
    "PREPARATION_EXPORT_UNSUPPORTED": {"fr": "Utilisez le dossier de projet actuel (/3), qui porte ce statut."},
    "OPERATION": {"en": "Reload the page and try again; if it repeats, report it with the diagnostic code.", "fr": "Rechargez la page et réessayez\u00a0; si cela se répète, signalez-le avec le code de diagnostic."},
    "OPERATION_IDENTITY": {"en": "Reload the operations page; the operation may have finished or been replaced.", "fr": "Rechargez la page des opérations\u00a0; l’opération est peut-être terminée ou remplacée."},
    "OPERATION_NOT_RUNNING": {"en": "Reload the operations page to see its current state.", "fr": "Rechargez la page des opérations pour voir son état actuel."},
    "FORK_INTERRUPTED_TEST": {"en": "Preview the fork again and confirm it.", "fr": "Prévisualisez de nouveau la bifurcation et confirmez-la."},
    "WATCH_LIMIT": {"en": "Choose a number of reports within the limit shown and import again.", "fr": "Choisissez un nombre de rapports dans la limite indiquée, puis importez de nouveau."},
    "WATCH_RULES": {"en": "Replace the watch rules file with a complete file of the supported version, then import again.", "fr": "Remplacez le fichier de règles de veille par un fichier complet de la version prise en charge, puis importez de nouveau."},
    "WORKSPACE_IN_PUBLIC_TREE": {"en": "Move the workspace outside the public repository and start the workbench on it.", "fr": "Déplacez l’espace hors du dépôt public et lancez l’atelier dessus."},
    "WORKSPACE_MISSING": {"en": "Start the workbench on an existing workspace folder.", "fr": "Lancez l’atelier sur un dossier d’espace existant."},
    "WORKSPACE_PATH": {"en": "Start the workbench with an absolute workspace path.", "fr": "Lancez l’atelier avec un chemin d’espace absolu."},
    "EVIDENCE": {"en": "Choose a question from the list.", "fr": "Choisissez une question dans la liste."},
    "BOARD_COLUMNS": {"fr": "Choisissez entre 1 et le nombre maximal de brouillons indiqué."},
    "BOARD_NAME": {"en": "Enter a name and save again.", "fr": "Saisissez un nom, puis enregistrez de nouveau."},
    "CONTENT_ITEM_EXISTS": {"fr": "Ouvrez le texte existant et modifiez son brouillon."},
    "INPUT_INVALID": {"en": "Reload the page and fill in the form again.", "fr": "Rechargez la page et remplissez de nouveau le formulaire."},
    "BOARD_COLUMN": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "BOARD_NOTE": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "CALENDAR_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "COMPARE_SELECTION": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "CONTENT_ITEM": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "FIN_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "FPLAN_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "GATE_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "LEDGER_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "NOTEBOOK_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "PRIORITY_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "PROJECT_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "SCENARIO_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "SCENARIO_NAME": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "SCENARIO_SELECTION": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "SENS_SPEC": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "STRESS_AXES": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "THESIS_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "SUPPORT_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "MAPPING_INVALID": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "ETF_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "FIN_UNKNOWN_TERM": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "GATE_UNSUPPORTED": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "THESIS_UNSUPPORTED_OPERATOR": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "THESIS_RELEASE": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "BRIDGE_REFUSED": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "RECON_OPERATION": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "STRESS": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "TEMPLATE_INPUT": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "TEMPLATE_INVALID": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "SCENARIO_STORE": {"en": "Correct the entry described in the message, then submit the form again.", "fr": "Corrigez la saisie décrite dans le message, puis envoyez de nouveau le formulaire."},
    "BATCH_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "CALENDAR_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "FIN_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "FPLAN_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "FRONTIER_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "GATE_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "LEDGER_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "SENS_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "STRESS_LIMIT": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "RESEARCH_TOO_LARGE": {"en": "Reduce the input or the selection below the stated limit, then try again.", "fr": "Réduisez la saisie ou la sélection sous la limite indiquée, puis réessayez."},
    "PROJECT_LIMIT": {"en": "Remove an entry from the list before adding another.", "fr": "Retirez un élément de la liste avant d’en ajouter un autre."},
    "WORKPLAN_LIMIT": {"en": "Remove an entry from the list before adding another.", "fr": "Retirez un élément de la liste avant d’en ajouter un autre."},
    "BATCH_SELECT": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "DESK": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "FIN_ACCOUNT": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "FIN_TRACE": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "FORK_INPUT": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "FRONTIER_POINT": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "OPERATION_UNKNOWN": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "PROJECT_UNKNOWN": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "QUESTION": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "QUESTION_REBASE_VERSION": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "RECHECK_UNKNOWN": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "RECON_ACTION": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "RELOAD_UNKNOWN": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "RESEARCH_KIND": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "RESEARCH_UNKNOWN": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "SCENARIO_UNKNOWN": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "STRESS_CELL": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "TEMPLATE_UNKNOWN": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "THESIS": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "WORKPLAN_ALT": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "SCENARIO_PATHS": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "STRESS_LEVER": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "LEDGER_LEVER": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "PROJECT_MEMBER": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "SOURCE_UNAVAILABLE": {"en": "Go back to the list page and open the item from there; the link may be out of date.", "fr": "Revenez à la page de liste et ouvrez l’élément depuis celle-ci\u00a0; le lien est peut-être périmé."},
    "CALENDAR_NEWER_SAVED": {"en": "Open the latest saved version, then make your change again.", "fr": "Ouvrez la dernière version enregistrée, puis refaites votre modification."},
    "SCENARIO_NEWER_SAVED": {"en": "Open the latest saved version, then make your change again.", "fr": "Ouvrez la dernière version enregistrée, puis refaites votre modification."},
    "FPLAN_STALE_TARGET": {"en": "Open the latest saved version, then make your change again.", "fr": "Ouvrez la dernière version enregistrée, puis refaites votre modification."},
    "CALENDAR_BASE_MISSING": {"en": "Open the latest saved version, then make your change again.", "fr": "Ouvrez la dernière version enregistrée, puis refaites votre modification."},
    "RESEARCH_REVISION_EXISTS": {"en": "Open the latest saved version, then make your change again.", "fr": "Ouvrez la dernière version enregistrée, puis refaites votre modification."},
    "SCENARIO_REVISION_EXISTS": {"en": "Open the latest saved version, then make your change again.", "fr": "Ouvrez la dernière version enregistrée, puis refaites votre modification."},
    "SCENARIO_PARENT_MISSING": {"en": "Open the latest saved version, then make your change again.", "fr": "Ouvrez la dernière version enregistrée, puis refaites votre modification."},
    "WB_INTERRUPTED": {"en": "Open the latest saved version, then make your change again.", "fr": "Ouvrez la dernière version enregistrée, puis refaites votre modification."},
    "FIN_AUTHORITY_REFUSED": {"en": "Remove the approval or owner-decision fields from the draft, then save it again.", "fr": "Retirez du brouillon les champs d’approbation ou de décision du propriétaire, puis enregistrez-le de nouveau."},
    "FPLAN_AUTHORITY_REFUSED": {"en": "Remove the approval or owner-decision fields from the draft, then save it again.", "fr": "Retirez du brouillon les champs d’approbation ou de décision du propriétaire, puis enregistrez-le de nouveau."},
    "RESEARCH_AUTHORITY_REFUSED": {"en": "Remove the approval or owner-decision fields from the draft, then save it again.", "fr": "Retirez du brouillon les champs d’approbation ou de décision du propriétaire, puis enregistrez-le de nouveau."},
    "TEMPLATE_REFUSED": {"en": "Remove the approval or owner-decision fields from the draft, then save it again.", "fr": "Retirez du brouillon les champs d’approbation ou de décision du propriétaire, puis enregistrez-le de nouveau."},
    "FIN_WITNESS": {"en": "Run the test again and save only a result it shows as reached.", "fr": "Relancez le test et n’enregistrez qu’un résultat qu’il montre comme atteint."},
    "FPLAN_WITNESS": {"en": "Run the test again and save only a result it shows as reached.", "fr": "Relancez le test et n’enregistrez qu’un résultat qu’il montre comme atteint."},
    "FRONTIER_REPLAY": {"en": "Run the test again and save only a result it shows as reached.", "fr": "Relancez le test et n’enregistrez qu’un résultat qu’il montre comme atteint."},
    "INVERSE_NOT_REPRODUCED": {"en": "Run the test again and save only a result it shows as reached.", "fr": "Relancez le test et n’enregistrez qu’un résultat qu’il montre comme atteint."},
    "INVERSE_NOT_SAVABLE": {"en": "Save the first satisfying value that the search shows, or run the search again.", "fr": "Enregistrez la première valeur satisfaisante affichée par la recherche, ou relancez la recherche."},
    "QINV_NOT_SAVABLE": {"en": "Save the first satisfying value that the search shows, or run the search again.", "fr": "Enregistrez la première valeur satisfaisante affichée par la recherche, ou relancez la recherche."},
    "FIN_UNIT": {"en": "Use one of the supported units, the same for every amount; nothing is converted for you.", "fr": "Utilisez une des unités prises en charge, la même pour chaque montant\u00a0; rien n’est converti à votre place."},
    "FPLAN_UNIT": {"en": "Use one of the supported units, the same for every amount; nothing is converted for you.", "fr": "Utilisez une des unités prises en charge, la même pour chaque montant\u00a0; rien n’est converti à votre place."},
    "FPLAN_TRANSFER_CURRENCY": {"en": "Use an account in the same currency, or record the transfer as two separate movements.", "fr": "Utilisez un compte dans la même devise, ou inscrivez le virement comme deux mouvements distincts."},
    "FX_UNAVAILABLE": {"en": "Enter a dated rate with its source, or enter the amount in the plan's currency.", "fr": "Indiquez un taux daté avec sa source, ou saisissez le montant dans la devise du plan."},
    "PACKAGE_COMPONENT_CHANGED": {"en": "Ask the sender to export the package again and send the file unchanged, then check it again.", "fr": "Demandez à l’expéditeur d’exporter de nouveau le dossier et d’envoyer le fichier sans le modifier, puis vérifiez-le de nouveau."},
    "PACKAGE_COMPONENT_MISSING": {"en": "Ask the sender to export the package again and send the file unchanged, then check it again.", "fr": "Demandez à l’expéditeur d’exporter de nouveau le dossier et d’envoyer le fichier sans le modifier, puis vérifiez-le de nouveau."},
    "PACKAGE_INVALID": {"en": "Ask the sender to export the package again and send the file unchanged, then check it again.", "fr": "Demandez à l’expéditeur d’exporter de nouveau le dossier et d’envoyer le fichier sans le modifier, puis vérifiez-le de nouveau."},
    "NOT_A_ZIP": {"en": "Ask the sender to export the package again and send the file unchanged, then check it again.", "fr": "Demandez à l’expéditeur d’exporter de nouveau le dossier et d’envoyer le fichier sans le modifier, puis vérifiez-le de nouveau."},
    "PACKAGE_TOO_LARGE": {"en": "Ask the sender for a smaller package (fewer attached documents).", "fr": "Demandez à l’expéditeur un dossier plus petit (moins de documents joints)."},
    "PACKAGE_SCHEMA_UNSUPPORTED": {"en": "Open it with the YUCLAW version that wrote it, or ask for a copy made with this version.", "fr": "Ouvrez-le avec la version de YUCLAW qui l’a écrit, ou demandez une copie faite avec cette version."},
    "SCENARIO_SCHEMA": {"en": "Open it with the YUCLAW version that wrote it, or ask for a copy made with this version.", "fr": "Ouvrez-le avec la version de YUCLAW qui l’a écrit, ou demandez une copie faite avec cette version."},
    "UNSUPPORTED_VERSION": {"en": "Open it with the YUCLAW version that wrote it, or ask for a copy made with this version.", "fr": "Ouvrez-le avec la version de YUCLAW qui l’a écrit, ou demandez une copie faite avec cette version."},
    "RESEARCH_SCHEMA": {"en": "Open this workspace with the YUCLAW version that wrote the record, or restore the research journal from your backup.", "fr": "Ouvrez cet espace avec la version de YUCLAW qui a écrit l’enregistrement, ou restaurez le journal de recherche depuis votre sauvegarde."},
    "WB_AMBIGUOUS": {"en": "Correct the cell in Excel as described, save the file as .xlsx and return it again.", "fr": "Corrigez la cellule dans Excel comme indiqué, enregistrez le fichier en .xlsx et retournez-le de nouveau."},
    "WB_NUMBER": {"en": "Correct the cell in Excel as described, save the file as .xlsx and return it again.", "fr": "Corrigez la cellule dans Excel comme indiqué, enregistrez le fichier en .xlsx et retournez-le de nouveau."},
    "WB_PRECISION": {"en": "Correct the cell in Excel as described, save the file as .xlsx and return it again.", "fr": "Corrigez la cellule dans Excel comme indiqué, enregistrez le fichier en .xlsx et retournez-le de nouveau."},
    "WB_SIGN": {"en": "Correct the cell in Excel as described, save the file as .xlsx and return it again.", "fr": "Corrigez la cellule dans Excel comme indiqué, enregistrez le fichier en .xlsx et retournez-le de nouveau."},
    "WB_STYLE": {"en": "Correct the cell in Excel as described, save the file as .xlsx and return it again.", "fr": "Corrigez la cellule dans Excel comme indiqué, enregistrez le fichier en .xlsx et retournez-le de nouveau."},
    "WB_UNIT": {"en": "Correct the cell in Excel as described, save the file as .xlsx and return it again.", "fr": "Corrigez la cellule dans Excel comme indiqué, enregistrez le fichier en .xlsx et retournez-le de nouveau."},
    "WB_EDITABLE_FORMULA": {"en": "Replace the formula with a number in that amount cell, then return the workbook again.", "fr": "Remplacez la formule par un nombre dans cette cellule de montant, puis retournez de nouveau le classeur."},
    "WB_FORBIDDEN": {"en": "Undo the change to that cell, or export a new workbook with the cell marked editable.", "fr": "Annulez la modification de cette cellule, ou exportez un nouveau classeur où la cellule est modifiable."},
    "WB_STRUCTURE": {"en": "Export a new workbook for this plan and enter your values without adding, removing or moving rows or sheets.", "fr": "Exportez un nouveau classeur pour ce plan et saisissez vos valeurs sans ajouter, retirer ni déplacer de lignes ou de feuilles."},
    "WB_TEMPLATE_MISMATCH": {"en": "Export a new workbook for this plan and enter your values without adding, removing or moving rows or sheets.", "fr": "Exportez un nouveau classeur pour ce plan et saisissez vos valeurs sans ajouter, retirer ni déplacer de lignes ou de feuilles."},
    "WB_TEMPLATE_UNKNOWN": {"en": "Export a new workbook for this plan and enter your values without adding, removing or moving rows or sheets.", "fr": "Exportez un nouveau classeur pour ce plan et saisissez vos valeurs sans ajouter, retirer ni déplacer de lignes ou de feuilles."},
    "WB_UNKNOWN_EXPORT": {"en": "Export a new workbook for this plan and enter your values without adding, removing or moving rows or sheets.", "fr": "Exportez un nouveau classeur pour ce plan et saisissez vos valeurs sans ajouter, retirer ni déplacer de lignes ou de feuilles."},
    "WB_WRONG_FORK": {"en": "Export a new workbook for this plan and enter your values without adding, removing or moving rows or sheets.", "fr": "Exportez un nouveau classeur pour ce plan et saisissez vos valeurs sans ajouter, retirer ni déplacer de lignes ou de feuilles."},
    "WORKBOOK_PERIOD_IDENTITY": {"en": "Export a new workbook for this plan and enter your values without adding, removing or moving rows or sheets.", "fr": "Exportez un nouveau classeur pour ce plan et saisissez vos valeurs sans ajouter, retirer ni déplacer de lignes ou de feuilles."},
    "WB_PROTECTED_CHANGED": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_CELL_ADDED": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_CELL_MISSING": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_FORMULA_CHANGED": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_FORMAT_CHANGED": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_LAYOUT_CHANGED": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_NAMES": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_NAME_SHADOW": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_DATE_SYSTEM": {"en": "Start again from a fresh copy of the exported workbook (or export a new one) and change only the cells marked editable; nothing was saved and the file you returned is not changed.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté (ou exportez-en un nouveau) et ne modifiez que les cellules marquées modifiables\u00a0; rien n’a été enregistré et le fichier retourné n’est pas modifié."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_FX_OR_CURRENCY_CHANGED": {"en": "Start again from a fresh copy of the exported workbook and change only the amount cells; to use another rate or currency, change it on the plan (preview, then confirm) and export a new workbook.", "fr": "Recommencez à partir d’une nouvelle copie du classeur exporté et ne modifiez que les cellules de montant\u00a0; pour un autre taux ou une autre devise, modifiez le plan (aperçu, puis confirmation) et exportez un nouveau classeur."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_REEXPORT_REQUIRED": {"en": "Export a new workbook for this plan and enter the amount again in the new file.", "fr": "Exportez un nouveau classeur pour ce plan et saisissez de nouveau le montant dans le nouveau fichier."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_STALE": {"en": "The plan or one of its sources changed after this workbook was exported: export a new workbook from the current plan and enter the change there.", "fr": "Le plan ou l’une de ses sources a changé après l’exportation de ce classeur\u00a0: exportez un nouveau classeur à partir du plan actuel et saisissez-y la modification."},                     # R03-51 xw: recovery for a returned funding workbook
    "EXPORT_ALREADY_CONSUMED": {"en": "This export already produced a draft: open that draft, or export a new workbook for a different change.", "fr": "Cet export a déjà produit un brouillon\u00a0: ouvrez ce brouillon, ou exportez un nouveau classeur pour une autre modification."},                     # R03-51 xw: recovery for a returned funding workbook
    "WB_RETURN": {"en": "Export a new workbook for this plan and enter your values without adding, removing or moving rows or sheets.", "fr": "Exportez un nouveau classeur pour ce plan et saisissez vos valeurs sans ajouter, retirer ni déplacer de lignes ou de feuilles."},
    "WB_TEMPLATE_UNSUPPORTED": {"en": "Keep this plan in the YUCLAW pages; the workbook template does not cover it.", "fr": "Gardez ce plan dans les pages YUCLAW\u00a0; le modèle de classeur ne le couvre pas."},
    "TEMPLATE_UNSUPPORTED_CASE": {"en": "Keep this plan in the YUCLAW pages; the workbook template does not cover it.", "fr": "Gardez ce plan dans les pages YUCLAW\u00a0; le modèle de classeur ne le couvre pas."},
    "WB_NOT_SAVABLE": {"en": "Resolve the problems listed for this workbook, then preview it again.", "fr": "Réglez les problèmes indiqués pour ce classeur, puis prévisualisez-le de nouveau."},
    "WB_INVALID": {"en": "Open the file in Excel, save it as an .xlsx workbook, and place it in the inbox again.", "fr": "Ouvrez le fichier dans Excel, enregistrez-le comme classeur .xlsx, puis replacez-le dans la boîte de réception."},
    "WORKBOOK_TYPE": {"en": "Open the file in Excel, save it as an .xlsx workbook, and place it in the inbox again.", "fr": "Ouvrez le fichier dans Excel, enregistrez-le comme classeur .xlsx, puis replacez-le dans la boîte de réception."},
    "MACROS_REFUSED": {"en": "Save a copy without macros (.xlsx) and place that copy in the inbox.", "fr": "Enregistrez une copie sans macros (.xlsx) et placez cette copie dans la boîte de réception."},
    "EXTERNAL_LINKS": {"en": "Break the external links in Excel (Data, Edit Links, Break Link) if you need their values, then return the file again.", "fr": "Rompez les liens externes dans Excel (Données, Modifier les liens, Rompre le lien) si vous avez besoin de leurs valeurs, puis retournez de nouveau le fichier."},
    "WB_LIMIT": {"en": "Split the workbook or remove unused sheets and cells, then return it again.", "fr": "Divisez le classeur ou retirez les feuilles et cellules inutilisées, puis retournez-le de nouveau."},
    "WORKBOOK_LIMIT": {"en": "Split the workbook or remove unused sheets and cells, then return it again.", "fr": "Divisez le classeur ou retirez les feuilles et cellules inutilisées, puis retournez-le de nouveau."},
    "WB_SOURCED_NOT_EDITABLE": {"en": "Change the amount by revising its cited source on the revisions page.", "fr": "Modifiez ce montant en révisant sa source citée dans la page des révisions."},
    "CALC_PRECISION": {"en": "Enter values with fewer decimal places or a smaller size, then calculate again.", "fr": "Saisissez des valeurs avec moins de décimales ou plus petites, puis recalculez."},
    "CASE": {"en": "Restore the company's case file from your backup, then open this page again.", "fr": "Restaurez le dossier de la société depuis votre sauvegarde, puis rouvrez cette page."},
    "CONTENT_SOURCE_UNVERIFIED": {"en": "Restore the pinned source, or revise the draft so that it cites the current source.", "fr": "Rétablissez la source épinglée, ou révisez le brouillon pour qu’il cite la source actuelle."},
    "ETF_HOLDINGS": {"en": "Choose the holdings file exactly as downloaded from the fund sponsor.", "fr": "Choisissez le fichier d’avoirs tel que téléchargé chez le promoteur du fonds."},
    "ETF_NOT_AVAILABLE_AT_CUTOFF": {"en": "Choose a document published on or before the research cutoff, or move the cutoff.", "fr": "Choisissez un document publié au plus tard à la date limite de recherche, ou déplacez la date limite."},
    "SRCREV_NOT_AVAILABLE_AT_CUTOFF": {"en": "Choose a document published on or before the research cutoff, or move the cutoff.", "fr": "Choisissez un document publié au plus tard à la date limite de recherche, ou déplacez la date limite."},
    "FORK_REFUSED": {"en": "Preview the fork again from the checkpoint page: the preview lists each record that is missing or cannot be copied as it is, and what to do (an older payment calendar is migrated to payment-calendar/3 and checkpointed again).", "fr": "Prévisualisez de nouveau la bifurcation depuis la page du point de contrôle : l’aperçu indique chaque enregistrement manquant ou qui ne peut pas être copié tel quel, et quoi faire (un ancien calendrier de paiements est migré vers payment-calendar/3 puis un nouveau point de contrôle est enregistré)."},
    "LEDGER_INVARIANT": {"en": "Correct the dated entries so that each balance follows from the one before, then calculate again.", "fr": "Corrigez les écritures datées pour que chaque solde découle du précédent, puis recalculez."},
    "LEDGER_ORDER_VERIFY": {"en": "Change the same-day order so that it respects every stated order, then preview again.", "fr": "Modifiez l’ordre du même jour pour qu’il respecte chaque ordre indiqué, puis prévisualisez de nouveau."},
    "FPLAN_ORDER_CONTRADICTION": {"en": "Change the same-day order so that it respects every stated order, then preview again.", "fr": "Modifiez l’ordre du même jour pour qu’il respecte chaque ordre indiqué, puis prévisualisez de nouveau."},
    "FPLAN_ORDER_CYCLE": {"en": "Change the same-day order so that it respects every stated order, then preview again.", "fr": "Modifiez l’ordre du même jour pour qu’il respecte chaque ordre indiqué, puis prévisualisez de nouveau."},
    "FPLAN_ORDER_SELF_EDGE": {"en": "Change the same-day order so that it respects every stated order, then preview again.", "fr": "Modifiez l’ordre du même jour pour qu’il respecte chaque ordre indiqué, puis prévisualisez de nouveau."},
    "GATE_CYCLE": {"en": "Change the same-day order so that it respects every stated order, then preview again.", "fr": "Modifiez l’ordre du même jour pour qu’il respecte chaque ordre indiqué, puis prévisualisez de nouveau."},
    "FPLAN_ORDER_CROSS_DATE": {"en": "Order only items on the same date; for different dates the dates already set the order.", "fr": "N’ordonnez que des éléments de la même date\u00a0; pour des dates différentes, les dates fixent déjà l’ordre."},
    "FPLAN_ORDER_UNKNOWN_REF": {"en": "Name an item that exists in this plan, or remove that order.", "fr": "Nommez un élément qui existe dans ce plan, ou retirez cet ordre."},
    "GATE_UNDECLARED": {"en": "Declare the condition first, or remove it from the expression.", "fr": "Déclarez d’abord la condition, ou retirez-la de l’expression."},
    "FPLAN_SEMANTICS": {"en": "Save the plan again with this YUCLAW version so that it uses a supported contract.", "fr": "Enregistrez de nouveau le plan avec cette version de YUCLAW pour qu’il utilise un contrat pris en charge."},
    "FPLAN_NUMBER": {"en": "Write the number under the rule named above the form: 1,234.5 under the English rule (a point for decimals), 1 234,5 under the French rule (a comma for decimals).",   # R03-49 wj (R0349-WJ-NUMHINT-01)
                     "fr": "Écrivez le nombre selon la règle indiquée au-dessus du formulaire\u00a0: 1 234,5 selon la règle française (virgule pour les décimales), 1,234.5 selon la règle anglaise (point pour les décimales)."},
    "BRIDGE_INPUT": {"en": "Choose exactly two observations, then preview the bridge again.", "fr": "Choisissez exactement deux observations, puis prévisualisez de nouveau le pont."},
    "DATE_NOT_IN_QUOTE": {"en": "Enter the date or value exactly as it is written in the quotation.", "fr": "Saisissez la date ou la valeur exactement comme elle est écrite dans la citation."},
    "PERIOD_END_MISMATCH": {"en": "Enter the date or value exactly as it is written in the quotation.", "fr": "Saisissez la date ou la valeur exactement comme elle est écrite dans la citation."},
    "VALUE_NOT_IN_QUOTE": {"en": "Enter the date or value exactly as it is written in the quotation.", "fr": "Saisissez la date ou la valeur exactement comme elle est écrite dans la citation."},
    "PASSAGE_NOT_FOUND": {"en": "Copy the quotation exactly from the archived document, or choose the document that contains it.", "fr": "Copiez la citation exactement depuis le document archivé, ou choisissez le document qui la contient."},
    "QUOTE_NOT_IN_SOURCE": {"en": "Copy the quotation exactly from the archived document, or choose the document that contains it.", "fr": "Copiez la citation exactement depuis le document archivé, ou choisissez le document qui la contient."},
    "NO_DOCUMENT": {"en": "Check the reference, or archive the document first.", "fr": "Vérifiez la référence, ou archivez d’abord le document."},
    "SRCREV_INPUT": {"en": "Check the reference, or archive the document first.", "fr": "Vérifiez la référence, ou archivez d’abord le document."},
    "SOURCE": {"en": "Check the reference, or archive the document first.", "fr": "Vérifiez la référence, ou archivez d’abord le document."},
    "CONTEXT_CHOICE": {"en": "Choose one of the listed variants.", "fr": "Choisissez une des variantes proposées."},
    "CONTEXT_LOCATOR": {"en": "Choose a cell shown in the document.", "fr": "Choisissez une cellule affichée dans le document."},
    "NOT_AN_ISOLATED_WORKSPACE": {"en": "Do this in an isolated workspace copy (practice or preparation copy), not in the desk itself.", "fr": "Faites-le dans une copie isolée de l’espace (pratique ou préparation), pas dans le bureau lui-même."},
    "OWNER_CONFIRMATION_REQUIRED": {"en": "Open the record again and submit the decision from its preview, then confirm it.", "fr": "Rouvrez l’enregistrement, soumettez la décision depuis son aperçu, puis confirmez-la."},
    "PROJECT_MEMBER_DUPLICATE": {"en": "Nothing to do: the reference is already in the project.", "fr": "Rien à faire\u00a0: la référence est déjà dans le projet."},
    "RELOAD_NO_CHANGE": {"en": "Nothing to do; choose a different document if the source has changed.", "fr": "Rien à faire\u00a0; choisissez un autre document si la source a changé."},
    "SRCREV_NO_CHANGE": {"en": "Nothing to do; choose a different document if the source has changed.", "fr": "Rien à faire\u00a0; choisissez un autre document si la source a changé."},
    "QINV_VARIABLE": {"en": "Choose an assumption or one of your own inputs as the value to vary.", "fr": "Choisissez une hypothèse ou une de vos propres données comme valeur à faire varier."},
    "QUESTION_NOT_DRAFT": {"en": "Create a new draft version of the question, then change that draft.", "fr": "Créez une nouvelle version brouillon de la question, puis modifiez ce brouillon."},
    "QUESTION_REBASE": {"en": "Choose a case of the same company whose periods match the question.", "fr": "Choisissez un dossier de la même société dont les périodes correspondent à la question."},
    "SOURCE_INDEX": {"en": "Restore the local source index from your backup, then open this page again.", "fr": "Restaurez l’index des sources locales depuis votre sauvegarde, puis rouvrez cette page."},
    "THESIS_BASELINE": {"en": "Save the baseline scenario again, or choose another baseline for the question.", "fr": "Enregistrez de nouveau le scénario de base, ou choisissez un autre scénario de base pour la question."},
    "THESIS_SPEC": {"en": "Save a new version of the question from its page; this version cannot be used as written.", "fr": "Enregistrez une nouvelle version de la question depuis sa page\u00a0; cette version ne peut pas être utilisée telle quelle."},
    "THESIS_UNSUPPORTED_TEMPLATE": {"en": "Save a new version of the question from its page; this version cannot be used as written.", "fr": "Enregistrez une nouvelle version de la question depuis sa page\u00a0; cette version ne peut pas être utilisée telle quelle."},
    "THESIS_UNRESOLVED": {"en": "Resolve the open data point on the question page, then calculate again.", "fr": "Résolvez la donnée ouverte sur la page de la question, puis recalculez."},
    "TRANSFER_NOT_PERMITTED": {"en": "Add a release route from the reserved account, or choose another account.", "fr": "Ajoutez une voie de libération depuis le compte réservé, ou choisissez un autre compte."},
    "CONFLICT_INPUT": {"en": "Do what the detail says (for example write the explanation or choose one of the listed reasons), then save again.", "fr": "Faites ce qu’indique le détail (par exemple rédigez l’explication ou choisissez un des motifs proposés), puis enregistrez de nouveau."},
    "OBSERVATION_ID": {"en": "Choose at least one valid cell of a pinned document, then add again.", "fr": "Choisissez au moins une cellule valide d’un document épinglé, puis ajoutez de nouveau."},
    "WB_MAPPING": {"en": "Map at least one listed amount of this project's calendar to a workbook input, then export again.", "fr": "Associez au moins un montant listé du calendrier de ce projet à une donnée du classeur, puis exportez de nouveau."},
    "WORKPLAN_INPUT": {"en": "Correct the plan entry as the detail says; to download a plan, create it first.", "fr": "Corrigez l’entrée du plan comme l’indique le détail\u00a0; pour télécharger un plan, créez-le d’abord."},
    # R03-40 lead: next actions for the codes added by wa/wc in R03-40 (integration)
    "CALENDAR_QUOTATION_CONTRACT": {"fr": "Convertissez d’abord ce calendrier au contrat de calcul exact, ou indiquez le taux dans l’autre sens (devise du calendrier par devise de l’élément, multiplié)."},
    "HISTORY_RESTART_UNKNOWN": {"en": "Open the restart from the link on the page that reported the missing history.", "fr": "Ouvrez la reprise à partir du lien de la page qui a signalé l’historique absent."},
    "HISTORY_RESTART_ALREADY": {"en": "Open the history page again: it shows the restart already recorded.", "fr": "Rouvrez la page de l’historique\u00a0: elle montre la reprise déjà enregistrée."},
    "HISTORY_RESTART_NOT_NEEDED": {"en": "Open the history page again: it can be read as it is now.", "fr": "Rouvrez la page de l’historique\u00a0: elle peut être lue telle qu’elle est maintenant."},
    "HISTORY_RESTART_NAME": {"en": "Retype the file name exactly as shown on the preview, then confirm again.", "fr": "Saisissez de nouveau le nom du fichier exactement comme il figure dans l’aperçu, puis confirmez de nouveau."},
    "HISTORY_RESTART_IMPOSSIBLE": {"en": "Put the complete history file back from a copy or backup, then open the page again.", "fr": "Remettez le fichier d’historique complet en place depuis une copie ou une sauvegarde, puis rouvrez la page."},
    "HISTORY_RESTART_CHANGED": {"en": "Open the preview again: it shows what the history holds now.", "fr": "Rouvrez l’aperçu\u00a0: il montre ce que contient l’historique maintenant."},
    "HISTORY_RESTART_NOT_WRITTEN": {"en": "Open the preview again (if the workspace folder cannot be written, first make it writable for the account that runs YUCLAW).", "fr": "Rouvrez l’aperçu (si le dossier de l’espace ne peut pas être écrit, rendez-le d’abord accessible en écriture pour le compte qui exécute YUCLAW)."},
    "PACKAGE_BLOCKED": {"fr": "Corrigez l’enregistrement indiqué, ou cochez-le sur la page du dossier pour préparer un dossier partiel qui le déclare exclu."},
    "PACKAGE_EXCLUSION_INPUT": {"en": "Tick the blocking record on the package page instead of typing it.", "fr": "Cochez l’enregistrement bloquant sur la page du dossier au lieu de le saisir."},
    "PACKAGE_EXCLUSION_NOT_NEEDED": {"en": "Prepare the package without excluding that record (only records that block the package can be excluded).", "fr": "Préparez le dossier sans exclure cet enregistrement (seuls les enregistrements qui bloquent le dossier peuvent être exclus)."},
    # R03-41 wa
    "PACKAGE_QUOTATION_CONTRACT": {"en": "Export the current project package (/3) instead; it declares the quotation so that older versions refuse it.", "fr": "Exportez plutôt le dossier de projet actuel (/3)\u00a0; il déclare le sens de cotation afin que les versions antérieures le refusent."},
    "ROLLBACK_TARGET": {"en": "Name one of the listed builds (for example R03-21F).", "fr": "Indiquez une des versions listées (par exemple R03-21F)."},
    "ROLLBACK_WORKSPACE": {"en": "Give the workspace folder (the one that holds desk/), or its desk folder.", "fr": "Indiquez le dossier de l’espace de travail (celui qui contient desk/), ou son dossier desk."},
    "ROLLBACK_UNREADABLE": {"en": "Make the named file readable, or move a copy you keep out of the workspace folder, then run the check again.", "fr": "Rendez le fichier nommé lisible, ou déplacez hors du dossier de l’espace de travail une copie que vous conservez, puis relancez la vérification."},
    # R03-42 wh
    "CONTENT_FIELD_TOO_LONG": {"en": "Shorten the entry the message names, then load the item again.", "fr": "Raccourcissez l’entrée que le message nomme, puis chargez de nouveau l’élément."},
    "CONTENT_TEXT_TOO_LONG": {"en": "Split the text into several items, each within the limit, then load them again.", "fr": "Scindez le texte en plusieurs éléments, chacun dans la limite, puis chargez-les de nouveau."},
    # R03-42 wc
    "EDIT_NOT_FROM_LATEST": {"en": "Open the latest version from the list of saved records, then make your change again.", "fr": "Ouvrez la dernière version dans la liste des enregistrements, puis refaites votre modification."},
    # R03-42 wi
    "WB_RETURN_STALE": {"en": "Export a new workbook from the current calendar revision, enter the change there and return that file.", "fr": "Exportez un nouveau classeur à partir de la révision actuelle du calendrier, saisissez-y la modification et retournez ce fichier."},
    # R03-42 wj (R0342-WJ-ERR-02)
    "FORM_EXPIRED": {"en": "Open the page again (or reload it), fill in the form again if needed, and send it again.", "fr": "Rouvrez la page (ou rechargez-la), remplissez de nouveau le formulaire au besoin, puis renvoyez-le."},
    # R03-43 xw
    "WB_UNIT_MISMATCH": {"en": "Map only calendar items in the workbook's currency and unit, or use a calendar in the question's currency and unit, then export a new workbook.", "fr": "Associez uniquement des éléments du calendrier dans la devise et l’unité du classeur, ou utilisez un calendrier dans la devise et l’unité de la question, puis exportez un nouveau classeur."},
    # R03-43 xh
    "CONTENT_SOURCE_NOT_CITED": {"en": "Open the text and follow one of the references it lists.", "fr": "Ouvrez le texte et suivez l’une des références qu’il énumère."},
    # R03-43 lead
    "FPLAN_PICK": {"en": "Choose plan versions from the list on the project's funding page, then compare again.", "fr": "Choisissez les versions de plan dans la liste de la page de financement du projet, puis comparez de nouveau."},
    "SOURCE_MISSING": {"en": "Add the document to the project's sources, then open it again.", "fr": "Ajoutez le document aux sources du projet, puis ouvrez-le de nouveau."},
    # R03-43 xn (R0343-XN-PRIV-01)
    "LANG_SWITCH_TARGET": {"en": "Go back to the page you were on and use its language link again.", "fr": "Revenez à la page où vous étiez et utilisez de nouveau son lien de langue."},
    # R03-43 xc
    "ROLLBACK_SNAPSHOT": {"en": "Give the snapshot folder you copied before the upgrade (the one that holds desk/) and, if you have it, the .sha256 file recorded beside it; then run the check again.", "fr": "Indiquez le dossier de la copie faite avant la mise à niveau (celui qui contient desk/) et, si vous l’avez, le fichier .sha256 enregistré à côté\u00a0; puis relancez la vérification."},
    # R03-43 xf2
    "ROLLBACK_SNAPSHOT_LINK": {"en": "Copy the history files into the snapshot folder itself (cp -a without links, or the archive you made before the upgrade), then run the check again.", "fr": "Copiez les fichiers d’historique dans le dossier de la copie lui-même (cp -a sans liens, ou l’archive faite avant la mise à niveau), puis relancez la vérification."},
    # R03-44 yj (YJ-404-01)
    "PAGE_NOT_FOUND": {"en": "Nothing was read or saved. Open the research desk (link below) and continue from there; if you typed the address, check its spelling.",
                       "fr": "Rien n’a été lu ni enregistré. Ouvrez le bureau de recherche (lien ci-dessous) et continuez depuis celui-ci\u00a0; si vous avez saisi l’adresse, vérifiez-en l’orthographe."},
    # R03-45 za
    "ROLLBACK_TARGET_IDENTITY": {"en": "Give the build name alone (for example R03-43C), or the wheel file you would install; if the wheel's digest differs, it is not the build whose reading was observed: do not roll back to it.",
                                 "fr": "Indiquez le nom de la version seul (par exemple R03-43C) ou le fichier du paquet que vous installeriez\u00a0; si son empreinte diffère, ce n’est pas la version dont la lecture a été observée\u00a0: n’y revenez pas."},
}
# R03-40 wb end


def _hist_why_fr(why: str) -> str:
    import re as _re
    m = _re.fullmatch(r"the interrupted-save copy (\S+) was moved aside from it after (\d+) bytes of saved records", why)
    if m:
        return f"la copie d’enregistrement interrompu {m.group(1)} en a été mise de côté après {m.group(2)}\u00a0octets d’enregistrements"
    m = _re.fullmatch(r"records in (\S+) continue (\d+) scenario version\(s\) it no longer holds", why)
    if m:
        return f"des enregistrements de {m.group(1)} prolongent {m.group(2)}\u00a0version(s) de scénario qu’il ne contient plus"
    m = _re.fullmatch(r"the restart acknowledgement (\S+) records (\d+) bytes of saved records it held when it was restarted", why)
    if m:                                                                 # R03-40 wa (internal review, question 1)
        return f"l’accusé de reprise {m.group(1)} indique {m.group(2)}\u00a0octets d’enregistrements qu’il contenait lors de la reprise"
    m = _re.fullmatch(r"(\d+) record\(s\) in (\S+) refer to saved records it held", why)
    if m:
        return f"{m.group(1)}\u00a0enregistrement(s) de {m.group(2)} renvoient à des enregistrements qu’il contenait"
    return why


def _hist_fr(m, kind: str) -> str:
    more = f" (et {m.group(4)}\u00a0autre(s) élément(s) de preuve)" if m.group(4) else ""
    if kind == "missing":
        return (f"{m.group(1)} est absent alors que {_hist_why_fr(m.group(2))}{more}\u00a0; il n’a pas été lu comme un historique vide et rien n’a été enregistré\u00a0; "
                "restaurez le fichier depuis une copie, puis réessayez")
    return (f"il manque des enregistrements dans {m.group(1)} alors que {_hist_why_fr(m.group(2))}{more}\u00a0; il n’a pas été lu comme complet et rien n’a été enregistré\u00a0; "
            "restaurez le fichier complet depuis une copie, puis réessayez")


# R03-42 wc: additive saved fields (no new format version; existing results and digests unchanged; history never rewritten).
# - source index publication entry: "published_at_original" — the publication text as given when it carried a UTC offset; "published_at" holds
#   the same instant in UTC (Z). Builds before R03-42 ignore the extra key and read the UTC value.
# - dated-evidence statement source: "publications_recorded" (with "published": null) — every distinct recorded publication time of the same
#   bytes when there is more than one. Builds before R03-42 see no publication and answer AVAILABILITY_UNKNOWN; their package reader reports
#   such a row NOT_REPRODUCED, never a REPRODUCED different answer (evidence_r0342_*/wc/observed/oldreader_pubconflict_*).
ADDITIVE_FIELDS_R0342_WC = {"source-index.publication": ("published_at_original",), "dated-evidence.statement.source": ("publications_recorded",)}
# R03-42 wc end


# R03-43 xb: additive, derived output fields (no saved format changes; existing results, digests and semantics/1-4 bytes unchanged).
# - funding-plan export (yuclaw.funding-plan-export/1, /project/funding.json): "share_reading" (yuclaw.fplan-share-reading/1, fcontrol.share_reading)
#   beside the unchanged "result" and "projection". It says whether result.shares is a determined count (DETERMINED / UNDETERMINED /
#   OPENING_UNKNOWN) and why (blocked, unresolved or not-run share step; cash that depends on a blocked settlement). Nothing reads the export
#   back; an older reader of the export simply has no such key. Not stored in any record, package, checkpoint or digest.
ADDITIVE_FIELDS_R0343_XB = {"funding-plan-export": ("share_reading",)}
# R03-43 xb end
# R03-43 xc: additive saved field (no new format version; existing records, results and digests unchanged; history never rewritten).
# - project-checkpoint results entry (yuclaw.project-checkpoint/1, body.results[<calendar id>]): "quotation_not_declared" — present ONLY when the
#   pinned calendar is a payment-calendar/1 or /2 whose rate is stated from_per_to (the format does not declare that quotation). It records the
#   reading the stored result used (AS_STATED_DIVIDED), the pre-R03-38 reading as history only (history_is_current_answer false) and writer
#   NOT_RECORDED. It changes no stored answer: status, slack, shortfall and result_digest are the same with or without it. Builds before R03-43
#   ignore the extra key; they already recompute such a calendar under their own reading, which is listed by rollback-check (CAL_QUOTATION_*).
ADDITIVE_FIELDS_R0343_XC = {"project-checkpoint.results.entry": ("quotation_not_declared",),
                            "funding-plan.migration": ("fx_not_converted",), "funding-plan.receipts.entry": ("currency (only when the migrated receipt was in another currency)",)}
# R03-43 xc end


# R03-43 xf1 (IR43-S1-03): additive fields of a NEW migrated funding-plan draft (fplan.migrate_legacy; no new format version; existing records,
# results and digests unchanged; history never rewritten). A payment or an account of a legacy calendar stated in another currency keeps that
# currency in the draft ("currency" on the obligation / opening pool entry: fields the funding-plan format already reads, so builds from R03-15 on
# put the item in fx_blocked and do not run it — nothing is converted). The migration record names each kept currency in fx_not_converted
# (entry field "kind": payment | receipt | account) and lists an alternative stated in another currency or unit under not_migrated with a typed
# "code" (CURRENCY_DIFFERS | UNIT_DIFFERS | UNIT_NOT_READABLE) and its "money_unit". The migration record is informational: no build reads it to
# compute a result.
ADDITIVE_FIELDS_R0343_XF1 = {"funding-plan.obligations.entry": ("currency (only when the migrated payment was in another currency)",),
                             "funding-plan.opening.pools.entry": ("currency (only when the migrated account was in another currency)",),
                             "funding-plan.migration.fx_not_converted.entry": ("kind",), "funding-plan.migration.not_migrated.entry": ("code", "money_unit"),
                             # IR43-S1-08: derived, never saved (yuclaw.funding-plan-amount-match/1 is computed on the compare page): differences.share_reading
                             # [first, this] (fcontrol.share_reading states); shares_issued / shares_after are None when either side is not DETERMINED
                             "funding-plan-amount-match.differences": ("share_reading",),
                             # follow-up 1 (derived, never saved): fxdisclose.input_notes "account_currency_not_converted" (code ACCOUNT_CURRENCY_NOT_CONVERTED) on every
                             # surface that already carries the read-time input notes (calendar/project/funding pages, export rows token + JSON, package/recipient
                             # replay, checkpoint page, CLI); risk finding FX_QUOTATION_CONFLICT trigger ACCOUNT_CURRENCY_NOT_CONVERTED; rollback row
                             # CAL_ACCOUNT_CURRENCY_NOT_DISCLOSED. The calendar arithmetic, its results and digests are unchanged.
                             "fxdisclose.input_notes": ("account_currency_not_converted",),
                             # follow-up 2 (new migrated drafts only; old drafts unchanged): not_migrated entries for calendar items, code CALENDAR_TRANSFER |
                             # RECURRING_ITEM, with amount, date, from/to (transfer) or recurrence (recurring item)
                             "funding-plan.migration.not_migrated.item_entry": ("code", "amount", "date", "from", "to", "recurrence")}
# R03-43 xf1 end


# R03-43 xf2: derived output only (never saved; no record, package, checkpoint or digest changes).
# - rollback-check --snapshot (yuclaw.rollback-snapshot-binding/1, rollback.bind_snapshot): verdict value BOUND_WITH_LOSS (IR43-S2-06: this
#   workspace's own snapshot while the workspace lost or shortened a history file; CLI exit 4 like every verdict other than BOUND) and the key
#   "workspace_loss" ([{file, state}] of the files lost or shortened here; empty for every other verdict). Nothing reads this output back.
ADDITIVE_FIELDS_R0343_XF2 = {"rollback-snapshot-binding": ("workspace_loss",), "rollback-snapshot-binding.verdict": ("BOUND_WITH_LOSS",)}
# R03-43 xf2 end


# R03-43 xf3: additive, declared.
# - IR43-S3-05 (new migrated funding-plan drafts only; old drafts and every calendar unchanged; no new format version): migration.not_migrated
#   entries for what fplan.migrate_legacy does not carry: code SAME_DAY_ORDER (kind "same_day_order", id None, "order" PAYMENTS_FIRST |
#   RECEIPTS_FIRST and "source", the calendar's same_day.declared_order and its source text) and code ITEM_ORDER (one per calendar item with
#   'after' links: id, kind, date and "after" [ids]). The migration record is informational: no build reads it to compute a result.
# - IR43-S3-06 (derived, never read back): the calendar workbook's dated-answer sheet carries fxdisclose.input_notes_lines (plain text of the
#   read-time input notes, code first) in rows labelled "Input note for the dated answer (read at export)".
# - IR43-S3-01/07/09 (derived output only): rollback-check --snapshot gives NOT_BOUND for a history file in the snapshot but not here, and refuses
#   a hard-linked member (ROLLBACK_SNAPSHOT_LINK) and a non-regular file (ROLLBACK_SNAPSHOT; operation B: ROLLBACK_UNREADABLE).
ADDITIVE_FIELDS_R0343_XF3 = {"funding-plan.migration.not_migrated.item_entry": ("order", "source", "after"),
                             "funding-plan.migration.not_migrated.code": ("SAME_DAY_ORDER", "ITEM_ORDER")}
# R03-43 xf3 end


# R03-43 xf4: additive, declared.
# - IR43-S4-02 (new migrated funding-plan drafts only; old drafts and every calendar unchanged; no new format version): migration.not_migrated_fields,
#   present only when not empty: one entry per field fplan.migrate_legacy does not carry (allow-list fplan.MIGRATE_CARRIED), code FIELD_NOT_CARRIED,
#   scope calendar | account | item, field, ids (accounts / items holding it) and values (distinct values as stated). Informational: no build reads
#   the migration record to compute a result. Derived, never saved: funding_view.migration_answer keys "payments" and "first" (per-payment comparison).
# - IR43-S4-01 (derived output only): rollback-check (yuclaw.rollback-check/1) key "not_opened" ([{file, why NOT_A_REGULAR_FILE}]: entries of the
#   workspace that are not regular files, never opened, never deciding the verdict); one that a history check would open refuses (ROLLBACK_UNREADABLE).
ADDITIVE_FIELDS_R0343_XF4 = {"funding-plan.migration": ("not_migrated_fields",), "funding-plan.migration.not_migrated_fields.entry": ("code", "scope", "field", "ids", "values"),
                             "rollback-check": ("not_opened",)}
# R03-43 xf4 end


# R03-44 ye: additive, declared (no new format version; existing records, results and digests unchanged; history never rewritten).
# - XA-INT-UNITREPEAT (watch_adapter.unit_context_problem): a watch-import outcome finding / source entry in state NEEDS_INTERPRETATION may carry
#   reason_code (UNIT_REPEAT_CONFLICT | UNIT_STATED_DIFFERS), unit_contexts ([{value, at, statement, currency, scale, conflict}]: every occurrence of
#   the rule's pattern with the unit statement in force there) and declared_unit ({unit, currency, scale}). Present only for those two codes; the
#   state already existed, so a reader that ignores the keys still sees NEEDS_INTERPRETATION and computes nothing. The binding dry run's
#   "predicted" outcome carries the same three keys only when present, so every other preview keeps its token (preview_digest).
# - order §10 (fcontrol.share_reading, derived at read time, never saved): the share reading (yuclaw.fplan-share-reading/1, carried by the funding-plan
#   export as "share_reading") gains conversion_status (NO_CONVERSION_REQUESTED | ZERO_ISSUED | CONVERSION_BLOCKED | SHARE_COUNT_UNKNOWN |
#   SUPPORTED_CONVERSION), conversion_steps (the plan's conversion action ids) and, for the two determined statuses, conversion_new_shares.
#   The engine record (semantics/1-4: result.shares, issued 0 for a blocked conversion, R0343-XB-05) is unchanged; semantics/5 stays a proposal.
ADDITIVE_FIELDS_R0344_YE = {"watch-outcome.finding": ("reason_code", "unit_contexts", "declared_unit"),
                            "binding-proposal#dry-run.predicted": ("reason_code", "unit_contexts", "declared_unit"),
                            "funding-plan-export.share_reading": ("conversion_status", "conversion_steps", "conversion_new_shares"),
                            # R0344-YE-01: the financing brief JSON export (/project/financing/brief.json) carries the read-time corrections the page
                            # shows (financing_view.corrections_data), only when there are any; the brief, its claims and brief_digest are unchanged.
                            # R03-44 lead (IR44-S1-06): when there are read-time notes (corrections_at_reading, yc calendar_input_notes) the export is
                            # {export: yuclaw.financing-brief-export-with-reading/1, brief: <the unchanged brief>, read_time: {...}, brief_digest_covers};
                            # without notes the export is the brief itself, byte-identical to R03-43C.
                            "financing-brief-export": ("read_time.corrections_at_reading", "read_time.calendar_input_notes")}
# R03-44 ye end
# R03-44 lead (IR44-S1-07): yf widened workplan.interactions (yuclaw.work-plan/1 evaluation, checklist export) from pairs that rescue the result
# only together to pairs that rescue OR break it only together. Each new entry carries "direction" (RESCUES_ONLY_TOGETHER | BREAKS_ONLY_TOGETHER);
# an entry without it was saved before R03-44 and means RESCUES_ONLY_TOGETHER. analysis_digest is computed before interactions and is unchanged.
ADDITIVE_FIELDS_R0344_LEAD = {"work-plan.evaluation.interactions[]": ("direction",)}
# R03-44 yz (IR44-S2-13): the rows are binary (paycal status not HOLDS is read as FAILS), so a direction is stated only when the engine's own
# status of all four rows is HOLDS or FAILS; any other status (e.g. DEPENDS_ON_SAME_DAY_ORDER) gives NOT_DETERMINED. The field is unchanged.
INTERACTION_DIRECTIONS_R0344 = ("RESCUES_ONLY_TOGETHER", "BREAKS_ONLY_TOGETHER", "NOT_DETERMINED")


# R03-45 za: derived output only (never saved; no record, package, checkpoint or digest changes).
# - rollback-check (yuclaw.rollback-check/1): verdict value CANNOT_DETERMINE (no record would be read differently by the target as far as it was
#   observed, but this build declares saved-field tables (ADDITIVE_FIELDS_*) the target's reading was never observed for: an unassessed kind may be
#   present; CLI exit 4, never 0) and the key "evidence" ({assessed_tables, not_assessed_tables, basis}); "target" gains "identity_checked"
#   (NAME_ONLY | CANDIDATE_ID | WHEEL_SHA256). Nothing reads this output back.
ADDITIVE_FIELDS_R0345_ZA = {"rollback-check": ("evidence",), "rollback-check.verdict": ("CANNOT_DETERMINE",), "rollback-check.target": ("identity_checked",),
                            # R03-44 yf (XA-INT-B8b) saved this field without declaring it: a batch record completed by a retry of the stopped attempt
                            # carries "completed_on_retry": true. Declared here. Observed (za evidence): R03-38C..R03-43C read such a batch as published;
                            # R03-21F, R03-35C and R03-37C report it as an interrupted save (rollback-check row BATCH_COMPLETED_SHOWN_INTERRUPTED).
                            "batch": ("completed_on_retry",)}
# R03-45 za end
# R03-52 xs: derived output only (never saved; no record, package, checkpoint or digest changes). rollback-check "target"."identity_checked" gains
# INSTALLED_ENVIRONMENT (--target-venv: the older build identified from the environment's recorded wheel digest and file hashes; a build whose
# reading is not established is ROLLBACK_TARGET, a mismatch with --target ROLLBACK_TARGET_IDENTITY). `installed` gains "identity" (build_identity)
# and, with --expect-wheel, "expect_wheel" {result SAME_WHEEL | NOT_THAT_WHEEL, problems}; exit 5 when not that wheel. Nothing reads either back.
# R03-45 ze: read-time output only (never saved: no record, package, checkpoint, result or digest changes; history never rewritten). Declared
# outside ADDITIVE_FIELDS_* because no stored kind changes (rollback-check assesses saved-field tables only).
# - order §16 (fcontrol.share_reading, derived at read time, never saved): the share reading carried by the funding-plan export gains
#   conversion_case, one of six (fcontrol.CONVERSION_CASES): NO_CONVERSION_REQUESTED | ZERO_ISSUED | CONVERSION_BLOCKED | CONVERSION_TERMS_MISSING |
#   SHARES_UNRESOLVED | SUPPORTED_CONVERSION. conversion_status keeps its five R03-44 codes and meaning (CONVERSION_TERMS_MISSING refines
#   CONVERSION_BLOCKED; SHARES_UNRESOLVED renames SHARE_COUNT_UNKNOWN for display); a reader that ignores the key reads what it read before.
READ_TIME_FIELDS_R0345_ZE = {"funding-plan-export.share_reading": ("conversion_case",)}
# R03-45 ze end


# R03-48 wp (A15.06): refusals of the protected document reader (v9.delta.isolation), French meaning and next action by code
REFUSALS_FR.update({
    "ISOLATION_UNAVAILABLE": "Le lecteur protégé de documents n’a pas pu démarrer sur cet ordinateur ; ce fichier n’a donc pas été lu. Rien n’a été enregistré. Les documents déjà vérifiés restent lisibles.",
    "WORKER_FAILED": "Le lecteur protégé de documents s’est arrêté avant la fin ; rien de ce fichier n’a été utilisé et rien n’a été enregistré.",
    "WORKER_OUTPUT_REJECTED": "Le lecteur protégé de documents a renvoyé un résultat refusé par les contrôles de l’application ; rien n’en a été utilisé et rien n’a été enregistré.",
    "WORKER_CANCELLED": "La lecture de ce fichier a été annulée ; rien n’en a été utilisé et rien n’a été enregistré.",
    "ARCHIVE_LIMIT": "Une partie de cette archive dépasse ce que le lecteur protégé renvoie (refusé, pas tronqué).",
    "EGRESS_LOCK_UNAVAILABLE": "Le verrou des connexions sortantes n’a pas pu être appliqué ; le serveur n’a pas été démarré.",
    "DOCUMENT_TOO_LARGE": "Le fichier dépasse la taille que le lecteur protégé accepte ; il n’a pas été lu (refusé, pas tronqué).",
})
ACTIONS.update({
    "ISOLATION_UNAVAILABLE": {"en": "Read the archived documents you already have, or run this step on a Linux computer or a Mac where AI Protection shows the protected reader as available.",
                              "fr": "Consultez les documents archivés que vous avez déjà, ou faites cette étape sur un ordinateur Linux ou un Mac où Protection IA indique que le lecteur protégé est disponible."},
    "WORKER_FAILED": {"en": "Check that the file is complete and not larger than needed, then try again; a file that keeps failing is not read.",
                      "fr": "Vérifiez que le fichier est complet et pas plus gros que nécessaire, puis réessayez ; un fichier qui échoue toujours n’est pas lu."},
    "WORKER_OUTPUT_REJECTED": {"en": "Keep the file aside and do not rely on it; try again with a fresh copy from its source.",
                               "fr": "Mettez le fichier de côté et ne vous y fiez pas ; réessayez avec une nouvelle copie provenant de sa source."},
    "WORKER_CANCELLED": {"en": "Start the step again when you are ready.", "fr": "Relancez l’étape quand vous serez prêt."},
    "ARCHIVE_LIMIT": {"en": "Split the package or remove the oversized part, then try again.", "fr": "Scindez le dossier ou retirez la partie trop volumineuse, puis réessayez."},
    "EGRESS_LOCK_UNAVAILABLE": {"en": "Start the server without --egress-lock (outbound connections are then not blocked by the system), or use Linux with Landlock (kernel 6.7 or later).",
                                "fr": "Démarrez le serveur sans --egress-lock (les connexions sortantes ne sont alors pas bloquées par le système), ou utilisez Linux avec Landlock (noyau 6.7 ou plus récent)."},
    "DOCUMENT_TOO_LARGE": {"en": "Use a smaller file (for example the single document you need), then try again.", "fr": "Utilisez un fichier plus petit (par exemple le seul document dont vous avez besoin), puis réessayez."},
})


# R03-50 wa: the macOS private start (launcher + sandboxed server; UNVERIFIED_ON_MAC)
REFUSALS_FR.update({
    "MAC_PRIVATE_UNAVAILABLE": "Le démarrage privé sur macOS n’a pas pu être établi et vérifié (bac à sable du serveur ou sa vérification en direct) ; le serveur n’a pas été démarré.",
})
ACTIONS.update({
    "MAC_PRIVATE_UNAVAILABLE": {"en": "Nothing was started. This macOS private start is not yet verified on a Mac. Starting with the default profile and without --egress-lock is "
                                      "your explicit choice: outbound connections of the server are then not blocked by the system (the offline setting is not a network boundary).",
                                "fr": "Rien n’a été démarré. Ce démarrage privé sur macOS n’est pas encore vérifié sur un Mac. Démarrer avec le profil par défaut et sans "
                                      "--egress-lock est un choix explicite de votre part : les connexions sortantes du serveur ne sont alors pas bloquées par le système "
                                      "(le réglage hors ligne n’est pas une frontière réseau)."},
})


# R03-49 wp (order s4): the explicit private profile and the locked-server recalculation
REFUSALS_FR.update({
    "PROFILE_UNKNOWN": "Ce profil de démarrage est inconnu ; rien n’a été démarré.",
    "RECALC_LOCKED": "Non recalculé ici : le verrou de sortie de ce serveur refuse aussi les connexions locales dont LibreOffice a besoin ; LibreOffice n’a pas été lancé.",
    "WB_RETURN_OTHER_PROJECT": "Ce classeur a été exporté depuis un autre projet ; ouvrez-le depuis ce projet. Rien n’a été enregistré.",
})
ACTIONS.update({
    "PROFILE_UNKNOWN": {"en": "Use --profile default (the usual start) or --profile private (offline, loopback only, outbound lock required).",
                        "fr": "Utilisez --profile default (le démarrage habituel) ou --profile private (hors ligne, boucle locale seulement, verrou de sortie obligatoire)."},
    "EGRESS_LOCK_UNAVAILABLE": {"en": "The private profile and --egress-lock need Linux with Landlock (kernel 6.7 or later); nothing was started. Starting with the default profile and without "
                                      "--egress-lock is your explicit choice: outbound connections are then not blocked by the system.",
                                "fr": "Le profil privé et --egress-lock exigent Linux avec Landlock (noyau 6.7 ou plus récent) ; rien n’a été démarré. Démarrer avec le profil par défaut et sans "
                                      "--egress-lock est un choix explicite de votre part : les connexions sortantes ne sont alors pas bloquées par le système."},
    "WB_RETURN_OTHER_PROJECT": {"en": "Open the project named in the message, then inspect this workbook from its Workbook page.",
                                "fr": "Ouvrez le projet nommé dans le message, puis examinez ce classeur depuis sa page Classeur."},
    "RECALC_LOCKED": {"en": "Open the copy in a spreadsheet program to recalculate, or recalculate later from a server started without the lock.",
                      "fr": "Ouvrez la copie dans un tableur pour la recalculer, ou recalculez plus tard depuis un serveur démarré sans le verrou."},
})


# R03-52 xp (XP-SRV-WRITE-01): the Linux locked start's file-write limit
REFUSALS_FR.update({
    "WRITE_LIMIT_UNAVAILABLE": "La limite d’écriture des fichiers de ce serveur n’a pas pu être appliquée ou vérifiée ; le serveur n’a pas été démarré.",
})
ACTIONS.update({
    "WRITE_LIMIT_UNAVAILABLE": {"en": "Nothing was started. Start the locked server with the start command (python3 -m v9.delta start <folder> --profile private) on Linux "
                                      "with Landlock, from a workspace folder that is not a system folder, not your home folder itself and does not contain the installed program. "
                                      "Starting with the default profile and without --egress-lock is your explicit choice: writes and outbound connections are then not limited by the system.",
                                "fr": "Rien n’a été démarré. Démarrez le serveur verrouillé avec la commande de démarrage (python3 -m v9.delta start <dossier> --profile private) sous Linux "
                                      "avec Landlock, depuis un dossier d’espace de travail qui n’est ni un dossier système, ni votre dossier personnel lui-même, et qui ne contient pas le programme installé. "
                                      "Démarrer avec le profil par défaut et sans --egress-lock est un choix explicite de votre part : les écritures et les connexions sortantes ne sont alors pas limitées par le système."},
})
