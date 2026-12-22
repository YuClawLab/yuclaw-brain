"""R03-44 lead: yf MC4 probe (predetermined) — a citation whose number does not read as the cell's (65 cited for '(65)', or another scale) is
never offered for saving as checked, and the save route refuses it. FICTIONAL practice document."""
import unittest

from v9.delta import cite_view as CIV, ctxbind as CB, practice as PR, tables as TB

try:
    from test_v10_r0344_yf_cite_quantity import _cell
except ImportError:
    from tests.test_v10_r0344_yf_cite_quantity import _cell


class OppositeSignNotSaved(unittest.TestCase):
    CASES = (("Deferred charges", "thousands", "1", False), ("Deferred charges", "thousands", "1000", True),
             ("Capital expenditures", "millions", "65", True), ("Capital expenditures", "millions", "-65", False))

    def test_blocked_readings(self):
        raw = PR.DOCS["zznr_q3.htm"][3].encode(); doc = TB.extract(raw)
        for label, cap, val, blocked in self.CASES:
            with self.subTest(label=label, value=val):
                ti, ri, ci = _cell(doc, label, cap); pr = CB.propose(raw, ti, ri, ci)
                res = CB.check({"locator": pr["locator"], "fields": pr["fields"], "quote": label}, {"currency": "CAD", "period": {"type": "DURATION", "end": "2026-09-30"}}, raw,
                               cite_value=val, cite_unit="CAD_million", quote=label)
                self.assertEqual(CIV._sign_opposite(res), blocked)

    def test_both_paths_use_the_rule(self):
        import inspect
        self.assertIn("_sign_opposite(res)", inspect.getsource(CIV.v_cite)); self.assertIn("_sign_opposite(res)", inspect.getsource(CIV.post))


if __name__ == "__main__":
    unittest.main()
