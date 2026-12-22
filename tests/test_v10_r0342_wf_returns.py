"""R03-42 wf: return comparability on /project/etfcmp (worker check (Claude)). FICTIONAL observations only.
WF-05  one ticker on one exchange declared with two different share classes compared as SAME_BASIS (3dee21eb: SAME_BASIS with a
       difference of 2.25 pp). Now INCOMPATIBLE / SAME_LISTING_CLASS_CONFLICT; every other comparison keeps its result digest (pinned below,
       computed on 3dee21eb).
WF-06  hedging is not a field of the return observation: a hedged and an unhedged CAD line compare as SAME_BASIS. Not fixed in the
       saved format (a new field needs a contract declaration and an owner decision); the result section now says so in EN and FR."""
import html
import re
import unittest

from v9.delta import etf as EF
from v9.delta import etfcmp_view as EC

NB = " "
PINNED = {"diff": "e82064aecd322c5055eff0d8099f6e8b14455a188ef94918bc95266b7ba585a8",          # computed on 3dee21eb (worker check (Claude))
          "same_class_other_case": "700a97ef380f241e5445ec246518d0396a62ca87d832f0a7eb11e78d99cbf8ee",
          "currency": "b75c22c4bd9e0e2a22eb1163983599b6ec76e659d5335d5f3a1f9a5dc4be4276"}


def st(v):
    return {"state": "STATED", "value": v, "quote": f"FICTIONAL {v}"}


def ro(ticker="ZZA", val="12.50", **kw):
    o = {"schema": EF.RETURN_OBS_SCHEMA, "side": "A", "fund": {"ticker": ticker, "mic": "XTSE", "share_class": "units", "trading_currency": "CAD", "identity_basis": "DECLARED"},
         "value": {"raw": val, "read_from": "CELL"}, "interval": {"header": "1y", "months": 12}, "period_end": st("2026-09-30"), "measure": st("ANNUALIZED"), "price_nav": st("NAV"),
         "reinvestment": st("REINVESTED"), "fee_treatment": st("NET_OF_FEES"), "unit": st("percent"), "split": {"value": "NO_CORPORATE_ACTION_KNOWN"},
         "fee": {"state": "STATED", "value_percent": "0.60", "quote": "Management expense ratio 0.60%", "period": "as at 2025-12-31"},
         "source": {"title": "FICTIONAL fund facts", "form": "FICTIONAL", "published": "2026-10-05", "doc_sha256": "0" * 64, "url": None, "locator": {"table": 0, "row": 1, "col": 1}, "row_label": "NAV total return (%)", "header": "1y"}}
    for k, v in kw.items():
        o[k] = (o[k] | v) if k == "fund" else v
    return o


def text(h):
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


class ClassConflict(unittest.TestCase):
    def test_same_listing_two_classes_is_not_comparable(self):
        r = EF.compare_returns(ro(), ro("ZZA", "10.25", fund={"share_class": "Advisor units"}))
        self.assertEqual(r["state"], "INCOMPATIBLE")                                         # failed on 3dee21eb: SAME_BASIS, difference 2.25
        self.assertIn("SAME_LISTING_CLASS_CONFLICT", r["incompatible"]); self.assertIsNone(r["difference_pp"])

    def test_other_comparisons_keep_their_digest(self):
        cases = {"diff": (ro(), ro("ZZB", "10.25")), "same_class_other_case": (ro(), ro("ZZA", "10.25", fund={"share_class": "Units"})),
                 "currency": (ro(), ro("ZZB", "10.25", fund={"trading_currency": "USD"}))}
        for k, (a, b) in cases.items():
            self.assertEqual(EF.compare_returns(a, b)["result_digest"], PINNED[k], k)

    def test_reason_is_worded_in_both_languages(self):
        a, b = ro(), ro("ZZA", "10.25", fund={"share_class": "Advisor units"}); r = EF.compare_returns(a, b)
        en, fr = text(EC.result_html("en", "P1", a, b, r)), text(EC.result_html("fr", "P1", a, b, r))
        self.assertIn("declared with two different share classes", en)
        self.assertIn(f"deux catégories de parts différentes{NB}: une ligne de cotation", fr)


class HedgingDisclosed(unittest.TestCase):
    def test_result_says_hedging_is_not_recorded(self):
        a, b = ro(), ro("ZZB", "10.25"); r = EF.compare_returns(a, b)
        en, fr = EC.result_html("en", "P1", a, b, r), EC.result_html("fr", "P1", a, b, r)
        self.assertIn('data-hedging-not-recorded="1"', en)                                  # failed on 3dee21eb: no such line
        self.assertIn("Currency hedging is not recorded in a return observation", text(en))
        self.assertIn(f"La couverture de change n’est pas enregistrée dans une observation de rendement{NB}: une ligne couverte", text(fr))
        self.assertEqual(r["state"], "SAME_BASIS")                                          # the saved result is unchanged (disclosure only)


if __name__ == "__main__":
    unittest.main()
