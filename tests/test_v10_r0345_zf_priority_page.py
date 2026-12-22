"""R03-45 zf — order s23 on the s14 FICTIONAL cash case (USD millions; thesis_fixtures, no real issuer). Worker check (Claude).
Expected values: evidence zf/EXPECTED/EXPECTED_PRIORITY_MANDATORY.json (expected_priority_mandatory.py, hand Fraction arithmetic,
written before the product was run): base R=140 -> +30; release 0 -> -110 (reverses), release 180 -> +70; fee 5 -> +25 (does not
reverse); loss 20 alone +10, overrun 20 alone +10, both -10 (only the combination reverses).
Defects shown on d0a28e7c: ZF-D02 the witness printed machine ids ("{'U-fee': 'r0', 'U-release': 'r0'}"); ZF-D03 the page never showed
the current value, the condition or what an answer does from the customer's own base: the only fee figures were -110 -> -115 (a
corner of the grid at release 0), so "a fee of 5 does not reverse the +30 base" could not be read anywhere."""
import copy
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, practice as PRA, priority as P, priority_view as PV, thesis as T, thesis_fixtures as TF, thesis_view as TV

BASE, ALONE = "30", {("U-release", "r0"): ("FAILS", "-110", "1"), ("U-release", "r1"): ("HOLDS", "70", "0"),
                     ("U-fee", "r0"): ("HOLDS", "30", "0"), ("U-fee", "r1"): ("HOLDS", "25", "0")}
JOINT = {("U-loss", "r0"): ("HOLDS", "30", "0"), ("U-loss", "r1"): ("HOLDS", "10", "0"), ("U-overrun", "r0"): ("HOLDS", "30", "0"), ("U-overrun", "r1"): ("HOLDS", "10", "0")}


def joint_spec(c):
    s = copy.deepcopy(TF.fixture_spec(c))
    s["unknowns"] = [{"id": "U-loss", "question": {"en": "Operating cash loss of 0 or 20?", "fr": "Perte de trésorerie d’exploitation de 0 ou 20 ?"}, "affects": "usable cash P1",
                      "candidates": [{"label": "loss 0", "changes": [{"op": "set", "paths": ["operating_cash.P1"], "value": "100"}]}, {"label": "loss 20", "changes": [{"op": "set", "paths": ["operating_cash.P1"], "value": "80"}]}]},
                     {"id": "U-overrun", "question": {"en": "Ineligible overrun of 0 or 20?", "fr": "Dépassement non admissible de 0 ou 20 ?"}, "affects": "usable cash P1",
                      "candidates": [{"label": "overrun 0", "changes": [{"op": "set", "paths": ["capex.P1"], "value": "180"}]}, {"label": "overrun 20", "changes": [{"op": "set", "paths": ["capex.P1"], "value": "200"}]}]}]
    s.pop("spec_digest"); s["spec_digest"] = T.spec_digest(s)
    return s


class MandatoryPriority(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PRA.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"])
        self.c = TF.fixture_case(); st = TV.store_for(self.d); st.save_case(self.c)
        st.save(TF.fixture_spec(self.c), thesis_id="FICT-T1"); st.save(joint_spec(self.c), thesis_id="FICT-T2")

    def tearDown(self):
        self.tmp.cleanup()

    def page(self, lang, tid):
        return PV.v_priority(self.d, lang, "FICT", {"tid": [tid]}, csrf="c").decode()

    def alone(self, h):
        return {(q, c): (s, m, r) for q, c, s, m, r in re.findall(r'data-alone-q="([^"]+)" data-alone-cand="([^"]+)" data-alone-status="([A-Z]+)" data-alone-margin="([^"]+)" data-alone-reverses="([01])"', h)}

    def test_release_reverses_the_plus_30_base_and_a_fee_of_5_does_not(self):
        a = P.analyse_thesis(TF.fixture_spec(self.c), self.c, thesis_id="FICT-T1", version=1)
        self.assertEqual(a["base"]["margin"], BASE)
        self.assertEqual([(q["id"], q["category"]) for q in a["questions"]], [("U-release", "CAN_CHANGE_RESULT"), ("U-fee", "MARGIN_ONLY")])
        for lang in ("en", "fr"):
            h = self.page(lang, "FICT-T1")
            self.assertEqual(self.alone(h), ALONE, lang)
            self.assertIn('data-current-path="project_release.P1"', h)
            self.assertLess(h.index('data-from-current="U-release"'), h.index('data-from-current="U-fee"'))      # the release question is ranked first
            self.assertIn('data-from-current="U-fee"', h)
            fee = h.split('data-from-current="U-fee"')[1].split("</div>")[0]
            self.assertIn('data-alone-any-reverses="0"', fee)
            self.assertNotIn("{'U-", h)                                                                           # ZF-D02
            self.assertIn("fee 0 · release 0", h)
        self.assertIn("No recorded answer reverses the current answer on its own.", self.page("en", "FICT-T1"))
        self.assertIn("Aucune réponse enregistrée ne renverse à elle seule la réponse actuelle.", self.page("fr", "FICT-T1"))
        self.assertIn("condition ≥ 0", self.page("en", "FICT-T1"))

    def test_two_unknowns_reverse_only_together(self):
        a = P.analyse_thesis(joint_spec(self.c), self.c, thesis_id="FICT-T2", version=1)
        self.assertEqual({q["id"]: (q["category"], q["interaction"]["joint_only"]) for q in a["questions"]}, {"U-loss": ("CAN_CHANGE_RESULT", True), "U-overrun": ("CAN_CHANGE_RESULT", True)})
        both = next(r for r in a["rows"] if r["assignment"] == {"U-loss": "r1", "U-overrun": "r1"}); self.assertEqual((both["status"], both["margin"]), ("FAILS", "-10"))
        for lang in ("en", "fr"):
            h = self.page(lang, "FICT-T2")
            self.assertEqual(self.alone(h), JOINT, lang)
            self.assertEqual(h.count('data-alone-any-reverses="0"'), 2)
            self.assertIn("ensemble, ils le peuvent" if lang == "fr" else "together they can", h)

    def test_saved_analysis_reopens_with_the_same_reading(self):
        r = PV.save_post(self.d, {"company": "FICT", "tid": "FICT-T1", "v": ""})
        for lang in ("en", "fr"):
            h = PV.v_priority(self.d, lang, "FICT", {"id": [r["id"]]}).decode()
            self.assertEqual(self.alone(h), ALONE)

    def test_chronology_blocker_reads_in_french(self):
        c = copy.deepcopy(self.c); c["as_of"] = "2026-10-29"; c["information_cutoff"] = "2026-10-29T12:00:30Z"
        s = copy.deepcopy(TF.fixture_spec(c)); s["unknowns"][0]["candidates"][1]["available_at"] = "2026-10-29T12:00Z"; s.pop("spec_digest"); s["spec_digest"] = T.spec_digest(s)
        st = TV.store_for(self.d); st.save_case(c); st.save(s, thesis_id="FICT-T3")
        h = self.page("fr", "FICT-T3")
        self.assertIn("il n’est pas établi que ce soit au plus tard à la date limite 2026-10-29T12:00:30Z", h)
        self.assertNotIn("data-from-current=\"U-release\"", h)                                                    # a blocked question gets no reading


if __name__ == "__main__":
    unittest.main()
