"""R03-44 yi (order §19 journey D 'financial risk warning to controlling source'): from a computed risk warning to the cited passage.

Before (cb0937ea): /project/risks 'Open the proof' led to the funding plan, whose 'Source contexts of plan items' table showed the
association only as text ('CC-1 v1'); no page offered the controlling source (a dead end). Now an association on a plan page links to its
own page when its question and issuer are known, and otherwise to the cited passage in its archived document (/source, reference only).
FICTIONAL F15 practice data; local server. worker check (Claude)."""
import copy
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from v9.delta import desk as K, practice as PR
from v9.delta.web import DeltaServer


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


class RiskToSource(unittest.TestCase):
    def test_warning_proof_reaches_the_cited_passage(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "p"); d = K.Desk(o["desk"]); f = PR.seed_f15(d, o["root"], with_question=True)
            # R03-48 wf (R-RISK-DASH): a SUPPORTED source context is no longer reported as a warning, so the F15 plans alone carry none. A genuine
            # warning is made here: a copy of P1 (its DUE still cited through C1) with one receipt of unknown origin, saved in the same project.
            from v9.delta import fplan as FP, research as R
            b = copy.deepcopy(FP.plan_body(R.ResearchStore(d.root).get(f["P1"]))); b["label"] = "P1 with an unsourced receipt (fictional)"
            b["receipts"] = list(b.get("receipts") or []) + [{"id": "RX", "date": b["obligations"][0]["date"], "amount": "1", "entity": b["entity"], "pool": b["opening"]["pools"][0]["key"],
                                                             "permitted_uses": "ANY", "label": "Receipt of unknown origin", "origin": "UNKNOWN", "timing": "CONFIRMED"}]
            FP.save(d, b, FP.preview(b)["token"], project=f["project"])
            srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=srv.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            try:
                for lang in ("en", "fr"):
                    with self.subTest(lang=lang):
                        s, rk = _get(f"{base}/project/risks?pid={f['project']}&lang={lang}"); self.assertEqual(s, 200)
                        proof = [html.unescape(x) for x in re.findall(r'href="([^"]*)"', rk) if html.unescape(x).startswith("/project/funding?") and "plan=" in x]
                        self.assertTrue(proof)
                        hits = []
                        for u in proof:
                            s, pg = _get(base + u); self.assertEqual(s, 200)
                            hits += [html.unescape(x) for x in re.findall(r'data-(?:ctx-source|assoc-link)="[^"]*" href="([^"]*)"', pg)]
                        self.assertTrue(hits, "no link from a plan's source context to its source")                     # cb0937ea: none
                        s, src = _get(base + hits[0])
                        self.assertEqual(s, 200); self.assertIn(f'<html lang="{lang}"', src); self.assertIn("zzfx_s0.htm", src); self.assertNotIn("Traceback", src)
            finally:
                srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    unittest.main()
