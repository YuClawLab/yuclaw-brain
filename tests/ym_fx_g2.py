"""R03-44 worker ym (fork G2): synthetic stand-ins for tests that copied the real desk (pytest-free; unittest and pytest).

authoring_desk(tmp) a practice workspace (v9.delta.practice: fictional ZZNR/ZZCP, isolated) plus three fictional companies whose
                    records reproduce what the authoring / board / priority / comparison / period-identity / hindsight tests used to
                    take from the real desk. Everything is fictional and written inside `tmp`; no path reaches the real desk,
                    research or source archive. Hand arithmetic: run/v10/evidence_r0344_*/ym/expected/G2_EXPECTED.md.

  ZZQN  (stand-in for CNQ; CAD millions; keys Y1/Y2): three cases — A "Q2" (cutoff 2026-08-06, opening date 2026-06-30),
        B "Q3" (cutoff 2026-11-06, opening date 2026-09-30) and C "Q3-r1" (B + an undrawn revolving facility of 5000 recorded
        as a long obligation: not cash). ZZQN-T1 v1-v2 on A; ZZQN-T2 v1-v2 on A, v3 on B, v4 on C. T2 v3/v4: opening 1000,
        operating cash 6000/6000, capex 3000/3000, the 3000 ltd payment of Y2 checked at a stated date (2027-12, linear
        fraction 0.25), open questions U-capex (3000/4000/4800), U-ocbase (6000/6600), U-fx and U-refi (no recorded reading).
  ZZAG  (stand-in for AEM; USD millions; keys Y1/Y2): ZZAG-T1 v1-v3 on case "Q3", v4 on "Q3-r1" (a source correction of
        capex Y2 600 -> 650); ZZAG-T1-replay v1 on a hindsight case "Q2-replay" that cites a document published after its own
        cutoff (stored as a legacy record: the store refuses to write such a case today), v2 the same replay re-based to the
        Q3 horizon (case version label unchanged: not a correction). Inbox: the customer workbook (template of replay v2) and
        a template-1 workbook of ZZAG-T1 v3 (which the v4 correction updates).
  ZZCF  (stand-in for CIFR; USD millions): ZZCF-T1-put / ZZCF-T1-hold on xn's gated case with a convertible put on 2028-11-01.

review_patch / packet_patch: unittest.mock patches pointing the review workspace and the owner packet (whose product defaults
name the real review theses) at the fictional ZZQN-T2."""
from __future__ import annotations

import copy
import json
import pathlib

from v9.delta import desk as K, practice as PR, thesis as T, thesis_view as TV, workspace as w

try:
    import xn_synthetic_fixtures as XS
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import xn_synthetic_fixtures as XS

LABEL = "FICTIONAL R03-44 ym G2 fixture: no real company"
CUT_A, CUT_B = "2026-08-06T21:00:00Z", "2026-11-06T21:00:00Z"
URL_Q2, URL_Q3 = "https://fictional.invalid/zzqn/q2.htm", "https://fictional.invalid/zzqn/q3.htm"
AG_Q2, AG_Q3 = "https://fictional.invalid/zzag/q2.htm", "https://fictional.invalid/zzag/q3.htm"
AG_CUT_Q2, AG_LATE = "2026-07-29T21:00:19Z", "2026-10-28T21:00:10Z"
QN, AG, CF = "ZZQN", "ZZAG", "ZZCF"
QN_T2, AG_T1, AG_RP = "ZZQN-T2", "ZZAG-T1", "ZZAG-T1-replay"
CUSTOMER_WB = "ZZAG_thesis_inputs_FICTIONAL_customer.xlsx"
COMPANIES = {QN: "Quartz Northern Resources (fictional)", AG: "Aster Gold (fictional)", CF: "Cobalt Fields Compute (fictional)"}


def _lbl(en, fr=None):
    return {"en": en, "fr": fr or en}


def _case(entity, ccy, *, version, cutoff, opening_date, opening, schedule, sources, long_obligations=(), revision=None):
    keys = ["Y1", "Y2"]
    c = {"schema": w.CASE_SCHEMA, "entity": entity, "label": LABEL, "as_of": cutoff[:10], "information_cutoff": cutoff, "unit": f"{ccy} millions; million shares", "version": version,
         "currency": {"reporting": ccy}, "periods": [{"key": k, "from": k, "label": _lbl(f"Year {k[1:]}", f"Année {k[1:]}")} for k in keys], "window_years": keys, "window_choices": keys,
         "shares": {"observations": [], "baseline": {"value": "100", "what": "fictional"}},
         "obligations": [{"key": "ltd" if entity == QN else "notes", "kind": "scheduled", "label": _lbl("Fictional long-term debt payments", "Paiements fictifs de dette à long terme"),
                          "opening_principal": str(sum(int(v) for v in schedule.values())), "schedule": dict(schedule), "basis": "fictional", "evidence": []}],
         "interest": {"by_period": {k: {"reference": "0"} for k in keys}, "basis": "fictional: no interest"}, "cash": {"reported": []},
         "accounts": [{"key": "operations", "kind": "unrestricted", "label": _lbl("Usable cash", "Trésorerie utilisable"), "uses": _lbl("any purpose", "tout usage"), "opening": {"value": opening, "date": opening_date}}],
         "long_obligations": [copy.deepcopy(x) for x in long_obligations], "limitations": [_lbl(LABEL)],
         "sources": [{"url": u, "title": f"fictional report {i + 1}", "available_at": a} for i, (u, a) in enumerate(sources)]}
    if revision:
        c["revision"] = revision
    return c


def _spec(entity, ccy, case, *, opening, oc, capex, unknowns=(), checkpoints=None, label=LABEL):
    keys = ["Y1", "Y2"]
    base = {"opening_usable_cash": opening, "operating_cash": dict(zip(keys, oc)), "capex": dict(zip(keys, capex)), "distributions": {k: "0" for k in keys}, "interest_override": {k: "0" for k in keys}}
    s = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": entity, "currency": ccy, "unit": f"{ccy} millions", "case": {"entity": entity, "version": case["version"], "digest": w.digest(case)},
         "from": "Y1", "through": "Y2", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base,
         "origins": [{"path": p, "origin": "ASSUMPTION", "note": label} for p in base], "label": label, "version": 1, "status": "DRAFT",
         "domain": {"axes": [], "max_evaluations": 50}, "alternatives": [], "unknowns": [copy.deepcopy(u) for u in unknowns]}
    if checkpoints:
        s["checkpoints"] = copy.deepcopy(checkpoints)
    s["spec_digest"] = T.spec_digest(s)
    return s


def _u(uid, question, paths, values, labels, source="a fictional filing"):
    return {"id": uid, "question": _lbl(question), "affects": "usable cash Y1-Y2", "source_to_seek": _lbl(source), "resolves_when": "the fictional filing is archived",
            "candidates": [{"label": _lbl(lb), "changes": [{"op": "set", "paths": list(paths), "value": v}]} for v, lb in zip(values, labels)]}


QN_UNKNOWNS = [
    _u("U-capex", "Which capital measure stands for Y1-Y2 capital spending? (fictional)", ["capex.Y1", "capex.Y2"], ["3000", "4000", "4800"],
       ["operating capital only (fictional)", "operating + acquisition capital (fictional)", "nine-month spending annualized (fictional)"]),
    _u("U-ocbase", "Which operating-cash base applies to Y1-Y2? (fictional)", ["operating_cash.Y1", "operating_cash.Y2"], ["6000", "6600"],
       ["reported full-year base held flat (fictional)", "nine-month base annualized (fictional)"]),
    {"id": "U-fx", "question": _lbl("Which CAD/USD rate applies to the USD notes? (fictional)"), "affects": "none recorded", "source_to_seek": _lbl("a fictional FX disclosure"), "resolves_when": "the disclosure is archived", "candidates": []},
    {"id": "U-refi", "question": _lbl("Is the Y2 payment refinanced? (fictional)"), "affects": "none recorded", "source_to_seek": _lbl("a fictional refinancing notice"), "resolves_when": "the notice is archived", "candidates": []}]
QN_CHECKPOINT = [{"id": "Y2@2027-12", "period": "Y2", "date": "2027-12", "label": _lbl("end of December 2027 (fictional ltd payment)", "fin décembre 2027 (paiement fictif ltd)"),
                  "dated_payments": [{"amount": "3000", "label": "ltd", "source": "case obligation ltd"}],
                  "undated_principal": {"amount": "0", "label": "other principal in this period, dates not stated — tested before and after"},
                  "profiles": [{"name": "linear (0.25 of the period elapsed)", "fractions": {"oc": "0.25", "cx": "0.25", "it": "0.25", "dist": "0.25"}},
                               {"name": "operating cash back-loaded (half its linear share)", "fractions": {"oc": "0.125", "cx": "0.25", "it": "0.25", "dist": "0.25"}}]}]
REVOLVER = {"key": "revolver", "kind": "credit_facility", "label": _lbl("Undrawn revolving facility (fictional; capacity, not cash)", "Facilité renouvelable non utilisée (fictive ; capacité, pas trésorerie)"),
            "facts": [{"name": "undrawn", "value": "5000", "unit": "CAD_million", "note": "fictional credit capacity"}]}


def qn_cases():
    a = _case(QN, "CAD", version="Q2", cutoff=CUT_A, opening_date="2026-06-30", opening="900", schedule={"Y1": "0", "Y2": "3000"}, sources=[(URL_Q2, CUT_A)])
    b = _case(QN, "CAD", version="Q3", cutoff=CUT_B, opening_date="2026-09-30", opening="1000", schedule={"Y1": "0", "Y2": "3000"}, sources=[(URL_Q2, CUT_A), (URL_Q3, CUT_B)])
    c = _case(QN, "CAD", version="Q3-r1", cutoff=CUT_B, opening_date="2026-09-30", opening="1000", schedule={"Y1": "0", "Y2": "3000"}, sources=[(URL_Q2, CUT_A), (URL_Q3, CUT_B)],
              long_obligations=[REVOLVER], revision={"kind": "CORRECTION", "corrects_version": "Q3", "en": "FICTIONAL credit-capacity correction (no cash input moves)", "fr": "correction FICTIVE de la capacité de crédit"})
    return a, b, c


def ag_cases():
    sched = {"Y1": "0", "Y2": "200"}
    q3 = _case(AG, "USD", version="Q3", cutoff="2026-10-29T21:00:00Z", opening_date="2026-09-30", opening="500", schedule=sched, sources=[(AG_Q3, "2026-10-29T21:00:00Z")])
    q3r = _case(AG, "USD", version="Q3-r1", cutoff="2026-10-29T21:00:00Z", opening_date="2026-09-30", opening="500", schedule=sched, sources=[(AG_Q3, "2026-10-29T21:00:00Z")],
                revision={"kind": "SOURCE_CORRECTION", "corrects_version": "Q3", "en": "FICTIONAL capex correction", "fr": "correction FICTIVE des investissements"})
    hind = _case(AG, "USD", version="Q2-replay", cutoff=AG_CUT_Q2, opening_date="2026-06-30", opening="450", schedule=sched, sources=[(AG_Q2, AG_CUT_Q2), (AG_Q3, AG_LATE)])
    rebased = _case(AG, "USD", version="Q2-replay", cutoff=AG_CUT_Q2, opening_date="2026-09-30", opening="450", schedule=sched, sources=[(AG_Q2, AG_CUT_Q2)])
    return q3, q3r, hind, rebased


def _store_legacy_case(st, case) -> str:
    """Write a case the way an earlier build stored it, bypassing today's write-time chronology refusal (CASE_CITES_AFTER_CUTOFF):
    the stand-in for a historical record that the audit reports but never repairs."""
    dg = w.digest(case); p = st.root / "cases" / f"{dg}.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(case, ensure_ascii=False, sort_keys=True))
    return dg


def cf_cases():
    c, put = XS.gated_case(put=True)
    c["entity"] = CF
    conv = next(o for o in c["obligations"] if o["key"] == "conv")
    conv["maturity"] = "2030-12-31"                                       # like the real note, it matures after the horizon: only the put falls inside it
    c["periods"] = c["periods"] + [{"key": "2029-2031", "from": "2029", "to": "2031"}]   # a later multi-year period (outside the window) holds the maturity
    put["entity"] = put["case"]["entity"] = CF; put["case"]["digest"] = w.digest(c)
    hold = copy.deepcopy(put); hold["base"].pop("issues", None); hold["origins"] = [o for o in hold["origins"] if o["path"] != "issues"]
    for s in (put, hold):
        s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return c, put, hold


def authoring_desk(tmp, *, workbooks: bool = True):
    """The Desk described in the module docstring (built fresh under `tmp`)."""
    d = XS.practice_desk(tmp); root = d.root
    meta = json.loads((root / "DESK.json").read_text())
    for t, n in COMPANIES.items():
        meta["companies"][t] = {"name": n, "pool": "practice", "files_dir": f"c/{t}", "coverage": {"state": "IDENTITY_ONLY", "detail": {"en": LABEL, "fr": LABEL}}, "freshness": {"label": {"en": "practice", "fr": "exercice"}}, "latest_filing": None}
        meta["pools"]["practice"].append(t); (root / "c" / t).mkdir(parents=True, exist_ok=True)
    (root / "DESK.json").write_text(json.dumps(meta, ensure_ascii=False))
    d = K.Desk(root); st = TV.store_for(d)
    a, b, c = qn_cases()
    for x in (a, b, c):
        st.save_case(x)
    sv = lambda s, tid: st.save(s, thesis_id=tid, note=LABEL)
    sv(_spec(QN, "CAD", a, opening="900", oc=("5000", "5000"), capex=("3000", "3000")), "ZZQN-T1")
    sv(_spec(QN, "CAD", a, opening="900", oc=("5200", "5200"), capex=("3000", "3000")), "ZZQN-T1")
    sv(_spec(QN, "CAD", a, opening="900", oc=("6000", "6000"), capex=("3000", "3000")), QN_T2)
    sv(_spec(QN, "CAD", a, opening="900", oc=("6000", "6000"), capex=("3000", "3000"), unknowns=QN_UNKNOWNS[:2]), QN_T2)
    sv(_spec(QN, "CAD", b, opening="1000", oc=("6000", "6000"), capex=("3000", "3000"), unknowns=QN_UNKNOWNS, checkpoints=QN_CHECKPOINT), QN_T2)
    sv(_spec(QN, "CAD", c, opening="1000", oc=("6000", "6000"), capex=("3000", "3000"), unknowns=QN_UNKNOWNS, checkpoints=QN_CHECKPOINT), QN_T2)
    q3, q3r, hind, rebased = ag_cases()
    st.save_case(q3); st.save_case(q3r); st.save_case(rebased); _store_legacy_case(st, hind)
    for oc in ("880", "890", "900"):
        sv(_spec(AG, "USD", q3, opening="500", oc=(oc, oc), capex=("600", "600")), AG_T1)
    sv(_spec(AG, "USD", q3r, opening="500", oc=("900", "900"), capex=("600", "650")), AG_T1)
    sv(_spec(AG, "USD", hind, opening="450", oc=("900", "900"), capex=("600", "600")), AG_RP)
    sv(_spec(AG, "USD", rebased, opening="450", oc=("900", "900"), capex=("600", "600")), AG_RP)
    cc, put, hold = cf_cases(); st.save_case(cc); sv(put, "ZZCF-T1-put"); sv(hold, "ZZCF-T1-hold")
    if workbooks:
        from v9.delta import workbook_view as WV
        inbox = root / "workbooks/inbox"; inbox.mkdir(parents=True, exist_ok=True)
        data, _ct, _fn = WV.template_file(d, "en", AG, {"tid": [AG_RP], "v": ["2"]}); (inbox / CUSTOMER_WB).write_bytes(data)
        data, _ct, _fn = WV.template_file(d, "en", AG, {"tid": [AG_T1], "v": ["3"]}); (inbox / "ZZAG_T1_v3_inputs_FICTIONAL.xlsx").write_bytes(data)
    return d


def overlay(d):
    """A review overlay for ZZQN-T2:U-capex: an INTERPRETATION matter (which capital measure applies; the workspace offers the
    draft comparison for interpretation matters) with one dated fictional forecast passage (2026-08-06), the stand-in for the
    real dated forecast passage the comparison page shows."""
    p = d.root / "review" / "overlay.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"items": {f"{QN_T2}:U-capex": {"group": "INTERPRETATION", "passages": [{"measure": "fictional forecast", "available_at": "2026-08-06T21:00:00Z", "quote": "FICTIONAL: capital spending of 3,000 is expected in each year", "url": None}]}}}, ensure_ascii=False))


def review_patch(*tids):
    return XS.review_patch(*(tids or (QN_T2,)))


def packet_patch():
    """The owner packet's product default names the real CNQ-T2; point it at the fictional ZZQN-T2 for the page and the JSON export."""
    from unittest import mock
    from v9.delta import owner_review_packet as P
    return mock.patch.object(P.build, "__defaults__", (QN, QN_T2, None))


def undeclared_copy(data: bytes) -> bytes:
    """The same workbook as an earlier template wrote it: no period-identity declaration in its _template block (the shape of
    workbooks made before R03-8 P1; the existing legacy-workbook test in test_v10_period_identity builds the same variant)."""
    import io
    from openpyxl import load_workbook
    from v9.delta import xlupdate as X
    wb = load_workbook(io.BytesIO(data)); d = json.loads(wb["_template"]["A2"].value); d.pop("period_identity"); wb["_template"]["A2"] = X._canon(d)
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()
