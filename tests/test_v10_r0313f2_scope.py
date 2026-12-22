"""R03-13F2: a row total does not make a dash zero, and every reading the source supports passes the same date and currency checks.
Fictional tables through the real quantity_check path (orders/r03_13f2/EXPECTATIONS.md), then the downstream views on a fictional workspace (R03-44 ym: tests/ym_fx_g3.scope_root replaced the desk copy)."""
import copy
import json
import pathlib
import random
import shutil

import pytest

from v9.delta import evidence as E

CTX = lambda n, dt: f'<xbrli:context id="{n}"><xbrli:entity><xbrli:identifier scheme="t">ZZ</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:instant>{dt}</xbrli:instant></xbrli:period></xbrli:context>'
RES = ('<ix:header><ix:resources>' + CTX("sep", "2026-09-30") + CTX("jun", "2026-06-30") +
       '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit><xbrli:unit id="eur"><xbrli:measure>iso4217:EUR</xbrli:measure></xbrli:unit>'
       '<xbrli:unit id="shr"><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unit></ix:resources></ix:header>')
POINT = {"type": "POINT", "end": "2026-09-30"}
FY27 = {"type": "FY", "label": "CY2027", "start": "2027-01-01", "end": "2027-12-31"}
FY29 = {"type": "FY", "label": "CY2029", "start": "2029-01-01", "end": "2029-12-31"}
ACCEPTED = {"COMPATIBLE", "COMPATIBLE_UNDER_SIGN_CONVENTION", "COMPATIBLE_UNDER_TAGGED_SIGN", "DASH_ZERO_BY_PINNED_CONVENTION", "DASH_ZERO_BY_ROW_TOTAL", "TEXT_VALUE_PRESENT", "NOT_NUMERIC"}   # every state ever accepted, so the old rule is judged by the same yardstick


def tag(v, ctx="sep", unit="usd", zero=False, name="zz:Amount"):
    return f'<ix:nonFraction name="{name}" contextRef="{ctx}" unitRef="{unit}" decimals="-6" scale="6" format="{"ixt:fixed-zero" if zero else "ixt:num-dot-decimal"}">{v}</ix:nonFraction>'


def table(heads, vals, caption="(In millions of U.S. dollars)", prefix="", label="Amount"):
    h = "".join(f"<th>{x}</th>" for x in heads); v = "".join(f"<td>{x}</td>" for x in vals); ctl = "".join("<td>1</td>" for _ in heads)
    cap = f"<caption>{caption}</caption>" if caption else ""
    return prefix + f"<table>{cap}<tr><th>Item</th>{h}</tr><tr><td>Other amount</td>{ctl}</tr><tr><td>{label}</td>{v}</tr></table>"


def sched(rows, lead="<p>As of June 30, 2026, principal payments (in millions of U.S. dollars):</p>"):
    return RES + lead + "<table><tr><th>Year</th><th>Amount</th></tr>" + "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows) + "</table>"


def chk(value, unit, raw, period, quote="Amount", **cite):
    return E.quantity_check({"value": value, "unit": unit, "quote": quote} | cite, raw.encode(), period)


def accepted(r):
    return r["state"] in ACCEPTED and not r.get("unresolved")


# The order's ten probe cases, through the real checker
def test_positive_controls_stay_accepted():
    a = chk(40, "USD_million", table(["September 30, 2026"], [tag("40")], prefix=RES), POINT)
    assert accepted(a) and a["state"] == "COMPATIBLE"
    if "scope" in a:                                                      # a control: it must hold before and after the repair
        assert a["scope"] | {"period": "CHECKED", "currency": "MATCH", "period_conflicts": [], "currency_conflicts": []} == a["scope"]
    z = chk(0, "USD_million", table(["September 30, 2026"], [tag("—", zero=True)], prefix=RES), POINT)
    assert accepted(z) and z["state"] == "DASH_ZERO_BY_PINNED_CONVENTION" and z.get("interpretation", "ZERO_TAGGED_ON_CELL") == "ZERO_TAGGED_ON_CELL" and z.get("period_checked", True) is True


def test_p1_two_signed_unknowns_are_not_each_zero():
    r = chk(0, "USD_million", table(["2026", "2027", "2028", "2029", "Total"], ["100", "—", "—", "50", "150"], prefix="<p>Signed net adjustments. A dash means not separately disclosed.</p>"), FY27)
    assert not accepted(r)
    assert r["state"] == "DASH_SUM_BOUNDED_BY_ROW_TOTAL" and r["support"]["unknown_dashes"] == 2
    assert "cancel" in r["support"]["does_not_establish"] and r["support"]["max_rounding_error"] == "1500000"


def test_p2_p3_zero_does_not_bypass_currency():
    r = chk(0, "CAD_million", table(["2026", "2027", "2028", "Total"], ["300", "—", "200", "500"]), FY27)
    t = chk(0, "CAD_million", table(["September 30, 2026"], [tag("—", zero=True)], prefix=RES), POINT)
    assert not accepted(r) and not accepted(t)
    assert r["state"] == "DASH_SUM_BOUNDED_BY_ROW_TOTAL" and "CURRENCY_MISMATCH" in r["also"]
    assert t["state"] == "CURRENCY_MISMATCH" and t["interpretation_state"] == "DASH_ZERO_BY_PINNED_CONVENTION" and t["found_currency"] == "USD"


def test_p4_p6_same_kind_date_conflicts_are_caught_for_zero_and_for_numbers():
    for raw, v in ((table(["September 30, 2026"], [tag("—", ctx="jun", zero=True)], prefix=RES), 0), (table(["September 30, 2026"], [tag("40", ctx="jun")], prefix=RES), 40)):
        r = chk(v, "USD_million", raw, POINT)
        assert not accepted(r)
        c = r["scope"]["period_conflicts"][0]
        assert r["state"] == "PERIOD_CONFLICT" and r["unresolved"] and c["requested"]["end"] == "2026-09-30" and c["tagged"]["end"] == "2026-06-30" and c["cell"]["tag_context"] == "jun"


def test_p5_table_and_cell_tag_currencies_conflict_visibly():
    r = chk(40, "USD_million", table(["September 30, 2026"], [tag("40", unit="eur")], prefix=RES), POINT)
    assert not accepted(r)
    c = r["scope"]["currency_conflicts"][0]
    assert r["state"] == "CURRENCY_CONFLICT" and r["interpretation_state"] == "COMPATIBLE" and (c["table_currency"], c["tag_currency"], c["requested"]) == ("USD", "EUR", "USD") and c["table_statement"]


def test_p7_p8_a_sign_convention_cannot_change_the_currency():
    raw = table(["September 30, 2026"], ["(40)"])
    p7 = chk(40, "CAD_million", raw, POINT)
    conv = {"id": "Z", "statement": "Store payments as positive magnitudes", "source": "ZZ"}
    p8 = chk(40, "CAD_million", raw, POINT, sign_convention=conv)
    assert not accepted(p7) and not accepted(p8)
    assert p7["state"] == "SIGN_OPPOSITE" and p7["unresolved"] and "CURRENCY_MISMATCH" in p7["also"]
    assert p8["state"] == "CURRENCY_MISMATCH" and p8["interpretation_state"] == "COMPATIBLE_UNDER_SIGN_CONVENTION"
    ok = chk(40, "USD_million", raw, POINT, sign_convention=conv)
    assert accepted(ok) and ok["state"] == "COMPATIBLE_UNDER_SIGN_CONVENTION"


# Controls around a valid maturity schedule (the R03-13F distinction stays)
def test_maturity_schedule_as_of_tag_against_payment_year_is_neither_confirmation_nor_conflict():
    r = chk(40, "USD_million", sched([("2026", "10"), ("2027", tag("40", ctx="jun"))]), FY27, quote="2027 40")
    assert accepted(r) and r.get("scope", {}).get("period_conflicts", []) == [] and r.get("scope", {}).get("currency", "MATCH") == "MATCH"
    z = chk(0, "USD_million", sched([("2028", "10"), ("2029", tag("—", ctx="jun", zero=True))]), FY29, quote="2029")
    assert accepted(z) and z.get("interpretation", "ZERO_TAGGED_ON_CELL") == "ZERO_TAGGED_ON_CELL"
    s = chk(0, "CAD_million", sched([("2028", "10"), ("2029", tag("—", ctx="jun", zero=True))]), FY29, quote="2029")
    assert not accepted(s) and s["state"] == "CURRENCY_MISMATCH"


def test_a_tag_contradicting_its_own_column_is_caught_even_without_a_requested_date():
    r = chk(40, "USD_million", table(["September 30, 2026"], [tag("40", ctx="jun")], prefix=RES), None)
    assert not accepted(r) and r["state"] == "PERIOD_CONFLICT" and r["scope"]["period_conflicts"][0]["against"] == "VISIBLE_HEADER" and r["scope"]["period"] == "NOT_REQUESTED"


def test_missing_currency_stays_distinct_from_conflicting_currency():
    silent = table(["September 30, 2026"], [tag("40")], caption="(in millions)", prefix=RES.replace('<xbrli:unit id="eur"><xbrli:measure>iso4217:EUR</xbrli:measure></xbrli:unit>', ""))
    a = chk(40, "USD_million", silent, POINT)
    assert accepted(a) and a["cells"][0].get("currency_basis") == "CELL_TAG"
    n = chk(40, "USD_million", "<p>Amounts in millions.</p>" + table(["September 30, 2026"], ["40"], caption="(in millions)"), POINT)
    assert n["state"] == "COMPATIBLE_CURRENCY_NOT_STATED" and n.get("scope", {}).get("currency", "NOT_STATED") == "NOT_STATED" and not n.get("scope", {}).get("currency_conflicts")


def test_unit_and_concept_contradictions_are_listed():
    u = chk(40, "USD_million", table(["September 30, 2026"], [tag("40", unit="shr")], prefix=RES), POINT)
    assert not accepted(u) and u["state"] == "UNIT_CONFLICT"
    k = chk(40, "USD_million", table(["September 30, 2026"], [tag("40")], prefix=RES), POINT, concept="zz:Other")
    assert not accepted(k) and k["state"] == "CONCEPT_CONFLICT" and k["scope"]["identity_conflicts"][0]["tagged_concept"] == "zz:Amount"


def test_known_zero_unknown_dash_and_partially_checked_period():
    unknown = chk(0, "USD_million", table(["September 30, 2026", "December 31, 2025"], ["—", "—"]), POINT)
    assert unknown["state"] == "DASH_CELL_STORED_AS_ZERO" and unknown.get("interpretation", "DASH_UNKNOWN") == "DASH_UNKNOWN"
    stated = "<p>A dash indicates nil.</p>" + table(["September 30, 2026", "December 31, 2025"], ["—", "—"])
    assert accepted(chk(0, "USD_million", stated, POINT))
    nodate = chk(0, "USD_million", stated, None)
    num = chk(40, "USD_million", table(["Thereafter"], [tag("40", ctx="jun")], prefix=RES), None)
    assert not accepted(nodate) and not accepted(num)
    assert nodate["state"] == "DASH_ZERO_BY_PINNED_CONVENTION" and nodate["also"] == ["PERIOD_NOT_CHECKED"] and nodate["period_checked"] is False
    assert num["state"] == "COMPATIBLE" and num["also"] == ["PERIOD_NOT_CHECKED"] and E.quantity_gaps(num) == ["PERIOD_NOT_CHECKED"]


def test_one_tagged_zero_and_one_untagged_dash_in_a_footing_row():
    raw = RES + table(["2026", "2027", "2028", "2029", "Total"], ["100", "—", tag("—", ctx="jun", zero=True), "50", "150"])
    r = chk(0, "USD_million", raw, FY27)
    s = r["support"]
    assert not accepted(r) and r["state"] == "DASH_SUM_BOUNDED_BY_ROW_TOTAL" and (s["dashes_in_row"], s["dashes_tagged_zero"], s["unknown_dashes"]) == (2, 1, 1) and "not proved zero" in s["does_not_establish"]


def test_a_mixed_batch_keeps_each_items_meaning_and_refusals_in_any_order():
    items = [("ok", 40, "USD_million", table(["September 30, 2026"], [tag("40")], prefix=RES), POINT, {}),
             ("p5", 40, "USD_million", table(["September 30, 2026"], [tag("40", unit="eur")], prefix=RES), POINT, {}),
             ("p1", 0, "USD_million", table(["2026", "2027", "2028", "2029", "Total"], ["100", "—", "—", "50", "150"]), FY27, {}),
             ("zero", 0, "USD_million", table(["September 30, 2026"], [tag("—", zero=True)], prefix=RES), POINT, {}),
             ("p8", 40, "CAD_million", table(["September 30, 2026"], ["(40)"]), POINT, {"sign_convention": {"id": "Z", "statement": "s", "source": "ZZ"}}),
             ("p6", 40, "USD_million", table(["September 30, 2026"], [tag("40", ctx="jun")], prefix=RES), POINT, {})]
    def run(seq):
        E._doc_cache.clear()
        return {i: json.dumps(chk(v, u, raw, p, **kw), sort_keys=True, default=str) for i, v, u, raw, p, kw in seq}
    base = run(items)
    for seed in (1, 2, 3):
        sh = items[:]; random.Random(seed).shuffle(sh)
        assert run(sh) == base
    states = {k: json.loads(v)["state"] for k, v in base.items()}
    assert states == {"ok": "COMPATIBLE", "p5": "CURRENCY_CONFLICT", "p1": "DASH_SUM_BOUNDED_BY_ROW_TOTAL", "zero": "DASH_ZERO_BY_PINNED_CONVENTION", "p8": "CURRENCY_MISMATCH", "p6": "PERIOD_CONFLICT"}


def test_the_page_explains_zero_kind_conflicts_and_how_to_look_in_both_languages():
    from v9.delta import evidence_view as V
    cases = {"tag": chk(0, "USD_million", table(["September 30, 2026"], [tag("—", zero=True)], prefix=RES), POINT),
             "bound": chk(0, "USD_million", table(["2026", "2027", "2028", "Total"], ["300", "—", "200", "500"]), FY27),
             "unknown": chk(0, "USD_million", table(["September 30, 2026", "December 31, 2025"], ["—", "—"]), POINT),
             "cur": chk(40, "USD_million", table(["September 30, 2026"], [tag("40", unit="eur")], prefix=RES), POINT),
             "date": chk(40, "USD_million", table(["September 30, 2026"], [tag("40", ctx="jun")], prefix=RES), POINT)}
    en = {k: " ".join(V.qty_lines(q, "en")) for k, q in cases.items()}; fr = {k: " ".join(V.qty_lines(q, "fr")) for k, q in cases.items()}
    assert "explicitly tagged" in en["tag"] and "balisé explicitement" in fr["tag"]
    assert "Still unknown" in en["bound"] and "does not show that any one dash is zero" in en["bound"] and "Toujours inconnu" in fr["bound"]
    assert "nothing in the document says it means zero" in en["unknown"]
    assert "USD" in en["cur"] and "EUR" in en["cur"] and "Neither is chosen for you" in en["cur"] and "Aucune n’est choisie" in fr["cur"]
    assert "2026-09-30" in en["date"] and "2026-06-30" in en["date"] and "context jun" in en["date"] and "contexte jun" in fr["date"]
    assert all("table" in en[k] and "row" in en[k] for k in en) and all("tableau" in fr[k] for k in fr)
    import re
    for t_ in list(en.values()) + list(fr.values()):
        assert not re.search(r"\b[A-Z]{3,}_[A-Z_]{3,}\b", t_), t_
    for lang in ("en", "fr"):
        for g in ("PERIOD_CONFLICT", "CURRENCY_CONFLICT", "UNIT_CONFLICT", "CONCEPT_CONFLICT", "DASH_SUM_BOUNDED_BY_ROW_TOTAL", "PERIOD_NOT_CHECKED", "QUANTITY_UNRESOLVED"):
            assert V._gap(g, lang) != g


# Downstream, on a FICTIONAL workspace (R03-44 ym; tests/ym_fx_g3.scope_root, ZZCW-T1 stands in for CRWV-T1 and a fictional maturity
# schedule for the CRWV Q2 10-Q): the unchecked date and a contradiction survive completeness, the next question, the trace, the export,
# a saved and reopened draft version, and the package's source check.
try:
    import ym_fx_g3 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g3 as YF


def _iso(tmp_path):
    from v9.delta import srcindex as SI
    SI._cache.clear(); E._doc_cache.clear()
    return YF.scope_root(tmp_path)


def test_downstream_views_keep_the_unchecked_date_and_a_contradiction_through_save_reopen_and_package(tmp_path):
    from v9.delta import evidence_view as V, package as PK, package_sources as PS, srcindex as SI, thesis as T
    SI._cache.clear(); root, dk = _iso(tmp_path)
    st = T.ThesisStore(root / "desk/theses"); rec = st.get("ZZCW-T1"); case = copy.deepcopy(st.case(rec["spec"]["case"]["digest"]))
    c0 = E.completeness(dk, "ZZCW-T1", rec["version"]); debt = next(r for r in c0["inputs"] if r["id"] == "obligation:debt")
    there = next(d for d in debt["citations"] if d["citation"]["fact_id"].endswith(".thereafter"))
    assert there["quantity_reconciliation"]["state"] == "COMPATIBLE" and "PERIOD_NOT_CHECKED" in debt["gaps"]
    assert "PERIOD_NOT_CHECKED" in debt["gaps"] and "PERIOD_NOT_CHECKED" in debt["next_question"]["gaps"]
    # a draft version whose 2027 citation asks for CAD: saved, reopened, and its contradiction is still there
    ob = next(o for o in case["obligations"] if (o.get("key") or o.get("id")) == "debt"); ev = next(e_ for e_ in ob["evidence"] if (e_.get("fact_id") or "").endswith(".2027")); ev["unit"] = "CAD_million"
    case.pop("case_digest", None); dg = st.save_case(case); spec = copy.deepcopy(rec["spec"]); spec["case"]["digest"] = dg
    new = st.save(spec, thesis_id="ZZCW-T1", note="practice: a contradicting currency")
    SI._cache.clear(); E._doc_cache.clear()
    re_ = T.ThesisStore(root / "desk/theses").get("ZZCW-T1", new["version"]); assert re_["spec"]["case"]["digest"] == dg
    c1 = E.completeness(dk, "ZZCW-T1", new["version"]); d1 = next(r for r in c1["inputs"] if r["id"] == "obligation:debt")
    q27 = next(d for d in d1["citations"] if d["citation"]["fact_id"].endswith(".2027"))["quantity_reconciliation"]
    assert "CURRENCY_MISMATCH" in d1["gaps"] and "PERIOD_NOT_CHECKED" in d1["gaps"] and q27["state"] == "CURRENCY_MISMATCH"
    assert c1["counts"]["with_compatible_quantity"] <= c0["counts"]["with_compatible_quantity"]
    old = E.completeness(dk, "ZZCW-T1", rec["version"]); assert "CURRENCY_MISMATCH" not in next(r for r in old["inputs"] if r["id"] == "obligation:debt")["gaps"]
    t_ = E.trace(dk, "ZZCW-T1", new["version"], c1)
    assert "obligation:debt" in t_["unresolved"] and any(n_.get("quantity_open") == ["CURRENCY_MISMATCH"] for n_ in t_["nodes"] if n_["kind"] == "OBSERVATION")
    ex = json.loads(V.export(dk, {"tid": ["ZZCW-T1"], "v": [str(new["version"])]}, "ZZCW"))
    xd = next(r for r in ex["inputs"] if r["id"] == "obligation:debt"); assert {"CURRENCY_MISMATCH", "PERIOD_NOT_CHECKED"} <= set(xd["gaps"])
    for lang, words in (("en", ("date not checked",)), ("fr", ("date non vérifiée",))):
        page = V.v_evidence(dk, lang, "ZZCW", {"tid": ["ZZCW-T1"], "v": [str(new["version"])]}).decode()
        assert words[0] in page and ("CAD was requested" in page if lang == "en" else "CAD était demandé" in page)
    # the package carries the open points; locating the passage again does not settle them
    data = PK.from_desk(dk, "ZZCW-T1", version=new["version"]); man, parts = PK.open_package(data)
    reqs = {r_["fact_id"]: r_ for r_ in parts["evidence.json"]["requirements"] if r_.get("fact_id")}
    assert reqs[YF.CW_FACT + ".2027"]["quantity_open"] == ["CURRENCY_MISMATCH"] and reqs[YF.CW_FACT + ".thereafter"]["quantity_open"] == ["PERIOD_NOT_CHECKED"]
    raw = SI.open_verified(dk.root, reqs[YF.CW_FACT + ".2027"]["sha256"])["raw"]
    ev_dir = tmp_path / "supplied"; ev_dir.mkdir(); (ev_dir / "zzcw.htm").write_bytes(raw)
    chk_ = PS.check(data, evidence_dir=ev_dir)
    row = next(r_ for r_ in chk_["source_availability"]["rows"] if r_.get("fact_id") == YF.CW_FACT + ".2027")
    assert row["quantity_open"] == ["CURRENCY_MISMATCH"]
    SI._cache.clear(); E._doc_cache.clear()


def test_a_quarter_tag_in_a_nine_month_column_conflicts_with_the_requested_nine_months():
    """Only the comparison with the request can see this: the header and the tag end on the same day."""
    dur = lambda n, a, b: f'<xbrli:context id="{n}"><xbrli:entity><xbrli:identifier scheme="t">ZZ</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>{a}</xbrli:startDate><xbrli:endDate>{b}</xbrli:endDate></xbrli:period></xbrli:context>'
    res = RES.replace("</ix:resources>", dur("q3", "2026-07-01", "2026-09-30") + dur("nine", "2026-01-01", "2026-09-30") + "</ix:resources>")
    nine = {"type": "CUSTOM", "label": "9M:2026-01-01..2026-09-30", "start": "2026-01-01", "end": "2026-09-30"}
    head = ["Nine Months Ended September 30, 2026"]
    r = chk(40, "USD_million", table(head, [tag("40", ctx="q3")], prefix=res), nine)
    assert not accepted(r)
    assert r["state"] == "PERIOD_CONFLICT" and r["scope"]["period_conflicts"][0]["tagged"]["start"] == "2026-07-01"
    ok = chk(40, "USD_million", table(head, [tag("40", ctx="nine")], prefix=res), nine)
    assert accepted(ok)
