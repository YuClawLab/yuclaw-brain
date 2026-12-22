"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). R0352-XJ-SRCERR-01 (MASTER s4 "Correct what customers see"
item 6 "/source errors in both languages"; NF-R0351-03; FN-06, FN-53).

On bc0b96a6 a /source link that cannot be opened answers HTTP 400 with, in English, the stored code first:
  'SOURCE: a source URL is required Check the reference, or archive the document first.'
and in French 'Le document source ne peut pas être utilisé. — une URL de source est requise [SOURCE] …'; neither page offers a way back
(only the navigation). Expected (written by hand): the FIRST sentence says in plain words why the source cannot be opened, in the page's
language; then what to do (reopen it from the page that cited it), that nothing was read, fetched or saved, and links to the projects and
the research desk; the stable reference (the code) is kept (data-refusal and a visible 'Reference: SOURCE' / 'Référence : SOURCE' after
the message); the technical detail stays available; HTTP status unchanged (400); no local path, no traceback."""
import html as _html
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from v9.delta import practice as PR
from v9.delta.web import DeltaServer

NB = "\u00a0"
CASES = {
    "missing_url": ("/source?lang={l}", "SOURCE",
                    {"en": "This source cannot be opened: the link does not say which document to open.",
                     "fr": "Cette source ne peut pas s’ouvrir" + NB + ": le lien n’indique pas quel document ouvrir."}),
    "bad_hash": ("/source?url=https%3A%2F%2Fexample.invalid%2Fa&sha=XYZ&lang={l}", "SOURCE",
                 {"en": "This source cannot be opened: the link names the document version in a form YUCLAW does not recognise (its fingerprint is incomplete or altered).",
                  "fr": "Cette source ne peut pas s’ouvrir" + NB + ": le lien désigne la version du document sous une forme que YUCLAW ne reconnaît pas (son empreinte est incomplète ou modifiée)."}),
    "bad_cutoff": ("/source?url=https%3A%2F%2Fexample.invalid%2Fa&cutoff=2026-13-01&lang={l}", "SOURCE_CUTOFF",
                   {"en": "This source cannot be compared with your research date: the date in the link is not a real calendar date (YYYY-MM-DD).",
                    "fr": "Cette source ne peut pas être comparée à votre date de recherche" + NB + ": la date du lien n’est pas une date réelle (AAAA-MM-JJ)."}),
}
NEXT = {"en": "Open the source again from the page that cited it (the question’s evidence page or the project’s sources). Nothing was read, fetched or saved.",
        "fr": "Rouvrez la source depuis la page qui la cite (page des éléments probants de la question ou sources du projet). Rien n’a été lu, téléchargé ni enregistré."}


def text(h):
    m = re.search(r'(?s)<main id="main"[^>]*>(.*)</main>', h)
    return re.sub(r"[ \t\r\n]+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", m.group(1) if m else h)))).strip()


class SourceErrors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "p")
        cls.srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"]))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=60) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_first_sentence_recovery_and_reference(self):
        for case, (path, code, first) in CASES.items():
            for lang in ("en", "fr"):
                with self.subTest(case=case, lang=lang):
                    st, h = self.get(path.format(l=lang)); self.assertEqual(st, 400)
                    alert = re.search(r'(?s)<section role="alert" data-refusal="' + code + r'"[^>]*>(.*?)</section>', h)
                    self.assertIsNotNone(alert, "a refusal section with its stable code")
                    t = text(alert.group(1))
                    self.assertTrue(t.startswith(first[lang]), t[:300])                                   # the first sentence, not the code
                    self.assertIn(NEXT[lang], t)
                    self.assertIn(("Référence" + NB + ": " if lang == "fr" else "Reference: ") + code, t)    # stable reference kept, after the message
                    links = [_html.unescape(x) for x in re.findall(r'<a href="([^"]+)"', alert.group(1))]
                    self.assertIn(f"/projects?lang={lang}", links); self.assertIn(f"/desk?lang={lang}", links)
                    self.assertNotIn("Traceback", h); self.assertNotIn(self.tmp.name, h)

    def test_detail_still_available(self):
        st, h = self.get("/source?lang=en"); self.assertIn("a source URL is required", text(h))
        st, h = self.get("/source?lang=fr"); self.assertIn("une URL de source est requise", text(h))

    def test_valid_address_unchanged(self):
        st, h = self.get("/source?url=https%3A%2F%2Fexample.invalid%2Fa&lang=en"); self.assertEqual(st, 200)       # a pending source is not a refusal
        self.assertNotIn('role="alert" data-refusal="SOURCE"', h)


if __name__ == "__main__":
    unittest.main()
