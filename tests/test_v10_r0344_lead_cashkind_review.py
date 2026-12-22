"""R03-44 lead: internal review sets 1 and 2 (Claude, not independent) — regression cases for cashkind.calendar_kind (IR44-S1-01/02,
IR44-S2-01..05, IR44-S3-01..03). FICTIONAL data. A CONFIRMED kind is given only when no order or allocation choice exists; each case below gave a
'Confirmed' kind on 91032018 or be7e3160 although some real order, date or allocation gives the other answer (or hung / hit a cap)."""
import copy
import time
import unittest

from v9.delta import cashkind as CK, paycal as PC


def cal(accounts, items, **kw):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL IR44", "entity": "ZZ Example Co", "accounts": accounts, "items": items, **kw}


def acct(key, opening, uses):
    return {"key": key, "opening": opening, "allowed_uses": uses, "restriction_basis": "SCENARIO_POLICY"}


def pay(i, amt, d, use):
    p = {"id": i, "kind": "payment", "status": "ASSUMED", "amount": amt, "use": use, "date": d, "label": i}
    if d is None:
        p["unknown_prerequisite"] = "date not known"
    return p


def rec(i, amt, d, acc):
    return {"id": i, "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": acc, "date": d, "label": i}


def tr(i, amt, d, f, t):
    return {"id": i, "kind": "transfer", "status": "ASSUMED", "amount": amt, "from": f, "to": t, "date": d, "label": i}


ACC = [acct("acc1", "100", ["debt", "ops"]), acct("acc2", "100", ["ops"])]


def K(c):
    return CK.calendar_kind(copy.deepcopy(c))


class ReviewSets(unittest.TestCase):
    def test_same_day_payments_are_not_confirmed_in_either_listed_order(self):            # S1-01 B/B2, S2-01
        b = cal(ACC, [pay("P1", "100", "2027-01-05", "debt"), pay("P2", "100", "2027-01-05", "ops")])
        b2 = cal(ACC, [pay("P2", "100", "2027-01-05", "ops"), pay("P1", "100", "2027-01-05", "debt")])
        self.assertEqual((K(b)["kind"], K(b)["codes"], K(b)["dates"]), ("INSUFFICIENT_TIMING", ["SAME_DAY_EVENTS"], ["2027-01-05"]))
        self.assertEqual(K(b)["kind"], K(b2)["kind"])

    def test_unstated_allocation_is_not_confirmed(self):                                  # S1-01 C, S2-01
        c = cal(ACC, [pay("P2", "100", "2027-01-05", "ops"), pay("P1", "100", "2027-01-10", "debt")])
        self.assertEqual((K(c)["kind"], K(c)["codes"], K(c)["items"]), ("INSUFFICIENT_FUNDING_INFO", ["ALLOCATION_NOT_STATED"], ["P2"]))

    def test_a_split_between_accounts_is_why_tested_orders_cannot_confirm(self):           # every whole-account order fails; a split pays all
        c = cal([acct("a1", "100", ["a", "b"]), acct("a2", "100", ["a", "c"])], [pay("PA", "100", "2027-01-01", "a"), pay("PB", "50", "2027-01-02", "b"), pay("PC", "50", "2027-01-03", "c")])
        self.assertEqual(K(c)["kind"], "INSUFFICIENT_FUNDING_INFO")

    def test_a_stated_allocation_is_confirmed_under_it(self):                             # S2-05
        c = cal(ACC, [pay("P2", "100", "2027-01-05", "ops"), pay("P1", "100", "2027-01-10", "debt")], allocation_policy={"P2": ["acc2", "acc1"]})
        self.assertEqual(K(c)["kind"], "CONFIRMED_PAY")
        c = cal(ACC, [pay("P2", "100", "2027-01-05", "ops"), pay("P1", "100", "2027-01-10", "debt")], allocation_policy={"default": ["acc1", "acc2"]})
        self.assertEqual(K(c)["kind"], "CONFIRMED_FAILURE")

    def test_transfer_sharing_a_date_is_not_confirmed(self):                              # S2-02
        c = cal([acct("a1", "0", ["ops"]), acct("a2", "0", ["debt"])], [rec("R1", "100", "2027-01-05", "a1"), tr("T1", "100", "2027-01-05", "a1", "a2"), pay("P1", "100", "2027-01-06", "debt")])
        self.assertEqual((K(c)["kind"], K(c)["codes"]), ("INSUFFICIENT_TIMING", ["SAME_DAY_EVENTS"]))

    def test_one_payment_with_receipts_on_its_day_can_be_confirmed(self):                 # both tested orders bound every order of that day
        c = cal([acct("ops", "10", ["debt"])], [rec("R1", "50", "2027-01-05", "ops"), rec("R2", "50", "2027-01-05", "ops"), pay("P1", "200", "2027-01-05", "debt")])
        self.assertEqual(K(c)["kind"], "CONFIRMED_FAILURE")
        c = cal([acct("ops", "200", ["debt"])], [rec("R1", "50", "2027-01-05", "ops"), pay("P1", "200", "2027-01-05", "debt")])
        self.assertEqual(K(c)["kind"], "CONFIRMED_PAY")

    def test_monthly_shared_dates_and_large_days_answer_fast(self):                       # S2-03 / S2-04: no enumeration, no cap
        months = [pay(f"P{m}{x}", "1", f"2027-{m:02d}-01", "debt") for m in range(1, 13) for x in "ab"]
        crowd = [pay(f"Q{k}", "1", "2027-01-15", "debt") for k in range(40)]
        for items in (months, crowd):
            t0 = time.monotonic(); k = K(cal([acct("ops", "1000", ["debt"])], items))
            self.assertEqual(k["kind"], "INSUFFICIENT_TIMING"); self.assertLess(time.monotonic() - t0, 5)

    def test_receipt_with_a_multi_account_payment_under_a_stated_allocation_is_a_choice(self):   # IR44-S3-01
        c = cal(ACC, [rec("R1", "100", "2027-01-05", "acc2"), pay("P1", "100", "2027-01-05", "ops"), pay("P2", "100", "2027-01-06", "debt")],
                allocation_policy={"P1": ["acc2", "acc1"]})
        self.assertEqual((K(c)["kind"], K(c)["codes"]), ("INSUFFICIENT_TIMING", ["SAME_DAY_EVENTS"]))

    def test_a_stated_allocation_that_omits_an_eligible_account_is_not_confirmed(self):        # IR44-S3-02
        typo = cal(ACC, [pay("P1", "50", "2027-01-05", "ops")], allocation_policy={"P1": ["acc9"]})
        self.assertEqual((K(typo)["kind"], K(typo)["codes"], K(typo)["items"]), ("INSUFFICIENT_FUNDING_INFO", ["ALLOCATION_NOT_STATED"], ["P1"]))
        omit = cal(ACC, [pay("P2", "50", "2027-01-06", "debt")], allocation_policy={"default": ["acc2"]})
        self.assertEqual(K(omit)["kind"], "INSUFFICIENT_FUNDING_INFO")

    def test_a_transfer_that_moved_less_than_stated_is_not_confirmed(self):                   # IR44-S3-03
        c = cal([acct("a1", "10", ["ops"]), acct("a2", "100", ["debt"])], [tr("T1", "20", "2027-01-04", "a1", "a2"), pay("P1", "100", "2027-01-06", "debt")])
        self.assertEqual((K(c)["kind"], K(c)["codes"], K(c)["items"]), ("INSUFFICIENT_FUNDING_INFO", ["TRANSFER_MOVED_LESS"], ["T1"]))
        c = cal([acct("a1", "50", ["ops"]), acct("a2", "100", ["debt"])], [tr("T1", "20", "2027-01-04", "a1", "a2"), pay("P1", "100", "2027-01-06", "debt")])
        self.assertEqual(K(c)["kind"], "CONFIRMED_PAY")                                  # moved in full: still confirmed

    def test_two_undated_payments_without_dated_events_are_not_confirmed(self):           # S1-02
        a = cal(ACC, [pay("U1", "100", None, "debt"), pay("U2", "100", None, "ops")])
        self.assertEqual((K(a)["kind"], K(a)["codes"]), ("INSUFFICIENT_TIMING", ["UNDATED_ITEMS"]))

    def test_a_plain_dated_calendar_is_still_confirmed(self):
        c = cal([acct("ops", "100", ["debt"])], [pay("P1", "40", "2027-01-05", "debt"), pay("P2", "40", "2027-01-06", "debt")])
        self.assertEqual(K(c)["kind"], "CONFIRMED_PAY")
        c = cal([acct("ops", "50", ["debt"])], [pay("P1", "40", "2027-01-05", "debt"), pay("P2", "40", "2027-01-06", "debt")])
        self.assertEqual(K(c)["kind"], "CONFIRMED_FAILURE")

    def test_words_en_fr(self):
        a = K(cal(ACC, [pay("P1", "100", "2027-01-05", "debt"), pay("P2", "100", "2027-01-05", "ops")]))
        self.assertIn("share a date (2027-01-05)", " ".join(CK.lines(a, "en")))
        self.assertIn("indiqué ;", " ".join(CK.lines(a, "fr")))
        b = K(cal(ACC, [pay("P2", "100", "2027-01-05", "ops"), pay("P1", "100", "2027-01-10", "debt")]))
        self.assertIn("Which account pays P2 is not fully stated", " ".join(CK.lines(b, "en")))


if __name__ == "__main__":
    unittest.main()
