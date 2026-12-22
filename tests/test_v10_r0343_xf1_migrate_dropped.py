"""R03-43 xf1 follow-up 2 — the explicit legacy-calendar migration (fplan.migrate_legacy) carried over one-off payments and receipts only:
calendar TRANSFERS and RECURRING items were dropped without a word (05af206c: not_migrated listed alternatives only). Now every item not
carried over is named in the migrated draft's migration.not_migrated with a typed code (CALENDAR_TRANSFER | RECURRING_ITEM), the funding
page shows a preview of that list before the migration is saved, and the plan page lists it (EN/FR). Old drafts and the calendar are unchanged.
Expected values: evidence_r0343_*/xf1/expected_values_followup.json (written before the change). Worker check (Claude), not independent.
FICTIONAL data in temp dirs only. Fails on 05af206c."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import desk as K, financing as FN, fplan as FP, funding_view as FUV, paycal as PC, practice as PR, research as R, rproject as P

NB = "\u00a0"


def cal(extra=True):
    c = {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL migrate drops (R03-43 xf1)", "entity": "ZZ Example Co",
         "accounts": [{"key": "ops", "opening": "10", "allowed_uses": ["debt", "general"], "restriction_basis": "SCENARIO_POLICY"},
                      {"key": "res", "opening": "0", "allowed_uses": ["debt", "general"], "restriction_basis": "SCENARIO_POLICY"}],
         "items": [{"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4", "use": "debt", "date": "2027-01-20", "label": "pay"}]}
    if extra:
        c["items"] += [{"id": "TR", "kind": "transfer", "status": "ASSUMED", "amount": "2", "from": "ops", "to": "res", "date": "2027-01-10", "label": "move"},
                       {"id": "RP", "kind": "payment", "status": "ASSUMED", "amount": "1", "use": "general", "date": "2027-02-01", "label": "rent", "recurrence": {"freq": "monthly", "count": 3}},
                       {"id": "RR", "kind": "receipt", "status": "ASSUMED", "amount": "1", "account": "ops", "date": "2027-03-01", "label": "fee", "recurrence": {"freq": "quarterly", "count": 2}}]
    return c


class Library(unittest.TestCase):
    def test_every_dropped_item_is_named(self):
        PC.run(cal())                                                                           # a valid calendar
        plan = FP.migrate_legacy(cal(), [])
        self.assertEqual([o["id"] for o in plan["obligations"]], ["PAY"])
        nm = plan["migration"]["not_migrated"]
        self.assertEqual([(x["id"], x["kind"], x["code"]) for x in nm], [("TR", "transfer", "CALENDAR_TRANSFER"), ("RP", "payment", "RECURRING_ITEM"), ("RR", "receipt", "RECURRING_ITEM")])
        self.assertEqual((nm[0]["amount"], nm[0]["from"], nm[0]["to"]), ("2", "ops", "res")); self.assertEqual(nm[1]["recurrence"], {"freq": "monthly", "count": 3})

    def test_one_off_only_calendar_unchanged(self):
        self.assertEqual(FP.migrate_legacy(cal(False), [])["migration"]["not_migrated"], [])


class Pages(unittest.TestCase):
    def setUp(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf1d_")); self.addCleanup(shutil.rmtree, tmp, True)
        self.d = K.Desk(PR.init(tmp / "ws")["desk"]); self.st = R.ResearchStore(self.d.root)
        self.pj = P.create(self.d, name="migrate drops (fictional)", question="q", cutoff="2026-12-31")
        self.c = PC.save(self.d, cal(), name="cal", project=self.pj["id"]); P.add_member(self.d, self.st.get(self.pj["id"]), {"kind": "SCHEDULE", "id": self.c["id"], "rev": self.c["revision"], "label": "cal"})
        a = FN.fixture_alternative("F2-DB"); a["money_unit"] = "USD"; a["price_unit"] = "USD per share"
        FN.save(self.d, a, project=self.pj["id"], name="alt (fictional)")

    def test_preview_before_save_then_plan_page(self):
        n0 = len(self.st.current("FUNDING_PLAN")); before = self.st.get(self.c["id"])["record_digest"]
        for lang, w in (("en", "not migrated — recurring items are not expanded"), ("fr", "non migré — les éléments récurrents ne sont pas développés")):
            h = FUV.v_funding(self.d, lang, {"pid": [self.pj["id"]]}, "x").decode()
            pv = h.split(f'data-migration-preview="{self.c["id"]}"')[1].split("</div>")[0]
            self.assertEqual([s_.split('"')[0] for s_ in pv.split('data-not-migrated-item="')[1:]], ["TR", "RP", "RR"], lang)
            self.assertIn('data-not-migrated="CALENDAR_TRANSFER"', pv); self.assertIn(w, pv)
        self.assertEqual(len(self.st.current("FUNDING_PLAN")), n0)                                 # the preview saves nothing
        self.assertEqual(FUV.post(self.d, "/project/funding/migrate", {"pid": self.pj["id"], "sc": self.c["id"]}, {}, "en", "x")[0], "redirect")
        rec = self.st.current("FUNDING_PLAN")[-1]
        self.assertEqual([x["code"] for x in FP.plan_body(rec)["migration"]["not_migrated"]][:3], ["CALENDAR_TRANSFER", "RECURRING_ITEM", "RECURRING_ITEM"])
        for lang, w in (("en", "TR (transfer of 2 from ops to res, 2027-01-10): not migrated"), ("fr", "TR (transfert de 2 de ops vers res, 2027-01-10)" + NB + ": non migré")):
            h = FUV.v_funding(self.d, lang, {"pid": [self.pj["id"]], "plan": [rec["id"]]}, "x").decode()
            sec = h.split("data-migration-notes")[1].split("</section>")[0]
            self.assertIn(w, sec); self.assertIn('data-not-migrated-item="RP"', sec); self.assertIn('data-not-migrated-item="RR"', sec)
            if lang == "fr":
                self.assertIn("mensuel", sec); self.assertIn("trimestriel", sec); self.assertNotIn(" :", sec)
        self.assertEqual(self.st.get(self.c["id"])["record_digest"], before)                        # the calendar is not changed

    def test_old_draft_unchanged(self):
        old = FP.migrate_legacy(cal(False), []); old["derived_from"] = {"migration": "explicit opt-in"}
        r_ = FP.save(self.d, old, FP.preview(old)["token"], project=self.pj["id"], name="old draft")
        b0 = json.dumps(self.st.get(r_["id"])["body"], sort_keys=True); dg = self.st.get(r_["id"])["record_digest"]
        FUV.v_funding(self.d, "en", {"pid": [self.pj["id"]], "plan": [r_["id"]]}, "x")
        self.assertEqual((json.dumps(self.st.get(r_["id"])["body"], sort_keys=True), self.st.get(r_["id"])["record_digest"]), (b0, dg))


if __name__ == "__main__":
    unittest.main()
