"""R03-38 W02: exact calculation path. Regression tests for the defects the worker check found (expected values were written by hand before the
product ran: evidence_r0338_*/wa/EXPECTED_BEFORE_IMPLEMENTATION.json and the addendum). All data is FICTIONAL."""
import json
import pathlib
import sys
import tempfile
import unittest
from fractions import Fraction

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0336_units import case, inputs  # noqa: E402
from test_v9_delta_desk import BRIEF  # noqa: E402
from v9.delta import desk as K, paycal as PC, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def cal(rate, convention=None):
    fx = {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL"} | ({"convention": convention} if convention else {})
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
            "items": [{"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": "10", "account": "ops", "date": "2027-01-10", "currency": "CAD", "fx": fx},
                      {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "1", "use": "debt", "date": "2027-01-20"}]}


class CalendarFx(unittest.TestCase):
    """Defect: the calendar ignored the rate's stated quotation and always multiplied (10 CAD at 'CAD per USD = 3' became 30 USD, not 10/3)."""

    def received(self, c):
        return next(e["amount"] for e in PC.expand(c)["events"] if e["id"] == "RC")

    def test_stated_quotation_is_used(self):
        self.assertEqual(w.q(self.received(cal("1.35"))), Fraction(27, 2))                       # default: USD per CAD -> multiply
        self.assertEqual(w.q(self.received(cal("1.35", "to_per_from"))), Fraction(27, 2))
        self.assertEqual(w.q(self.received(cal("2", "from_per_to"))), Fraction(5))                 # CAD per USD -> divide
        with self.assertRaises(DeltaRefusal) as e:                                                 # 10/3 has no terminating decimal: the exact calendar refuses
            PC.run(cal("3", "from_per_to"))
        self.assertEqual(e.exception.code, "CALC_PRECISION")

    def test_unknown_quotation_is_refused(self):
        for bad in ("per", "USD/CAD", ""):
            c = cal("2", bad)
            if bad == "":
                c["items"][0]["fx"]["convention"] = ""
            with self.assertRaises(DeltaRefusal) as e:
                PC.validate(c)
            self.assertEqual(e.exception.code, "CALENDAR_INPUT", bad)


class ExactDisplay(unittest.TestCase):
    """Defect: an exact scenario page and its print view rounded a terminating exact value to 3 decimals (1000.0005 shown as 1,000.000)."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); root = pathlib.Path(self.t.name) / "desk"
        c = case("USD units; shares", entity="ZZD"); c["shares"]["baseline"]["value"] = "3000"; self.c = c
        (root / "Z/files").mkdir(parents=True); (root / "Z/case.json").write_text(json.dumps(c)); (root / "Z/brief.json").write_text(json.dumps(BRIEF))
        (root / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": ["ZZD"]}, "freshness_note": {"en": "f", "fr": "f"},
                                                    "companies": {"ZZD": {"name": "Z", "pool": "neocloud", "case": "Z/case.json", "brief": "Z/brief.json", "files_dir": "Z/files", "files": [], "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "c", "fr": "c"}}}}}))
        self.dk = K.Desk(root)

    def test_exact_page_and_print_show_every_decimal_and_legacy_keeps_its_precision(self):
        sid = self.dk.store.save(self.c, "exact", dict(inputs(), operating_cash={"2027": "1000.0005"}))["scenario_id"]
        for lang, full, rounded in (("en", "1,000.0005", "1,000.000<"), ("fr", "1\u202f000,0005", "1\u202f000,000<")):
            for view in (K.v_workspace, K.v_print):
                h = view(self.dk, lang, "ZZD", {"sid": [sid]}).decode()
                self.assertIn(full, h, view.__name__); self.assertNotIn(rounded, h, view.__name__)
        leg = self.dk.store.save(self.c, "legacy", dict(inputs(), operating_cash={"2027": "1000.0005"}), contract="legacy")["scenario_id"]
        h = K.v_workspace(self.dk, "en", "ZZD", {"sid": [leg]}).decode()
        self.assertIn('data-contract="SCENARIO_RECORDED"', h); self.assertIn("1,000.000", h)       # recorded precision: labelled, shown as before
        self.assertEqual(K.num("1000.0005", "en", 3), "1,000.000")                                # outside the exact contract the display is unchanged
        with w.exact_full():
            self.assertEqual((K.num("1000.0005", "en", 3), K.num("2.5", "en", 3), K.num("1/3", "en")), ("1,000.0005", "2.500", "1/3 (≈ 0.3333333333)"))


if __name__ == "__main__":
    unittest.main()
