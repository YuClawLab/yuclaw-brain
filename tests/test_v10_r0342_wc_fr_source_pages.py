"""R03-42 wc (A02.01, A02.03, A09.01): French text on the pinned-document page and the revision preview. Before: 'rien n a été modifié',
'aucun chiffre n est attribué' (no apostrophe) and an ordinary space before ':' and ';'. FICTIONAL practice data."""
import pathlib
import tempfile
import unittest

from v9.delta import desk as K, practice as PR, prep as PRP, project_view as V, revision_view as RV, rproject as P, srcrev as SR

NB = " "


def _t(x):
    import html
    return html.unescape(x.decode("utf-8") if isinstance(x, bytes) else x)


class FrenchSourcePages(unittest.TestCase):
    def test_document_not_on_file_and_pdf_notice(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); ws = t / "ws"; PRP.init(ws, label="wc (fictional)"); f = t / "x.pdf"; f.write_bytes(b"%PDF-1.4\n% FICTIONAL wc\n%%EOF\n")
            sha = PRP.add_document(ws, f, ticker="ZED", name="Zed (FICTIONAL)", url="fictional:wc/pdf", published="2026-10-01", retrieved="2026-12-01T00:00:00Z", title="FICTIONAL pdf", form="FICTIONAL")["sha256"]
            d = K.Desk(ws / "desk"); pid = P.create(d, name="wc (fictional)", question="?")["id"]
            h = _t(V.v_doc(d, "fr", {"pid": [pid], "sha": ["0" * 64]}, "c"))
            self.assertIn(f"Document introuvable{NB}: rien n’a été modifié.", h); self.assertNotIn("n a été", h)
            h = _t(V.v_doc(d, "fr", {"pid": [pid], "sha": [sha]}, "c"))
            self.assertIn(f"Document PDF{NB}: aucun chiffre n’est attribué à une colonne.", h)
            self.assertIn("That document is not on file; nothing was changed.", _t(V.v_doc(d, "en", {"pid": [pid], "sha": ["0" * 64]}, "c")))

    def test_revision_conflict_line(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "p"); d = K.Desk(o["desk"]); f = PR.seed_f15(d, o["root"])
            pv = SR.preview_document(d, f["documents"]["s0"], f["documents"]["s1"], project=f["project"])
            pv["diff"]["conflicts"] = [{"field": "currency", "detail": "the new snapshot is CAD; the dependent plan is USD: nothing is converted"}]
            h = _t(RV.preview_html("fr", pv, d))
            self.assertIn(f"{NB}: rien n’est converti{NB}; le contexte du brouillon dépendant doit être revérifié", h)
            self.assertIn(": the new snapshot is CAD; the dependent plan is USD: nothing is converted", _t(RV.preview_html("en", pv, d)))
            import re
            visible = re.sub(r"<pre.*?</pre>", "", re.sub(r"<[^>]+>", " ", re.sub(r"<pre.*?</pre>", "", h, flags=re.S)))
            self.assertNotIn("'", visible)                                                                   # typographic apostrophes only
            self.assertEqual(re.findall(r"\w [:;!?](?=\s)", visible), [])                                 # never an ordinary space before : ; ! ?
            self.assertIn(f"Nature de la révision{NB}:", h); self.assertIn(f"montant{NB}: 30 → 28", h); self.assertIn("mentionné dans un texte, sans chemin de dépendance retracé", h)
            en = _t(RV.preview_html("en", pv, d)); self.assertIn("amount: 30 → 28", en); self.assertIn("serialized reference without the required graph path", en)


if __name__ == "__main__":
    unittest.main()
