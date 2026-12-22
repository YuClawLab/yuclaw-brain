"""R03-49 lead (R0349-LEAD-VISIBLE-KEYS-01..04; found by the R03-49 crawl seeded with every GET route, which reached pages the R03-48
crawl's 1200-page bound did not): stored keys shown as visible text outside the technical-details disclosure, on EN and FR pages:
  01 /project/cite (and /thesis/context): the "What the document states about this cell" table named fields by their stored key
     (reporting_entity, sign_convention, period_kind ...) and states by their stored code (ONE_VALUE, NOT_STATED);
  02 /thesis/brief: every result line ended with its claim id in brackets ([first_unmet], [terminal], [policy] ...);
  03 /stress: the changed input was named by its engine path ("Operating cash change (−x) (operating_cash.P1)");
  04 /review/facts: the instructions said "Only reviewer_role=OWNER counts".
  05 (R0349-LEAD-FR-WORKBENCH-01) the French /export and /review/facts pages showed the export limits and the review instructions in English.
Display only: stored records and digests are unchanged; the key stays in a data- attribute where tests or tools need it. Fails on a164ab1e."""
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

from v9.delta import ctxbind as CB

ROOT = pathlib.Path(__file__).resolve().parents[1]
SNAKE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")
CITE = "/project/cite?pid=PJ-6&sha=19352c5be42a1674da8d88c536ee5d8626ce13cd93312dbdf18bc7f007d534b4&t=0&r=1&c=1"
STATE_CODES = ("ONE_VALUE", "NOT_STATED", "ALTERNATIVES", "CONFLICT")


def vis(h):
    h = re.sub(r"(?is)<(script|style|code|pre|details|option)\b.*?</\1>", " ", h)
    return " ".join(H.unescape(re.sub(r"(?s)<[^>]+>", " ", h)).replace(" ", " ").split())


class VisibleKeys(unittest.TestCase):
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

    def test_01_cite_fields_and_states_named(self):
        for lang, words in (("en", ("Reporting entity", "Sign convention", "Period kind", "Payment bucket", "one value", "not stated")),
                            ("fr", ("Entité déclarante", "Convention de signe", "Nature de la période", "Tranche de paiement", "une valeur", "non indiqué"))):
            st, h = self.get(f"{CITE}&lang={lang}"); v = vis(h)
            self.assertEqual(st, 200, lang)
            for w in words:
                self.assertIn(w, v, (lang, w))
            self.assertEqual([k for k in SNAKE.findall(v) if k in CB.FIELDS], [], lang)
            self.assertEqual([c for c in STATE_CODES if re.search(r"\b" + c + r"\b", v)], [], lang)
            self.assertIn('data-prop-field="sign_convention"', h)              # the stored key stays in the attribute

    def test_02_brief_has_no_bracketed_claim_ids(self):
        for lang in ("en", "fr"):
            st, h = self.get(f"/thesis/brief?company=ZZCP&tid=ZZCP-T1&v=1&lang={lang}"); v = vis(h)
            self.assertEqual(st, 200, lang)
            self.assertNotIn("[first_unmet]", v, lang); self.assertNotIn("[terminal]", v, lang); self.assertNotIn("[policy]", v, lang)
            self.assertIn('id="first_unmet"', h)                               # anchors kept

    def test_03_stress_changed_input_not_engine_path(self):
        for lang, per in (("en", "period P1"), ("fr", "période P1")):
            st, h = self.get(f"/stress?lang={lang}"); v = vis(h)
            self.assertEqual(st, 200, lang)
            self.assertNotIn("operating_cash.", v, lang)
            self.assertIn(per, v, lang)

    def test_04_review_facts_role_in_words(self):
        for lang in ("en", "fr"):
            st, h = self.get(f"/review/facts?lang={lang}"); v = vis(h)
            self.assertEqual(st, 200, lang)
            self.assertNotIn("reviewer_role", v, lang)

    def test_05_fr_workbench_texts(self):
        for u, en in (("/export?lang=fr", "Figures are model sensitivities"), ("/export?lang=fr", "Source entailment"), ("/review/facts?lang=fr", "Each item needs an owner decision")):
            st, h = self.get(u); v = vis(h)
            self.assertEqual(st, 200, u); self.assertNotIn(en, v, u)
        st, h = self.get("/export?lang=fr"); self.assertIn("ni une évaluation", vis(h))
        st, h = self.get("/export?lang=en"); self.assertIn("Figures are model sensitivities", vis(h))       # English unchanged

    def test_06_project_context_binding_fields_named(self):
        # R0349-LEAD-VISIBLE-KEYS-05 (installed crawl of R03-49C_abaf632caa61): the source-context binding page listed its fields by stored key
        for lang, w in (("en", "Sign convention"), ("fr", "Convention de signe")):
            st, h = self.get(f"/project/context?pid=PJ-1&cb=CB-1&lang={lang}"); v = vis(h)
            self.assertEqual(st, 200, lang); self.assertIn(w, v, lang)
            self.assertEqual([k for k in SNAKE.findall(v) if k in CB.FIELDS], [], lang)


if __name__ == "__main__":
    unittest.main()
