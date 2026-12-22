"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-NAMES-02 (xk finding: internal names on customer pages;
BRIEF: customer text in EN and FR; stored values unchanged).

On bc0b96a6 customer pages show engine names: ETF structure 'physical_equity' / 'synthetic_total_return_swap' (/canada, /canada/compare), the
board's policy row 'NO_NEW_FINANCING_INFLOWS' (/review/board), binding check names 'case_as_of', 'unit_and_scale', 'target_path' and the
applied state '"COMPUTED_DRAFT"' (/review/binding/*), FX policy
names 'HALF_EVEN 0.01' (/project/funding/rules/preview) and the French case unit 'USD millions; million shares' with a plain space before ';' (/workspace). Expected (by hand): display labels in the page language; the stored value stays the key
(data attributes, files and records unchanged); an unknown key is shown as it is."""
import unittest

from v9.delta import binding_view as BV, board_view as BD, canada_view as CV, desk as K, fstated_view as FS


class Labels(unittest.TestCase):
    def test_structure(self):
        self.assertEqual(CV.structure_label("physical_equity", "en"), "Physical equities")
        self.assertEqual(CV.structure_label("physical_equity", "fr"), "Actions détenues directement")
        self.assertEqual(CV.structure_label("synthetic_total_return_swap", "en"), "Synthetic (total-return swap)")
        self.assertEqual(CV.structure_label("synthetic_total_return_swap", "fr"), "Synthétique (swap de rendement total)")
        self.assertEqual(CV.structure_label("something_new", "fr"), "something_new")

    def test_policy(self):
        self.assertEqual(BD.policy_label("NO_NEW_FINANCING_INFLOWS", "en"), "No new financing inflows")
        self.assertEqual(BD.policy_label("NO_NEW_FINANCING_INFLOWS", "fr"), "Aucun nouvel apport de financement")
        self.assertEqual(BD.policy_label("OTHER", "en"), "OTHER")

    def test_binding_checks_and_state(self):
        for k, en, fr in (("case_as_of", "Case date", "Date du dossier"), ("unit_and_scale", "Unit and scale", "Unité et échelle"),
                          ("target_path", "Number in the case", "Nombre dans le dossier"), ("entity", "Company", "Société"), ("currency", "Currency", "Devise")):
            self.assertEqual(BV.check_label(k, "en"), en); self.assertEqual(BV.check_label(k, "fr"), fr)
        self.assertEqual(BV.state_label("COMPUTED_DRAFT", "en"), "a new draft was computed (not approved)")
        self.assertEqual(BV.state_label("COMPUTED_DRAFT", "fr"), "une nouvelle ébauche a été calculée (non approuvée)")
        self.assertEqual(BV.check_label("new_check", "en"), "new_check")


    def test_fx_policy_words_and_case_unit(self):
        # FX settlement policy names on /project/funding/rules/preview ('HALF_EVEN 0.01') in words; the case unit on /workspace in French
        self.assertEqual(FS.policy_words("HALF_EVEN 0.01", "en"), "to the cent, half to even")
        self.assertEqual(FS.policy_words("HALF_UP 0.01", "fr"), "au cent, demi vers le haut")
        self.assertEqual(FS.policy_words("EXACT", "en"), "exactly, no rounding")
        self.assertEqual(K.unit_words("USD millions; million shares", "fr"), "millions de USD\u00a0; millions d’actions")
        self.assertEqual(K.unit_words("USD millions; million shares", "en"), "USD millions; million shares")


if __name__ == "__main__":
    unittest.main()
