"""R03-44 (worker ym, fork G3): synthetic stand-ins for tests that read or copied the real desk (pytest-free; unittest and pytest).

Everything here is FICTIONAL and written inside the caller's temporary folder. Nothing reads, lists or copies the real desk,
research ledger or source archive. Built on v9.delta.practice (fictional ZZNR / ZZCP) and the restricted thesis fixtures.
Hand arithmetic: run/v10/evidence_r0344_*/ym/expected/G3_EXPECTED.md (written before the converted tests first ran).

evidence_root(tmp)   a practice workspace plus:
    * two fictional quarterly documents of "Northern Resources" (D_Q2, D_Q3; CAD millions) archived with fetch logs, and one
      document reachable only through the source index (no fetch log), each with an OBSERVED publication time;
    * a fictional ledger (Source + Fact records, PARSER_EXTRACTED) binding cash, a capex forecast and a nine-month cash-flow figure;
    * ZZNR-T2 v1 (Q2 basis) and v2 (Q3 basis), the stand-in for CNQ-T2 (2 relative periods Y1/Y2, one unrestricted account),
      its change card v1 -> v2 and a hand-written draft replay decomposition; ZZNR-T6 (also cites D_Q3; the CNQ-T1 stand-in);
    * ZZCP-T1-put (gated restricted case with an UNKNOWN release prerequisite and a put; the CIFR-T1-put stand-in);
    * ZZCP-T1-replay (practice ZZCP case with information cutoff 2026-09-01 citing a report published 2026-11-04; the AEM-T1-replay
      stand-in);
    * a review overlay and typed routes for matter M:ZZNR:U-capex (the M:CNQ:U-capex stand-in).
coverage_desk(tmp)   a practice desk with a fictional fund catalog (XTSE/CAD lines) and notebooks NB-1 (two complete physical funds,
                     same date) and NB-2 (a swap-reference fund and a fund with a sponsor look-through table).
scope_root(tmp)      ZZCW-T1, the CRWV-T1 stand-in: a debt obligation citing two lines of a fictional maturity schedule through ledger facts."""
from __future__ import annotations

import hashlib
import json
import pathlib

from v9.delta import changes as C, desk as K, practice as PR, research as R, routing as RT, srcindex as SI, thesis as T, thesis_view as TV, workspace as w
from v9.delta import passages as P
from v9.delta.store import DeltaStore

try:
    import xn_synthetic_fixtures as XN
except ImportError:                                                     # imported as tests.ym_fx_g3 with only the repo root on sys.path
    from tests import xn_synthetic_fixtures as XN

LABEL = PR.LABEL
CAD = "(in millions of Canadian dollars)"
FILER = "9990001"
BASE_URL = f"https://fictional.invalid/Archives/edgar/data/{FILER}"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _table(caption, head, rows):
    h = "".join(f"<th>{c}</th>" for c in ["Item"] + head); b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><caption>{caption}</caption><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


def _html(title, *parts) -> bytes:
    return (f"<!doctype html><html lang=en><meta charset=utf-8><title>{title}</title><p>FICTIONAL TEST DOCUMENT. {title}</p>" + "".join(parts) + "<p>Not an issuer document.</p></html>").encode("utf-8")


Q2_CASH = "Cash and cash equivalents 6,910"
Q3_CASH = "Cash and cash equivalents 7,340"
DEBT = "Current portion of long-term debt 1,200"
Q2_CAPEX = "forecasts 2026 operating capital of 5,990"
CFO9 = "Cash flows from operating activities 2,415"
DOCS = {
    "q2": ("zz9-20260630.htm", f"{BASE_URL}/zz9-20260630.htm", "2026-08-05T20:00:00Z", "2026-08-06T01:00:00Z", True,
           _html("Northern Resources (fictional) second quarter 2026 report",
                 _table(CAD, ["June 30, 2026"], [["Cash and cash equivalents", "6,910"], ["Current portion of long-term debt", "1,200"]]),
                 "<p>The fictional company now forecasts 2026 operating capital of 5,990 and a 2026 net acquisition capital of 1,526.</p>")),
    "q3": ("zz9-20260930.htm", f"{BASE_URL}/zz9-20260930.htm", "2026-11-05T20:00:00Z", "2026-11-06T01:00:00Z", True,
           _html("Northern Resources (fictional) third quarter 2026 report",
                 _table(CAD, ["September 30, 2026"], [["Cash and cash equivalents", "7,340"], ["Current portion of long-term debt", "1,200"]]))),
    "nolog": ("zz9-10q-20260930.htm", f"{BASE_URL}/zz9-10q-20260930.htm", "2026-11-06T21:00:00Z", None, False,
              _html("Northern Resources (fictional) quarterly filing, nine months 2026",
                    _table(CAD, ["Nine months ended September 30, 2026"], [["Cash flows from operating activities", "2,415"]]))),
}
URL = {k: v[1] for k, v in DOCS.items()}
SHA = {k: _sha(v[5]) for k, v in DOCS.items()}
FACT_CASH = "fact:ZZNR:cash.20260930"
FACT_Q2 = "fact:ZZNR:guidance.capex.fy2026.q2"
FACT_CFO = "fact:ZZNR:cfo.9m.2026"
REPLAY = {"old": "-3480", "new": "50", "rebasing": "430", "new_information": "3100"}


def _publish(root: pathlib.Path, desk: pathlib.Path, docs: dict, folder: str = "ym_g3") -> None:
    """Archive fictional documents under root/v10/sources/ym_g3*/ (fetch log only where `logged`) and add them to the desk's source
    index with an OBSERVED publication time (as practice.init does for its own documents)."""
    logged = root / "v10/sources" / folder; unlogged = root / "v10/sources" / f"{folder}_nolog"; logged.mkdir(parents=True, exist_ok=True); unlogged.mkdir(parents=True, exist_ok=True)
    man = []
    for k, (name, url, published, retrieved, log, raw) in docs.items():
        (logged if log else unlogged).joinpath(name).write_bytes(raw)
        if log:
            man.append({"name": name, "url": url, "status": "RETRIEVED", "sha256": _sha(raw), "retrieved_at": retrieved, "final_url": url, "content_type": "text/html"})
    (logged / "FETCH.json").write_text(json.dumps({"documents": man}, indent=1))
    built = SI.build(root, ledger_file=None); ip = SI.index_path(desk); idx = json.loads(ip.read_text())
    for k, (name, url, published, _r, _log, raw) in docs.items():
        d = built["documents"][_sha(raw)]
        d["publication"] = [{"source_id": f"fictional:{name}", "version": 1, "url": url, "title": name, "form": "FICTIONAL", "issuer": "fictional", "accession": None,
                             "published_at": published, "published_at_status": "OBSERVED", "rights": "FICTIONAL"}]
        d.setdefault("url", url)
        idx["documents"][_sha(raw)] = d
    ip.write_text(json.dumps(idx, sort_keys=True)); SI._cache.clear()


def _locator(raw: bytes, quote: str) -> dict:
    v = P.text_view(raw); loc = P.locate(v, quote)
    return {"quote": quote, "byte_start": loc["byte_start"], "byte_end": loc["byte_end"], "table_cell": f"TEXT_VIEW sha256={v['sha256']}"}


def _ledger(root: pathlib.Path) -> None:
    led = DeltaStore(root / "research/ledger")
    for k in ("q2", "q3", "nolog"):
        name, url, published, _r, _l, raw = DOCS[k]
        led.put("Source", {"source_id": f"src:zz9-{k}", "title": name, "issuer": "FICTIONAL", "url": url, "rights": "FICTIONAL", "fictional": True, "published_at": published,
                           "observed_at": "2026-11-07T00:00:00Z", "available_as_of": "2026-11-07T00:00:00Z", "version": 1, "sha256": _sha(raw), "bytes": len(raw)}, op_id=f"ym:g3:src:{k}")
    facts = ((FACT_CASH, "q3", "cash", {"label": "2026-09-30", "type": "POINT", "start": None, "end": "2026-09-30"}, "7340", Q3_CASH),
             (FACT_Q2, "q2", "guidance.capex", {"label": "FY2026", "type": "FY", "start": "2026-01-01", "end": "2026-12-31"}, "5990", Q2_CAPEX),
             (FACT_CFO, "nolog", "cfo", {"label": "9M2026", "type": "CUSTOM", "start": "2026-01-01", "end": "2026-09-30"}, "2415", CFO9))
    for fid, k, metric, period, value, quote in facts:
        led.put("Fact", {"fact_id": fid, "entity": "ZZNR", "metric": metric, "period": period, "epistemic": "OBSERVED", "value": value, "unit": "CAD_million", "currency": "CAD",
                         "source_id": f"src:zz9-{k}", "source_version": 1, "locator": _locator(DOCS[k][5], quote), "available_at": DOCS[k][2], "observed_at": "2026-11-07T00:00:00Z",
                         "support_review_status": "PARSER_EXTRACTED"}, op_id=f"ym:g3:fact:{metric}")
    SI._cache.clear()


def _cite(k, quote, value, *, fact_id=None, date=None):
    return {"url": URL[k], "sha256": SHA[k], "quote": quote, "value": value, "unit": "CAD_million", "fact_id": fact_id, "date": date or DOCS[k][2][:10], "available_at": DOCS[k][2]}


def nr_case(version: int) -> dict:
    """ZZNR-T2 case: v1 on the Q2 basis (opening 6910 at 2026-06-30), v2 on the Q3 basis (opening 7340 at 2026-09-30)."""
    k, opening, odate, as_of, quote = (("q2", "6910", "2026-06-30", "2026-08-06", Q2_CASH) if version == 1 else ("q3", "7340", "2026-09-30", "2026-11-06", Q3_CASH))
    keys = ["Y1", "Y2"]
    c = {"schema": w.CASE_SCHEMA, "entity": "ZZNR", "label": LABEL + " (R03-44 ym G3)", "as_of": as_of, "unit": "CAD millions; million shares", "version": version,
         "periods": [{"key": y, "from": y} for y in keys], "window_years": keys, "window_choices": keys, "currency": {"reporting": "CAD"},
         "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
         "obligations": [{"key": "ltd", "kind": "scheduled", "label": {"en": "Long-term debt repayments (fictional)", "fr": "Remboursements de dette à long terme (fictifs)"}, "opening_principal": "6410",
                          "schedule": {"Y1": "1200", "Y2": "5210"}, "basis": "fictional", "evidence": [_cite(k, DEBT, "1200")]}],
         "interest": {"by_period": {y: {"reference": "0"} for y in keys}, "basis": "fictional: no interest"}, "cash": {"reported": []},
         "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Usable cash", "fr": "Trésorerie utilisable"}, "uses": {"en": "any purpose", "fr": "tout usage"},
                       "opening": {"value": opening, "date": odate, "evidence": _cite(k, quote, opening, fact_id=FACT_CASH if version == 2 else None, date=odate)}}],
         "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}], "case_digest": None}
    if version == 2:
        c["revision"] = {"kind": "NEW_INFORMATION", "en": "FICTIONAL: third-quarter report", "fr": "FICTIF : rapport du troisième trimestre"}
    return c


NR_AXES = [{"name": "oc_Y2", "label": {"en": "Operating cash change Y2 (fictional)", "fr": "Variation de la trésorerie d’exploitation Y2 (fictive)"}, "op": "add", "paths": ["operating_cash.Y2"],
            "values": ["0", "-200", "-400"], "unit": "CAD millions", "origin": "ASSUMPTION", "bounds": ["-400", "0"], "rule": "fictional loss 0 / 200 / 400"},
           {"name": "capex_Y2", "label": {"en": "Capex overrun Y2 (fictional)", "fr": "Dépassement d’investissement Y2 (fictif)"}, "op": "add", "paths": ["capex.Y2"],
            "values": ["0", "100", "300"], "unit": "CAD millions", "origin": "ASSUMPTION", "bounds": ["0", "300"], "rule": "fictional overrun 0 / 100 / 300"}]
LEVER_NOTE = {"origin": "ASSUMPTION", "note": "fictional recovery lever"}
NR_LEVERS = [{"id": "oc+100-Y2", "kind": "ADDITIONAL_OPERATING_CASH", "label": "fictional +100 operating cash in Y2", "changes": [{"op": "add", "paths": ["operating_cash.Y2"], "value": "100"}], "binding": LEVER_NOTE},
             {"id": "oc+300-Y2", "kind": "ADDITIONAL_OPERATING_CASH", "label": "fictional +300 operating cash in Y2", "changes": [{"op": "add", "paths": ["operating_cash.Y2"], "value": "300"}], "binding": LEVER_NOTE},
             {"id": "zz-refi-term-facility", "kind": "NEW_FINANCING", "label": "fictional new term facility", "binding": LEVER_NOTE}]


def nr_spec(case: dict, *, threshold: str = "0") -> dict:
    v = case["version"]; k = "q2" if v == 1 else "q3"
    opening = case["accounts"][0]["opening"]["value"]
    base = {"opening_usable_cash": opening, "operating_cash": {"Y1": "4000", "Y2": "4000" if v == 1 else "7100"}, "capex": {"Y1": "5990", "Y2": "5990"}, "interest_override": {"Y1": "0", "Y2": "0"}}
    s = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": "ZZNR", "currency": "CAD", "unit": "CAD millions", "case": {"entity": "ZZNR", "version": v, "digest": w.digest(case)},
         "from": "Y1", "through": "Y2", "operator": ">=", "threshold": threshold, "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base,
         "origins": [{"path": "opening_usable_cash", "origin": "SOURCE", "ref": URL[k], "as_of": case["accounts"][0]["opening"]["date"], "quote": case["accounts"][0]["opening"]["evidence"]["quote"], "note": LABEL},
                     {"path": "operating_cash", "origin": "ASSUMPTION", "note": LABEL}, {"path": "capex", "origin": "ASSUMPTION", "note": "fictional: not restated in the fictional Q3 report"},
                     {"path": "interest_override", "origin": "ASSUMPTION", "note": LABEL}],
         "label": LABEL, "version": 1, "status": "DRAFT", "domain": {"axes": NR_AXES, "max_evaluations": 50}, "alternatives": [],
         "unknowns": [{"id": "U-capex", "question": "Which 2026 capital figure applies to Y1?", "affects": "usable cash Y1", "source_to_seek": "the fictional capital budget",
                       "resolves_when": "the fictional budget is archived",
                       "candidates": [{"label": "operating capital forecast 5990", "changes": [{"op": "set", "paths": ["capex.Y1"], "value": "5990"}]},
                                      {"label": "operating capital budget 6300", "changes": [{"op": "set", "paths": ["capex.Y1"], "value": "6300"}]}]}]}
    s["spec_digest"] = T.spec_digest(s); T.validate(s, case)
    return s


def _replay(desk_root: pathlib.Path, s1: dict, s2: dict) -> None:
    """A hand-written, FICTIONAL draft decomposition of ZZNR-T2 v1 -> v2 (the recorded replay format of the real desk's replay files)."""
    r = {"schema": "yuclaw.thesis-replay/1", "label": LABEL, "thesis_id": "ZZNR-T2", "specs": [s1["spec_digest"], s2["spec_digest"]],
         "comparison": {"like_for_like": False, "why": "fictional: the opening date moved from 2026-06-30 to 2026-09-30, so Y1/Y2 are different intervals"},
         "values": {"old_margin_v1": REPLAY["old"], "rebasing_total": REPLAY["rebasing"], "new_information_total": REPLAY["new_information"], "new_margin_v2": REPLAY["new"]},
         "attribution": {"steps": [{"step": "period re-basing (fictional)", "contribution": {"Y2": REPLAY["rebasing"]}},
                                   {"step": "new information (fictional)", "contribution": {"Y2": REPLAY["new_information"]}}],
                         "total": {"Y2": "3530"}},
         "limits": ["FICTIONAL draft decomposition: it adds up; it is not a verified causal attribution"]}
    p = desk_root / "theses/replays"; p.mkdir(parents=True, exist_ok=True); (p / "ZZNR-T2.json").write_text(json.dumps(r, indent=1))


def _put_thesis():
    c, s = XN.gated_case(put=True)
    c["entity"] = s["entity"] = s["case"]["entity"] = "ZZCP"; s["case"]["digest"] = w.digest(c); s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return c, s


def _replay_case(o: dict) -> tuple:
    """ZZCP-T1-replay: the practice ZZCP case and spec with an information cutoff of 2026-09-01; its citations (the fictional ZZCP Q3
    report, published 2026-11-04T12:00:00Z) were not public at that cutoff."""
    cp, cpurl = o["documents"]["zzcp_q3.htm"], PR.DOCS["zzcp_q3.htm"][0]
    case = PR._case("ZZCP", opening="50", obligation="100", ccy="USD", ev={"ob": [], "cash": PR._citation(cpurl, cp, "Cash and cash equivalents 50", "50", "USD_million")})
    case["as_of"] = "2026-09-01"; case["information_cutoff"] = "2026-09-01"; case["label"] = LABEL + " (replay stand-in)"
    spec = PR._spec("ZZCP", case, ccy="USD", opening="50", inflow="0"); spec["label"] = LABEL + " (replay stand-in)"; spec["spec_digest"] = T.spec_digest(spec)
    return case, spec


def legacy_case(st, case: dict) -> str:
    """Store a case the way builds before R03-10 stored it (content-addressed file, no write-time cutoff audit). Today's save_case
    refuses a NEW case citing what was not public by its cutoff (CASE_CITES_AFTER_CUTOFF); the replay stand-in is such an old record."""
    dg = w.digest(case); d = pathlib.Path(st.root) / "cases"; d.mkdir(parents=True, exist_ok=True)
    (d / f"{dg}.json").write_text(json.dumps(case, ensure_ascii=False, sort_keys=True))
    return dg


def review_overlay() -> dict:
    return {"items": {"ZZNR-T2:U-capex": {"group": "INTERPRETATION", "metric": "2026 capital (fictional)", "facts": [FACT_Q2],
                                          "passages": [{"url": URL["q2"], "quote": Q2_CAPEX, "available_at": "2026-08-06", "title": "Northern Resources (fictional) Q2 2026 report", "measure": "2026 operating capital forecast"},
                                                       {"quote": "The fictional budget of 6,300 was announced in a press call (no archived document).", "measure": "2026 operating capital budget (initial)"}]}}}


def review_routes() -> dict:
    per = {"type": "FY", "label": "FY2026", "start": "2026-01-01", "end": "2026-12-31"}
    one = RT.request("SELECT_METRIC_SPAN", source_digest=SHA["q2"], source_available_at="2026-08-05T20:00:00Z", cutoff="2026-11-06", entity="ZZNR", unit="CAD_million", period=per,
                     criteria={"measure": "operating capital"},
                     options=[{"id": "fcst", "label": "2026 operating capital forecast", "value": "5990", "unit": "CAD_million", "period": per, "measure": "operating capital"},
                              {"id": "netacq", "label": "2026 net acquisition capital forecast", "value": "1526", "unit": "CAD_million", "period": per, "measure": "net acquisitions"},
                              {"id": "budget", "label": "2026 operating capital budget (initial)", "value": "6300", "unit": None, "period": per, "measure": "operating capital"}])
    two = RT.request("SELECT_METRIC_SPAN", source_digest=SHA["q2"], source_available_at="2026-08-05T20:00:00Z", cutoff="2026-11-06", entity="ZZNR", unit="CAD_million", period=per,
                     criteria={"measure": "operating capital"},
                     options=[{"id": "span_a", "label": "operating capital, table", "value": "5990", "unit": "CAD_million", "period": per, "measure": "operating capital"},
                              {"id": "span_b", "label": "operating capital, narrative", "value": "6125", "unit": "CAD_million", "period": per, "measure": "operating capital"}])
    return {"schema": "yuclaw.review-routes/1", "requests": {"ZZNR-T2:U-capex": [one, two]}}


def _notebook(d) -> None:
    """Re-issue the practice catalog as CATALOG_v2.json with ZZEF on an XTSE line (notebooks accept TSX/CAD lines only; the fund and
    its holdings stay fictional) and save one notebook on ZZEF bound to the desk's current theses (as tests/xn_synthetic_fixtures does)."""
    from v9.delta import notebook as N, notebook_view as NV
    cat = PR.catalog(); cat["etfs"]["ZZEF"]["listing_id"] = "XTSE:ZZEF:CAD"
    (d.root / "canada/CATALOG_v2.json").write_text(json.dumps(cat, ensure_ascii=False)); (d.root / "canada/CURRENT.txt").write_text("CATALOG_v2.json\n")
    nb = {"schema": N.SCHEMA, "funds": [{"ticker": "ZZEF"}]}; nb["bindings"] = NV.bindings(d, nb, cat); N.NotebookStore(d.root / "notebooks").save(nb, cat)


def evidence_root(tmp, *, review: bool = True):
    """(root, Desk) — see the module docstring. The workspace is marked isolated (practice.init)."""
    root = pathlib.Path(tmp) / "w"; o = PR.init(root); d = K.Desk(o["desk"]); dr = d.root
    _publish(root, dr, DOCS); _ledger(root)
    st = TV.store_for(d)
    c1 = nr_case(1); s1 = nr_spec(c1); st.save_case(c1); st.save(s1, thesis_id="ZZNR-T2", note=LABEL)
    _notebook(d)                                                       # binds ZZNR-T2 v1 and ZZCP-T1 (a later card lists ZZCP-T1 as an unaffected dependent)
    c2 = nr_case(2); s2 = nr_spec(c2); st.save_case(c2); st.save(s2, thesis_id="ZZNR-T2", note="FICTIONAL third-quarter update")
    s1, s2 = st.get("ZZNR-T2", 1)["spec"], st.get("ZZNR-T2", 2)["spec"]   # the saved versions (their digests bind the replay, card and request)
    _replay(dr, s1, s2); C.ChangeStore(dr / "changes").save(C.card(dr, "ZZNR-T2", 1, 2))
    from v9.delta import stress as S
    S.StressStore(dr / "theses/stress").save(S.request(s2, c2, x="oc_Y2", y="capex_Y2", levers=NR_LEVERS, thesis_id="ZZNR-T2"), note="fictional")
    s6 = nr_spec(c2, threshold="1000"); st.save(s6, thesis_id="ZZNR-T6", note="fictional second question on the same case")
    cp, sp = _put_thesis(); st.save_case(cp); st.save(sp, thesis_id="ZZCP-T1-put", note="fictional gated put stand-in")
    cr, sr = _replay_case(o); legacy_case(st, cr); st.save(sr, thesis_id="ZZCP-T1-replay", note="fictional replay stand-in")
    if review:
        (dr / "review").mkdir(exist_ok=True)
        (dr / "review/overlay.json").write_text(json.dumps(review_overlay(), indent=1)); (dr / "review/routes.json").write_text(json.dumps(review_routes(), indent=1))
    SI._cache.clear()
    return root, d


def review_patch():
    from unittest import mock
    from v9.delta import review_view as RV
    return mock.patch.object(RV, "THESES", tuple(RV.THESES) + ("ZZNR-T2",))


# ---------------------------------------------------------------- coverage (test_v10_coverage.py)
def _row(name, weight, ticker=None):
    return {"ticker": ticker, "name": name, "asset_class": "Equity", "weight": weight}


def _card(t, structure, **kw):
    return dict({"schema": "yuclaw.etf.card/1", "ticker": t, "listing_id": f"XTSE:{t}:CAD", "sponsor": "Fictional Fund Sponsor", "pool": "practice", "exposure": "fictional", "structure": structure,
                 "trading_currency": "CAD", "fees": [], "observations": [], "next_source": None}, **kw)


def coverage_catalog() -> dict:
    tbl = lambda rows, as_of="2026-10-31": {"as_of": as_of, "completeness": "COMPLETE", "weight_total": "100", "rows": rows}
    cat = PR.catalog()
    cat["etfs"] = {
        "ZZEA": _card("ZZEA", "physical_equity", holdings=tbl([_row("NORTHERN RESOURCES", "60", "ZZNR"), _row("COMPUTE PARTNERS", "40", "ZZCP")])),
        "ZZEB": _card("ZZEB", "physical_equity", holdings=tbl([_row("NORTHERN RESOURCES", "25", "ZZNR"), _row("COMPUTE PARTNERS", "15", "ZZCP"), _row("OTHER HOLDINGS (fictional)", "60")])),
        "ZZHX": _card("ZZHX", "synthetic_total_return_swap", holdings=None, holdings_unavailable="fictional swap exposure",
                      swap_reference={"as_of": "2026-10-30", "completeness": "COMPLETE", "weight_total": "100", "note": "fictional reference index; not collateral",
                                      "rows": [_row("NORTHERN RESOURCES", "20", "ZZNR"), _row("OTHER INDEX CONSTITUENTS (fictional)", "80")]}),
        "ZZEC": _card("ZZEC", "physical_equity", holdings=tbl([_row("NORTHERN RESOURCES", "30", "ZZNR"), _row("COMPUTE PARTNERS", "30", "ZZCP"), _row("OTHER HOLDINGS (fictional)", "40")]),
                      underlying_holdings=tbl([_row("NORTHERN RESOURCES", "50", "ZZNR"), _row("OTHER UNDERLYING (fictional)", "50")]))}
    return cat


def coverage_desk(tmp):
    """(Desk, catalog): practice desk, catalog CATALOG_v2.json = coverage_catalog(), notebooks NB-1 = [ZZEA, ZZEB], NB-2 = [ZZHX, ZZEC]."""
    from v9.delta import notebook as N, notebook_view as NV
    root = pathlib.Path(tmp) / "w"; PR.init(root); d = K.Desk(root / "desk"); cat = coverage_catalog()
    (d.root / "canada/CATALOG_v2.json").write_text(json.dumps(cat, ensure_ascii=False)); (d.root / "canada/CURRENT.txt").write_text("CATALOG_v2.json\n")
    nst = NV.store_for(d)
    for funds in (["ZZEA", "ZZEB"], ["ZZHX", "ZZEC"]):
        nb = {"schema": N.SCHEMA, "funds": [{"ticker": t} for t in funds], "question": {"text": "fictional coverage question"}}; nst.save(nb, cat)
    return d, cat


# ---------------------------------------------------------------- r0313f2 downstream (test_v10_r0313f2_scope.py): ZZCW-T1 stands in for CRWV-T1
CW_LEAD = "<p>As of June 30, 2026, principal payments on the fictional notes (in millions of U.S. dollars):</p>"
CW_DOC = _html("Compute Works (fictional) second quarter 2026 report",
               CW_LEAD + "<table><tr><th>Year</th><th>Amount</th></tr><tr><td>2027</td><td>1,000</td></tr><tr><td>2028</td><td>1,500</td></tr><tr><td>Thereafter</td><td>2,000</td></tr></table>")
CW_URL = "https://fictional.invalid/zzcw/zzcw-20260630.htm"
CW_FACT = "fact:ZZCW:principal.sched.20260630"


def scope_root(tmp):
    """(root, Desk): a practice workspace with ZZCW-T1 v1 (USD millions, 2027/2028): obligation "debt" cites two lines of the fictional
    maturity schedule through ledger facts (.2027 with period FY2027; .thereafter with no end date). Hand arithmetic: opening 3000,
    operating cash 500 / 500, no capex, debt 1000 / 1500: 2027 = 2500, 2028 = 1500 (holds)."""
    root = pathlib.Path(tmp) / "w"; PR.init(root); d = K.Desk(root / "desk")
    docs = {"cw": ("zzcw-20260630.htm", CW_URL, "2026-08-07T20:00:00Z", "2026-08-08T01:00:00Z", True, CW_DOC)}
    _publish(root, d.root, docs, folder="ym_g3_cw")
    sha = _sha(CW_DOC); led = DeltaStore(root / "research/ledger")
    led.put("Source", {"source_id": "src:zzcw-q2", "title": "zzcw-20260630.htm", "issuer": "FICTIONAL", "url": CW_URL, "rights": "FICTIONAL", "fictional": True, "published_at": "2026-08-07T20:00:00Z",
                       "observed_at": "2026-11-07T00:00:00Z", "available_as_of": "2026-11-07T00:00:00Z", "version": 1, "sha256": sha, "bytes": len(CW_DOC)}, op_id="ym:g3:src:cw")
    for suffix, period, value, quote in ((".2027", {"label": "CY2027", "type": "FY", "start": "2027-01-01", "end": "2027-12-31"}, "1000", "2027 1,000"),
                                         (".thereafter", {"label": "thereafter", "type": "CUSTOM", "start": "2029-01-01", "end": None}, "2000", "Thereafter 2,000")):
        led.put("Fact", {"fact_id": CW_FACT + suffix, "entity": "ZZCW", "metric": "principal.sched", "period": period, "epistemic": "OBSERVED", "value": value, "unit": "USD_million", "currency": "USD",
                         "source_id": "src:zzcw-q2", "source_version": 1, "locator": {"quote": quote}, "available_at": "2026-08-07T20:00:00Z", "observed_at": "2026-11-07T00:00:00Z",
                         "support_review_status": "PARSER_EXTRACTED"}, op_id=f"ym:g3:fact:cw{suffix}")
    SI._cache.clear()
    cite = lambda suffix, quote, value: {"url": CW_URL, "sha256": sha, "quote": quote, "value": value, "unit": "USD_million", "fact_id": CW_FACT + suffix, "date": "2026-06-30", "available_at": "2026-08-07T20:00:00Z"}
    yrs = ["2027", "2028"]
    c = {"schema": w.CASE_SCHEMA, "entity": "ZZCW", "label": LABEL + " (R03-44 ym G3 scope)", "as_of": "2026-11-07", "unit": "USD millions; million shares", "version": 1, "periods": [{"key": y, "from": y} for y in yrs],
         "window_years": yrs, "window_choices": yrs, "currency": {"reporting": "USD"}, "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
         "obligations": [{"key": "debt", "kind": "scheduled", "label": {"en": "Fictional note principal", "fr": "Capital de billets fictifs"}, "opening_principal": "4500", "schedule": {"2027": "1000", "2028": "1500"}, "basis": "fictional",
                          "evidence": [cite(".2027", "2027 1,000", "1000"), cite(".thereafter", "Thereafter 2,000", "2000")]}],
         "interest": {"by_period": {y: {"reference": "0"} for y in yrs}, "basis": "fictional: no interest"}, "cash": {"reported": []},
         "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "Usable cash", "fr": "Trésorerie utilisable"}, "uses": {"en": "any purpose", "fr": "tout usage"}, "opening": {"value": "3000", "date": "2026-06-30"}}],
         "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}], "case_digest": None}
    base = {"opening_usable_cash": "3000", "operating_cash": {"2027": "500", "2028": "500"}, "capex": {"2027": "0", "2028": "0"}, "interest_override": {"2027": "0", "2028": "0"}}
    sp = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": "ZZCW", "currency": "USD", "unit": "USD millions", "case": {"entity": "ZZCW", "version": 1, "digest": w.digest(c)},
          "from": "2027", "through": "2028", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base,
          "origins": [{"path": k, "origin": "ASSUMPTION", "note": LABEL} for k in base], "label": LABEL, "version": 1, "status": "DRAFT", "domain": {"axes": [], "max_evaluations": 10}, "alternatives": [], "unknowns": []}
    sp["spec_digest"] = T.spec_digest(sp); T.validate(sp, c)
    st = TV.store_for(d); st.save_case(c); st.save(sp, thesis_id="ZZCW-T1", note=LABEL)
    return root, d
