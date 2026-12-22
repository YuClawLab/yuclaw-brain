"""R03-43 worker xc — one payment calendar through every stage (order §06 item 4). FICTIONAL data in temp dirs only. Worker check (Claude).

Expected (evidence_r0343_*/xc/ARITHMETIC_REFERENCE, written before any product run): CAD 7 at 1.6 CAD per USD = USD 4.375, short 0.005 of
USD 4.38 (FAILS). FPLAN-MIGRATE-FX-01: the explicit funding-plan migration of that calendar copied the receipt as USD 7 and the draft plan PAID
the obligation (end 2.62): a silent verdict reversal. A plan is one currency and converts nothing, so the receipt must keep its currency: it is
not run (fx_blocked) and the obligation is not shown as paid. On 4cfc2a72 these tests fail (the receipt has no currency; PAY is PAID)."""
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import desk as K, fplan as FP, funding_view as FUV, paycal as PC, practice as PR, research as R, rproject as P


def cal(entity="ZZ Example Co"):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL lifecycle (R03-43 xc)", "entity": entity,
            "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
            "items": [{"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": "7", "account": "ops", "date": "2027-01-10", "label": "rc", "currency": "CAD",
                       "fx": {"rate": "1.6", "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": "from_per_to"}},
                      {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4.38", "use": "debt", "date": "2027-01-20", "label": "pay"}]}


class FundingPlanMigrationKeepsTheCurrency(unittest.TestCase):
    def test_library(self):
        self.assertEqual(PC.run(cal())["status"], "FAILS")
        plan = FP.migrate_legacy(cal(), []); res = FP.run(plan)
        self.assertEqual([r_.get("currency") for r_ in plan["receipts"]], ["CAD"])
        self.assertEqual([x["item"] for x in res["fx_blocked"]], ["RC"])
        self.assertNotEqual(res["obligation_states"]["PAY"], "PAID")
        self.assertEqual(plan["migration"]["fx_not_converted"][0]["fx"]["convention"], "from_per_to")

    def test_same_currency_migration_is_unchanged(self):
        c = cal(); c["items"][0] = {k: v for k, v in c["items"][0].items() if k not in ("currency", "fx")}
        plan = FP.migrate_legacy(c, [])
        self.assertNotIn("currency", plan["receipts"][0]); self.assertNotIn("fx_not_converted", plan["migration"])
        self.assertEqual(FP.run(plan)["obligation_states"]["PAY"], "PAID")                  # USD 7 >= 4.38

    def test_route_saves_a_draft_that_does_not_pay_with_unconverted_cash(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xcl_")); self.addCleanup(shutil.rmtree, tmp, True)
        d = K.Desk(PR.init(tmp / "ws")["desk"]); st = R.ResearchStore(d.root); pj = P.create(d, name="lifecycle (fictional)", question="q", cutoff="2026-12-31")
        c = PC.save(d, cal(), name="cal", project=pj["id"]); P.add_member(d, st.get(pj["id"]), {"kind": "SCHEDULE", "id": c["id"], "rev": c["revision"], "label": "cal"})
        before = st.get(c["id"])["record_digest"]
        r = FUV.post(d, "/project/funding/migrate", {"pid": pj["id"], "sc": c["id"]}, {}, "en", "x")
        self.assertEqual(r[0], "redirect")
        plan = st.current("FUNDING_PLAN")
        self.assertTrue(plan); body = FP.plan_body(plan[-1])
        self.assertNotEqual(FP.run(body)["obligation_states"]["PAY"], "PAID")
        self.assertEqual(st.get(c["id"])["record_digest"], before)                         # the calendar is not changed


if __name__ == "__main__":
    unittest.main()
