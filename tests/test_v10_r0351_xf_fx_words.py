"""R03-51 xf (FX settlement, XF-FX-SETTLE-WORDS-01; fails on ae3b93ab): when a plan's stated settlement rounding decides the answer
(CAD 7 at 1.6 CAD per USD = USD 4.375 exactly, short 0.005 against 4.38; settled to 0.01 HALF_UP it is 4.38 and pays), the coverage
statement is withheld (claim reason FX_SETTLEMENT_POLICY_DECIDES). The plan page showed that internal code verbatim in English and in
French ("Also preventing a coverage statement: FX_SETTLEMENT_POLICY_DECIDES."). Now in words, EN and FR; the reason itself is unchanged."""
import html as _html
import re
import unittest

from v9.delta import fplan as FP, funding_view as FV

try:
    from tests.test_v10_r0351_xf_fx import fxplan
except ImportError:                                                           # unittest run from inside tests/
    from test_v10_r0351_xf_fx import fxplan


def text(h):
    """Visible words only: tags removed, and the collapsed machine record (<pre> JSON, codes by design) left out."""
    h = h.decode() if isinstance(h, bytes) else h
    h = re.sub(r"<pre[^>]*>.*?</pre>", " ", h, flags=re.S)
    return re.sub(r"[ \t\r\n]+", " ", _html.unescape(re.sub("<[^>]+>", " ", h)))


class SettlementReasonInWords(unittest.TestCase):
    def test_reason_unchanged(self):
        r = FP.run(fxplan("4.38", settlement="HALF_UP"))
        self.assertEqual(r["claim"]["state"], "NOT_SHOWN"); self.assertIn("FX_SETTLEMENT_POLICY_DECIDES", r["claim"]["reasons"])
        self.assertEqual(r["obligation_states"], {"PAY": "PAID"})

    def test_page_en_fr_without_code(self):
        p = fxplan("4.38", settlement="HALF_UP"); r = FP.run(p)
        for lang, words in (("en", "the settlement rounding stated on this plan decides it"), ("fr", "l’arrondi de règlement indiqué dans ce plan décide")):
            t = text(FV.result_html(lang, r, p))
            self.assertNotIn("FX_SETTLEMENT_POLICY_DECIDES", t, lang)
            self.assertIn(words, t, lang)


if __name__ == "__main__":
    unittest.main()
