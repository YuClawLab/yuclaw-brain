"""R03-49 wf (order s3B SAMEDAY-PER-SCENARIO, TIMING-UNDATED): the per-scenario same-day reading is a SAVED, reopened choice of a plan
version (yuclaw.fplan-sameday-reading/1 under fplan-semantics/4.1), shown beside today's labels; where the two differ no coverage statement
is shown and the one missing fact (the actual order of that day's payments) is named. Before (52b950d9): sameday.py was module-only, not
reachable from any page and not saved. Timing cases pinned here: receipts first vs payments first, a receipt and a payment on the same
day, a receipt the next day (midnight), a date with a time of day (refused, never truncated), and an undated receipt (never given a date).

Independent expectations (hand arithmetic, FICTIONAL):
  opening 25, receipt 20, payments PA 20 and PB 20 on 2027-01-10 (one account):
    payments first: 25 pays one in full and 5 of the other -> day short 40 - 25 = 15, which payment is short depends on priority;
    receipts first: 25 + 20 = 45 >= 40 -> both paid in every priority order.
    today's label (from the first tested order) PA, PB = short on the day, priority unknown; scenario by scenario = depends on the order.
  opening 10, payment 20 on 2027-03-31, receipt 15: same day -> unpaid 10 (payments first) or 0 (receipts first);
    next day (2027-04-01) -> unpaid 10 in every order (a later receipt never pays an earlier payment)."""
import copy
import html as _html
import pathlib
import re
import tempfile
import unittest
from decimal import Decimal as D

from v9.delta import fcontrol as FC, fplan as FP, funding_view as FV, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

try:
    from tests.test_v10_r0344_yc_cash_answers import SAMEDAY
except ImportError:
    from test_v10_r0344_yc_cash_answers import SAMEDAY

V41 = "yuclaw.fplan-semantics/4.1"
PER = {"schema": "yuclaw.fplan-sameday-reading/1", "rule": "PER_SCENARIO"}


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def two_payments():
    return FP.migrate_legacy(copy.deepcopy(SAMEDAY), [])


def vis(h):
    h = h.decode() if isinstance(h, bytes) else h
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h)))


class SavedSameDayReading(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.pj = P.create(self.d, name="SAMEDAY (fictional)", question="q")
        p = two_payments(); self.v1 = FP.save(self.d, p, FP.preview(p)["token"], project=self.pj["id"])
        from v9.delta import fstated as S
        dr = S.draft(FP.plan_body(self.v1), None, PER)
        self.v2 = FP.save(self.d, dr, FP.preview(dr, target=self.v1)["token"], parent=self.v1, project=self.pj["id"], name=self.v1["name"])

    def test_side_by_side_and_claim_withheld(self):
        r1 = FP.run(FP.plan_body(self.v1)); r2 = FP.run(FP.plan_body(R.ResearchStore(self.d.root).get(self.v1["id"], 2)))
        self.assertNotIn("stated_sameday", r1)                                     # the saved v1 reads exactly as before
        self.assertEqual(r2["obligation_states"], r1["obligation_states"])         # the engine's own labels are unchanged
        sd = r2["stated_sameday"]
        self.assertEqual(sd["today"], r1["obligation_states"]); self.assertEqual(sd["today"]["PA"], "DAY_SHORTFALL_PRIORITY_UNKNOWN")   # today's label of PA comes from payments first
        self.assertEqual(sd["per_scenario"], {"PA": "ORDER_DEPENDENT", "PB": "ORDER_DEPENDENT"})                  # paid when receipts come first, so it depends on the order
        self.assertEqual(sorted(sd["differs"]), ["PA"]); self.assertIn("SAMEDAY_READING_DECIDES", r2["claim"]["reasons"])
        per = {(row["scenario"].split("/")[0], row["payment"]): row["per_scenario"] for row in sd["scenario_rows"]}
        self.assertEqual(per, {("RECEIPTS_FIRST", "PA"): "PAID", ("RECEIPTS_FIRST", "PB"): "PAID"})              # 25 + 20 >= 40
        day = next(g for g in r2["same_day"] if g["payments"] == ["PA", "PB"])
        self.assertEqual(D(day["day_shortfall"]), D(40) - D(25))                                                   # payments first, listed order

    def test_page_en_fr_with_the_missing_fact(self):
        for lang, words in (("en", ["Saved same-day reading: scenario by scenario, beside today's labels", "Today (label from the first tested order)",
                                    "The missing fact: the order in which the payments due 2027-01-10 are actually made, or which of them has priority.",
                                    "the same-day reading decides it"]),
                            ("fr", ["Lecture enregistrée le même jour : scénario par scénario, à côté des étiquettes actuelles",
                                    "Le fait manquant : l’ordre dans lequel les paiements dus le 2027-01-10 sont réellement faits, ou lequel est prioritaire."])):
            h = vis(FV.v_funding(self.d, lang, {"pid": [self.pj["id"]], "plan": [self.v1["id"]]}, "tok"))
            for w in words:
                self.assertIn(w, h, lang)
            self.assertNotIn("DAY_SHORTFALL_PRIORITY_UNKNOWN", h.split("Technical details")[0].split("Détails techniques")[0])

    def test_reopen_after_edit_keeps_the_choice(self):
        st = R.ResearchStore(self.d.root); b2 = FP.plan_body(st.get(self.v1["id"], 2))
        q = {k: [v] for k, v in FV.plan_to_form(b2, "en").items()}; q.update({"plan": [self.v1["id"]], "rev": ["2"], "fp_label": ["edited"]})
        e3 = FV.bind_contexts(self.d, FV.carry_base(self.d, FV.plan_from_form(q, "en"), q))
        self.assertEqual((e3["semantics"], e3.get("sameday_reading")), (V41, PER))

    def test_stating_the_order_resolves_it(self):
        p = two_payments(); p["ordering"] = {"same_day": "RECEIPTS_FIRST", "basis": "SOURCE", "ref": "fictional account agreement s.4"}
        r = FP.run(p); self.assertEqual(r["obligation_states"], {"PA": "PAID", "PB": "PAID"})


class TimingCases(unittest.TestCase):
    def plan(self, receipt_date, pay_date="2027-03-31"):
        p = FP._base("R03-49 wf timing (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [FP._pool("10")]})
        p["semantics"] = FP.NEW_DRAFT_SEMANTICS; p["horizon_end"] = "2027-12-31"
        p["obligations"] = [dict(FP._ob("P", 1, "20"), date=pay_date)]
        p["receipts"] = [{"id": "RC", "date": receipt_date, "amount": "15", "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "receipt", "origin": "ASSUMPTION", "timing": "CONFIRMED" if receipt_date else "UNKNOWN"}]
        return p

    def unpaid_by_order(self, r):
        return {s["order"]: D(next(o for o in s["outcomes"]["obligations"] if o["id"] == "P")["unpaid"]) for s in r["scenarios"]}

    def test_same_day_vs_next_day(self):
        r = FP.run(self.plan("2027-03-31")); self.assertEqual(self.unpaid_by_order(r), {"PAYMENTS_FIRST": D(10), "RECEIPTS_FIRST": D(0)})
        self.assertEqual(FC.depends_on(r, "P"), {"ORDER"})
        acts = FC.next_actions(FC.controlling(r, self.plan("2027-03-31")), self.plan("2027-03-31"), "en"); self.assertEqual([a["code"] for a in acts], ["SAME_DAY_ORDER"])
        r2 = FP.run(self.plan("2027-04-01")); self.assertEqual(self.unpaid_by_order(r2), {"PAYMENTS_FIRST": D(10), "RECEIPTS_FIRST": D(10)})
        self.assertEqual(r2["obligation_states"]["P"], "SHORT_WHEN_DUE")

    def test_time_of_day_is_refused_not_truncated(self):
        for bad in ("2027-03-31T23:59", "2027-03-31 00:00", "2027-3-31"):
            with self.assertRaises(DeltaRefusal, msg=bad):
                FP.run(self.plan(bad))

    def test_undated_receipt_is_never_given_a_date(self):
        p = self.plan(None); r = FP.run(p)
        self.assertEqual([k["item"] for k in r["kept_out"] if k["reason"] == "TIMING_UNKNOWN"], ["RC"])
        self.assertNotIn("RC", [x["id"] for s in r["scenarios"] for x in s["outcomes"]["rows"]])
        self.assertEqual(r["claim"]["state"], "NOT_SHOWN"); self.assertIn("TIMING_UNKNOWN:RC", r["claim"]["reasons"])
        from v9.delta import undated as U                                          # explicit bound: 10 + 15 >= 20 may cure; 10 + 5 < 20 cannot
        self.assertEqual(U.reading(p, {"RC": {"max_amount": "15", "basis": "ASSUMPTION"}})["obligations"], {"P": "MAY_BE_CURED"})
        self.assertEqual(U.reading(p, {"RC": {"max_amount": "5", "basis": "ASSUMPTION"}})["obligations"], {"P": "CANNOT_CURE_WITHIN_STATED_BOUNDS"})


if __name__ == "__main__":
    unittest.main()
