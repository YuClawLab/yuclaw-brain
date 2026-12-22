"""R03-43 xe (order §09, rows A08.02 / A03.02): an amount-only change between two related funding-plan versions.

Before (4cfc2a72): /project/funding/compare put a plan and its source-revised child (FP-1@1 DUE 30 vs FP-5@1 DUE 28) side by side as
"Not comparable — differs in: obligation_set" (the raw key, also in French) with no numeric difference, and an earlier version of the
same plan could not be chosen at all ('FP-1@1' -> IndexError). Now: earlier versions can be pinned; when a RECORDED relationship links
the two versions (same plan's revision chain, or derived_from) and every obligation pairs one-to-one by id with the same date, use,
entity and currency, the page shows the amount changes and the exact differences (computed on the page, not saved). Without such a link,
or when an obligation's identity changed, no numeric difference is given and the reasons are named. fplan.compare() and its
result_digest are unchanged (base-vs-tree digests on the same records: xe/observed/compare_digests_*.json).
Expected values were written by hand first: evidence xe/EXPECTED/AMOUNT_MATCH_EXPECTED.json. FICTIONAL F15 practice data only.
worker check (Claude).
"""
import html
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, fplan as F, funding_view as FV, practice as PR, research as R, srcrev as SR


def _fixture(tmp):
    o = PR.init(pathlib.Path(tmp) / "a"); d = K.Desk(o["desk"]); f = PR.seed_f15(d, o["root"])
    SR.save(d, SR.preview_document(d, f["documents"]["s0"], f["documents"]["s1"], project=f["project"]))
    return d, R.ResearchStore(d.root)


def _revise(d, st, rid, fn):
    par = st.history(rid)[-1]; b = F.plan_body(par); fn(b)
    return F.save(d, b, F.preview(b, target=par)["token"], parent=par, project="PJ-1", name=par["name"])


def _match(st, a, b):
    ra, rb = st.get(*a), st.get(*b); cmp = F.compare([F.plan_body(ra), F.plan_body(rb)])
    return cmp, F.amount_match([ra, rb], cmp)[0]


def _page(d, lang, pl):
    pg = FV.v_compare(d, lang, {"pid": ["PJ-1"], "pl": pl, "lang": [lang]}, "x")
    return pg.decode() if isinstance(pg, bytes) else pg


class AmountMatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.d, cls.st = _fixture(cls.tmp.name)
        _revise(cls.d, cls.st, "FP-1", lambda b: b["obligations"][0].update(amount="25"))           # FP-1@2: amount only
        _revise(cls.d, cls.st, "FP-1", lambda b: b["obligations"][0].update(date="2027-01-10"))     # FP-1@3: the obligation's date changes

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_e1_source_revised_child(self):
        cmp, m = _match(self.st, ("FP-1", 1), ("FP-5", 1))
        self.assertFalse(cmp["comparable"]); self.assertEqual(cmp["mismatch"], [{"plan": 1, "differs": ["obligation_set"]}])
        self.assertEqual((m["state"], m["relationship"], m["amount_only"]), ("MATCHED", "DERIVED_FROM", True))
        self.assertEqual([(x["obligation"], x["first"], x["this"], x["delta"]) for x in m["amount_changes"]], [("DUE", "30", "28", "-2")])
        dd = m["differences"]; self.assertEqual(dd["end_cash"], ["0", "2", "2"]); self.assertEqual(dd["unpaid_total"][2], "0")
        self.assertEqual({k: dd["per_obligation"]["DUE"][k] for k in ("due", "paid", "unpaid")}, {"due": "-2", "paid": "-2", "unpaid": "0"})
        self.assertEqual([(c["item"], c["old"], c["new"]) for c in m["recorded_changes"]], [("DUE", "30", "28")])

    def test_e7_reverse_order(self):
        _, m = _match(self.st, ("FP-5", 1), ("FP-1", 1))
        self.assertEqual((m["state"], m["relationship"]), ("MATCHED", "DERIVED_FROM"))
        self.assertEqual([(x["first"], x["this"], x["delta"]) for x in m["amount_changes"]], [("28", "30", "2")]); self.assertEqual(m["differences"]["end_cash"], ["2", "0", "-2"])

    def test_e2_unrelated_plans_are_never_paired(self):
        _, m = _match(self.st, ("FP-1", 1), ("FP-2", 1))
        self.assertEqual(m["state"], "NOT_MATCHED"); self.assertIsNone(m["differences"])
        self.assertIn("NO_RECORDED_RELATIONSHIP", [r["code"] for r in m["reasons"]])

    def test_e3_revision_of_the_same_plan(self):
        _, m = _match(self.st, ("FP-1", 1), ("FP-1", 2))
        self.assertEqual((m["state"], m["relationship"], m["amount_only"]), ("MATCHED", "REVISION_OF_SAME_PLAN", True))
        self.assertEqual([(x["first"], x["this"], x["delta"]) for x in m["amount_changes"]], [("30", "25", "-5")])
        self.assertEqual(m["differences"]["end_cash"], ["0", "5", "5"]); self.assertEqual(m["differences"]["unpaid_total"][2], "0")

    def test_e4_identity_changed_gives_no_number(self):
        _, m = _match(self.st, ("FP-1", 1), ("FP-1", 3))
        self.assertEqual(m["state"], "NOT_MATCHED"); self.assertIsNone(m["differences"])
        r = next(r for r in m["reasons"] if r["code"] == "OBLIGATION_IDENTITY_CHANGED"); self.assertEqual(r["fields"], ["date"])
        self.assertEqual(r["values"]["date"], ["2027-01-03", "2027-01-10"])

    def test_compare_contract_unchanged(self):
        cmp, _ = _match(self.st, ("FP-1", 1), ("FP-5", 1))
        self.assertEqual(sorted(cmp), ["claims_not_made", "columns", "comparable", "differences_vs_first", "mismatch", "ranking", "result_digest", "schema", "semantics"])
        self.assertIsNone(cmp["differences_vs_first"])

    def test_page_en_fr(self):
        for lang, h, rel in (("en", "Same obligations, amounts changed", "made from the other version (recorded derivation)"),
                             ("fr", "Mêmes obligations, montants modifiés", "établie à partir de l’autre version (dérivation enregistrée)")):
            pg = _page(self.d, lang, ["FP-1@1", "FP-5"]); t = html.unescape(pg)
            self.assertIn('data-amount-match="MATCHED"', pg); self.assertIn(h, t); self.assertIn(rel, t)              # 4cfc2a72: no such section
            self.assertIn('data-am-delta="end_cash|2"', pg); self.assertIn('data-am-delta="DUE|due|-2"', pg); self.assertIn('data-compared="FP-1@1,FP-5@1"', pg)
            self.assertNotIn("obligation_set", re.sub(r"<pre>.*?</pre>", "", t, flags=re.S))                          # 4cfc2a72: the raw key was shown
            pg2 = html.unescape(_page(self.d, lang, ["FP-1@1", "FP-1@2"])); self.assertIn('data-am-relationship="REVISION_OF_SAME_PLAN"', pg2)   # 4cfc2a72: IndexError
            pg3 = _page(self.d, lang, ["FP-1@1", "FP-1@3"]); self.assertIn('data-amount-match="NOT_MATCHED"', pg3); self.assertIn('data-am-reason="OBLIGATION_IDENTITY_CHANGED"', pg3)
            self.assertNotIn("data-am-delta", pg3)
            pg4 = _page(self.d, lang, ["FP-1", "FP-2"]); self.assertIn('data-am-reason="NO_RECORDED_RELATIONSHIP"', pg4); self.assertNotIn("data-am-delta", pg4)
            if lang == "fr":
                self.assertIn("Lien enregistré\u00a0: ", t); self.assertIn("Versions comparées\u00a0: ", t); self.assertIn("Non comparable — diffère par\u00a0: ", t)
                for k, v in FV.CMPX["fr"].items():                                                    # the new French strings: typographic apostrophes, NBSP before ; : ! ?
                    self.assertNotIn("'", v, k); self.assertIsNone(re.search(r"[^\u00a0][;:!?]", v), k)

    def test_stale_or_foreign_pick_is_a_usable_refusal(self):
        for lang in ("en", "fr"):
            for pl in (["FP-99"], ["FP-4"], ["FP-1@9"], ["FP-1@x"]):                     # unknown, another project's plan, absent version, malformed
                pg = _page(self.d, lang, pl)
                self.assertIn('data-refusal="FPLAN_PICK"', pg); self.assertIn('name="pl"', pg); self.assertNotIn("Traceback", pg)
                self.assertNotIn(self.tmp.name, pg)


class OtherInputsAndBasis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.d, cls.st = _fixture(cls.tmp.name)

        def both(b):
            b["obligations"][0]["amount"] = "25"; b["opening"]["pools"][0]["amount"] = "35"
        _revise(cls.d, cls.st, "FP-1", both)                                                        # FP-1@2: amount and opening pool
        _revise(cls.d, cls.st, "FP-1", lambda b: b.update(horizon_end="2027-03-31"))                # FP-1@3: the horizon (basis) changes

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_e6_other_inputs_are_named(self):
        _, m = _match(self.st, ("FP-1", 1), ("FP-1", 2))
        self.assertEqual((m["state"], m["amount_only"], m["other_inputs_changed"]), ("MATCHED", False, ["opening"]))
        self.assertEqual(m["differences"]["end_cash"], ["0", "10", "10"])
        pg = _page(self.d, "en", ["FP-1@1", "FP-1@2"]); self.assertIn('data-am-other="opening"', pg); self.assertNotIn("data-am-amount-only", pg)

    def test_e8_basis_differs(self):
        _, m = _match(self.st, ("FP-1", 1), ("FP-1", 3))
        self.assertEqual(m["state"], "NOT_MATCHED"); self.assertIn("BASIS_DIFFERS", [r["code"] for r in m["reasons"]])


if __name__ == "__main__":
    unittest.main()
