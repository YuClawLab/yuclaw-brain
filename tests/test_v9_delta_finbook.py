"""Organized financing workbook: eight sheets, protection, names, literal-vs-formula agreement after LibreOffice
recalculation, and a customer edit of the yellow cells reproducing a fresh Python run."""
import io
import pathlib
import shutil
import tempfile
import unittest

from decimal import Decimal as D

from openpyxl import load_workbook

from v9.delta import finbook, fixtures, workspace as w
from test_v9_delta_workspace import CIFR, OPS


MULTI = dict(CIFR, obligations=[dict(CIFR["obligations"][0], key="s1"), dict(CIFR["obligations"][0], key="s2", label={"en": "second scheduled issue"})])   # several scheduled obligations


class Workbook(unittest.TestCase):
    def test_structure_protection_and_names(self):
        wb = load_workbook(io.BytesIO(finbook.financing_workbook(CIFR, w.run(CIFR, OPS), before=w.run(CIFR, {}), scenario_name="t")))
        self.assertEqual(tuple(wb.sheetnames), finbook.SHEETS)
        self.assertTrue(all(wb[n].protection.sheet for n in finbook.SHEETS))
        for n in ("capex_2028", "put_notes2032", "due_2030", "shr_2031plus", "base_shares", "opening_cash"):
            self.assertIn(n, wb.defined_names, n)
        asm = wb["Assumptions"]
        unlocked = [c.coordinate for row in asm.iter_rows() for c in row if c.protection.locked is False]
        self.assertTrue(unlocked and all(c.startswith("B") for c in unlocked))

    def test_formula_injection_in_labels_is_neutralized(self):
        bad = dict(CIFR, obligations=[dict(CIFR["obligations"][0], label={"en": "=HYPERLINK(\"http://x\")"})] + CIFR["obligations"][1:])
        wb = load_workbook(io.BytesIO(finbook.financing_workbook(bad, w.run(bad, {}))))
        hits = [c for row in wb["Obligations"].iter_rows() for c in row if isinstance(c.value, str) and "HYPERLINK" in c.value]
        self.assertTrue(hits); self.assertTrue(all(c.data_type == "s" and c.column == 1 for c in hits))       # stored as text, never a formula

    @unittest.skipUnless(shutil.which("soffice"), "LibreOffice not installed")
    def test_recalculation_matches_and_customer_edit_reproduces_python(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            for i, (case, a) in enumerate(((CIFR, {}), (CIFR, OPS | {"window_start": "2028", "share_price": "20", "option_exercised": True, "opening_usable_cash": "100", "target_per_share": "0.5",
                                                                     "issues": {"notes2032": {"put_fraction": "0.5", "convert_fraction": "0.3", "share_settled_fraction": "0.5", "conversion_year": "2030"}}}),
                                           (fixtures.financing_case(), fixtures.EXPANSION_SCENARIO),
                                           (MULTI, {"additional_principal": {"2027": "100"}}))):
                r = finbook.recalc_check(finbook.financing_workbook(case, w.run(case, a)), d / f"c{i}")
                self.assertEqual(r["status"], "PASS", r)
            # customer edits capex 2028 and the 2032 put fraction in the workbook; LibreOffice recalculates
            src = finbook.financing_workbook(CIFR, w.run(CIFR, OPS)); wb = load_workbook(io.BytesIO(src)); asm = wb["Assumptions"]
            def cell(n):
                ref = wb.defined_names[n].attr_text.split("!")[1].replace("$", ""); return asm[ref]
            cell("capex_2028").value = 800; wb.save(d / "edited.xlsx")
            edited = (d / "edited.xlsx").read_bytes()
            fresh = finbook.financing_workbook(CIFR, w.run(CIFR, OPS | {"capex": dict(OPS["capex"], **{"2028": "800"})}))
            # same layout: graft the fresh literal column onto the edited workbook and re-check
            we, wf_ = load_workbook(io.BytesIO(edited)), load_workbook(io.BytesIO(fresh))
            for n in ("Obligations", "Shares", "Cash bridge"):
                for row in wf_[n].iter_rows(min_row=2):
                    we[n].cell(row=row[0].row, column=3).value = row[2].value
            for n in we.sheetnames:
                we[n].protection.sheet = False
            buf = io.BytesIO(); we.save(buf)
            r = finbook.recalc_check(buf.getvalue(), d / "edit")
            self.assertEqual(r["status"], "PASS", r)


if __name__ == "__main__":
    unittest.main()


class AccountsWorkbook(unittest.TestCase):
    @unittest.skipUnless(shutil.which("soffice"), "LibreOffice not installed")
    def test_account_formulas_recalculate_and_match_hand_arithmetic(self):
        from test_v9_delta_workspace import Funding
        a = Funding.BASE | {"eligible_project_capex": {"2028": "450", "2029": "9999"}, "project_release": {"2028": "600", "2029": "300"},
                            "debt_service_release": {"2030": "100"}, "transfers": [{"year": "2029", "from": "proj", "to": "ops", "amount": "50"}]}
        res = w.run(Funding.CASE, a)
        with tempfile.TemporaryDirectory() as d:
            x = finbook.financing_workbook(Funding.CASE, res, lang="fr"); r = finbook.recalc_check(x, pathlib.Path(d) / "acc")
            self.assertEqual(r["status"], "PASS", r)
            vals = {row[0].value: row[1].value for row in load_workbook(pathlib.Path(d) / "acc" / "recalc" / "book.xlsx", data_only=True)["Cash bridge"].iter_rows(min_row=2) if row[0].value}
            k = next(k for k in vals if str(k).startswith("2029 Trésorerie de clôture disponible"))
            hand = D(500) + (D(1100) - 600 - D("294.69175") - D("296.291") + 450) + (D(1300) - 500 - D("294.69175") - D("300.978") + 300 + 50)
            self.assertAlmostEqual(vals[k], float(hand), places=6)


class ContractAccountsWorkbook(unittest.TestCase):
    @unittest.skipUnless(shutil.which("soffice"), "LibreOffice not installed")
    def test_multi_account_contract_case_recalculates(self):
        from test_v9_delta_workspace import ContractFunding
        a = ContractFunding.BASE | {"eligible_project_capex": {"proj_bp": {"2028": "450", "2029": "500"}}, "project_release": {"proj_bp": {"2028": "600", "2029": "300"}},
                                    "debt_service_release": {"ds_cc": {"2030": "10000"}}, "issues": {"notes2032": {"put_fraction": "1"}}}
        res = w.run(ContractFunding.CASE, a)
        with tempfile.TemporaryDirectory() as d:
            r = finbook.recalc_check(finbook.financing_workbook(ContractFunding.CASE, res, lang="en"), pathlib.Path(d) / "mc")
            self.assertEqual(r["status"], "PASS", r)
