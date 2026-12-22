"""R03-43 xf1 — IR43-S1-03 (HIGH): the explicit legacy-calendar migration (fplan.migrate_legacy) kept the currency of cross-currency
RECEIPTS only (xc FPLAN-MIGRATE-FX-01). A cross-currency PAYMENT was copied with its raw amount and read as plan currency:
  CAD 16 at 1.6 CAD per USD (from_per_to) = USD 10: the calendar HOLDS (opening 10), the draft showed PAY SHORT_WHEN_DUE (USD 16);
  CAD 7 at 1.6 USD per CAD (to_per_from) = USD 11.2: the calendar FAILS, the draft showed PAY PAID (USD 7).
The same gap for an ACCOUNT stated in another currency and for legacy ALTERNATIVES in another currency or unit (copied as plan amounts
while the legacy engine itself refuses them: FX_UNAVAILABLE / FIN_UNIT). Now: the payment / account keeps its currency (fx_blocked, not
run, no coverage statement), the migration record names it, an alternative in another currency/unit is not migrated with a typed code,
and the plan page says so in EN and FR. Expected values: evidence_r0343_*/xf1/expected_values.json (written before the change).
Worker check (Claude), not independent. FICTIONAL data in temp dirs only. Fails on efa46508 (see the per-test notes)."""
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import desk as K, financing as FN, fplan as FP, funding_view as FUV, paycal as PC, practice as PR, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal


def cal(amount="7", rate="1.6", conv="to_per_from", acc_ccy=None, unit="USD"):
    c = {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": unit, "fictional": True, "label": "FICTIONAL migrate fx payment (R03-43 xf1)", "entity": "ZZ Example Co",
         "accounts": [{"key": "ops", "opening": "10", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
         "items": [{"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": amount, "use": "debt", "date": "2027-01-20", "label": "pay", "currency": "CAD",
                    "fx": {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}}]}
    if acc_ccy:
        c["accounts"][0]["currency"] = acc_ccy
    return c


class MigratedPaymentKeepsItsCurrency(unittest.TestCase):
    def check(self, c, status):
        self.assertEqual(PC.run(c)["status"], status)
        plan = FP.migrate_legacy(c, []); res = FP.run(plan)
        self.assertEqual(plan["obligations"][0].get("currency"), "CAD")                      # efa46508: no currency (read as USD)
        self.assertEqual([(x["item"], x["kind"], x["currency"]) for x in res["fx_blocked"]], [("PAY", "obligation", "CAD")])
        self.assertNotIn(res["obligation_states"].get("PAY"), ("PAID", "SHORT_WHEN_DUE"))
        self.assertIn("FOREIGN_CURRENCY_ITEM_NOT_CONVERTED", res["claim"]["reasons"]); self.assertFalse(res["claim"]["state"].startswith("LISTED_OBLIGATIONS_COVERED"))
        fxn = plan["migration"]["fx_not_converted"]
        self.assertEqual([(x["item"], x["kind"], x["currency"], x["amount"], x["fx"]["convention"]) for x in fxn], [("PAY", "payment", "CAD", c["items"][0]["amount"], c["items"][0]["fx"]["convention"])])

    def test_to_per_from_failing_calendar_is_not_paid_in_the_draft(self):
        self.check(cal("7", "1.6", "to_per_from"), "FAILS")                                  # 7 x 1.6 = 11.2 > 10; efa46508: draft PAID

    def test_from_per_to_holding_calendar_is_not_short_in_plan_currency(self):
        self.check(cal("16", "1.6", "from_per_to"), "HOLDS")                                 # 16 / 1.6 = 10 <= 10; efa46508: draft SHORT 6 (USD 16)

    def test_account_in_another_currency_keeps_it(self):
        plan = FP.migrate_legacy(cal(acc_ccy="CAD"), []); res = FP.run(plan)
        self.assertEqual(plan["opening"]["pools"][0].get("currency"), "CAD")                  # efa46508: None (CAD 10 read as USD 10)
        self.assertIn(("ops", "pool", "CAD"), [(x["item"], x["kind"], x["currency"]) for x in res["fx_blocked"]])
        self.assertIn(("ops", "account"), [(x["item"], x["kind"]) for x in plan["migration"]["fx_not_converted"]])

    def test_same_currency_payment_is_unchanged(self):
        c = cal(); c["items"][0] = {k: v for k, v in c["items"][0].items() if k not in ("currency", "fx")}
        plan = FP.migrate_legacy(c, [])
        self.assertNotIn("currency", plan["obligations"][0]); self.assertNotIn("fx_not_converted", plan["migration"])
        self.assertEqual(FP.run(plan)["obligation_states"]["PAY"], "PAID")                    # USD 7 <= 10


class MigratedAlternativeInAnotherUnit(unittest.TestCase):
    def cal(self):
        c = cal(unit="USD millions"); c["items"][0] = {k: v for k, v in c["items"][0].items() if k not in ("currency", "fx")}
        return c

    def alt(self, unit):
        a = FN.fixture_alternative("F2-DB"); a["money_unit"] = unit; a["price_unit"] = unit.split()[0] + " per share"
        return a

    def test_same_unit_alternative_is_migrated(self):
        plan = FP.migrate_legacy(self.cal(), [self.alt("USD millions")])
        self.assertEqual([a["id"] for a in plan["actions"]], ["DB-1"]); self.assertEqual(plan["migration"]["not_migrated"], [])

    def test_other_currency_or_unit_is_not_migrated_with_a_typed_code(self):
        for unit, code, legacy in (("CAD millions", "CURRENCY_DIFFERS", "FX_UNAVAILABLE"), ("USD thousands", "UNIT_DIFFERS", "FIN_UNIT")):
            with self.subTest(unit):
                with self.assertRaises(DeltaRefusal) as cm:                                    # the legacy engine refuses it too
                    FN.run(self.cal(), [self.alt(unit)])
                self.assertEqual(cm.exception.code, legacy)
                plan = FP.migrate_legacy(self.cal(), [self.alt(unit)])
                self.assertEqual(plan["actions"], [])                                           # efa46508: DB-1 drawn as USD millions 40
                nm = plan["migration"]["not_migrated"]
                self.assertEqual([(x["id"], x["code"], x["money_unit"]) for x in nm], [("DB-1", code, unit)])


class MigrationNotesOnThePage(unittest.TestCase):
    def test_route_and_page_en_fr(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf1m_")); self.addCleanup(shutil.rmtree, tmp, True)
        d = K.Desk(PR.init(tmp / "ws")["desk"]); st = R.ResearchStore(d.root); pj = P.create(d, name="migrate fx (fictional)", question="q", cutoff="2026-12-31")
        c = PC.save(d, cal(), name="cal", project=pj["id"]); P.add_member(d, st.get(pj["id"]), {"kind": "SCHEDULE", "id": c["id"], "rev": c["revision"], "label": "cal"})
        before = st.get(c["id"])["record_digest"]
        r = FUV.post(d, "/project/funding/migrate", {"pid": pj["id"], "sc": c["id"]}, {}, "en", "x")
        self.assertEqual(r[0], "redirect")
        rec = st.current("FUNDING_PLAN")[-1]; body = FP.plan_body(rec)
        self.assertNotEqual(FP.run(body)["obligation_states"].get("PAY"), "PAID")             # efa46508: PAID
        self.assertEqual(st.get(c["id"])["record_digest"], before)                              # the calendar is not changed
        en = FUV.v_funding(d, "en", {"pid": [pj["id"]], "plan": [rec["id"]]}, "x").decode()
        fr = FUV.v_funding(d, "fr", {"pid": [pj["id"]], "plan": [rec["id"]]}, "x").decode()
        self.assertIn('data-migration-fx="PAY"', en); self.assertIn("kept in CAD", en); self.assertIn("to_per_from", en)
        self.assertIn('data-migration-fx="PAY"', fr); self.assertIn("conservé en CAD", fr); self.assertIn("pas exécuté", fr)
        sec = fr.split("data-migration-notes")[1].split("</section>")[0]
        self.assertNotIn("&#x27;", sec); self.assertNotIn("'", sec.split(">", 1)[1]); self.assertIn(" :", sec); self.assertNotIn(" :", sec)


if __name__ == "__main__":
    unittest.main()
