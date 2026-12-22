"""R03-48 wf (R-RISK-DASH, reproduced by wj on 50cdd5b0): /project/risks for the practice workspace (practice-init --question-journey
--action-sources --financing --funding, project PJ-1) listed every funding plan whose cited source contexts are all SUPPORTED as
"Input without a source": "Which value or date triggered it: —", "Find the source document for —" (FR "Trouver le document source de —")
and "Source context SUPPORTED: DUE" next to "No source document is cited". SUPPORTED is the good state of a source context (citectx.STATES).
Fixed: a SUPPORTED context is not a finding; a stale or conflicting one names its item, its state in words (EN/FR) and its cited context.
Fails on bc4394ce/1b16cc9e (evidence wf/before_1b16cc9e_risk_dash.txt). FICTIONAL practice data in a temp dir. Worker check (Claude)."""
import copy
import html as _html
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
N = lambda h: " ".join(_html.unescape(re.sub(r"(?s)<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h))).split())  # noqa: E731


class RiskDash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = tempfile.TemporaryDirectory(); ws = pathlib.Path(cls.t.name) / "ws"
        subprocess.run([sys.executable, "-B", "-m", "v9.delta", "practice-init", str(ws), "--question-journey", "--action-sources", "--financing", "--funding"],
                       cwd=ROOT, check=True, capture_output=True)
        from v9.delta import desk as K
        cls.d = K.Desk(str(ws / "desk"))

    @classmethod
    def tearDownClass(cls):
        cls.t.cleanup()

    def page(self, lang):
        from v9.delta import riskscan_view as RV
        h = RV.v_risks(self.d, lang, {"pid": ["PJ-1"]}, "x")
        return N(h.decode("utf-8") if isinstance(h, bytes) else h)

    def test_page_has_no_dash_and_no_raw_state(self):
        for lang, bad in (("en", ("Find the source document for —", "Source context SUPPORTED", "Which value or date triggered it —")),
                          ("fr", ("Trouver le document source de —", "Contexte de source SUPPORTED", "Quelle valeur ou quelle date l’a déclenché —"))):
            v = self.page(lang)
            for b in bad:
                self.assertNotIn(b, v, (lang, b))

    def test_supported_contexts_are_not_a_finding(self):
        from v9.delta import funding_view as FV, fplan as F, research as R, riskscan as RS
        for r_ in R.ResearchStore(self.d.root).current("FUNDING_PLAN"):
            b = F.plan_body(r_); ctx = FV._ctx(self.d, b)
            if ctx and all(c_["state"] == "SUPPORTED" for c_ in ctx):
                self.assertNotIn("STALE_OR_UNSOURCED_INPUT", [f["code"] for f in RS.scan_plan(b, context_states=ctx)], r_["id"])

    def test_stale_context_is_named_en_fr(self):
        from v9.delta import fplan as F, research as R, riskscan as RS, riskscan_view as RV
        r_ = next(x for x in R.ResearchStore(self.d.root).current("FUNDING_PLAN") if x["id"] == "FP-1")
        b = copy.deepcopy(F.plan_body(r_)); ob = next(o for o in b["obligations"] if o.get("context_ref"))
        ob["context_ref"] = dict(ob["context_ref"], recorded_state="STALE")
        f = next(x for x in RS.scan_plan(b) if x["code"] == "STALE_OR_UNSOURCED_INPUT")
        self.assertEqual((f["next_action"]["items"], f["basis"]["contexts"]), ([ob["id"]], [{"item": ob["id"], "state": "STALE"}]))
        self.assertEqual(f["evidence"]["cited"], [{"item": ob["id"], "ref": f'{ob["context_ref"]["id"]} v{ob["context_ref"]["rev"]}'}])
        en, fr = N(RV._item_html(f, "en", full=True)), N(RV._item_html(f, "fr", full=True))
        self.assertIn(f"The source context cited for {ob['id']} is stale.", en); self.assertIn(f"Find the source document for {ob['id']}.", en)
        self.assertIn(f"Le contexte de source cité pour {ob['id']} est périmé.", fr); self.assertIn(f"Trouver le document source de {ob['id']}.", fr)
        self.assertIn(f"Cited: {ob['id']} — {ob['context_ref']['id']} v{ob['context_ref']['rev']}", en)
        for v in (en, fr):
            self.assertNotIn("STALE", v.replace("STALE_OR", "")); self.assertNotIn(" —.", v)


if __name__ == "__main__":
    unittest.main()
