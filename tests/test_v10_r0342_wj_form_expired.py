"""R03-42 wj (R0342-WJ-ERR-02): a form sent with a token that does not match the running server — the everyday case is a page left open
while YUCLAW was restarted (A14 'reopen locally'), then Save pressed — answered the raw English text "csrf token missing or wrong" (no page
language, no statement of what was saved, no next action, no way back). Now: 403 with a typed EN/FR page (data-refusal=FORM_EXPIRED) that
says nothing was saved, what to do, and links back to the page the form came from (same-origin Referer only; never another host, never the
refused values). Nothing is written. FICTIONAL practice data in a temp dir (worker check (Claude)).
Before: test_restart_then_submit and test_foreign_referer_and_no_referer fail on 3dee21eb (plain text, no page)."""
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import practice as PR
from v9.delta.web import DeltaServer


def tree(root):
    return {str(p): p.read_bytes() for p in sorted(pathlib.Path(root).rglob("*")) if p.is_file() and not p.name.endswith(".lock")}


class FormExpired(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.o = PR.init(pathlib.Path(self.tmp.name) / "p")

    def tearDown(self):
        self.tmp.cleanup()

    def server(self):
        s = DeltaServer(self.o["workspace"], self.o["out"], port=0, desk_dir=self.o["desk"]); threading.Thread(target=s.serve_forever, daemon=True).start()
        return s

    def post(self, srv, path, data, referer=None):
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", data=urllib.parse.urlencode(data).encode(), headers={"Referer": referer} if referer else {})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def test_restart_then_submit(self):
        old = self.server(); token = old.csrf; old.shutdown(); old.server_close()                    # the page (and its token) came from the earlier process
        new = self.server()
        try:
            before = tree(self.tmp.name)
            for lang, h1, saved in (("en", "This form is out of date", "Nothing was read from the form and nothing was saved"),
                                    ("fr", "Ce formulaire n’est plus à jour", "Rien n’a été lu dans le formulaire et rien n’a été enregistré")):
                page = f"http://127.0.0.1:{new.server_address[1]}/review/board?c1=ZZNR-T1.v1&c2=ZZCP-T1.v1&lang={lang}"
                s, h = self.post(new, f"/review/board/save?lang={lang}", {"csrf": token, "c1": "ZZNR-T1.v1", "bname": "Kept (FICTIONAL)"}, referer=page)
                t = html.unescape(h)
                self.assertEqual(s, 403); self.assertIn(f'<html lang="{lang}"', h); self.assertIn('data-refusal="FORM_EXPIRED"', h)
                self.assertIn(h1, t); self.assertIn(saved, t); self.assertIn('data-next-action="FORM_EXPIRED"', h)
                back = [html.unescape(x) for x in re.findall(r'<a href="(/review/board\?[^"]*)"', h)]
                self.assertEqual(back, [f"/review/board?c1=ZZNR-T1.v1&c2=ZZCP-T1.v1&lang={lang}"])
                self.assertNotIn("Kept (FICTIONAL)", h)                                               # refused values are not echoed
                with urllib.request.urlopen(f"http://127.0.0.1:{new.server_address[1]}{back[0]}", timeout=60) as r:   # the way back works and the form is current
                    self.assertEqual(r.status, 200); b = r.read().decode(); self.assertIn(new.csrf, b)
            self.assertEqual(tree(self.tmp.name), before)
        finally:
            new.shutdown(); new.server_close()

    def test_foreign_referer_and_no_referer(self):
        srv = self.server()
        try:
            for ref in ("http://evil.example/review/board?c1=x", f"http://127.0.0.1:1/projects?lang=en", None, "not a url \x00"):
                s, h = self.post(srv, "/projects/create?lang=en", {"csrf": "wrong", "name": "x"}, referer=ref)
                self.assertEqual(s, 403); self.assertIn('data-refusal="FORM_EXPIRED"', h)
                links = re.findall(r'<a href="([^"]*)"', re.search(r"<main[^>]*>(.*)</main>", h, re.S).group(1))
                self.assertEqual(links, ["/desk?lang=en"]); self.assertNotIn("evil", h)
        finally:
            srv.shutdown(); srv.server_close()

    def test_valid_token_still_saves(self):
        srv = self.server()
        try:
            s, h = self.post(srv, "/review/board/save?lang=en", {"csrf": srv.csrf, "c1": "ZZNR-T1.v1", "bname": "Saved (FICTIONAL)"})
            self.assertIn(s, (200, 303)); self.assertNotIn("FORM_EXPIRED", h)
        finally:
            srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    unittest.main()


class FormRefusalWayBack(unittest.TestCase):
    """R03-42 wj (R0342-WJ-NA-04): a refused form ('Enter a name and save again') answered a page whose only link was the research desk:
    the form and its selection (board columns c1/c2) were gone. Now the refusal links back to the page the form came from (same-origin Referer,
    the GET page's own query; the refused entries are not kept and the link says so). A detail page refused for an unknown record names the
    list it points to (/project* -> Projects), and its language switch reopens the same request instead of jumping to the desk.
    Before: every test here fails on 3dee21eb (desk-only links; switch to /desk)."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p")
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def main_links(self, h):
        return [html.unescape(x) for x in re.findall(r'<a href="(/[^"]*)"', re.search(r"<main[^>]*>(.*)</main>", h, re.S).group(1))]

    def test_board_without_name_links_back_to_the_board(self):
        base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        for lang in ("en", "fr"):
            page = f"{base}/review/board?c1=ZZNR-T1.v1&c2=ZZCP-T1.v1&lang={lang}"
            s, h = FormExpired.post(self, self.srv, f"/review/board/save?lang={lang}", {"csrf": self.srv.csrf, "c1": "ZZNR-T1.v1", "c2": "ZZCP-T1.v1", "bname": ""}, referer=page)
            self.assertEqual(s, 409); self.assertIn('data-refusal="BOARD_NAME"', h)
            self.assertIn(f"/review/board?c1=ZZNR-T1.v1&c2=ZZCP-T1.v1&lang={lang}", self.main_links(h))
            with urllib.request.urlopen(f"{base}/review/board?c1=ZZNR-T1.v1&c2=ZZCP-T1.v1&lang={lang}", timeout=60) as r:
                b = r.read().decode(); self.assertIn('name="bname"', b); self.assertIn("ZZCP-T1 v1", b)

    def test_unknown_project_names_projects_and_switch_keeps_request(self):
        for lang, other in (("en", "fr"), ("fr", "en")):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}/project?pid=PJ-99&lang={lang}", timeout=60); self.fail("expected 404")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 404); h = e.read().decode()
            self.assertIn(f"/projects?lang={lang}", self.main_links(h))
            sw = html.unescape(re.search(r'<a href="([^"]*)" lang="(en|fr)" class="noprint">', h).group(1))
            self.assertEqual(sw, f"/project?pid=PJ-99&lang={other}")
