"""R03-29 (fictional practice desks only).
W01 stated same-day order in the payment-date question: the dated plan engine's existing named orders and [later, earlier] edges with
their provenance; pass / fail / order-dependent / incomplete are distinct; unknown events, cycles, cross-date edges and contradictions are
refused on the server before anything is saved (R0329-ORDER-01: short under every tested order is a failure, not 'unresolved')."""
import copy
import html
import pathlib
import tempfile
import unittest

from v9.delta import authoring as A, desk as K, practice as PR, question_view as QV, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal


def U(b):
    return html.unescape(b.decode() if isinstance(b, bytes) else b)


def desk_with(tmp, opening="30", due="50"):
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); st = TV.store_for(d); TK = "ZZSD"
    case = dict(PR._case(TK, opening=opening, obligation="0", ccy="USD", ev={"ob": [], "cash": None}),
                obligations=[{"key": "due", "kind": "scheduled", "label": {"en": "Payment due", "fr": "Paiement exigible"}, "opening_principal": due, "schedule": {"2027": due}, "maturity": {"dates": {"2027": "2027-01-02"}, "status": "STATED"}, "basis": "fictional"}])
    case["entity"] = TK; case["unit"] = "USD units; shares"; case["accounts"][0]["opening"] = {"value": opening, "date": "2026-12-31"}
    case["shares"] = {"observations": [], "baseline": {"value": "100", "what": "fictional"}}
    spec = PR._spec(TK, case, ccy="USD", opening=opening, inflow="0"); spec["unit"] = "USD units"; spec["spec_digest"] = T.spec_digest(spec)
    T.validate(spec, case); st.save_case(case); st.save(spec, thesis_id=f"{TK}-T1", note=PR.LABEL)
    return d, TK, case


def form(case, **kw):
    f = {k: "" for k in QV.FIELDS}
    f.update({"company": "ZZSD", "case": w.digest(case), "base": "ZZSD-T1.v1", "tpl": "OBLIGATION", "obl": "due|2027", "op": ">=", "thr": "0", "name": "Same-day order (fictional)",
              "rc_1_label": "R1 (fictional)", "rc_1_amount": "20", "rc_1_when": "DATE", "rc_1_date": "2027-01-02", "rc_1_occ": "ASSUMED", "rc_1_origin": "CUSTOMER_INPUT", "rc_1_note": "fictional"})
    f.update(kw); return f


ASSUMED = lambda o: {"sd_order": o, "sd_basis": "ASSUMPTION", "sd_note": "fictional assumption"}


class SameDayOrder(unittest.TestCase):
    def dated(self, d, tk, f):
        b = A.build(d, tk, f); self.assertEqual(b["problems"], [], f); T.validate(b["spec"], b["case"])
        ev = T.evaluate(b["spec"], b["case"], T.engine_assumptions(b["spec"])); return ev, ev["checkpoints"][0]["dated"], b["spec"]

    def test_disclosed_controls(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = desk_with(t)
            ev, dc, _ = self.dated(d, tk, form(case, **ASSUMED("RECEIPTS_FIRST"))); self.assertEqual((dc["state"], dc["paid_at_due"], dc["unpaid_at_due"]), ("PAID_WHEN_DUE", "50", "0"))
            self.assertEqual(dc["order"]["orders_tested"], ["RECEIPTS_FIRST"]); self.assertEqual(ev["status"], T.HOLDS)
            ev, dc, _ = self.dated(d, tk, form(case, **ASSUMED("PAYMENTS_FIRST"))); self.assertEqual((dc["state"], dc["paid_at_due"], dc["unpaid_at_due"]), ("SHORT_WHEN_DUE", "30", "20"))
            ev, dc, _ = self.dated(d, tk, form(case)); self.assertEqual(dc["state"], "UNRESOLVED_SAME_DAY_ORDER"); self.assertIn("settle before or after", dc["order"]["resolves_when"])
            self.assertEqual(sorted((x["order"], x["paid"], x["unpaid"]) for x in dc["order"]["outcomes_by_order"]), [("PAYMENTS_FIRST", "30", "20"), ("RECEIPTS_FIRST", "50", "0")]); self.assertEqual(ev["status"], T.UNRESOLVED)
            ev, dc, _ = self.dated(d, tk, form(case, ed_1_later="PAY", ed_1_earlier="R1", ed_1_basis="ASSUMPTION", ed_1_note="fictional: R1 settles first"))
            self.assertEqual((dc["state"], dc["paid_at_due"]), ("PAID_WHEN_DUE", "50")); self.assertIn("PAYMENTS_FIRST", dc["order"]["orders_excluded"])
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = desk_with(t, opening="50"); ev, dc, _ = self.dated(d, tk, form(case)); self.assertEqual((dc["state"], dc["unpaid_range"]), ("PAID_WHEN_DUE", ["0", "0"]))
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = desk_with(t, opening="20"); ev, dc, _ = self.dated(d, tk, form(case))
            self.assertEqual((dc["state"], dc["unpaid_range"], dc["unpaid_depends_on_order"]), ("SHORT_WHEN_DUE", ["10", "30"], True)); self.assertEqual(ev["status"], T.FAILS)   # R0329-ORDER-01

    def test_refusals_before_save(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = desk_with(t); n0 = len(TV.store_for(d).ids())
            for kw, code in (({"ed_1_later": "PAY", "ed_1_earlier": "R9", "ed_1_note": "x"}, "ORDER_UNKNOWN_EVENT"),
                             ({"ed_1_later": "PAY", "ed_1_earlier": "R1", "ed_1_note": "x", "ed_2_later": "R1", "ed_2_earlier": "PAY", "ed_2_note": "x"}, "FPLAN_ORDER_CYCLE"),
                             ({"rc_1_date": "2027-01-01", "ed_1_later": "PAY", "ed_1_earlier": "R1", "ed_1_note": "x"}, "FPLAN_ORDER_CROSS_DATE"),
                             ({**ASSUMED("PAYMENTS_FIRST"), "ed_1_later": "PAY", "ed_1_earlier": "R1", "ed_1_note": "x"}, "FPLAN_ORDER_CONTRADICTION"),
                             ({"rc_1_when": "UNKNOWN", "rc_1_date": "", "ed_1_later": "PAY", "ed_1_earlier": "R1", "ed_1_note": "x"}, "ORDER_DATE_UNKNOWN"),
                             ({"sd_order": "RECEIPTS_FIRST", "sd_basis": "SOURCE", "sd_ref": "CC-99@1"}, "ORDER_SOURCE"), ({"sd_order": "RECEIPTS_FIRST", "sd_basis": "ASSUMPTION"}, "ORDER_NOTE"),
                             ({"ed_1_later": "PAY", "ed_1_earlier": "PAY", "ed_1_note": "x"}, "ORDER_SELF"), ({"sd_order": "SOMETIMES"}, "ORDER")):
                b = A.build(d, tk, form(case, **kw)); self.assertIsNone(b["spec"], kw); self.assertIn(code, [p_["code"] for p_ in b["problems"]], kw)
                with self.assertRaises(DeltaRefusal):
                    A.save(d, tk, form(case, **kw))
            self.assertEqual(len(TV.store_for(d).ids()), n0)

    def test_engine_validation_refuses_an_unsupported_order_semantic(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = desk_with(t); b = A.build(d, tk, form(case, **ASSUMED("RECEIPTS_FIRST"))); sp = copy.deepcopy(b["spec"]); sp["checkpoints"][0]["ordering"]["semantics"] = "yuclaw.thesis.same-day-order/9"
            with self.assertRaises(DeltaRefusal):
                T.validate(sp, b["case"])

    def test_reopen_language_and_page(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = desk_with(t)
            r = A.save(d, tk, form(case, ed_1_later="PAY", ed_1_earlier="R1", ed_1_basis="ASSUMPTION", ed_1_note="fictional: R1 settles first"))
            r2 = A.save(d, tk, form(case, ed_1_later="PAY", ed_1_earlier="R1", ed_1_basis="ASSUMPTION", ed_1_note="fictional: R1 settles first"))     # idempotent content: a new draft id, same result
            for lang in ("en", "fr"):
                h = U(QV.v_question(d, lang, {"company": [tk], "tid": [r["tid"]], "v": ["1"]}, csrf="c"))
                self.assertIn('name="ed_1_note" value="fictional: R1 settles first"', h); self.assertIn('data-dated-state="PAID_WHEN_DUE"', h)
                self.assertIn("data-order-stated=", h)
                h = U(TV.v_thesis(d, lang, tk, {"tid": [r["tid"]], "v": ["1"]}, csrf="c")); self.assertIn('data-order-edge="R1:PAY:ASSUMPTION"', h)
                q = {k: [v] for k, v in form(case, **ASSUMED("PAYMENTS_FIRST")).items() if v}; q["company"] = [tk]
                h = U(QV.v_question(d, lang, dict(q, tid=[r["tid"]], v=["1"]), csrf="c")); self.assertIn('data-rev-new="SHORT_WHEN_DUE:20"', h); self.assertIn('data-rev-old="PAID_WHEN_DUE:0"', h)
            try:
                K.LANG_PATH.cur = "/question"; kept = K.keep({"sd_order": ["RECEIPTS_FIRST"], "sd_basis": ["ASSUMPTION"], "sd_note": ["n"], "ed_1_later": ["PAY"], "ed_1_earlier": ["R1"], "ed_1_basis": ["SOURCE"], "ed_1_ref": ["CC-1@1"]})
                self.assertEqual(set(kept), {"sd_order", "sd_basis", "sd_note", "ed_1_later", "ed_1_earlier", "ed_1_basis", "ed_1_ref"})
            finally:
                K.LANG_PATH.cur = None

    def test_brief_carries_order_and_provenance(self):
        from v9.delta import research_brief as RB
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = desk_with(t, opening="20"); r = A.save(d, tk, form(case))
            sp = TV.store_for(d).get(r["tid"], 1)["spec"]; b = RB.compose(sp, TV.store_for(d).case(sp["case"]["digest"]), thesis_id=r["tid"], thesis_version=1)
            c = {x["id"]: x for x in b["claims"]}
            self.assertEqual(c["payment_date"]["value"]["unpaid_range"], ["10", "30"]); self.assertIn("same_day_order", c); self.assertIn("not stated", c["same_day_order"]["en"]); self.assertIn("non indiqué", c["same_day_order"]["fr"])

    def test_questions_without_order_keep_their_r0328_meaning(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = desk_with(t, opening="40", due="60"); ev, dc, sp = self.dated(d, tk, form(case))
            self.assertNotIn("ordering", sp["checkpoints"][0]); self.assertEqual((dc["state"], dc["paid_at_due"], dc["unpaid_at_due"]), ("UNRESOLVED_SAME_DAY_ORDER", "40", "20"))


if __name__ == "__main__":
    unittest.main()
