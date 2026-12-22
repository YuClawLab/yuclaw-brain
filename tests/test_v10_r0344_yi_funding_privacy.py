"""R03-44 yi (order §20 paragraph 'funding edit and preview'): typed financial values in the funding-plan editor stay out of URLs.

Before (cb0937ea): the plan editor was a GET form, so Preview put every typed plan value (amounts, dates, labels) into the page address,
the browser history and the language link of the preview page; 'Back to edit' was a link carrying the same values; 'Add row' was a GET
submit. Now the editor, 'Add row' and 'Back to edit' POST to /project/funding/preview (nothing is saved there); the answered page carries
the entries only inside forms, and its language switch is the existing POST form to /lang/switch, which keeps the entries.
Saving is unchanged (POST /project/funding/save -> 303 to the plan, no typed values in the address).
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

SENT = {"en": "4321.77", "fr": "4321,77"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPEN = urllib.request.build_opener(_NoRedirect)


def _req(url, data=None):
    try:
        with OPEN.open(urllib.request.Request(url, data=data), timeout=60) as r:
            return r.status, r.headers.get("Location"), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), e.read().decode()


def _forms(page):
    out = []
    for attrs, body in re.findall(r"<form([^>]*)>(.*?)</form>", page, re.S):
        m = re.search(r'method="([^"]*)"', attrs); a = re.search(r'action="([^"]*)"', attrs)
        fields = []
        for tag in re.findall(r"<input[^>]*>", body):
            n = re.search(r'name="([^"]*)"', tag); v = re.search(r'value="([^"]*)"', tag); typ = re.search(r'type="([^"]*)"', tag)
            if not n or (typ and typ.group(1) in ("checkbox", "radio") and "checked" not in tag):
                continue
            fields.append((n.group(1), html.unescape(v.group(1)) if v else ""))
        for n, opts in re.findall(r'<select name="([^"]*)"[^>]*>(.*?)</select>', body, re.S):
            os_ = [(html.unescape(re.search(r'value="([^"]*)"', at).group(1)) if 'value="' in at else tx, "selected" in at) for at, tx in re.findall(r"<option([^>]*)>([^<]*)", opts)]
            fields.append((n, next((v for v, on in os_ if on), os_[0][0] if os_ else "")))
        for n, tx in re.findall(r'<textarea name="([^"]*)"[^>]*>(.*?)</textarea>', body, re.S):
            fields.append((n, html.unescape(tx)))
        out.append({"method": (m.group(1) if m else "get").lower(), "action": html.unescape(a.group(1)) if a else "", "attrs": attrs, "body": body, "fields": fields})
    return out


def _addresses(page):
    """Every address the page can navigate to without a POST body: links and GET form actions."""
    links = [html.unescape(x) for x in re.findall(r'href="([^"]*)"', page)]
    return links + [f["action"] for f in _forms(page) if f["method"] == "get"] + [html.unescape(x) for x in re.findall(r'formaction="([^"]*)"', page)]


class FundingPreviewPrivacy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"]); PR.seed_f15(self.d, o["root"])
        self.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def editor(self, lang):
        s, _, pg = _req(f"{self.base}/project/funding?pid=PJ-1&plan=FP-1&rev=1&fpm=edit&lang={lang}")
        self.assertEqual(s, 200)
        ed = next(f for f in _forms(pg) if any(k == "fp_ob_1_amount" for k, _ in f["fields"]))
        return pg, ed

    def test_editor_posts_and_add_row_posts(self):
        for lang in ("en", "fr"):
            with self.subTest(lang=lang):
                pg, ed = self.editor(lang)
                self.assertEqual(ed["method"], "post")                                              # cb0937ea: "get"
                self.assertTrue(ed["action"].startswith("/project/funding/preview?"), ed["action"])
                self.assertIn(("csrf", self.srv.csrf), ed["fields"])
                self.assertNotIn('formmethod="get"', ed["body"])                                    # cb0937ea: the add-row button was formmethod="get"
                add = [k for k, v in ed["fields"]]; self.assertIn("fpm", add)
                # add a row by POST: entries kept, nothing in the address
                f = [(k, v) for k, v in ed["fields"] if k not in ("fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", SENT[lang]), ("fp_add", "ob")]
                s, loc, pg2 = _req(self.base + ed["action"], urllib.parse.urlencode(f).encode())
                self.assertEqual(s, 200); self.assertIsNone(loc); self.assertIn(f'value="{SENT[lang]}"', pg2); self.assertIn('name="fp_ob_2_amount"', pg2)
                self.assertFalse([u for u in _addresses(pg2) if SENT[lang] in urllib.parse.unquote(u) or "fp_ob_1_amount" in u])
        self.assertEqual(len(R.ResearchStore(self.d.root).history("FP-1")), 1)                    # nothing saved by edit / add row

    def test_preview_keeps_values_out_of_every_address_and_language_switch_keeps_them(self):
        for lang in ("en", "fr"):
            with self.subTest(lang=lang):
                other = "fr" if lang == "en" else "en"
                _, ed = self.editor(lang)
                f = [(k, v) for k, v in ed["fields"] if k not in ("fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", SENT[lang])]
                s, loc, pv = _req(self.base + ed["action"], urllib.parse.urlencode(f).encode())
                self.assertEqual(s, 200); self.assertIsNone(loc); self.assertIn(f'<html lang="{lang}"', pv)
                self.assertIn('action="/project/funding/save?', pv)                                  # the preview was computed and offers the save
                bad = [u for u in _addresses(pv) if SENT[lang] in urllib.parse.unquote(u) or "fp_" in u]
                self.assertEqual(bad, [], "typed plan values in a page address")                     # cb0937ea: back-to-edit link + language link
                sw = next(x for x in _forms(pv) if 'data-lang-switch="POST"' in x["attrs"])
                self.assertTrue(sw["action"].startswith("/lang/switch?")); self.assertIn(("fp_ob_1_amount", SENT[lang]), sw["fields"]); self.assertIn(("fpm", "preview"), sw["fields"])
                s2, _, sp = _req(self.base + sw["action"], urllib.parse.urlencode(sw["fields"]).encode())
                self.assertEqual(s2, 200); self.assertIn(f'<html lang="{other}"', sp)
                # the same exact amount re-shown under the other language's number rule (cb0937ea: re-read under the other rule -> FPLAN_NUMBER refusal)
                self.assertIn(f'value="{SENT[other]}"', sp); self.assertNotIn('role="alert"', sp)
                self.assertIn('action="/project/funding/save?', sp)
                self.assertEqual([u for u in _addresses(sp) if SENT[lang] in urllib.parse.unquote(u) or "fp_" in u], [])
                # back to edit (POST) keeps the typed value
                be = next(x for x in _forms(pv) if 'data-back-edit="POST"' in x["attrs"])
                self.assertEqual(be["method"], "post"); self.assertIn(("fp_ob_1_amount", SENT[lang]), be["fields"])
                s3, _, bp = _req(self.base + be["action"], urllib.parse.urlencode(be["fields"]).encode())
                self.assertEqual(s3, 200); self.assertIn(f'name="fp_ob_1_amount" value="{SENT[lang]}"', bp)
        self.assertEqual(len(R.ResearchStore(self.d.root).history("FP-1")), 1)                    # previews and switches save nothing

    def test_number_typed_in_one_language_is_saved_exactly_after_a_switch(self):
        _, ed = self.editor("en")
        f = [(k, v) for k, v in ed["fields"] if k not in ("fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", "1,234.5")]
        _, _, pv = _req(self.base + ed["action"], urllib.parse.urlencode(f).encode())
        sw = next(x for x in _forms(pv) if 'data-lang-switch="POST"' in x["attrs"])
        _, _, sp = _req(self.base + sw["action"], urllib.parse.urlencode(sw["fields"]).encode())
        self.assertIn('value="1234,5"', sp)                                                           # grouping dropped, nothing rounded
        sv = next(x for x in _forms(sp) if x["action"].startswith("/project/funding/save?"))
        s, loc, _ = _req(self.base + sv["action"], urllib.parse.urlencode(sv["fields"]).encode())
        self.assertEqual(s, 303); self.assertEqual(R.ResearchStore(self.d.root).history("FP-1")[-1]["body"]["obligations"][0]["amount"], "1234.5")
        # a malformed amount is left exactly as typed and refused with its field (never guessed)
        f = [(k, v) for k, v in ed["fields"] if k not in ("fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", "12.3.4")]
        _, _, pv = _req(self.base + ed["action"], urllib.parse.urlencode(f).encode())
        self.assertIn('value="12.3.4"', pv); self.assertIn('role="alert"', pv)

    def test_save_from_post_preview_and_redirect_address(self):
        _, ed = self.editor("fr")
        f = [(k, v) for k, v in ed["fields"] if k not in ("fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", SENT["fr"])]
        _, _, pv = _req(self.base + ed["action"], urllib.parse.urlencode(f).encode())
        sv = next(x for x in _forms(pv) if x["action"].startswith("/project/funding/save?"))
        s, loc, _ = _req(self.base + sv["action"], urllib.parse.urlencode(sv["fields"]).encode())
        self.assertEqual(s, 303); q = urllib.parse.parse_qs(urllib.parse.urlsplit(loc).query)
        self.assertEqual(sorted(q), ["lang", "pid", "plan"]); self.assertNotIn("4321", loc)
        self.assertEqual([r["body"]["obligations"][0]["amount"] for r in R.ResearchStore(self.d.root).history("FP-1")], ["30", "4321.77"])

    def test_older_get_preview_address_still_answers(self):
        s, _, pg = _req(f"{self.base}/project/funding?pid=PJ-1&plan=FP-1&rev=1&fpm=edit&lang=en")
        ed = next(f for f in _forms(pg) if any(k == "fp_ob_1_amount" for k, _ in f["fields"]))
        q = [(k, v) for k, v in ed["fields"] if k not in ("csrf", "fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", "25"), ("lang", "en")]
        s, _, pv = _req(self.base + "/project/funding?" + urllib.parse.urlencode(q))
        self.assertEqual(s, 200); self.assertIn('action="/project/funding/save?', pv)               # a bookmarked GET preview still opens (read only)


if __name__ == "__main__":
    unittest.main()
