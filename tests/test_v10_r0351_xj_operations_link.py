"""R03-51 xj (worker-authored; developer evidence, not independent). R0351-XJ-OPSLINK-01, found by the reachability check of the journey work
(W/REACHABILITY_R03_51.json): the Operations page (/operations, "Is the task still running, did it stop, and can I continue without creating
duplicate work?") answers HTTP 200 but no page links to it: a customer recovering an interrupted batch (FN-72/FN-73) cannot reach it from
the navigation. Expected: the Projects page (in the navigation) links to it in EN and FR, and the link opens. FICTIONAL data."""
import html as _html
import http.client
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import practice as PR
from v9.delta.web import DeltaServer


class OperationsLink(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); r = pathlib.Path(o["root"])
        self.srv = DeltaServer(str(r / "research/ledger"), str(r / "out"), port=0, desk_dir=str(r / "desk"))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60); c.request("GET", path, headers={"Host": "127.0.0.1"}); r = c.getresponse()
        return r.status, r.read().decode("utf-8", "replace")

    def test_projects_links_operations(self):
        for lang, words in (("en", "Operations: what ran, what stopped"), ("fr", "Opérations : ce qui a tourné, ce qui s’est arrêté")):
            s, h = self.get(f"/projects?lang={lang}"); self.assertEqual(s, 200)
            hrefs = [_html.unescape(x) for x in re.findall(r'href="(/operations\?[^"]*)"', h)]
            self.assertTrue(hrefs, f"{lang}: /projects links to the operations page")
            self.assertIn(words, _html.unescape(h))
            s2, h2 = self.get(hrefs[0]); self.assertEqual(s2, 200); self.assertIn(f'<html lang="{lang}"', h2)


if __name__ == "__main__":
    unittest.main()
