"""R03-49 wx (gap 5): the same quantity is identical on every surface that shows it, for the R03-49 synthetic plans (FICTIONAL figures).
Worker check (Claude), not independent. The collectors below read each surface the way a reader does (page text, data attributes, JSON
documents, workbook cells, a recipient's replay of an exported package) and reduce it to exact Fractions; the expected values are written
here by hand.

Case A (plan with stated rates, EXACT settlement): opening 7 CAD at 1.6 CAD per USD = 35/8 = 4.375 USD; payment PAY 4.38 USD on 2027-01-20.
  first shortfall: PAY on 2027-01-20; unpaid 4.38 - 4.375 = 1/200 = 0.005 USD; unpaid in total 0.005; rate 1.6, dated 2027-01-01.
Case C (per share, the same cash in two share units): 7000 CAD thousands / 1.6 = 4,375,000 USD (4.375 USD millions); shares 2.5 millions
  = 2500 thousands = 2,500,000; cash exercise of 1,500,000 warrants at 2 on 2027-01-15: 1,500,000 new shares, shares after 4,000,000,
  cash after 4,375,000 + 3,000,000 = 7,375,000;
  cash per share 4,375,000 / 2,500,000 = 7/4 before and 7,375,000 / 4,000,000 = 59/32 after.

Before (05967578): the maturity-wall finding read case A's gap as 4.38 (the converted CAD opening left out) while every other surface read
0.005; the package replay and the received package page showed no first unpaid payment; the workbook Result was =AMT_POO_OPS-AMT_OBL_PAY
(7 CAD minus 4.38 USD) with no FX sheet; the dilution reading read case C's cash as 7,000,000,000 (raw 7000 x USD millions), so cash per
share 2800 -> 7003/4 against 7/4 -> 59/32 here (fails_before/RECONCILE_on_05967578.txt has every surface). RECONCILIATION_R03_49.json in
the evidence folder is written from table() below."""
import html as _html
import io
import json
import pathlib
import re
import sys
import tempfile
import unittest
from fractions import Fraction as Fr

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0349_wx_fx_surfaces import plan_a, plan_c  # noqa: E402

A = {"first_unpaid": "PAY", "date": "2027-01-20", "unpaid": Fr(438, 100) - Fr(35, 8)}
C = {"cash_before": Fr(7000 * 1000) / Fr("1.6"), "shares_before": Fr(2500000), "new_shares": Fr(1500000), "shares_after": Fr(4000000), "cash_after": Fr(7375000)}
C["cps_before"], C["cps_after"] = C["cash_before"] / C["shares_before"], C["cash_after"] / C["shares_after"]
WTERMS = {"pid": None, "go": "1", "basis": "ASSUMPTION", "prices": "3", "d_1_kind": "WARRANT", "d_1_id": "W1", "d_1_w": "1500000", "d_1_k": "1", "d_1_x": "2",
          "d_1_exp": "2027-06-30", "d_1_on": "2027-01-15", "d_1_meth": "CASH"}


def n(s) -> Fr:
    return Fr(str(s).replace(",", "").replace(" ", "").replace(" ", "").replace(" ", "").replace("−", "-"))


def text(h) -> str:
    h = h.decode() if isinstance(h, bytes) else h
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h)))


def raw(h) -> str:
    return h.decode() if isinstance(h, bytes) else h


def _desk(tmp, plan, sub):
    from v9.delta import desk as K, fplan as FP, practice as PR, rproject as P
    o = PR.init(pathlib.Path(tmp) / sub); d = K.Desk(o["desk"]); pid = P.create(d, name="R03-49 wx reconcile (fictional)", question="q")["id"]
    rec = FP.save(d, plan, FP.preview(plan)["token"], project=pid)
    return d, pid, rec


def _recipient(tmp, data, sub):
    from v9.delta import desk as K, practice as PR
    o = PR.init(pathlib.Path(tmp) / sub); rd = K.Desk(o["desk"]); ib = rd.root / "packages" / "inbox"; ib.mkdir(parents=True); (ib / "p.zip").write_bytes(data)
    return rd


def collect_a(tmp) -> dict:
    """Case A: {surface: {"first_unpaid", "date", "unpaid"}} (a key absent where the surface does not show that quantity)."""
    from openpyxl import load_workbook
    from v9.delta import financing_view as FNV, fplan as FP, fstress as FS, fterms as FTM, funding_view as FV, ppackage as PP, riskscan_view as RSV, rproject as P, wbfund as WB
    p = plan_a(); d, pid, rec = _desk(tmp, p, "a"); q = {"pid": [pid], "plan": [rec["id"]]}; out = {}
    r = FP.run(p); o = r["scenarios"][0]["outcomes"]["obligations"][0]
    out["engine (fplan.run)"] = {"first_unpaid": o["id"], "date": o["date"], "unpaid": n(o["unpaid"])}
    t = text(FV.v_funding(d, "en", q, "c"))
    m = re.search(r"First listed payment not paid when due: (\w+) on (\d{4}-\d\d-\d\d)", t); us = set(re.findall(r"paid [\d.,]+, unpaid ([\d.,]+)\.", t))
    assert len(us) == 1, us
    out["plan page"] = {"first_unpaid": m[1], "date": m[2], "unpaid": n(us.pop())}
    j = json.loads(FV.funding_json(d, {"plan": [rec["id"]], "rev": ["1"]})[0]); o = j["result"]["scenarios"][0]["outcomes"]["obligations"][0]
    out["funding.json"] = {"first_unpaid": o["id"], "date": o["date"], "unpaid": n(o["unpaid"])}
    col = FP.compare([p, plan_c()])["columns"][0]
    out["compare (columns)"] = {"unpaid": n(col["per_obligation"]["PAY"]["unpaid"]) if col["per_obligation"]["PAY"]["unpaid"] is not None else None}
    j = json.loads(RSV.risks_json(d, {"pid": [pid]})[0]); f = [x for x in j["findings"] if x["code"] == "FIRST_UNMET_PAYMENT"][0]["basis"]
    out["risk json"] = {"date": f["date"], "unpaid": n(f["unpaid"])}
    mw = [x for x in j["findings"] if x["code"] == "MATURITY_WALL"][0]["basis"]
    out["risk json (maturity-wall gap: one payment in the window, so the gap is the unpaid amount)"] = {"unpaid": n(mw["gap"])}
    t = text(RSV.v_risks(d, "en", {"pid": [pid]}, "c")); m = re.search(r"Payment (\w+) \(\w+\) due (\d{4}-\d\d-\d\d): [\d.,]+ due, ([\d.,]+) unpaid when due", t)
    out["risk page"] = {"first_unpaid": m[1], "date": m[2], "unpaid": n(m[3])}
    s1 = FS.removals(p, k=1); s2 = FS.shocks(p, [{"kind": "FX_RATE", "rate": 1, "values": ["1.6"]}])
    out["stress (removals base)"] = {"first_unpaid": s1["base"]["short"][0]}
    out["stress (combined shocks base)"] = {"first_unpaid": s2["base"]["detail"]["obligation"], "date": s2["base"]["detail"]["date"]}
    assert s1["base"]["result_digest"] == s2["base"]["result_digest"] == r["result_digest"]
    fs = FTM.run(p, {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["PAY"]}}})["plan"]["first_shortfall"]
    out["debt terms reading"] = {"first_unpaid": fs["obligation"], "date": fs["date"]}
    data = PP.export3(d, P.get(d, pid)); row = PP.verify3(data)["plans"]["rows"][0]
    out["package replay (recipient)"] = {"first_unpaid": row["first_unpaid"]["id"], "date": row["first_unpaid"]["date"], "unpaid": n(row["first_unpaid"]["unpaid"])}
    h = raw(FNV.v_received(_recipient(tmp, data, "ra"), "en", {"f": ["p.zip"]}, "c"))
    m = re.search(r'<small data-plan-first-unpaid="(\w+)" data-plan-unpaid="([^"]+)">first unmet payment: \w+ on (\d{4}-\d\d-\d\d), unpaid ([\d.,]+)', h)
    assert n(m[2]) == n(m[4])
    out["received package page"] = {"first_unpaid": m[1], "date": m[3], "unpaid": n(m[4])}
    folder = pathlib.Path(tmp) / "wb"; ex = WB.export(d, rec, project=pid, editable=["PAY"], lang="en", folder=folder)
    wb = load_workbook(io.BytesIO((folder / ex["body"]["file"]).read_bytes())); fx = wb["FX"]
    conv = [c for row_ in fx.iter_rows() for c in row_ if c.value == "ops" and c.column == 1][0].row
    sheet, ref = list(wb.defined_names["AMT_OBL_PAY"].destinations)[0]; due = wb[sheet][ref.replace("$", "")].value
    assert ex["body"]["result_rule"]["sum"] == "FXV_OPS-AMT_OBL_PAY" and "ROUND((FXV_OPS-AMT_OBL_PAY)*" in wb["Result"]["B1"].value   # R03-52 xw: the same sum, guarded and rounded to the plan's exact step
    out["funding workbook (FX sheet + Result formula)"] = {"unpaid": max(Fr(0), n(due) - n(fx.cell(conv, 12).value))}
    return out


def collect_c(tmp, shares, unit) -> dict:
    """Case C with the shares in one unit: {surface: {"cash_before", "shares_before", "shares_after", "cps_before", "cps_after", ...}}."""
    from openpyxl import load_workbook
    from v9.delta import financing_view as FNV, fplan as FP, fterms as FTM, fterms_view as FTV, funding_view as FV, ppackage as PP, rproject as P, warrants as W, wbfund as WB
    p = plan_c(shares=shares, share_unit=unit); sub = unit.split()[0]; d, pid, rec = _desk(tmp, p, sub); out = {}
    scale = Fr(1000000) if unit.startswith("millions") else Fr(1000)
    j = json.loads(FV.funding_json(d, {"plan": [rec["id"]], "rev": ["1"]})[0])
    conv = j["result"]["fx_conversions"][0]
    out["funding.json"] = {"cash_before": n(conv["plan_amount"]) * Fr(1000000), "shares_before": n(j["plan"]["opening_shares"]) * scale}
    h = raw(FV.v_funding(d, "en", {"pid": [pid], "plan": [rec["id"]]}, "c"))
    out["plan page"] = {"cash_before": n(re.search(r'data-fx-item="ops" data-fx-exact="([^"]+)"', h)[1]), "shares_before": n(re.search(r'data-shares-after="([^"]*)"', h)[1]) * scale}
    t = text(h); assert "4,375,000 USD" in t, "plan page shows the converted USD amount"
    terms = {"schema": W.DTERMS_SCHEMA, "basis": "ASSUMPTION", "prices": ["3"], "instruments": [{"kind": "WARRANT", "id": "W1", "warrants": "1500000", "shares_per_warrant": "1", "strike": "2",
                                                                                                    "expiry": "2027-06-30", "exercise_date": "2027-01-15", "method": "CASH"}]}
    rc = W.reading(terms, p)["rows"][0]["reconciliation"]
    out["dilution reading (json)"] = {k2: n(rc[k1]) for k1, k2 in (("cash_before", "cash_before"), ("shares_before", "shares_before"), ("shares_after", "shares_after"), ("cash_after", "cash_after"),
                                                                   ("cash_per_share_before", "cps_before"), ("cash_per_share_after", "cps_after"))} | {"new_shares": n(rc["shares_after"]) - n(rc["shares_before"])}
    q = {k: [v] for k, v in WTERMS.items() if v is not None} | {"pid": [pid], "plan": [rec["id"]]}
    t = text(FTV.v_dilution(d, "en", q, "c"))
    m = re.search(r"of the ([\d,]+) before, [\d.]+ % of the ([\d,]+) after.*?Cash before ([\d,]+), in [\d,]+, out [\d,]+, after ([\d,]+)\. Cash per share ≈ [\d.]+ \((\d+/\d+|\d+)\) → ≈ [\d.]+ \((\d+/\d+|\d+)\)", t)
    out["dilution page"] = {"new_shares": n(re.search(r"exercised\. ([\d,]+) new shares", t)[1]), "shares_before": n(m[1]), "shares_after": n(m[2]), "cash_before": n(m[3]), "cash_after": n(m[4]), "cps_before": Fr(m[5]), "cps_after": Fr(m[6])}
    saved = FTM.save(d, rec, None, terms, FTM.preview(d, rec, None, terms)["token"])
    rp = FTM.replay(d, saved); assert rp["state"] == "REPRODUCED"
    data = PP.export3(d, P.get(d, pid)); v = PP.verify3(data)
    r16 = [x for x in v["drafts16"]["rows"] if x.get("what") == "FINANCING_TERMS"][0]; assert r16["state"] == "REPRODUCED"
    new = n(r16["dilution_totals"][0]["new_shares"])
    out["package replay (saved terms, recipient)"] = {"new_shares": new}
    h = raw(FNV.v_received(_recipient(tmp, data, "r" + sub), "en", {"f": ["p.zip"]}, "c"))
    out["received package page"] = {"new_shares": n(re.search(r"saved financing terms: reproduced .*? new shares at [\d.,]+ \(CASH\): ([\d.,]+)", text(h))[1])}
    folder = pathlib.Path(tmp) / ("wb" + sub); ex = WB.export(d, rec, project=pid, editable=["PAY"], lang="en", folder=folder)
    fx = load_workbook(io.BytesIO((folder / ex["body"]["file"]).read_bytes()))["FX"]
    row = [c for r_ in fx.iter_rows() for c in r_ if c.value == "ops" and c.column == 1][0].row
    out["funding workbook (FX sheet)"] = {"cash_before": n(fx.cell(row, 12).value) * Fr(1000000)}
    return out


def table() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        a = collect_a(tmp); cm = collect_c(tmp, "2.5", "millions of shares"); ct = collect_c(tmp, "2500", "thousands of shares")
    s = lambda d_: {k: {q: (str(v) if isinstance(v, Fr) else v) for q, v in x.items()} for k, x in d_.items()}  # noqa: E731
    return {"schema": "yuclaw.r0349-wx-reconciliation/1", "author": "Claude (worker wx); developer evidence, not independent", "fictional": True,
            "case_A": {"plan": "7 CAD opening at 1.6 CAD per USD (2027-01-01, FICTIONAL rate sheet), PAY 4.38 USD on 2027-01-20, EXACT settlement",
                       "expected": {k: str(v) for k, v in A.items()}, "surfaces": s(a)},
            "case_C_millions": {"plan": "7000 CAD thousands opening, plan in USD millions, 2.5 millions of shares; cash exercise of 1,500,000 warrants at 2 on 2027-01-15",
                                "expected": {k: str(v) for k, v in C.items()}, "surfaces": s(cm)},
            "case_C_thousands": {"plan": "the same, shares stated as 2500 thousands of shares", "expected": {k: str(v) for k, v in C.items()}, "surfaces": s(ct)}}


class Reconcile(unittest.TestCase):
    def check(self, got, expected):
        shown = 0
        for surface, vals in got.items():
            for k, v in vals.items():
                self.assertIn(k, expected, surface)
                self.assertEqual(v, expected[k], f"{surface}: {k}"); shown += 1
        return shown

    def test_case_a_first_shortfall_everywhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = collect_a(tmp)
        self.assertGreaterEqual(len(got), 11)
        self.assertGreaterEqual(self.check(got, A), 25)

    def test_case_c_per_share_in_millions_and_thousands(self):
        with tempfile.TemporaryDirectory() as tmp:
            cm = collect_c(tmp, "2.5", "millions of shares"); ct = collect_c(tmp, "2500", "thousands of shares")
        self.assertEqual(C["cps_before"], Fr(7, 4)); self.assertEqual(C["cps_after"], Fr(59, 32))
        for got in (cm, ct):
            self.assertGreaterEqual(self.check(got, C), 14)
        self.assertEqual(cm, ct)                                                    # the share unit changes nothing that is shown


if __name__ == "__main__":
    unittest.main()
