"""R03-43 xf2 (IR43-S2-04): a file a draft names is matched to an attached source by its relative path, not by its base name.

Expected outcomes were written first (evidence_r0343_*/xf2/EXPECTED/EXPECTED_XF2.json). FICTIONAL bodies. Worker check (Claude).
The leading ./ and ../ of a draft's path only say where the draft's folder was; the folders it names must end the attached document's
recorded path. A same-named file from another folder is OTHER_FOLDER: named on the page (EN/FR), never given an 'open' link."""
import unittest

from v9.delta import content_review as CR, content_review_view as CV

A, B = "a" * 64, "b" * 64


def body(en, fr, *sources):
    return {"texts": {"en": {"current": None, "proposed": en}, "fr": {"current": None, "proposed": fr}},
            "sources": [{"document": d, "sha256": h, "supports": {"en": "x", "fr": "x"}} for d, h in sources]}


def states(b):
    return [(r["ref"], r["state"], r["sha256"]) for r in CR.resolve_references(b)]


class ReferencePath(unittest.TestCase):
    def test_reviewer_case_another_folder_is_not_attached(self):
        b = body("The 2025 audit (../FY2025/CLAIM_AUDIT.json) found no gap.", "L’audit 2025 (../FY2025/CLAIM_AUDIT.json) n’a trouvé aucun écart.", ("FY2026/CLAIM_AUDIT.json", A))
        r = CR.resolve_references(b)
        self.assertEqual([(x["state"], x["sha256"], x["document"]) for x in r], [("OTHER_FOLDER", None, "FY2026/CLAIM_AUDIT.json")])
        link = lambda sha: f"/project/content?pid=PJ-1&item=X&src={sha}"  # noqa: E731
        for lang, words in (("en", "attached from another folder"), ("fr", "joint depuis un autre dossier")):
            h = CV._refs_html(lang, [dict(x, bytes=None) for x in r], link)
            self.assertNotIn("data-open-cited", h); self.assertIn('data-ref-state="OTHER_FOLDER"', h); self.assertIn(words, h)
            self.assertIn('data-ref-document="FY2026/CLAIM_AUDIT.json"', h)

    def test_the_named_folder_picks_its_own_version(self):
        b = body("See ../FY2025/CLAIM_AUDIT.json and ../CLAIM_AUDIT.json.", "Voir ../FY2025/CLAIM_AUDIT.json et ../CLAIM_AUDIT.json.", ("FY2025/CLAIM_AUDIT.json", A), ("FY2026/CLAIM_AUDIT.json", B))
        self.assertEqual(states(b), [("../FY2025/CLAIM_AUDIT.json", "ATTACHED", A), ("../CLAIM_AUDIT.json", "AMBIGUOUS", None)])

    def test_folders_end_the_recorded_path_and_traversal_is_never_resolved(self):
        cases = [("../CLAIM_AUDIT_ZZ.json", "content_r0323/CLAIM_AUDIT_ZZ.json", "ATTACHED"), ("FY2025/CLAIM_AUDIT.json", "data/FY2025/CLAIM_AUDIT.json", "ATTACHED"),
                 ("./fy2025/claim_audit.json", "./FY2025/CLAIM_AUDIT.json", "ATTACHED"), ("a/../FY2026/CLAIM_AUDIT.json", "FY2026/CLAIM_AUDIT.json", "OTHER_FOLDER"),
                 ("data/FY2025/CLAIM_AUDIT.json", "FY2025/CLAIM_AUDIT.json", "OTHER_FOLDER"), ("../cards/ZZNR.json", "cards/OTHER.json", "NOT_ATTACHED")]
        for ref, doc, want in cases:
            self.assertEqual(states(body(f"See {ref}.", f"Voir {ref}.", (doc, A)))[0][1], want, (ref, doc))

    def test_an_attached_row_names_the_document_it_opens(self):
        r = CR.resolve_references(body("See ../FY2025/CLAIM_AUDIT.json.", "Voir ../FY2025/CLAIM_AUDIT.json.", ("FY2025/CLAIM_AUDIT.json", A)))
        h = CV._refs_html("en", [dict(x, bytes=None) for x in r], lambda sha: f"/x?src={sha}")
        self.assertIn(f'data-open-cited="{A}"', h); self.assertIn('attached as <code data-ref-document="FY2025/CLAIM_AUDIT.json">', h)


if __name__ == "__main__":
    unittest.main()
