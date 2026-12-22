"""R03-45 zd (order §14) — the mandatory demonstration: the first customer-facing result says which assumption controls it. Worker check (Claude).

Expected values were written first (fractions.Fraction, no product import): evidence_r0345_*/zd/EXPECTED/expected_r0345_zd.py (group M) and
expected_r0345_zd_add3.py: margin = R - 110 - loss - overrun - put; R 0/110/140/180 -> -110/0/+30/+70; at R 140 loss 20 -> +10, overrun 20 ->
+10, both -> -10; put 80 needs R 190 > 180 (best -10 at 180). One input at a time: release boundary 110 (130 with loss or overrun, 150 with
both), operating cash 70, capex 210 at R 140. On 85da5e77 the /thesis page has no such section (observed/walk_mandatory_base_85da5e77_installed.json:
21/41, every M2/M3/M4 step fails). FICTIONAL data only; no issuer."""
import unittest

from v9.delta import thesis as T, thesis_control as TC, thesis_fixtures as TF

CASE = TF.fixture_case(); P1 = CASE["window_years"][0]


def spec_for(R="140", loss=0, over=0, put=0):
    s = TF.fixture_spec(CASE, release=R); s["schema"] = T.SPEC_SCHEMA_FULL
    s["base"]["operating_cash"][P1] = str(100 - loss); s["base"]["capex"][P1] = str(180 + over)
    if put:
        s = TF.with_put(s, CASE, put=str(put)); s["schema"] = T.SPEC_SCHEMA_FULL
    s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s)
    return s


def bnd(c):
    return {r["axis"]: r.get("boundary") for r in c["axes"]}


class ControllingAssumption(unittest.TestCase):
    def test_margins_and_controlling_input(self):
        for kw, m in ((dict(R="0"), "-110"), (dict(R="110"), "0"), ({}, "30"), (dict(R="180"), "70"), (dict(loss=20), "10"), (dict(over=20), "10"), (dict(loss=20, over=20), "-10")):
            c = TC.controls(spec_for(**kw), CASE)
            self.assertEqual((c["margin"], c["controlling"]), (m, "release"), kw)
        c = TC.controls(spec_for(), CASE)
        self.assertEqual(c["changes_result"], ["release", "operating_cash_loss", "ineligible_capex_overrun"])
        self.assertEqual(bnd(c), {"release": "110", "operating_cash_loss": "70", "ineligible_capex_overrun": "210"})
        self.assertEqual(bnd(TC.controls(spec_for(loss=20), CASE))["release"], "130")
        self.assertEqual(bnd(TC.controls(spec_for(over=20), CASE))["release"], "130")
        self.assertEqual(bnd(TC.controls(spec_for(loss=20, over=20), CASE))["release"], "150")

    def test_put_80_needs_190_beyond_180(self):
        c = TC.controls(spec_for(R="0", put=80), CASE)
        self.assertEqual((c["margin"], c["controlling"], c["changes_result"]), ("-190", None, []))
        rel = next(r for r in c["axes"] if r["axis"] == "release")
        self.assertEqual((rel["state"], rel["best_at"], rel["best_margin"], rel["need_at_same_rate"]), ("SAME_RESULT_IN_RANGE", "180", "-10", "190"))
        put = next(r for r in c["axes"] if r["axis"] == "optional_put")
        self.assertNotIn("need_at_same_rate", put)                                  # never a negative amount for a range starting at 0

    def test_nothing_saved_result_unchanged(self):
        s = spec_for(); before = T.run_thesis(s, CASE)["base"]["result_digest"]
        TC.controls(s, CASE)
        self.assertEqual(T.run_thesis(s, CASE)["base"]["result_digest"], before)

    def test_words_en_fr(self):
        n = lambda v: v                                                             # noqa: E731
        en = TC.html(TC.controls(spec_for(), CASE), "en", n); fr = TC.html(TC.controls(spec_for(R="0", put=80), CASE), "fr", n)
        self.assertIn("Controlling assumption: Project release R (project_release.P1) = 140. The result changes at 110 (range 0–180).", en)
        self.assertIn('data-controlling-assumption="release"', en)
        self.assertIn("Aucune des données listées ne change seule ce résultat dans sa plage indiquée.", fr)
        self.assertIn("Au même rythme, il faudrait 190, au-delà de la limite indiquée", fr)
        self.assertIn("(actuellement 140 ; plage 0–180) ; chaque unité", TC.html(TC.controls(spec_for(), CASE), "fr", n))


if __name__ == "__main__":
    unittest.main()
