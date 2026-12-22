"""R03-52 xd (XD-UNKNOWN-KEY, FN-22): the debt-terms page printed internal choice keys: "Still unknown: trigger:T, event:EV, cure:M" and,
for a conditional draw, "event:AV-D1" and counterfactual headers "(AV-D1 occurs)". Now the customer words (EN/FR): whether trigger T fires,
whether the stated event of EV occurs, whether M is cured, whether draw D1 is available. The stored keys (res["unknown"], choices) are
unchanged. Nearby: a reading with nothing unknown prints no such line. FICTIONAL figures. Worker check (Claude), not independent."""
import html as _html
import pathlib
import re
import sys
import unittest

from v9.delta import debtterms as DT, fplan as FP, fterms as FTM, fterms_view as FV

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import test_v10_r0352_xd_debt as XD  # noqa: E402  (module import: its tests are not collected twice)

U = lambda h: re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))  # noqa: E731
KEYS = re.compile(r"\b(trigger|event|cure|available):[A-Z]")
D = FP._d


class UnknownInWords(unittest.TestCase):
    def test_trigger_depends(self):
        res = DT.run(XD.GraceAllocation().plan(), XD.miss_terms(grace=10, accelerates=True))
        self.assertEqual(res["unknown"], ["trigger:T"])                                      # stored key unchanged
        for lang, w in (("en", "Still unknown: whether trigger T fires."), ("fr", "Encore inconnu\u00a0: si le déclencheur T joue.")):
            h = U(DT.html(res, lang, esc=_html.escape))
            self.assertIn(w, h); self.assertIsNone(KEYS.search(h), lang)

    def test_event_cure_and_conditional_draw(self):
        p = FP._base("unknown words", opening={"as_of": D(1), "pools": [FP._pool("10")]}, facilities=[FP._fac(capacity="50")], actions=[FP._draw("D1", 4, "30")],
                     obligations=[FP._ob("O1", 10, "35"), FP._ob("O2", 28, "1")])
        t = {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"L": {"obligations": ["O1", "O2"]}},
             "triggers": [{"id": "EV", "instrument": "L", "on": {"kind": "STATED_EVENT", "date": D(3), "state": "UNKNOWN"}, "accelerates": False},
                          {"id": "M", "instrument": "L", "on": {"kind": "MIN_CASH", "amount": "6"}, "accelerates": False, "cure": {"state": "UNKNOWN"}}],
             "conditional_draws": [{"action": "D1", "available_if": {"condition": "lender consent", "state": "UNKNOWN", "basis": "ASSUMPTION"}}]}
        t1, _m, _c = FTM._to_v1(t, p, FP.run(p))
        res = DT.run(p, t1)
        self.assertIn("event:AV-D1", res["unknown"])                                         # stored keys unchanged
        for lang, ws in (("en", ("whether the stated event of trigger EV occurs", "whether trigger M is cured", "whether draw D1 is available", "draw D1 not available")),
                         ("fr", ("si l’événement indiqué du déclencheur EV survient", "si le déclencheur M est corrigé", "si le tirage D1 est disponible", "tirage D1 non disponible"))):
            h = U(DT.html(res, lang, esc=_html.escape))
            for w in ws:
                self.assertIn(w, h)
            self.assertIsNone(KEYS.search(h), lang); self.assertNotIn("AV-D1", h)
        r2 = FTM.run(p, t)
        self.assertIn("available:D1", r2["unknown"])
        for lang in ("en", "fr"):
            h = U(FV.html2(r2, lang))
            self.assertIsNone(KEYS.search(h), lang); self.assertNotIn("AV-D1", h)

    def test_nearby_nothing_unknown(self):
        res = DT.run(XD.GraceAllocation().plan(), XD.miss_terms(grace=2))
        self.assertEqual(res["unknown"], [])
        self.assertNotIn("Still unknown", U(DT.html(res, "en", esc=_html.escape)))


if __name__ == "__main__":
    unittest.main()
