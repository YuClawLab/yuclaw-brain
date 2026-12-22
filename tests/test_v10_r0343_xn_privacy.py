"""R03-43 §15 (worker xn; worker check (Claude)): what a user types stays out of link addresses (R0343-XN-PRIV-01).

Before (4cfc2a72): a page answering a refused form carried the typed free text in its language-switch link and in section links, e.g.
POST /projects/create with a project name, a question and a malformed cutoff answered 409 with
  <a href="/projects?name=<typed name>&question=<typed question>&cutoff=…&lang=fr">Français</a>
so the private text entered the URL (browser history, a copied link, the Referer of the next request). Same for /project/member/add,
/project/calendar/new and every other form whose refusal re-shows the form.
After: on a page answering a POST the language switch is a small POST form to /lang/switch (same values in hidden fields, the form
token, nothing saved) and section links carry no free-text value; GET pages keep their switch link unchanged (R0342-WJ-LANG-01).
A synthetic canary is typed into the forms; FICTIONAL practice workspace only. unittest-compatible."""
import html
import io
import json
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, practice as PR, rproject as P
from v9.delta.web import DeltaServer

CAN = "ZZCANARY-r0343xn"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class TypedTextStaysOutOfAddresses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "w"); cls.d = K.Desk(o["desk"])
        cls.pid = P.create(cls.d, name="Fictional project", question="Which fictional figures?")["id"]
        cls.err = io.StringIO(); cls._real = sys.stderr; sys.stderr = cls.err
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"; cls.op = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); sys.stderr = cls._real; cls.tmp.cleanup()

    def http(self, path, data=None):
        body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
        req = urllib.request.Request(self.base + path, data=body, headers={"Referer": self.base + "/projects?lang=en", "Origin": self.base})
        try:
            r = self.op.open(req, timeout=60); return r.status, dict(r.headers), r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode("utf-8")

    def addresses(self, h):
        return [html.unescape(u) for u in re.findall(r'(?:href|src|action|formaction)="([^"]*)"', h)]

    def assertNoCanaryInAddresses(self, h, hd=None):
        bad = [u for u in self.addresses(h) if CAN in urllib.parse.unquote_plus(u)]
        self.assertEqual(bad, []); self.assertNotIn(CAN, urllib.parse.unquote_plus((hd or {}).get("Location") or ""))

    def projects(self):
        return len([r for r in (self.d.root / "review" / "research.jsonl").read_text().splitlines() if '"PROJECT"' in r])

    def test_refused_project_form_keeps_typed_text_out_of_links_and_switches_by_post(self):
        for lang, other in (("en", "fr"), ("fr", "en")):
            n0 = self.projects()
            st, hd, h = self.http(f"/projects/create?lang={lang}", {"csrf": self.srv.csrf, "name": f"Name {CAN}", "question": f"Question {CAN}", "cutoff": "31/12/2026"})
            self.assertEqual(st, 409); self.assertNoCanaryInAddresses(h, hd)
            self.assertIn(f'value="Name {CAN}"', h)                                                    # the unsaved entry is re-shown (in the form, not a link)
            m = re.search(r'(?s)<form method="post" action="([^"]+)"[^>]*data-lang-switch="POST">(.*?)</form>', h); self.assertIsNotNone(m)
            self.assertEqual(html.unescape(m.group(1)), f"/lang/switch?lang={other}")
            fields = [(html.unescape(k), html.unescape(v)) for k, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)">', m.group(2))]
            self.assertIn(("to", "/projects"), fields); self.assertIn(("name", f"Name {CAN}"), fields)
            st2, hd2, h2 = self.http(html.unescape(m.group(1)), fields)                                 # press the switch
            self.assertEqual(st2, 200); self.assertIn(f'<html lang="{other}"', h2); self.assertIn(f'value="Name {CAN}"', h2)
            self.assertIn(f"Question {CAN}</textarea>", h2); self.assertNoCanaryInAddresses(h2, hd2)
            self.assertEqual(self.projects(), n0)                                                       # nothing saved by either step

    def test_other_refused_forms_keep_typed_text_out_of_links(self):
        for path, data in (("/project/member/add", {"pid": self.pid, "id": f"{CAN}", "rev": "x"}), ("/project/calendar/new", {"pid": self.pid, "label": f"Label {CAN}", "opening": "not a number"}),
                           ("/review/board/save", {"c1": "ZZNR-T1.v1", "c2": "ZZCP-T1.v1", "bname": "", "note": f"Note {CAN}"})):
            for lang in ("en", "fr"):
                st, hd, h = self.http(f"{path}?lang={lang}", dict(data, csrf=self.srv.csrf))
                self.assertGreaterEqual(st, 300, path); self.assertNoCanaryInAddresses(h, hd)

    def test_get_pages_keep_their_switch_link(self):
        st, _hd, h = self.http("/thesis?company=ZZNR&tid=ZZNR-T1&v=1&thr=40&lang=en")
        self.assertEqual(st, 200); sw = html.unescape(re.search(r'<a href="([^"]*)" lang="fr" class="noprint">', h).group(1))
        self.assertIn("thr=40", sw); self.assertNotIn('data-lang-switch="POST"', h)

    def test_switch_refuses_an_unknown_page_and_an_expired_form(self):
        for lang in ("en", "fr"):
            st, _hd, h = self.http(f"/lang/switch?lang={lang}", {"csrf": self.srv.csrf, "to": "https://outside.invalid/x"})
            self.assertEqual(st, 400); self.assertIn('data-refusal="LANG_SWITCH_TARGET"', h); self.assertIn(f'<html lang="{lang}"', h)
            st, _hd, h = self.http(f"/lang/switch?lang={lang}", {"csrf": "stale", "to": "/projects", "name": f"Name {CAN}"})
            self.assertEqual(st, 403); self.assertNoCanaryInAddresses(h)

    def test_server_log_never_carries_typed_text(self):
        self.http("/projects/create?lang=en", {"csrf": self.srv.csrf, "name": f"Name {CAN}", "question": f"Q {CAN}", "cutoff": "bad"})
        self.assertNotIn(CAN, self.err.getvalue())


if __name__ == "__main__":
    unittest.main()
