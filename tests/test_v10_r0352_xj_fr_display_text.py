"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-FRTXT-01 (xk browser journey, 32 text-only French findings).

On bc0b96a6 these French pages composed product text with English punctuation or English words: the board's 'not on a common basis' reasons
('currency: 'CAD' → 'USD'; unit: …'), the binding preview check details ('case CAD vs proposed USD', '… matches CAD millions; million shares',
'available …; the current case cutoff is …'), the version comparison's changed keys ('information_cutoff') and margin cells ('P1 (): 30,000'),
the change card's importer note ('delivered watch finding … → …: path old → new') and impact line, the correction page's references line
('carnets: aucun'), the thesis tested ranges ('Project release R: 0,000') and stress grid ('échoue: -110'), the ETF holdings note in English,
and a straight apostrophe on /canada/compare. Expected (by hand): French words and U+00A0 before ':' ';' on French pages; ids, dates, paths,
values, quotations and stored bytes unchanged; English pages unchanged except the internal key 'information_cutoff' named in words."""
import unittest

NB = " "


class FrDisplay(unittest.TestCase):
    def test_board_reason(self):
        from v9.delta import board_view as BV
        self.assertEqual(BV.block_text("currency: 'CAD' → 'USD'", "fr"), f"devise{NB}: 'CAD' → 'USD'")
        self.assertEqual(BV.block_text("opening balance date: 2026-12-31 → 2027-01-01", "fr"), f"date du solde d’ouverture{NB}: 2026-12-31 → 2027-01-01")
        self.assertEqual(BV.block_text("currency: 'CAD' → 'USD'", "en"), "currency: 'CAD' → 'USD'")

    def test_binding_details(self):
        from v9.delta import binding_view as B
        self.assertEqual(B.detail_text("case CAD vs proposed USD", "fr"), "dossier CAD, proposée USD")
        d = B.detail_text("CAD millions × 1 matches CAD millions; million shares", "fr")
        self.assertIn("correspond à", d); self.assertNotIn("matches", d); self.assertIn(NB + ";", d)
        d = B.detail_text("available 2026-11-05T20:15:07Z; the current case cutoff is 2026-11-05. A later document opens a new information set, it does not correct the old one.", "fr")
        self.assertIn("2026-11-05T20:15:07Z" + NB + ";", d); self.assertNotIn("the current", d)
        d = B.detail_text("document 8ab0cd8105cb: available 2026-11-20T12:00:00Z; the current case cutoff is 2026-11-05. A later document opens a new information set, it does not correct the old one.", "fr")
        self.assertTrue(d.startswith(f"document 8ab0cd8105cb{NB}: disponible le 2026-11-20T12:00:00Z{NB};"), d)
        self.assertEqual(B.problem_text("currency: case CAD vs proposed USD", "fr"), f"Devise{NB}: dossier CAD, proposée USD")
        self.assertEqual(B.problem_text("currency: case CAD vs proposed USD", "en"), "Currency: case CAD vs proposed USD")

    def test_versions_keys(self):
        from v9.delta import review_view as RV
        self.assertEqual(RV.key_label("information_cutoff", "en"), "information cutoff")
        self.assertEqual(RV.key_label("information_cutoff", "fr"), "date limite d’information")
        self.assertEqual(RV.key_label("opening_usable_cash", "fr"), "Trésorerie utilisable de départ")
        self.assertEqual(RV.key_label("operating_cash.2027", "fr"), "operating_cash.2027")

    def test_change_card_note(self):
        from v9.delta import inbox_view as IV
        n = "delivered watch finding binding-simulation → PROPOSED-dec41992fc: accounts.0.opening.value 70 → 80; accounts.1.x 1 → 2"
        fr = IV.note_text(n, {"revision_note": {"en": n, "fr": None}}, "fr")
        self.assertEqual(fr, f"constat de veille livré binding-simulation → PROPOSED-dec41992fc{NB}: accounts.0.opening.value 70 → 80{NB}; accounts.1.x 1 → 2")
        self.assertEqual(IV.note_text(n, {"revision_note": {"en": n}}, "en"), n)

    def test_thesis_stress_label(self):
        from v9.delta import thesis_view as TV
        self.assertEqual(TV._stress_label("Project release R", "fr"), "Déblocage de projet R")

    def test_stress_constraint_formula_typeset(self):
        import pathlib
        src = pathlib.Path(__import__("v9.delta.stress_view", fromlist=["x"]).__file__).read_text(encoding="utf-8")
        self.assertIn('_frtypo.fr(ba["constraint"]["formula"][L]) if L == "fr"', src)     # the same French typesetting as the thesis page's formula row

    def test_etf_note_and_compare_apostrophe(self):
        from v9.delta import canada_view as C
        from v9.delta.i18n_fr import fr
        t = C.cf("Fictional top-holdings disclosure: 45 % of the fund is not shown.", "fr")
        self.assertNotIn("not shown", t); self.assertIn(f"45{NB}%", t)
        self.assertIn("ne s’y ajoute jamais", fr("fee components are shown as published with their periods; MER already includes the management fee and is never added to it"))


if __name__ == "__main__":
    unittest.main()
