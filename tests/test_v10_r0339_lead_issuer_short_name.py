"""R03-39 lead (H-WD-01 from worker wd): a catalog company whose name starts with a two-letter word ("TC Energy") had its issuer identity read
as NUMBER_WITHOUT_A_CITED_DOCUMENT even when the cited quotation names the issuer, because the rule skipped first words of two letters.
The rule now uses the first two words in that case; a near miss ("TCX Energy") is still not a match. FICTIONAL card data."""
import unittest

from v9.delta import dated_evidence as DE


def card(name, quote, ticker="TRP"):
    return {"ticker": ticker, "name": name, "issuer_key": "0000000000", "listing": {"evidence": [{"quote": quote}]}}


class ShortFirstWord(unittest.TestCase):
    def test_two_letter_first_word_is_read_with_the_second_word(self):
        r = DE.card_listing(card("TC Energy Corporation", "TC Energy's common shares are listed on the TSX and the NYSE under the symbol TRP"))
        self.assertEqual(r["dimensions"]["issuer_identity"]["state"], "SUPPORTED"); self.assertEqual(r["dimensions"]["issuer_identity"]["values"], ["TC Energy"])

    def test_near_miss_is_not_a_match(self):
        r = DE.card_listing(card("TC Energy Corporation", "TCX Energy common shares on the TSX under TRP"))
        self.assertEqual(r["dimensions"]["issuer_identity"]["state"], "NOT_ESTABLISHED"); self.assertEqual(r["dimensions"]["issuer_identity"]["why"], "NUMBER_WITHOUT_A_CITED_DOCUMENT")

    def test_ordinary_names_unchanged(self):
        r = DE.card_listing(card("Enbridge Inc.", "Enbridge common shares trade on the TSX as ENB", "ENB"))
        self.assertEqual(r["dimensions"]["issuer_identity"]["values"], ["Enbridge"])


if __name__ == "__main__":
    unittest.main()
