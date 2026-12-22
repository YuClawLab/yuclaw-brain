"""Executable financial thesis over a financing CASE (V10 R03 C1–C4). Deterministic Decimal arithmetic; no model, no network.

A thesis SPEC is a typed, serializable condition bound to one case version (entity, currency, unit, periods, digest):

  funds_cover     cash available for operations at EVERY period end from `from` to `through` satisfies `operator threshold`
                  (the cash floor). Restricted pools count only through eligible, authorized releases computed by the case
                  engine (workspace.run); a later release can never repair an earlier period's shortfall.
  cash_per_share  cash available for operations at the end of `through` ÷ shares at that period end (the scenario's own
                  issuance and conversions, net of capped-call offsets) satisfies `operator threshold`.

Financing policy: NO_NEW_FINANCING_INFLOWS is the only supported policy — the engine never adds borrowing, equity
proceeds, rollover or unrestricted release that the scenario does not state. Negative results are an unmet funding
requirement, not a negative bank balance.

Every assumption leaf carries an origin (SOURCE / DERIVED / ASSUMPTION / CUSTOMER_INPUT); approvals never live in a spec.
Results are HOLDS_IN_TESTED_CASES, COUNTEREXAMPLE_FOUND or UNRESOLVED and always state the tested domain; nothing here
is a probability, a price target or a claim that a finite-domain result holds universally.
Draft text can PROPOSE a spec through a small fixed grammar; no prompt-generated code is ever run."""
from __future__ import annotations

import contextlib

import copy
import fcntl
import itertools
import json
import pathlib
import re
from contextlib import contextmanager
from decimal import Decimal as D, InvalidOperation, localcontext

from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts, validate_root

SPEC_SCHEMA = "yuclaw.thesis.spec/1"
SPEC_SCHEMA_EXACT = "yuclaw.thesis.spec/2"      # R03-32 W01: spec/1 + the exact calculation contract for the payment-date check (dated plan under
                                                # yuclaw.fplan-semantics/4; checkpoint arithmetic exact). New questions only; older readers refuse it.
                                                # The annual period engine (financing case run) keeps its recorded 6-decimal semantics in both.
SPEC_SCHEMA_FULL = "yuclaw.thesis.spec/3"       # R03-33 W01: the FULL exact contract (yuclaw.calc-precision/exact-2): the annual financing-case engine, its
                                                # margins, release timing, the payment-date allocation and check, explanations, search witnesses, the reverse
                                                # solve, minimal sets, research queue, revision comparisons and saved results are exact (rationals 'p/q' when
                                                # non-terminating). New authored questions; migration only by an explicit preview + new version; older readers refuse it.
SPEC_SCHEMA_SHARES = "yuclaw.thesis.spec/4"     # R03-37 W01: spec/3 + conversion shares counted in the case's own share scale; used only for a per-share question on
                                                # a case with convertible debt that states money and shares in different scales. Earlier readers refuse it.
FULL_SCHEMAS = (SPEC_SCHEMA_FULL, SPEC_SCHEMA_SHARES)
SPEC_SCHEMAS = (SPEC_SCHEMA, SPEC_SCHEMA_EXACT) + FULL_SCHEMAS
CONTRACTS = {SPEC_SCHEMA: "LEGACY", SPEC_SCHEMA_EXACT: "DATED_ONLY_EXACT", SPEC_SCHEMA_FULL: "FULL_EXACT", SPEC_SCHEMA_SHARES: "FULL_EXACT"}
CONTRACT_LIMITS = {"LEGACY": "annual period engine and payment-date check use the recorded 6-decimal semantics (one dollar in USD millions)",
                   "DATED_ONLY_EXACT": "the payment-date check is exact, but the annual period engine that feeds it (and every period margin) uses the recorded 6-decimal semantics",
                   "FULL_EXACT": "every amount, margin and decision is exact (no rounding); a value with no terminating decimal is kept as an exact fraction p/q"}
CONTRACT_LIMITS_FR = {"LEGACY": "le calcul annuel par période et le contrôle à la date de paiement utilisent la sémantique enregistrée à 6 décimales (un dollar en millions de USD)",
                      "DATED_ONLY_EXACT": "le contrôle à la date de paiement est exact, mais le calcul annuel par période qui l’alimente (et chaque marge de période) utilise la sémantique enregistrée à 6 décimales",
                      "FULL_EXACT": "chaque montant, marge et décision est exact (aucun arrondi) ; une valeur sans décimale finie est conservée comme fraction exacte p/q"}


def spec_exact(spec: dict) -> bool:
    """The payment-date check is exact (spec/2 dated-only, spec/3 full)."""
    return spec.get("schema") in (SPEC_SCHEMA_EXACT,) + FULL_SCHEMAS


def spec_full(spec: dict) -> bool:
    """R03-33: the full exact contract (annual engine and every connected consumer)."""
    return isinstance(spec, dict) and spec.get("schema") in FULL_SCHEMAS


def contract_of(spec: dict) -> str:
    return CONTRACTS.get((spec or {}).get("schema"), "UNSUPPORTED")


def contract_ctx(spec: dict):
    """The calculation context of a question: exact_full() for spec/3 (unless already active); a recorded spec/1 or spec/2 question evaluated
    inside a full exact block returns to its own recorded rules (workspace.legacy_calc); otherwise a no-op (legacy unchanged)."""
    if spec_full(spec):
        return w.exact_full() if not w.full_active() else contextlib.nullcontext()
    return w.legacy_calc() if w.full_active() else contextlib.nullcontext()


def _by_contract(fn):
    """Run fn(spec, ...) under its question's calculation contract."""
    import functools

    @functools.wraps(fn)
    def inner(spec, *a, **k):
        with contract_ctx(spec):
            return fn(spec, *a, **k)
    return inner
RESULT_SCHEMA = "yuclaw.thesis.result/1"
TEMPLATES = ("funds_cover", "cash_per_share")
OPERATORS = (">=", ">")
POLICIES = ("NO_NEW_FINANCING_INFLOWS",)
SHARE_BASES = ("scenario_period_end",)
ORIGINS = ("SOURCE", "DERIVED", "ASSUMPTION", "CUSTOMER_INPUT")
OPS = ("set", "add")
MAX_EVALUATIONS = 5000
MAX_ALTERNATIVES = 10
HOLDS, FAILS, UNRESOLVED = "HOLDS", "FAILS", "UNRESOLVED"
RUN_HOLDS, RUN_CX, RUN_UNRES = "HOLDS_IN_TESTED_CASES", "COUNTEREXAMPLE_FOUND", "UNRESOLVED"
LIMITS = ("Results hold only for the enumerated cases and stated assumptions; nothing is claimed between grid points or outside the domain.",
          "Counts of passing cases are not probabilities.",
          "Annual periods: a year-end figure does not establish solvency within the year.",
          "Minimal change sets are inclusion-minimal among the SUPPLIED alternatives only — not the nearest, most likely or only failure.",
          "Scenario impact on the selected case is not expected value of information, accuracy or a probability.")


def _num(x, field) -> D:
    if isinstance(x, bool) or isinstance(x, float):
        raise DeltaRefusal("THESIS_INPUT", f"{field}: give an exact decimal string, not {type(x).__name__}")
    if w.full_active():                                                           # R03-33: exact rational under the full contract ('p/q' accepted)
        try:
            return w.q(x)
        except (DeltaRefusal, InvalidOperation, ValueError, ZeroDivisionError):
            raise DeltaRefusal("THESIS_INPUT", f"{field}: not a number") from None
    try:
        v = D(str(x).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        raise DeltaRefusal("THESIS_INPUT", f"{field}: not a number") from None
    if not v.is_finite():
        raise DeltaRefusal("THESIS_INPUT", f"{field}: not finite")
    return v


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def spec_digest(spec: dict) -> str:
    """Digest of a spec's content. R03-33: a spec/3 (full exact) question's digest is bound to its contract, so a reader that does not
    implement spec/3 cannot reproduce it and refuses the record on load (store, bundle and package) before any route can answer it.
    spec/1 and spec/2 digests are unchanged."""
    body = {k: v for k, v in spec.items() if k not in ("spec_digest",)}
    if spec.get("schema") in FULL_SCHEMAS:
        return w.digest({"contract": spec["schema"], "precision": w.PRECISION_FULL, "spec": body})
    return w.digest(body)


def case_unit(case: dict) -> tuple[str, str]:
    """('USD', 'USD millions') from a case unit string such as 'USD millions; million shares'."""
    money = (case.get("unit") or "").split(";")[0].strip()
    m = re.fullmatch(r"([A-Z]{3}) (millions|thousands|units)", money)
    if not m:
        raise DeltaRefusal("CASE", f"case unit '{case.get('unit')}' has no currency and scale")
    return m.group(1), money


# ---------------------------------------------------------------- assumption paths

def _get(a: dict, path: str):
    cur = a
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _set(a: dict, path: str, value):
    parts = path.split("."); cur = a
    for part in parts[:-1]:
        nxt = cur.get(part)
        if nxt is None:
            nxt = cur[part] = {}
        if not isinstance(nxt, dict):
            raise DeltaRefusal("THESIS_INPUT", f"{path}: {part} is not a mapping")
        cur = nxt
    cur[parts[-1]] = value


def _leaves(a, prefix=""):
    if isinstance(a, dict):
        for k, v in a.items():
            yield from _leaves(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(a, list):
        yield prefix, a                                   # transfers: one leaf (the whole list)
    else:
        yield prefix, a


def apply_change(a: dict, change: dict) -> dict:
    """change = {op: set|add, paths: [...], value}. 'add' needs a present numeric base (a missing input is never 0)."""
    out = copy.deepcopy(a)
    if out.get("_contract") == w.PRECISION_FULL and not w.full_active():         # R03-33: assumptions of a spec/3 question carry their contract
        with w.exact_full():
            return apply_change(out, change)
    if change.get("op") not in OPS:
        raise DeltaRefusal("THESIS_INPUT", f"unsupported change operation {change.get('op')!r}")
    for p in change["paths"]:
        if change["op"] == "set":
            v = change["value"]
            _set(out, p, v if isinstance(v, (bool, list, dict)) or v is None else str(v))
        else:
            cur = _get(out, p)
            if cur is None:
                raise DeltaRefusal("THESIS_INPUT", f"{p}: 'add' needs an existing value (a missing input is not zero)")
            _set(out, p, w.s(_num(cur, p) + _num(change["value"], p)))
    return out


# ---------------------------------------------------------------- spec validation

def _origin_for(spec: dict, path: str):
    best = None
    for o in spec.get("origins", []):
        op = o.get("path", "")
        if path == op or path.startswith(op + "."):
            if best is None or len(op) > len(best["path"]):
                best = o
    return best


def _maturity_reasons(spec: dict, case: dict, singles: list) -> list:
    """Principal placed after the thesis window on an UNKNOWN or ASSUMED maturity (obligation `maturity.status` UNKNOWN /
    ASSUMED, or a basis that declares the placement an ASSUMPTION) must be covered by an open research question in the
    spec (`covers_obligation`, or the unknown id named in the basis). Otherwise an undated debt would silently default to
    'after the window' and never be tested. Sourced maturity tables and contract dates pass."""
    th = spec.get("through")
    order = [p["key"] for p in case.get("periods", [])]
    if th not in order:
        return []
    out = []
    for ob in case.get("obligations", []):
        later = [k for k, v in (ob.get("schedule") or {}).items() if (k not in order or order.index(k) > order.index(th)) and _num(v, "principal") != 0]
        status = (ob.get("maturity") or {}).get("status") if isinstance(ob.get("maturity"), dict) else None
        assumed = status in ("UNKNOWN", "ASSUMED") or "ASSUMPTION" in str(ob.get("basis", ""))
        if not later or not assumed:
            continue
        covered = [u["id"] for u in spec.get("unknowns", []) if u.get("covers_obligation") == ob.get("key") or (u.get("id") and u["id"] in str(ob.get("basis", "")))]
        if not covered:
            out.append(f"UNKNOWN_MATURITY_OUTSIDE_WINDOW: obligation {ob.get('key')!r} has principal in {', '.join(later)} after the window on an unknown or assumed maturity, and no open research question covers it")
    return out


def validate(spec: dict, case: dict) -> dict:
    """Refuse anything the engine cannot evaluate faithfully. Returns a normalized copy (never mutates `spec`)."""
    reasons = []
    from v9.delta.contracts import require_supported
    require_supported("thesis.spec", spec.get("schema"), "this saved question")          # R03-39 W06: a later version is named as such, before anything is evaluated
    if spec.get("schema") not in SPEC_SCHEMAS:
        raise DeltaRefusal("THESIS_SPEC", "not a thesis specification")
    if spec.get("template") not in TEMPLATES:
        raise DeltaRefusal("THESIS_UNSUPPORTED_TEMPLATE", f"template {spec.get('template')!r} is not supported (supported: {', '.join(TEMPLATES)})")
    if spec.get("operator") not in OPERATORS:
        raise DeltaRefusal("THESIS_UNSUPPORTED_OPERATOR", f"operator {spec.get('operator')!r} is not supported (supported: {', '.join(OPERATORS)})")
    if spec.get("entity") != case.get("entity"):
        reasons.append(f"ENTITY_MISMATCH: spec {spec.get('entity')!r} vs case {case.get('entity')!r}")
    ccy, unit = case_unit(case)
    if spec.get("currency") != ccy:
        reasons.append(f"CURRENCY_MISMATCH: spec {spec.get('currency')!r} vs case {ccy!r}")
    if spec.get("unit") != unit:
        reasons.append(f"UNIT_MISMATCH: spec {spec.get('unit')!r} vs case {unit!r}")
    bind = spec.get("case") or {}
    if bind.get("digest") != w.digest(case) or bind.get("version") != case.get("version"):
        reasons.append(f"STALE_CASE: spec bound to case v{bind.get('version')} {str(bind.get('digest'))[:12]}, given v{case.get('version')} {w.digest(case)[:12]} (rebind creates a new spec version)")
    if spec.get("financing_policy") not in POLICIES:
        reasons.append(f"UNSUPPORTED_FINANCING_POLICY: {spec.get('financing_policy')!r} (supported: {', '.join(POLICIES)})")
    if spec["template"] == "cash_per_share" and spec.get("share_basis") not in SHARE_BASES:
        reasons.append(f"UNSUPPORTED_SHARE_BASIS: {spec.get('share_basis')!r}")
    singles = [p["key"] for p in case["periods"] if p["from"] == p.get("to", p["from"]) and p["key"] in case.get("window_choices", case["window_years"])]
    fr, th = spec.get("from"), spec.get("through")
    if fr not in singles or th not in singles or singles.index(th) < singles.index(fr):
        reasons.append(f"PERIOD_MISMATCH: from {fr!r} through {th!r} must be single-year periods of the case ({', '.join(singles)}) in order")
    try:
        _num(spec.get("threshold"), "threshold")
    except DeltaRefusal as exc:
        reasons.append(f"THRESHOLD: {exc}")
    base = spec.get("base") or {}
    for k in ("window_start", "window_end", "min_liquidity", "target_per_share"):
        if k in base:
            reasons.append(f"BASE_CONFLICT: {k} is set by the thesis (from / through / threshold), not by the base scenario")
    for o in spec.get("origins", []):
        if o.get("origin") not in ORIGINS:
            reasons.append(f"ORIGIN: {o.get('path')}: origin must be one of {', '.join(ORIGINS)}")
        if o.get("approved") or o.get("owner_approved"):
            reasons.append(f"APPROVAL_NOT_IN_SPEC: {o.get('path')}: approvals are owner actions recorded elsewhere, never in a thesis")
        if o.get("origin") == "SOURCE" and not (o.get("ref") and o.get("as_of")):
            reasons.append(f"ORIGIN: {o.get('path')}: a SOURCE origin needs ref and as_of")
        if o.get("origin") == "ASSUMPTION" and not o.get("note"):
            reasons.append(f"ORIGIN: {o.get('path')}: an ASSUMPTION needs a note saying what it assumes")
    for path, _ in _leaves(base):
        if _origin_for(spec, path) is None:
            reasons.append(f"MISSING_ORIGIN: {path}")
    dom = spec.get("domain") or {}
    names = set()
    for ax in dom.get("axes", []):
        if ax.get("name") in names:
            reasons.append(f"DOMAIN: duplicate axis {ax.get('name')}")
        names.add(ax.get("name"))
        if ax.get("op") not in OPS or not ax.get("paths"):
            reasons.append(f"DOMAIN: {ax.get('name')}: op must be set/add with at least one path")
        if not ax.get("origin"):
            reasons.append(f"DOMAIN: {ax.get('name')}: state the origin of the range")
        b = ax.get("bounds")
        for v in ax.get("values", []):
            if b is not None:
                try:
                    if not (_num(b[0], "bound") <= _num(v, ax["name"]) <= _num(b[1], "bound")):
                        reasons.append(f"OUT_OF_DOMAIN: {ax['name']} value {v} outside declared bounds [{b[0]}, {b[1]}] ({ax.get('rule', '')})")
                except DeltaRefusal as exc:
                    reasons.append(f"DOMAIN: {exc}")
    reasons += _maturity_reasons(spec, case, singles)
    for cp in spec.get("checkpoints") or []:                                   # R03-28 W03: dated receipts of a payment-date question
        if "receipts" in cp:
            reasons += receipt_problems(spec, cp, case) + order_problems(cp)          # R03-29 W01: and its stated same-day order
    if int(dom.get("max_evaluations", 0) or 0) > MAX_EVALUATIONS:
        reasons.append(f"DOMAIN: max_evaluations above the hard cap {MAX_EVALUATIONS}")
    if len(spec.get("alternatives", [])) > MAX_ALTERNATIVES:
        reasons.append(f"ALTERNATIVES: at most {MAX_ALTERNATIVES} supplied alternatives")
    if reasons:
        raise DeltaRefusal("THESIS_SPEC", "; ".join(reasons))
    return spec


def engine_assumptions(spec: dict, base: dict | None = None) -> dict:
    a = copy.deepcopy(spec["base"] if base is None else base)
    a["window_start"], a["window_end"] = spec["from"], spec["through"]
    if spec_full(spec):
        a["_contract"] = w.PRECISION_FULL                                        # R03-33: workspace.run / apply_change follow the question's contract
    return a


# ---------------------------------------------------------------- formula + display

def formula(spec: dict, lang="en") -> str:
    op = spec["operator"]
    if spec["template"] == "funds_cover":
        if lang == "fr":
            return (f"Pour chaque fin d'exercice de {spec['from']} à {spec['through']} : trésorerie disponible pour l'exploitation = ouverture "
                    f"+ trésorerie d'exploitation − investissements non financés par des fonds de projet admissibles − intérêts − principal non payé par "
                    f"la réserve propre de l'instrument ± transferts autorisés {op} {spec['threshold']} ({spec['unit']}). Aucun financement nouveau.")
        return (f"For every year-end {spec['from']}–{spec['through']}: cash available for operations = opening + operating cash − capex not paid from "
                f"eligible project funds − cash interest − principal not paid from the instrument's own debt-service reserve ± permitted transfers "
                f"{op} {spec['threshold']} ({spec['unit']}). No new financing inflows.")
    if lang == "fr":
        return (f"Fin {spec['through']} : trésorerie disponible pour l'exploitation ÷ actions en fin de période (émissions et conversions du scénario, "
                f"net de l'effet des capped calls) {op} {spec['threshold']} {spec['currency']} par action.")
    return (f"End of {spec['through']}: cash available for operations ÷ shares at that period end (the scenario's issuance and conversions, net of "
            f"capped-call offsets) {op} {spec['threshold']} {spec['currency']} per share.")


# ---------------------------------------------------------------- evaluation

def _cmp(v: D, op: str, thr: D) -> bool:
    return v >= thr if op == ">=" else v > thr


# ---------------------------------------------------------------- release conditions (contract gates on restricted cash)

RELEASE_KINDS = ("PROJECT_COST", "REMAINDER_RELEASE", "DSRA_EXCESS", "NO_RELEASE")
PREREQ_OBSERVED = ("MET", "UNMET", "UNKNOWN")


def _period_end(case: dict, key: str):
    p = next((x for x in case.get("periods", []) if x["key"] == key), {})
    if p.get("end"):
        return p["end"]
    m = re.match(r"^(\d{4})(Q4|H2|R)?$", str(key))
    return f"{m.group(1)}-12-31" if m else None


def _add_days(d: str, n: int) -> str:
    import datetime as _dt
    return (_dt.date.fromisoformat(d) + _dt.timedelta(days=int(n))).isoformat()


def _check_condition(c: dict, assumed: dict, period_end) -> dict:
    """Prerequisites are evaluated from the case's OBSERVED status; a scenario may assume one met (visible, never a fact).
    The effective time is the clause's start, or an event date (assumed in the scenario) plus a contractual lag."""
    rows = []
    for p in c.get("prerequisites", []):
        av = (assumed.get(c["id"]) or {}).get(p["id"]) or {}
        st = "MET" if p["observed"] == "MET" else ("ASSUMED_MET" if av.get("met") is True else p["observed"])
        rows.append({"id": p["id"], "text": p["text"], "observed": p["observed"], "status": st, "assumed_date": av.get("date"), "resolves_with": p.get("resolves_with")})
    eff = c.get("effective") or {}; eff_date = eff.get("from")
    if eff.get("after_prerequisite"):
        ev = next((r for r in rows if r["id"] == eff["after_prerequisite"]), None)
        eff_date = _add_days(ev["assumed_date"], eff.get("lag_days", 0)) if ev and ev["status"] in ("MET", "ASSUMED_MET") and ev.get("assumed_date") else None
    bad = next((r for r in rows if r["status"] not in ("MET", "ASSUMED_MET")), None)
    if c["kind"] == "NO_RELEASE":
        status = "BLOCKED_NO_RELEASE"
    elif bad:
        status = "BLOCKED_UNMET" if bad["status"] == "UNMET" else "BLOCKED_UNKNOWN"
    elif eff.get("after_prerequisite") and eff_date is None:
        status = "BLOCKED_UNKNOWN"; bad = {"id": eff["after_prerequisite"], "text": "event date not stated (the scenario must assume one)", "status": "UNKNOWN"}
    elif period_end is None or (eff_date and eff_date > period_end):
        status = "BLOCKED_NOT_YET_EFFECTIVE"
    else:
        status = "ELIGIBLE_UNDER_ASSUMPTION" if any(r["status"] == "ASSUMED_MET" for r in rows) else "ELIGIBLE"
    return {"status": status, "prerequisites": rows, "binding": bad, "effective_from": eff_date}


def _dated_payments(case: dict, a: dict, y: str, exact: bool = False) -> list:
    """Principal with a contractual date inside period y: a holder put (scenario put fraction) or a stated maturity.
    R03-32: exact=True (a spec/2 question being built) writes the amounts exactly; the annual engine keeps its recorded 6 decimals."""
    out = []; ws = w.exact_str if exact else w.s
    for ob in case.get("obligations", []):
        frac = _num((((a.get("issues") or {}).get(ob["key"]) or {}).get("put_fraction") or "0"), "put_fraction")
        if ob.get("put_date") and str(ob["put_date"]).startswith(y[:4]) and frac > 0 and ob.get("principal"):
            out.append({"date": ob["put_date"], "label": f"{ob['key']} put", "amount": ws(_num(ob["principal"], "principal") * frac)})
        elif isinstance(ob.get("maturity"), str) and ob["maturity"].startswith(y[:4]) and ob.get("principal") and frac < 1:
            out.append({"date": ob["maturity"], "label": f"{ob['key']} maturity", "amount": ws(_num(ob["principal"], "principal") * (1 - frac))})
    return sorted(out, key=lambda r: r["date"])


def release_timing(case: dict, a: dict, res: dict, gates: list) -> list:
    """A release effective inside a period cannot pay what falls due before it. For every period with an allowed release
    to operations effective after 1 Jan and a dated principal payment before that date, check cash at each dated payment:
    cash = previous period-end operations cash + elapsed share of the period's other net flows (linear: an ASSUMPTION)
    − dated payments due by then + releases effective by then. A later surplus never cures an earlier date."""
    import datetime as _dt
    out = []; NUM = w.num if w.full_active() else D                                # R03-33: exact rationals under spec/3 (the day fraction is days/n exactly)
    rel = [g for g in gates if g["kind"] == "release_to_unrestricted" and g["allowed"] != "0" and g.get("effective_from")]
    for y in sorted({g["period"] for g in rel}):
        if not re.match(r"^\d{4}$", y):
            continue
        acc = (res.get("accounts") or {}).get("by_year", {}).get(y)
        if not acc:
            continue
        ops = next(x["key"] for x in case["accounts"] if x["kind"] == "unrestricted")
        o0, o1 = NUM(acc["open"][ops]), NUM(acc["close"][ops]); T_ = NUM(acc["transfers"].get(ops, "0"))
        dated = _dated_payments(case, a, y); P = sum((NUM(d["amount"]) for d in dated), NUM(0))
        rels = [(g["effective_from"], NUM(g["allowed"])) for g in rel if g["period"] == y]
        if not dated or all(e <= dated[0]["date"] for e, _ in rels):
            continue
        undated = o1 - o0 - T_ + P                                      # everything else that moved operations cash in y
        y0 = _dt.date(int(y), 1, 1); n = (_dt.date(int(y), 12, 31) - y0).days + 1
        for d in dated:
            f = NUM((_dt.date.fromisoformat(d["date"]) - y0).days + 1) / NUM(n)
            due = sum((NUM(x["amount"]) for x in dated if x["date"] <= d["date"]), NUM(0)); got = sum((v for e, v in rels if e <= d["date"]), NUM(0))
            cash = o0 + f * undated - due + got
            out.append({"id": f"{y}@{d['date']}", "period": y, "date": d["date"], "payment": d["label"], "amount": d["amount"], "cash_at": w.s(cash),
                        "releases_effective_by_then": w.s(got), "releases_later": [{"effective_from": e, "amount": w.s(v)} for e, v in rels if e > d["date"]],
                        "allocation": "linear share of the period's other net flows (assumption)"} | ({"fraction": w.s(f)} if w.full_active() else {}))
    return out


def gate_releases(spec: dict, case: dict, a: dict):
    """Apply the case's typed release conditions to the scenario BEFORE the cash engine runs. A project-account release
    needs a PROJECT_COST clause for that account with every prerequisite met (observed) or visibly assumed; a transfer from
    a reserved account to the unrestricted account needs a REMAINDER_RELEASE / DSRA_EXCESS clause and an effective date no
    later than the period end. Anything else is reduced to zero and reported, so the payment falls on operations.
    Allocations between reserved accounts are scenario allocations, never observed balances. Cases without release
    conditions are unchanged."""
    a = copy.deepcopy(a); assumed = a.pop("release_assumptions", None) or {}
    conds = case.get("release_conditions") or []
    known = {c["id"]: {p["id"] for p in c.get("prerequisites", [])} for c in conds}
    for cid, pre in assumed.items():                        # a typo must not silently assume nothing
        if cid not in known or set(pre) - known[cid]:
            raise DeltaRefusal("THESIS_RELEASE", f"release_assumptions: unknown condition or prerequisite {cid}: {sorted(set(pre) - known.get(cid, set()))}")
        for pid, v in pre.items():
            if not isinstance(v, dict) or set(v) - {"met", "date"} or v.get("met") not in (True, False):
                raise DeltaRefusal("THESIS_RELEASE", f"release_assumptions.{cid}.{pid}: give {{met: true|false, date?}}")
    if not conds:
        return a, []
    kind = {x["key"]: x["kind"] for x in case["accounts"]}; ops = next(k for k, v in kind.items() if v == "unrestricted")
    gated = {c["account"] for c in conds}; first_proj = next((k for k in kind if kind[k] == "project"), None)
    out = []
    pr = a.get("project_release") or {}
    per = {k: dict(v) for k, v in pr.items() if isinstance(v, dict)}
    flat = {k: v for k, v in pr.items() if not isinstance(v, dict)}
    if flat and first_proj:
        per.setdefault(first_proj, {}).update(flat)
    for acct, years in per.items():
        if acct not in gated:
            continue
        for y, amt in list(years.items()):
            if _num(amt, "release") <= 0:
                continue
            cands = sorted((c for c in conds if c["account"] == acct and c["kind"] in ("PROJECT_COST", "NO_RELEASE")), key=lambda c: c["kind"] != "PROJECT_COST")
            chk = _check_condition(cands[0], assumed, _period_end(case, y)) if cands else {"status": "BLOCKED_NO_CLAUSE", "prerequisites": [], "binding": None, "effective_from": None}
            ok = chk["status"] in ("ELIGIBLE", "ELIGIBLE_UNDER_ASSUMPTION")
            out.append({"kind": "project_release", "account": acct, "period": y, "requested": str(amt), "allowed": str(amt) if ok else "0", "condition": cands[0]["id"] if cands else None,
                        "clause": cands[0]["clause"] if cands else None, "affected_payment": {"en": f"capex {y} eligible for {acct}", "fr": f"investissements {y} admissibles pour {acct}"}, **chk})
            if not ok:
                years[y] = "0"
    if per:
        a["project_release"] = per
    keep = []
    for x in a.get("transfers") or []:
        src, dst = x.get("from"), x.get("to")
        if src in gated and dst == ops:
            want = "DSRA_EXCESS" if kind.get(src) == "debt_service" else "REMAINDER_RELEASE"
            cands = [c for c in conds if c["account"] == src and c["kind"] in (want, "NO_RELEASE")]
            chk = _check_condition(cands[0], assumed, _period_end(case, str(x["year"]))) if cands else {"status": "BLOCKED_NO_CLAUSE", "prerequisites": [], "binding": None, "effective_from": None}
            ok = chk["status"] in ("ELIGIBLE", "ELIGIBLE_UNDER_ASSUMPTION")
            out.append({"kind": "release_to_unrestricted", "account": src, "period": str(x["year"]), "requested": str(x["amount"]), "allowed": str(x["amount"]) if ok else "0",
                        "condition": cands[0]["id"] if cands else None, "clause": cands[0]["clause"] if cands else None,
                        "affected_payment": {"en": f"obligations paid from operations in {x['year']}", "fr": f"obligations payées par l'exploitation en {x['year']}"}, **chk})
            if ok:
                keep.append(x)
        else:
            if kind.get(src) == "other_reserved" and kind.get(dst) in ("project", "debt_service"):
                out.append({"kind": "allocation", "account": dst, "period": str(x["year"]), "requested": str(x["amount"]), "allowed": str(x["amount"]), "status": "SCENARIO_ALLOCATION",
                            "note": {"en": "an account allocation in the scenario, not an observed balance", "fr": "une répartition de scénario, pas un solde observé"}, "prerequisites": [], "binding": None})
            keep.append(x)
    if "transfers" in a:
        a["transfers"] = keep
    return a, out


@_by_contract
def evaluate(spec: dict, case: dict, assumptions: dict) -> dict:
    """One case. Returns status HOLDS / FAILS / UNRESOLVED, per-period margins, the binding period and the engine digest.
    Typed release conditions gate restricted-cash releases first (see gate_releases)."""
    assumptions, gates = gate_releases(spec, case, assumptions)
    for cp in spec.get("checkpoints") or []:                                   # R03-28 W03: a counted dated receipt is cash of its period (period-end rows)
        for r_ in counted_receipts(cp):
            assumptions = apply_change(assumptions, {"op": "add", "paths": [f"operating_cash.{cp['period']}"], "value": r_["amount"]})
    res = w.run(case, assumptions, scales=w.SCALE_CHECKED if spec.get("schema") == SPEC_SCHEMA_SHARES else w.TYPED_BY_CALLER)                     # R03-36: this function applies (or refuses) the typed scales itself
    full = w.full_active(); P = w.num if full else D                            # R03-33: exact-2 reads every engine value as an exact rational
    thr = _num(spec["threshold"], "threshold"); op = spec["operator"]
    years = [y for y in res["window"] if spec["from"] <= y <= spec["through"]]
    rows = []; missing = []
    with localcontext() as ctx:
        if not full:
            ctx.prec = w.PREC
        if spec["template"] == "funds_cover":
            for y in years:
                wf = res["waterfall"][y]; v = wf.get("closing_usable_cash")
                if v is None:
                    missing += wf.get("closing_missing") or wf.get("missing") or ["closing cash"]
                    rows.append({"period": y, "value": None, "margin": None, "holds": None}); continue
                m = P(v) - thr
                rows.append({"period": y, "value": v, "margin": w.s(m), "holds": _cmp(P(v), op, thr)})
        else:
            y = spec["through"]; wf = res["waterfall"][y]; v = wf.get("closing_usable_cash"); sh = wf.get("shares_period_end")
            sc = share_scale(case, spec) if full else (1, 1)
            cv = full and conversion_scale_conflict(case, res, y)                        # R03-36: the share count itself mixes two scales
            if v is None or sh is None or P(sh) == 0 or sc is None or cv:                 # R0327-SHARES-01: a zero or missing share count gives no ratio
                missing += (wf.get("closing_missing") or ["closing cash"]) if v is None else ([CONVERSION_SCALE] if cv else ["shares at period end"] if sc is not None else ["SHARE_SCALE_UNKNOWN: the case unit does not state the money and share scales"])
                rows.append({"period": y, "value": None, "margin": None, "holds": None})
            else:
                cps = (P(v) * sc[0]) / (P(sh) * sc[1]) if full else D(v) / D(sh)         # R03-33: per share = cash x money scale / (shares x share scale), exact
                rows.append({"period": y, "value": w.s(cps), "cash": v, "shares": sh, "margin": w.s(cps - thr), "holds": _cmp(cps, op, thr)} | ({"scale": {"money": str(sc[0]), "shares": str(sc[1])}} if full else {}))
    for g in gates:                                        # what the engine actually applied (eligibility, balance and caps)
        if g["kind"] == "project_release":
            g["applied"] = (((res.get("accounts") or {}).get("by_year", {}).get(g["period"]) or {}).get("applied") or {}).get(g["account"], "0")
            g["paid_by_operations_instead"] = w.s(P(g["requested"]) - P(g["applied"]))
    rt = release_timing(case, assumptions, res, gates) if gates and spec["template"] == "funds_cover" else []
    for r_ in rt:
        r_["margin"] = w.s(P(r_["cash_at"]) - thr); r_["holds"] = _cmp(P(r_["cash_at"]), op, thr)
        rows.append({"period": r_["id"], "value": r_["cash_at"], "margin": r_["margin"], "holds": r_["holds"], "checkpoint": True, "release_timing": True})
    cps_ = checkpoints(spec, res, thr, op) if spec.get("checkpoints") and spec["template"] == "funds_cover" else []
    for c_ in cps_:
        rows.append({"period": c_["id"], "value": c_["cash_at"], "margin": c_["margin"], "holds": c_["holds"], "checkpoint": True})
        if c_["holds"] is None and c_.get("dated"):                            # R03-28 W03: why the payment-date answer is open
            missing.append(f'payment-date check {c_["id"]}: {c_["dated"]["state"]}' + (f' ({c_["dated"].get("reason")})' if c_["dated"].get("reason") else ""))
    if any(r["holds"] is None for r in rows):
        status = UNRESOLVED
    else:
        status = HOLDS if all(r["holds"] for r in rows) else FAILS
    known = [r for r in rows if r["margin"] is not None]
    first_fail = next((r["period"] for r in rows if r["holds"] is False), None)
    binding = first_fail or (min(known, key=lambda r: (P(r["margin"]), r["period"]))["period"] if known else None)
    out = {"status": status, "periods": rows, "checkpoints": cps_, "first_failure": first_fail, "binding_period": binding,
           "binding_margin": next((r["margin"] for r in rows if r["period"] == binding), None),
           "missing": list(dict.fromkeys(missing)), "result_digest": res["result_digest"], "release_gates": gates, "release_timing": rt, "_res": res}
    if full:
        out["precision"] = w.PRECISION_FULL; out["contract"] = "FULL_EXACT"
    return out


MONEY_SCALES, SHARE_SCALES = w.MONEY_SCALES, w.SHARE_SCALES
CONVERSION_SCALE = "CONVERSION_SHARE_SCALE: the case states money and shares in different scales, so shares issued on conversion cannot be added to its share count"


def conversion_scale_conflict(case: dict, res: dict, year: str) -> bool:
    """R03-36: the annual engine counts conversion shares in the money scale. In a case whose scales differ, a share count that includes
    them (up to `year`) is wrong, so no per-share value may be read from it."""
    if w.case_scales(case)["state"] == "MATCHED" or res.get("dimensions"):              # R03-37: a spec/4 result already counts them in the share scale
        return False
    ks = [p["key"] for p in case["periods"]]; upto = set(ks[:ks.index(year) + 1])
    return any(i["conversion_period"] in upto and w.num(i["share_settled_shares"]) != 0 for i in res["issues"])


def scale_limited(spec: dict, case: dict) -> str | None:
    """R03-36: why a recorded (spec/1 or spec/2) per-share answer is not a valid current answer, or None. Its recorded arithmetic divides
    cash by shares without converting scales; spec/3 converts them."""
    if spec.get("template") != "cash_per_share" or spec_full(spec) or w.scale_problem(case) is None:
        return None
    return f"this question was saved under a rule that does not convert money and share scales (case unit: {case.get('unit')}). Save a new version under the full exact contract"


def share_scale(case: dict, spec: dict | None = None):
    """(money scale, share scale) from the case unit 'USD millions; million shares'; None when either is not stated (R03-33: typed units)."""
    parts = [x.strip() for x in str(case.get("unit") or "").split(";")]
    m = re.fullmatch(r"[A-Z]{3} (units|thousands|millions|billions)", parts[0]) if parts else None
    sh = parts[1].lower() if len(parts) > 1 else None
    if not m or sh not in SHARE_SCALES:
        return None
    return MONEY_SCALES[m.group(1)], SHARE_SCALES[sh]


# ---------------------------------------------------------------- R03-28 W03: dated receipts in the payment-date check
DATED_SEMANTICS = "yuclaw.thesis.dated-receipts/1"
RECEIPT_OCCURRENCES = ("RECEIVED", "ASSUMED", "PLANNED", "CAPACITY")
RECEIPT_ORIGINS = ("CUSTOMER_INPUT", "ASSUMPTION", "SOURCE", "DERIVED")       # R03-30 W01: DERIVED = a saved period bridge (yuclaw.thesis.derived-input/1)
MAX_DATED_RECEIPTS = 4
# R03-30 W01: a derived quantity as a dated-receipt amount. The lineage (the bridge's two pinned operands) is carried in the question and is the
# authority: the result is recomputed from the operands on every validation; the amount is a cache that must agree exactly.
DERIVED_SEMANTICS = "yuclaw.thesis.derived-input/1"
DERIVED_KIND = "PERIOD_BRIDGE_RESIDUAL_FLOW"
DERIVED_OCCURRENCES = ("ASSUMED", "PLANNED")                                     # a historical flow is never an observed receipt or a facility
_BRID = re.compile(r"^BR-[0-9]{1,6}@[0-9]{1,6}$")
# R03-29 W01: a stated same-day order for the payment-date check (the dated plan engine's existing named orders and precedence edges)
ORDER_SEMANTICS = "yuclaw.thesis.same-day-order/1"
SAME_DAY_ORDERS = ("UNKNOWN", "RECEIPTS_FIRST", "PAYMENTS_FIRST")
ORDER_BASES = ("ASSUMPTION", "SOURCE")
MAX_ORDER_EDGES = 3
_RID = re.compile(r"^R[1-9][0-9]?$")
_CTX = re.compile(r"^CC-[0-9]{1,6}@[0-9]{1,6}$")
_ISO = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def receipt_problems(spec: dict, cp: dict, case: dict | None = None) -> list:
    """Server-side rules for the dated receipts of a payment-date check (the form says the same; this is authoritative).
    An unknown date is stated explicitly (date null); it never defaults to the period start, today or the payment date."""
    out = []; rs = cp.get("receipts")
    b = cp.get("period_bounds")
    if not isinstance(rs, list):
        return ["DATED_RECEIPT: receipts must be a list"]
    if len(rs) > MAX_DATED_RECEIPTS:
        out.append(f"DATED_RECEIPT: at most {MAX_DATED_RECEIPTS} dated receipts")
    if not (isinstance(b, list) and len(b) == 2 and all(isinstance(x, str) and _ISO.match(x) for x in b) and b[0] <= str(cp.get("date") or "") <= b[1]):
        out.append("DATED_RECEIPT: the period's first and last day must be stated and contain the payment date")
        return out
    if _money_unit(spec) is None:
        out.append(f"DATED_RECEIPT: the unit {spec.get('unit')!r} cannot be run by the dated engine (supported: <currency> units, thousands or millions)")
    ids = set()
    for r_ in rs:
        if not isinstance(r_, dict):
            out.append("DATED_RECEIPT: each receipt is a record"); continue
        rid = r_.get("id")
        if not isinstance(rid, str) or not _RID.match(rid) or rid in ids:
            out.append(f"DATED_RECEIPT: receipt id {rid!r} must be R1..R99 and unique")
        ids.add(rid)
        try:
            if _num(r_.get("amount"), f"{rid} amount") < 0:
                out.append(f"DATED_RECEIPT: {rid}: the amount is negative; a receipt is a non-negative amount")
        except DeltaRefusal as exc:
            out.append(f"DATED_RECEIPT: {rid}: {exc}")
        if r_.get("occurrence") not in RECEIPT_OCCURRENCES:
            out.append(f"DATED_RECEIPT: {rid}: occurrence must be one of {', '.join(RECEIPT_OCCURRENCES)}")
        if r_.get("origin") not in RECEIPT_ORIGINS:
            out.append(f"DATED_RECEIPT: {rid}: origin must be one of {', '.join(RECEIPT_ORIGINS)}")
        if r_.get("origin") == "SOURCE" and not (isinstance(r_.get("ref"), str) and _CTX.match(r_["ref"])):
            out.append(f"DATED_RECEIPT: {rid}: a source-stated amount names its source context (CC-n@revision)")
        if r_.get("origin") == "ASSUMPTION" and not str(r_.get("note") or "").strip():
            out.append(f"DATED_RECEIPT: {rid}: an assumption needs a note saying what it assumes")
        if r_.get("origin") == "DERIVED":
            out += [f"{c}: {rid}: {m}" for c, m in derived_problems(spec, r_, case)]
        elif "derived" in r_:
            out.append(f"DERIVED_INPUT_LABEL: {rid}: a derived lineage is present but the origin is {r_.get('origin')!r}; a derived amount keeps the origin DERIVED")
        d_ = r_.get("date")
        if d_ is None:
            if r_.get("date_status") != "UNKNOWN":
                out.append(f"DATED_RECEIPT: {rid}: give the date or state that it is unknown")
        elif not (isinstance(d_, str) and _ISO.match(d_)) or r_.get("date_status") != "KNOWN":
            out.append(f"DATED_RECEIPT: {rid}: the date must be YYYY-MM-DD (or stated as unknown)")
        else:
            try:
                import datetime as _dt
                _dt.date.fromisoformat(d_)
            except ValueError:
                out.append(f"DATED_RECEIPT: {rid}: {d_} is not a calendar date"); continue
            if not b[0] <= d_ <= b[1]:
                out.append(f"DATED_RECEIPT: {rid}: {d_} is outside the question period {b[0]}..{b[1]}")
    return out


def _avail_date(op: dict):
    d_ = op.get("published_at") or op.get("retrieved_at")
    return str(d_)[:10] if d_ else None


def derived_recompute(dv: dict) -> dict:
    """Recompute a derived input from its own pinned operands (never from the stored result). Returns the bridge engine's answer."""
    from v9.delta import bridges as B, observation as O
    ops = dv.get("operands") if isinstance(dv, dict) else None
    if not isinstance(ops, list) or len(ops) != 2 or not all(isinstance(o_, dict) and isinstance(o_.get("observation"), dict) for o_ in ops):
        return {"state": "REFUSED", "reason": "DERIVED_INPUT_OPERAND_MISSING"}
    for o_ in ops:
        ob = o_["observation"]
        if O.verify(ob)["state"] != "OK":
            return {"state": "REFUSED", "reason": "DERIVED_INPUT_OPERAND_DIGEST"}
        if ob.get("epistemic") != "REPORTED" or ob.get("origin") not in ("visible_table", "inline_xbrl") or not (ob.get("source") or {}).get("doc_sha256"):
            return {"state": "REFUSED", "reason": "DERIVED_INPUT_OPERAND_NOT_SOURCE"}
    op = (dv.get("operation") or {}).get("op")
    if op != "SUBTRACT_NESTED" or (dv.get("operation") or {}).get("engine") != B.ENGINE:
        return {"state": "REFUSED", "reason": "DERIVED_INPUT_KIND_UNSUPPORTED"}
    return B.compute(op, ops[0]["observation"], ops[1]["observation"])


def derived_problems(spec: dict, r_: dict, case: dict | None = None) -> list:
    """(code, message) pairs for one DERIVED receipt (R03-30 W01 c/d). Context and arithmetic are decided from the pinned operands."""
    out = []; dv = r_.get("derived")
    if not isinstance(dv, dict) or dv.get("semantics") != DERIVED_SEMANTICS or dv.get("kind") != DERIVED_KIND:
        return [("DERIVED_INPUT_SEMANTICS", f"unsupported derived input (this reader implements {DERIVED_SEMANTICS} {DERIVED_KIND})")]
    if not (isinstance(r_.get("ref"), str) and _BRID.match(r_["ref"])) or r_["ref"] != f'{(dv.get("bridge") or {}).get("id")}@{(dv.get("bridge") or {}).get("revision")}':
        out.append(("DERIVED_INPUT_REF", "a derived amount names its saved bridge as BR-n@revision, the same one its lineage records"))
    again = derived_recompute(dv)
    if again.get("state") != "DERIVED":
        return out + [(again.get("reason") if str(again.get("reason", "")).startswith("DERIVED_INPUT_") else "DERIVED_INPUT_REFUSED_BY_ENGINE", f"the derivation is refused: {again.get('reason')}")]
    res = again["result"]; stored = dv.get("result") or {}
    if res.get("digest") != stored.get("digest") or res.get("value") != stored.get("value"):
        out.append(("DERIVED_INPUT_INTEGRITY", f"the stored result ({stored.get('value')}) does not follow from its pinned operands ({res.get('value')}); it is not used"))
    try:
        if _num(r_.get("amount"), "amount") != D(res["value"]):
            out.append(("DERIVED_INPUT_INTEGRITY", f"the amount {r_.get('amount')} differs from the derived value {res['value']}; a derived amount cannot be edited by hand"))
    except DeltaRefusal:
        out.append(("DERIVED_INPUT_INTEGRITY", "the amount is not a number"))
    if res.get("entity") != spec.get("entity"):
        out.append(("DERIVED_INPUT_ENTITY_DIFFERS", f"the derived flow belongs to {res.get('entity')!r}, the question to {spec.get('entity')!r}"))
    if res.get("currency") != spec.get("currency"):
        out.append(("DERIVED_INPUT_CURRENCY_DIFFERS", f"the derived flow is in {res.get('currency')!r}, the question in {spec.get('currency')!r}"))
    want = {"units": "1", "": "1", "thousands": "1000", "millions": "1000000"}.get(str(spec.get("unit") or "")[len(spec.get("currency") or ""):].strip())
    if want is None or D(res.get("scale") or "0") != D(want):
        out.append(("DERIVED_INPUT_SCALE_DIFFERS", f"the derived flow has scale {res.get('scale')}, the question's unit is {spec.get('unit')!r}; no scale conversion is made"))
    if r_.get("occurrence") not in DERIVED_OCCURRENCES:
        out.append(("DERIVED_INPUT_OCCURRENCE", "a historical derived flow can only be an ASSUMED or PLANNED future receipt, never RECEIVED or CAPACITY"))
    if not str(r_.get("note") or "").strip():
        out.append(("DERIVED_INPUT_ASSUMPTION_NOTE", "say in the note what is assumed in using this historical flow as a future receipt"))
    cut = str(((spec.get("authoring") or {}).get("cutoff")) or (case or {}).get("information_cutoff") or (case or {}).get("as_of") or "")[:10]     # the question's cutoff, else its case's
    if cut:
        late = [o_.get("oid") for o_ in dv["operands"] if not _avail_date(o_) or _avail_date(o_) > cut]
        if late:
            out.append(("DERIVED_INPUT_AFTER_CUTOFF", f"an operand is available after the question cutoff {cut} or its availability is unknown"))
    return out


def order_problems(cp: dict) -> list:
    """Shape rules for a stated same-day order (the engine's own reference, cycle, cross-date and contradiction checks run on the
    dated plan before anything is saved). An edge is [later, earlier] over the payment 'PAY' and the question's receipt ids."""
    od = cp.get("ordering")
    if od is None:
        return []
    out = []
    if not isinstance(od, dict) or od.get("semantics") != ORDER_SEMANTICS:
        return [f"SAME_DAY_ORDER: unsupported order semantics {od.get('semantics') if isinstance(od, dict) else od!r} (this reader implements {ORDER_SEMANTICS})"]
    if od.get("same_day") not in SAME_DAY_ORDERS:
        out.append("SAME_DAY_ORDER: the order must be UNKNOWN, RECEIPTS_FIRST or PAYMENTS_FIRST")
    stmts = ([("order", od)] if od.get("same_day") in ("RECEIPTS_FIRST", "PAYMENTS_FIRST") else []) + [(f"edge {i + 1}", e) for i, e in enumerate(od.get("edges") or [])]
    if len(od.get("edges") or []) > MAX_ORDER_EDGES:
        out.append(f"SAME_DAY_ORDER: at most {MAX_ORDER_EDGES} stated edges")
    ids = {"PAY"} | {r_.get("id") for r_ in cp.get("receipts") or []}
    for what, x in stmts:
        if x.get("basis") not in ORDER_BASES:
            out.append(f"SAME_DAY_ORDER: {what}: say whether it is a source statement or an assumption")
        if x.get("basis") == "SOURCE" and not (isinstance(x.get("ref"), str) and _CTX.match(x["ref"])):
            out.append(f"SAME_DAY_ORDER: {what}: a source-stated order names its source context (CC-n@revision)")
        if x.get("basis") == "ASSUMPTION" and not str(x.get("note") or "").strip():
            out.append(f"SAME_DAY_ORDER: {what}: an assumed order needs a note saying what is assumed")
    for i, e in enumerate(od.get("edges") or []):
        if e.get("later") not in ids or e.get("earlier") not in ids:
            out.append(f"SAME_DAY_ORDER: edge {i + 1} names an event that is not the payment or a receipt of this question")
        elif e["later"] == e["earlier"]:
            out.append(f"SAME_DAY_ORDER: edge {i + 1} relates an event to itself")
    return out


def counted_receipts(cp: dict) -> list:
    """Receipts that are cash in this check: received or assumed to occur, with a known date. Planned receipts, capacity and unknown dates are not."""
    return [r_ for r_ in cp.get("receipts") or [] if r_.get("occurrence") in ("RECEIVED", "ASSUMED") and r_.get("date")]


def _money_unit(spec: dict):
    ccy = spec.get("currency") or ""; u = str(spec.get("unit") or "").strip()
    if not ccy or not u.startswith(ccy):
        return None
    rest = u[len(ccy):].strip()
    return {"units": ccy, "": ccy, "thousands": f"{ccy} thousands", "millions": f"{ccy} millions"}.get(rest)


def dated_plan(spec: dict, cp: dict, opening, due) -> dict:
    """The dated plan the payment-date check runs: one pool of cash available for operations at the start of the period (the stated
    allocation of the period's other flows up to the payment), the payment on its date, and the question's receipts with their dates.
    Planned receipts are 'expected on or about' (not cash unless that scenario is chosen); unknown dates are kept out; capacity is not a receipt."""
    import datetime as _dt
    from v9.delta import fplan as F
    ex = spec_exact(spec); amt = w.exact_str if ex else w.s                   # R03-32: spec/2 writes the amounts exactly (no rounding before the calculation)
    ent = spec["entity"]; s0 = cp["period_bounds"][0]
    as_of = (_dt.date.fromisoformat(s0) - _dt.timedelta(days=1)).isoformat()
    rc = []
    for r_ in cp.get("receipts") or []:
        if r_.get("occurrence") == "CAPACITY":
            continue
        timing = {"RECEIVED": "CONFIRMED", "ASSUMED": "ASSUMED", "PLANNED": "EXPECTED_ON_OR_ABOUT"}[r_["occurrence"]]
        rc.append({"id": r_["id"], "date": r_.get("date"), "amount": amt(_num(r_["amount"], r_["id"])), "timing": "UNKNOWN" if not r_.get("date") else timing, "entity": ent, "permitted_uses": "ANY",
                   "label": (r_.get("label") or r_["id"])[:80], "origin": "ASSUMPTION"})
    lab = ", ".join(str(d_.get("label")) for d_ in cp.get("dated_payments") or []) or "payment"
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4 if ex else F.SEMANTICS, "label": f"{ent} — payment-date check {cp['id']}", "money_unit": _money_unit(spec), "currency": spec["currency"], "share_unit": "shares", "share_class": None,
            "entity": ent, "opening_shares": "0", "horizon_end": cp["period_bounds"][1], "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": as_of, "pools": [{"key": "ops", "label": "cash available for operations (stated allocation)", "amount": amt(D(opening)), "entity": ent, "currency": None, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "PAY", "date": cp["date"], "amount": amt(D(due)), "use": "debt", "label": lab[:80], "origin": "ASSUMPTION", "entity": ent}],
            "receipts": rc, "facilities": [], "instruments": [], "actions": [], "ordering": plan_ordering(cp)}


def plan_ordering(cp: dict) -> dict:
    """The dated plan's ordering from the question's stated order: the engine's named order with its basis, and [later, earlier] edges."""
    od = cp.get("ordering") or {}
    out = {"same_day": od.get("same_day") or "UNKNOWN"}
    if out["same_day"] in ("RECEIPTS_FIRST", "PAYMENTS_FIRST"):
        out["basis"] = od.get("basis")
    if od.get("edges"):
        out["precedence"] = [[e["later"], e["earlier"]] for e in od["edges"]]
    return out


def _op_period(p) -> dict:
    """An operand's reporting interval as the bridge engine reads it (a 'nine months ended' header gives its inferred start)."""
    from v9.delta import observation as O
    iv = O.interval(p); return {"start": iv["start"], "end": iv["end"], "kind": iv["kind"], "basis": iv.get("basis"), "text": (p or {}).get("text")}


def derived_summary(dv: dict) -> dict:
    """What a reader needs to see of a derived amount: the two operands (document, locator, period, value, availability), the equation and the result period."""
    res = dv.get("result") or {}
    return {"semantics": dv.get("semantics"), "kind": dv.get("kind"), "bridge": dv.get("bridge"), "equation": dv.get("equation"), "support": dv.get("support"),
            "result": {k: res.get(k) for k in ("value", "scale", "currency", "entity", "metric", "measure", "period", "digest")},
            "operands": [{"role": o_.get("role"), "oid": o_.get("oid"), "value": (o_.get("observation") or {}).get("value"), "raw": (o_.get("observation") or {}).get("raw"), "period": _op_period((o_.get("observation") or {}).get("period")),
                          "measure": (o_.get("observation") or {}).get("measure"), "doc_sha256": ((o_.get("observation") or {}).get("source") or {}).get("doc_sha256"), "locator": ((o_.get("observation") or {}).get("source") or {}).get("locator"),
                          "label": ((o_.get("observation") or {}).get("source") or {}).get("label"), "url": o_.get("url"), "published_at": o_.get("published_at"), "retrieved_at": o_.get("retrieved_at"), "digest": (o_.get("observation") or {}).get("digest")} for o_ in dv.get("operands") or []]}


def _non25(n: int) -> int:
    for p_ in (2, 5):
        while n % p_ == 0:
            n //= p_
    return n


_DATED_MONEY = ("due", "opening", "cash_at", "margin", "paid_at_due", "unpaid_at_due", "end_cash")


def _unscale_dated(dc: dict, k: int, cp: dict) -> dict:
    """Divide every money result of a dated check run on the common scale k back by k (exact); receipts shown as the question states them."""
    from fractions import Fraction as _F
    u = lambda v: None if v is None else w.xs(w.q(v) / k)
    out = dict(dc)
    for key in _DATED_MONEY:
        if out.get(key) is not None:
            out[key] = u(out[key])
    if out.get("unpaid_range"):
        out["unpaid_range"] = [u(x) for x in out["unpaid_range"]]
    if out.get("first_unpaid"):
        out["first_unpaid"] = {kk: (u(vv) if kk in ("amount", "min_amount") else vv) for kk, vv in out["first_unpaid"].items()}
    if out.get("scenarios"):
        out["scenarios"] = [{kk: (u(vv) if kk in ("paid", "unpaid", "cash_after_payment", "requested_flow_at_due_date", "end_cash") else vv) for kk, vv in s_.items()} for s_ in out["scenarios"]]
    if (out.get("order") or {}).get("outcomes_by_order"):
        out["order"] = dict(out["order"], outcomes_by_order=[{kk: (u(vv) if kk in ("paid", "unpaid") else vv) for kk, vv in x.items()} for x in out["order"]["outcomes_by_order"]])
    if out.get("receipts"):
        orig = {r_.get("id"): r_.get("amount") for r_ in cp.get("receipts") or []}
        out["receipts"] = [dict(r_, amount=orig.get(r_.get("id"), r_.get("amount"))) for r_ in out["receipts"]]
    out["scale"] = {"factor": str(k), "note": "the allocated opening has no terminating decimal; the decimal dated-plan engine ran every amount multiplied by this integer "
                    "(the engine is linear in money: payments, shortfalls and same-day orders scale exactly) and each money result above is divided back exactly. "
                    "The stored plan is the scaled plan."}
    _ = _F
    return out


def dated_check(spec: dict, cp: dict, opening, due, thr, op) -> dict:
    """R03-32: under spec/2 the whole check runs under the exact calculation contract (exact amounts in, exact amounts out; an inexact
    intermediate refuses). A spec/1 question keeps its recorded 6-decimal behaviour byte for byte.
    R03-33: under spec/3 the inputs are exact rationals; a non-terminating opening runs on a common integer scale (see _unscale_dated)."""
    if spec_full(spec):
        o_, d_, t_ = w.q(opening), w.q(due), w.q(thr)
        k = 1
        for v in (o_, d_, t_):
            n_ = _non25(v.denominator); k = k * n_ // __import__("math").gcd(k, n_)
        cp_k = cp if k == 1 else dict(cp, receipts=[dict(r_, amount=w.xs(w.q(r_["amount"]) * k)) if r_.get("amount") not in (None, "") else dict(r_) for r_ in cp.get("receipts") or []])
        try:
            with w.exact_calc():
                dc = _dated_check(spec, cp_k, D(w.exact_str(o_ * k)), D(w.exact_str(d_ * k)), D(w.exact_str(t_ * k)), op)
        except (ArithmeticError, DeltaRefusal) as exc:
            return {"semantics": DATED_SEMANTICS, "precision": w.PRECISION_FULL, "due_date": cp.get("date"), "state": "NOT_RUN", "reason": "CALC_PRECISION",
                    "detail": f"the dated check could not be run exactly ({type(exc).__name__}); nothing was rounded", "holds": None, "cash_at": None, "margin": None}
        return (_unscale_dated(dc, k, cp) if k != 1 else dc) | {"precision": w.PRECISION_FULL}
    if spec_exact(spec):
        try:
            with w.exact_calc():
                return _dated_check(spec, cp, opening, due, thr, op) | {"precision": w.PRECISION_EXACT}
        except ArithmeticError:
            return {"semantics": DATED_SEMANTICS, "precision": w.PRECISION_EXACT, "due_date": cp.get("date"), "state": "NOT_RUN", "reason": "CALC_PRECISION",
                    "detail": "an amount has no exact decimal form; nothing was rounded", "holds": None, "cash_at": None, "margin": None}
    return _dated_check(spec, cp, opening, due, thr, op)


def _dated_check(spec: dict, cp: dict, opening, due, thr, op) -> dict:
    """Run the dated plan and read the payment's own result: what was due, what was paid on the due date and what stayed unpaid then.
    A later receipt changes later cash only. With the same-day order unknown, receipts-first and payments-first are both tested (the
    plan engine's contract); if they disagree the on-time answer is UNRESOLVED. A receipt whose date is unknown is kept out: if the
    payment is short without it, the answer is UNRESOLVED (it is never treated as on time)."""
    from v9.delta import fplan as F
    trace = []
    for r_ in cp.get("receipts") or []:
        st_ = ("NOT_A_RECEIPT_CAPACITY" if r_.get("occurrence") == "CAPACITY" else "NOT_COUNTED_UNKNOWN_DATE" if not r_.get("date") else "NOT_COUNTED_PLANNED" if r_.get("occurrence") == "PLANNED"
               else "BEFORE_DUE_DATE" if r_["date"] < cp["date"] else "SAME_DAY_AS_PAYMENT" if r_["date"] == cp["date"] else "AFTER_DUE_DATE")
        trace.append({k: r_.get(k) for k in ("id", "label", "amount", "date", "date_status", "occurrence", "origin", "ref", "note")} | {"status": st_} | ({"derived": derived_summary(r_["derived"])} if r_.get("derived") else {}))
    hdr = {"semantics": DATED_SEMANTICS, "due_date": cp["date"], "due": w.s(D(due)), "opening": w.s(D(opening)), "receipts": trace,
           "same_day": ("UNKNOWN: receipts-first and payments-first are both tested (dated plan engine contract); no intraday order is assumed" if (cp.get("ordering") or {}).get("same_day", "UNKNOWN") == "UNKNOWN"
                        else f"STATED: {(cp.get('ordering') or {}).get('same_day')} ({(cp.get('ordering') or {}).get('basis')}{' ' + cp['ordering']['ref'] if (cp.get('ordering') or {}).get('ref') else ''}); only that named order is tested"),
           "basis": "cash available at the start of the period = previous period-end cash + the stated allocation of the period's other flows up to the payment date (an assumption); receipts and the payment are dated"}
    if D(opening) < 0:
        return hdr | {"state": "NOT_RUN", "reason": "ALLOCATED_CASH_NEGATIVE", "holds": None, "cash_at": None, "margin": None}
    body = dated_plan(spec, cp, opening, due)
    try:
        res = F.run(body)
    except DeltaRefusal as exc:
        return hdr | {"state": "NOT_RUN", "reason": exc.code, "detail": str(exc), "holds": None, "cash_at": None, "margin": None}
    if res["state"] != "COMPUTED":
        return hdr | {"state": "NOT_RUN", "reason": res["state"], "detail": "; ".join(str(p_.get("code") or p_) for p_ in res.get("problems") or []), "holds": None, "cash_at": None, "margin": None}
    sc = []
    for s_ in res["scenarios"]:
        o_ = next(x for x in s_["outcomes"]["obligations"] if x["id"] == "PAY"); row = next((x for x in s_["outcomes"].get("rows") or [] if x.get("id") == "PAY"), {})
        after = D(row.get("total_cash_after") or "0"); sc.append({"name": s_["name"], "order": s_.get("order"), "paid": o_["paid"], "unpaid": o_["unpaid"], "state": o_["state"],
                                                                "cash_after_payment": w.s(after), "requested_flow_at_due_date": w.s(after - D(o_["unpaid"])), "end_cash": s_["outcomes"]["end_cash"]})
    kept = [{"id": k.get("item"), "reason": k.get("reason")} for k in res.get("kept_out") or []]
    # R03-29 W01: every tested order counts — the named scenarios and the engine's edge-consistent interleavings of the payment day;
    # an interleaving cap (untested edge-consistent orders) is never certainty.
    inter = [i_ for i_ in res.get("interleavings") or [] if i_.get("date") == cp["date"]]
    extra = [o_["per_payment"]["PAY"] for i_ in inter for o_ in i_.get("orders") or [] if "PAY" in (o_.get("per_payment") or {})]
    untested = sum(int(i_.get("untested_edge_consistent") or 0) for i_ in inter)
    paid_vals = [D(x["paid"]) for x in sc] + [D(x["paid"]) for x in extra]; unpaid_vals = [D(x["unpaid"]) for x in sc] + [D(x["unpaid"]) for x in extra]
    paid_all = all(u == 0 for u in unpaid_vals); short_all = all(u > 0 for u in unpaid_vals)
    if paid_all and not untested:
        state = "PAID_WHEN_DUE"
    elif any(k["reason"] == "TIMING_UNKNOWN" for k in kept):
        state = "UNRESOLVED_TIMING"
    elif untested:
        state = "UNRESOLVED_INCOMPLETE_ORDERS"
    elif short_all:
        state = "SHORT_WHEN_DUE"                                                # R0329-ORDER-01: short under every tested order (amounts may differ)
    else:
        state = "UNRESOLVED_SAME_DAY_ORDER"
    cash_at = min(D(x["requested_flow_at_due_date"]) for x in sc)
    decided = state in ("PAID_WHEN_DUE", "SHORT_WHEN_DUE")
    holds = _cmp(cash_at, op, D(thr)) if decided else None
    paid_min = min(paid_vals); unpaid_max = max(unpaid_vals); unpaid_min = min(unpaid_vals)
    od = cp.get("ordering") or {}
    order = {"stated": od.get("same_day") or "UNKNOWN", "basis": od.get("basis"), "ref": od.get("ref"), "note": od.get("note"), "edges": list(od.get("edges") or []),
             "orders_tested": list(res.get("orders_tested") or []), "orders_excluded": dict(res.get("orders_excluded") or {}),
             "tested_orders_count": len(sc) + len(extra), "untested_edge_consistent": untested, "outcomes_by_order": [{"order": x["order"], "paid": x["paid"], "unpaid": x["unpaid"]} for x in sc],
             "resolves_when": (f"a source states whether the receipt(s) on {cp['date']} settle before or after the payment; the answer depends on that order" if state == "UNRESOLVED_SAME_DAY_ORDER"
                               else ("more of the edge-consistent orders are tested or the order is stated" if state == "UNRESOLVED_INCOMPLETE_ORDERS" else None))}
    return hdr | {"state": state, "holds": holds, "cash_at": w.s(cash_at) if decided else None, "margin": w.s(cash_at - D(thr)) if decided else None,
                  "paid_at_due": w.s(paid_min), "unpaid_at_due": w.s(unpaid_max), "unpaid_range": [w.s(unpaid_min), w.s(unpaid_max)], "unpaid_depends_on_order": unpaid_min != unpaid_max,
                  "first_unpaid": (({"date": cp["date"], "amount": w.s(unpaid_max)} | ({"min_amount": w.s(unpaid_min)} if unpaid_min != unpaid_max else {})) if state == "SHORT_WHEN_DUE" else None),
                  "scenarios": sc, "kept_out": kept, "order": order, "end_cash": min((x["end_cash"] for x in sc), key=lambda v: D(v)), "plan_digest": F.digest(body), "result_digest": res["result_digest"], "plan": body}


def exact_shadow(spec: dict, case: dict, ev: dict) -> dict:
    """R03-32 W01 / R03-33 (display only): for a recorded spec/1 or spec/2 question, the same inputs (recorded fractions included) evaluated
    under the FULL exact contract (spec/3). Returns {checkpoint id: {state, unpaid_at_due, holds}} for each dated check whose exact answer
    differs from the recorded one. Nothing is saved and the recorded result is not changed."""
    if spec_full(spec) or not any(c_.get("dated") for c_ in ev.get("checkpoints") or []):
        return {}
    try:
        sp3 = dict(spec, schema=SPEC_SCHEMA_FULL); ev2 = evaluate(sp3, case, engine_assumptions(sp3))
    except (DeltaRefusal, ArithmeticError):
        return {}
    out = {}
    for a, b in zip(ev.get("checkpoints") or [], ev2.get("checkpoints") or []):
        da, db = a.get("dated") or {}, b.get("dated") or {}
        if not da or not db:
            continue
        if (da.get("state"), da.get("holds")) != (db.get("state"), db.get("holds")) or (db.get("unpaid_at_due") is not None and da.get("unpaid_at_due") is not None and w.q(db["unpaid_at_due"]) != w.q(da["unpaid_at_due"])):
            out[a["id"]] = {"state": db.get("state"), "unpaid_at_due": db.get("unpaid_at_due"), "holds": db.get("holds")}
    return out


def full_shadow(spec: dict, case: dict, ev: dict) -> dict | None:
    """R03-33 (display only): a recorded spec/1 or spec/2 question's inputs evaluated under the full exact contract (spec/3), for the
    annual conclusion. None for a spec/3 question; {'differs': False, ...} when status, binding period and every period margin agree exactly.
    Nothing is saved; the recorded result is not changed or relabelled."""
    if spec_full(spec):
        return None
    try:
        sp3 = dict(spec, schema=SPEC_SCHEMA_FULL); ev3 = evaluate(sp3, case, engine_assumptions(sp3))
    except (DeltaRefusal, ArithmeticError) as exc:
        return {"differs": None, "refused": f"{getattr(exc, 'code', type(exc).__name__)}"}
    rec = {r["period"]: r.get("margin") for r in ev.get("periods") or []}
    rows = [{"period": r["period"], "recorded": rec.get(r["period"]), "exact": r.get("margin")} for r in ev3.get("periods") or []
            if (rec.get(r["period"]) is None) != (r.get("margin") is None) or (r.get("margin") is not None and w.q(rec.get(r["period"])) != w.q(r["margin"]))]
    differs = bool(rows) or ev3["status"] != ev.get("status") or ev3.get("binding_period") != ev.get("binding_period")
    return {"differs": differs, "status": ev3["status"], "binding_period": ev3.get("binding_period"), "binding_margin": ev3.get("binding_margin"), "periods": rows,
            "contract": contract_of(spec), "limit": CONTRACT_LIMITS[contract_of(spec)]}


def checkpoints(spec: dict, res: dict, thr: D, op: str) -> list[dict]:
    """Payment-date liquidity inside an annual period. cash_at = cash at the previous period end + an ALLOCATED share of
    this period's operating cash, capex, interest and distributions − dated payments due by the checkpoint − undated
    principal assumed paid before it. The allocation is an assumption (never observed monthly cash); every stress
    profile is evaluated and the checkpoint holds only under the base profile it names, with the others reported."""
    out = []; full = w.full_active(); P = w.num if full else D                 # R03-33: spec/3 reads the exact annual feeder (no 6-decimal re-read)
    for cp in spec["checkpoints"]:
        y = cp["period"]; wf = res["waterfall"].get(y)
        win = res["window"]; i = win.index(y) if y in win else None
        prev = (res["waterfall"][win[i - 1]].get("closing_usable_cash") if i else res["assumptions"].get("opening_usable_cash")) if i is not None else None
        if wf is None or prev is None or any(wf.get(f) is None for f in ("operating_cash_before_interest", "capex", "cash_interest")):
            out.append({"id": cp["id"], "label": cp.get("label"), "cash_at": None, "margin": None, "holds": None, "reason": "inputs unavailable"}); continue
        dated = sum((_num(x["amount"], "dated payment") for x in cp.get("dated_payments", [])), P(0))
        und = _num(cp.get("undated_principal", {}).get("amount", "0"), "undated principal")
        acc = ((res.get("accounts") or {}).get("by_year") or {}).get(y) or {}
        cx_ops = P(acc["capex_from_operations"]) if acc.get("capex_from_operations") is not None else P(wf["capex"])   # capex paid by operations, not by eligible project funds
        flows = {"oc": P(wf["operating_cash_before_interest"]), "cx": cx_ops, "it": P(wf["cash_interest"]), "dist": P(wf.get("distributions") or "0")}
        dated_mode = "receipts" in cp                                           # R03-28 W03: dated receipts go through the dated plan engine (fplan.run)
        if dated_mode:
            flows["oc"] -= sum((P(r_["amount"]) for r_ in counted_receipts(cp)), P(0))      # they were added to the period's cash; never allocated linearly as well
        prof_res = []
        for pr in cp["profiles"]:
            f = {k: _num(pr["fractions"][k], f"fraction {k}") for k in ("oc", "cx", "it", "dist")}      # a recorded fraction is the question's stated assumption, used as recorded
            if any(not D(0) <= v <= D(1) for v in f.values()):
                raise DeltaRefusal("THESIS_INPUT", f"{cp['id']}: fractions must be between 0 and 1")
            for und_before in ((True, False) if und else (False,)):
                if dated_mode:
                    try:
                        if full:                                                # R03-33: exact rationals; dated_check runs the plan on a common scale if needed
                            opening = P(prev) + f["oc"] * flows["oc"] - f["cx"] * flows["cx"] - f["it"] * flows["it"] - f["dist"] * flows["dist"]
                            due_ = dated + (und if und_before else P(0))
                        else:
                            with (w.exact_calc() if spec_exact(spec) else contextlib.nullcontext()):     # R03-32: spec/2 computes the allocation exactly (no rounding)
                                opening = D(prev) + f["oc"] * flows["oc"] - f["cx"] * flows["cx"] - f["it"] * flows["it"] - f["dist"] * flows["dist"]
                                due_ = dated + (und if und_before else D(0))
                        dc = dated_check(spec, cp, opening, due_, thr, op)
                    except ArithmeticError:
                        dc = {"semantics": DATED_SEMANTICS, "precision": w.PRECISION_EXACT, "state": "NOT_RUN", "reason": "CALC_PRECISION", "detail": "an allocated amount has no exact decimal form; nothing was rounded",
                              "holds": None, "cash_at": None, "margin": None}
                    prof_res.append({"profile": pr["name"], "undated_before": und_before, "cash_at": dc.get("cash_at"), "margin": dc.get("margin"), "holds": dc.get("holds"), "dated": dc})
                    continue
                cash = P(prev) + f["oc"] * flows["oc"] - f["cx"] * flows["cx"] - f["it"] * flows["it"] - f["dist"] * flows["dist"] - dated - (und if und_before else P(0))
                prof_res.append({"profile": pr["name"], "undated_before": und_before, "cash_at": w.s(cash), "margin": w.s(cash - thr), "holds": _cmp(cash, op, thr)})
        base = next(r for r in prof_res if r["profile"] == cp["profiles"][0]["name"] and r["undated_before"] == bool(und))     # conservative: undated principal before
        out.append({"id": cp["id"], "label": cp.get("label"), "date": cp.get("date"), "cash_at": base["cash_at"], "margin": base["margin"], "holds": base["holds"],
                    "basis": f"{cp['profiles'][0]['name']} allocation; undated principal {'before' if und else 'none'}", "profiles": prof_res,
                    "timing_sensitive": len({r["holds"] for r in prof_res}) > 1, "dated_payments": cp.get("dated_payments", []), "previous_period_end": w.s(P(prev)),
                    "note": "allocation of annual flows within the period is an assumption, not observed monthly cash",
                    **({"dated": base["dated"], "dated_semantics": DATED_SEMANTICS} if dated_mode else {})})
    return out


def _public(ev: dict) -> dict:
    return {k: v for k, v in ev.items() if not k.startswith("_")}



def _P(x):
    """Mode-aware parse/construct: an exact rational under spec/3 (exact-2), the recorded Decimal otherwise."""
    return w.num(x) if w.full_active() else D(x)

# ---------------------------------------------------------------- C2: which cash can pay which obligation

@_by_contract
def explain(spec: dict, case: dict, assumptions: dict, ev: dict | None = None, lang="en") -> dict:
    """Cash-pool trace (account → use → eligibility → release condition → applied, with the binding term) and the binding
    constraint behind the result. Each applied amount is recomputed from the engine's own inputs and cross-checked."""
    ev = ev or evaluate(spec, case, assumptions); res = ev["_res"]
    L = lambda x: (x.get(lang) or x.get("en")) if isinstance(x, dict) else x
    ec = w.effective_case(case, assumptions); a = w.validate_scenario(ec, assumptions)
    accts = {x["key"]: x for x in ec.get("accounts", [])}
    pools = []; mismatches = []
    by_year = (res.get("accounts") or {}).get("by_year", {})
    for key, x in accts.items():
        pool = {"account": key, "kind": x["kind"], "label": L(x["label"]), "permitted_use": L(x.get("uses")), "may_transfer_to": x.get("may_transfer_to"),
                "instrument": x.get("instrument"), "opening": (x.get("opening") or {}).get("value"), "opening_date": (x.get("opening") or {}).get("date"),
                "release_condition": L(x.get("release_condition")) if x.get("release_condition") else None, "years": []}
        room_by = {}
        for y in res["window"]:
            row = by_year.get(y) or {}
            if row.get("status") == w.UNAVAILABLE or not row:
                pool["years"].append({"period": y, "status": w.UNAVAILABLE}); continue
            ent = {"period": y, "open": row["open"][key], "transfer": row["transfers"][key], "close": row["close"][key], "applied": row["applied"].get(key, "0")}
            avail = _P(row["open"][key]) + _P(row["transfers"][key])
            if x["kind"] == "project":
                firstp = next(k for k, v in accts.items() if v["kind"] == "project")
                el = a["eligible_project_capex_acct"].get(key, {}).get(y, a["eligible_project_capex"].get(y, _P(0)) if key == firstp else _P(0))
                rl = a["project_release_acct"].get(key, {}).get(y, a["project_release"].get(y, _P(0)) if key == firstp else _P(0))
                cx = _P(res["waterfall"][y]["capex"]); used_before = room_by.get(y, _P(0)); room = cx - used_before
                terms = {"eligible_capex": el, "capex_not_yet_funded": room, "balance_after_transfers": avail, "authorized_release": rl}
                ap = max(_P(0), min(terms.values())); room_by[y] = used_before + ap
                ent.update(terms={k: w.s(v) for k, v in terms.items()}, binding_term=min(terms, key=lambda k: (terms[k], k)),
                           pays="eligible project capex of this account only, in this period")
            elif x["kind"] == "debt_service":
                rl = a["debt_service_release_acct"].get(key, {}).get(y, _P(0))
                own = w._instrument_ds(ec, a, x, y, None)
                terms = {"authorized_release": rl, "balance_after_transfers": avail}
                if own is not None:
                    terms["own_instrument_debt_service"] = own
                ent.update(terms={k: w.s(v) for k, v in terms.items()}, binding_term=min(terms, key=lambda k: (terms[k], k)),
                           pays=f"interest and scheduled principal of its own instrument ({x.get('instrument')}) only; never a convertible put or maturity")
                ap = None                                   # also capped by remaining secured debt service (engine); not re-derived here
            elif x["kind"] == "unrestricted":
                ap = None; ent.update(pays="any purpose (cash available for operations)")
            else:
                ap = None; ent.update(pays="no permitted use in this model: carried, never spent; moves only by a permitted transfer")
            if ap is not None and w.s(ap) != row["applied"].get(key, "0"):
                mismatches.append(f"{key} {y}: explanation {w.s(ap)} vs engine {row['applied'].get(key)}")
            pool["years"].append(ent)
        pools.append(pool)
    b = ev.get("binding_period"); binding = None
    if b and b in res["waterfall"]:
        wf = res["waterfall"][b]; pays = []
        for row in res["timeline"]:
            per = row["periods"].get(b) or {}
            for f in ("scheduled", "put", "matured", "converted_cash"):
                if per.get(f) not in (None, "0"):
                    ob = next((o for o in ec["obligations"] if o["key"] == row["key"]), {})
                    q = next((e for e in ob.get("evidence", []) if (f == "put" and "repurchase" in (e.get("quote") or "").lower()) or (f != "put" and e.get("date", "") and str(e.get("date", "")).startswith(b))), None) \
                        or next(iter(ob.get("evidence", [])), None)
                    pays.append({"obligation": row["key"], "label": L(row["label"]), "event": f, "amount": per[f], "date": row.get("put_date") if f == "put" else (row.get("maturity") if f == "matured" else b),
                                 "source_clause": (q or {}).get("quote"), "source_url": (q or {}).get("url"), "fact_id": (q or {}).get("fact_id")})
        acc = by_year.get(b) or {}
        margin = ev.get("binding_margin")
        cons = None
        if margin is not None:
            mm = _P(margin)
            cons = (f"{b}: margin {w.s(mm)} {spec['unit']} — " + (f"unmet funding requirement of {w.s(-mm)} (not money held; no new financing assumed)" if mm < 0
                    else "the condition holds with this margin; a change larger than the margin in this period breaks it"))
        binding = {"period": b, "margin": margin, "cash_interest": wf.get("cash_interest"), "cash_interest_basis": wf.get("cash_interest_basis"), "principal_due": wf.get("principal"),
                   "operating_cash": wf.get("operating_cash_before_interest"), "capex": wf.get("capex"), "capex_from_operations": acc.get("capex_from_operations"),
                   "project_funded_capex": acc.get("project_funded_capex"), "debt_service_funded": acc.get("debt_service_funded"),
                   "reserved_not_available": acc.get("reserved_not_available_elsewhere"), "hidden_shortfall": acc.get("hidden_shortfall"), "payments": pays, "consequence": cons}
    if binding is None and b and w.full_active() and ev.get("binding_margin") is not None:      # R03-33: a binding payment-date / release-timing row is explained too
        row_ = next((r for r in ev.get("periods") or [] if r["period"] == b), {}); mm = _P(ev["binding_margin"])
        rt_ = next((r for r in ev.get("release_timing") or [] if r["id"] == b), None); cp_ = next((c for c in ev.get("checkpoints") or [] if c["id"] == b), None)
        pays = ([{"obligation": rt_["payment"], "label": rt_["payment"], "event": "scheduled", "amount": rt_["amount"], "date": rt_["date"], "source_clause": None, "source_url": None, "fact_id": None}] if rt_ else
                [{"obligation": d_.get("label"), "label": d_.get("label"), "event": "scheduled", "amount": d_.get("amount"), "date": cp_.get("date"), "source_clause": None, "source_url": None, "fact_id": None} for d_ in (cp_ or {}).get("dated_payments") or []])
        binding = {"period": b, "margin": ev["binding_margin"], "kind": "release_timing" if row_.get("release_timing") else "payment_date", "cash_at": row_.get("value"), "payments": pays,
                   "consequence": f"{b}: margin {w.s(mm)} {spec['unit']} — " + (f"unmet funding requirement of {w.s(-mm)} at that date (not money held; no new financing assumed)" if mm < 0
                                  else "the condition holds at that date with this margin")}
    not_cash = [{"key": o.get("key"), "label": L(o.get("label")), "note": "an undrawn facility is not cash received; never counted"} for o in ec.get("long_obligations", [])]
    return {"pools": pools, "binding": binding, "not_cash": not_cash, "cross_check": "PASS" if not mismatches else "MISMATCH", "mismatches": mismatches,
            "rules": ["Reserved funds pay only eligible uses of their own account, once, in the period they are applied.",
                      "A release in a later period cannot pay an earlier period's obligation or repair an earlier shortfall.",
                      "Transfers move cash between accounts only where the account permits it; they cancel in the consolidated total.",
                      "No automatic equity, borrowing, rollover or unrestricted release fills a gap."]}


# ---------------------------------------------------------------- C3: bounded search, witnesses, minimal sets, reverse solve

def _grid(spec):
    axes = (spec.get("domain") or {}).get("axes", [])
    return axes, [ax.get("values") or [] for ax in axes]


def _excluded(spec, point: dict):
    for ex in (spec.get("domain") or {}).get("exclusions", []):
        if all(str(point.get(k)) == str(v) for k, v in ex["when"].items()):
            return ex["rule"]
    return None


def point_assumptions(spec: dict, point: dict) -> dict:
    a = engine_assumptions(spec)
    for ax in spec["domain"]["axes"]:
        if ax["name"] in point:
            a = apply_change(a, {"op": ax["op"], "paths": ax["paths"], "value": point[ax["name"]]})
    return a


@_by_contract
def search(spec: dict, case: dict) -> dict:
    """Enumerate the explicit finite domain (deterministic order), bounded by max_evaluations."""
    validate(spec, case)
    axes, values = _grid(spec)
    lim = int((spec.get("domain") or {}).get("max_evaluations") or 500)
    if not axes or any(not v for v in values):
        return {"status": RUN_UNRES, "reason": "EMPTY_DOMAIN: no axis or an axis without values — nothing was tested", "tested": 0, "total": 0, "probability_claim": False}
    total = 1
    for v in values:
        total *= len(v)
    rows = []; tested = 0; excluded = 0; refused = 0; complete = True
    for combo in itertools.product(*values):
        point = {ax["name"]: v for ax, v in zip(axes, combo)}
        rule = _excluded(spec, point)
        if rule:
            excluded += 1; rows.append({"point": point, "status": "EXCLUDED", "rule": rule}); continue
        if tested >= lim:
            complete = False; break
        tested += 1
        try:
            a = point_assumptions(spec, point); ev = evaluate(spec, case, a)
        except DeltaRefusal as exc:
            refused += 1; rows.append({"point": point, "status": "REFUSED", "reason": f"{exc.code}: {exc}"}); continue
        rows.append({"point": point, "status": ev["status"], "binding_period": ev["binding_period"], "binding_margin": ev["binding_margin"],
                     "first_failure": ev["first_failure"], "result_digest": ev["result_digest"], "missing": ev["missing"]})
    ok = [r for r in rows if r["status"] == HOLDS]; bad = [r for r in rows if r["status"] == FAILS]; unr = [r for r in rows if r["status"] == UNRESOLVED]
    if bad:
        status = RUN_CX
    elif complete and not unr and not refused and ok:
        status = RUN_HOLDS
    else:
        status = RUN_UNRES
    witness = None
    if bad:
        first = bad[0]; worst = min(bad, key=lambda r: _P(r["binding_margin"]))
        witness = {"first": _witness(spec, case, first), "worst": _witness(spec, case, worst)}
    margins = [_P(r["binding_margin"]) for r in rows if r.get("binding_margin") is not None]
    return {"status": status, "complete": complete, "total": total, "tested": tested, "passing": len(ok), "failing": len(bad), "unresolved": len(unr),
            "excluded_by_rule": excluded, "refused": refused, "lowest_margin": w.s(min(margins)) if margins else None, "highest_margin": w.s(max(margins)) if margins else None,
            "probability_claim": False, "axes": [{k: ax.get(k) for k in ("name", "label", "op", "paths", "values", "unit", "origin", "bounds", "rule")} for ax in axes],
            "fixed": "all other inputs as in the base scenario", "rows": rows, "witness": witness,
            "note": None if complete else f"INCOMPLETE: stopped after {tested} of {total - excluded} evaluable cases (max_evaluations {lim}); untested cases are not passing"}


def _witness(spec, case, row):
    a = point_assumptions(spec, row["point"])
    return {"point": row["point"], "assumptions": a, "binding_period": row["binding_period"], "binding_margin": row["binding_margin"], "result_digest": row["result_digest"]}


@_by_contract
def replay(spec: dict, case: dict, witness: dict) -> dict:
    """Forward replay of an exact witness: same engine, same inputs → same result digest and status."""
    validate(spec, case)
    ev = evaluate(spec, case, witness["assumptions"])
    same = ev["result_digest"] == witness["result_digest"] and ev["binding_margin"] == witness["binding_margin"]
    return {"status": "REPRODUCED" if same else "NOT_REPRODUCED", "result_digest": ev["result_digest"], "binding_margin": ev["binding_margin"], "condition": ev["status"]}


@_by_contract
def minimal_failure_sets(spec: dict, case: dict) -> dict:
    """All inclusion-minimal subsets of the supplied alternatives that make a holding base fail."""
    validate(spec, case)
    alts = spec.get("alternatives", [])
    base_ev = evaluate(spec, case, engine_assumptions(spec))
    if base_ev["status"] != HOLDS:
        raise DeltaRefusal("THESIS_BASELINE", f"the base case is {base_ev['status']}: a minimal-change search needs a base that holds (a failed base is not a new stress)")
    found = []; tried = 0; outcomes = []
    for size in range(1, len(alts) + 1):
        for subset in itertools.combinations(range(len(alts)), size):
            if any(set(f) <= set(subset) for f in found):
                continue
            a = engine_assumptions(spec)
            for i in subset:
                for ch in alts[i]["changes"]:
                    a = apply_change(a, ch)
            tried += 1
            ev = evaluate(spec, case, a)
            outcomes.append({"set": [alts[i]["name"] for i in subset], "status": ev["status"], "binding_period": ev["binding_period"], "binding_margin": ev["binding_margin"]})
            if ev["status"] == FAILS:
                found.append(subset)
    return {"base_margin": base_ev["binding_margin"], "base_binding_period": base_ev["binding_period"], "minimal_sets": [[alts[i]["name"] for i in f] for f in found],
            "evaluated": outcomes, "subsets_evaluated": tried,
            "note": "Inclusion-minimal among the supplied alternatives only; this does not establish the globally nearest, most likely or only failure."}


@_by_contract
def solve_required(spec: dict, case: dict, *, path: str, lo, hi, base: dict | None = None, grid: int = 8, max_bisect: int = 60) -> dict:
    """Least value of ONE input in [lo, hi] at which the condition holds (supported only when the binding margin is
    monotone non-decreasing in the input across a checked grid). Exact on an affine segment, verified by substitution."""
    validate(spec, case)
    lo, hi = _num(lo, "lo"), _num(hi, "hi")
    if hi < lo:
        raise DeltaRefusal("THESIS_INPUT", "solve range is empty")
    a0 = engine_assumptions(spec, base)

    def margin(x):
        a = apply_change(a0, {"op": "set", "paths": [path], "value": w.s(x)})
        ev = evaluate(spec, case, a)
        if ev["status"] == UNRESOLVED:
            raise DeltaRefusal("THESIS_UNRESOLVED", f"inputs missing: {', '.join(ev['missing'])}")
        # the condition holds iff the SMALLEST period margin meets it; that minimum (not the first-failure margin, which
        # jumps between periods) is what must be monotone for a reverse solution
        return min(_P(r["margin"]) for r in ev["periods"]), ev

    pts = [lo + (hi - lo) * _P(i) / _P(grid) for i in range(grid + 1)]
    ms = [margin(x)[0] for x in pts]
    if any(ms[i + 1] < ms[i] for i in range(grid)):
        return {"status": "UNSUPPORTED_NONMONOTONIC", "path": path, "checked": [{"x": w.s(x), "margin": w.s(m)} for x, m in zip(pts, ms)],
                "note": "the binding margin is not monotone across the checked grid; no reverse solution is offered"}
    op = spec["operator"]
    holds = (lambda m: m >= 0) if op == ">=" else (lambda m: m > 0)
    if holds(ms[0]):
        return {"status": "HOLDS_AT_LOWER_BOUND", "path": path, "required": w.s(lo), "margin_at_lower": w.s(ms[0])}
    if not holds(ms[-1]):
        # affine extrapolation from the last segment is reported only as arithmetic, never as attainable
        slope = (ms[-1] - ms[-2]) / (pts[-1] - pts[-2]) if pts[-1] != pts[-2] else _P(0)
        req = (pts[-1] - ms[-1] / slope) if slope > 0 else None
        return {"status": "NOT_FEASIBLE_WITHIN_DOMAIN", "path": path, "upper_bound": w.s(hi), "shortfall_at_upper_bound": w.s(-ms[-1]),
                "required_if_unbounded": w.s(req) if req is not None else None,
                "note": "even the largest permitted value leaves the condition failing; the unbounded figure is arithmetic on the last segment, not an attainable value"}
    i = next(k for k in range(grid) if not holds(ms[k]) and holds(ms[k + 1]))
    a_, b_ = pts[i], pts[i + 1]; ma, mb = ms[i], ms[i + 1]
    for _ in range(max_bisect):
        mid = (a_ + b_) / 2; mm, _ev = margin(mid)
        if mm == (ma + mb) / 2:                                  # affine on [a_, b_]: solve exactly
            x = a_ - ma * (b_ - a_) / (mb - ma)
            mx, evx = margin(x)
            if holds(mx):
                if w.full_active():                                       # R03-33: verified at an exact point strictly below (on the same affine segment), no fixed step
                    below = x - (x - a_) / 2
                    mb_ = margin(below)[0] if below >= lo and below < x else None
                    return {"status": "SOLVED_EXACT_AND_VERIFIED", "path": path, "required": w.s(x), "margin_at_required": w.s(mx), "verified_by_substitution": True,
                            "below_checked_at": w.s(below) if mb_ is not None else None, "margin_just_below": w.s(mb_) if mb_ is not None else None,
                            "fails_just_below": (not holds(mb_)) if mb_ is not None else None, "result_digest": evx["result_digest"], "precision": w.PRECISION_FULL,
                            "scope": "least value on the checked affine segment of [lo, hi]; the forward engine was rerun at the stated value"}
                below = x - D("0.000001")
                return {"status": "SOLVED_EXACT_AND_VERIFIED", "path": path, "required": w.s(x), "margin_at_required": w.s(mx),
                        "verified_by_substitution": True, "margin_just_below": w.s(margin(below)[0]) if below >= lo else None,
                        "result_digest": evx["result_digest"]}
            break
        if holds(mm):
            b_, mb = mid, mm
        else:
            a_, ma = mid, mm
    return {"status": "UNSUPPORTED_NONLINEAR_SEGMENT", "path": path, "bracket": [w.s(a_), w.s(b_)], "note": "no exact affine segment found; bracket only"}


# ---------------------------------------------------------------- C4: evidence that can change the answer

@_by_contract
def research_queue(spec: dict, case: dict) -> dict:
    """Scenario impact of each open material unknown on the selected base (others held at base). Ordered by whether the
    candidates switch the condition, then by the modeled swing of the binding margin. Ties and compound unknowns shown."""
    validate(spec, case)
    base_a = engine_assumptions(spec); base_ev = evaluate(spec, case, base_a)
    unknowns = spec.get("unknowns", []); rows = []
    for u in unknowns:
        r = {k: u.get(k) for k in ("id", "question", "affects", "source_to_seek", "resolves_when", "status", "retrieval_effort")}
        r["retrieval_effort"] = u.get("retrieval_effort") or "NOT_MEASURED"
        if u.get("status") == "RESOLVED":
            r.update(queue="RESOLVED", resolution=u.get("resolution")); rows.append(r); continue
        if not u.get("candidates"):
            r.update(queue="UNRESOLVED_RANGE_UNKNOWN", note="no candidate values are known; an unknown range is not guessed"); rows.append(r); continue
        outs = []
        for c in u["candidates"]:
            a = base_a
            for ch in c["changes"]:
                a = apply_change(a, ch)
            try:
                ev = evaluate(spec, case, a)
                outs.append({"candidate": c["label"], "status": ev["status"], "binding_period": ev["binding_period"], "binding_margin": ev["binding_margin"], "result_digest": ev["result_digest"]})
            except DeltaRefusal as exc:
                outs.append({"candidate": c["label"], "status": "REFUSED", "reason": str(exc)})
        ms = [_P(o["binding_margin"]) for o in outs if o.get("binding_margin") is not None]
        sts = {o["status"] for o in outs if o["status"] in (HOLDS, FAILS)}
        r.update(queue="OPEN" if u.get("status") != "SOURCE_UNAVAILABLE" else "SOURCE_UNAVAILABLE", candidates=outs, can_switch_condition=len(sts) > 1,
                 modeled_swing=w.s(max(ms) - min(ms)) if len(ms) > 1 else None, all_evaluated=len(ms) == len(outs))
        rows.append(r)
    for u in unknowns:                                    # compound: evaluated jointly over the product of candidates
        for other in u.get("joint_with", []):
            v = next((x for x in unknowns if x["id"] == other), None)
            if not v or u.get("status") == "RESOLVED" or v.get("status") == "RESOLVED" or not u.get("candidates") or not v.get("candidates"):
                continue
            outs = []
            for c1, c2 in itertools.product(u["candidates"], v["candidates"]):
                a = base_a
                for ch in c1["changes"] + c2["changes"]:
                    a = apply_change(a, ch)
                ev = evaluate(spec, case, a)
                en = lambda v: v.get("en") if isinstance(v, dict) else v
                outs.append({"candidate": f"{en(c1['label'])} + {en(c2['label'])}", "status": ev["status"], "binding_margin": ev["binding_margin"]})
            ms = [_P(o["binding_margin"]) for o in outs if o["binding_margin"] is not None]
            en_ = lambda q: q.get("en") if isinstance(q, dict) else q
            rows.append({"id": f"{u['id']}+{other}", "question": f"Compound: {en_(u['question'])} / {en_(v['question'])}", "queue": "OPEN_COMPOUND", "candidates": outs,
                         "can_switch_condition": len({o['status'] for o in outs if o['status'] in (HOLDS, FAILS)}) > 1, "modeled_swing": w.s(max(ms) - min(ms)) if ms else None,
                         "retrieval_effort": "NOT_MEASURED"})
    open_ = [r for r in rows if r.get("queue", "").startswith("OPEN") or r.get("queue") == "SOURCE_UNAVAILABLE"]
    key = lambda r: (not r.get("can_switch_condition", False), -(_P(r["modeled_swing"]) if r.get("modeled_swing") else _P(0)))
    open_.sort(key=lambda r: key(r) + (r["id"],))
    for i, r in enumerate(open_):
        r["rank"] = i + 1
        r["tied_with"] = [x["id"] for x in open_ if x is not r and key(x) == key(r)]
    rest = [r for r in rows if r not in open_]
    return {"base_status": base_ev["status"], "base_binding_period": base_ev["binding_period"], "base_margin": base_ev["binding_margin"],
            "queue": open_ + rest, "ordering": "1) can the candidates switch the condition; 2) modeled swing of the binding margin; ties listed — no universal importance score",
            "note": "Scenario impact on this base with other assumptions held, not expected value of information, accuracy or probability. Retrieval effort is reported only when measured."}


@_by_contract
def resolve_unknown(spec: dict, case: dict, unknown_id: str, candidate_label: str, source: dict) -> dict:
    """A source resolves one unknown: returns a NEW spec version (the old spec is untouched). The chosen candidate's
    changes move into the base with a SOURCE origin; the unknown keeps its record with the resolution."""
    validate(spec, case)
    if not (source.get("url") and source.get("as_of") and source.get("quote")):
        raise DeltaRefusal("THESIS_SOURCE", "a resolution needs url, as_of and the supporting passage")
    new = copy.deepcopy(spec); u = next((x for x in new.get("unknowns", []) if x["id"] == unknown_id), None)
    if u is None or u.get("status") == "RESOLVED":
        raise DeltaRefusal("THESIS_INPUT", f"{unknown_id}: no open unknown")
    c = next((x for x in u.get("candidates", []) if x["label"] == candidate_label or (isinstance(x["label"], dict) and candidate_label in x["label"].values())), None)
    if c is None:
        raise DeltaRefusal("THESIS_INPUT", f"{unknown_id}: no candidate {candidate_label!r}")
    for ch in c["changes"]:
        new["base"] = apply_change(new["base"], ch)
        for p in ch["paths"]:
            new["origins"] = [o for o in new.get("origins", []) if o["path"] != p] + [{"path": p, "origin": "SOURCE", "ref": source["url"], "as_of": source["as_of"],
                                                                                     "quote": source["quote"], "status": "PARSER_EXTRACTED — pending owner review", "resolves": unknown_id}]
    u["status"] = "RESOLVED"; u["resolution"] = {"candidate": candidate_label, **{k: source[k] for k in ("url", "as_of", "quote")}, "available_at": source.get("available_at")}
    new["version"] = int(spec.get("version", 1)) + 1; new["parent_digest"] = spec_digest(spec); new["status"] = "DRAFT"
    new["spec_digest"] = spec_digest(new)
    return new


def rebind(spec: dict, case: dict, note: str) -> dict:
    """A new case version (e.g. a later filing) gives a NEW spec version bound to it; the old version stays as it was."""
    new = copy.deepcopy(spec)
    new["case"] = {**{k: v for k, v in spec.get("case", {}).items() if k not in ("version", "digest", "as_of", "file")},
                   "entity": case.get("entity"), "version": case.get("version"), "digest": w.digest(case), "as_of": case.get("as_of")}
    new["version"] = int(spec.get("version", 1)) + 1; new["parent_digest"] = spec_digest(spec); new["rebind_note"] = note; new["status"] = "DRAFT"
    new.pop("spec_digest", None)
    validate(new, case)
    new["spec_digest"] = spec_digest(new)
    return new


def compare_runs(old: dict, new: dict, old_case: dict | None = None, new_case: dict | None = None) -> dict:
    """Old vs new conclusion of the same thesis on two case versions: status, binding margin and per-period deltas.
    With both cases given, period-end rows are aligned by their end date (e.g. Jul–Dec 2026 at Q2 vs Oct–Dec 2026 at Q3).
    R03-33: when either run is under the full exact contract the deltas are exact (a legacy run's recorded values are read as recorded)."""
    if (old.get("precision") == w.PRECISION_FULL or new.get("precision") == w.PRECISION_FULL) and not w.full_active():
        with w.exact_full():
            return compare_runs(old, new, old_case, new_case) | {"precision": w.PRECISION_FULL, "contracts": [old.get("contract") or "LEGACY", new.get("contract") or "LEGACY"]}
    key = lambda r, c: (_period_end(c, r["period"]) or r["period"]) if c is not None and not r.get("checkpoint") else r["period"]
    po = {key(r, old_case): r for r in old["base"]["periods"]}; pn = {key(r, new_case): r for r in new["base"]["periods"]}
    rows = []
    for y in sorted(set(po) | set(pn)):
        a, b = po.get(y, {}).get("margin"), pn.get(y, {}).get("margin")
        ko, kn = po.get(y, {}).get("period"), pn.get(y, {}).get("period")
        lab = y if ko == kn or old_case is None else f"{y} ({ko or '—'} → {kn or '—'})"
        rows.append({"period": lab, "old": a, "new": b, "delta": w.s(_P(b) - _P(a)) if a is not None and b is not None else None})
    ms = lambda r: (r or {}).get("minimal_sets") if isinstance(r, dict) else None
    return {"old_status": old["base"]["status"], "new_status": new["base"]["status"], "old_margin": old["base"]["binding_margin"], "new_margin": new["base"]["binding_margin"],
            "margin_delta": w.s(_P(new["base"]["binding_margin"]) - _P(old["base"]["binding_margin"])) if old["base"]["binding_margin"] and new["base"]["binding_margin"] else None,
            "periods": rows, "old_minimal_sets": ms(old.get("minimal_sets")), "new_minimal_sets": ms(new.get("minimal_sets")),
            "old_search": {k: old["search"].get(k) for k in ("status", "tested", "passing", "failing")}, "new_search": {k: new["search"].get(k) for k in ("status", "tested", "passing", "failing")},
            "old_queue": [(q["id"], q.get("rank"), q.get("queue")) for q in old["queue"]["queue"]], "new_queue": [(q["id"], q.get("rank"), q.get("queue")) for q in new["queue"]["queue"]]}


# ---------------------------------------------------------------- draft text → proposed spec (fixed grammar; never code)

TEXT_RULES = (
    (re.compile(r"^\s*(?P<entity>[A-Z][A-Z.]{0,6})\s*:\s*cash available for operations (?:stays|remains) (?P<cmp>at or above|above) (?P<thr>-?[\d,]+(?:\.\d+)?)\s*(?P<ccy>[A-Z]{3})\s*(?:m|million|millions)\b.*?\b(?:from (?P<from>\d{4}) )?through (?P<through>\d{4})\s*\.?\s*$", re.I), "funds_cover"),
    (re.compile(r"^\s*(?P<entity>[A-Z][A-Z.]{0,6})\s*:\s*cash per (?:diluted )?share (?:is |stays )?(?P<cmp>at least|above) (?P<thr>-?[\d,]+(?:\.\d+)?)\s*(?P<ccy>[A-Z]{3})\b.*?\b(?:at the end of|at|in) (?P<through>\d{4})\s*\.?\s*$", re.I), "cash_per_share"),
)


def propose_from_text(text: str, case: dict, *, base: dict, origins: list) -> dict:
    """Deterministic proposal only. Anything outside the grammar is refused with the supported forms."""
    for rx, tpl in TEXT_RULES:
        m = rx.match(text or "")
        if not m:
            continue
        g = m.groupdict(); ccy = g["ccy"].upper()
        cmp_ = g["cmp"].lower(); op = ">=" if cmp_ in ("at or above", "at least") else ">"
        singles = [p["key"] for p in case["periods"] if p["from"] == p.get("to", p["from"]) and p["key"] in case.get("window_choices", case["window_years"])]
        spec = {"schema": SPEC_SCHEMA, "template": tpl, "entity": g["entity"].upper(), "currency": ccy, "unit": f"{ccy} millions",
                "case": {"entity": case.get("entity"), "version": case.get("version"), "digest": w.digest(case)}, "from": g.get("from") or (singles[0] if singles else None),
                "through": g["through"], "operator": op, "threshold": g["thr"].replace(",", ""), "financing_policy": "NO_NEW_FINANCING_INFLOWS",
                "base": base, "origins": origins, "domain": {"axes": [], "max_evaluations": 500}, "alternatives": [], "unknowns": [],
                "text": text, "proposed_by": "deterministic text grammar (no model)", "status": "DRAFT_PROPOSED", "version": 1}
        if tpl == "cash_per_share":
            spec["share_basis"] = "scenario_period_end"
        validate(spec, case)                                # unresolved entity / unit / period mismatches refuse here
        spec["spec_digest"] = spec_digest(spec)
        return spec
    raise DeltaRefusal("THESIS_UNSUPPORTED_TEXT", "draft text outside the supported forms: '<TICKER>: cash available for operations stays at or above <n> <CCY> m through <YYYY>' "
                       "or '<TICKER>: cash per diluted share is at least <n> <CCY> at the end of <YYYY>'")


# ---------------------------------------------------------------- whole run (C1–C4) and serialization

@_by_contract
def run_thesis(spec: dict, case: dict, *, solve: dict | None = None, lang="en") -> dict:
    validate(spec, case)
    a = engine_assumptions(spec); ev = evaluate(spec, case, a)
    out = {"schema": RESULT_SCHEMA, "spec_digest": spec_digest(spec), "spec_version": spec.get("version"), "entity": spec["entity"], "template": spec["template"],
           "formula": formula(spec, lang), "case": spec["case"], "base": _public(ev), "explanation": explain(spec, case, a, ev, lang),
           "search": search(spec, case) if (spec.get("domain") or {}).get("axes") else {"status": RUN_UNRES, "reason": "EMPTY_DOMAIN", "tested": 0},
           "minimal_sets": None, "queue": research_queue(spec, case), "solve": None, "limits": list(LIMITS), "status_note": "DRAFT — not owner-approved"}
    if spec.get("alternatives"):
        try:
            out["minimal_sets"] = minimal_failure_sets(spec, case)
        except DeltaRefusal as exc:
            out["minimal_sets"] = {"refused": str(exc)}
    solve = solve if solve is not None else [dict(r) for r in spec.get("reverse", [])] or None
    if solve:
        for s_ in solve:
            if s_.get("changes"):
                b = copy.deepcopy(spec["base"])
                for ch in s_.pop("changes"):
                    b = apply_change(b, ch)
                s_["base"] = b
        out["solve"] = [{"label": s_.get("label")} | solve_required(spec, case, **{k: v for k, v in s_.items() if k != "label"}) for s_ in solve]
    if w.full_active():
        out["precision"] = w.PRECISION_FULL; out["contract"] = "FULL_EXACT"
    out["result_digest"] = w.digest({k: v for k, v in out.items() if k != "result_digest"})
    return out


def dumps(spec: dict) -> str:
    return json.dumps(spec, sort_keys=True, indent=1, ensure_ascii=False)


def loads(text: str) -> dict:
    spec = json.loads(text)
    if spec.get("spec_digest") and spec["spec_digest"] != spec_digest(spec):
        raise DeltaRefusal("THESIS_SPEC", "spec digest does not match its content (edited outside the tool?) — re-save to create a new version")
    return spec


def witness_core(spec: dict) -> str:
    """R03-37: what a saved inverse search describes. A later version that changes any of it no longer carries that search."""
    return w.digest({k: spec.get(k) for k in ("schema", "template", "operator", "threshold", "from", "through", "base", "case", "share_basis", "checkpoints", "unit", "release_conditions")})


class ThesisStore:
    """Append-only, digest-checked journal of spec versions (never rewrites an earlier version)."""

    def __init__(self, root):
        self.root = validate_root(root); self.path = self.root / "theses.jsonl"                # R03-37: the folder is created by the first write, never by reading

    @contextmanager
    def _locked(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.root / ".lock", "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def records(self) -> list[dict]:
        from v9.delta import history_presence as HP
        if not self.path.exists():
            HP.check_thesis(self.path, None)                                    # R0340-HIST-01: a deleted journal that other records show existed is not an empty one
            return []
        from v9.delta import jsonl_tail as JT                                    # R0338-TORN-01: a torn last line is not a record
        recs = JT.records(self.path)                                            # R0339-WB-JOURNAL: a damaged line is JOURNAL_DAMAGED
        HP.check_thesis(self.path, recs)                                        # R0340-HIST-01: nor is a copy put back without the versions other records cite
        return recs

    def save(self, spec: dict, *, thesis_id: str, note: str = "") -> dict:
        if "inverse_witness" in spec and (spec["inverse_witness"] or {}).get("core") != witness_core(spec):
            spec = {k: v for k, v in spec.items() if k != "inverse_witness"}                       # edited, rebound or corrected since the search
        content = lambda x: w.digest({k: v for k, v in x.items() if k not in ("spec_digest", "version", "parent_digest")})
        with self._locked():
            recs = [r for r in self.records() if r["thesis_id"] == thesis_id]
            if recs and content(recs[-1]["spec"]) == content(spec):
                return recs[-1]                               # idempotent: same content, no new version
            if spec.get("template") == "cash_per_share" and not spec_full(spec):
                why = scale_limited(spec, self.case((spec.get("case") or {}).get("digest")))
                if why:                                       # R03-36: no new version under the unconverted per-share rule
                    raise DeltaRefusal("THESIS_UNITS", why)
            spec = copy.deepcopy(spec); spec["version"] = len(recs) + 1                 # the journal numbers versions
            if recs:
                spec["parent_digest"] = recs[-1]["spec_digest"]
            spec.pop("spec_digest", None); spec["spec_digest"] = spec_digest(spec)
            rec = {"thesis_id": thesis_id, "version": len(recs) + 1, "saved_at": now_ts(), "note": note, "spec_digest": spec["spec_digest"], "spec": spec}
            from v9.delta import jsonl_tail as JT
            JT.seal(self.path)
            with open(self.path, "a") as fh:
                fh.write(canonical(rec) + "\n")
            return rec

    def get(self, thesis_id: str, version: int | None = None) -> dict:
        recs = [r for r in self.records() if r["thesis_id"] == thesis_id]
        if not recs:
            raise DeltaRefusal("THESIS", f"no thesis {thesis_id}")
        rec = recs[-1] if version is None else next((r for r in recs if r["version"] == version), None)
        if rec is None:
            raise DeltaRefusal("THESIS", f"{thesis_id}: no version {version}")
        if spec_digest(rec["spec"]) != rec["spec_digest"]:
            raise DeltaRefusal("THESIS", f"{thesis_id} v{rec['version']}: stored digest mismatch")
        from v9.delta.contracts import require_supported
        require_supported("thesis.spec", (rec.get("spec") or {}).get("schema"), f"{thesis_id} v{rec['version']}")      # R03-39 W06: integrity first, then the version
        return rec

    def save_case(self, case: dict) -> str:
        """The exact case a spec is bound to, stored content-addressed (write-once; identical content is a no-op)."""
        dg = w.digest(case); d = self.root / "cases"; d.mkdir(parents=True, exist_ok=True); p = d / f"{dg}.json"
        if p.exists():
            if w.digest(json.loads(p.read_text())) != dg:
                raise DeltaRefusal("THESIS", f"bound case {dg[:12]} on disk does not match its address")
            return dg
        from v9.delta import chronology as _CH                              # R03-10: no NEW case may cite what was not public by its cutoff
        au = _CH.case_cutoff_audit(case)
        if au["status"] == "CITES_AFTER_CUTOFF":
            v = au["violations"][0]
            raise DeltaRefusal("CASE_CITES_AFTER_CUTOFF", f"{len(au['violations'])} citation(s) after the information cutoff {au['cutoff']}, e.g. {v['path']} available {v['available_at']}")
        p.write_text(json.dumps(case, ensure_ascii=False, sort_keys=True))
        return dg

    def case(self, digest: str) -> dict:
        if not re.fullmatch(r"[0-9a-f]{64}", digest or ""):
            raise DeltaRefusal("THESIS", "bad case address")
        p = self.root / "cases" / f"{digest}.json"
        if not p.exists():
            raise DeltaRefusal("THESIS", f"bound case {digest[:12]} is not stored with the thesis journal")
        c = json.loads(p.read_text())
        if w.digest(c) != digest:
            raise DeltaRefusal("THESIS", f"bound case {digest[:12]} does not match its address")
        return c

    def parent(self, thesis_id: str, spec: dict) -> dict | None:
        pd = spec.get("parent_digest")
        return next((r for r in self.records() if r["thesis_id"] == thesis_id and r["spec_digest"] == pd), None) if pd else None

    def ids(self) -> list[str]:
        return list(dict.fromkeys(r["thesis_id"] for r in self.records()))
