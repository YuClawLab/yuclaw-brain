"""R03-42 wh: R0342-WH-LANG-01. The English/French number check read an exhibit identifier ("Exhibit 99.1" / "pièce 99.1") as the
decimal 99.1 in English but as the two numbers 99 and 1 in French, so three of the eight v2 review texts (B4, B7, B8) were reported as
stating different numbers and could not be accepted at all. Exhibit identifiers are now compared as identifiers: the same exhibit in both
languages matches, a different exhibit is still a difference. All data is FICTIONAL. Expected outcomes were written first in
evidence_r0342_*/wh/EXPECTED/."""
import pathlib
import tempfile
import unittest

from v9.delta import content_review as CR, desk as K, owner_auth as OA, practice as PR, rproject as P
from v9.delta.contracts import DeltaRefusal

pair = lambda en, fr: {"en": en, "fr": fr}  # noqa: E731
EN = "Fictional Corp reported USD 7.4bn of cash at 2026-09-30 (Form 6-K, Exhibit 99.1, 2026-11-12). Our scenario gap is USD 14.4bn."
FR = "Fictional Corp déclarait 7,4 G$ US de trésorerie au 2026-09-30 (formulaire 6-K, pièce 99.1, 2026-11-12). L’écart de notre scénario est de 14,4 G$ US."


def texts(en=EN, fr=FR):
    return {"en": {"current": None, "proposed": en}, "fr": {"current": None, "proposed": fr}}


class ExhibitIdentifiers(unittest.TestCase):
    def test_the_same_exhibit_in_both_languages_is_not_a_number_difference(self):
        self.assertEqual(CR.language_check(texts())["state"], "SAME")
        for en_w, fr_w in (("Exhibit 99.1", "pièce 99.1"), ("Ex. 99.2", "pièce 99.2"), ("Exhibits 99.1", "pièces 99.1"), ("Exhibit 10.1", "Pièce 10.1")):
            self.assertEqual(CR.language_check(texts(EN.replace("Exhibit 99.1", en_w), FR.replace("pièce 99.1", fr_w)))["state"], "SAME", (en_w, fr_w))

    def test_a_different_exhibit_is_still_a_difference(self):
        lc = CR.language_check(texts(fr=FR.replace("pièce 99.1", "pièce 99.2")))
        self.assertEqual(lc["state"], "DIFFERENT"); self.assertEqual(lc["differences"][0]["what"], "numbers")
        self.assertEqual(CR.language_check(texts(fr=FR.replace("pièce 99.1, ", "")))["state"], "DIFFERENT")

    def test_real_numbers_are_still_compared(self):
        self.assertEqual(CR.language_check(texts(fr=FR.replace("14,4", "14,2")))["state"], "DIFFERENT")
        self.assertEqual(CR.language_check(texts(fr=FR.replace("7,4", "7.4")))["state"], "DIFFERENT")       # a decimal point in French is not read as 7,4


class AcceptIsPossible(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "ws"); self.d = K.Desk(o["desk"])
        self.pj = P.create(self.d, name="Exhibit ids (fictional)", question="q")["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def item(self, fr=FR):
        return {"key": "FICT-EXHIBIT", "content_kind": "BRIEF", "entity": "ZZNR", "title": pair("Fictional exhibit text", "Texte fictif avec pièce"), "fictional": True,
                "texts": texts(fr=fr), "sources": [], "scope": pair("One sentence.", "Une phrase."), "assumptions": [], "unresolved": []}

    def test_a_text_citing_an_exhibit_can_be_accepted_and_a_wrong_exhibit_cannot(self):
        r = CR.save(self.d, self.item(), project=self.pj)
        p = CR.payload(self.d, r["id"], r["revision"], "ACCEPT", "")                       # on 3dee21eb: CONTENT_LANGUAGES_DIFFER
        d = CR.record(self.d, p, OA.ACTIONS.confirm(self.d.root, OA.ACTIONS.preview(self.d.root, CR.OPERATION, p)["op_id"], p))
        self.assertEqual((d["decision"], CR.state(self.d, CR.get(self.d, r["id"]))["state"]), ("ACCEPT", "ACCEPT"))
        r2 = CR.revise(self.d, r["id"], r["revision"], {"fr": FR.replace("pièce 99.1", "pièce 99.2")})
        with self.assertRaises(DeltaRefusal) as e:
            CR.payload(self.d, r2["id"], r2["revision"], "ACCEPT", "")
        self.assertEqual(e.exception.code, "CONTENT_LANGUAGES_DIFFER")


if __name__ == "__main__":
    unittest.main()
