"""X-EXPORT-01 (owner-approved 2026-12-02; fictional practice desks only). The values-only research workbook (/thesis/export?kind=xlsx) of a
question with a dated payment-date check carries a 'Dated receipts' sheet: every receipt of that check with its amount, assumed date,
occurrence, origin, reference and note as entered; for a DERIVED receipt both operands, the exact subtraction and the source flow period kept
apart from the assumed receipt date; the same-day order; the research-draft notice. Text only: no formula, hyperlink or private path.
Questions without a dated check get no new sheet. The export writes nothing to the workspace."""
import hashlib
import io
import pathlib
import tempfile
import unittest

from openpyxl import load_workbook

from v9.delta import authoring as A, srcrev as SR, thesis as T, thesis_export as XP, thesis_view as TV
from test_v10_r0330 import bridge, desk_with, form


def wb_of(d, tid, v, lang="en"):
    body, ct, fn = TV.export(d, lang, "ZZDV", {"tid": [tid], "v": [str(v)], "kind": ["xlsx"]})
    return load_workbook(io.BytesIO(body)), body


def rows(wb, lang="en"):
    ws = wb[XP.RECEIPTS_SHEET[lang]]
    return [[("" if c is None else str(c)) for c in r] for r in ws.iter_rows(values_only=True)]


def save(d, f):
    b = A.build(d, "ZZDV", f); assert b["problems"] == [], b["problems"]
    return A.save(d, "ZZDV", dict(f, dv_tok=A.derived_token(b["spec"]) or ""))


def tree(p):
    h = hashlib.sha256()
    for f in sorted(pathlib.Path(p).rglob("*")):
        if f.is_file():
            h.update(str(f.relative_to(p)).encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


class ExportReceipts(unittest.TestCase):
    def test_derived_receipt_explains_minus_two_and_versions_do_not_mix(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1')
            q1 = save(d, form(case, "BR-1@1"))
            pv = SR.preview_document(d, s["r0"], s["r1"], project=rec["id"]); SR.save(d, pv, project=rec["id"]); new = A.derived_status(d, "BR-1@1")["successors"][0]["ref"]
            save(d, form(case, new, tid=q1["tid"], v=str(q1["version"])))
            before = tree(d.root)
            wb1, _ = wb_of(d, q1["tid"], 1); r1 = rows(wb1); txt1 = "\n".join(" | ".join(r) for r in r1)
            res = [list(r) for r in wb1["Result by year"].iter_rows(values_only=True) if r and isinstance(r[0], str) and "@" in r[0]]
            self.assertEqual(res, [["2027@2027-01-02", -2, -2, False]])                                    # existing meaning preserved
            self.assertIn("132 − 84 = 48", txt1); self.assertIn("paid on the due date: 48", txt1); self.assertIn("unpaid then: 2", txt1); self.assertIn("BR-1@1", txt1)
            self.assertIn("2026-07-01 – 2026-09-30", txt1); self.assertIn("2027-01-01", txt1)                  # source flow period and assumed receipt date both present, apart
            self.assertIn("fictional: assume the Q3 flow is received again", txt1); self.assertIn("AI-drafted, unreviewed", txt1)
            self.assertNotIn("138", txt1); self.assertNotIn(new, txt1)                                         # no stale receipt from v2
            wb2, _ = wb_of(d, q1["tid"], 2); txt2 = "\n".join(" | ".join(r) for r in rows(wb2))
            self.assertIn("138 − 84 = 54", txt2); self.assertIn(new, txt2); self.assertNotIn("132 − 84 = 48", txt2); self.assertNotIn("BR-1@1", txt2)
            self.assertEqual(before, tree(d.root))                                                              # export writes nothing

    def test_multiple_ordinary_late_and_same_day_order(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1')
            f = form(case, "BR-1@1", rc_2_label="Customer top-up", rc_2_amount="5", rc_2_when="DATE", rc_2_date="2027-01-02", rc_2_occ="ASSUMED", rc_2_origin="CUSTOMER_INPUT", rc_2_note="fictional top-up",
                     rc_3_label="Late inflow", rc_3_amount="10", rc_3_when="DATE", rc_3_date="2027-01-03", rc_3_occ="ASSUMED", rc_3_origin="ASSUMPTION", rc_3_note="fictional late inflow",
                     ed_1_earlier="R2", ed_1_later="PAY", ed_1_basis="ASSUMPTION", ed_1_note="fictional: top-up settles first")
            q = save(d, f); spec = TV.store_for(d).get(q["tid"])["spec"]
            wb, _ = wb_of(d, q["tid"], q["version"]); r = rows(wb); txt = "\n".join(" | ".join(x) for x in r)
            h = next(i for i, x in enumerate(r) if x and x[0] == "Receipt" and len(x) > 10 and x[1] == "Label"); tbl = []
            for x in r[h + 1:]:
                if not any(x):
                    break
                tbl.append(x)
            got = {x[0]: x for x in tbl}; self.assertEqual(sorted(got), ["R1", "R2", "R3"])
            for rc in spec["checkpoints"][0]["receipts"]:                                                       # each receipt matches the saved version exactly
                self.assertEqual((got[rc["id"]][2], got[rc["id"]][4], got[rc["id"]][9]), (str(int(float(rc["amount"]))) if rc["amount"].isdigit() else rc["amount"], rc["date"], rc["note"]))
            self.assertIn("after the due date", got["R3"][10]); self.assertIn("counted before the due date", got["R1"][10])
            self.assertIn("R2 → PAY", txt); self.assertIn("fictional: top-up settles first", txt); self.assertIn("paid in full when due", txt)

    def test_french_values_identical_and_notes_verbatim(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1'); q = save(d, form(case, "BR-1@1"))
            en, fr = rows(wb_of(d, q["tid"], 1)[0], "en"), rows(wb_of(d, q["tid"], 1, "fr")[0], "fr")
            import re
            V_ = re.compile(r"-?\d+(\.\d+)?|\d{4}-\d{2}-\d{2}( – \d{4}-\d{2}-\d{2})?|R\d+|BR-\d+@\d+|[0-9a-f]{64}|\d+ − \d+ = \d+|\d+/\d+/\d+|\d{4}@\d{4}-\d{2}-\d{2}|Q-\S+ v\d+ \(spec [0-9a-f]+\)|USD units|USD units / USD|https?://\S+")
            pick = lambda rr: [[c for c in x if c and V_.fullmatch(c)] for x in rr]
            self.assertEqual(pick(en), pick(fr)); fr_txt = "\n".join(" | ".join(x) for x in fr)
            self.assertIn("fictional: assume the Q3 flow is received again", fr_txt)                            # the note is not machine-translated
            self.assertIn("DÉRIVÉ", fr_txt); self.assertIn("HYPOTHÈSE", fr_txt); self.assertIn("payé à l'échéance : 48", fr_txt)
            self.assertEqual(wb_of(d, q["tid"], 1, "fr")[0][XP.RECEIPTS_SHEET["fr"]].sheet_state, "visible")

    def test_hostile_text_stays_text(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1')
            q = save(d, form(case, "BR-1@1", rc_1_label='+cmd|" /C calc"!A0', rc_1_note='=HYPERLINK("http://canary.invalid/x","click")'))
            wb, body = wb_of(d, q["tid"], 1); ws = wb[XP.RECEIPTS_SHEET["en"]]
            cells = [c for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.lstrip().startswith(("=", "+", "@", "-"))]
            self.assertTrue(cells); self.assertTrue(all(c.data_type == "s" and c.quotePrefix for c in cells))
            self.assertEqual(sum(len(w._hyperlinks) for w in wb), 0); self.assertNotIn(b"externalLink", body); self.assertNotIn(b"/tmp/", body); self.assertNotIn(b"/home/", body)

    def test_questions_without_a_dated_check_are_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t)
            wb, _ = wb_of(d, "ZZDV-T1", 1)
            self.assertEqual(wb.sheetnames, ["Condition", "Assumptions", "Result by year", "Tested domain", "Minimal change sets", "Next evidence"])

    def test_support_status_uses_existing_labels_only(self):
        spec = {"entity": "ZZDV", "unit": "USD units", "currency": "USD", "version": 1, "spec_digest": "0" * 64}
        res = {"base": {"periods": [], "checkpoints": [{"id": "2027@2027-01-02", "margin": "-30", "holds": False, "dated": {"due_date": "2027-01-02", "due": "50", "opening": "20", "state": "SHORT_WHEN_DUE", "paid_at_due": "20", "unpaid_at_due": "30",
               "receipts": [{"id": "R1", "amount": "10", "date": "2027-01-03", "date_status": "KNOWN", "occurrence": "RECEIVED", "origin": "SOURCE", "ref": "CC-9@1", "note": "", "status": "AFTER_DUE_DATE"}], "order": {"stated": "UNKNOWN", "orders_tested": ["PAYMENTS_FIRST", "RECEIPTS_FIRST"]}}}]}}
        from openpyxl import Workbook
        wb = Workbook(); from v9.delta import export as EX
        XP._receipts_sheet(wb, EX._put, spec, res, "en", {"tid": "Q-X-1", "version": 1}, {"R1": "MISSING"}, None)
        txt = "\n".join(" | ".join("" if c is None else str(c) for c in r) for r in wb[XP.RECEIPTS_SHEET["en"]].iter_rows(values_only=True))
        self.assertIn("missing source context", txt); self.assertIn("CC-9@1", txt); self.assertNotIn("DERIVED", txt.replace("Derived receipts", ""))


class OrderAndTextX01B(unittest.TestCase):
    """X-EXPORT-01b: CODEX-XEXPORT-ORDER-01 (cash available when the payment was processed, per tested order) and CODEX-XEXPORT-TEXT-02 (typed text).
    Expected figures are stated by hand from the scenario, not computed with the exporter."""
    def saved(self, opening, receipts, ordering):
        from types import SimpleNamespace
        from v9.delta import thesis_fixtures as TF
        t = tempfile.mkdtemp(); desk = SimpleNamespace(root=pathlib.Path(t)); st = TV.store_for(desk); case = TF.fixture_case(two_periods=False); st.save_case(case)
        s_ = TF.fixture_spec(case); s_["base"]["opening_usable_cash"] = opening; s_["domain"] = {"axes": []}; s_["alternatives"] = []; s_["unknowns"] = []; s_["question"] = {"en": "x", "fr": "x"}
        s_["checkpoints"] = [{"id": "P1@2027-01-02", "date": "2027-01-02", "period": "P1", "period_bounds": ["2027-01-01", "2027-12-31"], "profiles": [{"name": "zero", "fractions": {k: "0" for k in ("oc", "cx", "it", "dist")}}],
                              "dated_payments": [{"amount": "50", "label": "pay"}], "receipts": receipts, "ordering": {"semantics": T.ORDER_SEMANTICS, **ordering}}]
        T.validate(s_, case); st.save(s_, thesis_id="Q-FICT-1"); return desk

    def table(self, desk, lang="en"):
        body, _, _ = TV.export(desk, lang, "FICT", {"tid": ["Q-FICT-1"], "v": ["1"], "kind": ["xlsx"]}); ws = load_workbook(io.BytesIO(body))[XP.RECEIPTS_SHEET[lang]]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]; L = XP.RX[lang]; h = next(i for i, r in enumerate(rows) if r and r[0] == L["h_av"][0])
        tbl = {}
        for r in rows[h + 1:]:
            if not r or r[0] in (None, L["explain"], L["order"]):
                break
            tbl[r[1]] = (str(r[2]), str(r[5]), str(r[6]))
        return tbl, [r[1] for r in rows if r and r[0] == L["explain"]], ws

    rc = staticmethod(lambda rid, amt, date, note="fictional": {"id": rid, "label": rid, "amount": amt, "date": date, "date_status": "KNOWN", "occurrence": "ASSUMED", "origin": "ASSUMPTION", "ref": None, "note": note})

    def test_payment_first_30_50_20_both_languages(self):
        desk = self.saved("30", [self.rc("R1", "20", "2027-01-02")], {"same_day": "PAYMENTS_FIRST", "basis": "ASSUMPTION", "note": "fictional"})
        for lang in ("en", "fr"):
            tbl, expl, _ = self.table(desk, lang)
            self.assertEqual(tbl, {"PAY→R1": ("30", "30", "20")}); self.assertIn("30", expl[0]); self.assertNotIn("50 available", expl[0]); self.assertNotIn("50 disponibles", expl[0])

    def test_differing_availability_same_paid(self):
        desk = self.saved("60", [self.rc("R1", "20", "2027-01-02")], {"same_day": "UNKNOWN"})
        tbl, expl, _ = self.table(desk)
        self.assertEqual(tbl, {"PAY→R1": ("60", "50", "0"), "R1→PAY": ("80", "50", "0")}); self.assertIn("(60 to 80)", expl[0])

    def test_typed_text_and_numbers(self):
        desk = self.saved("30", [self.rc("R1", "20", "2027-01-01", note="1.2300"), self.rc("R2", "1", "2027-01-01", note="0"), self.rc("R3", "1", "2027-01-01", note="-0"), self.rc("R4", "12345678901234567.25", "2027-01-01", note="0012")], {"same_day": "UNKNOWN"})
        for lang in ("en", "fr"):
            _, _, ws = self.table(desk, lang); h = next(r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value == XP.RX[lang]["h_rc"][0] and ws.cell(r, 2).value == XP.RX[lang]["h_rc"][1])
            got = {ws.cell(r, 1).value: (ws.cell(r, 10).value, ws.cell(r, 10).data_type, ws.cell(r, 3).value, ws.cell(r, 3).data_type) for r in range(h + 1, h + 5)}
            self.assertEqual({k: v[:2] for k, v in got.items()}, {"R1": ("1.2300", "s"), "R2": ("0", "s"), "R3": ("-0", "s"), "R4": ("0012", "s")})
            self.assertEqual(got["R1"][3], "n"); self.assertEqual((got["R4"][2], got["R4"][3]), ("12345678901234567.25", "s"))
            self.assertTrue(ws.cell(h, 1).alignment.wrap_text); self.assertGreaterEqual(ws.column_dimensions["J"].width, 30)

    def test_incomplete_enumeration_and_not_derivable(self):
        from unittest import mock
        from v9.delta import fplan as F
        d = {"opening": "30", "due": "50", "due_date": "2027-01-02", "result_digest": "x", "plan": {"p": 1}, "receipts": [{"id": "R1", "amount": "20", "status": "SAME_DAY_AS_PAYMENT"}],
             "scenarios": [{"order": "PAYMENTS_FIRST", "paid": "30", "unpaid": "20", "cash_after_payment": "5"}]}                       # inconsistent on purpose: 30 + 5 != 30
        with mock.patch.object(F, "run", return_value={"result_digest": "x", "interleavings": [{"date": "2027-01-02", "untested_edge_consistent": 3, "orders": []}]}):
            av = XP._availability(d)
        self.assertEqual(av["untested"], 3); self.assertIsNone(av["rows"][0]["avail"]); self.assertFalse(av["ok"])


if __name__ == "__main__":
    unittest.main()
