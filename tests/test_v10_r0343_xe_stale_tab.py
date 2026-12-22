"""R03-43 xe (order §09 paragraph 2, rows A03.01 / A08.02): a stale tab saving a funding plan, through the served forms.

R0343-XE-STALE-01  Before (4cfc2a72): tab B (previewed on FP-1 v1) saved after tab A had saved v2 -> 409 with the edit form kept, but the
                   kept form still targets v1, so 'Preview' + 'Save' from it was refused again and again (no link to the latest version).
                   Now the page says which version the entries were made on and which was saved since, links to open the latest version and
                   to compare the two; nothing is saved and the entries stay (never silently rebased onto the newer version).
R0343-XE-LANG-01   Before: the language switch on that refused page pointed at /projects (the project list) with every typed plan value in
                   its URL, so switching language lost the kept entries. Now it reopens /project/funding (the page the form came from).
Duplicate POST, competing previews and a back-button resubmit give one effect (evidence xe/CONCURRENCY_R03_43.json).
FICTIONAL F15 practice data; server on 127.0.0.1, random port, shut down. worker check (Claude).
"""
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, practice as PR, research as R
from v9.delta.web import DeltaServer


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPEN = urllib.request.build_opener(_NoRedirect)


def _req(url, data=None):
    try:
        with OPEN.open(urllib.request.Request(url, data=data), timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def _form_fields(page, action):
    m = re.search(r'<form method="(get|post)" action="([^"]*' + re.escape(action) + r'[^"]*)">(.*?)</form>', page, re.S)
    body = m.group(3); out = []
    for tag in re.findall(r"<input[^>]*>", body):
        n = re.search(r'name="([^"]*)"', tag); v = re.search(r'value="([^"]*)"', tag); typ = re.search(r'type="([^"]*)"', tag)
        if not n or (typ and typ.group(1) in ("checkbox", "radio") and "checked" not in tag):
            continue
        out.append((n.group(1), html.unescape(v.group(1)) if v else ""))
    for n, opts in re.findall(r'<select name="([^"]*)"[^>]*>(.*?)</select>', body, re.S):
        os_ = [(re.search(r'value="([^"]*)"', at).group(1) if 'value="' in at else tx, "selected" in at) for at, tx in re.findall(r"<option([^>]*)>([^<]*)", opts)]
        sel = next((v for v, on in os_ if on), os_[0][0] if os_ else "")
        out.append((n, html.unescape(sel)))
    for n, tx in re.findall(r'<textarea name="([^"]*)"[^>]*>(.*?)</textarea>', body, re.S):
        out.append((n, html.unescape(tx)))
    return html.unescape(m.group(2)), out


class StaleTab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"]); PR.seed_f15(self.d, o["root"])
        self.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def preview_save(self, lang, amount):
        s, pg = _req(f"{self.base}/project/funding?pid=PJ-1&plan=FP-1&rev=1&fpm=edit&lang={lang}")
        act, f = _form_fields(pg, "/project/funding/preview?")         # R03-44 yi (order §20): the editor previews by POST (was a GET form)
        f = [(k, v) for k, v in f if k not in ("fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", amount)]
        s, pv = _req(self.base + act, urllib.parse.urlencode(f).encode())
        return _form_fields(pv, "/project/funding/save")

    def test_stale_tab_has_a_way_out_in_both_languages(self):
        for lang, words in (("en", "were made on version 1; version 2 was saved since"), ("fr", "ont été faites sur la version 1 ; la version 2 a été enregistrée depuis")):
            with self.subTest(lang=lang):
                if lang == "fr":
                    self.tearDown(); self.setUp()
                a_act, a = self.preview_save(lang, "25"); b_act, b = self.preview_save(lang, "27")
                self.assertEqual(_req(self.base + a_act, urllib.parse.urlencode(a).encode())[0], 303)
                s, pg = _req(self.base + b_act, urllib.parse.urlencode(b).encode())
                self.assertEqual(s, 409); self.assertIn(f'<html lang="{lang}"', pg); self.assertIn('value="27"', pg)
                self.assertIn('data-stale-target="2"', pg); self.assertIn(words, html.unescape(pg))                     # 4cfc2a72: absent
                links = [urllib.parse.unquote(html.unescape(x)) for x in re.findall(r'<a href="([^"]*)"', pg)]
                self.assertIn(f"/project/funding?pid=PJ-1&plan=FP-1&rev=2&fpm=edit&lang={lang}", links)
                self.assertTrue(any(x.startswith("/project/funding/compare?") and "pl=FP-1@1" in x and "pl=FP-1@2" in x for x in links))
                # R03-43 lead (integration with R0343-XN-PRIV-01): a page answering a POST switches language by a POST form to /lang/switch
                # (typed entries never enter a URL); the form must reopen the funding page with the entries (4cfc2a72: a link to /projects?...).
                fm = re.search(r'<form method="post" action="([^"]*)"[^>]*data-lang-switch="POST">(.*?)</form>', pg, re.S)
                self.assertTrue(fm, "no language-switch form"); hid = dict(re.findall(r'<input type="hidden" name="([^"]*)" value="([^"]*)"', fm.group(2)))
                self.assertIn(f"lang={'fr' if lang == 'en' else 'en'}", html.unescape(fm.group(1))); self.assertTrue(html.unescape(fm.group(1)).startswith("/lang/switch"))
                self.assertEqual(hid.get("to"), "/project/funding"); self.assertEqual(hid.get("fp_ob_1_amount"), "27")
                self.assertFalse([x for x in links if "fp_ob_1_amount" in x], "typed entries must not be in any link")
                s3, sp = _req(self.base + html.unescape(fm.group(1)), urllib.parse.urlencode(list(hid.items())).encode())
                self.assertEqual(s3, 200); self.assertIn(f'<html lang="{"fr" if lang == "en" else "en"}"', sp); self.assertIn('value="27"', sp)
                self.assertEqual([r["body"]["obligations"][0]["amount"] for r in R.ResearchStore(self.d.root).history("FP-1")], ["30", "25"])
                s2, cmp_ = _req(self.base + next(x for x in links if x.startswith("/project/funding/compare?") and "pl=" in x))
                self.assertEqual(s2, 200); self.assertIn('data-compared="FP-1@1,FP-1@2"', cmp_); self.assertIn('data-amount-match="MATCHED"', cmp_)

    def test_duplicate_post_is_one_effect(self):
        act, f = self.preview_save("en", "25"); body = urllib.parse.urlencode(f).encode()
        self.assertEqual([_req(self.base + act, body)[0] for _ in range(2)], [303, 303])
        self.assertEqual([r["revision"] for r in R.ResearchStore(self.d.root).history("FP-1")], [1, 2])


if __name__ == "__main__":
    unittest.main()
