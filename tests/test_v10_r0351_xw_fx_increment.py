"""R03-51 xw Priority 1 step 4 (threshold at the SUPPORTED input increment): the template-2 export printed "Decimals accepted: at most 8"
(the plan's USD-millions precision) on a foreign row in CAD thousands whose trusted allowlist accepts one cent = 0.00001 CAD thousands
(5 decimals): a person following the sheet and typing 7199.99999999 was refused WB_PRECISION. Corrected: each row states its own accepted
decimals. Independent expectations (Fraction): factor 1/1600; 7199.99999/1600 + 2 - 1/2 - 6 = -1/160000000 (short by 6.25E-9 USD
millions = 0.00625 USD); 7200/1600 -> 0 exactly; 7200.00001 -> +1/160000000. FICTIONAL figures; worker check (Claude), not independent."""
import io
import unittest
from decimal import Decimal as Dec
from fractions import Fraction as Fr

from openpyxl import load_workbook

import pathlib as _pl  # noqa: E402
import sys as _sys  # noqa: E402
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))
from test_v10_r0351_xw_fx_live import Base, edited, plan  # noqa: E402


class Increment(Base):
    def test_row_states_its_own_decimals(self):
        for lang, want_ops, want_pay in (("en", "at most 5", "at most 8"), ("fr", "5 au plus", "8 au plus")):
            ex, data = self.export(plan(), lang=lang)
            ws = load_workbook(io.BytesIO(data))["Inputs"]
            self.assertEqual((ws["A4"].value, ws["G4"].value), ("ops", want_ops), lang)
            self.assertEqual((ws["A7"].value, ws["G7"].value), ("PAY", want_pay), lang)
            prec = {a["item"]: a["precision"] for a in ex["body"]["allowlist"]}
            self.assertEqual(prec, {"ops": "0.00001", "PAY": "0.00000001"})

    def test_threshold_at_supported_increment(self):
        _ex, data = self.export(plan())
        for typed, bal, states in (("7199.99999", Fr(-1, 160000000), "SHORT"), ("7200", Fr(0), "PAID"), ("7200.00001", Fr(1, 160000000), "PAID")):
            self.assertEqual(Fr(Dec(typed)) / 1600 + 2 - Fr(1, 2) - 6, bal)
            ins = self.inspect(edited(data, {"Inputs!F4": typed}))
            self.assertEqual(ins["state"], "PREVIEW", (typed, ins.get("problems"), ins.get("refusals")))
            self.assertEqual(Fr(ins["independent_arithmetic"]), bal, typed)
            self.assertEqual(ins["result"]["new"]["states"]["PAY"].startswith("SHORT"), states == "SHORT", typed)
        ins = self.inspect(edited(data, {"Inputs!F4": "7199.999999"}))                       # one decimal more than accepted
        self.assertEqual((ins["state"], ins["refusals"][0]["code"]), ("REFUSED", "WB_PRECISION"))


if __name__ == "__main__":
    unittest.main()
