"""R03-51 xd (FN-10, FN-11, LIM-10, LIM-23, SUP-R0343-01): warrant and conversion terms SAVED with a plan were not read by the risk scan
(R03-50 read only saved debt terms: a plan whose only saved terms are dilution terms was skipped). Now the scan reads them as DILUTION_OVERHANG
(never counted as issued) on the project and company entry pages; confounders where nothing should fire stay silent.
FICTIONAL plans in a temp workspace. Worker check (Claude), not independent. Expected counts are hand arithmetic from the stated terms."""
import html
import pathlib
import re
import sys
import tempfile
import unittest

from v9.delta import fterms as FTM, riskscan as RS, riskscan_view as RV, rproject, warrants as W

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0349_wd_terms import desk_with_plan  # noqa: E402

U = lambda s: re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s)))  # noqa: E731


def wt(**kw):
    return dict({"kind": "WARRANT", "id": "W1", "warrants": "10", "shares_per_warrant": "1", "strike": "2", "expiry": "2027-06-30", "exercise_date": "2027-01-15", "method": "CASH"}, **kw)


def dterms(ins, prices=("5",)):
    return {"schema": W.DTERMS_SCHEMA, "basis": "ASSUMPTION", "opening_shares": "100", "cash_before": "50", "prices": list(prices), "instruments": ins}


def saved_scan(t):
    tmp = tempfile.TemporaryDirectory(); d, pid, rec = desk_with_plan(tmp.name)
    FTM.save(d, rec, None, t, FTM.preview(d, rec, None, t)["token"])
    res = RS.scan_project(d, rproject.get(d, pid))
    return tmp, d, pid, [f for f in res["findings"] if (f.get("source") or {}).get("kind") == "SAVED_DEBT_TERMS"], res


class SavedDilution(unittest.TestCase):
    def test_blocked_total_is_a_medium_finding(self):
        # N1: principal 100, discount 0.2, reference 2 -> 100 / 1.6 = 62.5 shares, no fraction rule -> total NOT DETERMINED; no floor -> no maximum
        tmp, d, pid, fs, res = saved_scan(dterms([wt(), {"kind": "VARIABLE_CONVERSION", "id": "N1", "principal": "100", "discount": "0.2"}], prices=("2",)))
        with tmp:
            got = sorted((f["code"], f["severity"], f["class"], f["basis"]["trigger"]) for f in fs)
            self.assertEqual(got, [("DILUTION_OVERHANG", "MEDIUM", "INCOMPLETE", "TOTAL_NOT_DETERMINED"), ("DILUTION_OVERHANG", "MEDIUM", "POTENTIAL", "NO_SHARE_MAXIMUM")])
            nd = next(f for f in fs if f["basis"]["trigger"] == "TOTAL_NOT_DETERMINED")
            self.assertEqual((nd["basis"]["blocked"], nd["basis"]["why"]), (["N1"], ["FRACTION_POLICY"]))
            for lang, w in (("en", "NOT DETERMINED at the prices 2"), ("fr", "PAS DÉTERMINÉ aux cours 2")):
                self.assertIn(w, U(RV.sentence(nd, lang) if hasattr(RV, "sentence") else RV._saved_terms_text(nd, lang)))

    def test_determined_issuance_is_info_with_its_largest_figure(self):
        # W1: 10 warrants x 1 at strike 2; prices 1, 5: at 1 not exercised (0), at 5 cash exercise 10 new shares on 100 -> 10/110 of the shares after
        tmp, d, pid, fs, res = saved_scan(dterms([wt()], prices=("1", "5")))
        with tmp:
            self.assertEqual([(f["severity"], f["class"], f["basis"]["trigger"], f["basis"]["price"], f["basis"]["new_shares"], f["basis"]["new_vs_after"]) for f in fs],
                             [("INFO", "HYPOTHETICAL", "LARGEST_AT_LISTED_PRICES", "5", "10", "1/11")])
            self.assertEqual(res["counts"].get("MEDIUM", 0) - sum(1 for f in res["findings"] if f["severity"] == "MEDIUM" and (f.get("source") or {}).get("kind") != "SAVED_DEBT_TERMS"), 0)

    def test_confounders_fire_nothing(self):
        # every warrant at or below its strike, or expired before the exercise date: no new shares, a stated maximum -> no dilution finding
        for ins in ([wt(strike="5")], [wt(exercise_date="2027-07-01")]):
            tmp, d, pid, fs, res = saved_scan(dterms(ins))
            with tmp:
                self.assertEqual(fs, [], ins)

    def test_project_risk_page_shows_it_en_fr(self):
        tmp, d, pid, fs, res = saved_scan(dterms([wt(), {"kind": "VARIABLE_CONVERSION", "id": "N1", "principal": "100", "discount": "0.2"}], prices=("2",)))
        with tmp:
            for lang, words in (("en", ("NOT DETERMINED at the prices 2", "no floor price and no share limit")), ("fr", ("PAS DÉTERMINÉ aux cours 2", "ni prix plancher ni limite d’actions"))):
                h = RV.v_risks(d, lang, {"pid": [pid]}, "c"); h = U(h.decode() if isinstance(h, bytes) else h)
                for w_ in words:
                    self.assertIn(w_, h)
                self.assertNotIn("Traceback", h); self.assertNotIn("DILUTION_TERMS", h)
                self.assertIn("modalités de dilution enregistrées" if lang == "fr" else "saved dilution terms", h)

    def test_project_scan_coverage_names_it(self):
        tmp, d, pid, fs, res = saved_scan(dterms([wt(), {"kind": "VARIABLE_CONVERSION", "id": "N1", "principal": "100", "discount": "0.2"}], prices=("2",)))
        with tmp:
            codes = [(f["code"], f["severity"]) for f in res["findings"] if (f.get("source") or {}).get("kind") == "SAVED_DEBT_TERMS"]
            self.assertIn(("DILUTION_OVERHANG", "MEDIUM"), codes)
            self.assertIn('"check": "DILUTION_TERMS", "state": "RAN"', __import__("json").dumps(res))       # named in the scan's coverage


if __name__ == "__main__":
    unittest.main()
