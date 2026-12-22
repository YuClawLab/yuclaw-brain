"""Dated ETF relationships and honest coverage (V10 R03-16 S4: R16-H01..H04). Draft research only; deterministic; no network.

Positions     typed: DIRECT_EQUITY, HELD_FUND, SWAP, WRITTEN_OPTION, CASH, OTHER, UNKNOWN; each with its holdings date, weight basis,
              security id when stated and issuer mapping. A missing security id gives an issuer-level relationship only.
Look-through  multiplies explicit fractional weights along VERIFIED edges: same holdings as-of date, same stated weight basis (NAV /
              net assets), fund/share-class identity, supplied source bytes, and every contributing document available by the
              research cutoff. Otherwise the layer is shown as unavailable/incompatible and not computed. Partial holdings are never
              normalised; the held-fund row and its attributed children are never both added. Depth <= 3 fund-to-fund edges, <= 1000
              visited positions; truncation is unresolved coverage; cycles are detected.
Exposure      direct positive equity = known gross-long attribution under those documents; never a bound on option-adjusted net exposure.
              Written options stay a separate overlay with no delta. Swap index constituents are REFERENCE relationships: no numeric
              company exposure from index membership, and numeric look-through stops at a swap-based child (40% x 99.86% x 25% is never
              output). Every aggregate carries the weakest identity level of its contributors.
Company link  a company condition (e.g. a funding-plan shortfall) is shown beside dated relationships; it is never an ETF loss
              percentage or a price prediction; a missing link is a gap, not 'no exposure'.
Coverage      fixed inventories (seven briefs, sixteen company cards, ten ETFs, the 26-claim sample) with implementation, source evidence,
              date coverage, platform and owner acceptance kept separate."""
from __future__ import annotations

import copy
import json
import re
from fractions import Fraction
from decimal import Decimal as D

from v9.delta import srcrev as SR, workspace as w
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.etf-holdings/1"
VIEW_SCHEMA = "yuclaw.etf-relationship-view/1"
TYPES = ("DIRECT_EQUITY", "HELD_FUND", "SWAP", "WRITTEN_OPTION", "CASH", "OTHER", "UNKNOWN")
BASES = ("NAV", "NET_ASSETS", "MARKET_VALUE")
IDENTITY_ORDER = ("SHARE_CLASS", "ISSUER", "UNMATCHED")
MAX_DEPTH, MAX_VISITED = 3, 1000
ETFS = ("XEG", "HXE", "ZEO", "ENCC", "HURA", "XMA", "XGD", "ZGD", "XBM", "COPP")
BRIEFS = ("CIFR", "CRWV", "NBIS", "AMD", "PLTR", "CNQ", "AEM")
DEEP_CASES = ("CIFR", "CRWV", "NBIS")                                                                                              # R03-12 order: the three deep cases
COMPANY_CARDS = ("CNQ", "SU", "CVE", "TOU", "ENB", "TRP", "PPL", "CCO", "AEM", "ABX", "WPM", "FNV", "TECK.B", "LUN", "IVN", "NTR")      # desk/canada CATALOG_v7 (fixed denominator)


def _w(v, what):
    try:
        d = D(str(v))
    except Exception:                                                     # noqa: BLE001
        raise DeltaRefusal("ETF_INPUT", f"{what}: {v!r} is not a decimal weight") from None
    if not d.is_finite():
        raise DeltaRefusal("ETF_INPUT", f"{what}: not finite")
    return d


def validate(snap: dict) -> dict:
    if snap.get("schema") != SCHEMA:
        raise DeltaRefusal("ETF_INPUT", "not a holdings snapshot")
    for k in ("fund", "as_of", "weight_basis", "identity"):
        if not snap.get(k):
            raise DeltaRefusal("ETF_INPUT", f"a holdings snapshot states its {k}")
    if snap["weight_basis"] not in BASES:
        raise DeltaRefusal("ETF_INPUT", f"weight basis must be one of {', '.join(BASES)}")
    idn = snap["identity"]
    if not (idn.get("exchange") and idn.get("trading_currency") and idn.get("share_class")):
        raise DeltaRefusal("ETF_IDENTITY", "the dated exchange, share class and trading currency must be stated before a line is admitted (trading currency says nothing about underlying currency or hedging)")
    for p in snap.get("positions") or []:
        if p.get("type") not in TYPES:
            raise DeltaRefusal("ETF_INPUT", f"position type must be one of {', '.join(TYPES)}")
        _w(p.get("weight"), f"{p.get('name') or p.get('issuer')} weight")
        if p["type"] == "HELD_FUND" and not p.get("fund"):
            raise DeltaRefusal("ETF_INPUT", "a held-fund position names the fund it holds")
    return snap


def _ident(p) -> str:
    if p.get("security_id") and p.get("security_id_matches"):
        return "SHARE_CLASS"
    if p.get("issuer"):
        return "ISSUER"
    return "UNMATCHED"


def _weakest(levels):
    return max(levels, key=IDENTITY_ORDER.index) if levels else None


def _edge_check(parent: dict, child: dict | None, pos: dict, cutoff: dict | None) -> list:
    """Why a held-fund edge cannot be traversed ([] when it can)."""
    if child is None:
        return ["CHILD_HOLDINGS_NOT_SUPPLIED"]
    why = []
    if child["as_of"] != parent["as_of"]:
        why.append(f"HOLDINGS_DATE_DIFFERS ({child['as_of']} vs {parent['as_of']})")
    if child["weight_basis"] != parent["weight_basis"]:
        why.append(f"WEIGHT_BASIS_DIFFERS ({child['weight_basis']} vs {parent['weight_basis']})")
    if pos.get("share_class") and pos["share_class"] != child["identity"].get("share_class"):
        why.append("FUND_SHARE_CLASS_DIFFERS")
    if not (child.get("source") or {}).get("bytes_verified"):
        why.append("CHILD_SOURCE_BYTES_NOT_SUPPLIED")
    if cutoff:
        for s in (parent, child):
            av = SR.availability((s.get("source") or {}).get("publication") or {}, cutoff)["state"]
            if av != "AVAILABLE":
                why.append(f"{s['fund']}_NOT_AVAILABLE_BY_CUTOFF ({av})")
    return why


def look_through(snaps: dict, root: str, issuer: str, *, cutoff: dict | None = None) -> dict:
    """Direct and indirect gross-long attribution of `issuer` in fund `root`, with every unresolved layer, overlay and structural gap."""
    for s in snaps.values():
        validate(s)
    if root not in snaps:
        raise DeltaRefusal("ETF_INPUT", f"no holdings snapshot for {root}")
    direct, indirect, unresolved, overlays, gaps, cycles, idlv = [], [], [], [], [], [], []
    visited = [0]; truncated = [False]

    def walk(fund, factor, path, depth):
        s = snaps[fund]
        if fund in path:
            cycles.append(path + [fund]); return
        for p in s.get("positions") or []:
            visited[0] += 1
            if visited[0] > MAX_VISITED:
                truncated[0] = True; return
            wt = _w(p["weight"], p.get("name") or "weight"); eff = factor * wt
            if p["type"] == "DIRECT_EQUITY":
                if p.get("issuer") == issuer:
                    row = {"via": path + [fund], "weight": str(eff), "identity": _ident(p), "as_of": s["as_of"], "basis": s["weight_basis"]}
                    (direct if not path else indirect).append(row); idlv.append(row["identity"])
            elif p["type"] == "HELD_FUND":
                child = snaps.get(p["fund"]); why = _edge_check(s, child, p, cutoff)
                if not why and child and any(q["type"] == "SWAP" for q in child.get("positions") or []):
                    gaps.append({"at": path + [fund, p["fund"]], "weight": str(eff), "kind": "SWAP_BASED_CHILD", "detail": "numeric look-through stops at a swap-based held fund: index membership is a reference relationship, not owned shares"})
                    continue
                if why:
                    unresolved.append({"at": path + [fund, p["fund"]], "weight": str(eff), "why": why}); continue
                if depth >= MAX_DEPTH:
                    truncated[0] = True; unresolved.append({"at": path + [fund, p["fund"]], "weight": str(eff), "why": ["DEPTH_CAP"]}); continue
                walk(p["fund"], eff, path + [fund], depth + 1)
            elif p["type"] == "SWAP":
                refs = [c for c in p.get("index_constituents") or [] if c.get("issuer") == issuer]
                gaps.append({"at": path + [fund], "weight": str(eff), "kind": "SWAP_REFERENCE", "reference_constituent": bool(refs), "index_weight": refs[0].get("weight") if refs else None,
                             "detail": "a swap's index constituent is a reference relationship, not a directly owned share; no numeric company exposure without a supported notional/structure calculation"})
            elif p["type"] == "WRITTEN_OPTION":
                if p.get("issuer") == issuer:
                    overlays.append({"at": path + [fund], "market_value_weight": str(eff), "detail": "a written option is a separate overlay; no delta is inferred and it is never netted against equity"})
            elif p["type"] in ("UNKNOWN", "OTHER"):
                if path:                                                    # the child's unknown remainder is unresolved for the parent
                    unresolved.append({"at": path + [fund], "weight": str(eff), "why": ["CHILD_POSITION_NOT_IDENTIFIED"]})
                else:                                                       # R03-18 F03: the root's own unidentified remainder (never dropped, counted once)
                    unresolved.append({"at": [fund], "weight": str(eff), "why": ["ROOT_POSITION_NOT_IDENTIFIED"]})
    root_av = SR.availability((snaps[root].get("source") or {}).get("publication") or {}, cutoff)["state"] if cutoff else "AVAILABLE"
    if root_av != "AVAILABLE":                                              # R0339-IR-01: the root fund's own holdings are held to the cutoff like every held fund
        unresolved.append({"at": [root], "weight": "1", "why": [f"{root}_NOT_AVAILABLE_BY_CUTOFF ({root_av})"]})
    else:
        walk(root, D(1), [], 0)
    dsum = sum((D(r["weight"]) for r in direct), D(0)); isum = sum((D(r["weight"]) for r in indirect), D(0)); usum = sum((D(r["weight"]) for r in unresolved), D(0)); rsum = sum((D(r["weight"]) for r in unresolved if r["why"] == ["ROOT_POSITION_NOT_IDENTIFIED"]), D(0))
    out = {"schema": VIEW_SCHEMA, "fund": root, "issuer": issuer, "as_of": snaps[root]["as_of"], "weight_basis": snaps[root]["weight_basis"], "cutoff": cutoff,
           "direct": direct, "indirect": indirect, "direct_total": str(dsum), "indirect_total": str(isum), "gross_long_known": str(dsum + isum), "unresolved": unresolved, "unresolved_total": str(usum), "unresolved_root_total": str(rsum), "unresolved_nested_total": str(usum - rsum),
           "overlays": overlays, "structural_gaps": gaps, "cycles": cycles, "truncated": truncated[0], "identity_level": _weakest(idlv),
           "net_exposure": None, "statement": "known gross-long attribution under these dated documents; not a bound on option-adjusted net economic exposure; held funds shown by their attributed children, never added again"}
    if root_av != "AVAILABLE":
        out["root_not_available_by_cutoff"] = root_av
    if truncated[0]:
        out["unresolved_coverage"] = "TRUNCATED"
    out["view_digest"] = w.digest({k: out[k] for k in ("fund", "issuer", "as_of", "direct", "indirect", "unresolved", "overlays", "structural_gaps", "cycles", "truncated")})
    return out


def company_link(view: dict, condition: dict) -> dict:
    """Side by side: a company condition (e.g. a funding-plan result) and the dated relationships of one fund. No loss %, no forecast."""
    rel = "DIRECT" if view["direct"] else ("INDIRECT" if view["indirect"] else ("REFERENCE_ONLY" if any(g.get("reference_constituent") for g in view["structural_gaps"]) else "NO_TRACED_LINK"))
    return {"schema": "yuclaw.company-etf-link/1", "company": view["issuer"], "fund": view["fund"], "relationship": rel,
            "why": {"DIRECT": "the fund's dated holdings list the company's equity directly", "INDIRECT": "a verified held fund lists the company's equity", "REFERENCE_ONLY": "the company is an index constituent referenced by a swap (not owned shares)",
                    "NO_TRACED_LINK": "no link is traced in the supplied dated documents: a gap, not 'no exposure'"}[rel],
            "condition": condition, "relationship_view": {k: view[k] for k in ("as_of", "weight_basis", "direct_total", "indirect_total", "gross_long_known", "unresolved_total", "identity_level")},
            "structural_gaps": view["structural_gaps"], "overlays": view["overlays"], "unknowns": view["unresolved"],
            "not_claimed": ["an ETF loss percentage", "a price or return prediction", "net derivative exposure"], "stale_if": "a source or context of the condition or of the holdings changes"}


# ---------------------------------------------------------------- the fixed-denominator coverage register (H04)
def coverage(catalog: dict, *, status26: dict | None = None, briefs_state: dict | None = None, deep_cases: tuple = DEEP_CASES) -> dict:
    """Mechanical rows with separate columns; NOT_APPLICABLE needs a named requirement and evidence; missing stays missing."""
    rows = []
    for t in BRIEFS:
        b = (briefs_state or {}).get(t) or {}
        rows.append({"inventory": "BRIEF", "item": t, "implementation": "IMPLEMENTED (brief and evidence pages exist)", "source_evidence": b.get("source") or "INCOMPLETE",
                     "date_coverage": b.get("dates") or "NOT_RECONCILED", "platform": "Linux only; MAC_NOT_VERIFIED", "owner_acceptance": "PENDING",
                     "state": b.get("state") or "MISSING_SOURCE_BACKED_BRIEF", "next": b.get("next") or "a complete source-backed brief (not promised by R03-16's bounded reading)"})
    for t in COMPANY_CARDS:
        c = (catalog.get("companies") or {}).get(t)
        if c is None:
            rows.append({"inventory": "COMPANY_CARD", "item": t, "implementation": "IMPLEMENTED (card)", "source_evidence": "NOT_IN_THIS_WORKSPACE", "date_coverage": "NOT_IN_THIS_WORKSPACE", "platform": "Linux only; MAC_NOT_VERIFIED",
                         "owner_acceptance": "PENDING", "state": "MISSING_HERE", "next": "open the real desk's catalog (read-only) to see this card"}); continue
        rows.append({"inventory": "COMPANY_CARD", "item": t, "implementation": "IMPLEMENTED (card)", "source_evidence": (c.get("coverage") or {}).get("state") if isinstance(c, dict) else None or "NOT_AUDITED",
                     "date_coverage": ((c.get("latest_filing") or {}) if isinstance(c, dict) else {}).get("date") or "NOT_STATED", "platform": "Linux only; MAC_NOT_VERIFIED", "owner_acceptance": "PENDING",
                     "state": "CARD_NOT_FULLY_AUDITED", "next": "a full card audit (not promised by R03-16's bounded reading)"})
    for t in ETFS:
        e = (catalog.get("etfs") or {}).get(t) or {}
        rows.append({"inventory": "ETF", "item": t, "implementation": "IMPLEMENTED (typed positions and bounded look-through, R03-16)", "source_evidence": "CATALOG_SNAPSHOT (historical, not replaced by today's observations)" if e else "MISSING",
                     "date_coverage": (e.get("holdings_as_of") or e.get("as_of") or "SEE_CATALOG") if isinstance(e, dict) else "SEE_CATALOG", "platform": "Linux only; MAC_NOT_VERIFIED", "owner_acceptance": "PENDING",
                     "state": "TYPED_POSITIONS_NOT_LOADED_FOR_REAL_HOLDINGS", "next": "load the dated holdings statement into typed positions (held funds, swaps and options typed) and verify identity"})
    if status26:
        tot = status26.get("checker_now_totals") or status26.get("totals") or {}
        for k, v in tot.items():
            rows.append({"inventory": "CLAIM_SAMPLE_26", "item": k, "count": v, "implementation": "machine-assisted checker (not a human review)", "source_evidence": "SAMPLE", "date_coverage": "AS_RECORDED", "platform": "Linux", "owner_acceptance": "PENDING",
                         "state": k, "next": "owner decisions on the pending drafts" if k != "MATCHED" else None})
    for dc in deep_cases:
        rows.append({"inventory": "DEEP_CASE", "item": dc, "implementation": "IMPLEMENTED (case pages)", "source_evidence": "PARTIAL", "date_coverage": "AS_RECORDED", "platform": "Linux only", "owner_acceptance": "PENDING", "state": "OWNER_DECISIONS_PENDING", "next": "owner decisions listed in the handoff"})
    den = {"BRIEF": 7, "COMPANY_CARD": 16, "ETF": 10, "DEEP_CASE": 3}
    counts = {k: sum(1 for r in rows if r["inventory"] == k) for k in den}
    if counts != den:
        raise DeltaRefusal("COVERAGE_DENOMINATOR", f"the fixed denominators are {den}; found {counts} (never silently shortened)")
    return {"schema": "yuclaw.coverage-register/1", "denominators": den | {"CLAIM_SAMPLE_26": 26}, "rows": rows, "not_applicable_rule": "NOT_APPLICABLE needs a named requirement and evidence; none is used here",
            "statement": "implementation, source evidence, date coverage, platform and owner acceptance are separate columns; owner acceptance is PENDING throughout"}


# ---------------------------------------------------------------- fictional fixtures (F12/F13)
def fixture(name: str) -> dict:
    src = lambda pub="2027-01-05", ok=True: {"doc_sha256": "f" * 64, "bytes_verified": ok, "publication": {"date": pub, "calendar": "UTC_END_OF_DAY"}}
    idn = lambda: {"exchange": "TSX (fictional)", "share_class": "common units", "trading_currency": "CAD"}
    snap = lambda fund, pos, as_of="2026-12-31", basis="NAV", s=None: {"schema": SCHEMA, "fund": fund, "as_of": as_of, "weight_basis": basis, "identity": idn(), "coverage": "COMPLETE", "positions": pos, "source": s or src(), "fictional": True}
    if name == "F12":
        return {"PARENT": snap("PARENT", [{"type": "DIRECT_EQUITY", "issuer": "Q", "weight": "0.10"}, {"type": "HELD_FUND", "fund": "F", "weight": "0.40"}, {"type": "CASH", "weight": "0.50"}]),
                "F": snap("F", [{"type": "DIRECT_EQUITY", "issuer": "Q", "weight": "0.25"}, {"type": "UNKNOWN", "weight": "0.75"}]),
                "OPT": snap("OPT", [{"type": "DIRECT_EQUITY", "issuer": "Q", "weight": "0.20"}, {"type": "WRITTEN_OPTION", "issuer": "Q", "weight": "-0.02"}])}
    if name == "F12_wrong_date":
        x = fixture("F12"); x["F"]["as_of"] = "2026-11-30"; return x
    if name == "F12_late":
        x = fixture("F12"); x["F"]["source"]["publication"] = {"date": "2027-02-10", "calendar": "UTC_END_OF_DAY"}; return x
    if name == "F12_swap_child":
        return {"PARENT": snap("PARENT", [{"type": "HELD_FUND", "fund": "G", "weight": "0.40"}, {"type": "CASH", "weight": "0.60"}]),
                "G": snap("G", [{"type": "SWAP", "weight": "0.9986", "index_constituents": [{"issuer": "Q", "weight": "0.25"}]}, {"type": "CASH", "weight": "0.0014"}])}
    if name == "F13":
        return {"SWAPETF": snap("SWAPETF", [{"type": "SWAP", "weight": "0.9986", "index_constituents": [{"issuer": "Q", "weight": "0.25"}]}, {"type": "CASH", "weight": "0.0014"}])}
    if name == "cycle":
        return {"A": snap("A", [{"type": "HELD_FUND", "fund": "B", "weight": "0.5"}]), "B": snap("B", [{"type": "HELD_FUND", "fund": "A", "weight": "0.5"}, {"type": "DIRECT_EQUITY", "issuer": "Q", "weight": "0.1"}])}
    raise DeltaRefusal("ETF_INPUT", f"unknown fixture {name!r}")


# ---------------------------------------------------------------- R03-26 W03: coverage of one snapshot and overlap of two (display arithmetic only)
def coverage_summary(snap: dict) -> dict:
    """What a dated snapshot attributes, by position type, against the document's own denominator (its stated weight basis). Nothing is
    normalized: the stated weights total what they total, and any remainder is shown. 'issuer_attributed' is direct equity mapped to an
    issuer; 'listing_only' is direct equity known only by its listing line; cash is known and holds no issuer; swaps, held funds and
    unidentified positions are not attributed to issuers here (a swap's reference index is a reference relationship, not owned shares)."""
    validate(snap)
    by = {k: D(0) for k in TYPES}; attributed = D(0); listing_only = D(0)
    for p in snap.get("positions") or []:
        wt = _w(p["weight"], p.get("name") or "weight"); by[p["type"]] += wt
        if p["type"] == "DIRECT_EQUITY":
            if p.get("issuer"):
                attributed += wt
            else:
                listing_only += wt
    total = sum(by.values(), D(0))
    unknown = by["SWAP"] + by["HELD_FUND"] + by["UNKNOWN"] + by["OTHER"] + by["WRITTEN_OPTION"] + listing_only
    out = {"fund": snap["fund"], "as_of": snap["as_of"], "weight_basis": snap["weight_basis"], "coverage": snap.get("coverage"), "by_type": {k: str(v) for k, v in by.items() if v},
           "positions_total": str(total), "issuer_attributed": str(attributed), "listing_only": str(listing_only), "cash": str(by["CASH"]), "not_issuer_attributed": str(unknown),
           "swap_economic_exposure": "UNKNOWN" if by["SWAP"] else None,
           "rule": "fractions of the document's own denominator; partial data are never rescaled and a reference index is never counted as owned shares"}
    if snap.get("weights_stated_total") is not None:
        out["weights_stated_total"] = snap["weights_stated_total"]
    return out


def physical_weight_issue(snap):
    """Check actual lines in current and historic records, independent of saved totals."""
    seen = set()
    total = Fraction(0)
    manual = (snap.get("source") or {}).get("read_as") == "LINES"
    for p in snap.get("positions") or []:
        weight = _w(p["weight"], "weight")
        if weight < 0 or weight > 1 or (weight and weight.adjusted() < -100):
            return "INVALID_WEIGHT"
        total += Fraction(weight)
        if p["type"] != "DIRECT_EQUITY":
            continue
        key = (p.get("security_id") or p.get("line") or p.get("name") or p.get("issuer"))
        if key:
            # Separate exchange listings and explicitly distinguished lots remain separate.
            identity = (" ".join(str(key).casefold().split()), str(p.get("lot_id") or "").strip())
            if identity in seen:
                return "DUPLICATE_LINE"
            seen.add(identity)
        if manual:
            name = " ".join(str(p.get("name") or "").split())
            quote = " ".join(str(p.get("quote") or "").split())
            numbers = re.findall(r"(?<![\w.,+−-])([+-]?\d+(?:[.,]\d+)?)\s*%", quote)
            if (not name or not re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", quote, re.I)
                    or len(numbers) != 1 or Fraction(D(numbers[0].replace(",", "."))) != Fraction(weight) * 100
                    or re.search(r"[−-]\s*\d[\d.,]*\s*%|\(\s*\d[\d.,]*\s*%\s*\)", quote)):
                return "WEIGHT_QUOTE"
    return "INVALID_WEIGHT" if total > 1 else None


WEIGHT_REASONS = {
    "INVALID_WEIGHT": ("Ordinary overlap requires nonnegative positions totaling at most 100%.",
                       "Le chevauchement ordinaire exige des positions positives ou nulles dont le total ne dépasse pas 100 %."),
    "DUPLICATE_LINE": ("A holding is repeated. Check its listing or identify distinct lots.",
                       "Une position est répétée. Vérifiez la cotation ou distinguez les lots."),
    "WEIGHT_QUOTE": ("Quote the holding name and its single matching percentage together.",
                     "Citez ensemble le nom de la position et son pourcentage exact, sans autre pourcentage."),
}


def _overlap_keys(snap):
    out = {}
    for p in snap.get("positions") or []:
        if p["type"] == "DIRECT_EQUITY":
            k = p.get("issuer") or ("line:" + p["line"] if p.get("line") else None)
            if k:
                out[k] = out.get(k, D(0)) + _w(p["weight"], "weight")
    return out


def overlap(a: dict, b: dict) -> dict:
    """The existing etf.overlap() rule on two typed snapshots: sum over common keys of min(weight A, weight B), only for two COMPLETE
    physical-equity snapshots of the same date and weight basis; otherwise refused with every reason. A key is the mapped issuer, else
    the listing line (line:<MIC>:<ticker>), so overlap through unmapped dual listings may be understated (stated, never guessed)."""
    why, codes = [], []                                                    # R03-42 wf (WF-03): each reason also as a code, so a page can say it in its own language
    for s in (a, b):
        validate(s)
        if s.get("coverage") != "COMPLETE":
            why.append(f"{s['fund']}: {s.get('coverage') or 'UNSTATED'} snapshot ({s['as_of']})"); codes.append({"code": "NOT_COMPLETE", "fund": s["fund"], "coverage": s.get("coverage") or "UNSTATED", "as_of": s["as_of"]})
        bad = sorted({p["type"] for p in s.get("positions") or [] if p["type"] in ("SWAP", "HELD_FUND", "WRITTEN_OPTION")})
        if bad:
            why.append(f"{s['fund']}: holds {', '.join(bad)} (economic exposure is not ordinary holdings)"); codes.append({"code": "NOT_ORDINARY_HOLDINGS", "fund": s["fund"], "types": bad})
        else:
            issue = physical_weight_issue(s)
            if issue:
                why.append(f'{s["fund"]}: {WEIGHT_REASONS[issue][0]}')
                codes.append({"code": issue, "fund": s["fund"]})
    if a["as_of"] != b["as_of"]:
        why.append(f"different snapshot dates {a['as_of']} vs {b['as_of']}"); codes.append({"code": "DATES_DIFFER", "a": a["as_of"], "b": b["as_of"]})
    if a["weight_basis"] != b["weight_basis"]:
        why.append(f"different weight bases {a['weight_basis']} vs {b['weight_basis']}"); codes.append({"code": "BASES_DIFFER", "a": a["weight_basis"], "b": b["weight_basis"]})
    if why:
        return {"status": "REFUSED", "reasons": why, "reason_codes": codes, "funds": [a["fund"], b["fund"]]}
    wa, wb = _overlap_keys(a), _overlap_keys(b); common = sorted(set(wa) & set(wb), key=lambda k: (-min(wa[k], wb[k]), k))
    out = {"status": "COMPUTED", "funds": [a["fund"], b["fund"]], "as_of": a["as_of"], "weight_basis": a["weight_basis"], "overlap": str(sum((min(wa[k], wb[k]) for k in common), D(0))), "common_keys": len(common),
           "largest": [(k, str(min(wa[k], wb[k]))) for k in common[:5]], "definition": "sum over common issuers (or listing lines) of min(weight A, weight B); same date and basis, complete, physical equity",
           "limitation": "lines keyed only by listing line are not merged across exchanges; overlap through unmapped dual listings may be understated"}
    out["overlap_digest"] = w.digest({k: out[k] for k in ("funds", "as_of", "weight_basis", "overlap", "common_keys", "largest")})
    # R03-42 wf (WF-02): a snapshot declared COMPLETE whose document leaves weight unattributed (the UNKNOWN remainder) can hide common issuers.
    # min(a + x, b + y) <= min(a, b) + x + y, so the overlap of attributed lines can be understated by at most the two remainders together.
    # Disclosed beside the result; the overlap, its status and its digest are unchanged.
    rem = {s["fund"]: sum((_w(p["weight"], "weight") for p in s.get("positions") or [] if p["type"] == "UNKNOWN"), D(0)) for s in (a, b)}
    if any(v > 0 for v in rem.values()):
        out["unattributed"] = {k: str(v) for k, v in rem.items() if v > 0}
        out["understated_by_at_most"] = str(sum(rem.values(), D(0)))
        out["unattributed_note"] = "the overlap counts attributed lines only; weight left unattributed by a document may hold common issuers, so the overlap can be understated by at most the unattributed weights together"
    return out
