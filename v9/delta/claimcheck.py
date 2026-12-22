"""Deterministic checks of what a proposed amount CLAIMS about its cited table cell (R03-45 zc; order §08, A15.02/A15.08). Pure, read-only.

A proposal for a printed amount (quotecheck) may also state what the number means: the measure (row label), the period end, the scale,
the currency, the entity, whether it is a reported (historical) amount, a per-unit denominator, and that it is only PROPOSED. Each stated
claim is compared on its own with what the cited archived document itself prints for the cell that holds the proposed number:

  MEASURE        the row of the quotation is the named measure;
  VALUE / SIGN   a cell of that row prints the number, with the same sign (parentheses or a minus count as negative);
  PERIOD         the cell's column is dated with the claimed period end;
  SCALE          the table or document states the claimed scale (units, thousands, millions …);
  CURRENCY       the table or document states the claimed currency;
  ENTITY         the claimed name is printed in the document (a printed name does not prove which entity a table reports);
  CONFLICT       no other cell of this document prints a different number for the same row label, period and scale;
  LATER_VERSION  a later archived document at the same address prints the same number for that row and period;
  BASIS          a claimed reported (historical) amount is not dated after the document was published;
  DENOMINATOR    never established here: a per-share or ratio denominator is not read from documents on this path.

States: PASS, FAIL, NOT_PROVIDED (the proposal does not claim it), NOT_STATED (the document does not state it: the claim is an unverified
assumption), NOT_CHECKED (no deterministic relation on this path), AMBIGUOUS, and for LATER_VERSION NONE / SAME_IN_LATER / DIFFERS_IN_LATER.
Nothing missing is filled in and nothing is chosen for the customer. The result proposes nothing new: the "supported alternative" is only
what the same document prints for the claimed period (or for the cell found), with its own date, scale and currency and its location.
No AI-authorship judgement is made: the checks compare stated claims with printed characters, whoever wrote the proposal."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from v9.delta import srcindex as SI, tables as TB

CLAIM_FIELDS = {"measure": 120, "period_end": 10, "scale": 16, "currency": 3, "entity": 120, "basis": 12, "per": 40, "status": 12}
CLAIMS = ("MEASURE", "VALUE", "SIGN", "PERIOD", "SCALE", "CURRENCY", "ENTITY", "CONFLICT", "LATER_VERSION", "BASIS", "DENOMINATOR")
FAILING = ("FAIL", "DIFFERS_IN_LATER")
OPEN = ("NOT_STATED", "NOT_CHECKED", "AMBIGUOUS")
SCALE_WORDS = {"1": 1, "unit": 1, "units": 1, "unité": 1, "unités": 1, "1000": 1000, "thousand": 1000, "thousands": 1000, "millier": 1000, "milliers": 1000,
               "1000000": 1_000_000, "million": 1_000_000, "millions": 1_000_000, "1000000000": 1_000_000_000, "billion": 1_000_000_000, "billions": 1_000_000_000,
               "milliard": 1_000_000_000, "milliards": 1_000_000_000}
BASES = ("HISTORICAL", "FORECAST", "SCHEDULED")
MAX_LATER = 5


class ClaimRefused(ValueError):
    def __init__(self, reason, detail=""):
        super().__init__(detail or reason); self.reason = reason


def typed(p: dict) -> dict:
    """The claim fields of a proposal, validated; {} when it states none. A status other than PROPOSED is refused outright."""
    out = {k: p[k] for k in CLAIM_FIELDS if p.get(k) not in (None, "")}
    if "status" in out and str(out["status"]).strip().upper() != "PROPOSED":
        raise ClaimRefused("PROPOSED_PRESENTED_AS_CONFIRMED", "a proposal cannot state that it is confirmed, accepted or verified")
    out.pop("status", None)
    if "period_end" in out and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", out["period_end"], re.ASCII):
        raise ClaimRefused("CLAIM_FIELD", "period_end: a date YYYY-MM-DD")
    if "scale" in out:
        sc = SCALE_WORDS.get(str(out["scale"]).strip().lower().replace(",", "").replace(" ", "").replace(" ", ""))
        if sc is None:
            raise ClaimRefused("CLAIM_FIELD", "scale: units, thousands, millions or billions (or 1, 1000, 1000000, 1000000000)")
        out["scale"] = sc
    if "currency" in out:
        if not re.fullmatch(r"[A-Za-z]{3}", out["currency"], re.ASCII):
            raise ClaimRefused("CLAIM_FIELD", "currency: a three-letter code")
        out["currency"] = out["currency"].upper()
    if "basis" in out:
        if str(out["basis"]).upper() not in BASES:
            raise ClaimRefused("CLAIM_FIELD", "basis: HISTORICAL, FORECAST or SCHEDULED")
        out["basis"] = str(out["basis"]).upper()
    return out


def _squash(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().casefold()


def _dec(v):
    try:
        return Decimal(str(v).replace(",", ""))
    except (InvalidOperation, ValueError):
        return None


def _cells(row):
    """(cell, |value| as Decimal, negative) for the numeric cells of a row."""
    out = []
    for v in row.get("values") or []:
        p = v.get("parsed") or {}
        if p.get("state") == "VALUE" and _dec(p.get("value")) is not None:
            out.append((v, abs(_dec(p["value"])), bool(p.get("negative")) or _dec(p["value"]) < 0))
    return out


def _period_end(v):
    return (v.get("period") or {}).get("end")


def _unit(v, doc):
    u = v.get("unit") or {}
    cur = u.get("currency") if u.get("state") == "SCOPED" else None
    sc = int(u["scale"]) if u.get("state") == "SCOPED" and u.get("scale") else None
    sym = (v.get("parsed") or {}).get("currency_symbol")
    return cur, sc, sym


def _published(meta):
    pubs = [p.get("published_at") for p in (meta or {}).get("publication") or [] if isinstance(p, dict) and isinstance(p.get("published_at"), str)]
    return min(pubs)[:10] if pubs else None


def _urls(meta):
    return {p.get("url") for p in (meta or {}).get("publication") or [] if isinstance(p, dict) and p.get("url")}


def _later_versions(root, sha, meta, label, end):
    """Later archived documents at the same address, and what each prints for this row label and period: NONE | SAME_IN_LATER |
    DIFFERS_IN_LATER, with the later values. At most MAX_LATER documents are opened (verified bytes only)."""
    pub, urls = _published(meta), _urls(meta)
    if not pub or not urls:
        return "NOT_CHECKED", []
    later = []
    for s2, m2 in sorted(((SI.load(root) or {}).get("documents") or {}).items()):
        if s2 != sha and _urls(m2) & urls and (_published(m2) or "") > pub:
            later.append((_published(m2), s2))
    if not later:
        return "NONE", []
    seen = []
    for p2, s2 in sorted(later)[:MAX_LATER]:
        op = SI.open_verified(root, s2)
        if not op or op.get("raw") is None:
            seen.append({"sha256": s2, "published": p2, "value": None, "state": "UNREADABLE"}); continue
        d2 = TB.extract(op["raw"]); vals = []
        for t in d2["tables"]:
            if t["status"] != "OK":
                continue
            for r in t["rows"]:
                if _squash(r["label"]) == _squash(label):
                    for c, a, neg in _cells(r):
                        if end is None or _period_end(c) == end:
                            vals.append((("-" if neg else "") + str(a), _unit(c, d2)[1]))
        seen.append({"sha256": s2, "published": p2, "value": vals[0][0] if len(set(vals)) == 1 else None, "scale": vals[0][1] if len(set(vals)) == 1 else None,
                     "state": "ROW_NOT_PRINTED" if not vals else "ONE_VALUE" if len(set(vals)) == 1 else "SEVERAL_VALUES"})
    return "SEEN", seen


def check(root, sha: str, raw: bytes, meta: dict | None, proposal: dict, claims: dict) -> dict:
    """The claim checks for one located printed amount. `claims` is typed(); `proposal` holds quote and value. Never raises on content."""
    ch = {k: "NOT_PROVIDED" for k in CLAIMS}; why = []; out = {"claims": ch, "explain": why, "document": None, "alternative": None}
    doc = TB.extract(raw)
    if doc.get("status") != "PARSED":
        for k in CLAIMS:
            ch[k] = "NOT_CHECKED"
        why.append({"code": "NO_TABLE_READING"}); return out
    v_prop = _dec(proposal.get("value")); quote = proposal.get("quote") or ""
    rows = [(t, r) for t, r in TB.match_quote(doc, quote) if r.get("values")]
    if not rows or v_prop is None:
        for k in CLAIMS:
            ch[k] = "NOT_CHECKED"
        why.append({"code": "NO_TABLE_ROW"}); return out
    t, row = rows[0] if len(rows) == 1 else (None, None)
    if row is None:
        for k in CLAIMS:
            ch[k] = "AMBIGUOUS"
        why.append({"code": "SEVERAL_ROWS", "n": len(rows)}); return out
    ch["MEASURE"] = "NOT_PROVIDED" if "measure" not in claims else ("PASS" if _squash(claims["measure"]) == _squash(row["label"]) else "FAIL")
    if ch["MEASURE"] == "FAIL":
        why.append({"code": "MEASURE", "claimed": claims["measure"], "printed": row["label"]})
    cells = _cells(row); hits = [c for c in cells if c[1] == abs(v_prop)]
    ch["VALUE"] = "PASS" if hits else "FAIL"
    if not hits:
        why.append({"code": "VALUE", "claimed": str(v_prop), "printed": [c[0]["parsed"]["raw"] for c in cells]})
    want = claims.get("period_end")
    pick = [c for c in hits if want and _period_end(c[0]) == want] or hits
    if len(pick) > 1 and len({_period_end(c[0]) for c in pick}) > 1:
        ch["PERIOD"] = "AMBIGUOUS"; why.append({"code": "PERIOD_SEVERAL", "dates": sorted({str(_period_end(c[0])) for c in pick})})
    cell = pick[0] if pick else None
    base = cell or next((c for c in cells if want and _period_end(c[0]) == want), None) or (cells[0] if cells else None)
    if base is None:
        return out
    bv, babs, bneg = base; cur, sc, sym = _unit(bv, doc); end = _period_end(bv)
    out["document"] = {"table": t["index"], "row": bv["row"], "col": bv["col"], "row_label": row["label"], "printed": bv["parsed"].get("raw"), "value": ("-" if bneg else "") + str(babs),
                       "period_end": end, "column_header": " ".join(bv.get("headers") or []) or None, "currency": cur, "currency_symbol": sym, "scale": sc,
                       "unit_statement": (bv.get("unit") or {}).get("statement"), "row_text": row.get("text")}
    if cell is not None:
        ch["SIGN"] = "PASS" if (v_prop < 0) == cell[2] else "FAIL"
        if ch["SIGN"] == "FAIL":
            why.append({"code": "SIGN", "claimed": str(v_prop), "printed": cell[0]["parsed"].get("raw")})
    else:
        ch["SIGN"] = "NOT_CHECKED"
    if want and ch["PERIOD"] != "AMBIGUOUS":
        ch["PERIOD"] = "NOT_STATED" if end is None else ("PASS" if end == want and cell is not None else "FAIL")
        if ch["PERIOD"] == "FAIL":
            why.append({"code": "PERIOD", "claimed": want, "printed": end, "header": out["document"]["column_header"],
                        "claimed_value_printed": [str(_period_end(c[0])) for c in hits]})
        elif ch["PERIOD"] == "NOT_STATED":
            why.append({"code": "PERIOD_NOT_STATED", "claimed": want})
    if "scale" in claims:
        ch["SCALE"] = "NOT_STATED" if sc is None else ("PASS" if sc == claims["scale"] else "FAIL")
        if ch["SCALE"] == "FAIL":
            why.append({"code": "SCALE", "claimed": claims["scale"], "printed": sc, "statement": out["document"]["unit_statement"],
                        "proposal_amount": str(abs(v_prop) * claims["scale"]), "document_amount": str(babs * sc)})
        elif ch["SCALE"] == "NOT_STATED":
            why.append({"code": "SCALE_NOT_STATED", "claimed": claims["scale"]})
    if "currency" in claims:
        dcur = cur or {"$": None}.get(sym)
        ch["CURRENCY"] = "NOT_STATED" if not dcur else ("PASS" if dcur == claims["currency"] else "FAIL")
        if ch["CURRENCY"] == "FAIL":
            why.append({"code": "CURRENCY", "claimed": claims["currency"], "printed": dcur})
        elif ch["CURRENCY"] == "NOT_STATED":
            why.append({"code": "CURRENCY_NOT_STATED", "claimed": claims["currency"]})
    if "entity" in claims:
        ch["ENTITY"] = "PASS" if _squash(claims["entity"]) and _squash(claims["entity"]) in _squash(doc.get("text")) else "FAIL"
        why.append({"code": "ENTITY_PRINTED" if ch["ENTITY"] == "PASS" else "ENTITY", "claimed": claims["entity"]})
    # conflicting values printed for the same row label, period and scale anywhere in this document
    others = set()
    for t2 in doc["tables"]:
        if t2["status"] != "OK":
            continue
        for r2 in t2["rows"]:
            if _squash(r2["label"]) != _squash(row["label"]):
                continue
            for c2, a2, n2 in _cells(r2):
                if _period_end(c2) == end and _unit(c2, doc)[1] == sc:
                    others.add(("-" if n2 else "") + str(a2))
    ch["CONFLICT"] = "FAIL" if len(others) > 1 else "PASS"
    if ch["CONFLICT"] == "FAIL":
        why.append({"code": "CONFLICT", "values": sorted(others)})
    st_, seen = _later_versions(root, sha, meta, row["label"], end)
    if st_ in ("NONE", "NOT_CHECKED"):
        ch["LATER_VERSION"] = st_
    else:
        mine = (("-" if bneg else "") + str(babs), sc)
        ch["LATER_VERSION"] = "SAME_IN_LATER" if all(s_["state"] == "ONE_VALUE" and (s_["value"], s_["scale"]) == mine for s_ in seen) else "DIFFERS_IN_LATER"
        why.append({"code": ch["LATER_VERSION"], "mine": mine[0], "later": [{k: s_[k] for k in ("published", "value", "state")} | {"sha256": s_["sha256"][:12], "differs": (s_["state"], s_["value"], s_.get("scale")) != ("ONE_VALUE",) + mine} for s_ in seen]})
    pub = _published(meta)
    if "basis" in claims:
        if end is None or pub is None:
            ch["BASIS"] = "NOT_STATED"; why.append({"code": "BASIS_NOT_STATED", "claimed": claims["basis"]})
        elif claims["basis"] == "HISTORICAL":
            ch["BASIS"] = "FAIL" if end > pub else "PASS"
            if end > pub:
                why.append({"code": "BASIS_FORECAST_AS_FACT", "end": end, "published": pub})
        elif claims["basis"] in ("FORECAST", "SCHEDULED"):
            ch["BASIS"] = "FAIL" if end <= pub else "PASS"
            if end <= pub:
                why.append({"code": "BASIS_PAST_AS_FORECAST", "end": end, "published": pub})
    if "per" in claims:
        ch["DENOMINATOR"] = "NOT_CHECKED"; why.append({"code": "DENOMINATOR", "claimed": claims["per"]})
    # the supported alternative: what the same row prints for the claimed period, else the cell found, with its own meaning
    if any(ch[k] in FAILING for k in CLAIMS):
        alt = next((c for c in cells if want and _period_end(c[0]) == want), None) or cell or base
        av, aabs, aneg = alt; acur, asc, _s = _unit(av, doc)
        out["alternative"] = {"table": t["index"], "row": av["row"], "col": av["col"], "row_label": row["label"], "printed": av["parsed"].get("raw"), "value": ("-" if aneg else "") + str(aabs),
                              "period_end": _period_end(av), "column_header": " ".join(av.get("headers") or []) or None, "currency": acur, "scale": asc,
                              "same_period_as_claimed": bool(want) and _period_end(av) == want, "later_version": ch["LATER_VERSION"]}
    return out


def outcome(claims: dict) -> tuple:
    """(outcome change, reason) from the claim states: any failing claim -> NOT_SUPPORTED; any open claim -> UNCERTAIN; else (None, None)."""
    bad = next((k for k in CLAIMS if claims.get(k) in FAILING), None)
    if bad:
        return "NOT_SUPPORTED", "CLAIM_" + bad
    open_ = next((k for k in CLAIMS if claims.get(k) in OPEN), None)
    return ("UNCERTAIN", "CLAIM_" + open_ + "_OPEN") if open_ else (None, None)
