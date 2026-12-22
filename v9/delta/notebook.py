"""Private ETF exposure notebook (V10 R03-6 N2). Up to three verified TSX/CAD ETF cards from the catalog, optional
HYPOTHETICAL research weights, and the company conditions that the selected funds' issuers connect to.

Bases are never mixed:
  ORDINARY_HOLDINGS     the fund's own dated holdings table (physical / covered-call direct lines); a held FUND line is a
                        direct position in another fund, kept as its own category and never looked through here;
  SPONSOR_LOOK_THROUGH  a sponsor's 'underlying holdings' table (e.g. ENCC) — shown, never added to the direct lines;
  SWAP_REFERENCE        a synthetic fund's reference-index exposure (e.g. HXE) — not collateral, not legal ownership.
Weights are research inputs only (not an imported portfolio, not ownership, not a recommendation): every weight must be
a non-negative decimal and they must sum exactly to the declared total, or the notebook is refused — nothing is
normalized. A combined basket number exists only when every selected snapshot carries the same date; mixed dates are
shown side by side. Partial tables are never rescaled; what is not shown stays 'not shown'. Condition coverage is the
weight of issuers whose company condition is linked / evaluated / owner-reviewed — not ETF loss, return attribution,
correlation or a diversification forecast; a funding gap is never multiplied by an ETF weight."""
from __future__ import annotations

import copy
import fcntl
import json
import pathlib
import re
from decimal import Decimal as D, InvalidOperation

from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.textsafe import non_ascii_digit as _nad, has_suspicious as _sus
from v9.delta.store import now_ts

SCHEMA = "yuclaw.etf.notebook/1"
MAX_FUNDS = 3
BASES = ("ORDINARY_HOLDINGS", "SPONSOR_LOOK_THROUGH", "SWAP_REFERENCE")
LIMITS = ("Weights are hypothetical research inputs, not holdings in an account, ownership or a recommendation.",
          "Ordinary holdings, sponsor look-through and swap-reference exposure are separate bases and are never added together.",
          "Partial tables are not rescaled; the undisclosed remainder is shown as 'not shown'.",
          "Snapshots with different dates are shown side by side; they are never combined into one exact exposure.",
          "Condition coverage is not ETF loss, return attribution, correlation or a diversification forecast.")


def _dec(v, f):
    if isinstance(v, (bool, float)):
        raise DeltaRefusal("NOTEBOOK_INPUT", f"{f}: give an exact decimal string")
    if _nad(str(v)) or _sus(str(v)):                                         # R03-17a: ASCII digits only; no invisible character in an amount
        raise DeltaRefusal("NOTEBOOK_INPUT", f"{f}: write the number with ASCII digits 0-9 (no other digits or invisible characters)")
    try:
        d = D(str(v).strip())
    except (InvalidOperation, ValueError):
        raise DeltaRefusal("NOTEBOOK_INPUT", f"{f}: not a number ({v!r})") from None
    if not d.is_finite():
        raise DeltaRefusal("NOTEBOOK_INPUT", f"{f}: not finite")
    return d


def validate(nb: dict, catalog: dict) -> dict:
    if nb.get("schema") != SCHEMA:
        raise DeltaRefusal("NOTEBOOK_INPUT", "not a notebook")
    funds = nb.get("funds") or []
    if not 1 <= len(funds) <= MAX_FUNDS:
        raise DeltaRefusal("NOTEBOOK_INPUT", f"select 1 to {MAX_FUNDS} funds")
    tick = [f.get("ticker") for f in funds]
    if len(set(tick)) != len(tick):
        raise DeltaRefusal("NOTEBOOK_INPUT", "a fund is selected twice")
    for t in tick:
        c = catalog["etfs"].get(t)
        if c is None:
            raise DeltaRefusal("NOTEBOOK_INPUT", f"{t}: not a verified catalog fund")
        if c.get("trading_currency") != "CAD" or not str(c.get("listing_id", "")).startswith("XTSE:"):
            raise DeltaRefusal("NOTEBOOK_INPUT", f"{t}: not a TSX/CAD line")
    given = [f.get("weight") not in (None, "") for f in funds]
    if any(given) and not all(given):
        raise DeltaRefusal("NOTEBOOK_WEIGHTS", "give a weight for every selected fund or for none")
    if all(given):
        ws = [_dec(f["weight"], f"weight {f['ticker']}") for f in funds]
        if any(x < 0 for x in ws):
            raise DeltaRefusal("NOTEBOOK_WEIGHTS", "weights must be non-negative")
        if nb.get("declared_total") in (None, ""):
            raise DeltaRefusal("NOTEBOOK_WEIGHTS", "declare the total the weights must sum to")
        tot = _dec(nb["declared_total"], "declared total")
        if sum(ws) != tot:
            raise DeltaRefusal("NOTEBOOK_WEIGHTS", f"weights sum to {w.s(sum(ws))}, not the declared {w.s(tot)}; nothing is normalized")
    if nb.get("cutoff") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(nb["cutoff"])):
        raise DeltaRefusal("NOTEBOOK_INPUT", "cutoff must be an ISO date")
    return nb


# ---------------------------------------------------------------- per-fund bases

def _class_issuers(catalog) -> dict:
    """Issuers whose catalog listing carries a share class (e.g. TECK.B): key → class ticker."""
    out = {}
    for t, co in catalog.get("companies", {}).items():
        if re.search(r"\.[A-Z]$", t) and co.get("issuer_key"):
            out[co["issuer_key"]] = t
    return out


def _key(row, keys, classed):
    k = keys.get(row.get("ticker") or "") or keys.get(row.get("name") or "")
    if k is None:
        return None
    if k in classed and (row.get("ticker") or "") != classed[k]:
        return f"{k}#class-not-stated"                               # never merged with a class whose rights may differ
    return k


def _basis(fund, basis, tbl, keys, classed, structure):
    if not tbl:
        return None
    iss = {}; lines = {}; unmatched = D(0); other = D(0); held = []
    for r in tbl["rows"]:
        wt = D(r["weight"]); ac = r.get("asset_class", "Equity")
        if ac == "Investment fund":
            held.append({"name": r["name"], "weight": w.s(wt)}); continue
        if ac != "Equity":
            other += wt; continue
        k = _key(r, keys, classed)
        if k is None:
            unmatched += wt; lines.setdefault("unmatched", []).append(r["name"]); continue
        iss[k] = iss.get(k, D(0)) + wt; lines.setdefault(k, []).append(r.get("ticker") or r["name"])
    shown = sum((D(r["weight"]) for r in tbl["rows"]), D(0))
    comp = tbl.get("completeness") or ("COMPLETE" if shown >= D("99.9") else "PARTIAL")
    return {"fund": fund, "basis": basis, "structure": structure, "as_of": tbl.get("as_of"), "completeness": comp, "issuers": {k: w.s(v) for k, v in iss.items()},
            "lines": lines, "unmatched": w.s(unmatched), "cash_other": w.s(other), "held_fund": held, "held_fund_total": w.s(sum((D(h["weight"]) for h in held), D(0))),
            "shown_total": w.s(shown), "not_shown": w.s(max(D(0), D(100) - shown)) if comp == "PARTIAL" else "0",
            "file_residual": w.s(D(100) - shown) if comp == "COMPLETE" else "0"}


def fund_bases(card: dict, keys: dict, classed: dict) -> list[dict]:
    t = card["ticker"]; st = card.get("structure"); out = []
    if st == "synthetic_total_return_swap":
        b = _basis(t, "SWAP_REFERENCE", card.get("swap_reference"), keys, classed, st)
        if b:
            out.append(b)
    else:
        b = _basis(t, "ORDINARY_HOLDINGS", card.get("holdings"), keys, classed, st)
        if b:
            out.append(b)
    u = card.get("underlying_holdings")
    if u:
        out.append(_basis(t, "SPONSOR_LOOK_THROUGH", u, keys, classed, st))
    return out


# ---------------------------------------------------------------- conditions

def conditions_from_desk(desk_root, catalog) -> dict:
    """issuer_key → linked company conditions from the desk's thesis journal (latest version of each thesis)."""
    from v9.delta import thesis as T, stress as S
    root = pathlib.Path(desk_root) / "theses"
    if not (root / "theses.jsonl").exists():
        T.ThesisStore(root).records()          # R03-40 lead (RS2-01): an absent journal is empty only if the store says so (HISTORY_MISSING otherwise)
        return {}
    st = T.ThesisStore(root); ss = S.StressStore(root / "stress"); out = {}
    tick_key = {t: co.get("issuer_key") for t, co in catalog.get("companies", {}).items()}
    for tid in st.ids():
        rec = st.get(tid); spec = rec["spec"]; k = tick_key.get(spec["entity"])
        if not k:
            continue
        try:
            case = st.case(spec["case"]["digest"]); ev = T.evaluate(spec, case, T.engine_assumptions(spec)); status = ev["status"]
            ff = next((r["period"] for r in ev["periods"] if r["holds"] is False), None)
        except DeltaRefusal as exc:
            status, ff = f"NOT_EVALUATED ({exc.code})", None
        sr = ss.for_spec(tid, spec["spec_digest"])
        out.setdefault(k, []).append({"thesis_id": tid, "entity": spec["entity"], "version": rec["version"], "spec_digest": spec["spec_digest"], "question": spec.get("question"),
                                      "status": status, "first_failure": ff, "evaluated": status in ("HOLDS", "FAILS"), "owner_reviewed": False,
                                      "stress_id": sr[-1]["stress_id"] if sr else None, "case_cutoff": case.get("information_cutoff") or case.get("as_of") if status in ("HOLDS", "FAILS", "UNRESOLVED") else None})
    return out


# ---------------------------------------------------------------- the notebook view model

def build(nb: dict, catalog: dict, conditions: dict | None = None) -> dict:
    validate(nb, catalog)
    keys = catalog.get("issuer_keys", {}); classed = _class_issuers(catalog); conditions = conditions or {}
    names = {co.get("issuer_key"): f'{co.get("name")} ({t})' for t, co in catalog.get("companies", {}).items()}
    for k in {v for v in keys.values() if str(v).startswith("line:")}:
        names.setdefault(k, f'{k.split(":")[2]} ({k.split(":")[1]} listing line; issuer not keyed)')
    funds = []
    for f in nb["funds"]:
        c = catalog["etfs"][f["ticker"]]
        funds.append({"ticker": f["ticker"], "weight": f.get("weight"), "structure": c.get("structure"), "listing_id": c["listing_id"], "bases": fund_bases(c, keys, classed),
                      "next_source": c.get("next_source"), "sponsor": c.get("sponsor")})
    cutoff = nb.get("cutoff")
    after = [f'{b["fund"]} {b["basis"]} {b["as_of"]}' for f in funds for b in f["bases"] if cutoff and b["as_of"] and b["as_of"] > cutoff]
    prim = [b for f in funds for b in f["bases"] if b["basis"] != "SPONSOR_LOOK_THROUGH"]
    dates = sorted({b["as_of"] for b in prim if b["as_of"]})
    missing = [f["ticker"] for f in funds if not any(b["basis"] != "SPONSOR_LOOK_THROUGH" for b in f["bases"])]
    weighted = all(f.get("weight") not in (None, "") for f in nb["funds"])
    # issuer x fund matrix (every basis its own column; no sums across bases)
    issuers = sorted({k for f in funds for b in f["bases"] for k in b["issuers"]}, key=lambda k: names.get(k.split("#")[0], k))
    matrix = [{"issuer": k, "name": names.get(k.split("#")[0], k) + (" — class not stated" if k.endswith("#class-not-stated") else ""),
               "cells": {f'{b["fund"]}:{b["basis"]}': b["issuers"].get(k) for f in funds for b in f["bases"]},
               "conditions": conditions.get(k.split("#")[0], []) if not k.endswith("#class-not-stated") else []} for k in issuers]
    out = {"schema": SCHEMA + "#view", "notebook_id": nb.get("notebook_id"), "version": nb.get("version"), "question": nb.get("question"), "cutoff": cutoff,
           "catalog": nb.get("catalog"), "funds": funds, "columns": [f'{b["fund"]}:{b["basis"]}' for f in funds for b in f["bases"]], "matrix": matrix,
           "dates": dates, "snapshot_after_cutoff": after, "missing_snapshot": missing, "limits": list(LIMITS), "probability_claim": False}
    if not weighted:
        out["combined"] = {"status": "NO_WEIGHTS", "reason": "no research weights were entered: the matrix is shown per fund only"}
    elif missing:
        out["combined"] = {"status": "REFUSED_MISSING_SNAPSHOT", "reason": "no dated table for " + ", ".join(missing), "next_source": {t: next(f["next_source"] for f in funds if f["ticker"] == t) for t in missing}}
    elif len(dates) > 1:
        out["combined"] = {"status": "SIDE_BY_SIDE_ONLY", "reason": f"snapshot dates differ ({', '.join(dates)}): not a contemporaneous exact combined exposure",
                           "next_source": {f["ticker"]: f["next_source"] for f in funds if f["next_source"]}}
    else:
        out["combined"] = combine(nb, funds, conditions, names)
    out["view_digest"] = w.digest({k: out[k] for k in ("notebook_id", "version", "columns", "matrix", "dates", "combined")})
    return out


def combine(nb, funds, conditions, names) -> dict:
    wt = {f["ticker"]: D(str(f["weight"])) for f in nb["funds"]}
    res = {}
    for basis in ("ORDINARY_HOLDINGS", "SWAP_REFERENCE"):
        bs = [b for f in funds for b in f["bases"] if b["basis"] == basis]
        if not bs:
            continue
        exp = {}; cat = {"unmatched": D(0), "cash_other": D(0), "held_fund": D(0), "not_shown": D(0), "file_residual": D(0)}
        for b in bs:
            k_ = wt[b["fund"]] / D(100)
            for k, v in b["issuers"].items():
                exp[k] = exp.get(k, D(0)) + k_ * D(v)
            cat["unmatched"] += k_ * D(b["unmatched"]); cat["cash_other"] += k_ * D(b["cash_other"]); cat["held_fund"] += k_ * D(b["held_fund_total"]); cat["not_shown"] += k_ * D(b["not_shown"]); cat["file_residual"] += k_ * D(b["file_residual"])
        alloc = sum((wt[b["fund"]] for b in bs), D(0)); known = sum(exp.values(), D(0))
        if known + sum(cat.values()) != alloc:
            raise DeltaRefusal("NOTEBOOK_ARITHMETIC", f"{basis}: categories {w.s(known + sum(cat.values()))} do not add to the allocation {w.s(alloc)}")
        cov = {"linked": D(0), "evaluated": D(0), "owner_reviewed": D(0)}
        for k, v in exp.items():
            cs = conditions.get(k.split("#")[0], []) if not k.endswith("#class-not-stated") else []
            if cs:
                cov["linked"] += v
            if any(c["evaluated"] for c in cs):
                cov["evaluated"] += v
            if any(c.get("owner_reviewed") for c in cs):
                cov["owner_reviewed"] += v
        res[basis] = {"allocation": w.s(alloc), "funds": [b["fund"] for b in bs], "completeness": "COMPLETE" if all(b["completeness"] == "COMPLETE" for b in bs) else "PARTIAL",
                      "issuers": sorted(({"issuer": k, "name": names.get(k.split("#")[0], k), "weight": w.s(v)} for k, v in exp.items()), key=lambda r: (-D(r["weight"]), r["issuer"])),
                      "known": w.s(known), **{k: w.s(v) for k, v in cat.items()}, "coverage": {k: w.s(v) for k, v in cov.items()}}
    return {"status": "COMBINED_SAME_DATE", "bases": res,
            "note": "per basis: allocation = known issuers + unmatched identity + cash/other + held funds + not shown + the sponsor file's own rounding residual; the bases are never added together"}


# ---------------------------------------------------------------- drafts available after a sourced change

def staleness(nb: dict, desk_root, catalog_name: str | None) -> list[dict]:
    from v9.delta import thesis as T
    out = []
    if catalog_name and (nb.get("catalog") or {}).get("file") and nb["catalog"]["file"] != catalog_name:
        out.append({"kind": "CATALOG", "bound": nb["catalog"]["file"], "available": catalog_name, "status": "NEW_DRAFT_AVAILABLE"})
    root = pathlib.Path(desk_root) / "theses"
    if not (root / "theses.jsonl").exists():
        T.ThesisStore(root).records()          # R03-40 lead (RS2-01): a lost journal is refused, not read as 'no stale bindings'
    else:
        st = T.ThesisStore(root); ids = set(st.ids())                          # R03-40 lead (RS2-01): a damaged or incomplete journal is refused (records())
        for tid, b in (nb.get("bindings") or {}).items():
            if tid not in ids:                                                  # a binding to a thesis this journal does not hold: nothing to compare
                continue
            cur = st.get(tid)                                                   # R03-42 wb (IR41-S1-06): any other refusal (a later-build version:
            #                                                                     UNSUPPORTED_VERSION; a digest mismatch) is raised, never read as 'no new draft'
            if cur["spec_digest"] != b.get("spec_digest"):
                out.append({"kind": "THESIS", "thesis_id": tid, "bound_version": b.get("version"), "available_version": cur["version"], "status": "NEW_DRAFT_AVAILABLE"})
    return out


class NotebookStore:
    """Append-only journal of notebook versions (desk/notebooks/notebooks.jsonl). The entered strings are stored as
    entered; identical content returns the existing version; earlier versions are never rewritten."""

    def __init__(self, root):
        self.root = pathlib.Path(root); self.path = self.root / "notebooks.jsonl"

    def records(self):
        from v9.delta import jsonl_tail as JT                                    # R0338-IR-02/IR-08: "\n" lines only; a torn last line is not a record
        return JT.records(self.path)

    def save(self, nb: dict, catalog: dict, *, notebook_id: str | None = None, note: str = "") -> dict:
        validate(nb, catalog)
        body = {k: v for k, v in nb.items() if k not in ("notebook_id", "version", "saved_at")}
        self.root.mkdir(parents=True, exist_ok=True)                        # R03-37: the folder is created by the first write, never by reading
        with open(self.root / ".lock", "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                recs = self.records()
                if notebook_id is None:
                    same = next((r for r in recs if w.digest(r["content"]) == w.digest(body)), None)
                    if same:
                        return same
                    notebook_id = f"NB-{len({r['notebook_id'] for r in recs}) + 1}"
                mine = [r for r in recs if r["notebook_id"] == notebook_id]
                if mine and w.digest(mine[-1]["content"]) == w.digest(body):
                    return mine[-1]
                rec = {"notebook_id": notebook_id, "version": len(mine) + 1, "saved_at": now_ts(), "note": note, "content": copy.deepcopy(body), "content_digest": w.digest(body)}
                from v9.delta import jsonl_tail as JT
                JT.seal(self.path)                                                 # R0338-IR-08: never glued onto a torn last line
                with open(self.path, "a") as f:
                    f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")
                return rec
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    def get(self, notebook_id: str, version: int | None = None) -> dict:
        mine = [r for r in self.records() if r["notebook_id"] == notebook_id]
        rec = (mine[-1] if mine else None) if version is None else next((r for r in mine if r["version"] == version), None)
        if rec is None or w.digest(rec["content"]) != rec["content_digest"]:
            raise DeltaRefusal("NOTEBOOK", f"no intact notebook {notebook_id} v{version}")
        return dict(rec["content"], notebook_id=rec["notebook_id"], version=rec["version"], saved_at=rec["saved_at"])

    def ids(self):
        return list(dict.fromkeys(r["notebook_id"] for r in self.records()))


def fixture_catalog() -> dict:
    """FICTIONAL date-compatible basket for the R03-6 N2 reference arithmetic (not real funds, issuers or returns)."""
    row = lambda n, wgt, t=None: {"ticker": t, "name": n, "weight": wgt, "asset_class": "Equity"}
    card = lambda t, st, **kw: dict({"schema": "yuclaw.etf.card/1", "ticker": t, "listing_id": f"XTSE:{t}:CAD", "trading_currency": "CAD", "structure": st, "next_source": None}, **kw)
    h = lambda rows: {"as_of": "2026-10-30", "completeness": "COMPLETE", "rows": rows, "weight_total": "100"}
    return {"etfs": {"FA": card("FA", "physical_equity", holdings=h([row("I1 CORP", "40", "I1"), row("I2 CORP", "30", "I2"), row("OTHER A (fictional)", "30")])),
                     "FB": card("FB", "physical_equity", holdings=h([row("I1 CORP", "10", "I1"), row("I3 CORP", "50", "I3"), row("OTHER B (fictional)", "40")])),
                     "FC": card("FC", "synthetic_total_return_swap", holdings=None, swap_reference={"as_of": "2026-10-30", "rows": [row("I1 CORP", "60", "I1"), row("OTHER C (fictional)", "40")]})},
            "issuer_keys": {"I1": "fict:I1", "I2": "fict:I2", "I3": "fict:I3"},
            "companies": {"I1": {"name": "Issuer One (fictional)", "issuer_key": "fict:I1"}, "I2": {"name": "Issuer Two (fictional)", "issuer_key": "fict:I2"}, "I3": {"name": "Issuer Three (fictional)", "issuer_key": "fict:I3"}}}
