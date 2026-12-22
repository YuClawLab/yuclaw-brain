"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-CODELAST-01 (xk finding; BRIEF: no stored code as the
first sentence; ENG-R0352-13 family; FN-06).

On bc0b96a6 English refusals began with the stored code ('BOARD_NAME: give the board a name', 'DESK: choose one to three known ETFs',
'CORRECTION_IDENTITY: …', 'UNAVAILABLE: SCENARIO_STORE: …'); French already led with the meaning and put [CODE] last. Expected (by hand):
English leads with the plain sentence ('Give the board a name.'), the code follows only as the reference '[BOARD_NAME]' after the message;
data-refusal keeps the code; French unchanged; a refusal without detail reads 'This request was refused.'"""
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from v9.delta import desk as K, practice as PR
from v9.delta.contracts import DeltaRefusal
from v9.delta.web import DeltaServer


def vis(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


class Parts(unittest.TestCase):
    CASES = (("BOARD_NAME", "give the board a name", "Give the board a name."),
             ("DESK", "choose one to three known ETFs", "Choose one to three known ETFs."),
             ("CORRECTION_IDENTITY", "ZZCP-T9-replay-hist already exists; a separate identity must be new", "ZZCP-T9-replay-hist already exists; a separate identity must be new."),
             ("SCENARIO_STORE", "unknown scenario", "Unknown scenario."))

    def test_english_plain_first_code_last(self):
        for code, detail, want in self.CASES:
            with self.subTest(code=code):
                e = DeltaRefusal(code, detail); h = K.refusal_html(e, "en"); v = vis(h)
                self.assertTrue(v.startswith(want), v); self.assertIn(f"[{code}]", v); self.assertLess(v.index(want), v.index(f"[{code}]"))
                self.assertIn(f'data-refusal="{code}"', h)
                p = K.refusal_plain(e, "en"); self.assertTrue(p.startswith(want), p); self.assertFalse(p.startswith(code))
                self.assertFalse(K.refusal_line(e, "en").startswith(code))

    def test_no_detail(self):
        v = vis(K.refusal_html(DeltaRefusal("DESK", ""), "en")); self.assertTrue(v.startswith("This request was refused."), v)

    def test_french_unchanged_shape(self):
        v = vis(K.refusal_html(DeltaRefusal("BOARD_NAME", "give the board a name"), "fr"))
        self.assertTrue(v.startswith("Donnez un nom au tableau"), v); self.assertTrue("[BOARD_NAME]" in v)


class Http(unittest.TestCase):
    def test_canada_compare_refusal(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "p")
            srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"]))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                try:
                    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{srv.server_address[1]}/canada/compare?t=NOPE&lang=en", timeout=60) as r:
                        h = r.read().decode()
                except urllib.error.HTTPError as e:
                    h = e.read().decode()
                m = re.search(r'role="alert"[^>]*>(.*?)</p>', h, re.S); self.assertTrue(m, vis(h)[:300])
                a = vis(m[1]); self.assertFalse(a.startswith("DESK"), a); self.assertIn("[DESK]", a)
            finally:
                srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    unittest.main()
