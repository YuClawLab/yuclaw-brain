"""R03-43 xf3 (IR43-S3-04): a file named in a draft with Windows separators ('\\') is matched folder by folder like '/', so
FY2025\\CLAIM_AUDIT.json never opens the attached FY2026/CLAIM_AUDIT.json; a backslash path whose folders cannot be read with certainty
(drive letter, doubled backslash) is named and never opened.

Expected outcomes were written first (evidence_r0343_*/xf3/EXPECTED_XF3.json). Synthetic item body; function level and the page fragment.
Worker check (Claude). Fails on 36ad8d6f: 'FY2025\\CLAIM_AUDIT.json' was reduced to CLAIM_AUDIT.json, ATTACHED, with an open link."""
import re
import unittest

from v9.delta import content_review as C, content_review_view as V

SRC = [{"document": "FY2026/CLAIM_AUDIT.json", "sha256": "b" * 64}]


def resolve(txt, fr=""):
    body = {"texts": {"en": {"proposed": txt}, "fr": {"proposed": fr}}, "sources": SRC}
    refs = C.resolve_references(body)
    h = V._refs_html("en", [dict(r, bytes=None) for r in refs], lambda sha: f"/content/source?sha={sha}")
    return [(r["ref"], r["state"]) for r in refs], bool(re.search(r"data-open-cited=", h))


class BackslashReferences(unittest.TestCase):
    def test_reviewer_cases(self):
        self.assertEqual(resolve("The audit is in FY2025/CLAIM_AUDIT.json."), ([("FY2025/CLAIM_AUDIT.json", "OTHER_FOLDER")], False))
        self.assertEqual(resolve("The audit is in FY2025\\CLAIM_AUDIT.json."), ([("FY2025\\CLAIM_AUDIT.json", "OTHER_FOLDER")], False))
        self.assertEqual(resolve("", "L’audit est dans ..\\FY2025\\CLAIM_AUDIT.json."), ([("..\\FY2025\\CLAIM_AUDIT.json", "OTHER_FOLDER")], False))

    def test_the_right_folder_with_backslashes_still_opens(self):
        for txt in ("See FY2026\\CLAIM_AUDIT.json.", "See ..\\FY2026\\CLAIM_AUDIT.json.", "See .\\FY2026/CLAIM_AUDIT.json.", "See CLAIM_AUDIT.json."):
            refs, link = resolve(txt)
            self.assertEqual([s for _, s in refs], ["ATTACHED"], txt); self.assertTrue(link, txt)

    def test_uncertain_backslash_paths_are_named_and_never_opened(self):
        for txt in ("See C:\\Users\\me\\FY2026\\CLAIM_AUDIT.json", "See FY2026\\\\CLAIM_AUDIT.json", "See \\\\server\\share\\CLAIM_AUDIT.json",
                    "See FY 2025\\CLAIM_AUDIT.json"):
            refs, link = resolve(txt)
            self.assertFalse(link, txt); self.assertTrue(refs, txt)
            self.assertTrue(all(s == "OTHER_FOLDER" for _, s in refs), (txt, refs))
        refs, link = resolve("See C:\\Users\\me\\OTHER.json")
        self.assertEqual((refs, link), ([("C:\\Users\\me\\OTHER.json", "NOT_ATTACHED")], False))

    def test_texts_without_backslash_are_unchanged(self):
        self.assertEqual(C.unsure_references("See ../FY2026/CLAIM_AUDIT.json and https://x.invalid/a.json"), [])
        self.assertEqual(C.references("See ../FY2026/CLAIM_AUDIT.json"), ["../FY2026/CLAIM_AUDIT.json"])


if __name__ == "__main__":
    unittest.main()
