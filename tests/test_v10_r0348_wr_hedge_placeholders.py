"""R03-48 wr (R0348-WR-HEDGE-01, order s25 'avoid interpreting missing hedging information'): a card or performance-basis field that
holds only a placeholder ('—', '-', 'N.A.', 'NA', 'not applicable', 'Currency Hedging N/A' as printed on a sponsor sheet) states nothing.
On 30f57341 such placeholders were read as stated words, so two cards that each printed '—' for currency hedging were reported as the
SAME hedging policy and the ETF comparison answered SAME_BASIS. worker check (Claude); FICTIONAL cards only; expected states written by hand."""
import unittest

from v9.delta import dated_evidence as DE, events_view as EV

PLACEHOLDERS = ["—", "-", "–", "--", "N.A.", "NA", "n.a.", "not applicable", "Not available", "Currency Hedging N/A", "Currency hedging: —", "  N/A  ", "Not stated"]
STATED = ["Unhedged", "Hedged to CAD", "Not hedged", "None", "Partially hedged (50%)"]


def card(t, fx, **perf):
    bf = {"period": "2026-09-30", "currency": "CAD", "return_basis": "NAV", "distribution_treatment": "reinvested", "fee_basis": "net of fees"} | perf
    return {"ticker": t, "fx_policy": fx, "performance": {"as_of": "2026-09-30", "rows": [{"values": {"1y": "10.0"}}], "basis_fields": bf}}


class Placeholders(unittest.TestCase):
    def test_placeholder_is_not_a_policy(self):
        for v in PLACEHOLDERS:
            self.assertIsNone(DE.hedging_policy(v), v)                      # failed on 30f57341 for every entry but '  N/A  '

    def test_words_that_state_a_policy_are_kept(self):
        for v in STATED:
            self.assertEqual(DE.hedging_policy(v), v.strip(), v)            # pins correct behaviour (passes on 30f57341)

    def test_two_dash_cards_are_not_the_same_hedging(self):
        r = DE.comparison_basis([card("ZZA", "—"), card("ZZB", "—")])
        self.assertEqual((r["state"], r["hedging"]["state"], r["overall"]), ("SAME_BASIS", "NOT_STATED", "NOT_ESTABLISHED"))   # 30f57341: SAME / SAME_BASIS

    def test_placeholder_against_stated_policy_is_not_different(self):
        r = DE.comparison_basis([card("ZZA", "Unhedged"), card("ZZB", "N.A.")])
        self.assertEqual((r["hedging"]["state"], r["overall"]), ("NOT_STATED", "NOT_ESTABLISHED"))                          # 30f57341: DIFFERENT / INCOMPATIBLE

    def test_equal_and_different_stated_policies(self):
        self.assertEqual(DE.comparison_basis([card("ZZA", "Unhedged"), card("ZZB", "Unhedged")])["overall"], "SAME_BASIS")
        self.assertEqual(DE.comparison_basis([card("ZZA", "Unhedged"), card("ZZB", "Hedged to CAD")])["overall"], "INCOMPATIBLE")

    def test_placeholder_basis_field_is_not_stated(self):
        r = DE.comparison_basis([card("ZZA", "Unhedged", currency="—"), card("ZZB", "Unhedged", currency="—")])
        self.assertEqual((r["dimensions"]["currency"]["state"], r["state"], r["overall"]), ("NOT_STATED", "NOT_ESTABLISHED", "NOT_ESTABLISHED"))   # 30f57341: SAME

    def test_page_says_not_stated_in_both_languages(self):
        cards = [card("ZZA", "—"), card("ZZB", "N.A.")]
        en, fr = EV.basis_html("en", cards), EV.basis_html("fr", cards)
        self.assertIn('data-hedging="NOT_STATED"', en); self.assertIn('data-comparison="NOT_ESTABLISHED"', en)
        self.assertIn('data-hedging="NOT_STATED"', fr); self.assertNotIn('data-comparison="SAME_BASIS"', fr)


if __name__ == "__main__":
    unittest.main()
