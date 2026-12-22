"""R03-43 xf4 (IR43-S4-04): a file named in a draft can open its attached source only when every character of the path is allow-listed
([A-Za-z0-9._-] segments separated by '/' after NFC and backslash normalisation). Any other character (look-alike slashes U+2215, U+FF0F,
U+29F5, a fullwidth letter, a drive colon, '~', '%', a doubled separator) makes it a named reference that is never opened.

Expected outcomes were written first (evidence_r0343_*/xf4/EXPECTED_S4_04.json). Synthetic item body; function level and the page fragment.
Worker check (Claude). Fails on 0ca8233b: 'FY2025\u2215CLAIM_AUDIT.json' was cut to CLAIM_AUDIT.json, ATTACHED to FY2026/CLAIM_AUDIT.json, with an
open link; 'C:/FY2025/CLAIM_AUDIT.json' and 'FY2025\\\\/CLAIM_AUDIT.json' were not named at all."""
import re
import unittest

from v9.delta import content_review as C, content_review_view as V

SRC = [{"document": "FY2026/CLAIM_AUDIT.json", "sha256": "b" * 64}]


def resolve(txt, fr=""):
    body = {"texts": {"en": {"proposed": txt}, "fr": {"proposed": fr}}, "sources": SRC}
    refs = C.resolve_references(body)
    out = {}
    for lang in ("en", "fr"):
        out[lang] = V._refs_html(lang, [dict(r, bytes=None) for r in refs], lambda sha: f"/content/source?sha={sha}")
    return [(r["ref"], r["state"]) for r in refs], bool(re.search(r"data-open-cited=", out["en"] + out["fr"]))


class LookAlikes(unittest.TestCase):
    def test_look_alike_slashes_and_fullwidth_letter_never_open(self):
        for ref in ("FY2025\u2215CLAIM_AUDIT.json", "FY2025\uff0fCLAIM_AUDIT.json", "FY2025\u29f5CLAIM_AUDIT.json", "\uff26Y2026/CLAIM_AUDIT.json",
                    "FY2025%2FCLAIM_AUDIT.json", "C:/FY2025/CLAIM_AUDIT.json", "~/FY2025/CLAIM_AUDIT.json",
                    "FY2025\\\\/CLAIM_AUDIT.json", "FY2025:CLAIM_AUDIT.json"):
            for txt, fr in ((f"See {ref}.", ""), ("", f"Voir {ref}.")):
                with self.subTest(ref=ref, fr=bool(fr)):
                    refs, link = resolve(txt, fr)
                    self.assertFalse(link); self.assertEqual(refs, [(ref, "OTHER_FOLDER")])

    def test_allowed_paths_still_open(self):
        for txt in ("See FY2026/CLAIM_AUDIT.json.", "See CLAIM_AUDIT.json.", "See ../FY2026/CLAIM_AUDIT.json", "See **../FY2026/CLAIM_AUDIT.json**",
                    "See [audit](../FY2026/CLAIM_AUDIT.json)", "See `FY2026\\CLAIM_AUDIT.json`", "Voir «\u00a0FY2026/CLAIM_AUDIT.json\u00a0»."):
            with self.subTest(txt=txt):
                refs, link = resolve(txt)
                self.assertEqual([s for _, s in refs], ["ATTACHED"]); self.assertTrue(link)

    def test_nfc_does_not_fold_compatibility_forms(self):
        self.assertEqual(C._norm_ref("\uff26Y2026\uff0fa.json"), "\uff26Y2026\uff0fa.json")         # NFC, never NFKC: a fullwidth form stays unsafe
        self.assertEqual(C.references("\uff26Y2026/a.json"), []); self.assertEqual(C.unsure_references("\uff26Y2026/a.json"), ["\uff26Y2026/a.json"])

    def test_other_names_and_urls(self):
        self.assertEqual(resolve("See C:\\Users\\me\\OTHER.json"), ([("C:\\Users\\me\\OTHER.json", "NOT_ATTACHED")], False))
        self.assertEqual(resolve("See https://x.invalid/a.json and file:///x/CLAIM_AUDIT.json"), ([], False))
        self.assertEqual(resolve("See FY2025\u2215OTHER.json"), ([("FY2025\u2215OTHER.json", "NOT_ATTACHED")], False))


if __name__ == "__main__":
    unittest.main()
