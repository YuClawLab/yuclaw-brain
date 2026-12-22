"""R03-43 xf3 (IR43-S3-08): in the formatted reading view, a bullet whose text starts with a sign or an amount with a currency prefix
('- C$12.5', '- CA$ 12,5', '- US$1', '- CAD 12.5', '- -3', '- (4)') is shown in its exact characters, so the leading '-' is never dropped.

Expected outcomes were written first (evidence_r0343_*/xf3/EXPECTED_XF3.json). All texts are FICTIONAL. Worker check (Claude).
Fails on 36ad8d6f: '- C$12.5 million' after a line ending ':' became <li>C$12.5 million</li>."""
import html
import itertools
import re
import unittest

from v9.delta import content_review_view as CV

# a signed amount: optional sign, optional space, optional currency prefix (C$, CA$, US$, $, €, CAD …), then digits; the sign is part of the token
CUR = r"(?:[A-Za-z]{1,3}\.?\s?[$€£¥]|[A-Z]{3}\s?|[$€£¥]\s?)"
NUM = re.compile(r"(?:(?<=\s)|^)[-−+]?\s?" + CUR + r"?\s?\(?\d+(?:[.,]\d+)*|(?<![\w\s])[-−+]?\d+(?:[.,]\d+)*|(?<=\w)\d+(?:[.,]\d+)*")


def visible(h: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", h))


def tokens(s: str) -> list:
    return [re.sub(r"[\s(]", "", m.group(0)) for m in NUM.finditer(s)]


class CurrencyBullets(unittest.TestCase):
    CASES = ("Net change in cash for the quarter:\n- C$12.5 million", "Variation nette de la trésorerie :\n- CA$ 12,5 millions", "Net change in cash:\n- US$12.5 million",
             "Net change in cash:\n- CAD 12.5 million", "Changes:\n- -3", "Changes:\n- (4)", "Changes:\n- US$1", "Changes:\n- **12.5**", "Changes:\n* € 7")

    def test_reviewer_cases_are_exact(self):
        for t in self.CASES:
            h = CV.formatted(t)
            self.assertIn('data-exact-block="1"', h, t); self.assertNotIn("<li>", h, t); self.assertIn(t.split("\n")[-1], visible(h), t)

    def test_ordinary_bullets_are_still_formatted(self):
        for t in ("Items:\n- Cash on hand\n- CAD notes", "Items:\n- USD notes due later", "Items:\n- Cash: **40**"):
            h = CV.formatted(t); self.assertIn("<ul>", h, t); self.assertNotIn("data-exact-block", h, t)


class SignedAmountsUnchanged(unittest.TestCase):
    """Exhaustive over every 3-line text from the xf2 vocabulary plus currency-prefixed negatives: the signed amounts (sign and currency
    prefix included) read in the formatted view, in order, are those of the exact text."""
    LINES = ("Intro:", "The facility was drawn in", "2026. The second draw.", "3. The issuer may redeem.", "- 12.5 million", "- Cash: **40**", "* 7 units",
             "| A | B |", "|---|---|", "| - | - |", "| 1 | -2 |", "# 4 Heading", "“Net change", "- 3.5” said", "", "+ 4 more", "−8 net", "2**10 and 3**4",
             "- C$12.5 million", "- CA$ 12,5 millions", "- US$1", "- CAD 12.5 million", "- -3", "- (4)", "* $5", "- **6**")

    def test_every_combination(self):
        bad = []
        for combo in itertools.product(self.LINES, repeat=3):
            t = "\n".join(combo); h = CV.formatted(t)
            if tokens(visible(h)) != tokens(t):
                bad.append(t)
        self.assertEqual(bad[:5], []); self.assertEqual(len(bad), 0)


if __name__ == "__main__":
    unittest.main()
