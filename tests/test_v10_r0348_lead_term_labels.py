"""R03-48 lead (R0348-LEAD-TERM-LABELS, order s27 residual engine text; found by the installed crawl of R03-48C_195221cb2bca): the
financing term table, its outputs and missing-term list, and the dependency map's context fields showed stored keys (gross_proceeds,
issue_price, sign_convention ...) on English AND French pages. They now show the customer name in the page language; the stored key stays
only in a data-term attribute. Stored records are unchanged (display only). Fails on 195221cb."""
import html as H
import http.client
import os
import pathlib
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from v9.delta import financing_view as FV, ctxbind as C

ROOT = pathlib.Path(__file__).resolve().parents[1]
SNAKE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")


def vis(h):
    h = re.sub(r"(?is)<(script|style|code|pre|details)\b.*?</\1>", " ", h)
    return " ".join(H.unescape(re.sub(r"(?s)<[^>]+>", " ", h)).replace("\u00a0", " ").split())


class TermLabels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); ws = pathlib.Path(cls.tmp.name) / "practice"
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH")))))
        subprocess.run([sys.executable, "-B", "-m", "v9.delta", "practice-init", str(ws), "--question-journey", "--action-sources", "--financing", "--funding"], check=True, env=env, capture_output=True, cwd=cls.tmp.name)
        s = socket.socket(); s.bind(("127.0.0.1", 0)); cls.port = s.getsockname()[1]; s.close()
        cls.srv = subprocess.Popen([sys.executable, "-B", "-m", "v9.delta", "start", str(ws), "--port", str(cls.port)], env=env, cwd=cls.tmp.name, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(150):
            try:
                cls.get("/"); break
            except OSError:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        os.killpg(cls.srv.pid, signal.SIGTERM); cls.srv.wait(10); cls.tmp.cleanup()

    @classmethod
    def get(cls, u):
        c = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=60); c.request("GET", u); r = c.getresponse(); return r.status, r.read().decode("utf-8", "replace")

    def test_equity_terms_named_in_page_language(self):
        for lang, words in (("en", ("Gross proceeds", "Issue price", "Existing shares", "Settlement date", "Receiving account", "Share class")),
                            ("fr", ("Produit brut", "Prix d’émission", "Actions existantes", "Date de règlement", "Compte destinataire", "Catégorie d’actions"))):
            st, h = self.get(f"/project/financing?pid=PJ-6&alt=FA-1&lang={lang}"); v = vis(h)
            self.assertEqual(st, 200, lang)
            for w in words:
                self.assertIn(w, v, (lang, w))
            self.assertEqual([k for k in SNAKE.findall(v) if k in FV.TERM_LABELS], [], lang)
            self.assertIn('data-term="gross_proceeds"', h)

    def test_map_context_fields_named_in_page_language(self):
        for lang, words in (("en", ("period end", "sign convention", "reporting entity")), ("fr", ("fin de période", "convention de signe", "entité déclarante"))):
            st, h = self.get(f"/project/financing/map?pid=PJ-1&lang={lang}"); v = vis(h)
            self.assertEqual(st, 200, lang)
            for w in words:
                self.assertIn(w, v, (lang, w))
            self.assertEqual([k for k in SNAKE.findall(v) if k in C.FIELDS], [], lang)

    def test_every_context_field_has_both_names(self):
        for f in C.FIELDS:
            en, fr = FV.CTX_LABELS[f]
            self.assertNotIn("_", en + fr, f)

    def test_every_kind_field_has_a_label(self):
        from v9.delta import financing as F
        for k, fs in F.KIND_FIELDS.items():
            for f in fs:
                self.assertIn(f, FV.TERM_LABELS, (k, f))


if __name__ == "__main__":
    unittest.main()
