"""R03-52 xk (worker-authored; developer evidence, not independent). XK-FN102-SAVE-01 (FN-102 scenario calculator), found by the R03-52 browser
journey: the customer recalculates (operating cash 12, capex 9, opening cash 5), types a scenario name the store refuses (French typography
« » ’), and the refused save re-renders the calculator WITHOUT those inputs (the page shows "opening cash not entered" and the save form
carries empty assumptions). Saving again with an accepted name then silently saves an EMPTY scenario. Expected: a refused save shows the
calculator with exactly the inputs that were sent (form fields and the save form's carried assumptions), nothing is saved by the refusal, and
the corrected save keeps the inputs. (R03-52 xj: since SCNAME-01 the refused name is one with markup characters < >, because « » ’ are accepted.) Hand values: after obligations 12 - 9 = 3; closing 5 + 3 = 8; per share 3 / 3 = 1. FICTIONAL data only."""
import html as _html
import http.client
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import practice as PR, workspace as w
from v9.delta.web import DeltaServer

A = {"operating_cash": {"2027": "12"}, "capex": {"2027": "9"}, "opening_usable_cash": "5"}


def case(entity):
    return {"schema": w.CASE_SCHEMA, "entity": entity, "label": "FICTIONAL R03-52 scenario case", "as_of": "2026-12-31", "unit": "USD millions; million shares", "version": 1,
            "periods": [{"key": "2027", "from": "2027"}], "window_years": ["2027"], "window_choices": ["2027"],
            "shares": {"observations": [], "baseline": {"value": "3", "what": "fictional", "definition": {"en": "fictional count", "fr": "nombre fictif"}}},
            "obligations": [], "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "fictional"}, "cash": {}, "long_obligations": [], "limitations": []}


class RefusedSaveKeepsInputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.root = r = pathlib.Path(o["root"]); d = r / "desk"
        p = d / "c" / "ZZNR" / "case.json"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(case("ZZNR")))
        m = json.loads((d / "DESK.json").read_text()); m["companies"]["ZZNR"]["case"] = "c/ZZNR/case.json"; (d / "DESK.json").write_text(json.dumps(m, ensure_ascii=False))
        self.srv = DeltaServer(str(r / "research/ledger"), str(r / "out"), port=0, desk_dir=str(d))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def req(self, method, path, form=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120); body = urllib.parse.urlencode(dict(form, csrf=self.srv.csrf)) if form is not None else None
        h = {"Host": f"127.0.0.1:{self.port}", "Origin": f"http://127.0.0.1:{self.port}"} | ({"Content-Type": "application/x-www-form-urlencoded"} if body else {})
        c.request(method, path, body=body, headers=h); r = c.getresponse(); return r.status, r.getheader("Location"), r.read().decode("utf-8", "replace")

    def saved(self):
        return [p for p in self.root.rglob("*") if p.is_file() and "scenario" in p.name.lower() and p.suffix in (".json", ".jsonl")]

    def field(self, h, name):
        m = re.search(r'<input[^>]*name="' + re.escape(name) + r'"[^>]*value="([^"]*)"', h) or re.search(r'<input[^>]*value="([^"]*)"[^>]*name="' + re.escape(name) + '"', h)
        return _html.unescape(m.group(1)) if m else None

    def test_refused_save_shows_the_inputs_sent(self):
        for lang in ("en", "fr"):
            before = self.saved()
            s, loc, h = self.req("POST", f"/workspace/save?lang={lang}", {"company": "ZZNR", "a": json.dumps(A), "name": "Scénario <refusé> d’essai"})    # R03-52 xj: « » ’ are now accepted (SCNAME-01); markup < > stays refused
            self.assertEqual(s, 409, h[:300]); self.assertEqual(self.saved(), before, "the refusal saved nothing")
            self.assertEqual((self.field(h, "oc_2027"), self.field(h, "cx_2027"), self.field(h, "open")), ("12", "9", "5"), f"{lang}: the calculator keeps what was sent")
            carried = json.loads(self.field(h, "a") or "{}")
            self.assertEqual((carried.get("operating_cash"), carried.get("capex"), carried.get("opening_usable_cash")), (A["operating_cash"], A["capex"], "5"), "the save form carries the inputs")

    def test_corrected_save_after_a_refusal_keeps_the_inputs(self):
        s, loc, h = self.req("POST", "/workspace/save?lang=en", {"company": "ZZNR", "a": json.dumps(A), "name": "Scénario <refusé>"}); self.assertEqual(s, 409)
        s, loc, h2 = self.req("POST", "/workspace/save?lang=en", {"company": "ZZNR", "a": self.field(h, "a") or "{}", "name": "Scenario after refusal"})
        self.assertEqual(s, 303, h2[:300]); s, _, h3 = self.req("GET", loc)
        self.assertEqual((self.field(h3, "oc_2027"), self.field(h3, "cx_2027"), self.field(h3, "open")), ("12", "9", "5"))
        self.assertIn("8.000", h3); self.assertNotIn("opening cash not entered", h3)

    def test_direct_save_unchanged(self):
        s, loc, _ = self.req("POST", "/workspace/save?lang=en", {"company": "ZZNR", "a": json.dumps(A), "name": "Scenario direct"}); self.assertEqual(s, 303)
        s, _, h = self.req("GET", loc); self.assertEqual((self.field(h, "oc_2027"), self.field(h, "open")), ("12", "5")); self.assertIn("8.000", h)


if __name__ == "__main__":
    unittest.main()
