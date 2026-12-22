"""R03-44 (worker ym, group G4): synthetic stand-ins for the review / brief / owner-packet / correction / package-research tests
that copied or read the real desk (pytest-free; unittest and pytest). Everything is FICTIONAL and written inside the caller's
temporary folder; no path reaches the real desk, research store or source archive.

review_desk(tmp)       a practice workspace (v9.delta.practice: fictional ZZNR / ZZCP) carrying what the review tests read on the
                       real desk: three theses that play the real review theses, a review overlay, ledger facts, a legacy review
                       batch, a notebook, a change card, a catalog entry with a source-settled reporting currency, and a replay
                       file. Stand-ins (real record → fictional):
                         CNQ-T2       → ZZNR-T7      (interpretation questions U-capex / U-ocbase, U-refi without values)
                         CIFR-T1-put  → ZZCP-T7-put  (project release gated by condition ZZ-COND-ALLOC with prerequisite P-alloc
                                                      UNKNOWN; source research U-release; next-source question U-sofr)
                         NBIS-T1      → ZZNR-T8      (a thesis with a stress domain: result and counterexample claims)
                         IVN          → ZZIV         (catalog company whose reporting currency is settled by a quoted passage)
correction_desk(tmp)   a practice workspace with ZZCP-T9-replay v1 (case citing a later fictional filing for two facility facts) and
                       v2 (a later information cutoff), the two fictional filings and their EDGAR-style filing index pages archived
                       under v10/sources, and a prepared CITATION_ONLY correction in v10/corrections (stand-in for AEM-T1-replay and
                       the real prepared AEM correction). The workspace carries NO isolation marker (like the real desk).

Hand arithmetic (CAD millions, periods 2027 / 2028) for ZZNR-T7 v2 (one unrestricted account, opening 120; operating cash 100 / 400;
capex 0 / 180; note payments 150 / 150; no interest; condition: usable cash >= 0 in every period):
    2027 = 120 + 100 − 0 − 150 = 70 ;  2028 = 70 + 400 − 180 − 150 = 140  → HOLDS, tightest 70.
U-capex readings set (capex 2027, capex 2028):
    r0 (0, 180)   → 70, 140   HOLDS, minimum 70
    r1 (50, 230)  → 20, 40    HOLDS, minimum 20
    r2 (100, 280) → −30, −60  FAILS, minimum −60, first gap 2027
U-ocbase readings set operating cash 2027: r0 100 → 70 / 140 ; r1 60 → 30 / 100 (both HOLD: no flip).
v1 of ZZNR-T7 is the same thesis on an earlier case (as of 2026-09-30, opening balance dated 2026-09-30 instead of 2026-12-31): the
period intervals differ (a changed HORIZON, as between the real CNQ-T2 v2 and v4), so the version comparison is HORIZON_OR_CONDITION
(not comparable numerically)."""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib

from v9.delta import desk as K, practice as PR, research as R, thesis as T, thesis_fixtures as FX, thesis_view as TV, workspace as w

try:
    import xn_synthetic_fixtures as X
except ImportError:                                                     # imported as tests.ym_fx_g4 with only the repo root on sys.path
    from tests import xn_synthetic_fixtures as X

REVIEW_TID = "ZZNR-T7"
GATED_TID = "ZZCP-T7-put"
RESULT_TID = "ZZNR-T8"
RESOLVED = "ZZIV"
COND = "ZZ-COND-ALLOC"
CAPEX_NOTE = "fictional FY2026 capital plan carried forward; not restated in the Q3 documents (fictional)"
RESEARCH_NOTE = {"en": "P-alloc stays UNKNOWN until a fictional allocation notice is archived; no draft satisfies it.",
                 "fr": "P-alloc reste INCONNUE tant qu’aucun avis d’affectation fictif n’est archivé ; aucune ébauche ne la satisfait."}
Q3_URL = PR.DOCS["zznr_q3.htm"][0]
FACT_CAPEX = "fact:ZZNR:capex.plan.2027.fictional"
FACT_RELEASE = "fact:ZZCP:project.release.2027.fictional"
FACT_OTHER = "fact:ZZNR:cash.2026-09-30.fictional"
CURRENCY_QUOTE = "All amounts in these fictional statements are expressed in U.S. dollars unless otherwise stated."
REPLAY = {"old_margin_v2": "100", "new_margin_v4": "120", "v2_information_on_v4_basis": "70", "new_information_total": "50", "rebasing_total": "-30"}


def _unknown(uid, question, pairs, labels, *, source=True):
    u = {"id": uid, "question": question, "affects": "usable cash 2027–2028", "resolves_when": "the fictional filing is archived",
         "candidates": [{"label": lb, "changes": [{"op": "set", "paths": [p], "value": v} for p, v in pv]} for pv, lb in zip(pairs, labels)]}
    if source:
        u["source_to_seek"] = "a fictional filing"
    return u


def review_thesis(threshold: str = "0"):
    """(case, spec) of ZZNR-T7 (see the module docstring for the arithmetic)."""
    c, s = X.plain_thesis("ZZNR")
    s["threshold"] = threshold
    s["unknowns"] = [
        _unknown("U-capex", "Which capital measure stands for 2027–2028 capital spending?",
                 [[("capex.2027", "0"), ("capex.2028", "180")], [("capex.2027", "50"), ("capex.2028", "230")], [("capex.2027", "100"), ("capex.2028", "280")]],
                 ["operating capital only (fictional)", "operating + acquisition capital (fictional)", "gross spending annualized (fictional)"]),
        _unknown("U-ocbase", "Which operating-cash base applies to 2027?", [[("operating_cash.2027", "100")], [("operating_cash.2027", "60")]],
                 ["full-year base (fictional)", "nine-month base (fictional)"]),
        {"id": "U-refi", "question": "Will the fictional note be refinanced?", "affects": "usable cash 2028", "source_to_seek": "a fictional refinancing notice",
         "resolves_when": "a refinancing notice is archived", "candidates": []}]
    for o in s["origins"]:
        if o["path"] == "capex":
            o["note"] = CAPEX_NOTE
    s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return c, s


def gated_thesis():
    """(case, spec) of ZZCP-T7-put: xn's gated restricted case with a put (USD), the condition renamed ZZ-COND-ALLOC with prerequisite
    P-alloc observed UNKNOWN, and two open questions: U-release (project release 2027: 0 or 180; source research) and U-sofr (no
    recorded values: the next source to seek)."""
    c, s = X.gated_case(put=True)
    c["entity"] = s["entity"] = s["case"]["entity"] = "ZZCP"
    rc = c["release_conditions"][0]; rc["id"] = COND; rc["prerequisites"][0]["id"] = "P-alloc"
    rc["prerequisites"][0]["text"] = {"en": "fictional allocation notice", "fr": "avis d’affectation fictif"}
    s["unknowns"] = [_unknown("U-release", "What project release is eligible in 2027?", [[("project_release.2027", "0")], [("project_release.2027", "180")]], ["release 0", "release 180"]),
                     {"id": "U-sofr", "question": "Which fictional reference rate applies to the facility?", "affects": "interest 2027", "source_to_seek": "a fictional facility agreement",
                      "resolves_when": "the agreement is archived", "candidates": []}]
    s["case"]["digest"] = w.digest(c); s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s); T.validate(s, c)
    return c, s


def _catalog():
    cat = PR.catalog(); cat["etfs"]["ZZEF"]["listing_id"] = "XTSE:ZZEF:CAD"          # notebooks accept TSX/CAD lines (as xn package_desk)
    cat["issuer_keys"][RESOLVED] = f"fict:{RESOLVED}"
    cat["companies"][RESOLVED] = {"ticker": RESOLVED, "name": "Ivory Metals (fictional)", "issuer_key": f"fict:{RESOLVED}", "pool": "practice", "reporting_currency": "USD",
                                  "field_status": {"reporting_currency": "SOURCED"},
                                  "currency_evidence": {"quote": CURRENCY_QUOTE, "url": "https://fictional.invalid/zziv/fs.htm", "page": 7, "effective_date": "2026-11-05", "note": "fictional"}}
    return cat


def _ledger(root):
    """Fictional Source and three Fact records in the practice ledger (no FactReview)."""
    from v9.delta import fixtures as FL
    from v9.delta.store import DeltaStore
    st = DeltaStore(root / "research/ledger", create=False)
    src = dict(FL._source("src:zz-q3-fictional", "Fictional third quarter report", "Fictional capital plan 50; fictional project release 180; fictional cash 80."), issuer="ZZNR")
    st.put("Source", src, op_id="ym-g4:src")
    for fid, ent, metric, val, quote in ((FACT_CAPEX, "ZZNR", "capex", "50", "Fictional capital plan 50"), (FACT_RELEASE, "ZZCP", "project_release", "180", "fictional project release 180"),
                                         (FACT_OTHER, "ZZNR", "cash", "80", "fictional cash 80")):
        f = FL._fact(fid, metric, "FY2027", val, "CAD_million", "src:zz-q3-fictional", quote, status="PARSER_EXTRACTED"); f["entity"] = ent; f["currency"] = "CAD"
        st.put("Fact", f, op_id="ym-g4:fact:" + hashlib.sha256(fid.encode()).hexdigest()[:16])
    return st


def _batch(root):
    """A legacy owner-review batch with 10 items: 3 name current ledger facts, 7 do not (one is owner-pending). The RECOMMENDATIONS
    companion file must be ignored by the reconciliation."""
    q = root / "research/review_queue"; q.mkdir(parents=True, exist_ok=True)
    items = [{"fact_id": f, "owner_decision": None} for f in (FACT_CAPEX, FACT_RELEASE, FACT_OTHER)]
    items += [{"fact_id": f"fact:ZZNR:legacy.{i}.fictional-not-in-ledger", "owner_decision": "PENDING" if i == 0 else "NOTED"} for i in range(7)]
    (q / "BATCH_R0344_FICTIONAL.json").write_text(json.dumps({"label": PR.LABEL, "items": items}, indent=1))
    (q / "BATCH_R0344_FICTIONAL_RECOMMENDATIONS.json").write_text(json.dumps({"label": PR.LABEL, "items": [{"fact_id": "fact:ignored", "owner_decision": None}] * 3}))


def review_desk(tmp):
    """Build the review stand-in workspace (see the module docstring). Returns the Desk (root/desk); the ledger is root/research/ledger.
    The workspace carries the practice isolation marker."""
    from v9.delta import changes as C, notebook as N, notebook_view as NV, stress as S
    d = X.practice_desk(tmp); root = d.root.parent; st = TV.store_for(d)
    cat = _catalog(); (d.root / "canada/CATALOG_v2.json").write_text(json.dumps(cat, ensure_ascii=False)); (d.root / "canada/CURRENT.txt").write_text("CATALOG_v2.json\n")
    c1, s1 = review_thesis("0"); c1["as_of"] = "2026-09-30"; c1["accounts"][0]["opening"]["date"] = "2026-09-30"; s1["case"]["digest"] = w.digest(c1); s1.pop("spec_digest"); s1["spec_digest"] = T.spec_digest(s1)
    st.save_case(c1); st.save(s1, thesis_id=REVIEW_TID, note="fictional v1 (earlier opening-balance date)")
    c2, s2 = review_thesis("0"); st.save_case(c2); st.save(s2, thesis_id=REVIEW_TID, note="fictional v2")
    card = C.ChangeStore(d.root / "changes").save(C.card(d.root, REVIEW_TID, 1, 2))
    S.StressStore(d.root / "theses/stress").save(S.request(st.get(REVIEW_TID)["spec"], c2, x="oc_2027", y="capex_2027", levers=X.stress_levers(False), thesis_id=REVIEW_TID), note="fictional")
    cg, sg = gated_thesis(); st.save_case(cg); st.save(sg, thesis_id=GATED_TID, note="fictional gated stand-in")
    cr, sr = X.stress_thesis("ZZNR", gated=False); st.save_case(cr); st.save(sr, thesis_id=RESULT_TID, note="fictional result stand-in")
    nb = {"schema": N.SCHEMA, "funds": [{"ticker": "ZZEF"}]}; nb["bindings"] = NV.bindings(d, nb, cat); nbr = N.NotebookStore(d.root / "notebooks").save(nb, cat)
    _ledger(root); _batch(root)
    q3 = PR.DOCS["zznr_q3.htm"]
    overlay = {"items": {
        f"{REVIEW_TID}:U-capex": {"group": "INTERPRETATION", "metric": "capital spending (fictional)", "facts": [FACT_CAPEX],
                                  "passages": [{"fact_id": FACT_CAPEX, "url": q3[0], "quote": "Capital commitments 25", "available_at": q3[1], "lang": "en"}],
                                  "scope": {"en": "2027–2028 capital spending (fictional)", "fr": "investissements 2027–2028 (fictifs)"}},
        f"{REVIEW_TID}:U-ocbase": {"group": "INTERPRETATION", "facts": [FACT_OTHER]},
        f"{GATED_TID}:U-release": {"group": "SOURCE_RESEARCH", "facts": [FACT_RELEASE], "research_note": RESEARCH_NOTE}}}
    (d.root / "review").mkdir(exist_ok=True); (d.root / "review/overlay.json").write_text(json.dumps(overlay, ensure_ascii=False, indent=1))
    rp = d.root / "theses/replays"; rp.mkdir(parents=True, exist_ok=True)
    (rp / f"{REVIEW_TID}.json").write_text(json.dumps({"label": PR.LABEL, "specs": [], "values": REPLAY, "comparison": {"why_not": "fictional: the two versions use different conditions"},
                                                        "attribution": {"steps": [{"step": "rebasing (fictional)", "contribution": {"margin": "-30"}}, {"step": "new information (fictional)", "contribution": {"margin": "50"}}], "order": ["rebasing", "new information"], "total": "20"},
                                                        "limits": ["fictional replay: sequential substitution, not verified attribution"], "unchanged_assumptions": ["capex"]}, indent=1))
    d = K.Desk(d.root)
    d.ym = {"card_id": card["card_id"], "notebook_id": nbr["notebook_id"] if isinstance(nbr, dict) and "notebook_id" in nbr else "NB-1"}
    return d


def review_patch():
    """review_view.THESES lists the real review theses by id; add the fictional ones (unittest.mock; product unchanged)."""
    return X.review_patch(REVIEW_TID, GATED_TID)


# ---------------------------------------------------------------- correction stand-in (AEM-T1-replay → ZZCP-T9-replay)
CORR_TID = "ZZCP-T9-replay"
HIST_TID = "ZZCP-T9-hist"
CUT = "2026-07-29T21:00:19Z"
LATE_AT = "2026-10-28T21:00:10Z"
EDGAR = "https://fictional.invalid/Archives/edgar/data/990001"
ACC_Q2, ACC_Q3 = "000099000126000017", "000099000126000031"
Q2_URL, Q3C_URL = f"{EDGAR}/{ACC_Q2}/zzcp-q2.htm", f"{EDGAR}/{ACC_Q3}/zzcp-q3.htm"
OLD_QUOTES = ("Fictional project spending for 2026 remains 200 million.", "Fictional facility availability remains 50 million.")
NEW_QUOTES = ("Fictional project spending is now expected to be between 200,000 and 200,000 thousand.", "Fictional facility availability is 50,000 thousand.")


def _idx(acc):
    return f"{EDGAR}/{acc}/{acc[:10]}-{acc[10:12]}-{acc[12:]}-index.htm"


def _corr_cases():
    """(old case v1, proposed case, later case v2). Two facility facts; v1 cites the later Q3 filing (available 2026-10-28) although its
    information cutoff is 2026-07-29; the proposal cites the Q2 filing available at the cutoff, same money in thousands."""
    c = FX.fixture_case(); c["entity"] = "ZZCP"; c["information_cutoff"] = CUT; c["label"] = PR.LABEL + " (R03-44 correction stand-in)"
    c["facility"] = {"facts": [{"url": Q3C_URL, "available_at": LATE_AT, "quote": OLD_QUOTES[0], "value": "200", "unit": "USD_million", "fact_id": "f:zz-spend"},
                               {"url": Q3C_URL, "available_at": LATE_AT, "quote": OLD_QUOTES[1], "value": "50", "unit": "USD_million", "fact_id": "f:zz-avail"}]}
    n = copy.deepcopy(c); n["version"] = "1c"
    n["facility"]["facts"][0] = {"url": Q2_URL, "available_at": CUT, "quote": NEW_QUOTES[0], "value": "200000", "unit": "USD_thousand", "fact_id": "f:zz-spend-q2"}
    n["facility"]["facts"][1] = {"url": Q2_URL, "available_at": CUT, "quote": NEW_QUOTES[1], "value": "50000", "unit": "USD_thousand", "fact_id": "f:zz-avail-q2"}
    later = copy.deepcopy(c); later["version"] = 2; later["information_cutoff"] = "2026-10-30T21:00:00Z"
    return c, n, later


def _spec(case):
    s = FX.fixture_spec(case); s["entity"] = s["case"]["entity"] = "ZZCP"; s["case"]["digest"] = w.digest(case); s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s)
    T.validate(s, case)
    return s


def _html(title, *paras):
    return ("<!doctype html><html lang=en><meta charset=utf-8><title>" + title + "</title><p>FICTIONAL ARCHIVED DOCUMENT. " + title + "</p>" +
            "".join(f"<p>{p}</p>" for p in paras) + "<p>Not an issuer document.</p></html>")


def _index(acc, accepted_eastern):
    return _html(f"Filing index {acc} (fictional)", '<div class="infoHead">Accepted</div><div class="info">' + accepted_eastern + "</div>")


def _legacy_case(st, case) -> str:
    """Store a case the way a record made BEFORE the R03-10 cutoff guard is stored (content-addressed, same bytes as save_case
    writes). The real AEM-T1-replay case is such a legacy record: save_case now refuses a NEW case citing after its cutoff
    (CASE_CITES_AFTER_CUTOFF), so the stand-in is written as the old record would have been."""
    dg = w.digest(case); d = st.root / "cases"; d.mkdir(parents=True, exist_ok=True)
    (d / f"{dg}.json").write_text(json.dumps(case, ensure_ascii=False, sort_keys=True))
    return dg


def correction_desk(tmp):
    """See the module docstring. Returns the Desk; the workspace root holds v10/sources/zz_corrections and v10/corrections."""
    d = X.practice_desk(tmp); root = d.root.parent; st = TV.store_for(d)
    (d.root / R.ISOLATION_MARKER).unlink()                                        # like the real desk: not an isolated workspace
    c, n, later = _corr_cases()
    _legacy_case(st, c); st.save(_spec(c), thesis_id=CORR_TID, note="fictional replay v1")
    _legacy_case(st, later); st.save(_spec(later), thesis_id=CORR_TID, note="fictional v2 (later cutoff)")
    src = root / "v10/sources/zz_corrections"; src.mkdir(parents=True)
    docs = {"zzcp-q2.htm": (Q2_URL, _html("Compute Partners second quarter report (fictional)", *NEW_QUOTES), CUT),
            "zzcp-q3.htm": (Q3C_URL, _html("Compute Partners third quarter report (fictional)", *OLD_QUOTES), LATE_AT),
            "q2-index.htm": (_idx(ACC_Q2), _index(ACC_Q2, "2026-07-29 17:00:19"), CUT),                # EDT = UTC−4
            "q3-index.htm": (_idx(ACC_Q3), _index(ACC_Q3, "2026-10-28 17:00:10"), LATE_AT)}
    man = []
    for name, (url, html, av) in docs.items():
        (src / name).write_text(html, encoding="utf-8")
        man.append({"name": name, "url": url, "status": "RETRIEVED", "sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(), "retrieved_at": "2026-11-20T01:00:00Z", "final_url": url, "content_type": "text/html"})
    (src / "FETCH.json").write_text(json.dumps({"documents": man}, indent=1))
    cd = root / "v10/corrections"; cd.mkdir(parents=True)
    notes = {f"facility.facts[{i}]": {"en": "same amount stated in thousands in the earlier fictional filing", "fr": "même montant exprimé en milliers dans le dépôt fictif antérieur"} for i in range(2)}
    (cd / "ZZCP-T9-replay_fictional.json").write_text(json.dumps({"schema": "yuclaw.correction-prepared/1", "thesis_id": CORR_TID, "thesis_version": 1, "new_case": n,
                                                                  "reason": "FICTIONAL: the v1 case cites a filing published after its cutoff; the earlier filing states the same amounts", "notes": notes}, ensure_ascii=False, indent=1))
    return K.Desk(d.root)
