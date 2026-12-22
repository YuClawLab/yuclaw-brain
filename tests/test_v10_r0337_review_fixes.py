"""R03-37: the nine defects an internal review reproduced before sealing (evidence review/REVIEW_FINDINGS.json), each with its input. FICTIONAL data."""
import html
import io
import json
import pathlib
import sys
import tempfile
import time
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0333_full_exact import mkspec  # noqa: E402
from test_v10_r0336_units import case, inputs  # noqa: E402
from test_v10_r0337_w02_inverse import BASE, due  # noqa: E402
from v9.delta import financing_view as FV, qinverse as Q, qinverse_view as QV, scenario_package as SP, thesis as T, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


class Inverse(unittest.TestCase):
    def setUp(self):
        self.c = case("USD thousands; million shares", 1, 1, [due(**{"2027": "70.125"})])

    def test_current_value_exactly_on_a_strict_threshold(self):
        s = mkspec(self.c, dict(BASE, operating_cash={"2027": "60.125"}), operator=">"); r = Q.solve(s, self.c, "operating_cash.2027", "0", "100"); self.assertEqual((r["outcome"], r["required"], r["bound"], r["direction"]), ("SOLVED", "60.125", "EXCLUSIVE", "INCREASE"))
        self.assertIn("more than", QV.result_html(r, "en")); r = Q.solve(s, self.c, "operating_cash.2027", "0", "100", increment="0.01"); self.assertEqual((r["required"], r["after"]["status"], r["nearest_permitted_short_of_it"]["holds"]), ("60.13", "HOLDS", False))

    def test_permitted_step_counts_when_both_limits_are_equal_and_a_narrow_gap_is_explained(self):
        s = mkspec(self.c, BASE)
        for lo, hi in (("60.125", "60.125"), ("60.125", "60.9")):
            r = Q.solve(s, self.c, "operating_cash.2027", lo, hi, increment="1"); self.assertEqual((r["outcome"], r["best"]["holds_only_between_permitted_amounts"]), ("NO_SOLUTION_IN_DOMAIN", True)); self.assertIn("data-between", QV.result_html(r, "fr"))
        self.assertEqual(Q.solve(s, self.c, "operating_cash.2027", "60.125", "60.125")["required"], "60.125")

    def test_superscript_digit_and_french_spaces(self):
        with self.assertRaises(DeltaRefusal):
            Q.solve(mkspec(self.c, BASE), self.c, "operating_cash.2027", "0", "100", cap="²")
        self.assertEqual([QV._in(x, "fr") for x in ("900 000,5", "900 000", "900 000")], ["900000.5", "900000", "900000"])

    def test_a_changed_question_drops_the_old_search(self):
        s = mkspec(self.c, BASE); r = Q.solve(s, self.c, "operating_cash.2027", "0", "100", increment="0.01"); d = Q.draft(s, self.c, r, {"thesis_id": "T", "version": 1, "spec_digest": s["spec_digest"]}); c2 = json.loads(json.dumps(self.c)); c2["obligations"][0]["schedule"]["2027"] = "71"; c2["version"] = 2
        with tempfile.TemporaryDirectory() as t:
            st = T.ThesisStore(pathlib.Path(t) / "q"); st.save_case(self.c); st.save_case(c2); self.assertIn("inverse_witness", st.save(d, thesis_id="Q-FICT-1")["spec"]); n = st.save(T.rebind(d, c2, "later case"), thesis_id="Q-FICT-1"); self.assertEqual((n["version"], "inverse_witness" in n["spec"]), (2, False))


class Saved(unittest.TestCase):
    def test_an_older_scenario_never_changes_unit_silently(self):
        a, b = case("USD thousands; thousand shares", 1000, 1000), case("USD millions; million shares", 10 ** 6, 10 ** 6)
        with tempfile.TemporaryDirectory() as t:
            st = w.ScenarioStore(pathlib.Path(t) / "s"); r = st.save(a, "old", dict(inputs(1000), operating_cash={"2027": "2000"}), contract="legacy"); before = {p.name: p.read_bytes() for p in st.root.iterdir()}
            ro = st.reopen(b, r["scenario_id"]); self.assertEqual((ro["status"], ro["result"]), ("CASE_CHANGED", None)); self.assertIn("does not say in which unit", ro["limitation"])
            for fn in (lambda: st.duplicate(b, r["scenario_id"], "copy"), lambda: st.save(b, "old", r["assumptions"], scenario_id=r["scenario_id"]), lambda: st.migration(b, r["scenario_id"])):
                with self.assertRaises(DeltaRefusal):
                    fn()
            self.assertEqual({p.name: p.read_bytes() for p in st.root.iterdir()}, before); p = st.migration(b, r["scenario_id"], unit="USD thousands; thousand shares"); self.assertEqual((p["assumptions"]["operating_cash"]["2027"], p["after"]["waterfall"]["2027"]["per_share"]), ("2", "2/3"))


class Package(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.c = case("USD thousands; million shares", 1000, 10 ** 6); st = w.ScenarioStore(pathlib.Path(self.t.name) / "s"); r = st.save(self.c, "p", inputs(1000)); self.data = SP.build(self.c, st, r["scenario_id"])

    def forge(self, case_=None, rec=None, exp=None, man=None, raw=None):
        """A package whose digests were all recomputed by its attacker."""
        z = zipfile.ZipFile(io.BytesIO(self.data)); c, r, x, m = (json.loads(z.read(n)) for n in ("case.json", "record.json", "expected.json", "MANIFEST.json"))
        c = case_(c) if case_ else c; r = rec(r) if rec else r; x = exp(x) if exp else x
        if isinstance(r, dict):
            r["case_digest"] = w.digest(c); r["digest"] = w.digest({k: v for k, v in r.items() if k != "digest"})
        parts = {"case.json": SP._j(c), "record.json": SP._j(r), "expected.json": SP._j(x)} | (raw or {}); m["components"] = {k: SP._sha(v) for k, v in parts.items()}; m = man(m) if man else m; o = io.BytesIO()
        with zipfile.ZipFile(o, "w") as zz:
            for n, b in [("MANIFEST.json", SP._j(m))] + sorted(parts.items()):
                zz.writestr(n, b)
        return SP.verify(o.getvalue())

    def test_hostile_content_is_refused_quickly_and_never_served_raw(self):
        self.assertEqual(self.forge()["result"], "REPRODUCED"); st = lambda **k: (lambda d: dict(d, **k))  # noqa: E731
        bad = [dict(man=st(entity="APPLE INC")), dict(man=st(unit="USD units; shares")), dict(rec=st(version="1<script>alert(1)</script>")), dict(rec=st(entity="APPLE INC")), dict(rec=st(precision="none")), dict(rec=st(units="x")), dict(rec=st(assumptions=[])), dict(exp=lambda x: []), dict(case_=lambda c: []), dict(rec=lambda r: []),
               dict(case_=st(accounts=[{"key": "a", "kind": "project", "opening": {"value": "1"}, "label": {}}])), dict(case_=st(obligations=[{"key": "N", "kind": "convertible", "label": {}, "principal": "abc", "conversion_rate_per_1000": "0", "maturity": "2027-01-01"}])),
               dict(rec=lambda r: dict(r, assumptions=dict(r["assumptions"], opening_usable_cash="1e99999999"))), dict(rec=lambda r: dict(r, assumptions=dict(r["assumptions"], opening_usable_cash="1e1000000"))), dict(raw={"expected.json": b"[" * 200000})]
        for k in bad:
            t0 = time.perf_counter(); v = self.forge(**k); self.assertEqual(v["result"], "REFUSED", str(k)[:80]); self.assertLess(time.perf_counter() - t0, 3); self.assertNotIn("<script", FV.received_scenario_html("en", v))
        v = self.forge(rec=lambda r: dict(r, name="<b>x</b>")); self.assertEqual(v["result"], "REFUSED"); r = SP.verify(self.data); r["scenario"]["version"] = "<i>"; self.assertNotIn("<i>", FV.received_scenario_html("fr", r)); self.assertIn("&lt;i&gt;", FV.received_scenario_html("fr", r)); self.assertTrue(html)

    def test_huge_amount_is_refused_at_entry(self):
        with self.assertRaises(DeltaRefusal):
            w.contract_run(self.c, dict(inputs(1000), opening_usable_cash="1e1000000"), True)


if __name__ == "__main__":
    unittest.main()
