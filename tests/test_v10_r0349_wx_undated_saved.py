"""R03-49 wx (order s3B TIMING-UNDATED, gap 3): the stated-bound reading of undated receipts (undated.py) saved and reopened WITH the plan:
a new plan version under fplan-semantics/4.1 carrying yuclaw.fplan-undated-bounds/1, written only by preview -> confirm, shown side by side
with the unchanged default reading (UNKNOWN_INPUT). No owner choice is recorded: the default stays the plan's answer and its claim.
FICTIONAL figures; worker check (Claude), not independent.

Before (05967578): the bounds lived only in the page's query string; nothing could be saved; a plan carrying them was not a valid plan.

Independent expectations (hand arithmetic): opening 5, payment 20, undated receipt U. Bound 3: 5 + 3 = 8 < 20 -> CANNOT_CURE_WITHIN_STATED_BOUNDS.
Bound 15: 5 + 15 = 20 >= 20 -> MAY_BE_CURED."""
import html as _html
import json
import pathlib
import re
import tempfile
import unittest

from v9.delta import fcontrol as FC, fplan as FP, fterms_view as FTV, funding_view as FV, ppackage as PP, research as R, rproject as P, undated as UD
from v9.delta.contracts import DeltaRefusal

BOUNDS3 = {"U": {"max_amount": "3", "basis": "ASSUMPTION"}}


def plan(sem=FP.SEMANTICS_V4, amount="3"):
    p = FP._base("R03-49 wx undated (FICTIONAL)", opening={"as_of": FP._d(1), "pools": [FP._pool("5")]}, obligations=[FP._ob("P", 5, "20")],
                 receipts=[{"id": "U", "date": None, "amount": amount, "pool": "ops", "entity": FP.E0, "permitted_uses": FP.ANY, "label": "undated", "origin": "ASSUMPTION", "timing": "UNKNOWN"}])
    p["semantics"] = sem
    return p


def with_bounds(bounds=BOUNDS3, sem=FP.SEMANTICS_V4S):
    p = plan(sem); p["undated_bounds"] = {"schema": UD.SAVED_SCHEMA, "bounds": bounds}
    return p


def T(h):
    h = h.decode() if isinstance(h, bytes) else h
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).replace(" ", " ").replace(" ", " "), h


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class Engine(unittest.TestCase):
    def test_saved_reading_beside_unchanged_default(self):
        self.assertLess(5 + 3, 20)
        p = with_bounds(); r = FP.run(p)
        self.assertEqual(r["stated_undated"]["obligations"], {"P": "CANNOT_CURE_WITHIN_STATED_BOUNDS"})
        self.assertEqual((r["stated_undated"]["saved"], r["stated_undated"]["default_reading"]), (True, "UNKNOWN_INPUT"))
        self.assertEqual(FC.controlling(r, p)["classification"], "UNKNOWN_INPUT")                          # the default answer is unchanged
        self.assertIn("TIMING_UNKNOWN:U", r["claim"]["reasons"]); self.assertNotEqual(r["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")
        bare = with_bounds(); del bare["undated_bounds"]
        rb = FP.run(bare)                                                                                   # the answer itself is not changed by saved bounds
        self.assertEqual((r["obligation_states"], r["claim"], r["scenarios"]), (rb["obligation_states"], rb["claim"], rb["scenarios"]))
        self.assertGreaterEqual(5 + 15, 20)
        p15 = with_bounds({"U": {"max_amount": "15", "basis": "ASSUMPTION"}}); p15["receipts"][0]["amount"] = "15"
        self.assertEqual(FP.run(p15)["stated_undated"]["obligations"], {"P": "MAY_BE_CURED"})

    def test_versioned_and_refused_where_not_allowed(self):
        with self.assertRaises(DeltaRefusal) as cm:
            FP.run(with_bounds(sem=FP.SEMANTICS_V4))
        self.assertEqual(cm.exception.code, "FPLAN_SEMANTICS")
        for bad in ({"schema": "x", "bounds": BOUNDS3}, {"schema": UD.SAVED_SCHEMA, "bounds": {"U": {"max_amount": "-1", "basis": "ASSUMPTION"}}},
                    {"schema": UD.SAVED_SCHEMA, "bounds": {"U": {"max_amount": "3", "basis": "SOURCE"}}}, {"schema": UD.SAVED_SCHEMA, "bounds": {"U": {"max_amount": "3", "basis": "OWNER"}}}):
            p = plan(FP.SEMANTICS_V4S); p["undated_bounds"] = bad
            with self.assertRaises(DeltaRefusal) as cm:
                FP.run(p)
            self.assertEqual(cm.exception.code, "FPLAN_INPUT")


class Pages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root)
        self.pj = P.create(self.d, name="wx undated (fictional)", question="q")["id"]
        p = plan(); self.v1 = FP.save(self.d, p, FP.preview(p)["token"], project=self.pj)

    def page(self, lang, **q):
        return T(FTV.v_undated(self.d, lang, {"pid": [self.pj], "plan": [self.v1["id"]], **{k: [v] for k, v in q.items()}}, "c"))

    def form(self, h):
        m = re.search(r'<form method="post" action="([^"]+)" data-undated-save="1">(.*?)</form>', h, re.S); self.assertIsNotNone(m, "no save form")
        return {k: _html.unescape(v) for k, v in re.findall(r'name="([^"]+)" value="([^"]*)"', m[2])}

    def revs(self):
        return [x["revision"] for x in self.st.history(self.v1["id"])]

    def test_preview_confirm_reopen_side_by_side(self):
        t, h = self.page("en", go="1", ub_U="3", ubb_U="ASSUMPTION")
        self.assertIn("still short even if every undated item arrived at its stated maximum", t); self.assertIn('data-undated-default="UNKNOWN_INPUT"', h)
        self.assertEqual(self.revs(), [1])                                                                     # a GET writes nothing
        f = self.form(h)
        res = FV.post(self.d, "/project/funding/undated/save", f, {k: [v] for k, v in f.items()}, "en", "c")
        self.assertEqual(res[0], "redirect"); self.assertEqual(self.revs(), [1, 2])
        v2 = FP.plan_body(self.st.get(self.v1["id"], 2))
        self.assertEqual((v2["semantics"], v2["undated_bounds"]), (FP.SEMANTICS_V4S, {"schema": UD.SAVED_SCHEMA, "bounds": BOUNDS3}))
        self.assertNotIn("undated_bounds", FP.plan_body(self.st.get(self.v1["id"], 1)))                       # the parent version is unchanged
        again = FV.post(self.d, "/project/funding/undated/save", f, {k: [v] for k, v in f.items()}, "en", "c")   # a repeated confirmation writes nothing
        self.assertEqual(self.revs(), [1, 2]); self.assertEqual(again[0], "redirect")
        for lang, words in (("en", ["Bounds saved with plan version 2", "Default reading (unchanged)", "Saved with this plan version (your stated bounds)"]),
                            ("fr", ["Bornes enregistrées avec la version 2 du plan", "Lecture par défaut (inchangée) :", "toujours en manque même si chaque élément sans date"])):
            t, h = self.page(lang)                                                                             # reopened from the saved version
            for w in words:
                self.assertIn(w, t, lang)
            self.assertIn('name="ub_U" value="3"', h); self.assertNotIn('data-undated-save="1"', h)
        t, h = T(FV.v_funding(self.d, "fr", {"pid": [self.pj], "plan": [self.v1["id"]]}, "c"))               # the plan page shows both columns
        self.assertIn('data-undated-side-by-side="1"', h); self.assertIn("Lecture par défaut", t)

    def test_stale_preview_is_refused_and_form_kept(self):
        _t, h = self.page("fr", go="1", ub_U="3", ubb_U="ASSUMPTION"); f = self.form(h); f["ub_U"] = "15"
        res = FV.post(self.d, "/project/funding/undated/save", f, {k: [v] for k, v in f.items()}, "fr", "c")
        self.assertEqual(res[1], 409); self.assertEqual(self.revs(), [1]); self.assertIn('value="15"', res[2] if isinstance(res[2], str) else res[2].decode())

    def test_package_carries_and_older_reader_refuses(self):
        p = with_bounds(); v = FP.save(self.d, p, FP.preview(p)["token"], project=self.pj)
        pkg = PP.export3(self.d, P.get(self.d, self.pj)); out = PP.verify3(pkg)
        self.assertEqual(out["plans"]["state"], "REPRODUCED")
        import io, zipfile  # noqa: E401
        man = json.loads(zipfile.ZipFile(io.BytesIO(pkg)).read("MANIFEST.json"))
        self.assertIn(UD.SAVED_SCHEMA, man["required_semantics"])
        old = PP.SEMANTICS_IMPLEMENTED
        try:
            PP.SEMANTICS_IMPLEMENTED = tuple(x for x in old if x != UD.SAVED_SCHEMA); r = PP.verify3(pkg)
            self.assertEqual(r["integrity"]["code"], "PACKAGE_SCHEMA_UNSUPPORTED")
        finally:
            PP.SEMANTICS_IMPLEMENTED = old
        self.assertEqual(FP.compare([FP.plan_body(v)])["columns"][0]["undated_bounds"]["reading"], {"P": "CANNOT_CURE_WITHIN_STATED_BOUNDS"})


if __name__ == "__main__":
    unittest.main()
