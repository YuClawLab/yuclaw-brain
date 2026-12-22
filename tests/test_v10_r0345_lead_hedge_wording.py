"""R03-45 lead (R0345-ZH-D6, found by worker zh): two cards that both state a hedging policy in different words (here both hedge US-dollar
exposure to CAD) got the headline 'the stated policies differ'. The product compares the words, not their meaning, so the headline now says
the policies are not worded identically and must be read; the answer stays 'No' (not one basis) and the states are unchanged."""
import unittest


class HedgeWording(unittest.TestCase):
    F = {"period": "1 year to 2026-12-31", "currency": "CAD", "return_basis": "NAV", "distribution_treatment": "reinvested", "fee_basis": "net of fees"}

    def card(self, t, fx):
        return {"ticker": t, "fx_policy": fx, "performance": {"as_of": "2026-12-31", "rows": [{"name": t, "values": {"1 yr": "5.00"}}], "basis_fields": dict(self.F)}}

    def test_differently_worded_policies_are_not_called_different_policies(self):
        from v9.delta import dated_evidence as DE, events_view as EV
        cards = [self.card("A", "Hedges the US dollar exposure to CAD"), self.card("B", "Seeks to hedge the U.S. dollar value of its portfolio to the Canadian dollar")]
        r = DE.comparison_basis(cards)
        self.assertEqual((r["hedging"]["state"], r["overall"]), ("DIFFERENT", "INCOMPATIBLE"))          # unchanged: never one basis
        en, fr = EV.basis_html("en", cards), EV.basis_html("fr", cards)
        self.assertIn("not worded identically", en); self.assertIn("words, not their meaning", en)
        self.assertNotIn("policies differ.", en)
        self.assertIn("pas formulées de façon identique", fr); self.assertNotIn("indiquées diffèrent.", fr)


if __name__ == "__main__":
    unittest.main()
