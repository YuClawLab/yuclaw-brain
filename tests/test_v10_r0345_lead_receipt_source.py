"""R03-45 lead (R0345-ZC-04, found by worker zc): a question's dated receipt with origin SOURCE names a saved citation context and is
stored as stated by that source, but any typed amount was accepted (999 or 0.00003 when the context cites 30). Now the amount must be the
cited value in the case's money unit; nothing is converted. Assumptions are unaffected. FICTIONAL practice workspace (zc probe setup)."""
import pathlib
import tempfile
import unittest


class SourceReceiptIsTheCitedValue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta import citectx as CX, desk as K, practice as PR
        cls.td = tempfile.TemporaryDirectory()
        o = PR.init(pathlib.Path(cls.td.name) / "ws"); cls.d = K.Desk(o["desk"])
        f = PR.seed_f15(cls.d, o["root"], with_question=True); Q = f["Q"]
        p = CX.propose(cls.d, Q["question"]["tid"], 1, Q["facts"]["due"])
        cls.c = CX.save(cls.d, CX.draft(p, {"currency": "USD"}, use_source_mapping=False), project=f["project"])
        cls.cited = cls.c["body"]["citation"]["value"]; cls.unit = cls.c["body"]["citation"].get("unit")

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def _form(self, amt, origin="SOURCE", note=""):
        return {"rc_on": "1", "rc_1_label": "Cited receipt (fictional)", "rc_1_amount": amt, "rc_1_date": "2027-01-03", "rc_1_origin": origin,
                "rc_1_ref": f'{self.c["id"]}@1' if origin == "SOURCE" else "", "rc_1_note": note}

    def _run(self, amt, case=None, **kw):
        from v9.delta import authoring as A
        rows, probs = A.receipts_from_form(self.d, self._form(amt, **kw), case)
        return rows, [p_["code"] for p_ in probs], probs

    def test_the_cited_value_is_accepted(self):
        rows, codes, _ = self._run(self.cited)
        self.assertEqual(codes, []); self.assertEqual(rows[0]["origin"], "SOURCE")

    def test_another_amount_is_refused_in_both_languages(self):
        for amt in ("999", "0.00003"):
            rows, codes, probs = self._run(amt)
            self.assertIsNone(rows, amt); self.assertEqual(codes, ["RECEIPT_SOURCE_VALUE"], amt)
            self.assertIn(self.cited, probs[0]["en"] if "en" in probs[0] else str(probs[0]))
            self.assertIn("hypothèse", str(probs[0]))

    def test_a_different_case_unit_is_refused_and_nothing_is_converted(self):
        rows, codes, _ = self._run(self.cited, case={"unit": "USD thousands; shares"})
        self.assertIsNone(rows); self.assertEqual(codes, ["RECEIPT_SOURCE_UNIT"])

    def test_the_same_case_unit_is_accepted(self):
        from v9.delta import srcrev as SR
        cur, scale = SR._unit_pair(self.unit)
        name = {1: "", 1000: " thousands", 10 ** 6: " millions", 10 ** 9: " billions"}[scale]
        rows, codes, _ = self._run(self.cited, case={"unit": f"{cur}{name}; million shares"})
        self.assertEqual(codes, [])

    def test_an_assumption_with_any_amount_is_unchanged(self):
        rows, codes, _ = self._run("999", origin="ASSUMPTION", note="fictional assumption")
        self.assertEqual(codes, []); self.assertEqual(rows[0]["amount"], "999")


if __name__ == "__main__":
    unittest.main()
