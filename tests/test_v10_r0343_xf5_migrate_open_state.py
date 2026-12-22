"""R03-43 xf5 (IR43-S5-03): the migration preview's per-payment comparison uses the draft engine's own state for each payment. When the draft
leaves a payment open (DAY_SHORTFALL_PRIORITY_UNKNOWN: two same-day payments share one pool and the day is short; or another state the engine
does not resolve per payment) the preview says so, with the day's shortfall; it never says "NOT PAID (unpaid 0)" and never names that payment
the draft's first payment not paid (it names the priority-dependent day instead).
Expected outcomes were written first (evidence_r0343_*/xf5/EXPECTED_XF5.json; day shortfall 20 + 20 - 30 = 10 by hand). FICTIONAL calendars.
Worker check (Claude). Fails on 96ba9ae7: case C says "PA calendar PAID, draft NOT PAID (unpaid 0)" and "First payment not paid: calendar PB, draft PA"."""
import copy
import pathlib
import re
import shutil
import tempfile
import unittest

from v9.delta import desk as K, fplan as FP, funding_view as FUV, paycal as PC, practice as PR, research as R, rproject as P

NB = " "
BASE = {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL xf5", "entity": "ZZ Example Co"}


def acc(k, o, uses=("debt",)):
    return {"key": k, "opening": o, "allowed_uses": list(uses), "restriction_basis": "IMPLEMENTATION_LIMIT"}


def pay(i, a, d, use="debt"):
    return {"id": i, "kind": "payment", "status": "ASSUMED", "amount": a, "use": use, "date": d, "label": i}


def case_c():
    return dict(BASE, accounts=[acc("ops", "30")], items=[pay("PA", "20", "2027-01-10"), pay("PB", "20", "2027-01-10")])


def txt(h):
    return re.sub(r"<[^>]+>", " ", h)


def answer(c):
    plan = FP.migrate_legacy(copy.deepcopy(c), [])
    return FUV.migration_answer(copy.deepcopy(c), plan), {lg: txt(FUV._migration_answer_html(lg, copy.deepcopy(c), plan)) for lg in ("en", "fr")}


class OpenState(unittest.TestCase):
    def test_reviewer_case_c_two_same_day_payments(self):
        po = PC.payment_outcomes(case_c())
        self.assertEqual([(x["id"], x["state"], x["unpaid"]) for x in po["payments"]], [("PA", "PAID", ["0"]), ("PB", "NOT_PAID", ["10"])])
        a, h = answer(case_c())
        self.assertTrue(a["changes"]); self.assertIsNone(a["first"]["draft"])
        self.assertEqual({x["id"]: x["draft"]["state"] for x in a["payments"]}, {"PA": "DAY_SHORTFALL_PRIORITY_UNKNOWN", "PB": "DAY_SHORTFALL_PRIORITY_UNKNOWN"})
        self.assertNotIn("day_shortfall", a["first"]["draft_open"]); self.assertEqual(a["first"]["draft_open"]["payments"], ["PA", "PB"])   # R03-43 lead (IR43-S6-01): no day amount from the first tested order only
        en, fr = h["en"], h["fr"]
        for bad in ("NOT PAID (unpaid 0)", "draft NOT PAID", "draft PA.", "draft PB.", "short by"):
            self.assertNotIn(bad, en)
        self.assertIn("PA calendar PAID, draft depends on payment priority on that day", en)
        self.assertIn("PB calendar NOT PAID (unpaid 10), draft depends on payment priority on that day", en)
        self.assertIn("First payment not paid: calendar PB, draft depends on payment priority on 2027-01-10 (PA, PB).", en)
        self.assertIn("PA calendrier RÉGLÉ, brouillon dépend de la priorité des paiements ce jour-là", fr)
        self.assertIn(f"Premier paiement non réglé{NB}: calendrier PB, brouillon dépend de la priorité des paiements le 2027-01-10 (PA, PB).", fr)
        self.assertNotIn("brouillon NON RÉGLÉ (non réglé", fr); self.assertNotIn(" :", fr); self.assertNotIn(" ;", fr)

    def test_controls_single_payment_and_ordinary_cases_unchanged(self):
        for name, c in (("one payment short", dict(BASE, accounts=[acc("ops", "10")], items=[pay("P1", "30", "2027-01-10")])),
                        ("one payment paid", dict(BASE, accounts=[acc("ops", "50")], items=[pay("P1", "30", "2027-01-10")])),
                        ("three payments, last short", dict(BASE, accounts=[acc("ops", "50")], items=[pay("P1", "20", "2027-01-10"), pay("P2", "20", "2027-02-10"), pay("P3", "20", "2027-03-10")])),
                        ("ids opposite to dates", dict(BASE, accounts=[acc("ops", "5")], items=[pay("Z1", "20", "2027-01-10"), pay("A2", "20", "2027-02-10")])),
                        ("same day, enough cash", dict(BASE, accounts=[acc("ops", "40")], items=[pay("PA", "20", "2027-01-10"), pay("PB", "20", "2027-01-10")]))):
            with self.subTest(case=name):
                a, h = answer(c)
                self.assertFalse(a["changes"], a); self.assertEqual(h["en"], ""); self.assertNotIn("draft_open", a["first"])

    def test_blocked_draft_says_no_answer(self):
        c = dict(BASE, accounts=[acc("ops", "50")], items=[pay("PAY", "30", "2027-01-20"), dict(pay("PAY2", "7", "2027-01-21"), currency="CAD",
                 fx={"rate": "0.7", "rate_date": "2027-01-01", "rate_source": "fictional", "convention": "to_per_from"})])
        plan = FP.migrate_legacy(copy.deepcopy(c), [])
        for lg, good in (("en", "before or after saving"), ("fr", "ni avant ni après l’enregistrement")):
            h = FUV._migration_answer_html(lg, c, plan)
            self.assertIn('data-migration-answer="NOT_COMPUTED"', h); self.assertIn(good, txt(h))


class PreviewRoute(unittest.TestCase):
    def test_funding_page_preview_case_c(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf5m_")); self.addCleanup(shutil.rmtree, tmp, True)
        d = K.Desk(PR.init(tmp / "ws")["desk"]); st = R.ResearchStore(d.root)
        pj = P.create(d, name="open state (fictional)", question="q", cutoff="2026-12-31")
        from v9.delta import financing as FN                                    # the legacy section shows when a calendar and an alternative exist
        a = FN.fixture_alternative("F2-DB"); a["money_unit"] = "CAD millions"; a["price_unit"] = "CAD per share"     # not migrated (CURRENCY_DIFFERS)
        FN.save(d, a, project=pj["id"], name="alt (fictional)")
        sc = PC.save(d, case_c(), name="cal-same-day", project=pj["id"])
        P.add_member(d, st.get(pj["id"]), {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": "cal-same-day"})
        for lg, w in (("en", "draft depends on payment priority on 2027-01-10 (PA, PB)"), ("fr", "brouillon dépend de la priorité des paiements le 2027-01-10 (PA, PB)")):
            h = FUV.v_funding(d, lg, {"pid": [pj["id"]]}, "x").decode()
            pv = h.split(f'data-migration-preview="{sc["id"]}"')[1].split("</div>")[0]
            self.assertIn('data-payments-differ="PA PB"', pv); self.assertIn(K.esc(w), pv); self.assertNotIn("unpaid 0)", pv); self.assertNotIn("non réglé" + NB + ": 0)", pv)


if __name__ == "__main__":
    unittest.main()
