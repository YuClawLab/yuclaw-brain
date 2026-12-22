"""R03-40 continuation (lead; prepared for the next candidate, NOT in R03-40C_81a4b3cf6681) — R0340-NA-01: GET /workspace/package opened
without a scenario refused SCENARIO_STORE 'unknown scenario' (404) and told the reader to 'correct the entry described in the message, then
submit the form again' — there is no form on that page. Found by the R03-40 next-action usability check (probe v3, 12 pages EN + 12 FR).
A record that is not there now gets the unknown-record action; a refused form entry keeps the form action. FICTIONAL practice data in temp
dirs only (author check, not Codex). Before (81a4b3cf): test_get_without_scenario fails."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0340_wa_restart import Base  # noqa: E402
from v9.delta import desk as K  # noqa: E402
from v9.delta.contracts import ACTIONS, DeltaRefusal  # noqa: E402

FORM = {"en": "Correct the entry described in the message", "fr": "Corrigez la saisie décrite dans le message"}


class NextActionFitsThePage(Base):
    def test_get_without_scenario(self):
        self.server()
        for lang in ("en", "fr"):
            s, h = self.go(f"/workspace/package?lang={lang}&company=ZZNR")
            self.assertEqual(s, 404); self.assertIn('data-refusal="SCENARIO_STORE"', h)
            # R03-41 lead: expectation changed — the page now leads to the company's scenarios (choose or create), not the generic list action
            # (tests/test_v10_r0341_lead_na01_route.py; recorded in E41/lead/TEST_EXPECTATION_CHANGES_R03_41.json)
            # IR41-S1-03: ZZNR (practice desk) has no scenario case, so the page says so and links the desk; a company WITH a case gets
            # SCENARIO_PICK_ACTION and its scenarios page (tests/test_v10_r0341_lead_na01_route.py)
            self.assertIn(f'<p data-next-action="SCENARIO_STORE">{K.esc(K.SCENARIO_NO_CASE_ACTION[lang])}</p>', h)
            self.assertNotIn(K.esc(ACTIONS["RESEARCH_UNKNOWN"][lang]), h)
            self.assertNotIn(K.esc(FORM[lang]), h)

    def test_form_refusal_keeps_form_action(self):
        bad = DeltaRefusal("SCENARIO_STORE", "selection must name at least one uncertainty")   # a 400 entry error, not a missing record
        self.assertEqual(K.refusal_status(bad), 400)
        for lang in ("en", "fr"):
            self.assertTrue(K.next_action("SCENARIO_STORE", lang, exc=bad).startswith(FORM[lang]))
            self.assertTrue(K.next_action("SCENARIO_STORE", lang).startswith(FORM[lang]))           # without the refusal: unchanged

    def test_unknown_codes_unchanged(self):
        for code in K.UNAVAILABLE:
            e = DeltaRefusal(code, "x")
            for lang in ("en", "fr"):
                self.assertEqual(K.next_action(code, lang, exc=e), K.next_action(code, lang))

    def test_stored_data_failures_keep_their_action(self):
        # first full-suite run of this fix replaced HISTORY_MISSING's own action (also 404): read failures must keep theirs
        from v9.delta.contracts import READ_FAILURES
        for code in list(READ_FAILURES) + list(K.NEXT_ACTION):
            e = DeltaRefusal(code, "no draft research record X")
            for lang in ("en", "fr"):
                self.assertEqual(K.next_action(code, lang, exc=e), K.next_action(code, lang))


if __name__ == "__main__":
    unittest.main()
