"""R03-42 wj (R0342-WJ-CLAIM-01): the French /controls page stated its claims in English — the mode ('LOCAL (loopback server; no outbound
requests from the runtime)' / 'OFFLINE'), every operation and its 'where' (including 'DISABLED — no hosted provider is configured or
permitted'), the 'Not claimed' list (Canadian data residency or hosting, government endorsement or certification, all-offline development)
and the saved-record names — and used plain colons and straight apostrophes. A claim or a non-claim a French reader cannot read is not
made to that reader. Now every statement is in French on the French page; the English page and the status JSON are unchanged.
Also checks, on the served EN and FR pages of a fictional workspace, that no unsupported claim of hosting/residency, endorsement,
investment results or offline development is made (they appear only as explicit non-claims). Worker check (Claude).
Before: test_controls_french_is_french fails on 3dee21eb (English sentences on the French page)."""
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.request

from v9.delta import controls as CT, practice as PR
from v9.delta.web import DeltaServer

FORBIDDEN = {
    "hosting": re.compile(r"\b(hosted in canada|canadian (hosting|servers?|cloud)|data (is|are) stored in canada|hébergé(es?)? au canada|données (sont )?stockées au canada)\b", re.I),
    "endorsement": re.compile(r"\b(endorsed by|certified by|approved by the (government|regulator)|government[- ]approved|approuvé par le gouvernement|certifié par)\b", re.I),
    "results": re.compile(r"\b(outperform\w*|beats? the market|excess returns?|annuali[sz]ed returns?|surperform\w*|rendements? excédentaires?)\b", re.I),
    "development": re.compile(r"\b(developed|built) (entirely |fully )?offline\b|\bdéveloppé (entièrement )?hors ligne\b", re.I)}


def text(h):
    return html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(style|script)[^>]*>.*?</\1>", " ", h, flags=re.S)))


class Claims(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p")
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", timeout=60) as r:
            return r.read().decode()

    def test_controls_french_is_french(self):
        t = text(self.get("/controls?lang=fr"))
        for en in ("Canadian data residency or hosting", "government endorsement or certification", "all-offline development", "DISABLED — no hosted provider",
                   "hosted model inference", "no outbound requests from the runtime", "open a saved thesis", "fetch a new public filing", "thesis versions", "a public open-source release"):
            self.assertNotIn(en, t, en)
        for fr in ("résidence des données ou hébergement au Canada", "approbation ou certification gouvernementale", "développement entièrement hors ligne",
                   "DÉSACTIVÉE — aucun fournisseur hébergé", "aucune requête sortante depuis l’exécution du produit", "versions de thèse"):
            self.assertIn(fr, t, fr)
        self.assertNotRegex(t, r"Mode: |hébergée: |hors ligne: ")                                     # FR colon takes a no-break space
        self.assertNotRegex(t, r"n'est|n'a |d'une")

    def test_controls_english_and_json_unchanged(self):
        t = text(self.get("/controls?lang=en"))
        for en in ("Canadian data residency or hosting", "government endorsement or certification", "all-offline development (the development assistant is a cloud service)",
                   "hosted model inference", "thesis versions"):
            self.assertIn(en, t)
        s = CT.status(self.srv.desk)
        self.assertIn("Canadian data residency or hosting", s["not_claimed"]); self.assertEqual(s["operations"][-1]["operation"], "hosted model inference")

    def test_no_unsupported_claims_on_key_pages(self):
        for lang in ("en", "fr"):
            for path in ("/desk", "/protection", "/controls", "/projects", "/canada", "/thesis?company=ZZNR&tid=ZZNR-T1&v=1", "/review", "/review/proposal/check?example=right"):
                t = text(self.get(path + ("&" if "?" in path else "?") + f"lang={lang}"))
                t = " ".join(x for x in re.split(r"(?<=[.!?])\s+", t) if not re.search(r"not claimed|non revendiqué", x, re.I))   # explicit non-claims are allowed
                for fam, rx in FORBIDDEN.items():
                    self.assertIsNone(rx.search(t), f"{fam} claim on {path} ({lang}): {rx.search(t) and rx.search(t).group(0)}")


if __name__ == "__main__":
    unittest.main()


class ProtectionLinks(unittest.TestCase):
    """R03-42 wj (R0342-WJ-PROT-01): the /protection page's 'what you can do' list and its evidence table linked to bare /source, which
    answers 400 SOURCE (an archived source needs its address and digest): the action the page offers did not work. W03 requires 'what action
    is available through existing routes'. Now both point to Projects (a project's Sources page lists the archived documents and their
    checks). Every link on the page answers 200 without a refusal, EN and FR. Before: fails on 3dee21eb (/source?lang=xx -> 400)."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p")
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def test_every_link_on_protection_works(self):
        import urllib.error
        base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        for lang in ("en", "fr"):
            with urllib.request.urlopen(f"{base}/protection?lang={lang}", timeout=60) as r:
                h = r.read().decode()
            main = re.search(r"<main[^>]*>(.*)</main>", h, re.S).group(1)
            links = sorted({html.unescape(x) for x in re.findall(r'<a href="(/[^"#]*)"', main)})
            self.assertTrue(links)
            for u in links:
                try:
                    with urllib.request.urlopen(base + u, timeout=60) as r:
                        st, b = r.status, r.read().decode()
                except urllib.error.HTTPError as e:
                    st, b = e.code, e.read().decode()
                self.assertEqual(st, 200, u); self.assertNotIn("data-refusal=", b, u)
