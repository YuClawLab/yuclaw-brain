"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-FRUNIT-01 (ENG-R0352-18, carried OI-XJ-02; MASTER s4
item 2; FN-24, FN-80, FN-120).

On bc0b96a6 French pages show a case's money unit in English unless it is '<CCY> millions': the practice question journey (unit 'USD units')
reads 'reste au moins à 0,5 USD units' and '2027 : marge de 6 USD units'. Classification: a stored unit label of known product shape
('<CCY> units|thousands|millions|billions') -> product vocabulary, shown in French at DISPLAY time; the stored spec, its digest, and files
(research brief claims, fr() used by workbooks/packages) are unchanged. A unit of any other shape is shown verbatim (customer text).

Expected (by hand): 'USD units' -> 'unités de USD', 'CAD thousands' -> 'milliers de CAD', 'USD millions' -> 'millions de USD',
'EUR billions' -> 'milliards de EUR'; 'tonnes of ore' unchanged; English unchanged; the research brief's French unit stays as before."""
import unittest

from v9.delta import i18n_fr as I, thesis_view as TV


def spec(u, ccy="USD"):
    return {"unit": u, "currency": ccy}


class FrUnitLabel(unittest.TestCase):
    def test_page_labels(self):
        self.assertEqual(TV.unit_label(spec("USD units"), "fr"), "unités de USD")
        self.assertEqual(TV.unit_label(spec("CAD thousands", "CAD"), "fr"), "milliers de CAD")
        self.assertEqual(TV.unit_label(spec("USD millions"), "fr"), "millions de USD")
        self.assertEqual(TV.unit_label(spec("EUR billions", "EUR"), "fr"), "milliards de EUR")

    def test_other_shapes_and_english_unchanged(self):
        self.assertEqual(TV.unit_label(spec("tonnes of ore"), "fr"), "tonnes of ore")
        self.assertEqual(TV.unit_label(spec("CAD units"), "fr"), "CAD units")             # a currency that is not the spec's: verbatim
        for u in ("USD units", "USD millions", "tonnes of ore"):
            self.assertEqual(TV.unit_label(spec(u), "en"), u)

    def test_file_form_unchanged(self):
        self.assertEqual(TV.unit_label(spec("USD units"), "fr", page=False), "USD units")       # research brief / files keep earlier bytes
        self.assertEqual(TV.unit_label(spec("USD millions"), "fr", page=False), "millions de USD")

    def test_margin_sentence_on_page(self):
        s = "2027: margin 6 USD units — the condition holds with this margin; a change larger than the margin in this period breaks it"
        self.assertTrue(I.fr_page(s).startswith("2027 : marge de 6 unités de USD — la condition tient"), I.fr_page(s))
        self.assertEqual(I.fr(s), s)                                                       # file path unchanged


if __name__ == "__main__":
    unittest.main()
