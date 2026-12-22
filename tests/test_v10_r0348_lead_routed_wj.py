"""R03-48 lead: two defects found by the wj browser journeys (order s27: mismatched project IDs, unknown versions, missing source):
R0348-WJ-R-PLAN-MISMATCH — /project/funding with another project's plan, an unknown plan or a non-numeric revision answered 200 with this
project's plan list (the request was ignored silently); now a FUNDING_PLAN refusal (EN/FR). R0348-WJ-R-RECEIVED-MISSING — /project/received
?f=<absent>.zip said only that the inbox was empty; now it says the named package is not there and that nothing was read."""
import html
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
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]


def port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def vis(h):
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h)
    return " ".join(html.unescape(re.sub(r"(?s)<[^>]+>", " ", h)).replace(" ", " ").split())


class Routed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); ws = pathlib.Path(cls.tmp.name) / "practice"
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH")))))
        subprocess.run([sys.executable, "-B", "-m", "v9.delta", "practice-init", str(ws), "--question-journey", "--action-sources", "--financing", "--funding"], check=True, env=env, capture_output=True, cwd=cls.tmp.name)
        cls.port = port()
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

    def test_own_plan_still_opens(self):
        st, h = self.get("/project/funding?pid=PJ-1&plan=FP-1&rev=1&lang=en")
        self.assertEqual(st, 200); self.assertNotIn("FUNDING_PLAN", vis(h))

    def test_mismatched_unknown_and_bad_revision_are_refused(self):
        for u in ("/project/funding?pid=PJ-2&plan=FP-1&rev=1", "/project/funding?pid=PJ-1&plan=FP-999", "/project/funding?pid=PJ-1&plan=FP-1&rev=x",
                  "/project/funding?pid=PJ-1&plan=FP-1&rev=99"):
            for lang, words in (("en", "Choose a current plan of this project"), ("fr", "Choisissez un plan actuel de ce projet")):
                st, h = self.get(u + "&lang=" + lang); v = vis(h)
                self.assertNotEqual(st // 100, 5, u); self.assertIn('role="alert"', h, (u, lang))
                self.assertIn(words, v, (u, lang))
                self.assertNotIn("Traceback", h)

    def test_missing_named_package_is_named(self):
        for lang, words in (("en", "The package “nope.zip” is not in packages/inbox; nothing was read or checked."),
                            ("fr", "Le dossier « nope.zip » n’est pas dans packages/inbox ; rien n’a été lu ni vérifié.")):
            st, h = self.get("/project/received?f=" + urllib.parse.quote("nope.zip") + "&lang=" + lang)
            # R03-48 lead (R0348-LEAD-RECEIVED-404): was assertEqual(st, 200); the installed journey J14 expects the W02 404 like every other missing record
            self.assertEqual(st, 404); self.assertIn(words, vis(h)); self.assertIn('data-received-missing="1"', h)


    def test_missing_named_package_404_with_other_packages_present(self):
        """R03-48 lead (R0348-LEAD-RECEIVED-404): the same answer when the inbox holds other packages (the picker stays on the page)."""
        roots = [pathlib.Path(self.tmp.name) / "practice" / "desk"]                    # the desk root (practice-init layout); packages/inbox lives under it
        for r in roots:
            (r / "packages" / "inbox").mkdir(parents=True, exist_ok=True); (r / "packages" / "inbox" / "present.zip").write_bytes(b"PK\x05\x06" + b"\0" * 18)
        try:
            for lang in ("en", "fr"):
                st, h = self.get("/project/received?f=" + urllib.parse.quote("nope.zip") + "&lang=" + lang)
                self.assertEqual(st, 404, lang); self.assertIn('data-received-missing="1"', h); self.assertIn("present.zip", h)
        finally:
            for r in roots:
                (r / "packages" / "inbox" / "present.zip").unlink()

if __name__ == "__main__":
    unittest.main()
