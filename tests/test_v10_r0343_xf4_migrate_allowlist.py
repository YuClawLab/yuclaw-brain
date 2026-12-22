"""R03-43 xf4 (IR43-S4-02): the explicit legacy-calendar migration carries an ALLOW-LIST of fields; every other non-empty calendar, account and
item field is named in migration.not_migrated_fields (typed code FIELD_NOT_CARRIED, EN/FR) and the preview never says "every item would be
carried over" unless nothing is named. The answer comparison is per payment (state and unpaid amounts over the tested orders, and the first
payment not paid), not only the class. A draft that gives no answer is not promised one after saving.

Expected outcomes were written first (evidence_r0343_*/xf4/EXPECTED_S4_02.json, hand arithmetic). FICTIONAL calendars. Worker check (Claude).
Fails on 0ca8233b: (a) allocation_policy dropped, not named, preview 'every item would be carried over'; (b) class FAILS == FAILS so no
sentence although a different payment fails; (c) the BLOCKED wording asks to compare 'after saving'."""
import copy
import pathlib
import re
import shutil
import tempfile
import unittest

from v9.delta import desk as K, fplan as FP, funding_view as FUV, paycal as PC, practice as PR, research as R, rproject as P

NB = " "


def cal_a():
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL allocation policy (xf4)", "entity": "ZZ Example Co",
            "accounts": [{"key": "ops", "opening": "10", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"},
                         {"key": "res", "opening": "30", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}],
            "items": [{"id": "PAY", "kind": "payment", "status": "DISCLOSED", "amount": "30", "use": "debt", "date": "2027-01-20", "label": "pay"}],
            "allocation_policy": {"PAY": ["ops"]}}


def cal_b():
    c = cal_a()
    c["items"] = [{"id": "PAY1", "kind": "payment", "status": "DISCLOSED", "amount": "30", "use": "debt", "date": "2027-01-20", "label": "pay1"},
                  {"id": "PAY2", "kind": "payment", "status": "DISCLOSED", "amount": "25", "use": "debt", "date": "2027-01-21", "label": "pay2"}]
    c["allocation_policy"] = {"PAY1": ["ops"]}
    return c


def cal_d():
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL carried only (xf4)", "entity": "ZZ Example Co",
            "accounts": [{"key": "ops", "opening": "50", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"}],
            "items": [{"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "30", "use": "debt", "date": "2027-01-20", "label": "pay"}]}


def txt(h):
    return re.sub(r"<[^>]+>", " ", h)


class AllowList(unittest.TestCase):
    def test_a_allocation_policy_is_named(self):
        self.assertEqual(PC.run(cal_a())["status"], "FAILS")
        plan = FP.migrate_legacy(copy.deepcopy(cal_a()), [])
        self.assertEqual(plan["migration"]["not_migrated"], [])
        nf = plan["migration"]["not_migrated_fields"]
        self.assertEqual([(x["code"], x["scope"], x["field"], x["ids"]) for x in nf],
                         [("FIELD_NOT_CARRIED", "calendar", "allocation_policy", []), ("FIELD_NOT_CARRIED", "account", "restriction_basis", ["ops", "res"]),
                          ("FIELD_NOT_CARRIED", "item", "status", ["PAY"])])
        self.assertEqual(nf[0]["values"], [{"PAY": ["ops"]}]); self.assertEqual(nf[2]["values"], ["DISCLOSED"])
        # R03-48 lead (R0348-LEAD-UI-03): the visible line names the field in words; R03-43 expected the stored key ("allocation_policy")
        for lang, w in (("en", "Calendar field “rule assigning accounts to payments”"), ("fr", f"Champ du calendrier «{NB}règle d’affectation des comptes aux paiements{NB}»")):
            h = FUV.migration_notes_html(lang, plan)
            self.assertIn('data-not-migrated-field="calendar:allocation_policy"', h); self.assertIn(K.esc(w), h)
            if lang == "fr":
                self.assertNotIn(" :", txt(h)); self.assertNotIn(" ;", txt(h)); self.assertNotIn("'", txt(h).replace("&#x27;", ""))

    def test_every_unknown_field_is_named_by_rule_not_by_list(self):
        c = cal_d(); c["fictional_extra_top"] = "x"; c["accounts"][0]["fictional_note"] = "y"; c["items"][0]["fictional_tag"] = 7; c["items"][0]["source"] = "s.1"
        nf = FP.migrate_legacy(c, [])["migration"]["not_migrated_fields"]
        self.assertEqual({(x["scope"], x["field"]) for x in nf}, {("calendar", "fictional_extra_top"), ("account", "fictional_note"), ("account", "restriction_basis"), ("item", "fictional_tag"), ("item", "source")})

    def test_d_only_carried_fields_control(self):
        plan = FP.migrate_legacy(cal_d(), [])                                  # every valid account states a restriction_basis (the engine requires it)
        self.assertEqual([(x["scope"], x["field"], x["ids"]) for x in plan["migration"]["not_migrated_fields"]], [("account", "restriction_basis", ["ops"])])
        self.assertEqual(plan["migration"]["not_migrated"], [])
        a = FUV.migration_answer(cal_d(), plan); self.assertEqual((a["calendar"], a["draft"], a["changes"], a["payments"]), ("HOLDS", "HOLDS", False, []))
        bare = copy.deepcopy(plan); bare["migration"].pop("not_migrated_fields")
        self.assertEqual(FUV.migration_notes_html("en", bare), "")             # nothing named -> no notes -> the preview's 'every item' line


class PerPaymentAnswer(unittest.TestCase):
    def test_a_class_changes_with_payment_detail(self):
        plan = FP.migrate_legacy(copy.deepcopy(cal_a()), [])
        a = FUV.migration_answer(cal_a(), plan)
        self.assertEqual((a["calendar"], a["draft"], a["changes"]), ("FAILS", "HOLDS", True))
        self.assertEqual(a["payments"], [{"id": "PAY", "calendar": {"state": "NOT_PAID", "unpaid": ["20"]}, "draft": {"state": "PAID", "unpaid": ["0"]}}])
        self.assertEqual(a["first"], {"calendar": "PAY", "draft": None})

    def test_b_same_class_other_payment_fails(self):
        c = cal_b(); self.assertEqual(PC.run(copy.deepcopy(c))["status"], "FAILS")
        plan = FP.migrate_legacy(copy.deepcopy(c), [])
        a = FUV.migration_answer(c, plan)
        self.assertEqual((a["calendar"], a["draft"], a["changes"]), ("FAILS", "FAILS", True))
        self.assertEqual(a["payments"], [{"id": "PAY1", "calendar": {"state": "NOT_PAID", "unpaid": ["20"]}, "draft": {"state": "PAID", "unpaid": ["0"]}},
                                         {"id": "PAY2", "calendar": {"state": "PAID", "unpaid": ["0"]}, "draft": {"state": "NOT_PAID", "unpaid": ["15"]}}])
        self.assertEqual(a["first"], {"calendar": "PAY1", "draft": "PAY2"})
        en = txt(FUV._migration_answer_html("en", c, plan)); fr = txt(FUV._migration_answer_html("fr", c, plan))
        self.assertIn("Payment by payment: PAY1 calendar NOT PAID (unpaid 20), draft PAID; PAY2 calendar PAID, draft NOT PAID (unpaid 15).", en)
        self.assertIn("First payment not paid: calendar PAY1, draft PAY2.", en)
        self.assertIn(f"Paiement par paiement{NB}: PAY1 calendrier NON RÉGLÉ (non réglé{NB}: 20), brouillon RÉGLÉ{NB}; PAY2", fr)
        self.assertIn(f"Premier paiement non réglé{NB}: calendrier PAY1, brouillon PAY2.", fr)
        self.assertNotIn(" :", fr); self.assertNotIn(" ;", fr)

    def test_c_blocked_draft_not_promised_after_saving(self):
        c = {k: v for k, v in cal_a().items() if k != "allocation_policy"}; c["accounts"] = [dict(cal_a()["accounts"][0], opening="50")]
        c["items"] = [dict(cal_a()["items"][0]), {"id": "PAY2", "kind": "payment", "status": "DISCLOSED", "amount": "7", "use": "debt", "date": "2027-01-21", "label": "pay2", "currency": "CAD",
                                                  "fx": {"rate": "0.7", "rate_date": "2027-01-01", "rate_source": "fictional", "convention": "to_per_from"}}]
        plan = FP.migrate_legacy(copy.deepcopy(c), [])
        for lang, bad, good in (("en", "after saving)", "before or after saving"), ("fr", "après l’enregistrement.", "ni avant ni après l’enregistrement")):
            h = txt(FUV._migration_answer_html(lang, c, plan))
            self.assertIn(good, h); self.assertNotIn("compare it with the calendar’s answer", h); self.assertNotIn("comparez-la", h)


class Preview(unittest.TestCase):
    def setUp(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf4m_")); self.addCleanup(shutil.rmtree, tmp, True)
        self.d = K.Desk(PR.init(tmp / "ws")["desk"]); self.st = R.ResearchStore(self.d.root)
        self.pj = P.create(self.d, name="migrate allow-list (fictional)", question="q", cutoff="2026-12-31")
        from v9.delta import financing as FN
        a = FN.fixture_alternative("F2-DB"); a["money_unit"] = "CAD millions"; a["price_unit"] = "CAD per share"     # not migrated (CURRENCY_DIFFERS)
        FN.save(self.d, a, project=self.pj["id"], name="alt (fictional)")

    def add(self, c, name):
        sc = PC.save(self.d, c, name=name, project=self.pj["id"])
        P.add_member(self.d, self.st.get(self.pj["id"]), {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": name}); return sc

    def preview(self, sc, lang):
        h = FUV.v_funding(self.d, lang, {"pid": [self.pj["id"]]}, "x").decode()
        return h.split(f'data-migration-preview="{sc["id"]}"')[1].split("</div>")[0]

    def test_preview_route_and_saved_draft(self):
        sc = self.add(cal_b(), "cal-policy"); n0 = len(self.st.current("FUNDING_PLAN"))
        for lang, none_ in (("en", "every item would be carried over"), ("fr", "tous les éléments seraient repris")):
            pv = self.preview(sc, lang)
            self.assertNotIn(none_, pv)
            self.assertIn('data-not-migrated-field="calendar:allocation_policy"', pv)
            self.assertIn('data-migration-answer-changes="1" data-calendar-answer="FAILS" data-draft-answer="FAILS" data-payments-differ="PAY1 PAY2"', pv)
        self.assertEqual(len(self.st.current("FUNDING_PLAN")), n0)
        self.assertEqual(FUV.post(self.d, "/project/funding/migrate", {"pid": self.pj["id"], "sc": sc["id"]}, {}, "en", "x")[0], "redirect")
        rec = self.st.current("FUNDING_PLAN")[-1]
        self.assertEqual([x["field"] for x in FP.plan_body(rec)["migration"]["not_migrated_fields"]], ["allocation_policy", "restriction_basis", "status"])
        h = FUV.v_funding(self.d, "fr", {"pid": [self.pj["id"]], "plan": [rec["id"]]}, "x").decode()
        self.assertIn('data-not-migrated-field="calendar:allocation_policy"', h.split("data-migration-notes")[1].split("</section>")[0])

    def test_preview_control_names_the_basis_only(self):
        sc = self.add(cal_d(), "cal-plain"); pv = self.preview(sc, "en")
        self.assertNotIn("every item would be carried over", pv); self.assertIn('data-not-migrated-field="account:restriction_basis"', pv)
        self.assertNotIn("data-migration-answer-changes", pv)


if __name__ == "__main__":
    unittest.main()
