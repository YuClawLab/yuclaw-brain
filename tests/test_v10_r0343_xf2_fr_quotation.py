"""R03-43 xf2 (IR43-S2-02): French page typography never alters text a translation quotes verbatim from its source.

Expected outcomes were written first (evidence_r0343_*/xf2/EXPECTED/EXPECTED_XF2.json). Worker check (Claude).
The reviewer's case: a stored note quoting the archived ETF page label 'Last Trade: November 4, 2026' is shown on a French page with the label
byte for byte; a quotation that is itself translated (« capital d'exploitation » for 'operating capital') is product text and keeps the
French typography; files (page=False) keep the translation bytes of earlier builds.
R03-52 xj (R0352-XJ-FRGUIL-01): page guillemets now carry U+00A0 inside (the project's French rule); expected values on the PAGE path updated
accordingly; every assertion that the quoted source bytes are unchanged is kept, and the file path (page=False) is unchanged."""
import re
import unittest

from v9.delta import desk as K, frtypo as F, i18n_fr as I, thesis_view as TV

NB, AP = " ", "’"
LABEL = "Last Trade: November 4, 2026"


def entry(sub):
    return next(k for k in I.EXACT if sub in k)


class QuotedSource(unittest.TestCase):
    def test_reviewer_label_keeps_its_bytes_on_pages(self):
        en = entry(LABEL)
        for out in (K.L(en, "fr"), TV.tr(en, "fr"), K.L(en, "fr", False)):
            self.assertEqual(re.search("«[ \u00a0](.*?)[ \u00a0]»", out).group(1), LABEL)      # R03-52 xj (R0352-XJ-FRGUIL-01): page guillemets carry U+00A0; the quoted bytes are unchanged
        self.assertEqual(K.L(en, "fr"), "chaque champ de la piste correspond à la page archivée (instantané du 2026-11-05). La page affiche «" + NB + "Last Trade: November 4, 2026" + NB + "», "
                         "et non l" + AP + "ancienne mention du 31 octobre" + NB + "; les champs de cours restent non admis, car l" + AP + "en-tête et le cours de clôture daté divergent")

    def test_a_translated_quotation_is_still_product_text(self):
        en = entry("non-GAAP 'operating capital'")
        self.assertEqual(K.L(en, "fr"), "budget de capital d" + AP + "exploitation 2026 ~6300 (orientation de l" + AP + "émetteur" + NB + "; «" + NB + "capital d" + AP + "exploitation" + NB + "» non PCGR, pas la ligne PP&E du tableau des flux) maintenu constant")
        self.assertEqual(K.L(en, "fr", False), I.EXACT[en])

    def test_helper_cases(self):
        self.assertEqual(F.quoted_from("La page affiche « A: b » et “C; d” et 'E!'", "shows 'A: b', C; d and E!"), ("A: b", "C; d", "E!"))
        self.assertEqual(F.quoted_from("« capital d'exploitation »", "'operating capital'"), ())
        self.assertEqual(F.fr("Il dit « A: b » : fin", keep=("A: b",)), "Il dit «" + NB + "A: b" + NB + "»" + NB + ": fin")
        self.assertEqual(F.fr("l'x « Moody's » !", keep=("Moody's",)), "l" + AP + "x «" + NB + "Moody's" + NB + "»" + NB + "!")
        self.assertEqual(F.fr("Relation:"), "Relation" + NB + ":")                                                  # no keep: unchanged rule

    def test_only_the_quoting_entry_differs_from_plain_typography(self):
        changed = [k for k in I.EXACT if K.L(k, "fr") != F.fr(I.EXACT[k])]
        self.assertEqual(changed, [entry(LABEL)])


if __name__ == "__main__":
    unittest.main()
