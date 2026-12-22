"""R03-43 xf5 (IR43-S5-02): the cited-file allow-list is per character: '.', '_', '-', or a letter/digit that NFKC leaves unchanged (after NFC
of the whole path and '\\' -> '/'); a '.' or '..' folder is accepted only leading. A source attached under an accented, German or CJK name and
cited by exactly that name is ATTACHED with an open link again; look-alike slashes, fullwidth letters and other NFKC-changed characters stay
refused (named, never opened). The page never says "not the file this text names" for a name refused for its characters: it says the name uses
characters the link check does not accept (EN/FR).
Expected outcomes were written first (evidence_r0343_*/xf5/EXPECTED_XF5.json). Synthetic item bodies; function level and the page fragment.
Worker check (Claude). Fails on 96ba9ae7: 'Rapport_révisé_2025.pdf', 'états_financiers/T3.csv', 'Präsentation_Q3.pdf', '年报2025.pdf' cited
exactly are OTHER_FOLDER with no open link; 'Résumé_CLAIM_AUDIT.json' is OTHER_FOLDER of CLAIM_AUDIT.json; the page says "it is not the file
this text names" for a look-alike slash."""
import html
import re
import unicodedata
import unittest

from v9.delta import content_review as C, content_review_view as V


def resolve(doc, en, fr=""):
    body = {"texts": {"en": {"proposed": en}, "fr": {"proposed": fr}}, "sources": [{"document": doc, "sha256": "b" * 64}]}
    refs = C.resolve_references(body)
    pages = {lg: V._refs_html(lg, [dict(r, bytes=None) for r in refs], lambda sha: f"/content/source?sha={sha}") for lg in ("en", "fr")}
    return [(r["ref"], r["state"]) for r in refs], bool(re.search(r"data-open-cited=", pages["en"] + pages["fr"])), pages


def words(h):
    return html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", h)))


class Letters(unittest.TestCase):
    def test_exact_names_with_letters_open(self):
        for doc, en, fr in (("Rapport_révisé_2025.pdf", "", "Voir Rapport_révisé_2025.pdf pour le détail."), ("états_financiers/T3.csv", "", "Source\u00a0: états_financiers/T3.csv."),
                            ("Präsentation_Q3.pdf", "See Präsentation_Q3.pdf.", ""), ("年报2025.pdf", "See 年报2025.pdf.", ""), ("CLAIM_AUDIT.json", "", "Voir CLAIM_AUDIT.json."),
                            ("rapports/Rapport_révisé_2025.pdf", "See ../rapports/Rapport_révisé_2025.pdf", "")):
            with self.subTest(doc=doc):
                refs, link, _p = resolve(doc, en, fr)
                self.assertEqual([s for _, s in refs], ["ATTACHED"]); self.assertTrue(link)

    def test_nfd_text_matches_nfc_recorded_name(self):
        doc = "Rapport_révisé_2025.pdf"; nfd = unicodedata.normalize("NFD", doc); self.assertNotEqual(nfd, doc)
        refs, link, _p = resolve(doc, f"See {nfd}.")
        self.assertEqual([s for _, s in refs], ["ATTACHED"]); self.assertTrue(link)

    def test_a_different_name_is_not_attached(self):
        self.assertEqual(resolve("CLAIM_AUDIT.json", "", "Voir Résumé_CLAIM_AUDIT.json.")[:2], ([("Résumé_CLAIM_AUDIT.json", "NOT_ATTACHED")], False))

    def test_nfkc_changed_and_symbols_still_refused(self):
        for ref in ("FY2025∕CLAIM_AUDIT.json", "FY2025／CLAIM_AUDIT.json", "FY2025⧵CLAIM_AUDIT.json", "ＦY2026/CLAIM_AUDIT.json",
                    "Rｅsumｅ_CLAIM_AUDIT.json", "x²/CLAIM_AUDIT.json", "ﬁle/CLAIM_AUDIT.json", "FY2026/../CLAIM_AUDIT.json", "FY2026/./CLAIM_AUDIT.json"):
            with self.subTest(ref=ref):
                self.assertFalse(C.accepted(ref)); self.assertEqual(C.references(f"See {ref}."), [])
                refs, link, _p = resolve("FY2026/CLAIM_AUDIT.json", f"See {ref}.")
                self.assertFalse(link); self.assertEqual(refs, [(ref, "OTHER_FOLDER")])
        for ok in ("./a.json", "../../x/é.json", "a-b_c.d/年.csv"):
            self.assertTrue(C.accepted(ok), ok)
        for bad in (".json", "a//b.json", "/a.json", "a/.hidden.json", "a b.json"):
            self.assertFalse(C.accepted(bad), bad)

    def test_page_says_characters_not_another_file(self):
        for ref, state in (("FY2025∕CLAIM_AUDIT.json", "OTHER_FOLDER"), ("FY2025∕OTHER.json", "NOT_ATTACHED")):
            with self.subTest(ref=ref):
                refs, link, pages = resolve("FY2026/CLAIM_AUDIT.json", f"See {ref}.")
                self.assertEqual(refs, [(ref, state)]); self.assertFalse(link)
                en, fr = words(pages["en"]), words(pages["fr"])
                self.assertIn("characters the link check does not accept", en); self.assertNotIn("not the file this text names", en)
                self.assertIn("caractères que la vérification des liens n’accepte pas", fr); self.assertIn("chasse)\u00a0; il n’est donc pas ouvert", pages["fr"]); self.assertNotIn("ce n’est pas le fichier que ce texte nomme", fr)
                self.assertIn('data-ref-characters="NOT_ACCEPTED"', pages["en"])
                if state == "OTHER_FOLDER":
                    self.assertIn("a source with this file name is attached as FY2026/CLAIM_AUDIT.json", en)
                    self.assertIn("une source portant ce nom de fichier est jointe sous le nom FY2026/CLAIM_AUDIT.json", fr)
        refs, _l, pages = resolve("FY2026/CLAIM_AUDIT.json", "See FY2025/CLAIM_AUDIT.json.")          # a real other folder keeps its wording
        self.assertEqual(refs, [("FY2025/CLAIM_AUDIT.json", "OTHER_FOLDER")]); self.assertIn("not the file this text names", words(pages["en"]))


if __name__ == "__main__":
    unittest.main()
