"""ETF coverage and overlap uncertainty (V10 R03-11 W8). What is covered, by which kind of research, and what can honestly be
said about overlap. Weights stay as the sponsor reported them: nothing here rescales, adds across bases, or infers holdings.

Denominators: each decomposition is out of 100 units of ONE fund on ONE basis and one date. Ordinary holdings, sponsor
look-through and swap-reference exposure are never combined. A modeled issuer, a linked condition, a source-reviewed fact and an
owner-accepted decision are different dimensions; none of them predicts a fund return.

Overlap: with two complete, same-date, same-basis, long-only tables the declared measure is the sum over aligned issuers of the
minimum weight. With partial tables, the observed common positions give only a LOWER bound, and only under the stated long-only
100-unit assumptions; an upper bound is derived when the observed weights are exact and the remainders are unobserved names.
Remove those assumptions and the bound is withdrawn, not guessed."""
from __future__ import annotations

from decimal import Decimal as D

from v9.delta import etf as E, notebook as N, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.etf-coverage/1"


def decompose(view: dict) -> list[dict]:
    """One row per fund/basis. Categories sum to the denominator exactly, or the view is refused."""
    conds = {m["issuer"]: m["conditions"] for m in view["matrix"]}; out = []
    for f in view["funds"]:
        for b in f["bases"]:
            cat = {"modeled_evaluated": D(0), "linked_not_evaluated": D(0), "known_unmodeled": D(0)}; class_amb = []; rows = []
            for k, v in b["issuers"].items():
                val = D(v); cs = conds.get(k, [])
                if k.endswith("#class-not-stated"):
                    cat["known_unmodeled"] += val; class_amb.append({"issuer": k, "weight": w.s(val)}); rows.append({"issuer": k, "weight": w.s(val), "state": "CLASS_NOT_STATED"}); continue
                if any(c["evaluated"] for c in cs):
                    cat["modeled_evaluated"] += val; state = "MODELED_EVALUATED"
                elif cs:
                    cat["linked_not_evaluated"] += val; state = "LINKED_NOT_EVALUATED"
                else:
                    cat["known_unmodeled"] += val; state = "KNOWN_UNMODELED"
                rows.append({"issuer": k, "weight": w.s(val), "state": state, "conditions": [c["thesis_id"] for c in cs], "owner_accepted": any(c.get("owner_reviewed") for c in cs)})
            parts = {**{k: w.s(v) for k, v in cat.items()}, "unmatched_identity": b["unmatched"], "cash_other": b["cash_other"], "held_fund_position": b["held_fund_total"], "not_shown": b["not_shown"], "file_residual": b["file_residual"]}
            total = sum((D(v) for v in parts.values()), D(0))
            if total != D(100):
                raise DeltaRefusal("COVERAGE_ARITHMETIC", f'{b["fund"]} {b["basis"]}: categories sum to {w.s(total)}, not 100')
            out.append({"fund": b["fund"], "basis": b["basis"], "as_of": b["as_of"], "completeness": b["completeness"], "denominator": "100 units of this fund on this basis and date (sponsor-reported weights)", "parts": parts, "issuer_rows": sorted(rows, key=lambda r: (-D(r["weight"]), r["issuer"])), "class_ambiguity": class_amb})
    return out


def next_sources(view: dict) -> list[dict]:
    out = []
    for f in view["funds"]:
        t = f["ticker"]
        for b in f["bases"]:
            if b["completeness"] == "PARTIAL":
                out.append({"fund": t, "request": "COMPLETE_HOLDINGS", "detail": f"a complete dated {b['basis']} table for {t} (as of {b['as_of']} or later); {b['not_shown']} of 100 is not shown"})
            if any(k.endswith("#class-not-stated") for k in b["issuers"]):
                out.append({"fund": t, "request": "SHARE_CLASS_IDENTITY", "detail": f"which share class {t} holds for the lines marked class not stated"})
        if f["structure"] == "synthetic_total_return_swap":
            out.append({"fund": t, "request": "COLLATERAL_STATEMENT", "detail": f"{t} swap collateral statements; pending permitted delivery (the challenged sponsor endpoints are not retried)"})
    out.append({"fund": None, "request": "RETURN_BASIS_METADATA", "detail": "cross-sponsor return comparison stays unavailable unless dates, price or NAV basis, split adjustments and reinvestment conventions are aligned"})
    return out


def _complete(table) -> bool:
    return table is not None and (table.get("completeness") == "COMPLETE")


def overlap_bounds(a: dict, b: dict, *, assumptions: dict) -> dict:
    """a/b: {"weights": {issuer: weight}, "unobserved": remainder}. assumptions: long_only, total_100, same_basis_same_date, observed_exact.
    Exact when both remainders are zero. Otherwise a lower bound under long_only, and an upper bound only with observed_exact and total_100."""
    if not (assumptions.get("same_basis_same_date")):
        return {"status": "NOT_DETERMINED", "reason": "the two tables are not on the same basis and date; no overlap statement is made", "lower_bound": None, "upper_bound": None, "assumptions": assumptions}
    wa = {k: D(v) for k, v in a["weights"].items()}; wb = {k: D(v) for k, v in b["weights"].items()}; ua = D(str(a.get("unobserved", "0"))); ub = D(str(b.get("unobserved", "0")))
    common = sum((min(wa[k], wb[k]) for k in wa if k in wb), D(0))
    if ua == 0 and ub == 0:
        return {"status": "EXACT_ON_DECLARED_MEASURE", "value": w.s(common), "lower_bound": w.s(common), "upper_bound": w.s(common), "assumptions": assumptions, "measure": "sum over aligned issuers of the minimum weight"}
    if not assumptions.get("long_only") or not assumptions.get("total_100"):
        return {"status": "NOT_DETERMINED", "reason": "without long-only positions and a 100-unit total, observed common positions bound nothing; any bound is withdrawn", "lower_bound": None, "upper_bound": None, "assumptions": assumptions}
    lower = common; out = {"status": "LOWER_BOUND_ONLY", "lower_bound": w.s(lower), "upper_bound": None, "value": None, "assumptions": assumptions, "note": "the observed common positions establish at least this; the unobserved remainder may overlap further; zero is not assigned to it"}
    if assumptions.get("observed_exact"):
        a_only, b_only = sum((v for k, v in wa.items() if k not in wb), D(0)), sum((v for k, v in wb.items() if k not in wa), D(0))
        x, y = min(ub, a_only), min(ua, b_only); ra, rb = ua - y, ub - x; upper = common + x + y + min(ra, rb)
        out.update(upper_bound=w.s(upper), status="BOUNDS_UNDER_DECLARED_ASSUMPTIONS", derivation={"common": w.s(common), "remainder_b_on_a_only_names": w.s(x), "remainder_a_on_b_only_names": w.s(y), "remainders_on_common_unobserved_names": w.s(min(ra, rb))}, note="both ends hold only under the declared assumptions; the actual overlap may be anywhere between them")
    return out


def analyse(view: dict, catalog: dict) -> dict:
    deco = decompose(view); pairs = []
    by_fund = {}
    for row in deco:
        by_fund.setdefault(row["fund"], []).append(row)
    tks = list(by_fund)
    for i, a in enumerate(tks):
        for b in tks[i + 1:]:
            r = E.overlap(catalog["etfs"][a], catalog["etfs"][b], catalog.get("issuer_keys", {}))
            ra = next((x for x in by_fund[a] if x["basis"] != "SPONSOR_LOOK_THROUGH"), None); rb = next((x for x in by_fund[b] if x["basis"] != "SPONSOR_LOOK_THROUGH"), None)
            same = bool(ra and rb and ra["basis"] == rb["basis"] and ra["as_of"] == rb["as_of"])
            if r["status"] == "COMPUTED":
                pairs.append({"a": a, "b": b, "status": "EXACT_ON_DECLARED_MEASURE", "value": r["overlap_percent"], "as_of": r["as_of"], "measure": "existing declared overlap (complete ordinary holdings, same date)"})
            else:
                bounded = None
                if ra and rb:
                    wa = {x["issuer"]: x["weight"] for x in ra["issuer_rows"] if x["state"] != "CLASS_NOT_STATED"}; wb = {x["issuer"]: x["weight"] for x in rb["issuer_rows"] if x["state"] != "CLASS_NOT_STATED"}
                    bounded = overlap_bounds({"weights": wa, "unobserved": ra["parts"]["not_shown"]}, {"weights": wb, "unobserved": rb["parts"]["not_shown"]}, assumptions={"same_basis_same_date": same, "long_only": True, "total_100": True, "observed_exact": True})
                pairs.append({"a": a, "b": b, "status": "BOUND_OR_ABSTAIN", "existing_engine_reasons": r["reasons"], "bounded": bounded})
    return {"schema": SCHEMA, "decompositions": deco, "pairs": pairs, "next_source_requests": next_sources(view), "weights": "portfolio weights as reported by the sponsor; never rescaled", "no_return_claim": "a company funding result is not a fund return prediction; changing a draft does not change a weight or imply a loss", "probability_claim": False}


def fixture_partial(constrained: bool = True) -> dict:
    """The order's mandatory fictional fixture: A shows X at 20 and Y at 10 (70 unobserved); B shows X at 15 and Z at 25 (60 unobserved)."""
    a = {"weights": {"X": "20", "Y": "10"}, "unobserved": "70"}; b = {"weights": {"X": "15", "Z": "25"}, "unobserved": "60"}
    assume = {"same_basis_same_date": True, "long_only": constrained, "total_100": constrained, "observed_exact": constrained, "weights_kind": "portfolio weights (fictional)"}
    return {"schema": SCHEMA + "#fixture", "fictional": True, "label": "FICTIONAL — no real fund or issuer", "a": a, "b": b, "result": overlap_bounds(a, b, assumptions=assume), "assumptions": assume}


def linked_changes(view: dict, nb: dict, desk_root) -> list[dict]:
    """Which linked company questions have a newer draft than the notebook is bound to. Weights and returns are untouched."""
    bound = nb.get("bindings") or {}; out = []
    for m in view["matrix"]:
        for c in m["conditions"]:
            b = bound.get(c["thesis_id"])
            if b and b.get("spec_digest") != c["spec_digest"]:
                out.append({"issuer": m["name"], "thesis_id": c["thesis_id"], "bound_version": b.get("version"), "current_version": c["version"], "status": c["status"], "effect": "the linked question changed; the fund weight is unchanged and no fund return is implied"})
    return out
