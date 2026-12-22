"""R03-43 xf3 (IR43-S3-05): the explicit legacy-calendar migration (fplan.migrate_legacy) dropped a calendar's stated same-day order
(same_day.declared_order with its source) and items' 'after' links without a word, and the pre-migration preview said "every item would be
carried over" although the migrated draft's answer changed (calendar HOLDS -> draft PAY ORDER_DEPENDENT). They have no exact plan equivalent,
so they are not carried: each is named in migration.not_migrated with a typed code (SAME_DAY_ORDER | ITEM_ORDER), in the preview and in the
draft's notes (EN/FR), and the preview states the answer change before anything is saved. Calendars without them migrate as before.

Expected outcomes were written first (evidence_r0343_*/xf3/EXPECTED_XF3.json). FICTIONAL data in temp dirs. Worker check (Claude).
Fails on 36ad8d6f: not_migrated was [] and the preview said 'every item would be carried over'."""
import copy
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import desk as K, financing as FN, fplan as FP, funding_view as FUV, paycal as PC, practice as PR, research as R, rproject as P

NB = " "


def cal(order=True, after=False):
    c = {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL same-day order (R03-43 xf3)", "entity": "ZZ Example Co",
         "accounts": [{"key": "ops", "opening": "10", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}],
         "items": [{"id": "PAY", "kind": "payment", "status": "DISCLOSED", "amount": "30", "use": "debt", "date": "2027-01-20", "label": "pay"},
                   {"id": "RCV", "kind": "receipt", "status": "ASSUMED", "amount": "25", "account": "ops", "date": "2027-01-20", "label": "rcv"}]}
    if order:
        c["same_day"] = {"declared_order": "RECEIPTS_FIRST", "source": "fictional indenture s.4.2: receipts are applied before payments"}
    if after:
        c["items"][0]["after"] = ["RCV"]
    return c


class Library(unittest.TestCase):
    def test_reviewer_case_a_stated_order_is_named(self):
        r = PC.run(cal()); self.assertEqual((r["status"], r["orders_tested"]), ("HOLDS", ["RECEIPTS_FIRST"]))
        plan = FP.migrate_legacy(copy.deepcopy(cal()), [])
        self.assertIsNone(plan.get("ordering"))                                                   # not carried: no exact plan equivalent
        nm = plan["migration"]["not_migrated"]
        self.assertEqual([(x["code"], x["kind"], x["order"]) for x in nm], [("SAME_DAY_ORDER", "same_day_order", "RECEIPTS_FIRST")])
        self.assertIn("fictional indenture s.4.2", nm[0]["source"])
        a = FUV.migration_answer(cal(), plan)
        self.assertEqual((a["calendar"], a["draft"], a["changes"], a["items"]), ("HOLDS", "DEPENDS_ON_SAME_DAY_ORDER", True, ["PAY ORDER_DEPENDENT"]))

    def test_reviewer_case_b_after_link_is_named(self):
        c = cal(order=False, after=True); self.assertEqual(PC.run(c)["status"], "HOLDS")
        plan = FP.migrate_legacy(copy.deepcopy(c), [])
        self.assertEqual([(x["code"], x["id"], x["after"], x["date"]) for x in plan["migration"]["not_migrated"]], [("ITEM_ORDER", "PAY", ["RCV"], "2027-01-20")])
        self.assertTrue(FUV.migration_answer(c, plan)["changes"])

    def test_calendar_without_order_unchanged(self):
        c = cal(order=False); plan = FP.migrate_legacy(copy.deepcopy(c), [])
        self.assertEqual(plan["migration"]["not_migrated"], [])
        a = FUV.migration_answer(c, plan); self.assertEqual((a["calendar"], a["draft"], a["changes"]), ("DEPENDS_ON_SAME_DAY_ORDER", "DEPENDS_ON_SAME_DAY_ORDER", False))
        notes = FUV.migration_notes_html("en", plan)                                              # R03-43 xf4 (IR43-S4-02): no order row; the fields the
        self.assertNotIn("SAME_DAY_ORDER", notes); self.assertNotIn("ITEM_ORDER", notes)           # migration does not carry are named (allow-list)
        self.assertEqual([(x["scope"], x["field"]) for x in plan["migration"]["not_migrated_fields"]], [("account", "restriction_basis"), ("item", "status")])
        nosrc = cal(); nosrc["same_day"].pop("source")                                            # an order without a source is not used by the calendar either
        self.assertEqual(FP.migrate_legacy(nosrc, [])["migration"]["not_migrated"], [])


class Pages(unittest.TestCase):
    def setUp(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf3m_")); self.addCleanup(shutil.rmtree, tmp, True)
        self.d = K.Desk(PR.init(tmp / "ws")["desk"]); self.st = R.ResearchStore(self.d.root)
        self.pj = P.create(self.d, name="migrate order (fictional)", question="q", cutoff="2026-12-31")
        a = FN.fixture_alternative("F2-DB"); a["money_unit"] = "CAD millions"; a["price_unit"] = "CAD per share"     # the legacy section needs an alternative;
        FN.save(self.d, a, project=self.pj["id"], name="alt (fictional)")                                     # in CAD it is not migrated (CURRENCY_DIFFERS)

    def add(self, c, name):
        sc = PC.save(self.d, c, name=name, project=self.pj["id"])
        P.add_member(self.d, self.st.get(self.pj["id"]), {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": name}); return sc

    def preview(self, sc, lang):
        h = FUV.v_funding(self.d, lang, {"pid": [self.pj["id"]]}, "x").decode()
        return h.split(f'data-migration-preview="{sc["id"]}"')[1].split("</div>")[0]

    def test_preview_names_both_and_states_the_answer_change_then_plan_page(self):
        sc = self.add(cal(after=True), "cal-order"); n0 = len(self.st.current("FUNDING_PLAN")); before = self.st.get(sc["id"])["record_digest"]
        for lang, w_order, w_ans, w_none in (("en", "Same-day order “receipts first” stated by the calendar (source: fictional indenture s.4.2", "The answer changes: the calendar answers HOLDS", "every item would be carried over"),
                                             ("fr", f"Ordre du même jour «{NB}encaissements d’abord{NB}» indiqué par le calendrier (source{NB}: fictional indenture s.4.2", f"La réponse change{NB}: le calendrier répond TIENT", "tous les éléments seraient repris")):
            pv = self.preview(sc, lang)
            self.assertIn('data-not-migrated="SAME_DAY_ORDER"', pv); self.assertIn('data-not-migrated="ITEM_ORDER"', pv); self.assertIn('data-not-migrated-item="PAY"', pv)
            self.assertIn(K.esc(w_order), pv)
            self.assertIn('data-migration-answer-changes="1" data-calendar-answer="HOLDS" data-draft-answer="DEPENDS_ON_SAME_DAY_ORDER"', pv); self.assertIn(K.esc(w_ans), pv)
            self.assertIn("PAY ORDER_DEPENDENT", pv); self.assertNotIn(w_none, pv)
            if lang == "fr":
                self.assertNotIn(" :", pv); self.assertNotIn(" ;", pv)
        self.assertEqual(len(self.st.current("FUNDING_PLAN")), n0)                                 # the preview saves nothing
        self.assertEqual(FUV.post(self.d, "/project/funding/migrate", {"pid": self.pj["id"], "sc": sc["id"]}, {}, "en", "x")[0], "redirect")
        rec = self.st.current("FUNDING_PLAN")[-1]
        self.assertEqual([x["code"] for x in FP.plan_body(rec)["migration"]["not_migrated"]], ["SAME_DAY_ORDER", "ITEM_ORDER", "CURRENCY_DIFFERS"])
        for lang, w in (("en", "PAY (payment, 2027-01-20) follows RCV in the calendar: not migrated"), ("fr", f"PAY (paiement, 2027-01-20) suit RCV dans le calendrier{NB}: non migré")):
            h = FUV.v_funding(self.d, lang, {"pid": [self.pj["id"]], "plan": [rec["id"]]}, "x").decode()
            sec = h.split("data-migration-notes")[1].split("</section>")[0]
            self.assertIn(K.esc(w), sec); self.assertIn('data-not-migrated="SAME_DAY_ORDER"', sec)
        self.assertEqual(self.st.get(sc["id"])["record_digest"], before)                           # the calendar is not changed

    def test_calendar_without_order_previews_as_before(self):
        sc = self.add(cal(order=False), "cal-plain")
        pv = self.preview(sc, "en")
        self.assertNotIn("data-migration-answer-changes", pv); self.assertNotIn('data-not-migrated="SAME_DAY_ORDER"', pv); self.assertNotIn('data-not-migrated="ITEM_ORDER"', pv)
        self.assertIn('data-not-migrated="CURRENCY_DIFFERS"', pv)


if __name__ == "__main__":
    unittest.main()
