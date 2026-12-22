"""R03-43 xf2 (IR43-S2-01): the formatted reading view of a draft never changes a number or a sign.

Expected outcomes were written first (evidence_r0343_*/xf2/EXPECTED/EXPECTED_XF2.json). All texts are FICTIONAL. Worker check (Claude).
A block that could be read two ways is shown in its exact characters (data-exact-block); numbered lines keep their own numbers; a table row
of dashes is kept; the exact stored text stays shown and bound (the <details data-view="exact"> view is unchanged)."""
import html
import itertools
import re
import unittest

from v9.delta import content_review_view as CV

NUM = re.compile(r"(?:(?<=\s)|^)[-−+]?\s?\d+(?:[.,]\d+)*|(?<![\w\s])[-−+]?\d+(?:[.,]\d+)*|(?<=\w)\d+(?:[.,]\d+)*")


def visible(h: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", h))


def tokens(s: str) -> list:
    return [re.sub(r"\s", "", m.group(0)) for m in NUM.finditer(s)]


class ReviewerCases(unittest.TestCase):
    def test_numbered_clauses_keep_their_numbers(self):
        h = CV.formatted("The indenture says:\n3. The issuer may redeem the notes.\n4. A holder may require repurchase.")
        v = re.sub(r"\s+", " ", visible(h))
        self.assertIn("3. The issuer may redeem the notes.", v); self.assertIn("4. A holder may require repurchase.", v)
        self.assertNotRegex(h, r"<ol>(?!.*list-style:none)")                                  # no browser numbering from 1

    def test_a_line_opening_with_a_year_is_not_swallowed(self):
        h = CV.formatted("**Timeline**\nThe facility was drawn in two steps in\n2026. The second draw is not dated.")
        self.assertIn("2026. The second draw is not dated.", visible(h)); self.assertIn('data-exact-block="1"', h); self.assertNotIn("<ol", h)

    def test_a_quotation_over_two_lines_keeps_its_minus_sign(self):
        t = "**Quoted**: “Net change in cash\n- 12.5 million for the period”"
        h = CV.formatted(t)
        self.assertIn("- 12.5 million for the period”", visible(h)); self.assertNotIn("<ul>", h); self.assertIn('data-exact-block="1"', h)
        self.assertEqual(visible(h).strip(), t)

    def test_a_row_of_dashes_is_kept(self):
        h = CV.formatted("| Item | 2025 | 2026 |\n|---|---|---|\n| Drawn | 40 | 55 |\n| Undrawn | - | - |\n| - | - | - |")
        body = h.split("<tbody>", 1)[1]
        self.assertEqual(body.count("<tr>"), 3); self.assertIn("<tr><td>-</td><td>-</td><td>-</td></tr>", body)


class AmbiguousBlocks(unittest.TestCase):
    def test_a_dash_before_a_number_is_not_a_bullet(self):
        for t in ("- 12.5 net", "* 7 units", "- (3.0) loss", "Changes:\n- 12.5 net"):
            h = CV.formatted(t); self.assertNotIn("<ul>", h, t); self.assertIn(t.split("\n")[-1], visible(h), t)

    def test_an_exponent_is_not_bold(self):
        h = CV.formatted("# Growth\n2**10 and 3**4 are powers.")
        self.assertIn("2**10 and 3**4", visible(h)); self.assertNotIn("<strong>10", h)

    def test_unclear_tables_are_shown_exactly(self):
        for t in ("| A | B |\n|---|---|\n| 1 | 2 | 3 |", "| A | B |\n| - | - |\n| 1 | 2 |", "| A | B |"):
            h = CV.formatted(t); self.assertNotIn("<table", h, t); self.assertIn('data-exact-block="1"', h, t); self.assertEqual(visible(h).strip(), t)

    def test_lines_after_a_list_may_continue_it(self):
        h = CV.formatted("- first item ends in\n2026 and more")
        self.assertIn('data-exact-block="1"', h)

    def test_clear_markup_is_still_formatted(self):
        h = CV.formatted("# Title\n\n- **Cash:** 1,234.5\n- Due later\n\n| Item | Amount |\n|---|---:|\n| Cash | 1,234.5 |\n\nThe filing says “**not bold**”.")
        self.assertIn("<ul><li><strong>Cash:</strong> 1,234.5</li><li>Due later</li></ul>", h); self.assertIn("<td>1,234.5</td>", h)
        self.assertIn("“**not bold**”", h); self.assertNotIn("data-exact-block", h)


class NumbersAndSignsUnchanged(unittest.TestCase):
    """Exhaustive over every 3-line text from a vocabulary of awkward lines: the signed numbers read in the formatted view, in order, are the
    signed numbers of the exact text."""
    LINES = ("Intro:", "The facility was drawn in", "2026. The second draw.", "3. The issuer may redeem.", "- 12.5 million", "- Cash: **40**", "* 7 units",
             "| A | B |", "|---|---|", "| - | - |", "| 1 | -2 |", "# 4 Heading", "“Net change", "- 3.5” said", "", "+ 4 more", "−8 net", "2**10 and 3**4")

    def test_every_combination(self):
        bad = []
        for combo in itertools.product(self.LINES, repeat=3):
            t = "\n".join(combo); h = CV.formatted(t)
            if tokens(visible(h)) != tokens(t) or ("**" in t and "<strong>10" in h):
                bad.append(t)
        self.assertEqual(bad[:5], []); self.assertEqual(len(bad), 0)


class PageContract(unittest.TestCase):
    def test_the_lead_says_ambiguous_passages_are_exact_in_both_languages(self):
        self.assertIn("shown in its exact characters", CV.t("fmt", "en")); self.assertIn("affiché avec ses caractères exacts", CV.t("fmt", "fr"))
        self.assertIn(" :", CV.t("fmt", "fr")); self.assertNotIn("'", CV.t("fmt", "fr"))

    def test_the_exact_text_stays_shown_and_bound(self):
        t = "Changes:\n- 12.5 net\n3. third"
        h = CV._shown(html.escape(t), t, "en", "en")
        self.assertIn('<details data-view="exact">', h); self.assertIn(html.escape(t), h.split('<details data-view="exact">', 1)[1])


if __name__ == "__main__":
    unittest.main()
