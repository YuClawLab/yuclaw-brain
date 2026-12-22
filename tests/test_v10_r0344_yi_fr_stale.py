"""R03-44 yi (R0343-XE-FR-01, row A08.02): the French FPLAN_STALE_TARGET refusal states both revisions and the next action.

Before (cb0937ea): 'Ce plan a une version plus récente que celle prévisualisée. Rien n’a été enregistré.' (no revision numbers, no next
action) while English said 'FP-1 has a newer revision (3) than the one previewed (2); nothing was saved. Open the latest saved version, then
make your change again.' Now French says the plan, both revisions, that nothing was saved, and the same next action. English unchanged.
FICTIONAL F15 practice data; worker check (Claude)."""
import html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, funding_view as FV, practice as PR
from v9.delta.contracts import DeltaRefusal
from v9.delta.web import DeltaServer

EXC = DeltaRefusal("FPLAN_STALE_TARGET", "FP-1 has a newer revision (3) than the one previewed (2); nothing was saved")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _req(url, data=None):
    try:
        with urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(url, data=data), timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def _fields(page, action):
    m = re.search(r'<form method="post" action="([^"]*' + re.escape(action) + r'[^"]*)"[^>]*>(.*?)</form>', page, re.S)
    out = []
    for tag in re.findall(r"<input[^>]*>", m.group(2)):
        n = re.search(r'name="([^"]*)"', tag); v = re.search(r'value="([^"]*)"', tag); typ = re.search(r'type="([^"]*)"', tag)
        if n and not (typ and typ.group(1) in ("checkbox", "radio") and "checked" not in tag):
            out.append((n.group(1), html.unescape(v.group(1)) if v else ""))
    for n, opts in re.findall(r'<select name="([^"]*)"[^>]*>(.*?)</select>', m.group(2), re.S):
        os_ = [(html.unescape(re.search(r'value="([^"]*)"', at).group(1)) if 'value="' in at else tx, "selected" in at) for at, tx in re.findall(r"<option([^>]*)>([^<]*)", opts)]
        out.append((n, next((v for v, on in os_ if on), os_[0][0] if os_ else "")))
    for n, tx in re.findall(r'<textarea name="([^"]*)"[^>]*>(.*?)</textarea>', m.group(2), re.S):
        out.append((n, html.unescape(tx)))
    return html.unescape(m.group(1)), out


class FrStaleTarget(unittest.TestCase):
    def test_sentence(self):
        fr = FV.refusal(EXC, "fr")
        for part in ("FP-1", "révision 3", "révision 2", "Rien n’a été enregistré", "Ouvrez la dernière version enregistrée, puis refaites votre modification."):
            self.assertIn(part, fr)                                                                 # cb0937ea: no revisions, no next action
        self.assertNotIn("'", fr)
        self.assertEqual(FV.refusal(EXC, "en"), "FP-1 has a newer revision (3) than the one previewed (2); nothing was saved. Open the latest saved version, then make your change again.")

    def test_served_stale_tab_in_french(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "p"); d = K.Desk(o["desk"]); PR.seed_f15(d, o["root"])
            srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=srv.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            try:
                saves = []
                for amt in ("25", "27"):
                    _, pg = _req(f"{base}/project/funding?pid=PJ-1&plan=FP-1&rev=1&fpm=edit&lang=fr")
                    m = re.search(r'<form method="(get|post)" action="([^"]*/project/funding(?:/preview)?\?[^"]*)">', pg)
                    act, f = _fields(pg, html.unescape(m.group(2)).split("?")[0] + "?") if m.group(1) == "post" else (None, None)
                    if act is None:                                                                   # cb0937ea: the editor was a GET form
                        g = re.search(r'<form method="get" action="([^"]*)">(.*?)</form>', pg, re.S)
                        f = [(n, html.unescape(v)) for n, v in re.findall(r'<input type="hidden" name="([^"]*)" value="([^"]*)"', g.group(2))]
                        f += [(n, html.unescape(v)) for n, v in re.findall(r'<input type="(?:text|date)" name="([^"]*)" value="([^"]*)"', g.group(2))]
                        f = [(k, v) for k, v in f if k not in ("fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", amt)]
                        _, pv = _req(base + html.unescape(g.group(1)) + "&" + urllib.parse.urlencode(f))
                    else:
                        f = [(k, v) for k, v in f if k not in ("fp_ob_1_amount", "fp_ob_1_ctxsrc")] + [("fp_ob_1_amount", amt)]
                        _, pv = _req(base + act, urllib.parse.urlencode(f).encode())
                    saves.append(_fields(pv, "/project/funding/save?"))
                self.assertEqual(_req(base + saves[0][0], urllib.parse.urlencode(saves[0][1]).encode())[0], 303)
                s, pg = _req(base + saves[1][0], urllib.parse.urlencode(saves[1][1]).encode())
                self.assertEqual(s, 409)
                alert = html.unescape(re.search(r'class="flash" role="alert">([^<]*)', pg).group(1))
                self.assertIn("révision 2", alert); self.assertIn("révision 1", alert); self.assertIn("Ouvrez la dernière version enregistrée", alert)
            finally:
                srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    unittest.main()
