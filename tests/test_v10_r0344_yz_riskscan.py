"""R03-44 yz: internal review set 2 (Claude, not independent) IR44-S2-06/07/08 — the risk scan states an unpaid figure only for a confirmed
answer (allow-list CONFIRMED_CLASSES) and a rerun counts a payment as newly unpaid only when it is short in every tested scenario (allow-list
SHORT_IN_EVERY_SCENARIO). Worker check (Claude). FICTIONAL data only. Expected values copied from
evidence_r0344_*/yz/expected/expected_r0344_yz.py (written before the implementation, Fraction arithmetic, no product import).
How each case fails on 2153a40e: evidence_r0344_*/yz/logs/tests_before_2153a40e.log."""
import copy
import unittest

from v9.delta import fplan as F, riskscan as RS, riskscan_fixtures as RF, riskscan_view as RSV

try:
    import test_v10_r0344_yc_cash_answers as YC
except ImportError:                                                     # imported as tests.<module>
    from tests import test_v10_r0344_yc_cash_answers as YC

NB = " "


def _s206(p20=("P20A", "P20B")):
    obs = [F._ob("P40", 3, "40")] + ([F._ob(i, 10, "20") for i in p20] if len(p20) == 2 else [F._ob(p20[0], 10, "40")])
    return RF._plan("YZ-S2-06", opening={"as_of": F._d(1), "pools": [F._pool("10")]}, facilities=[F._fac()], actions=[F._draw("D30", 5, "30")],
                    obligations=obs, receipts=[RF._rec("R30", 9, "30")])


def _txt(f, lang):
    return RSV.describe(f, lang)["basis"]


def _restricted(**kw):
    return RF._plan("YZ-S2-08", opening={"as_of": F._d(1), "pools": [F._pool("10"), F._pool("30", ["project_capex"], key="proj", label="Project-restricted account")]},
                    obligations=[F._ob("P25", 3, "25")], **kw)


class S206NewlyUnpaidAllowList(unittest.TestCase):
    def test_a_day_short_only_as_a_total_is_not_counted_and_is_named(self):
        p = _s206(); cov = {}
        p2 = copy.deepcopy(p); p2["actions"] = []
        sts = F.run(p2)["obligation_states"]                                   # the fixture's premise
        self.assertEqual((sts["P20A"], sts["P20B"]), ("DAY_SHORTFALL_PRIORITY_UNKNOWN", "DAY_SHORTFALL_PRIORITY_UNKNOWN"))
        fs = RS.scan_plan(copy.deepcopy(p), coverage=cov)
        fd = [f for f in fs if f["code"] == "FINANCING_DEPENDENCE" and f["basis"].get("item") == "D30"]
        self.assertEqual(len(fd), 0)                                            # 2153a40e: 1 finding naming P20A "would also be short 0"
        c = next(c_ for c_ in cov["checks"] if c_["check"] == "FINANCING_DEPENDENCE")
        self.assertEqual([(x["item"], x["payments"]) for x in c["not_confirmed"]], [("D30", ["P20A", "P20B"])])
        for lang, w in (("en", "no confirmed answer when rerun without"), ("fr", "pas de réponse confirmée en recalculant sans")):
            h = RSV.checks_html({"coverage": {"items": [{"source": {"kind": "FUNDING_PLAN"}, "checks": cov["checks"]}]}}, lang)
            self.assertIn(w, h); self.assertIn("D30 (P20A, P20B)", h)
            for f in fs:
                self.assertNotIn("short 0" if lang == "en" else "manquerait aussi de 0", _txt(f, lang))

    def test_a_payment_short_in_every_scenario_is_still_counted(self):        # positive control
        fs = RS.scan_plan(copy.deepcopy(_s206(("PX40",))), coverage={})
        fd = [f for f in fs if f["code"] == "FINANCING_DEPENDENCE" and f["basis"].get("item") == "D30"]
        self.assertEqual(len(fd), 1)
        self.assertEqual((fd[0]["basis"]["without_payment"], fd[0]["basis"]["without_unpaid"], fd[0]["basis"]["base_classification"]), ("PX40", "10", "FAILED_OBLIGATION"))
        self.assertIn("already fails with the draw D30 (observed)", _txt(fd[0], "en"))

    def test_base_without_a_confirmed_answer_is_not_called_observed(self):
        f = RS.finding("FINANCING_DEPENDENCE", "MEDIUM", {"kind": "FUNDING_PLAN"}, {"item": "D9", "kind": "DRAW", "amount": "9", "date": "2027-01-02", "without_payment": "P2", "without_date": "2027-01-09",
                                                                               "without_unpaid": "4", "unit": "USD millions", "base_state": "ALREADY_FAILS", "base_first_unmet": "P1", "base_first_unmet_date": "2027-01-05",
                                                                               "base_classification": "ORDER_DEPENDENT"})
        en, fr = _txt(f, "en"), _txt(f, "fr")
        self.assertNotIn("already fails", en); self.assertIn("has no confirmed answer", en)
        self.assertNotIn("manque déjà", fr); self.assertIn("n’a pas de réponse confirmée", fr); self.assertNotIn("'", fr)


class S207MaturityWallDatedEngine(unittest.TestCase):
    def test_unknown_input_states_no_observed_unpaid(self):
        mw = [f for f in RS.scan_plan(copy.deepcopy(YC.x14(None))) if f["code"] == "MATURITY_WALL"]
        self.assertEqual(len(mw), 1)
        de = mw[0]["basis"]["dated_engine"]
        self.assertEqual((de["classification"], de["unpaid"], de["depends_on"]), ("UNKNOWN_INPUT", None, "TRANSFER_SOURCE"))   # 2153a40e: unpaid "15"
        en, fr = _txt(mw[0], "en"), _txt(mw[0], "fr")
        for bad in ("unpaid 15", "(observed): first unmet"):
            self.assertNotIn(bad, en)
        for bad in ("impayé 15", "(observé)" + NB + ": premier"):
            self.assertNotIn(bad, fr)
        self.assertIn("no confirmed answer", en); self.assertIn("a transfer whose source account is not declared", en)
        self.assertIn("pas de réponse confirmée", fr); self.assertNotIn(" ;", fr); self.assertNotIn(" :", fr)

    def test_confirmed_failure_keeps_its_observed_unpaid(self):                # positive control
        p = RF._plan("YZ-S2-07", opening={"as_of": F._d(1), "pools": [F._pool("10")]}, obligations=[F._ob("P25", 3, "25")])
        mw = [f for f in RS.scan_plan(p) if f["code"] == "MATURITY_WALL"][0]
        self.assertEqual((mw["basis"]["dated_engine"]["classification"], mw["basis"]["dated_engine"]["unpaid"]), ("FAILED_OBLIGATION", "15"))
        self.assertIn("Dated payment engine (observed): first unmet payment P25 on 2026-12-03, unpaid 15.", _txt(mw, "en"))


class S208HeldCashClassification(unittest.TestCase):
    def _held(self, p):
        return [f for f in RS.scan_plan(copy.deepcopy(p)) if f["code"] == "RESTRICTED_CASH_COUNTED_AS_USABLE" and f["basis"].get("trigger") == "HELD_NOT_PAYABLE"]

    def test_undated_item_held_cash_is_not_a_confirmed_shortfall(self):
        h = self._held(_restricted(receipts=[RF._rec("RU", None, "50")]))
        self.assertEqual(len(h), 1); b = h[0]["basis"]
        self.assertEqual((b["classification"], b["held_not_payable"], b["unpaid"], b["unpaid_computed"], b["depends_on"]), ("UNKNOWN_INPUT", "30", None, "15", "UNDATED_ITEM"))
        en, fr = _txt(h[0], "en"), _txt(h[0], "fr")
        for bad in ("which is short", "transfer source is not stated", "wrongly show"):            # 2153a40e: "a transfer source is not stated" for an undated receipt
            self.assertNotIn(bad, en)
        self.assertIn("not a confirmed shortfall", en); self.assertIn("an item whose date is not known", en)
        self.assertIn("pas une insuffisance confirmée", fr); self.assertNotIn("source de transfert", fr)

    def test_same_day_order_held_cash_withholds_the_unpaid_figure(self):
        h = self._held(_restricted(receipts=[RF._rec("R20", 3, "20")]))
        self.assertEqual(len(h), 1); b = h[0]["basis"]
        self.assertEqual((b["classification"], b["unpaid"], b["unpaid_computed"], b["depends_on"]), ("ORDER_DEPENDENT", None, "15", "SAME_DAY_ORDER"))   # 2153a40e: unpaid "15"
        en = _txt(h[0], "en")
        self.assertNotIn("which is short", en); self.assertIn("some tested orders or allocations only", en); self.assertIn("not a confirmed shortfall", en)

    def test_no_computed_figure_prints_no_placeholder(self):                   # the reviewer's synthetic finding (rs4)
        f = RS.finding("RESTRICTED_CASH_COUNTED_AS_USABLE", "MEDIUM", {"kind": "FUNDING_PLAN"}, {"payment": "P9", "date": "2027-01-05", "held_not_payable": "30", "uses": ["capex"], "unpaid": None,
                                                                                             "unpaid_computed": None, "unit": "USD millions", "trigger": "HELD_NOT_PAYABLE", "classification": "UNKNOWN_INPUT"})
        for lang in ("en", "fr"):
            t_ = _txt(f, lang)
            self.assertNotIn("—", t_); self.assertNotIn("None", t_); self.assertNotIn("wrongly show" if lang == "en" else "à tort", t_)

    def test_confirmed_failure_keeps_the_old_sentence(self):                   # positive control
        h = self._held(_restricted())
        self.assertEqual((h[0]["basis"]["classification"], h[0]["basis"]["unpaid"]), ("FAILED_OBLIGATION", "15"))
        self.assertIn("which is short 15", _txt(h[0], "en"))


if __name__ == "__main__":
    unittest.main()
