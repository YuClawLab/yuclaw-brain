"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-FRGUIL-01 (MASTER s4 "Correct what customers see"
items 1-2, s17 French repair index rows ai_protection, stress_form, counterexample, inverse, evidence, dilution; NF-R0351-01).

Found by the installed-app journey (R03-51 lead/journeys_6e4d5347/JOURNEY_R03_51_bc0b96a6.json, fr_typesetting arrays): French pages put an
ordinary space (U+0020) inside the guillemets of PRODUCT-AUTHORED text, e.g. /protection?lang=fr 'le tableau « Ce que les pages et les
actions ... » ci-dessous', /project/funding/stress 'valeurs indiquées (« ; »)', /project/funding/inverse 'séparez par « ; »',
/thesis/evidence 'ligne « Payment due », sous « January 3, 2027 »'. The project's French rule (contracts.REFUSALS_FR already writes it,
frtypo docstring) is a no-break space U+00A0 inside « ». frtypo.fr(), which sets every product French table, handled ' ; : ! ? and
straight apostrophes but not guillemets.

Expected (written by hand, checked by code point): fr() puts U+00A0 after « and before »; quoted text between them keeps its bytes;
{placeholders}, tags, attributes and URLs are never touched; already-correct text and English tables are unchanged; idempotent."""
import unittest

from v9.delta import frtypo as F

NB = " "


class FrGuillemets(unittest.TestCase):
    def test_space_inside_guillemets_becomes_no_break(self):
        got = F.fr("Détail : le tableau « Ce que les pages et les actions de ce produit peuvent faire » ci-dessous.")
        self.assertEqual(got, "Détail" + NB + ": le tableau «" + NB + "Ce que les pages et les actions de ce produit peuvent faire" + NB + "» ci-dessous.")
        self.assertEqual([hex(ord(c)) for c in got[got.index("«"):got.index("«") + 2]], ["0xab", "0xa0"])

    def test_separator_quoted_in_guillemets(self):
        self.assertEqual(F.fr("valeurs indiquées (« ; »)"), "valeurs indiquées («" + NB + ";" + NB + "»)")
        self.assertEqual(F.fr("tout écart ; séparez par « ; » — laissez les deux bornes vides"),
                         "tout écart" + NB + "; séparez par «" + NB + ";" + NB + "» — laissez les deux bornes vides")

    def test_glued_guillemets_get_the_space(self):
        self.assertEqual(F.fr("comme «approve», est refusée"), "comme «" + NB + "approve" + NB + "», est refusée")

    def test_placeholders_keep_their_bytes(self):
        self.assertEqual(F.fr("ouvrez la source, tableau {t}, ligne « {row} », sous « {hdr} »."),
                         "ouvrez la source, tableau {t}, ligne «" + NB + "{row}" + NB + "», sous «" + NB + "{hdr}" + NB + "».")

    def test_tags_attributes_urls_untouched(self):
        s = '<a title="« x »" href="https://ex.invalid/a?b=«c»">« lien »</a>'
        self.assertEqual(F.fr(s), '<a title="« x »" href="https://ex.invalid/a?b=«c»">«' + NB + "lien" + NB + "»</a>")

    def test_quoted_text_kept_verbatim_inside(self):
        q = "Last Trade: November 4, 2026"
        got = F.fr("la page indique « " + q + " »", keep=(q,))
        self.assertEqual(got, "la page indique «" + NB + q + NB + "»")             # the quotation's own ':' keeps its bytes

    def test_already_correct_and_idempotent(self):
        ok = "séparez les valeurs par «" + NB + ";" + NB + "» (la virgule est le séparateur décimal)"
        self.assertEqual(F.fr(ok), ok)
        once = F.fr("« a » et « b »")
        self.assertEqual(F.fr(once), once)
        self.assertEqual(F.fr("« a »"), "« a »")                # a narrow no-break space is already a no-break space

    def test_english_side_of_a_table_untouched(self):
        t = {"x": {"en": "the « quoted » word", "fr": "le mot « cité »"}}
        F.fr_tables(t)
        self.assertEqual(t["x"]["en"], "the « quoted » word")
        self.assertEqual(t["x"]["fr"], "le mot «" + NB + "cité" + NB + "»")

    def test_generated_sentence_product_guillemets_set_shared_value_kept(self):
        fr_ = "Le tableau « Résultat » cite « Last Trade: x »"; en_ = "The Result table quotes « Last Trade: x »"
        self.assertEqual(F.fr_generated(fr_, en_), "Le tableau «" + NB + "Résultat" + NB + "» cite « Last Trade: x »")

    def test_text_without_guillemets_unchanged(self):
        self.assertEqual(F.fr("aucune guillemet ici"), "aucune guillemet ici")
        self.assertEqual(F.fr("2027 : marge"), "2027" + NB + ": marge")             # the existing colon rule still applies


if __name__ == "__main__":
    unittest.main()
