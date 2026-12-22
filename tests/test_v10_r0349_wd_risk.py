"""R03-49 wd (order 3D): saved financing terms in SAVED project scans (dated vs hypothetical kept apart), k simultaneous financing failures as an
opt-in plan check, conflicting saved terms between plans, per-share trends connected to changed filings, and a plain-words explanation
(source, trigger, effect, uncertainty, next evidence) for every risk family. FICTIONAL data. Worker check (Claude), not independent.
NEW on 52b950d9 (evidence workers/wd/fails_before/RISK_on_52b950d9.txt)."""
import pathlib
import sys
import tempfile
import unittest

from v9.delta import desk as K, fplan as FP, fterms as FTM, practice as PR, riskscan as RS, rproject as P

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0348_wf_debt_terms import two_loans  # noqa: E402
from test_v10_r0349_wd_terms import DEBT, loan_plan, t2  # noqa: E402

D = FP._d
INT = {"day_count": "ACT/365F", "rates": [{"from": D(1), "rate": "0.08"}], "start": D(3), "end": D(30), "pay_dates": [D(30)], "cash_run": "ADD_AS_PAYMENTS", "payment_rounding": {"places": 6, "rule": "HALF_EVEN"}}


def setup(tmp):
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); pid = P.create(d, name="R03-49 wd risk (fictional)", question="q")["id"]
    a = FP.save(d, two_loans(), FP.preview(two_loans())["token"], project=pid)
    lp = loan_plan(); b = FP.save(d, lp, FP.preview(lp)["token"], project=pid)
    return d, pid, a, b


class SavedTermsInProjectScan(unittest.TestCase):
    def test_no_saved_terms_scan_is_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, a, b = setup(t); s = RS.scan_project(d, P.get(d, pid))
            self.assertNotIn("saved_terms", s); self.assertIn({"what": "ACCELERATION_CROSS_DEFAULT"}, s["coverage"]["not_read"])
            self.assertFalse(any((f.get("source") or {}).get("kind") == "SAVED_DEBT_TERMS" for f in s["findings"]))

    def test_dated_and_hypothetical_findings_are_kept_apart(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, a, b = setup(t)
            FTM.save(d, a, DEBT, None, FTM.preview(d, a, DEBT, None)["token"])                                       # acceleration on the 10th: hypothetical
            lt = t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": INT}}, unsupported=[{"term": "make whole", "basis": "ASSUMPTION"}])
            FTM.save(d, b, lt, None, FTM.preview(d, b, lt, None)["token"])                                           # interest 0.236712 leaves O2 short: dated
            s = RS.scan_project(d, P.get(d, pid))
            st = [f for f in s["findings"] if (f.get("source") or {}).get("kind") == "SAVED_DEBT_TERMS"]
            by = {(f["source"]["plan"], f["code"], f["basis"].get("reading"), f["class"]) for f in st}
            self.assertIn((f'{a["id"]}@1', "PUT_OR_ACCELERATION_DATE", "HYPOTHETICAL", "HYPOTHETICAL"), by)
            self.assertIn((f'{b["id"]}@1', "FIRST_UNMET_PAYMENT", "DATED", "POTENTIAL"), by)
            self.assertIn((f'{b["id"]}@1', "RESULT_NOT_DETERMINED", "UNSUPPORTED_TERMS", "INCOMPLETE"), by)
            dated = next(f for f in st if f["basis"].get("reading") == "DATED")
            self.assertEqual((dated["basis"]["id"], dated["basis"]["interest_payments"][0]["amount"]), ("O2", "0.236712"))      # 40 x 0.08 x 27/365, 6 places
            self.assertEqual({x["plan"]: (x["dated"], x["hypothetical"]) for x in s["saved_terms"]}[f'{b["id"]}@1'], (1, 0))
            nr = next(x for x in s["coverage"]["not_read"] if x["what"] == "ACCELERATION_CROSS_DEFAULT")
            self.assertEqual(sorted(nr["except_plans"]), sorted([f'{a["id"]}@1', f'{b["id"]}@1']))
            # the plans' own findings are the same as without saved terms
            own = sorted((f["source"]["id"], f["code"]) for f in s["findings"] if f["source"]["kind"] == "FUNDING_PLAN")
            ref = sorted((r_["id"], f["code"]) for r_ in (a, b) for f in RS.scan_plan(FP.plan_body(r_), source={"kind": "FUNDING_PLAN", "id": r_["id"]}))
            self.assertEqual(own, ref)

    def test_terms_saved_on_an_earlier_version_are_not_read_on_the_new_one(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, a, b = setup(t); FTM.save(d, a, DEBT, None, FTM.preview(d, a, DEBT, None)["token"])
            p2 = FP.plan_body(a); p2["obligations"][0]["amount"] = "11"; FP.save(d, p2, FP.preview(p2, target=a)["token"], parent=a, project=pid)
            s = RS.scan_project(d, P.get(d, pid)); st = [f for f in s["findings"] if f["source"]["kind"] == "SAVED_DEBT_TERMS"]
            self.assertEqual([(f["code"], f["basis"]["reading"], f["class"], f["basis"]["pinned"], f["basis"]["latest"]) for f in st], [("STALE_OR_UNSOURCED_INPUT", "TERMS_ON_OTHER_VERSION", "INCOMPLETE", 1, 2)])

    def test_conflicting_saved_terms_between_plans(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, a, b = setup(t)
            lp2 = loan_plan(); lp2["label"] = "copy (fictional)"; c = FP.save(d, lp2, FP.preview(lp2)["token"], project=pid)
            t_b = t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": INT}})
            i2 = dict(INT, day_count="30/360"); t_c = t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": i2}})
            FTM.save(d, b, t_b, None, FTM.preview(d, b, t_b, None)["token"]); FTM.save(d, c, t_c, None, FTM.preview(d, c, t_c, None)["token"])
            s = RS.scan_project(d, P.get(d, pid))
            self.assertEqual([(x["instrument"], x["field"], x["a"]["value"], x["b"]["value"], x["intent"]) for x in s["terms_conflicts"]], [("L", "day_count", "ACT/365F", "30/360", "INTENT_NOT_RECORDED")])

    def test_risk_page_renders_saved_term_findings_en_fr(self):
        from v9.delta import riskscan_view as RV
        with tempfile.TemporaryDirectory() as t:
            d, pid, a, b = setup(t)
            lt = t2(instruments={"L": {"obligations": ["O2"], "principal_source": {"facility": "F"}, "interest": INT}}, unsupported=[{"term": "make whole", "basis": "ASSUMPTION"}])
            FTM.save(d, b, lt, None, FTM.preview(d, b, lt, None)["token"]); FTM.save(d, a, DEBT, None, FTM.preview(d, a, DEBT, None)["token"])
            for lang, words in (("en", ("Saved financing terms", "stated interest", "not modelled")), ("fr", ("Modalités de financement enregistrées", "intérêts indiqués", "non modélisé"))):
                h = RV.v_risks(d, lang, {"pid": [pid]}, "c"); h = h.decode() if isinstance(h, bytes) else h
                for w_ in words:
                    self.assertIn(w_, h, (lang, w_))
                import html as _h, re as _re
                self.assertNotIn("SAVED_DEBT_TERMS", _h.unescape(_re.sub(r"<[^>]+>", " ", h)))                       # no internal code in the visible text


class SimultaneousDependence(unittest.TestCase):
    def test_opt_in_pairs(self):
        # opening 10; D1 20, D2 15, E1 25; O1 30 (10th), O2 10 (20th): no single removal breaks it; every pair does (hand arithmetic in test_v10_r0349_wd_stress)
        p = FP._base("pairs", opening={"as_of": D(1), "pools": [FP._pool("10")]}, facilities=[FP._fac(capacity="100")],
                     actions=[FP._draw("D1", 5, "20"), FP._draw("D2", 6, "15"), FP._eq("E1", 8, "25")], obligations=[FP._ob("O1", 10, "30"), FP._ob("O2", 20, "10")])
        self.assertEqual([f for f in RS.scan_plan(p) if f["code"] == "FINANCING_DEPENDENCE"], [])                    # the default is unchanged
        cov = {}; fs = [f for f in RS.scan_plan(p, simultaneous_k=2, coverage=cov) if f["code"] == "FINANCING_DEPENDENCE"]
        self.assertEqual([(f["basis"]["items"], f["class"]) for f in fs], [(["D1", "D2"], "HYPOTHETICAL"), (["D1", "E1"], "HYPOTHETICAL"), (["D2", "E1"], "HYPOTHETICAL")])
        self.assertEqual([c["state"] for c in cov["checks"] if c["check"] == "FINANCING_DEPENDENCE_SIMULTANEOUS"], ["RAN"])
        cov = {}; RS.scan_plan(p, simultaneous_k=2, max_evals=2, coverage=cov)
        self.assertEqual([c["state"] for c in cov["checks"] if c["check"] == "FINANCING_DEPENDENCE_SIMULTANEOUS"], ["LIMITED"])


class Families(unittest.TestCase):
    def test_every_family_is_explained_in_both_languages(self):
        for c in RS.CODES:
            for lang in ("en", "fr"):
                x = RS.explain({"code": c, "source": {"kind": "FUNDING_PLAN", "id": "FP-1"}, "class": "OBSERVED", "next_action": {"kind": "REVIEW_INPUTS"}}, lang)
                self.assertTrue(all(x[k] for k in ("trigger", "effect", "uncertainty", "next_evidence")), (c, lang))
        self.assertIn(" ;", RS.explain({"code": "FIRST_UNMET_PAYMENT", "class": "OBSERVED"}, "fr")["uncertainty"])

    def test_connect_trends(self):
        fs = [{"code": "CASH_PER_SHARE_DETERIORATION", "n": 1, "source": {"kind": "THESIS", "id": "T1"}, "basis": {}},
              {"code": "MATERIAL_EVIDENCE_CHANGE", "n": 2, "source": {"kind": "THESIS", "id": "T1"}, "basis": {"card": "C9", "reads": "EARLIER_VERSION"}},
              {"code": "MATERIAL_EVIDENCE_CHANGE", "n": 3, "source": {"kind": "THESIS", "id": "T2"}, "basis": {"card": "C8"}}]
        self.assertEqual([(x["question"], x["per_share_findings"], [c["card"] for c in x["changed_filings"]]) for x in RS.connect_trends(fs)], [("T1", [1], ["C9"])])


if __name__ == "__main__":
    unittest.main()
