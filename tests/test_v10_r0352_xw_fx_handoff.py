"""R03-52 xw: the FX Excel handoff generator's binding content (tools/r0352_wb_fx_handoff.py). Expected values are written here from the
MASTER section 5 table and bullet list, independent of product output: amounts 7000 / 7199.99999 / 7200 / 7200.00001 / 8000 give net
-0.125 / -0.00000000625 / 0 / +0.00000000625 / +0.5 USD millions."""
import importlib.util
import pathlib
import unittest
from fractions import Fraction as Fr

_spec = importlib.util.spec_from_file_location("ho", pathlib.Path(__file__).parents[1] / "tools" / "r0352_wb_fx_handoff.py")
H = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(H)
TABLE = {"7000": Fr(-1, 8), "7199.99999": Fr(-625, 10 ** 11), "7200": Fr(0), "7200.00001": Fr(625, 10 ** 11), "8000": Fr(1, 2)}


class Binding(unittest.TestCase):
    def test_nine_actions_bound_to_section5_cells(self):
        got = {a["id"]: (a["lang"], a["edit"]["cell"], a["edit"]["from"], a["edit"]["to"]) for a in H.ACTIONS}
        self.assertEqual(got, {"FX-EN-RATE": ("en", "FX!A6", "1.6", "1.5"), "FX-FR-RATE": ("fr", "FX!A7", "0.8", "0.75"), "FX-EN-UNIT": ("en", "Inputs!E4", "CAD thousands", "CAD millions"),
                               "FX-FR-CURRENCY": ("fr", "Inputs!D4", "CAD", "USD"), "FX-EN-AMOUNT": ("en", "Inputs!F4", "7000", "8000"), "FX-FR-AMOUNT": ("fr", "Inputs!F4", "7000", "8000"),
                               "FX-EN-THRESHOLD-BELOW": ("en", "Inputs!F4", "7000", "7199.99999"), "FX-EN-THRESHOLD-EQUAL": ("en", "Inputs!F4", "7000", "7200"),
                               "FX-EN-THRESHOLD-ABOVE": ("en", "Inputs!F4", "7000", "7200.00001")})
        for a in H.ACTIONS[:4]:
            self.assertEqual((a["expected_yuclaw"]["first_code"], a["row"]["no_write"]["drafts_created"], a["row"]["no_write"]["workspace_files_changed"]), ("WB_FX_OR_CURRENCY_CHANGED", 0, 0))

    def test_french_parity_is_automated_and_typed_with_a_comma(self):
        self.assertEqual([(a["id"], a["row"]["type_exactly"], bool(a.get("automated_only"))) for a in H.PARITY],
                         [("FX-FR-THRESHOLD-BELOW", "7199,99999", True), ("FX-FR-THRESHOLD-EQUAL", "7200", True), ("FX-FR-THRESHOLD-ABOVE", "7200,00001", True)])

    def test_workbook_b1_is_the_exact_value_with_its_sign(self):
        for typed, net in TABLE.items():
            with self.subTest(typed=typed):
                sv = H.sheet_value(typed)["Result!B1"]
                self.assertEqual((Fr(sv["exact"]), sv["sign"], sv["nearest_double"]), (net, (net > 0) - (net < 0), True))
                self.assertEqual(float(Fr(H._double(typed)["Result!B1"])), float(net))       # the stand-in double of ROUND(sum*8e8)/8e8
                self.assertEqual(float(Fr(H._double(typed.replace(".", ","))["Result!B1"])), float(net))

    def test_expected_display_each_language(self):
        rows = {a["id"]: a["row"]["expected_display_after_calculate_now"] for a in H.ACTIONS + H.PARITY if a["require_recalculation"]}
        self.assertEqual(rows["FX-EN-THRESHOLD-BELOW"]["Result!B1"], "-6.25E-09"); self.assertEqual(rows["FX-FR-THRESHOLD-BELOW"]["Result!B1"], "-6,25E-09")
        self.assertEqual(rows["FX-EN-AMOUNT"]["Result!B1"], "0.5"); self.assertEqual(rows["FX-FR-AMOUNT"]["Result!B1"], "0,5"); self.assertEqual(rows["FX-EN-THRESHOLD-EQUAL"]["Result!B1"], "0")

    def test_earlier_candidate_names_are_caught(self):
        for t, hit in ((b"R03-51C_bc0b96a63732", True), (b"r0351_wb_fx_check.py", True), (b"FICTIONAL FIXTURE (R03-15)", True), (b"R03-52", False), (b"r0352_wb_fx", False), (b"sha 9f03511", False)):
            with self.subTest(t=t):
                self.assertEqual(bool(H.EARLIER_NAME.search(t)), hit)


if __name__ == "__main__":
    unittest.main()
