"""R03-45 zd (order §12/§13) — funding-plan readings: undated obligations and same-day priority per scenario. Worker check (Claude), not independent.

Expected values were written first, by hand / fractions.Fraction, in scripts that do not import the product:
evidence_r0345_*/zd/EXPECTED/expected_r0345_zd.py (group SD) and expected_r0345_zd_add2.py (case U1b). FICTIONAL data only; nothing is saved.
How each class fails on 85da5e77 (R03-44C, installed wheel) is recorded in evidence_r0345_*/zd/observed/:
  UndatedObligation (R0345-ZD-UNDATED-OBL-01) -> U1b reads FAILED_OBLIGATION / CONFIRMED_FAILURE although dating U before the early
                                                redemption pays P10 (probe_u1b_base_85da5e77_installed.json, brute force)
  SameDayPriority  (R0345-ZD-SAMEDAY-PRIO-01) -> PA reads PAID in every scenario although, with the release after the day's payments,
                                                PA is paid only when listed first (probe_base_85da5e77_installed.json plans.SD)"""
import copy
import unittest

from v9.delta import fcontrol as FC, fplan as F

E = F.E0


def plan(**kw):
    p = {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "label": "FICTIONAL R03-45 zd", "money_unit": "USD millions", "currency": "USD", "share_unit": "millions of shares",
         "share_class": "common", "entity": E, "opening_shares": "100", "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
         "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": "2026-12-01", "pools": []}, "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [],
         "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw)
    return p


def pool(key, amount, uses):
    return {"key": key, "label": key, "amount": amount, "entity": E, "currency": None, "permitted_uses": uses, "origin": "ASSUMPTION"}


def ob(i, date, amount, use="debt"):
    return {"id": i, "date": date, "amount": amount, "use": use, "label": i, "origin": "ASSUMPTION"}


def release(amount, date, new_uses="ANY", to="ops"):
    return {"id": "REL", "kind": "TRANSFER", "date": date, "amount": amount, "from_pool": "res", "from_uses": ["reserve"], "to_pool": to,
            "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": new_uses}, "entity": E, "label": "Release", "origin": "ASSUMPTION"}


def early_redemption(mat):
    return {"instruments": [{"id": "N", "label": "Fictional note N", "principal": "12", "maturity": {"date": mat, "origin": "ASSUMPTION"}, "conversion": None, "share_policy": None, "features": [], "origin": "ASSUMPTION"}],
            "actions": [{"id": "RD", "kind": "REDEEM", "instrument": "N", "principal": "12", "date": "2026-12-03", "use": "debt", "entity": E, "label": "Redeem N", "origin": "ASSUMPTION"}]}


def read(p):
    r = F.run(copy.deepcopy(p)); return r, FC.controlling(r, p)


class UndatedObligation(unittest.TestCase):
    """An obligation of unknown date only takes cash out; it is left out of TIMING_DECIDES only when the plan has no step whose execution
    or tested cases depend on cash or dates (allow-list: DRAW, EQUITY, REPAY)."""

    def test_order_case_undated_outgoing_payment_stays_a_confirmed_failure(self):
        # §13: opening 4, P10 10 on day 6, undated outgoing payment U3: short 6 to 9 in every permissible case (expected T01)
        p = plan(opening={"as_of": "2026-12-01", "pools": [pool("ops", "4", ["debt"])]}, obligations=[ob("P10", "2026-12-06", "10"), ob("U3", None, "3")])
        r, c = read(p)
        self.assertEqual((c["classification"], c["answer_kind"]["kind"]), ("FAILED_OBLIGATION", "CONFIRMED_FAILURE"))
        self.assertNotIn("TIMING_DECIDES", [x["code"] for x in c["controls"]])

    def test_early_redemption_makes_the_undated_obligation_decisive(self):
        # U1b: ops 12; early redemption RD 12 on day 3 (note matures after the horizon); P10 10 on day 6; U 1 undated.
        # U before RD -> RD not executed -> P10 paid; otherwise P10 unpaid 10. Not a confirmed failure.
        p = plan(opening={"as_of": "2026-12-01", "pools": [pool("ops", "12", "ANY")]}, obligations=[ob("P10", "2026-12-06", "10"), ob("U", None, "1")], **early_redemption("2027-06-30"))
        r, c = read(p)
        self.assertEqual(r["obligation_states"]["P10"], "SHORT_WHEN_DUE")                                       # recorded result unchanged
        self.assertEqual((c["classification"], c["answer_kind"]["kind"]), ("UNKNOWN_INPUT", "INSUFFICIENT_TIMING"))
        td = next(x for x in c["controls"] if x["code"] == "TIMING_DECIDES")
        self.assertEqual((td["items"], td["payment"]), (["U"], "P10"))
        dated = copy.deepcopy(p); dated["obligations"][1]["date"] = "2026-12-01"                              # the witness: U dated before RD
        self.assertEqual(F.run(dated)["obligation_states"]["P10"], "PAID")

    def test_a_transfer_in_the_plan_also_makes_it_decisive(self):
        p = plan(opening={"as_of": "2026-12-01", "pools": [pool("ops", "4", "ANY"), pool("res", "1", ["reserve"])]}, obligations=[ob("P10", "2026-12-06", "10"), ob("U", None, "1")],
                 actions=[release("1", "2026-12-02")])
        r, c = read(p)
        self.assertEqual(c["classification"], "UNKNOWN_INPUT")

    def test_no_plan_given_is_conservative(self):
        p = plan(opening={"as_of": "2026-12-01", "pools": [pool("ops", "4", ["debt"])]}, obligations=[ob("P10", "2026-12-06", "10"), ob("U3", None, "3")])
        self.assertEqual(FC.controlling(F.run(copy.deepcopy(p)), None)["classification"], "UNKNOWN_INPUT")


SD = plan(opening={"as_of": "2026-12-01", "pools": [pool("ops", "10", "ANY"), pool("res", "10", ["reserve"])]},
          obligations=[ob("PA", "2026-12-06", "10"), ob("PB", "2026-12-06", "10")], actions=[release("10", "2026-12-06")])


class SameDayPriority(unittest.TestCase):
    """§13 'inspect each scenario separately': the engine forms same-day groups from its first scenario (release before the payments: the
    day is paid). With the release after the payments the day is short 10 and the listed order decides which payment is paid."""

    @classmethod
    def setUpClass(cls):
        cls.r, cls.c = read(SD)

    def test_recorded_result_unchanged(self):
        self.assertEqual(self.r["obligation_states"], {"PA": "PAID", "PB": "ORDER_DEPENDENT"})
        self.assertEqual(self.r["result_digest"], F.run(copy.deepcopy(SD))["result_digest"])
        after = {s["name"]: {o["id"]: o["unpaid"] for o in s["outcomes"]["obligations"]} for s in self.r["scenarios"] if s["name"].endswith("TRANSFERS_AFTER_PAYMENTS")}
        self.assertTrue(after and all(v == {"PA": "0", "PB": "10"} for v in after.values()))

    def test_read_states(self):
        self.assertEqual(FC.read_states(self.r, SD), {"PA": "ORDER_DEPENDENT", "PB": "ORDER_DEPENDENT"})
        self.assertEqual(FC.read_states(self.r), {"PA": "ORDER_DEPENDENT", "PB": "ORDER_DEPENDENT"})                  # no plan: every payment of the day
        sc = next(x for x in self.c["controls"] if x["code"] == "SAMEDAY_PRIORITY_SCOPE")
        self.assertEqual((sc["date"], sc["priority_dependent"]), ("2026-12-06", ["PA", "PB"]))
        self.assertTrue(all(n.endswith("TRANSFERS_AFTER_PAYMENTS") for n in sc["short_in"]))
        self.assertEqual(self.c["answer_kind"]["kind"], "INSUFFICIENT_TIMING")

    def test_page_en_fr(self):
        from v9.delta import funding_view as FV
        en = FV.result_html("en", copy.deepcopy(self.r), SD); fr = FV.result_html("fr", copy.deepcopy(self.r), SD)
        for h in (en, fr):
            self.assertIn('data-state="ORDER_DEPENDENT" data-state-recorded="PAID"', h); self.assertIn('data-control="SAMEDAY_PRIORITY_SCOPE"', h)
        self.assertIn("transfers after the day&#x27;s payments", en); self.assertIn("which of them is paid depends on their priority", en)
        self.assertIn("transferts après les paiements du jour", fr); self.assertIn("dépend de leur priorité, qui n’est pas indiquée ;", fr)

    def test_a_payment_whose_result_does_not_depend_on_priority_stays_paid(self):
        # PA (fees) can only be paid from lot X and PB (debt) only from ops: with the release after the payments PB is short 5 whatever the order; PA is paid
        p = plan(opening={"as_of": "2026-12-01", "pools": [pool("ops", "5", ["debt"]), pool("x", "5", ["fees"]), pool("res", "10", ["reserve"])]},
                 obligations=[ob("PA", "2026-12-06", "5", use="fees"), ob("PB", "2026-12-06", "10")], actions=[release("10", "2026-12-06", new_uses=["debt"])])
        r, c = read(p)
        self.assertEqual(FC.read_states(r, p)["PA"], "PAID")
        self.assertNotIn("SAMEDAY_PRIORITY_SCOPE", [x["code"] for x in c["controls"]])


if __name__ == "__main__":
    unittest.main()
