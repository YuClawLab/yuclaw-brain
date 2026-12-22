"""R03-43 xf4 (IR43-S4-03): in the formatted reading view a dashed line is a list item ONLY by an allow-list rule: after leading emphasis
markers its text starts with a letter (Unicode L*), its first token has no digit, and when the second token has a digit the first token is a
label ending ':'. Every other bullet block is shown in its exact characters, so a leading '-' that may be a minus is never dropped.

Expected outcomes were written first (evidence_r0343_*/xf4/EXPECTED_S4_03.json). All texts are FICTIONAL. Worker check (Claude).
Fails on 0ca8233b: '- ₹12.5 crore', '- usd 12.5 million', '- Fr. 12.5 million', '- R 12.5 million', '- [12.5 million](#note)' became <li>."""
import html
import itertools
import re
import unittest

from v9.delta import content_review_view as CV

# a signed amount: a sign (- − +) after a space or at the line start, an optional space, an optional currency (C$/US$-style prefix, a symbol, or a
# 1-3 letter word with an optional '.'; same line only), an optional '[' or '(' and digits; the sign and the currency are part of the token, so a
# sign dropped by the formatted view changes the token list. Unsigned numbers are tokens too.
CURW = r"(?:[A-Za-z]{1,3}\.?[ \u00a0]?[$€£¥₹₩]?[ \u00a0]?|[$€£¥₹₩][ \u00a0]?)"
NUM = re.compile(r"(?:(?<=\s)|^)(?:[-−+][ \t\u00a0]?(?:[-−+][ \t\u00a0]?)?" + CURW + r"?)?[\[(]?\d+(?:[.,]\d+)*|(?<![\w\s])[-−+]?\d+(?:[.,]\d+)*|(?<=\w)\d+(?:[.,]\d+)*")

EXACT = ("- ₹12.5 crore", "- ₩500 million", "- usd 12.5 million", "- Fr. 12.5 million", "- Rs. 12.5 million", "- R 12.5 million", "- [12.5 million](#note)",
         "- £12.5 million", "- € 12.5 million", "- ¥1,250 million", "- (12.5) million", "- −12.5 million", "- C$12.5 million", "- CAD 12.5 million", "- **12.5**",
         "- Q3 revenue", "- 2026 plan")
LIST = ("- Cash on hand", "- CAD notes", "- USD notes due later", "- Cash: **40**", "- **Cash:** 1,234.5", "- Trésorerie : **1 234,5** au 2026-09-30.",
        "- Évolution de la trésorerie", "- Revenue grew 12% in 2026")


def visible(h: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", h))


def tokens(s: str) -> list:
    return [re.sub(r"[\s(\[]", "", m.group(0)) for m in NUM.finditer(s)]


class Rule(unittest.TestCase):
    def test_amount_bullets_are_exact(self):
        for b in EXACT:
            for t in (f"Net change in cash for the quarter:\n{b}", b):
                with self.subTest(t=t):
                    h = CV.formatted(t)
                    self.assertIn('data-exact-block="1"', h); self.assertNotIn("<li>", h); self.assertIn(b, visible(h))

    def test_word_bullets_are_list_items(self):
        for b in LIST:
            with self.subTest(b=b):
                h = CV.formatted(f"Items:\n{b}"); self.assertIn("<ul><li>", h); self.assertNotIn("data-exact-block", h)

    def test_one_amount_bullet_makes_the_whole_list_exact(self):
        h = CV.formatted("Items:\n- Cash on hand\n- usd 12.5 million")
        self.assertNotIn("<li>", h); self.assertIn("- usd 12.5 million", visible(h))


class SignedAmountsUnchanged(unittest.TestCase):
    """Exhaustive over every 3-line text from the xf2/xf3 vocabulary plus the S4-03 forms: the signed amounts read in the formatted view, in
    order, are those of the exact text."""
    LINES = ("Intro:", "The facility was drawn in", "2026. The second draw.", "3. The issuer may redeem.", "- 12.5 million", "- Cash: **40**", "* 7 units",
             "| A | B |", "|---|---|", "| - | - |", "| 1 | -2 |", "# 4 Heading", "“Net change", "- 3.5” said", "", "+ 4 more", "−8 net",
             "- C$12.5 million", "- CAD 12.5 million", "- (4)", "* $5", "- **6**",
             "- ₹12.5 crore", "- usd 12.5 million", "- Fr. 12.5 million", "- £12.5 million", "- € 12.5 million", "- ¥1,250 million", "- (12.5) million",
             "- −12.5 million", "- Rs. 12.5 million", "- R 12.5 million", "- Cash on hand")

    def test_every_combination(self):
        bad = []
        for combo in itertools.product(self.LINES, repeat=3):
            t = "\n".join(combo); h = CV.formatted(t)
            if tokens(visible(h)) != tokens(t):
                bad.append(t)
        self.assertEqual(bad[:5], []); self.assertEqual(len(bad), 0)


if __name__ == "__main__":
    unittest.main()
