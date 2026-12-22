"""R03-52 xk (worker-authored; developer evidence, not independent). Navigation gaps found by the R03-52 function crawl of the installed
R03-51 candidate (workers/xk/crawl_bc0b96a6/CRAWL_R03_52_bc0b96a6.json, ROUTE_INVENTORY.md). FICTIONAL practice data only.

XK-NAV-ETF-01 (FN-91): the Canada page lists ETF cards only for the "energy" and "resources" pools. Every ETF of the practice catalog is in
the "practice" pool, so both tables are empty and no page links to any ETF card (/canada/etf): a customer comparing two TSX fund cards can
choose them in the comparison form but can never open either card. Expected: each pool of the catalog that holds an ETF gets its own table
(energy and resources first, as before; an ETF appears exactly once); the comparison page links each compared fund to its card.

XK-NAV-BINDING-01 (FN-60): the source-bindings page (/review/binding: "Source bindings and watch findings", the dry run of a proposed
binding) is linked only from itself. Expected: the "Delivered evidence" section of the change inbox links to it, in EN and FR, whether
or not a watch inbox is present; the page it opens is the bindings page in the same language and the link writes nothing."""
import html as _html
import http.client
import json
import pathlib
import re
import tempfile
import threading
import unittest

from v9.delta import practice as PR
from v9.delta.web import DeltaServer


class _Srv(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.root = r = pathlib.Path(o["root"])
        self.srv = DeltaServer(str(r / "research/ledger"), str(r / "out"), port=0, desk_dir=str(r / "desk"))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60); c.request("GET", path, headers={"Host": "127.0.0.1"}); r = c.getresponse()
        return r.status, r.read().decode("utf-8", "replace")

    def files(self):
        return {str(p.relative_to(self.root)): p.stat().st_mtime_ns for p in self.root.rglob("*") if p.is_file()}

    def catalog_file(self):
        d = self.root / "desk" / "canada"; return d / (d / "CURRENT.txt").read_text().strip()


class EtfCardsReachable(_Srv):
    def test_every_catalog_etf_is_linked_from_the_canada_page(self):
        etfs = sorted(json.loads(self.catalog_file().read_text())["etfs"])
        self.assertEqual(etfs, ["ZZEF", "ZZPT", "ZZSW"])                      # the practice catalog (independent of the page)
        for lang in ("en", "fr"):
            s, h = self.get(f"/canada?lang={lang}"); self.assertEqual(s, 200)
            linked = sorted(set(re.findall(r'href="/canada/etf\?t=([A-Z0-9.]+)&amp;lang=' + lang + '"', h)))
            self.assertEqual(linked, etfs, f"{lang}: every ETF card is linked from /canada")
            for t in etfs:
                self.assertEqual(h.count(f'href="/canada/etf?t={t}&amp;lang={lang}"'), 1, f"{lang}: {t} listed exactly once")
            s2, h2 = self.get(f"/canada/etf?t=ZZEF&lang={lang}"); self.assertEqual(s2, 200); self.assertIn(f'<html lang="{lang}"', h2)

    def test_energy_pool_table_unchanged_and_no_duplicate(self):
        """Nearby case that must stay valid: an ETF of the energy pool stays in the energy table (the first table), once."""
        f = self.catalog_file(); c = json.loads(f.read_text()); c["etfs"]["ZZEF"]["pool"] = "energy"; f.write_text(json.dumps(c))
        s, h = self.get("/canada?lang=en"); self.assertEqual(s, 200)
        tables = re.findall(r"(?s)<table.*?</table>", h)
        self.assertIn("/canada/etf?t=ZZEF&amp;lang=en", tables[0]); self.assertNotIn("ZZPT", tables[0])
        self.assertEqual(h.count('href="/canada/etf?t=ZZEF&amp;lang=en"'), 1)

    def test_comparison_links_each_fund_to_its_card(self):
        for lang in ("en", "fr"):
            s, h = self.get(f"/canada/compare?t1=ZZEF&t2=ZZPT&lang={lang}"); self.assertEqual(s, 200)
            for t in ("ZZEF", "ZZPT"):
                self.assertIn(f'href="/canada/etf?t={t}&amp;lang={lang}"', h)
        s, h = self.get("/canada/compare?t1=ZZEF&t2=NOPE&lang=en"); self.assertEqual(s, 404)    # refusal unchanged


class BindingsReachable(_Srv):
    def test_inbox_links_source_bindings(self):
        for lang, words in (("en", "Source bindings and watch findings"), ("fr", "Liaisons de sources et constats de veille")):
            before = self.files()
            s, h = self.get(f"/inbox?lang={lang}"); self.assertEqual(s, 200)
            sec = re.search(r'(?s)<section id="watch".*?</section>', h).group(0)
            hrefs = [_html.unescape(x) for x in re.findall(r'href="(/review/binding\?[^"]*)"', sec)]
            self.assertEqual(hrefs, [f"/review/binding?lang={lang}"], f"{lang}: the delivered-evidence section links to the bindings page")
            self.assertIn(words, _html.unescape(sec))
            s2, h2 = self.get(hrefs[0]); self.assertEqual(s2, 200); self.assertIn(f'<html lang="{lang}"', h2)
            self.assertIn('action="/review/binding/preview', h2)
            self.assertEqual(self.files(), before, "opening the link writes nothing")

    def test_link_also_when_the_watch_inbox_is_present(self):
        from v9.delta import watch_adapter as WA
        pathlib.Path(WA.config(self.root / "desk")["inbox"]).mkdir()
        s, h = self.get("/inbox?lang=en"); self.assertEqual(s, 200)
        sec = re.search(r'(?s)<section id="watch".*?</section>', h).group(0)
        self.assertIn('action="/inbox/import?lang=en"', sec)                   # the import button is unchanged
        self.assertIn('href="/review/binding?lang=en"', sec)


if __name__ == "__main__":
    unittest.main()
