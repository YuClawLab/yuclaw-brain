"""R03-44 yi (order §19 journey I, §20 'alternative branches' / 'project comparison'): a branch is compared with the checkpoint it
came from, through the served pages.

Before (cb0937ea): after 'Fork from this checkpoint' the branch project's checkpoints page offered only the branch's own checkpoints in
its comparison form, so the customer could not compare the branch with its origin (a dead end; typing /project/compare without a and b
answers 404). Now the form also offers the origin checkpoint (named as the branch's origin, preselected as the first side) and the
comparison opens. FICTIONAL F15 practice data; local server. worker check (Claude)."""
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, pcheck as CK, practice as PR, rproject as P
from v9.delta.web import DeltaServer


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _req(url, data=None):
    try:
        with urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(url, data=data), timeout=60) as r:
            return r.status, r.headers.get("Location"), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), e.read().decode()


def _form(page, action):
    m = re.search(r'<form method="(get|post)" action="([^"]*' + re.escape(action) + r'[^"]*)">(.*?)</form>', page, re.S)
    if not m:
        return None
    f = [(n, html.unescape(v)) for n, v in re.findall(r'<input type="hidden" name="([^"]*)" value="([^"]*)"', m.group(3))]
    sels = {n: re.findall(r'<option value="([^"]*)"( selected)?>([^<]*)</option>', body) for n, body in re.findall(r'<select name="([^"]*)">(.*?)</select>', m.group(3), re.S)}
    return {"method": m.group(1), "action": html.unescape(m.group(2)), "fields": f, "selects": sels}


class BranchCompare(unittest.TestCase):
    def test_branch_offers_its_origin_checkpoint_for_comparison(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "p"); d = K.Desk(o["desk"]); PR.seed_f15(d, o["root"])
            ck, _ = CK.checkpoint_and_attach(d, P.get(d, "PJ-1"), note="fictional origin")
            srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=srv.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            try:
                for lang, word in (("en", "origin of this branch"), ("fr", "point d’origine de cette branche")):
                    with self.subTest(lang=lang):
                        _, _, pg = _req(f"{base}/project/checkpoint?pid=PJ-1&ck={ck['id']}&lang={lang}")
                        fk = _form(pg, "/project/fork?"); self.assertEqual(fk["method"], "post")
                        s, loc, _ = _req(base + fk["action"], urllib.parse.urlencode(fk["fields"] + [("name", f"FICTIONAL branch {lang}")]).encode()); self.assertEqual(s, 303)
                        bp = urllib.parse.parse_qs(urllib.parse.urlsplit(loc).query)["pid"][0]; self.assertNotEqual(bp, "PJ-1")
                        _, _, cp = _req(f"{base}/project/checkpoints?pid={bp}&lang={lang}")
                        sv = _form(cp, "/project/checkpoint/save?")
                        s, loc, _ = _req(base + sv["action"], urllib.parse.urlencode(sv["fields"] + [("note", "FICTIONAL branch checkpoint")]).encode()); self.assertEqual(s, 303)
                        _, _, ckp = _req(base + loc)                                                                # the saved checkpoint page links back to the list (cb0937ea: no link)
                        back = [html.unescape(x) for x in re.findall(r'href="([^"]*)"', ckp) if html.unescape(x).startswith(f"/project/checkpoints?pid={bp}")]
                        self.assertTrue(back, "no link from a checkpoint to the checkpoint list")
                        _, _, cp = _req(base + back[0])
                        cf = _form(cp, "/project/compare"); self.assertIsNotNone(cf)
                        a_opts = cf["selects"]["a"]
                        self.assertIn(ck["id"], [v for v, _, _ in a_opts])                                     # cb0937ea: only the branch's own checkpoints
                        self.assertTrue(any(v == ck["id"] and sel for v, sel, _ in a_opts)); self.assertIn(word, html.unescape(cp))
                        b_ = [v for v, _, _ in cf["selects"]["b"] if v != ck["id"]][0]
                        s, _, cmp_ = _req(base + cf["action"] + "?" + urllib.parse.urlencode(cf["fields"] + [("a", ck["id"]), ("b", b_), ("lang", lang)]))
                        self.assertEqual(s, 200); self.assertIn(f'<html lang="{lang}"', cmp_); self.assertNotIn("Traceback", cmp_)
            finally:
                srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    unittest.main()
