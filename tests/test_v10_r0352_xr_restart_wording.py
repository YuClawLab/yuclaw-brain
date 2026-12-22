"""R03-52 xr (lead order after 8a796d01): the restart preview said, for every history, that a later loss of the new file "is noticed
only when another record or an interrupted-save copy shows it". For the research history that understates detection: its head
(review/research.head.json, research-record/2) is rewritten by every save and shows a later loss on its own. The sentence is now chosen
per history kind (EN/FR); the other histories keep theirs. Expected text is written from the behaviour, not copied from output.
All data FICTIONAL (temporary folders only)."""
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import desk as K, history_restart as HR, research as R

ONLY = {"en": "a later loss of the new file is noticed only when another record or an interrupted-save copy shows it.",
        "fr": "une perte ultérieure du nouveau fichier n’est remarquée que si un autre enregistrement ou une copie d’enregistrement interrompu la montre."}


class Wording(unittest.TestCase):
    def test_research_sentence_names_the_head_en_fr(self):
        for lang, head_words, until in (("en", "noticed from review/research.head.json", "until the first save after the restart"),
                                        ("fr", "remarquée grâce à review/research.head.json", "jusqu’au premier enregistrement après la reprise")):
            w = " ".join(HR.effects("review/research.jsonl", lang))
            self.assertIn(head_words, w); self.assertIn(until, w)
            self.assertNotIn(ONLY[lang], w)
            if lang == "fr":
                self.assertNotIn(" ;", w.replace(" ;", "")); self.assertNotIn("'", w)

    def test_other_histories_keep_their_sentence(self):
        for lang in ("en", "fr"):
            for f in ("theses/theses.jsonl", "changes/cards.jsonl", "review/drafts.jsonl"):
                w = " ".join(HR.effects(f, lang)); self.assertIn(ONLY[lang], w); self.assertNotIn("research.head.json", w)
            self.assertEqual(len(HR.effects("review/research.jsonl", lang)), len(HR.effects("theses/theses.jsonl", lang)))


class ServedPreview(unittest.TestCase):
    def test_preview_of_a_lost_research_history_en_fr(self):
        from v9.delta import practice as PR
        t = pathlib.Path(tempfile.mkdtemp(prefix="r0352xr_rw_")); self.addCleanup(shutil.rmtree, t, True)
        d = K.Desk(PR.init(t / "w")["desk"]); st = R.ResearchStore(d.root)
        for i in range(2):
            st.save("NOTE", {"text": f"fictional note {i}"})
        st.path.write_bytes(b"")                                                                       # emptied: HEAD evidence, restartable
        for lang, want in (("en", "noticed from review/research.head.json"), ("fr", "remarquée grâce à review/research.head.json")):
            h = HR.v_restart(d, lang, {"file": ["review/research.jsonl"]}, "x").decode("utf-8")
            self.assertIn('name="digest"', h); self.assertIn(want, h.replace("&#x27;", "’")); self.assertNotIn(ONLY[lang], h.replace("&#x27;", "’"))


if __name__ == "__main__":
    unittest.main()
