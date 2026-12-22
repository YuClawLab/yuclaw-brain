"""R03-52 xw: the EN and FR funding-workbook FX exports trace from the editable named input to Result!B1 (package XML only, tools/r0352_wb_fx_trace.py).
Expected values are written from the fictional plan: ops 7000 CAD thousands at 1.6 CAD per USD -> 1/1600 USD millions; RENT 400 EUR thousands at 0.8 EUR per USD -> 1/800."""
import importlib.util
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import test_v10_r0352_xw_wb_result as T                                          # noqa: E402
from v9.delta import fplan as FP, research as R, rproject as P, wbfund as WB      # noqa: E402

_spec = importlib.util.spec_from_file_location("trace", pathlib.Path(__file__).parents[1] / "tools" / "r0352_wb_fx_trace.py")
TR = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(TR)
OLD = pathlib.Path(__file__).parent / "fixtures" / "r0352_xw" / "r0351_fx_handoff"


class Trace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); d = T.Desk(cls.tmp.name + "/ws"); d.root.mkdir(parents=True); R.mark_isolated(d.root, "t")
        pr = P.create(d, name="x", question="q"); p = T.fx_plan(); rec = FP.save(d, p, FP.preview(p)["token"], project=pr["id"]); cls.rep = {}
        for lang in ("en", "fr"):
            ex = WB.export(d, rec, project=pr["id"], editable=["ops", "PAY"], lang=lang, folder=d.root / "ex")
            cls.rep[lang] = TR.report((d.root / "ex" / ex["body"]["file"]).read_bytes())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_graph_closed_and_reaches_inputs(self):
        for lang, r in self.rep.items():
            with self.subTest(lang=lang):
                self.assertEqual(r["undefined_or_cyclic"], []); self.assertEqual(r["external_or_sheet_refs_in_formulas"], [])
                self.assertTrue({"AMT_POO_OPS", "AMT_POO_USD", "AMT_OBL_PAY", "FXV_OPS", "FXV_RENT", "REGION_PROBE", "RESULT_NOT_EXACT", "RESULT_REGION"} <= set(r["names_reached_from_b1"]))
                self.assertEqual(r["defined_names"]["ARITH_END"].replace("$", ""), "Result!B1")

    def test_live_row_cad_thousands(self):
        for lang, r in self.rep.items():
            with self.subTest(lang=lang):
                ops = next(x for x in r["fx_rows"] if x["item"] == "ops")
                self.assertEqual((ops["fx_cell"], ops["input_cell"], ops["input_unit"], ops["plan_unit"], ops["rate_cell"]), ("FX!L11", "Inputs!F4", "CAD thousands", "USD millions", "FX!A6"))
                self.assertEqual(ops["fx_content"]["formula"], "AMT_POO_OPS/1600"); self.assertEqual(ops["factor_from_text"], "1/1600")
                self.assertTrue(ops["literal_matches_rate_and_units"] and ops["formula_reads_its_own_input"] and ops["literal_exact_in_double"])

    def test_fixed_row_eur_thousands(self):
        for lang, r in self.rep.items():
            with self.subTest(lang=lang):
                rent = next(x for x in r["fx_rows"] if x["item"] == "RENT")
                self.assertEqual((rent["fx_cell"], rent["input_cell"], rent["rate_cell"], rent["factor_from_text"]), ("FX!L12", "Inputs!F6", "FX!A7", "1/800"))
                self.assertTrue(rent["fixed_value_matches_input_times_factor"])

    def test_r0351_specimens_trace_same_rows(self):
        for lang in ("EN", "FR"):
            with self.subTest(lang=lang):
                r = TR.report((OLD / f"FX_{lang}.xlsx").read_bytes()); ops = next(x for x in r["fx_rows"] if x["item"] == "ops")
                self.assertEqual((ops["fx_cell"], ops["input_cell"], ops["fx_content"]["formula"]), ("FX!L11", "Inputs!F4", "AMT_POO_OPS/1600"))
                self.assertEqual(r["undefined_or_cyclic"], [])


if __name__ == "__main__":
    unittest.main()
