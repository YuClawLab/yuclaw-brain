"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-SCNUM-01 (xk finding, HIGH; MASTER s4 item 4; FN-102).

On bc0b96a6 the scenario calculator (/workspace) removed every comma from a typed amount before reading it: English '1,5' became 15 and
French '10,5' became 105 — a silent x10. Expected (by hand), with oc_2027 = X, cx_2027 = 4, opening cash 5 (closing = 5 + X - 4):
- French page: '10,5' is ten and a half -> closing 11.5 (shown '11,500'); '1 234,5' with U+00A0 or U+202F grouping -> 1234.5 (closing 1235.5).
- English page: '1,5' is not a number under the English rule (commas only between groups of three) -> refused in plain words, the field named,
  nothing calculated from it (no '15.000'), the code only at the end as a reference; '1,234.5' -> 1234.5 (closing 1235.5).
- French '1,2,3' refused the same way; the stored/linked canonical form '10.5' is still read as 10.5 in both languages (product links).
- A save form shown after a refused input never carries the refused number."""
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

import json

from v9.delta import practice as PR, workspace as w
from v9.delta.web import DeltaServer


def case(entity):                                                       # the same FICTIONAL one-period case as tests/test_v10_r0352_xk_scenario_save.py
    return {"schema": w.CASE_SCHEMA, "entity": entity, "label": "FICTIONAL R03-52 scenario case", "as_of": "2026-12-31", "unit": "USD millions; million shares", "version": 1,
            "periods": [{"key": "2027", "from": "2027"}], "window_years": ["2027"], "window_choices": ["2027"],
            "shares": {"observations": [], "baseline": {"value": "3", "what": "fictional", "definition": {"en": "fictional count", "fr": "nombre fictif"}}},
            "obligations": [], "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "fictional"}, "cash": {}, "long_obligations": [], "limitations": []}


class ScenarioNumbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p"); r = pathlib.Path(o["root"]); d = r / "desk"
        p = d / "c" / "ZZNR" / "case.json"; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(case("ZZNR")))
        m = json.loads((d / "DESK.json").read_text()); m["companies"]["ZZNR"]["case"] = "c/ZZNR/case.json"; (d / "DESK.json").write_text(json.dumps(m, ensure_ascii=False))
        cls.srv = DeltaServer(str(r / "research/ledger"), str(r / "out"), port=0, desk_dir=str(d))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def page(self, lang, oc):
        u = self.base + "/workspace?" + urllib.parse.urlencode({"company": "ZZNR", "oc_2027": oc, "cx_2027": "4", "open": "5", "lang": lang})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(u, timeout=60) as r:
                return r.status, html.unescape(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, html.unescape(e.read().decode())

    def has(self, needle, h, yes=True):                                     # short failure messages (no page dump)
        i = h.find(needle) if isinstance(needle, str) else -1
        self.assertEqual(i >= 0, yes, f"{needle!r} {'missing' if yes else 'present'}; main: {re.sub(r'<[^>]+>', ' ', h[h.find('<main'):])[:600]}")

    @staticmethod
    def alert(h):
        m = re.search(r'role="alert"[^>]*>(.*?)</p>', h, re.S); return re.sub(r"<[^>]+>", "", m[1]) if m else None

    def test_french_decimal_comma_is_ten_and_a_half(self):
        st, h = self.page("fr", "10,5"); self.assertEqual(st, 200)
        self.assertIsNone(self.alert(h)); self.has("11,500", h)
        for bad in ("106,000", "105,000", "111,000"):
            self.has(bad, h, False)

    def test_french_grouping(self):
        for oc in ("1 234,5", "1 234,5", "1 234,5"):
            with self.subTest(oc=oc):
                st, h = self.page("fr", oc); self.assertIsNone(self.alert(h)); self.assertRegex(h, r"1[\s  ]?235,500")

    def test_english_ambiguous_comma_refused_plainly(self):
        st, h = self.page("en", "1,5")
        a = self.alert(h); self.assertIsNotNone(a, "a refusal is shown"); self.has("15.000", h, False); self.has("16.000", h, False)
        self.assertFalse(a.strip().startswith("SCENARIO_INPUT"), a)                 # a plain first sentence, not a code
        self.assertIn("Operating cash before interest 2027", a); self.assertIn("1,5", a); self.assertIn("Nothing was calculated", a)
        self.has("operating_cash.2027", re.sub(r"<[^>]+>", " ", h), False)                # visible text: labels, not engine paths (R0352-XJ-NAMES-01)
        self.has("Operating cash before interest 2027</option>", h)
        self.assertNotIn('"1,5"', re.sub(r'<input name="oc_2027"[^>]*>', "", h).split('name="a"')[-1][:400] if 'name="a"' in h else "")

    def test_french_ambiguous_refused_plainly(self):
        st, h = self.page("fr", "1,2,3"); a = self.alert(h); self.assertIsNotNone(a)
        self.assertFalse(a.strip().startswith(("SCENARIO_INPUT", "Refusé — SCENARIO")), a); self.assertIn("virgule", a)
        self.assertIn("Rien n’a été calculé", a)

    def test_english_grouping_and_canonical(self):
        st, h = self.page("en", "1,234.5"); self.assertIsNone(self.alert(h)); self.has("1,235.500", h.replace("1235.500", "1,235.500"))
        for lang, want in (("en", "11.500"), ("fr", "11,500")):
            st, h = self.page(lang, "10.5"); self.assertIsNone(self.alert(h)); self.has(want, h)


if __name__ == "__main__":
    unittest.main()
