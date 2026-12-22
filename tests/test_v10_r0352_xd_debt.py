"""R03-52 xd (MASTER s7 "Debt and default": debt triggers and the risk scan consume the allocation-aware decision, never a raw greedy
SHORT_WHEN_DUE; a split-payable payment must not trigger a false default; a genuinely unavoidable shortfall stays visible through every layer).

The plan engine tests two allocation rules (most / least restricted cash first). A payment both rules leave short can still be paid by a split of
an earlier payment between its eligible accounts (xf allocexact). R03-51 fixed the plan page, stress, search, inverse, the debt terms' observed
missed payments and the risk scan's removal rerun. Four readers still used the raw state:
  XD-GRACE-01  a MISSED_PAYMENT trigger with a grace period tested the grace-shifted copy on the raw state (split-payable in grace -> FIRED);
  XD-SPLIT-02  the debt-terms pages named a split-payable payment "first listed payment not paid" with an unpaid amount;
  XD-SPLIT-03  counterfactual consequences and riskscan.scan_debt_terms counted a split-payable payment as newly unpaid (HIGH);
  XD-SPLIT-04  riskscan.scan_saved_terms (stated interest added as payments) called a split-payable payment a FAILED_OBLIGATION (HIGH).
Each case has a nearby case that must stay a confirmed default. Expected answers: by hand (in the docstrings) and by an independent integer
enumeration of every split written from the stated pools (no engine code). FICTIONAL figures. Worker check (Claude), not independent."""
import html as _html
import itertools
import re
import tempfile
import unittest

from v9.delta import debtterms as DT, fplan as FP, fterms as FTM, riskscan as RS

E0 = FP.E0


def plan_of(pools, obligations, receipts=(), facilities=()):
    p = FP._base("R03-52 xd debt (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [FP._pool(str(a), uses=u, key=k, label=k.upper()) for k, a, u in pools]})
    p["horizon_end"] = "2027-12-31"; p["semantics"] = FP.NEW_DRAFT_SEMANTICS
    p["obligations"] = [dict(FP._ob(i, 1, str(a), use=u), date=d) for i, a, u, d in obligations]
    p["receipts"] = [{"id": i, "date": d, "amount": str(a), "pool": k, "entity": E0, "permitted_uses": u, "label": i, "origin": "ASSUMPTION", "timing": "CONFIRMED"} for i, a, k, u, d in receipts]
    p["facilities"] = list(facilities)
    return p


POOLS = [("a", 10, ["x"]), ("b", 10, ["x", "p"]), ("c", 10, ["x", "y", "z"])]


def payable(pools, obligations, receipts, target):
    """Independent reference: is there ANY integer split of each payment between the pools whose stated uses permit it (events in date order,
    a receipt adds to its pool) that pays `target` and every payment before it in full? Exhaustive; written from the stated inputs only."""
    uses = {k: set(u) for k, _a, u in pools}
    ev = sorted([(d, 0, ("R", k, a)) for _i, a, k, _u, d in receipts] + [(d, 1, ("P", i, a, u)) for i, a, u, d in obligations])
    cut = next(n for n, x in enumerate(ev) if x[2][0] == "P" and x[2][1] == target)
    ev = ev[:cut + 1]

    def go(n, bal):
        if n == len(ev):
            return True
        e = ev[n][2]
        if e[0] == "R":
            b = dict(bal); b[e[1]] += e[2]
            return go(n + 1, b)
        el = [k for k in bal if e[3] in uses[k]]
        for split in itertools.product(*[range(bal[k] + 1) for k in el]):
            if sum(split) == e[2]:
                b = dict(bal)
                for k, x in zip(el, split):
                    b[k] -= x
                if go(n + 1, b):
                    return True
        return False
    return go(0, {k: a for k, a, _u in pools})


def text(h):
    return re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))


def miss_terms(grace=0, accelerates=False, ob="P"):
    return {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": [ob]}},
            "triggers": [{"id": "T", "instrument": "L", "on": {"kind": "MISSED_PAYMENT", "obligation": ob}, "grace_days": grace, "accelerates": accelerates}]}


class GraceAllocation(unittest.TestCase):
    """XD-GRACE-01. Pools a (x) 10, b (x, p) 10, c (x, y, z) 10; X 15 (use x) on 2027-02-01; P 15 (use p) on 2027-03-01; receipt R 5 into b on
    2027-03-05. By hand: on 03-01 at most b's 10 can pay P (15): short 5 under EVERY allocation (confirmed). With a grace period of 10 days
    (P tested on 03-11) both tested rules (a or c first, then b 5) leave b 5 + 5 = 10 < 15, but X paid from a 10 + c 5 leaves b 10 + 5 = 15:
    P is paid within grace by a split -> the trigger cannot be read as FIRED (not determined: it depends on which cash pays X)."""

    def plan(self, receipt="5", rdate="2027-03-05", pamount="15"):
        return plan_of(POOLS, [("X", 15, "x", "2027-02-01"), ("P", int(pamount), "p", "2027-03-01")], receipts=[("R", int(receipt), "b", ["x", "p"], rdate)])

    def test_reference_by_enumeration(self):
        ob = [("X", 15, "x", "2027-02-01"), ("P", 15, "p", "2027-03-01")]
        self.assertFalse(payable(POOLS, ob, [("R", 5, "b", ["x", "p"], "2027-03-05")], "P"))                       # on the due date: no split pays it
        self.assertTrue(payable(POOLS, [ob[0], ("P", 15, "p", "2027-03-11")], [("R", 5, "b", ["x", "p"], "2027-03-05")], "P"))   # within grace: a split does

    def test_engine_states_as_the_rules_leave_them(self):
        r = FP.run(self.plan()); self.assertEqual(r["obligation_states"]["P"], "SHORT_WHEN_DUE")
        self.assertEqual(DT.observed_missed(self.plan(), r), ["P"])                                              # confirmed on the due date

    def test_split_within_grace_is_not_a_fired_default(self):
        out = DT.run(self.plan(), miss_terms(grace=10, accelerates=True))
        tr = out["counterfactuals"][0]["triggers"]["T"]
        self.assertEqual((tr["state"], tr["reason"]), ("DEPENDS", "ALLOCATION_DEPENDENT_IN_GRACE"))
        self.assertEqual(out["counterfactuals"][0]["accelerated"], {})                                        # no acceleration from a not-fired trigger
        self.assertIn("trigger:T", out["unknown"])

    def test_nearby_grace_ending_before_the_receipt_still_fires(self):
        out = DT.run(self.plan(), miss_terms(grace=2))                                                          # tested on 03-03: the receipt comes later
        tr = out["counterfactuals"][0]["triggers"]["T"]
        self.assertEqual((tr["state"], tr["date"], tr["reason"]), ("FIRED", "2027-03-01", "MISSED_PAYMENT"))
        self.assertFalse(payable(POOLS, [("X", 15, "x", "2027-02-01"), ("P", 15, "p", "2027-03-03")], [("R", 5, "b", ["x", "p"], "2027-03-05")], "P"))

    def test_nearby_rules_pay_it_in_grace_is_cured(self):
        out = DT.run(self.plan(receipt="10"), miss_terms(grace=10))                                             # b 5 + 10 = 15 under both rules
        tr = out["counterfactuals"][0]["triggers"]["T"]
        self.assertEqual((tr["state"], tr["reason"]), ("NOT_FIRED", "CURED_IN_GRACE"))

    def test_fterms_event_and_words_en_fr(self):
        t2 = dict(miss_terms(grace=10, accelerates=True), schema=FTM.SCHEMA2)
        res = FTM.run(self.plan(), t2)
        ev = res["counterfactuals"][0]["events"]
        self.assertEqual([(x["class"], x.get("why")) for x in ev], [("NOT_DETERMINED", "ALLOCATION_DEPENDENT_IN_GRACE")])
        from v9.delta import fterms_view as FV
        for lang, w in (("en", "within the grace period"), ("fr", "délai de grâce")):
            self.assertIn(w, text(FV.html2(res, lang)))


def lead_plan(with_draw=True):
    """The lead's R03-51 fixture (tests/test_v10_r0351_lead_split_residuals.py), rebuilt: pools a (x) 10, b (x, p) 10, c (x, y, z) 10; X 15 (x)
    2027-02-01; P 10 (p) 2027-03-01; Q 1 (use q: no account may pay it) 2027-06-01; optional draw D1 5 into (x, p) on 2027-02-15.
    By hand without D1: both rules leave b 5 -> P short 5 under the rules, but X from a 10 + c 5 leaves b 10 = P: P is payable by a split;
    Q is short under every allocation (no eligible account): the first CONFIRMED missed payment is Q (1 unpaid)."""
    p = plan_of(POOLS, [("X", 15, "x", "2027-02-01"), ("P", 10, "p", "2027-03-01"), ("Q", 1, "q", "2027-06-01")], facilities=[FP._fac(capacity="100")])
    p["actions"] = [dict(FP._draw("D1", 1, "5", uses=["x", "p"]), date="2027-02-15")] if with_draw else []
    return p


class FirstUnpaidAllocationAware(unittest.TestCase):
    """XD-SPLIT-02."""

    def test_reference(self):
        self.assertTrue(payable(POOLS, [("X", 15, "x", "2027-02-01"), ("P", 10, "p", "2027-03-01")], [], "P"))

    def test_first_listed_not_paid_is_the_confirmed_one(self):
        out = DT.run(lead_plan(False), miss_terms(ob="P"))
        x = out["plan_exact"]
        self.assertEqual(x["obligation_states"], {"X": "PAID", "P": "ALLOCATION_DEPENDENT", "Q": "SHORT_WHEN_DUE"})
        self.assertEqual(x["allocation_dependent"], ["P"])
        self.assertEqual((x["first_shortfall"]["obligation"], x["first_shortfall"]["state"]), ("P", "ALLOCATION_DEPENDENT"))
        self.assertIsNone(x["first_shortfall_unpaid"])                                                           # no unpaid figure for a split-payable payment
        self.assertEqual((x["first_confirmed"]["obligation"], x["first_confirmed_unpaid"]["unpaid"]), ("Q", "1"))
        self.assertEqual(out["plan"]["first_shortfall"]["obligation"], "P")                                      # the stored reading is unchanged

    def test_page_words_en_fr(self):
        out = DT.run(lead_plan(False), miss_terms(ob="P"))
        for lang, bad, good in (("en", "first listed payment not paid: P (2027-03-01, unpaid when due", "a split of the eligible cash pays it"),
                                ("fr", "premier paiement listé non payé : P (2027-03-01, impayé", "une répartition de la trésorerie admissible le paie")):
            h = text(DT.html(out, lang, esc=_html.escape))
            self.assertNotIn(bad, h); self.assertIn(good, h)
            self.assertIn("Q", h)

    def test_nearby_confirmed_first_keeps_its_amount(self):
        out = DT.run(lead_plan(True), miss_terms(ob="P"))                                                        # with D1: X, P paid; Q confirmed
        x = out["plan_exact"]
        self.assertEqual((x["first_shortfall"]["obligation"], x["first_shortfall"]["state"], x["first_shortfall_unpaid"]["unpaid"]), ("Q", "SHORT_WHEN_DUE", "1"))
        h = text(DT.html(out, "en", esc=_html.escape))
        self.assertIn("first listed payment not paid: Q (2027-06-01, unpaid when due: 1)", h)


def accel_plan(pamount=10):
    """Pools a (x) 10, b (x, p) 10, c (x, y, z) 10; X 15 (x) 2027-02-01; P (p) on 2027-12-01; receipt R 10 into b (x, p) on 2027-06-01.
    As entered: X paid; P paid on 12-01 from b 5 + 10 (both rules). A stated event on 2027-03-01 accelerates instrument L (P) to 03-01:
    P = 10: both rules leave b 5 -> short 5, but X from a 10 + c 5 leaves b 10 = P -> a split pays it (not a confirmed consequence);
    P = 12 (nearby): at most b's 10 on 03-01 -> short under every allocation (a confirmed consequence of the acceleration)."""
    return plan_of(POOLS, [("X", 15, "x", "2027-02-01"), ("P", pamount, "p", "2027-12-01")], receipts=[("R", 10, "b", ["x", "p"], "2027-06-01")])


ACC = {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["P"]}},
       "triggers": [{"id": "EV", "instrument": "L", "on": {"kind": "STATED_EVENT", "date": "2027-03-01", "state": "TRUE"}, "accelerates": True}]}


class CounterfactualConsequences(unittest.TestCase):
    """XD-SPLIT-03."""

    def test_reference(self):
        ob = [("X", 15, "x", "2027-02-01")]
        self.assertTrue(payable(POOLS, ob + [("P", 10, "p", "2027-03-01")], [("R", 10, "b", ["x", "p"], "2027-06-01")], "P"))
        self.assertFalse(payable(POOLS, ob + [("P", 12, "p", "2027-03-01")], [("R", 10, "b", ["x", "p"], "2027-06-01")], "P"))

    def test_split_payable_consequence_is_not_a_missed_payment(self):
        out = DT.run(accel_plan(10), ACC); c = out["counterfactuals"][0]
        self.assertEqual(c["obligation_states"]["P"], "SHORT_WHEN_DUE")                                         # the rules' record
        self.assertEqual(c["exact"]["obligation_states"]["P"], "ALLOCATION_DEPENDENT")
        self.assertEqual(c["exact"]["changed_vs_plan"], {"P": {"plan": "PAID", "counterfactual": "ALLOCATION_DEPENDENT"}})
        fs = RS.scan_debt_terms(accel_plan(10), ACC)
        acc = next(f for f in fs if f["code"] == "PUT_OR_ACCELERATION_DATE")
        self.assertEqual((acc["severity"], acc["basis"]["newly_unpaid"], acc["basis"]["not_confirmed"]), ("INFO", [], ["P"]))
        res = FTM.run(accel_plan(10), dict(ACC, schema=FTM.SCHEMA2))
        ev = [(x["class"], x.get("obligation"), x.get("why")) for x in res["counterfactuals"][0]["events"] if x.get("obligation")]
        self.assertNotIn(("MISSED_PAYMENT", "P", None), ev)
        self.assertIn(("NOT_DETERMINED", "P", "ALLOCATION_DEPENDENT"), ev)

    def test_nearby_unavoidable_consequence_stays_high(self):
        fs = RS.scan_debt_terms(accel_plan(12), ACC)
        acc = next(f for f in fs if f["code"] == "PUT_OR_ACCELERATION_DATE")
        self.assertEqual((acc["severity"], acc["basis"]["newly_unpaid"], acc["basis"]["not_confirmed"]), ("HIGH", ["P"], []))
        res = FTM.run(accel_plan(12), dict(ACC, schema=FTM.SCHEMA2))
        ev = [(x["class"], x.get("obligation")) for x in res["counterfactuals"][0]["events"] if x.get("obligation")]
        self.assertIn(("MISSED_PAYMENT", "P"), ev)

    def test_debt_page_words_en_fr(self):
        out = DT.run(accel_plan(10), ACC)
        for lang, w in (("en", "P: plan paid; counterfactual not decided: a split of the eligible cash pays it"),
                        ("fr", "P : plan payé ; contrefactuel non tranché : une répartition de la trésorerie admissible le paie")):
            self.assertIn(w, text(DT.html(out, lang, esc=_html.escape)))


def interest_plan(pamount=5):
    """Pools a (x) 10, b (x, p) 10, c (x, y, z) 10; facility F outstanding 100 (no draws); X 15 (x) 2027-02-01; P (p) 2027-12-01.
    Stated interest on F: 30/360, 0.3 a year from 2027-01-01, paid 2027-03-01 (60/360 = 1/6 of a year: 100 x 0.3 / 6 = 5), added as a payment
    with P's use (p). As entered every payment is paid. With the interest payment I (5, use p) on 03-01: both rules leave b 5 -> I paid,
    then P (5) short on 12-01; but X from a 10 + c 5 leaves b 10 = I 5 + P 5 -> a split pays everything (not a confirmed failure).
    Nearby: rate 0.36 -> I = 100 x 0.36 / 6 = 6: the rules leave I short 1 (a split pays it: b 10 >= 6) and b's 10 cannot pay I 6 + P 5 under
    any allocation -> P is a confirmed failure caused by the stated interest (I itself is not)."""
    return plan_of(POOLS, [("X", 15, "x", "2027-02-01"), ("P", pamount, "p", "2027-12-01")], facilities=[FP._fac(capacity="10", outstanding="100")])


def debt_int(rate="0.3"):
    return {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["P"], "principal_source": {"facility": "F"},
            "interest": {"day_count": "30/360", "rates": [{"from": "2027-01-01", "rate": rate}], "start": "2027-01-01", "end": "2027-03-01", "pay_dates": ["2027-03-01"], "cash_run": "ADD_AS_PAYMENTS"}}}}


class SavedInterestAllocation(unittest.TestCase):
    """XD-SPLIT-04."""

    def scan(self, rate):
        import pathlib
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        from test_v10_r0349_wd_terms import desk_with_plan
        from v9.delta import rproject
        tmp = tempfile.TemporaryDirectory(); d, pid, rec = desk_with_plan(tmp.name, interest_plan(5)); t = debt_int(rate)
        FTM.save(d, rec, t, None, FTM.preview(d, rec, t, None)["token"]); self.d, self.pid = d, pid
        res = RS.scan_project(d, rproject.get(d, pid))
        return tmp, [f for f in res["findings"] if (f.get("source") or {}).get("kind") == "SAVED_DEBT_TERMS" and f["code"] == "FIRST_UNMET_PAYMENT"]

    def test_reference(self):
        ob = [("X", 15, "x", "2027-02-01"), ("I", 5, "p", "2027-03-01")]
        self.assertTrue(payable(POOLS, ob + [("P", 5, "p", "2027-12-01")], [], "P"))
        self.assertFalse(payable(POOLS, [ob[0], ("I", 6, "p", "2027-03-01"), ("P", 5, "p", "2027-12-01")], [], "P"))
        self.assertTrue(payable(POOLS, [ob[0], ("I", 6, "p", "2027-03-01")], [], "I"))

    def test_interest_reading(self):
        res = FTM.run(interest_plan(5), debt_int())
        self.assertEqual([(a["date"], a["amount"]) for a in res["with_interest"]["added_payments"]], [("2027-03-01", "5")])
        self.assertEqual(res["with_interest"]["obligation_states"]["P"], "SHORT_WHEN_DUE")                      # the rules' record
        self.assertEqual(res["allocation_exact"]["with_interest"]["allocation_dependent"], ["P"])

    def test_split_payable_is_not_a_failed_obligation(self):
        tmp, fs = self.scan("0.3")
        with tmp:
            self.assertEqual([(f["severity"], f["basis"]["classification"], f["basis"]["newly_unpaid"], f["basis"].get("depends_on")) for f in fs],
                             [("MEDIUM", "ALLOCATION_DEPENDENT", ["P"], "ALLOCATION")])
            from v9.delta import riskscan_view as RV
            for lang, w in (("en", "a split of the eligible cash pays P: not a confirmed missed payment"), ("fr", "une répartition de la trésorerie admissible paie P\u00a0: ce n’est pas un défaut de paiement confirmé")):
                h = RV.v_risks(self.d, lang, {"pid": [self.pid]}, "c"); h = text(h.decode() if isinstance(h, bytes) else h)
                self.assertIn(w, h); self.assertNotIn("no longer paid in full", h); self.assertNotIn("n’est plus payé en entier", h); self.assertNotIn("Traceback", h)

    def test_nearby_unavoidable_stays_high(self):
        tmp, fs = self.scan("0.36")
        with tmp:
            self.assertEqual([(f["severity"], f["basis"]["classification"], f["basis"]["newly_unpaid"], f["basis"].get("not_confirmed")) for f in fs],
                             [("HIGH", "FAILED_OBLIGATION", ["P"], ["INT-L-1"])])


if __name__ == "__main__":
    unittest.main()
