"""TSX/CAD ETF exposure layer (R03 C5). Deterministic; no network. A CARD holds dated, sourced fields; HOLDINGS are a
dated snapshot that is either COMPLETE (the sponsor's full file) or PARTIAL (e.g. ETF Facts top 10) and is never
rescaled to 100%. Identity of a holding line = exchange + market (trading) currency; the sponsor's valuation-currency
column is not the trading currency. Company exposure is keyed by issuer, so dual listings are not double counted.

look_through()  observed weight of one issuer, split into modeled (a company case exists), unmodeled (held, no case)
                and unmatched (no issuer key) weight, plus what the snapshot does not show (PARTIAL coverage).
overlap()       sum over common issuers of min(weight_A, weight_B), ONLY for two COMPLETE long-only physical snapshots on
                the same date; otherwise refused with the reason.
compare()       up to three cards field by field with each field's own date; a performance ranking is refused unless
                every fund has the same measure, interval, currency and price/NAV basis."""
from __future__ import annotations

import csv
import io
import re
from decimal import Decimal as D

from v9.delta import isolation as _ISO                 # R03-48 wp: CSV text is parsed only by the protected reader
from v9.delta.contracts import DeltaRefusal

CARD_SCHEMA = "yuclaw.etf.card/1"
STRUCTURES = ("physical_equity", "synthetic_total_return_swap", "covered_call_equity", "physical_unknown")
MAX_COMPARE = 3


def parse_blackrock_csv(text: str) -> dict:
    """The sponsor's holdings CSV: first line 'Fund Holdings as of,"Mon D, YYYY"', then a header row."""
    lines = text.lstrip("﻿").split("\n")
    m = re.match(r'Fund Holdings as of,"?([A-Z][a-z]{2}) (\d{1,2}), (\d{4})"?', lines[0].strip())
    if not m:
        raise DeltaRefusal("ETF_HOLDINGS", "no 'Fund Holdings as of' date line")
    mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].index(m.group(1)) + 1
    as_of = f"{m.group(3)}-{mon:02d}-{int(m.group(2)):02d}"
    hdr = next(i for i, l in enumerate(lines) if l.startswith("Ticker,"))
    rows = []
    for r in _ISO.csv_dicts("\n".join(lines[hdr:])):
        if not r.get("Ticker") or r.get("Weight (%)") in (None, ""):
            continue
        rows.append({"ticker": r["Ticker"].strip(), "name": r["Name"].strip(), "asset_class": r["Asset Class"].strip(), "sector": r.get("Sector", "").strip(),
                     "weight": str(D(r["Weight (%)"].replace(",", ""))), "exchange": r["Exchange"].strip(), "valuation_currency": r["Currency"].strip(),
                     "market_currency": (r.get("Market Currency") or "").strip(), "location": r.get("Location", "").strip()})
    tot = sum(D(r["weight"]) for r in rows)
    return {"as_of": as_of, "completeness": "COMPLETE", "rows": rows, "weight_total": str(tot), "source_kind": "SPONSOR_FULL_HOLDINGS_FILE"}


def partial_holdings(as_of: str, rows: list[dict], total_count: int | None, source_kind: str) -> dict:
    tot = sum(D(r["weight"]) for r in rows)
    return {"as_of": as_of, "completeness": "PARTIAL", "rows": rows, "weight_total": str(tot), "holdings_count": total_count, "source_kind": source_kind,
            "note": f"only {len(rows)} positions ({tot}%) are disclosed in this document; the rest is not shown and is never rescaled"}


def line_identity(row: dict) -> dict:
    """Venue and trading currency of a holding line. The valuation currency column is reported separately."""
    if row.get("asset_class") not in ("Equity",):
        return {"status": "NOT_A_LISTED_EQUITY_LINE", "asset_class": row.get("asset_class")}
    ex, mc = row.get("exchange"), row.get("market_currency")
    if not ex or ex == "-" or not mc:
        return {"status": "UNVERIFIED_LINE", "reason": "exchange or market currency missing"}
    mic = {"Toronto Stock Exchange": "XTSE", "New York Stock Exchange Inc.": "XNYS", "NASDAQ": "XNAS"}.get(ex) or ("XNYS" if ex.startswith("New York Stock Exch") else None)
    return {"status": "OBSERVED_IN_SPONSOR_FILE", "mic": mic, "exchange": ex, "trading_currency": mc, "valuation_currency": row.get("valuation_currency"),
            "tsx_cad_line": mic == "XTSE" and mc == "CAD"}


def concentration(h: dict) -> dict:
    eq = sorted((r for r in h["rows"] if r.get("asset_class", "Equity") == "Equity"), key=lambda r: -D(r["weight"]))
    top = lambda n: str(sum((D(r["weight"]) for r in eq[:n]), D(0)))
    out = {"as_of": h["as_of"], "completeness": h["completeness"], "top1": top(1), "top3": top(3), "top10": top(10), "positions_shown": len(eq),
           "largest": [(r["name"], r["weight"]) for r in eq[:3]]}
    if h["completeness"] != "COMPLETE":
        out["note"] = "partial snapshot: concentration of the undisclosed remainder is unknown"
    return out


# R03-45 zh (order s28): ordinary holdings, derivatives, collateral, cash and unknown allocation are kept apart. The asset-class words are
# the sponsor's own; a class not on these lists is "other / not classified", never folded into cash.
_CASH = ("cash", "money market", "cash equivalents")
_DERIV = ("fx", "futures", "future", "swap", "swaps", "option", "options", "forward", "forwards", "derivative", "derivatives")


def non_equity_kind(asset_class) -> str:
    """CASH | DERIVATIVE | COLLATERAL | OTHER for a non-equity, non-fund holding line (read from the sponsor's asset-class word)."""
    a = str(asset_class or "").strip().lower()
    if "collateral" in a or "margin" in a:
        return "COLLATERAL"
    if a in _DERIV or any(a.startswith(d + " ") for d in _DERIV):
        return "DERIVATIVE"
    if a in _CASH:
        return "CASH"
    return "OTHER"


def _split(h: dict) -> dict:
    out = {"CASH": D(0), "DERIVATIVE": D(0), "COLLATERAL": D(0), "OTHER": D(0)}
    for r in h["rows"]:
        ac = r.get("asset_class", "Equity")
        if ac not in ("Equity", "Investment fund"):
            out[non_equity_kind(ac)] += D(r["weight"])
    return out


def look_through(card: dict, issuer_key: str, issuer_keys: dict, modeled: set) -> dict:
    """Observed weight of `issuer_key` in this card's snapshot and the modeled/unmodeled/unmatched split of the fund."""
    h = card.get("holdings")
    if not h:
        return {"status": "NO_HOLDINGS", "reason": card.get("holdings_unavailable", "no dated holdings in the retrieved sources")}
    held = {}; unmatched = D(0); other = D(0); funds = D(0)
    for r in h["rows"]:
        wgt = D(r["weight"])
        if r.get("asset_class") == "Investment fund":                   # a held fund is its own category: not cash, not looked through here
            funds += wgt; continue
        if r.get("asset_class", "Equity") != "Equity":
            other += wgt; continue
        k = issuer_keys.get(r["ticker"]) or issuer_keys.get(r["name"])
        if k is None:
            unmatched += wgt; continue
        held[k] = held.get(k, D(0)) + wgt                               # one issuer, several lines → one exposure
    mod = sum((v for k, v in held.items() if k in modeled), D(0)); unmod = sum((v for k, v in held.items() if k not in modeled), D(0))
    shown = D(h["weight_total"]); sp = _split(h)
    # R03-49 wr (R0349-WR-LT-PARTIAL-01): an issuer absent from a PARTIAL snapshot (top positions only) is not shown, not "not held": no zero
    # is inferred. Only a COMPLETE file supports NOT_HELD_IN_SNAPSHOT with weight 0.
    if issuer_key in held:
        status, weight = "OBSERVED", str(held[issuer_key])
    elif h["completeness"] == "COMPLETE":
        status, weight = "NOT_HELD_IN_SNAPSHOT", "0"
    else:
        status, weight = "NOT_SHOWN_IN_PARTIAL_SNAPSHOT", None
    extra = {}
    if status == "OBSERVED":                                            # R03-49 wr (R0349-WR-LT-ROUNDED-01): a listed line published as 0.00 is a
        lines = [r["weight"] for r in h["rows"] if r.get("asset_class", "Equity") == "Equity" and (issuer_keys.get(r["ticker"]) or issuer_keys.get(r["name"])) == issuer_key]
        if D(weight) == 0:                                              # position rounded to zero (or zero), bounded by half a unit of the
            extra = {"weight_state": "LISTED_ROUNDED_TO_ZERO", "weight_upper_bound": max((rounding_bound(x) for x in lines), key=D)}   # published decimals
        else:
            extra = {"weight_state": "STATED"}
    return {"status": status, "fund": card["ticker"], "issuer": issuer_key, "as_of": h["as_of"], "completeness": h["completeness"], **extra,
            "weight": weight, "modeled_weight": str(mod), "unmodeled_weight": str(unmod), "unmatched_weight": str(unmatched),
            "cash_and_other_weight": str(other), "held_fund_weight": str(funds), "not_shown_weight": str(D(100) - shown) if h["completeness"] == "PARTIAL" else "0",
            "cash_weight": str(sp["CASH"]), "derivative_weight": str(sp["DERIVATIVE"]), "collateral_weight": str(sp["COLLATERAL"]), "other_unclassified_weight": str(sp["OTHER"]),   # R03-45 zh: read-time split of cash_and_other
            "file_residual_weight": str(D(100) - shown) if h["completeness"] == "COMPLETE" else "0",
            "note": "weights are the sponsor's dated portfolio weights; a company cash result does not imply an equal change in the ETF's price or return"}


def rounding_bound(published: str) -> str:
    """Half a unit of the last decimal the sponsor published ('0.00' -> '0.005'): a line shown as 0.00 holds less than this (or nothing)."""
    t = str(published).strip()
    n = len(t.split(".", 1)[1]) if "." in t else 0
    return str(D(5).scaleb(-(n + 1)))


def _line_key(r: dict):
    """A holding line's own identity when no issuer key exists: its exchange and ticker (never the ticker alone)."""
    ex = str(r.get("exchange") or "").strip(); tk = str(r.get("ticker") or "").strip()
    return f"line?:{ex}:{tk}" if ex and ex != "-" and tk else None


def overlap(a: dict, b: dict, issuer_keys: dict) -> dict:
    ha, hb = a.get("holdings"), b.get("holdings")
    why = []
    for c, h in ((a, ha), (b, hb)):
        if not h:
            why.append(f"{c['ticker']}: no holdings")
        elif h["completeness"] != "COMPLETE":
            why.append(f"{c['ticker']}: {h['completeness']} snapshot ({h['as_of']})")
        if h and h.get("completeness") == "COMPLETE":
            from v9.delta.etfrel import physical_weight_issue, WEIGHT_REASONS
            from decimal import InvalidOperation
            try:
                positions = [{"type": "DIRECT_EQUITY" if r.get("asset_class", "Equity") == "Equity" else "OTHER",
                              "line": _line_key(r), "name": r.get("name"), "lot_id": r.get("lot_id"),
                              "weight": str(D(r["weight"]) / 100)} for r in h["rows"]]
                issue = physical_weight_issue({"positions": positions})
            except (KeyError, TypeError, InvalidOperation, DeltaRefusal):
                issue = "INVALID_WEIGHT"
            if issue:
                why.append(f'{c["ticker"]}: {WEIGHT_REASONS[issue][0]}')
        if c.get("structure") != "physical_equity":
            why.append(f"{c['ticker']}: structure {c.get('structure')} (economic exposure is not ordinary holdings)")
    if ha and hb and ha["as_of"] != hb["as_of"]:
        why.append(f"different snapshot dates {ha['as_of']} vs {hb['as_of']}")
    if why:
        return {"status": "REFUSED", "reasons": why}

    def by_issuer(h):
        # R03-45 zh (order s28): a line with no issuer key is matched only to the same exchange line (exchange + ticker), never by its ticker
        # alone (on 16104411 two different exchanges' lines with one ticker counted as one issuer); a line with neither is not matched at all.
        out, lines, part = {}, {}, {"issuer_keyed": D(0), "line_only": D(0), "no_identity": D(0)}
        for r in h["rows"]:
            if r.get("asset_class", "Equity") != "Equity":
                continue
            wgt = D(r["weight"]); k = issuer_keys.get(r["ticker"]) or issuer_keys.get(r.get("name"))
            if k is None:
                k = _line_key(r)
                part["line_only" if k else "no_identity"] += wgt
                if k is None:
                    continue
            else:
                part["issuer_keyed"] += wgt
            out[k] = out.get(k, D(0)) + wgt; lines[k] = lines.get(k, 0) + 1
        return out, lines, part
    (wa, la, pa), (wb, lb, pb) = by_issuer(ha), by_issuer(hb)
    common = sorted(set(wa) & set(wb), key=lambda k: -min(wa[k], wb[k]))
    line_matched = sum((min(wa[k], wb[k]) for k in common if k.startswith("line?:")), D(0))

    def side(c, h, p, lines, wts):
        sp = _split(h)
        return {"fund": c["ticker"], "issuer_keyed_weight": str(p["issuer_keyed"]), "line_only_weight": str(p["line_only"]), "no_identity_weight": str(p["no_identity"]),
                "cash_weight": str(sp["CASH"]), "derivative_weight": str(sp["DERIVATIVE"]), "collateral_weight": str(sp["COLLATERAL"]), "other_unclassified_weight": str(sp["OTHER"]),
                "held_fund_weight": str(sum((D(r["weight"]) for r in h["rows"] if r.get("asset_class") == "Investment fund"), D(0))), "file_residual_weight": str(D(100) - D(h["weight_total"])),
                "merged_issuer_lines": [{"issuer": k, "lines": n, "weight": str(wts[k])} for k, n in sorted(lines.items()) if n > 1 and not k.startswith("line?:")]}
    return {"status": "COMPUTED", "as_of": ha["as_of"], "overlap_percent": str(sum((min(wa[k], wb[k]) for k in common), D(0))), "common_issuers": len(common),
            "largest": [(k, str(min(wa[k], wb[k]))) for k in common[:5]], "definition": "sum over common issuers of min(weight A, weight B); same date, complete, physical equity",
            "line_matched_percent": str(line_matched), "sides": [side(a, ha, pa, la, wa), side(b, hb, pb, lb, wb)],
            "identity_rule": "a line with no issuer key counts only against the same exchange line (exchange and ticker); a line with neither is not matched and its weight is shown, not guessed",
            "limitation": "holdings keyed only by listing line (line:<MIC>:<ticker>) are not merged across exchanges; overlap through unverified dual listings may be understated"}


def compare(cards: list[dict]) -> dict:
    if not 1 <= len(cards) <= MAX_COMPARE:
        raise DeltaRefusal("ETF_COMPARE", f"compare 1 to {MAX_COMPARE} funds")
    fields = ("exposure", "structure", "trading_currency", "fx_policy", "distribution_policy", "benchmark")
    rows = [{"field": f, "values": [c.get(f) for c in cards]} for f in fields]
    fees = [{"ticker": c["ticker"], "components": c.get("fees", [])} for c in cards]
    hold = [{"ticker": c["ticker"], **(concentration(c["holdings"]) if c.get("holdings") else {"status": "NO_HOLDINGS"})} for c in cards]
    perf = [c.get("performance") for c in cards]
    basis = {(p or {}).get("basis_key") for p in perf}
    if None in basis or len(basis) != 1:
        ranking = {"status": "REFUSED", "reason": "performance figures do not share one measure, interval, currency and price/NAV basis (or are missing); shown side by side only"}
    else:
        ranking = {"status": "SAME_BASIS", "basis": basis.pop()}
    return {"tickers": [c["ticker"] for c in cards], "fields": rows, "fees": fees, "concentration": hold, "performance": perf, "ranking": ranking,
            "fee_note": "fee components are shown as published with their periods; MER already includes the management fee and is never added to it"}


def check_card(card: dict) -> dict:
    why = []
    if card.get("schema") != CARD_SCHEMA:
        why.append("schema")
    if card.get("trading_currency") != "CAD" or not str(card.get("listing_id", "")).startswith("XTSE:"):
        why.append("not a TSX/CAD line")
    if card.get("structure") not in STRUCTURES:
        why.append(f"structure {card.get('structure')}")
    for f in card.get("fees", []):
        if not f.get("as_of") and not f.get("period"):
            why.append(f"fee {f.get('component')}: no date or period")
    h = card.get("holdings")
    if h and h["completeness"] == "PARTIAL" and D(h["weight_total"]) >= 100:
        why.append("partial holdings cannot total 100%")
    if why:
        raise DeltaRefusal("ETF_CARD", f"{card.get('ticker')}: " + "; ".join(why))
    return card


# ---------------------------------------------------------------- R03-26 W01: two dated return observations under the compare() rule
# compare() above refuses a ranking unless every fund shares one measure, interval, currency and price/NAV basis. compare_returns() applies
# that same rule field by field to two return observations read from archived table cells, and says which field stops the comparison:
#   INCOMPATIBLE  a field is stated on both sides and differs (periods, price vs NAV, reinvestment, fee treatment, measure, currency, unit);
#   LIMITED       nothing stated differs, but a field is not stated (or a split adjustment is not verified): side by side only;
#   SAME_BASIS    every field is stated and equal: the difference of the two past returns is shown, labelled; it is not a ranking.
# A basis is STATED only with a quotation found in the same archived document; otherwise it stays NOT_STATED. Nothing is normalized,
# annualized, converted or fee-adjusted; a fee is never subtracted from a return (a stated net return already includes it).
RETURN_OBS_SCHEMA = "yuclaw.etf-return-observation/1"
RETURN_CMP_SCHEMA = "yuclaw.etf-return-comparison/1"
RETURN_CHOICES = {"measure": ("ANNUALIZED", "CUMULATIVE", "CALENDAR_YEAR"), "price_nav": ("NAV", "MARKET_PRICE"), "reinvestment": ("REINVESTED", "NOT_REINVESTED"),
                  "fee_treatment": ("NET_OF_FEES", "BEFORE_FEES"), "split": ("NO_CORPORATE_ACTION_KNOWN", "ADJUSTED_STATED", "NOT_VERIFIED")}
_INTERVAL = re.compile(r"^\s*(\d{1,2})\s*(y|yr|yrs|year|years|an|ans|m|mo|mos|month|months|mois)\.?\s*$", re.I)


def interval_months(header: str | None):
    """Months covered by a return column, read only from its own header ('1y', '3 yr', '6 mo', '10 Years'); None when the header states no
    fixed length (YTD, since inception, a calendar year): such a column is never given a guessed length."""
    m = _INTERVAL.match(header or "")
    if not m:
        return None
    n = int(m.group(1)); u = m.group(2).lower()
    return n * 12 if u.startswith(("y", "a")) else n


def _stated(f):
    return isinstance(f, dict) and f.get("state") == "STATED"


def compare_returns(a: dict, b: dict, *, class_conflict_rule: bool = True) -> dict:
    """a, b: yuclaw.etf-return-observation/1 bodies (see etfcmp_view.observation). Deterministic; no network; nothing is written."""
    for o in (a, b):
        if o.get("schema") != RETURN_OBS_SCHEMA:
            raise DeltaRefusal("ETF_COMPARE", "not a return observation")
    incompat, limited, assumptions = [], [], []
    ia, ib = a["interval"], b["interval"]
    if ia.get("months") is None or ib.get("months") is None:
        limited.append("INTERVAL_NOT_STATED")
    elif ia["months"] != ib["months"]:
        incompat.append("INTERVAL_DIFFERS")
    for f, code in (("period_end", "PERIOD_END"), ("measure", "MEASURE"), ("price_nav", "PRICE_NAV"), ("reinvestment", "REINVESTMENT"), ("fee_treatment", "FEE_TREATMENT"), ("unit", "UNIT")):
        fa, fb = a[f], b[f]
        if _stated(fa) and _stated(fb):
            if fa["value"] != fb["value"]:
                incompat.append(f"{code}_DIFFERS")
        else:
            limited.append(f"{code}_NOT_STATED")
    if a["fund"].get("trading_currency") != b["fund"].get("trading_currency"):
        incompat.append("CURRENCY_DIFFERS")
    fa_, fb_ = a["fund"], b["fund"]                                       # R03-42 wf (WF-05): one ticker on one exchange is one line; two declared classes for it conflict
    if class_conflict_rule and fa_.get("ticker") and fa_.get("ticker") == fb_.get("ticker") and fa_.get("mic") == fb_.get("mic") and (fa_.get("share_class") or "").strip().casefold() != (fb_.get("share_class") or "").strip().casefold():
        incompat.append("SAME_LISTING_CLASS_CONFLICT")                   # added only in that case: every other comparison keeps its result digest
    for o, side in ((a, "A"), (b, "B")):
        sp = o["split"]["value"]
        if sp == "NOT_VERIFIED":
            limited.append(f"SPLIT_ADJUSTMENT_NOT_VERIFIED_{side}")
        elif sp == "NO_CORPORATE_ACTION_KNOWN":
            assumptions.append(f"NO_CORPORATE_ACTION_KNOWN_{side}")
        if o["fund"].get("identity_basis") != "QUOTED":
            assumptions.append(f"FUND_IDENTITY_DECLARED_{side}")
    state = "INCOMPATIBLE" if incompat else ("LIMITED" if limited else "SAME_BASIS")
    va, vb = D(a["value"]["raw"].replace(",", "")), D(b["value"]["raw"].replace(",", ""))
    out = {"schema": RETURN_CMP_SCHEMA, "state": state, "incompatible": incompat, "limited": limited, "assumptions": assumptions,
           "values": [{"fund": o["fund"]["ticker"], "value": str(v), "unit": o["unit"].get("value"), "interval_months": o["interval"].get("months"), "period_end": o["period_end"].get("value")} for o, v in ((a, va), (b, vb))],
           "difference_pp": str(va - vb) if state == "SAME_BASIS" else None,
           "difference_rule": "shown only when every basis field is stated and equal; a difference of two past returns, not a ranking, forecast or recommendation",
           "fees": _fees(a, b), "ranking": None,
           "fee_rule": "returns are compared as published; no fee is subtracted or added (a stated net-of-fees return already includes it; MER already includes the management fee)"}
    out["result_digest"] = _rdigest(out)
    out["hedging"] = hedging_basis(a, b)                                  # R03-43 xk (WF-06): derived disclosure, never part of the /1 result digest
    return out


# R03-43 xk (WF-06): currency hedging is not a field of yuclaw.etf-return-observation/1, so a hedged and an unhedged line trading in the same
# currency can reach SAME_BASIS. The saved /1 state and its digest are kept (changing them is an owner/contract decision: see the isolated
# /2 proposal in the R03-43 evidence); every result view instead carries this derived disclosure, so a SAME_BASIS difference is never
# presented as hedging-verified. Distinguishing confirmed-same / known-different / missing hedging needs a format that records a quoted
# hedging policy; /1 records none, so every /1 pair is NOT_RECORDED (not established), whatever its state.
def hedging_basis(a: dict, b: dict) -> dict:
    """The hedging dimension of two /1 return observations: never recorded, never established."""
    return {"state": "NOT_RECORDED", "established": False, "affects_difference": True,
            "rule": "a return observation of this format records no currency hedging; a difference between a hedged and an unhedged line in the same currency includes the hedge result"}


def saved_result(res: dict) -> dict:
    """The /1 result exactly as it was saved before R03-43 (the derived hedging disclosure is recomputed on every view, never stored)."""
    return {k: v for k, v in res.items() if k != "hedging"}


def _fees(a, b) -> dict:
    rows = [{"fund": o["fund"]["ticker"], **(o.get("fee") or {"state": "NOT_OBSERVED"})} for o in (a, b)]
    if any(r.get("state") != "STATED" for r in rows):
        st = "FEE_NOT_OBSERVED"
    elif any(not r.get("period") for r in rows):
        st = "FEE_PERIOD_NOT_STATED"
    elif rows[0]["period"] != rows[1]["period"]:
        st = "FEE_PERIOD_DIFFERS"
    else:
        st = "SAME_STATED_PERIOD"
    return {"state": st, "rows": rows, "note": "fees are shown as published with their stated periods; they are never netted against a return"}


def _rdigest(out: dict) -> str:
    import hashlib, json as _json
    return hashlib.sha256(_json.dumps({k: v for k, v in out.items() if k not in ("result_digest", "hedging")}, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


LATER_RULES = {"SAME_LISTING_CLASS_CONFLICT": "R03-42 WF-05"}


def reproduce_returns(body: dict) -> dict:
    """IR42-04: a saved return comparison recomputed from its stored observations. REPRODUCED when the digest matches;
    RECOMPUTED_UNDER_LATER_RULE when it differs ONLY because a rule added later (LATER_RULES) now applies — the stored result is
    exactly what the earlier rule gives, and the current answer is shown beside it; NOT_REPRODUCED otherwise (the data changed)."""
    again = compare_returns(body["a"], body["b"]); stored = (body.get("result") or {}).get("result_digest")
    if again["result_digest"] == stored:
        return {"state": "REPRODUCED", "again": again, "rules": []}
    rules = [c for c in again["incompatible"] if c in LATER_RULES]
    if rules and compare_returns(body["a"], body["b"], class_conflict_rule=False)["result_digest"] == stored:
        return {"state": "RECOMPUTED_UNDER_LATER_RULE", "again": again, "rules": [{"code": c, "since": LATER_RULES[c]} for c in rules]}
    return {"state": "NOT_REPRODUCED", "again": again, "rules": []}
