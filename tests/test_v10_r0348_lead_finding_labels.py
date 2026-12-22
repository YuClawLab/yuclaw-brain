"""R03-48 lead (R0348-LEAD-UI-02, same root cause as R03-45 R0345-LEAD-UI-01): risk-finding text named internal input keys
("Inputs stated as assumptions: opening_usable_cash, operating_cash, capex, interest_override" on the company page and
"gross_proceeds, issue_price, existing_shares" on the project risk page). Found by the lead's page sweep of the FICTIONAL
practice workspace. The text now uses the existing EN/FR labels; finding records are unchanged (display only).
The real server is started on the practice workspace (the environment and interpreter are inherited, never replaced)."""
import html
import http.client
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from v9.delta import riskscan_view as RV

KEYS = ("opening_usable_cash", "operating_cash", "interest_override", "gross_proceeds", "issue_price", "existing_shares")


def visible(h):
    h = re.sub(r"(?is)<(script|style|code)\b.*?</\1>", " ", h)
    return html.unescape(re.sub(r"(?s)<[^>]+>", " ", h))


class FindingTextUsesCustomerLabels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); ws = os.path.join(cls.tmp.name, "p")
        subprocess.run([sys.executable, "-B", "-m", "v9.delta", "practice-init", ws, "--question-journey", "--action-sources", "--financing", "--funding"],
                       check=True, capture_output=True)
        s = socket.socket(); s.bind(("127.0.0.1", 0)); cls.port = s.getsockname()[1]; s.close()
        cls.srv = subprocess.Popen([sys.executable, "-B", "-m", "v9.delta", "start", ws, "--port", str(cls.port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(200):
            try:
                cls.get("/"); break
            except OSError:
                time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        os.killpg(cls.srv.pid, signal.SIGTERM); cls.srv.wait(10); cls.tmp.cleanup()

    @classmethod
    def get(cls, u):
        c = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=60); c.request("GET", u); r = c.getresponse()
        return r.status, r.read().decode("utf-8")

    def test_labels(self):
        self.assertEqual(RV.item_label("opening_usable_cash", "en"), "Opening cash")
        self.assertEqual(RV.item_label("gross_proceeds", "fr"), "Produit brut")
        self.assertEqual(RV.item_label("some_new_field", "en"), "some new field")

    def test_pages_show_no_internal_keys(self):
        for u, marker in (("/company?company=ZZCP", ("Opening cash", "Trésorerie d’ouverture")), ("/project/risks?pid=PJ-6", ("Gross proceeds", "Produit brut"))):
            for i, lang in enumerate(("en", "fr")):
                st, h = self.get(f"{u}&lang={lang}"); vt = visible(h)
                self.assertEqual(st, 200)
                self.assertIn(marker[i], vt, (u, lang))
                for k in KEYS:
                    self.assertNotIn(k, vt, (u, lang, k))


if __name__ == "__main__":
    unittest.main()
