"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-FRFUND-01 (MASTER s4 "Correct what customers see"
items 1-2, s17 rows plan_invalid_kept FN-06, plan_preview FN-04, plan_saved / plan2_saved FN-22, revised_draft_plan FN-62; NF-R0351-01).

Found by the installed-app journey (R03-51 lead/journeys_6e4d5347, fr_typesetting arrays; DOM fragments in
W/before_bc0b96a6/pages/N51_fr_1280_*plan*.html): the funding plan page composes labels in shared EN/FR templates with an English ': ' and
'; ', so French pages read
  'Prochaine obligation après l’horizon: aucune listée (vérifié)'                         (result_html, limits list)
  'equipment: 20; ANY: 10'                                                                (result_html, cash by permitted use cell)
  'DUE: contexte à l’appui modifié (30 → 28); ce montant reste votre hypothèse (30).'     (warnings_html)
  '... Rien n’a été enregistré. (Montant: 'abc')'                                         (refusal(), FPLAN_NUMBER)
Component classification: product-authored template words (the separators); the ids 'DUE', 'equipment', 'ANY' and the typed 'abc' are
customer/fixture values and keep their bytes.

Expected (by hand, by code point): French separators U+00A0 before ':' and ';' (the project's rule, frtypo.colon/sep); the typed value is
quoted in French guillemets with U+00A0 and its bytes unchanged; English output byte-identical to before."""
import copy
import html as _html
import re
import unittest

from v9.delta import fplan as F, funding_view as FV
from v9.delta.contracts import DeltaRefusal

NB = " "


def vis(h):
    h = re.sub(r"(?is)<(details|pre|code|script|style)\b.*?</\1>", " ", h)
    return re.sub(r"[ \t\r\n]+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h)))


class FrFundingLabels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = F.fixture("K05"); cls.res = F.run(cls.plan)

    def test_limits_and_lots_french_separators(self):
        v = vis(FV.result_html("fr", self.res, self.plan))
        self.assertIn("Prochaine obligation après l’horizon" + NB + ": aucune listée", v)
        self.assertIn("equipment" + NB + ": 20" + NB + "; ANY" + NB + ": 0", v)
        self.assertNotRegex(v, r"horizon: |equipment: |(?<!\u00a0); ANY")

    def test_english_unchanged(self):
        v = vis(FV.result_html("en", self.res, self.plan))
        self.assertIn("Next obligation after the horizon: none listed (checked)", v)
        self.assertIn("equipment: 20; ANY: 0", v)
        self.assertNotIn(NB, v)

    def test_context_warning_french(self):
        p = copy.deepcopy(self.plan)
        p["obligations"][0]["context_warning"] = {"code": "SUPPORTING_CONTEXT_CHANGED", "old_value": "30", "new_value": "28", "kept_value": "30"}
        oid = p["obligations"][0].get("id") or p["obligations"][0].get("key")
        fr_ = vis(FV.warnings_html("fr", p)); en_ = vis(FV.warnings_html("en", p))
        self.assertIn(f"{oid}{NB}: contexte à l’appui modifié (30 → 28){NB}; ce montant reste votre hypothèse (30).", fr_)
        self.assertIn(f"{oid}: supporting context changed (30 → 28); this amount stays your assumption (30).", en_)

    def test_number_refusal_quotes_the_typed_value_in_french(self):
        exc = DeltaRefusal("FPLAN_NUMBER", "Montant: 'abc'")
        got = FV.refusal(exc, "fr")
        self.assertTrue(got.endswith(" (Montant" + NB + ": «" + NB + "abc" + NB + "»)"), got)
        odd = DeltaRefusal("FPLAN_NUMBER", "Montant: '1 2;3'")                        # what was typed keeps its bytes, even with ; and spaces
        self.assertIn("«" + NB + "1 2;3" + NB + "»", FV.refusal(odd, "fr"))
        self.assertIn("Montant: 'abc'", FV.refusal(exc, "en"))                            # English unchanged


if __name__ == "__main__":
    unittest.main()
