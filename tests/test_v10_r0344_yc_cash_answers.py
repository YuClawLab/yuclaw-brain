"""R03-44 yc (order §07/§08) — cash runway, payment calendar, same-day ordering. Worker check (Claude), not independent.

Expected values were written first, by hand with fractions.Fraction, in a script that does not import the product:
evidence_r0344_*/yc/expected/expected_r0344_yc.py (-> expected_r0344_yc.json). The values below are copied from it, never fitted.
FICTIONAL data only (temp dirs). How each class fails on cb0937ea (R03-43C) is recorded in evidence_r0344_*/yc/observed/:
  SixKinds / CalendarKind   -> no cashkind module and no answer kind anywhere (cases_base_cb0937ea.json: answer_kind None)
  SameDayScope (IR43-S6-03)  -> classification FAILED_OBLIGATION, migration draft class FAILS, page state DAY_SHORTFALL_PRIORITY_UNKNOWN
  TransferSource (XR-D02)    -> classification FAILED_OBLIGATION, no reason, risk finding HIGH with unpaid 15, coverage shown
  AccountCurrency            -> paycal.run carries no account-currency key; trace, recovery, brief, brief export, plan and batch pages
                                carry no ACCOUNT_CURRENCY_NOT_CONVERTED note"""
import copy
import json
import pathlib
import tempfile
import unittest

from v9.delta import fcontrol as FC, fplan as F, paycal as PC

E = "ZZ Example Co"
NB = " "


def cal(accounts, items, **kw):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL R03-44 yc", "entity": E, "accounts": accounts, "items": items, **kw}


def acct(key, opening, uses, **kw):
    return {"key": key, "opening": opening, "allowed_uses": uses, "restriction_basis": "SCENARIO_POLICY", **kw}


def pay(i, amount, d, **kw):
    return {"id": i, "kind": "payment", "status": "ASSUMED", "amount": amount, "use": "debt", "date": d, "label": i, **kw}


def rcp(i, amount, d, **kw):
    return {"id": i, "kind": "receipt", "status": "ASSUMED", "amount": amount, "account": "ops", "date": d, "label": i, **kw}


UNDP = {"id": "PU", "kind": "payment", "status": "ASSUMED", "amount": "50", "use": "debt", "date": None, "unknown_prerequisite": "date not known", "label": "PU"}
UNDR = {"id": "RU", "kind": "receipt", "status": "ASSUMED", "amount": "50", "account": "ops", "date": None, "unknown_prerequisite": "date not known", "label": "RU"}


def d(n):
    return f"2026-12-{n:02d}"


def plan(**kw):
    p = {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "label": "FICTIONAL R03-44 yc plan", "money_unit": "USD millions", "currency": "USD", "share_unit": "millions of shares",
         "share_class": "common", "entity": E, "opening_shares": "100", "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
         "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": d(1), "pools": []}, "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw)
    return p


def pool(amount, uses="ANY", key="ops", label="Operating account"):
    return {"key": key, "label": label, "amount": amount, "entity": E, "currency": None, "permitted_uses": uses, "origin": "ASSUMPTION"}


def ob(i, day, amount, use="debt"):
    return {"id": i, "date": d(day), "amount": amount, "use": use, "label": f"Payment {i}", "origin": "ASSUMPTION"}


def x14(from_uses, *, p25="25"):
    rel = {"id": "REL20", "kind": "TRANSFER", "amount": "20", "date": d(2), "from_pool": "proj", "to_pool": "ops", "entity": E, "label": "Hypothetical release 20", "origin": "ASSUMPTION",
           "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": "ANY"}}
    if from_uses is not None:
        rel["from_uses"] = from_uses
    return plan(opening={"as_of": d(1), "pools": [pool("10"), pool("30", ["project_capex"], key="proj", label="Project-restricted account")]}, obligations=[ob("P25", 3, p25)], actions=[rel])


SAMEDAY = cal([acct("ops", "25", ["debt"])], [rcp("R1", "20", "2027-01-10"), pay("PA", "20", "2027-01-10"), pay("PB", "20", "2027-01-10")], unit="USD millions")


def kind_cal(c):
    from v9.delta import cashkind as CK
    return CK.calendar_kind(copy.deepcopy(c))


def ctl(p):
    return FC.controlling(F.run(copy.deepcopy(p)), p)


class SixKinds(unittest.TestCase):
    """Order §08: one example of each of the six kinds of answer (cases C01, C18, C14A, C12C, S01, C04C of the expected file)."""

    def test_calendar_confirmed_pay_and_failure(self):
        self.assertEqual(kind_cal(cal([acct("ops", "100", ["debt"])], [pay("P1", "60", "2027-01-10")]))["kind"], "CONFIRMED_PAY")              # C01: slack 40
        self.assertEqual(kind_cal(cal([acct("ops", "10", ["debt"])], [pay("P1", "35", "2027-01-10")]))["kind"], "CONFIRMED_FAILURE")           # C18: 25 short

    def test_calendar_insufficient_timing_same_day(self):
        k = kind_cal(SAMEDAY)
        self.assertEqual((k["kind"], k["codes"]), ("INSUFFICIENT_TIMING", ["SAME_DAY_ORDER"]))

    def test_calendar_many_same_day_payments_not_decided(self):
        # R03-44 lead (IR44-S2-03/04): six payments due the same day -> not decided, without enumerating orders (no search, no cap)
        c = cal([acct("ops", "100", ["debt"])], [pay(f"P{k}", "1", "2027-01-10") for k in range(1, 7)])
        k = kind_cal(c)
        self.assertEqual((k["kind"], k["codes"], k["dates"]), ("INSUFFICIENT_TIMING", ["SAME_DAY_EVENTS"], ["2027-01-10"]))

    def test_calendar_unsupported_account_currency(self):
        c = cal([acct("ops", "10", ["debt"], currency="CAD")], [pay("P1", "7", "2027-01-20")])
        k = kind_cal(c)
        self.assertEqual((k["kind"], k["codes"], k["accounts"]), ("UNSUPPORTED_CONDITION", ["ACCOUNT_CURRENCY_NOT_CONVERTED"], ["ops"]))
        r = PC.run(c); self.assertEqual((r["status"], r["worst"]["slack"]), ("HOLDS", "3"))                                   # recorded arithmetic unchanged

    def test_plan_kinds(self):
        from v9.delta import cashkind as CK
        self.assertEqual(ctl(plan(opening={"as_of": d(1), "pools": [pool("50")]}, obligations=[ob("P1", 5, "30"), ob("P2", 10, "30")]))["answer_kind"]["kind"], "CONFIRMED_FAILURE")   # C06
        self.assertEqual(ctl(plan(opening={"as_of": d(1), "pools": [pool("60")]}, obligations=[ob("P1", 5, "30")]))["answer_kind"]["kind"], "CONFIRMED_PAY")
        x09 = plan(opening={"as_of": d(1), "pools": [pool("4")]}, obligations=[ob("P10", 6, "10")],
                   receipts=[{"id": "R6", "date": None, "amount": "6", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": "R6", "origin": "ASSUMPTION", "timing": "UNKNOWN"}])
        c9 = ctl(x09)
        self.assertEqual((c9["classification"], c9["answer_kind"]["kind"]), ("UNKNOWN_INPUT", "INSUFFICIENT_TIMING"))         # C14E: conservative rule kept
        self.assertIn("TIMING_DECIDES", [c["code"] for c in c9["controls"]])
        self.assertEqual(CK.from_control({"classification": "INCONCLUSIVE_SEARCH", "controls": []})["kind"], "SEARCH_EXHAUSTED")
        self.assertEqual(CK.from_control({"classification": "MODEL_LIMIT", "controls": []})["kind"], "UNSUPPORTED_CONDITION")
        self.assertEqual(CK.from_control({"classification": "ALLOCATION_DEPENDENT", "controls": []})["kind"], "INSUFFICIENT_FUNDING_INFO")

    def test_interest_after_full_repayment(self):
        def c10(basis):
            return plan(opening={"as_of": d(1), "pools": [pool("60")]}, facilities=[{"id": "F", "kind": "NON_REVOLVING", "capacity": "0", "outstanding": "40", "origin": "ASSUMPTION"}],
                        actions=[{"id": "R40", "kind": "REPAY", "facility": "F", "amount": "40", "date": d(3), "entity": E, "use": "debt", "label": "Repay 40", "origin": "ASSUMPTION"}],
                        obligations=[dict(ob("I2", 5, "2"), instrument="F", instrument_role="INTEREST", interest_basis={"kind": basis, "origin": "ASSUMPTION"})])
        self.assertEqual(ctl(c10("PRINCIPAL_DEPENDENT_NOT_MODELLED"))["answer_kind"]["kind"], "UNSUPPORTED_CONDITION")       # C10A
        self.assertEqual(ctl(c10("FIXED_STATED_CASH"))["answer_kind"]["kind"], "CONFIRMED_PAY")                             # C10B


class CalendarKind(unittest.TestCase):
    """Undated calendar items: tried at every date class and as not occurring; no date is guessed (C14A-D)."""

    def test_undated_payment_beside_a_dated_hold_is_not_confirmed(self):
        c = cal([acct("ops", "10", ["debt"])], [pay("P1", "5", "2027-01-10"), UNDP])
        self.assertEqual(PC.run(c)["status"], "HOLDS")                                                                      # recorded (dated items only)
        k = kind_cal(c); self.assertEqual((k["kind"], k["codes"], k["undated"]), ("INSUFFICIENT_TIMING", ["UNDATED_ITEMS"], ["PU"]))

    def test_undated_receipt_beside_a_dated_failure_is_not_confirmed(self):
        k = kind_cal(cal([acct("ops", "10", ["debt"])], [pay("P1", "15", "2027-01-10"), UNDR]))
        self.assertEqual(k["kind"], "INSUFFICIENT_TIMING")

    def test_undated_items_are_never_placed(self):
        # R03-44 lead (IR44-S1-02): the placement search was withdrawn; any undated item leaves the answer not decided (TIMING-UNDATED stays owner-reserved)
        for c in (cal([acct("ops", "10", ["debt"])], [pay("P1", "5", "2027-01-10"), UNDR]), cal([acct("ops", "10", ["debt"])], [pay("P1", "15", "2027-01-10"), dict(UNDP, amount="5")])):
            k = kind_cal(c)
            self.assertEqual((k["kind"], k["codes"], k["placements"]), ("INSUFFICIENT_TIMING", ["UNDATED_ITEMS"], None))

    def test_page_and_project_show_the_kind_en_fr(self):
        from v9.delta import desk as K, practice as PR, project_view as PV, project_view2 as PV2, research as R, rproject as P
        with tempfile.TemporaryDirectory() as t:
            dk = K.Desk(PR.init(pathlib.Path(t) / "ws")["desk"]); st = R.ResearchStore(dk.root)
            pj = P.create(dk, name="kinds (fictional)", question="q", cutoff="2026-12-31")
            c = PC.save(dk, cal([acct("ops", "10", ["debt"])], [pay("P1", "5", "2027-01-10"), UNDP]), name="cal-und", project=pj["id"])
            P.add_member(dk, st.get(pj["id"]), {"kind": "SCHEDULE", "id": c["id"], "rev": c["revision"], "label": "cal-und"})
            for lang, w in (("en", "Not decided: the answer depends on a date"), ("fr", "Non tranché" + NB + ": la réponse dépend d’une date")):
                q = {"pid": [pj["id"]], "lang": [lang], "sc": [c["id"]]}
                h = PV2.v_calendar(dk, lang, q, "x"); h = h.decode() if isinstance(h, bytes) else h
                self.assertIn('data-cash-answer-kind="INSUFFICIENT_TIMING"', h); self.assertIn(w, h)
                h = PV.v_project(dk, lang, {"pid": [pj["id"]], "lang": [lang]}, "x"); h = h.decode() if isinstance(h, bytes) else h
                self.assertIn('data-cash-answer-kind="INSUFFICIENT_TIMING"', h)


class SameDayScope(unittest.TestCase):
    """IR43-S6-03: the engine's first-scenario same-day label is not stated for a tested order where the day is paid in full (read time only)."""

    @classmethod
    def setUpClass(cls):
        cls.p = F.migrate_legacy(copy.deepcopy(SAMEDAY), []); cls.res = F.run(copy.deepcopy(cls.p))

    def test_recorded_result_unchanged(self):
        self.assertEqual(self.res["obligation_states"], {"PA": "DAY_SHORTFALL_PRIORITY_UNKNOWN", "PB": "ORDER_DEPENDENT"})   # engine, as recorded
        day = {s["order"]: sum(int(x["unpaid"]) for x in s["outcomes"]["obligations"]) for s in self.res["scenarios"]}
        self.assertEqual(day, {"PAYMENTS_FIRST": 15, "RECEIPTS_FIRST": 0})                                                  # 40 - 25; 0

    def test_read_states_and_classification(self):
        self.assertEqual(FC.read_states(self.res), {"PA": "ORDER_DEPENDENT", "PB": "ORDER_DEPENDENT"})
        c = FC.controlling(self.res, self.p)
        self.assertEqual((c["classification"], c["answer_kind"]["kind"]), ("ORDER_DEPENDENT", "INSUFFICIENT_TIMING"))
        sc = next(x for x in c["controls"] if x["code"] == "SAMEDAY_LABEL_SCOPE")
        self.assertEqual((sc["paid_in"], sc["short_in"], sc["by_scenario"]), (["RECEIPTS_FIRST/NARROWEST_FIRST"], ["PAYMENTS_FIRST/NARROWEST_FIRST"], {"PAYMENTS_FIRST/NARROWEST_FIRST": "15", "RECEIPTS_FIRST/NARROWEST_FIRST": "0"}))

    def test_short_in_every_order_keeps_the_label(self):
        c2 = copy.deepcopy(SAMEDAY); c2["accounts"][0]["opening"] = "5"                                                      # 5 + 20 = 25 < 40 in both orders
        p = F.migrate_legacy(c2, []); r = F.run(p)
        self.assertEqual(FC.read_states(r), r["obligation_states"])
        self.assertNotIn("SAMEDAY_LABEL_SCOPE", [x["code"] for x in FC.controlling(r, p)["controls"]])

    def test_migration_answer_agrees_with_the_calendar(self):
        from v9.delta import funding_view as FV
        a = FV.migration_answer(copy.deepcopy(SAMEDAY), self.p)
        self.assertEqual((a["calendar"], a["draft"]), ("DEPENDS_ON_SAME_DAY_ORDER", "DEPENDS_ON_SAME_DAY_ORDER"))

    def test_page_words_en_fr(self):
        from v9.delta import funding_view as FV
        en = FV.result_html("en", copy.deepcopy(self.res), self.p); fr = FV.result_html("fr", copy.deepcopy(self.res), self.p)
        self.assertIn('data-control="SAMEDAY_LABEL_SCOPE"', en); self.assertIn("are paid in full in receipts first", en)
        self.assertIn('data-state="ORDER_DEPENDENT" data-state-recorded="DAY_SHORTFALL_PRIORITY_UNKNOWN"', en)
        self.assertIn("sont payés en totalité dans encaissements d’abord", fr); self.assertIn("l’ordre le même jour décide", fr)


class TransferSource(unittest.TestCase):
    """XR-D02 (allow-list): a transfer whose source is not declared with the uses it states is not computed as stated; the answer says so."""

    def test_declared_source_is_computed(self):
        p = x14(["project_capex"]); r = F.run(copy.deepcopy(p))
        self.assertEqual(FC.transfer_sources(r, p), [])
        self.assertEqual(ctl(p)["answer_kind"]["kind"], "CONFIRMED_PAY")                                                      # 10 + 20 >= 25

    def test_blank_source_uses(self):
        p = x14(None); r = F.run(copy.deepcopy(p)); c = FC.controlling(r, p)
        s0 = r["scenarios"][0]["outcomes"]
        self.assertEqual(([(t["moved"], t["short"]) for t in s0["transfers"]], s0["obligations"][0]["unpaid"]), ([("0", "20")], "15"))   # recorded arithmetic
        self.assertEqual(FC.transfer_sources(r, p), [{"id": "REL20", "from_pool": "proj", "from_uses": None, "stated": "20", "moved": ["0"], "reason": "SOURCE_USES_NOT_STATED"}])
        self.assertEqual((c["classification"], c["answer_kind"]["kind"]), ("UNKNOWN_INPUT", "INSUFFICIENT_FUNDING_INFO"))
        self.assertIn("TRANSFER_SOURCE_NOT_DECLARED:REL20", c["also"])

    def test_wrong_source_uses_also_caught(self):
        p = x14(["debt"]); r = F.run(copy.deepcopy(p))
        self.assertEqual([x["reason"] for x in FC.transfer_sources(r, p)], ["SOURCE_NOT_DECLARED"])

    def test_coverage_statement_withheld_at_read_time(self):
        from v9.delta import funding_view as FV
        p = x14(None, p25="5"); r = F.run(copy.deepcopy(p))
        self.assertEqual(r["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")                                                  # recorded claim unchanged
        dg = r["result_digest"]; c = FC.controlling(r, p)
        self.assertEqual(c["classification"], "UNKNOWN_INPUT")
        rc = FC.read_claim(r, c); self.assertEqual((rc["state"], rc["recorded_state"]), ("NOT_SHOWN", "LISTED_OBLIGATIONS_COVERED"))
        for lang, w in (("en", "Read now: the recorded result stated coverage"), ("fr", "Lu maintenant" + NB + ": le résultat enregistré affirmait la couverture")):
            h = FV.result_html(lang, copy.deepcopy(r), p)
            self.assertIn('data-claim="NOT_SHOWN"', h); self.assertIn('data-reason="TRANSFER_SOURCE_NOT_DECLARED:REL20"', h); self.assertIn(w, h)
            self.assertIn('data-control="TRANSFER_SOURCE_NOT_DECLARED"', h)
        self.assertEqual(F.run(copy.deepcopy(p))["result_digest"], dg)

    def test_risk_finding_states_the_dependency(self):
        from v9.delta import riskscan as RS, riskscan_view as RV
        fs = [f for f in RS.scan_plan(x14(None)) if f["code"] == "FIRST_UNMET_PAYMENT"]
        self.assertEqual([(f["severity"], f["basis"]["unpaid"], f["basis"]["unpaid_computed"], f["basis"]["depends_on"]) for f in fs], [("MEDIUM", None, "15", "TRANSFER_SOURCE")])
        self.assertIn("not a finding that the payment fails", RV.describe(fs[0], "en")["basis"])
        fr = RV.describe(fs[0], "fr")["basis"]; self.assertIn("pas un constat de défaut de paiement", fr); self.assertNotIn(" :", fr); self.assertNotIn(" ;", fr)


class AccountCurrency(unittest.TestCase):
    """XF1-PAYCAL-ACCT-CCY-01: every result surface carries the current warning (R03-43 covered calendar, project, checkpoint, export,
    financing comparison, package, risk scan, workbook, rollback); R03-44 adds the library response, trace, recovery, brief, brief
    exports, plan and batch pages. Arithmetic, saved records and digests unchanged."""

    @classmethod
    def setUpClass(cls):
        from v9.delta import desk as K, financing as FN, practice as PR, research as R, rproject as P
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        cls.d = K.Desk(PR.init(t / "ws")["desk"]); st = R.ResearchStore(cls.d.root)
        cls.pj = P.create(cls.d, name="account currency (fictional)", question="q", cutoff="2026-12-31")
        cls.cal = cal([acct("ops", "10", ["debt"], currency="CAD")], [pay("PAY", "7", "2027-01-20")])
        cls.c = PC.save(cls.d, cls.cal, name="cal-ccy", project=cls.pj["id"])
        P.add_member(cls.d, st.get(cls.pj["id"]), {"kind": "SCHEDULE", "id": cls.c["id"], "rev": cls.c["revision"], "label": "cal-ccy"})
        alt = {"schema": "yuclaw.financing-alternative/1", "fictional": True, "money_unit": "USD", "share_unit": "shares", "price_unit": "USD per share", "kind": "DEBT", "label": "Debt draw (fictional)",
               "terms": {k: {"value": v, "origin": "ASSUMPTION"} for k, v in {"amount": "1", "fees": "0", "availability_date": "2027-01-15", "borrower": E, "receiving_account": "ops",
                                                                             "maturity": "2028-03-01", "coupon_basis": "STATED_CASH_EVENTS", "cash_interest_events": [], "paying_use": "debt"}.items()}}
        cls.alt = FN.save(cls.d, alt, project=cls.pj["id"], name="Debt draw (fictional)")
        cls.digest = st.get(cls.c["id"])["record_digest"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def q(self, lang, **kw):
        return {"pid": [self.pj["id"]], "lang": [lang]} | {k: [v] for k, v in kw.items()}

    @staticmethod
    def page(r):
        return r.decode() if isinstance(r, bytes) else (r[1].decode() if isinstance(r, tuple) and isinstance(r[1], bytes) else r[1] if isinstance(r, tuple) else r)

    def test_library_response(self):
        r = PC.run(copy.deepcopy(self.cal))
        self.assertEqual(r["account_currency_not_converted"]["accounts"], [{"account": "ops", "currency": "CAD", "opening": "10"}])
        self.assertEqual((r["status"], r["worst"]["slack"]), ("HOLDS", "3"))
        u = copy.deepcopy(self.cal); u["accounts"][0].pop("currency")
        self.assertNotIn("account_currency_not_converted", PC.run(u)); self.assertEqual(PC.run(u)["result"]["result_digest"], r["result"]["result_digest"])

    def test_trace_recovery_pages(self):
        from v9.delta import financing_view as FV
        for lang, w in (("en", "The answer may be wrong"), ("fr", "La réponse peut être fausse")):
            for fn, kw in ((FV.v_trace, {"sc": self.c["id"]}), (FV.v_recovery, {"sc": self.c["id"], "opts": self.alt["id"]})):
                h = self.page(fn(self.d, lang, self.q(lang, **kw), "x"))
                self.assertIn('data-account-currency-not-converted="ops"', h, fn.__name__); self.assertIn(w, h)

    def test_brief_page_and_exports(self):
        from v9.delta import financing as FN, financing_view as FV, research as R
        st = R.ResearchStore(self.d.root)
        cmp_ = FN.save_comparison(self.d, st.get(self.c["id"]), [st.get(self.alt["id"])], question="fictional", name="cmp", project=self.pj["id"])
        dg = st.get(cmp_["id"])["record_digest"]
        for lang, w in (("en", "The answer may be wrong"), ("fr", "La réponse peut être fausse")):
            h = self.page(FV.v_brief(self.d, lang, self.q(lang, cmp=cmp_["id"]), "x"))
            self.assertIn('data-account-currency-not-converted="ops"', h); self.assertIn(w, h)
            body, _ct, _fn = FV.brief_export(self.d, self.q(lang, cmp=cmp_["id"]), "html")
            self.assertIn('data-account-currency-not-converted="ops"', body.decode()); self.assertIn(w, body.decode())
        js = json.loads(FV.brief_export(self.d, self.q("en", cmp=cmp_["id"]), "json")[0])
        self.assertEqual(js["read_time"]["calendar_input_notes"][0]["account_currency_not_converted"][0]["code"], "ACCOUNT_CURRENCY_NOT_CONVERTED")
        self.assertEqual(st.get(cmp_["id"])["record_digest"], dg)

    def test_plan_and_batch_pages(self):
        from v9.delta import project_view2 as PV2, research as R, rproject as P, workplan as WP
        st = R.ResearchStore(self.d.root); rec = st.get(self.pj["id"])
        b = copy.deepcopy(rec["body"]); b["batch_draft"] = [{"id": "r1", "target": self.c["id"], "item": "PAY", "field": "amount", "new": "8", "source": None, "period": None}]
        P.revise(self.d, rec, b)
        wp = WP.save(self.d, WP.add_task(WP.blank(self.pj["id"], {"id": self.c["id"], "rev": self.c["revision"]}), field="PAY amount", document="fictional", affects="PAY"))
        P.add_member(self.d, st.get(self.pj["id"]), {"kind": "WORKPLAN", "id": wp["id"], "rev": wp["revision"], "label": "plan"})
        for lang, w in (("en", "The answer may be wrong"), ("fr", "La réponse peut être fausse")):
            h = self.page(PV2.v_batch(self.d, lang, self.q(lang), "x"))
            self.assertIn('data-account-currency-not-converted="ops"', h); self.assertIn(w, h)
            h = self.page(PV2.v_plan(self.d, lang, self.q(lang), "x"))
            self.assertIn('data-account-currency-not-converted="ops"', h); self.assertIn(w, h)
        self.assertEqual(st.get(self.c["id"])["record_digest"], self.digest)

if __name__ == "__main__":
    unittest.main()
