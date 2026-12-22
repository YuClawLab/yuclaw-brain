"""R03-38 W11 (R0338-UNSIGNED-01): a scenario or question package rebuilt by someone else with every hash updated reproduces its own
arithmetic; the reader must still say that nothing establishes who made it. All data is FICTIONAL."""
import html as _html
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0337_w01_scales import case, inputs  # noqa: E402
from v9.delta import financing_view as FV, package as PK, scenario_package as SP, thesis as T, thesis_export as XP, workspace as w  # noqa: E402
from v9.delta.contracts import AUTHENTICITY_UNSIGNED  # noqa: E402
from test_v10_r0333_full_exact import mkspec  # noqa: E402


class Unsigned(unittest.TestCase):
    def test_a_rebuilt_scenario_package_reproduces_and_is_still_unsigned(self):
        with tempfile.TemporaryDirectory() as t:
            c = case("USD thousands; million shares", 1000, 10 ** 6); st = w.ScenarioStore(pathlib.Path(t) / "a"); r = st.save(c, "sent", inputs(1000))
            other = w.ScenarioStore(pathlib.Path(t) / "b"); a2 = dict(inputs(1000), opening_usable_cash="999999"); r2 = other.save(c, "sent", a2)   # same name, other figures, all hashes new
            for data in (SP.build(c, st, r["scenario_id"]), SP.build(c, other, r2["scenario_id"])):
                v = SP.verify(data); self.assertEqual((v["result"], v["authenticity"]), ("REPRODUCED", AUTHENTICITY_UNSIGNED))
                for lang, word in (("en", "Unsigned: "), ("fr", "Non signé : ")):
                    h = _html.unescape(FV.received_scenario_html(lang, v)); self.assertIn('data-authenticity="UNSIGNED"', h); self.assertIn(word, h)
                self.assertNotIn("ici :", _html.unescape(FV.received_scenario_html("fr", v)))
            self.assertEqual(SP.verify(b"x")["authenticity"], AUTHENTICITY_UNSIGNED)                      # a refusal says it too

    def test_a_question_package_is_reported_unsigned(self):
        c = case("USD thousands; million shares", 1000, 10 ** 6); s = mkspec(c, {k: v for k, v in inputs(1000).items() if k != "target_per_share"})
        data = PK.build({"thesis_bundle.zip": XP.build_bundle(s, c, T.run_thesis(s, c))}, entity="FICT", thesis_id="X", thesis_version=1, spec_schema=s["schema"])
        v = PK.verify(data); self.assertEqual((v["result"], v["authenticity"]), ("REPRODUCED", AUTHENTICITY_UNSIGNED))


if __name__ == "__main__":
    unittest.main()
