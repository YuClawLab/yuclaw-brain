"""R03-44 ye (order §11): 7 CAD at 1.6 CAD per USD is 4.375 USD before presentation rounding; against a 4.38 USD payment it FAILS, short
0.005 (never rounded to 4.38 first, which would HOLD). Checked on the direct quote (from_per_to 1.6) and the inverse quote (to_per_from
0.625) on the library run, the calendar page (EN/FR), the stored checkpoint result, the project export rows, and the package replay.
Worker check (Claude), not independent. FICTIONAL. A guard of existing behaviour (passes on cb0937ea too; evidence
ye/observed/FX4375_*.json, the same on the installed R03-43C). Expected values: ye/EXPECTED/EXPECTED_SHARES_FX_UNITS_R03_44.json."""
import pathlib
import re
import tempfile
import unittest
from fractions import Fraction

from v9.delta import desk as K, paycal as PC, pcheck as CK, ppackage as PP, practice as PR, project_view2 as PV2, research as R, rproject as P


def cal(item, due):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL 7 CAD", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
            "items": [item, {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": due, "use": "debt", "date": "2027-01-20", "label": "pay"}]}


def rc(rate, conv):
    return {"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": "7", "account": "ops", "date": "2027-01-10", "label": "rc", "currency": "CAD", "fx": {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}}


QUOTES = {"direct": rc("1.6", "from_per_to"), "inverse": rc("0.625", "to_per_from")}
USD = Fraction(7) / Fraction(16, 10)


class SevenCad(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(USD, Fraction(35, 8)); self.assertEqual(Fraction(438, 100) - USD, Fraction(1, 200)); self.assertEqual(Fraction(7) * Fraction(5, 8), USD)

    def test_library_verdicts_without_premature_rounding(self):
        for name, item in QUOTES.items():
            for due, status, slack in (("4.38", "FAILS", "-0.005"), ("4.375", "HOLDS", "0"), ("4.37", "HOLDS", "0.005"), ("4.375001", "FAILS", "-0.000001")):
                with self.subTest(name=name, due=due):
                    r = PC.run(cal(item, due))
                    self.assertEqual((r["status"], r["worst"]["slack"]), (status, slack))
                    self.assertEqual([e["amount"] for e in r["expansion"]["events"] if e["kind"] == "receipt"], ["4.375"])

    def test_saved_page_checkpoint_export_package(self):
        for name, item in QUOTES.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as t:
                o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); st = R.ResearchStore(d.root); pid = P.create(d, name="fx", question="q", cutoff="2026-12-31")["id"]
                rec = PC.save(d, cal(item, "4.38"), name="7 CAD", project=pid); P.add_member(d, st.get(pid), {"kind": "SCHEDULE", "id": rec["id"], "rev": rec["revision"], "label": "7 CAD"})
                ck, _ = CK.checkpoint_and_attach(d, st.get(pid), note="fx")
                self.assertEqual((ck["body"]["results"][rec["id"]]["status"], ck["body"]["results"][rec["id"]]["slack"]), ("FAILS", "-0.005"))
                for lang in ("en", "fr"):
                    page = PV2.v_calendar(d, lang, {"pid": [pid], "sc": [rec["id"]]}, "x"); page = page[1] if isinstance(page, tuple) else page
                    vis = re.sub(r"<[^>]+>", " ", page.decode() if isinstance(page, bytes) else page)
                    self.assertRegex(vis, r"4[.,]375\b"); self.assertRegex(vis, r"0[.,]005\b")
                rows = {r_["item"]: r_["value"] for r_ in PV2.export_rows(d, st.get(pid))}
                self.assertEqual((rows["RC"], rows["PAY"]), ("4.375", "4.38"))
                v = PP.verify3(PP.export3(d, st.get(pid))); self.assertEqual(v["arithmetic"]["state"], "REPRODUCED")


if __name__ == "__main__":
    unittest.main()
