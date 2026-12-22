"""R03-43 xf3 (IR43-S3-06): the calendar workbook's dated-answer sheet carries the read-time input note ACCOUNT_CURRENCY_NOT_CONVERTED
beside the dated answer (EN and FR), like the calendar page; a calendar without input notes exports the sheet as before.

Expected outcomes were written first (evidence_r0343_*/xf3/EXPECTED_XF3.json). FICTIONAL practice workspace. Worker check (Claude).
Fails on 36ad8d6f: the workbook stated FAILS / 'paid 50, unpaid 50' with no account-currency note anywhere."""
import copy
import io
import pathlib
import tempfile
import unittest

from openpyxl import load_workbook

from v9.delta import desk as K, paycal as PC, practice as PR, rproject as P, wb_return as WR

NB = " "


class WorkbookAccountNote(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = K.Desk(PR.init(pathlib.Path(self.tmp.name) / "ws")["desk"])
        pj = P.create(self.d, name="xf3 wb (fictional)", question="q"); self.pj = P.add_member(self.d, pj, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})

    def tearDown(self):
        self.tmp.cleanup()

    def export(self, account_ccy, name):
        c = copy.deepcopy(dict(PR.calendar_period_payment("CAD"), schema=PC.SCHEMA_EXACT))
        if account_ccy:
            c["accounts"][0]["currency"] = account_ccy
        sc = PC.save(self.d, c, project=self.pj["id"], name=name); self.pj = P.add_member(self.d, self.pj, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]})
        out = {}
        for lang in ("en", "fr"):
            ex = WR.export(self.d, self.pj, "ZZNR-T1", 1, sc, {"IN_OC_2027": {"item": "receipt", "field": "amount"}}, lang=lang)
            wb = load_workbook(io.BytesIO((pathlib.Path(self.d.root) / "workbooks/exports" / ex["body"]["file"]).read_bytes()))
            out[lang] = [(r[0], r[1]) for r in wb[WR.EXPLAIN_SHEET[lang]].iter_rows(values_only=True)]
        return out

    def test_reviewer_case_note_beside_the_dated_answer(self):
        rows = self.export("USD", "cal-usd-account")
        for lang, label, may, word in (("en", "Dated answer (YUCLAW, recorded at export)", "The answer may be wrong.", "FAILS"),
                                       ("fr", "Réponse datée (YUCLAW, enregistrée à l’exportation)", "La réponse peut être fausse.", "ÉCHOUE")):
            r = rows[lang]; i = next(n for n, x in enumerate(r) if x[0] == label)
            self.assertEqual(r[i][1], word)
            note = r[i + 1][1]
            self.assertTrue(note.startswith("ACCOUNT_CURRENCY_NOT_CONVERTED — "), note); self.assertIn(may, note); self.assertIn("USD", note); self.assertIn("CAD", note)
            if lang == "fr":
                self.assertIn(f"cal-usd-account{NB}:", note); self.assertNotIn("'", note + r[i + 1][0])
                self.assertEqual(r[i + 1][0], "Note sur les entrées de la réponse datée (lue à l’exportation)")
            else:
                self.assertEqual(r[i + 1][0], "Input note for the dated answer (read at export)")

    def test_same_currency_calendar_has_no_note_row(self):
        rows = self.export(None, "cal-cad")
        for lang in ("en", "fr"):
            self.assertFalse([x for x in rows[lang] if x[1] and "ACCOUNT_CURRENCY_NOT_CONVERTED" in str(x[1])])
            self.assertFalse([x for x in rows[lang] if x[0] in ("Input note for the dated answer (read at export)", "Note sur les entrées de la réponse datée (lue à l’exportation)")])


if __name__ == "__main__":
    unittest.main()
