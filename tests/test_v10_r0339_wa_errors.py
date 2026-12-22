"""R03-39 worker wa (W02 error matrix / B French refusals) regressions. FICTIONAL practice data in temp dirs only.

Before (26671a49): an unreadable, undecodable or malformed stored file reached `_guarded` and answered a generic 500 (UNEXPECTED) that did not
say what failed or whether anything was saved; a malformed revision reference on save answered 500; refusals on French pages were English
("SCENARIO_STORE: unknown scenario"); an unknown saved scenario re-opened the default calculator at 200.
After: typed pages (RECORD_MISSING 404, RECORD_ACCESS_DENIED / RECORD_ENCODING / RECORD_MALFORMED 503) naming the operation, the file
(relative, escaped), whether anything was saved and the next action, with a return link in the page language; unexpected faults keep the
generic 500."""
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v9_delta_desk import BRIEF  # noqa: E402
from test_v9_delta_workspace import CIFR  # noqa: E402
from v9.delta import desk as K, practice as PR  # noqa: E402

FNAME = "Rapport d’été — l'analyse «<b>x<i>» " + "long" * 20 + ".md"
_TEMPLATE = None


def template():
    """One seeded fictional workspace per test run; every test works on its own copy."""
    global _TEMPLATE
    if _TEMPLATE is None:
        root = pathlib.Path(tempfile.mkdtemp(prefix="r0339wa_tpl_")); ws = root / "ws"; PR.init(ws); PR.seed_funding(ws)
        d = ws / "desk"; (d / "c/TSTCO").mkdir(parents=True, exist_ok=True)
        (d / "c/TSTCO/case.json").write_text(json.dumps(CIFR)); (d / "c/TSTCO/brief.json").write_text(json.dumps(BRIEF)); (d / "c/TSTCO" / FNAME).write_text("# été\n")
        meta = json.loads((d / "DESK.json").read_text()); meta["pools"]["practice"].append("TSTCO")
        meta["companies"]["TSTCO"] = {"name": "TestCo l'été <i>fictional</i>", "pool": "practice", "case": "c/TSTCO/case.json", "brief": "c/TSTCO/brief.json", "files_dir": "c/TSTCO",
                                      "files": [{"name": FNAME, "label": {"en": "Note l'été", "fr": "Note l’été"}, "kind": "md", "sha256": "0" * 64, "bytes": 8}],
                                      "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "checked", "fr": "vérifié"}},
                                      "latest_filing": {"form": "10-Q", "filing_date": "2026-08-04"}}
        (d / "DESK.json").write_text(json.dumps(meta, ensure_ascii=False))
        dk = K.Desk(d); sid = dk.store.save(dk.case("TSTCO"), "Scénario d'été (x)", {})["scenario_id"]
        (root / "sid").write_text(sid); _TEMPLATE = root
    return _TEMPLATE


def tree(root):
    out = {}
    for p in sorted(pathlib.Path(root).rglob("*")):
        if p.is_file() and not p.is_symlink():
            try:
                out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
            except PermissionError:
                out[str(p.relative_to(root))] = "<unreadable>"
    return out


class Base(unittest.TestCase):
    def setUp(self):
        from v9.delta.web import DeltaServer
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0339wa_")); self.ws = self.tmp / "ws"; shutil.copytree(template() / "ws", self.ws)
        self.desk = self.ws / "desk"; self.sid = (template() / "sid").read_text()
        self.srv = DeltaServer(self.ws / "research/ledger", self.ws / "out", port=0, desk_dir=self.desk)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.err = io.StringIO(); self._real = sys.stderr; sys.stderr = self.err

    def tearDown(self):
        sys.stderr = self._real; self.srv.shutdown(); self.srv.server_close()
        for p in self.tmp.rglob("*"):
            try:
                os.chmod(p, 0o755 if p.is_dir() else 0o644)
            except OSError:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _open(self, req):
        class NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        try:
            with urllib.request.build_opener(NR).open(req, timeout=120) as r:
                return r.status, r.read().decode("utf-8"), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8"), dict(e.headers)

    def get(self, path):
        return self._open(urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{path}"))

    def post(self, path, data):
        body = urllib.parse.urlencode(dict(data, csrf=self.srv.csrf)).encode()
        return self._open(urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{path}", data=body, method="POST"))

    def typed(self, html, code, lang):
        self.assertIn(f'data-refusal="{code}"', html); self.assertIn(f'<html lang="{lang}"', html)
        self.assertNotIn(str(self.tmp), html); self.assertNotIn("Traceback", html); self.assertNotIn("UNEXPECTED", html)
        self.assertTrue(re.search(rf'href="/[a-z/]*\?(?:[^"]*&amp;)?lang={lang}', html), "return link keeps the language")


class ReadFailuresAreTyped(Base):
    def test_unreadable_journal_is_access_denied_in_both_languages_and_changes_nothing(self):
        f = self.desk / "review/research.jsonl"; before = tree(self.ws); os.chmod(f, 0)
        for lang, words in (("en", "permissions"), ("fr", "droits de votre compte")):
            s, h, _ = self.get(f"/projects?lang={lang}"); self.assertEqual(s, 503); self.typed(h, "RECORD_ACCESS_DENIED", lang); self.assertIn(words, h)
            self.assertIn("review/research.jsonl", h)
        os.chmod(f, 0o644); self.assertEqual(tree(self.ws), before)
        self.assertIn("refused GET /projects: RECORD_ACCESS_DENIED (PermissionError); details withheld", self.err.getvalue()); self.assertNotIn(str(self.tmp), self.err.getvalue())

    def test_malformed_journal_line_refuses_a_write_without_saving_or_a_success_banner(self):
        f = self.desk / "review/research.jsonl"; lines = f.read_bytes().split(b"\n"); lines.insert(len(lines) // 2, b'{"kind": "NOTE", not json'); f.write_bytes(b"\n".join(lines))
        before = tree(self.ws)
        for lang in ("en", "fr"):
            s, h, _ = self.post(f"/projects/create?lang={lang}", {"lang": lang, "name": "Projet d'été <b>x</b>", "question": "Quoi ?"})
            # R03-39 integration (lead): after the journal repair (wb, R0339-WB-JOURNAL) the store itself refuses a damaged committed line as
            # JOURNAL_DAMAGED (with its line number) before any write, so the code is JOURNAL_DAMAGED, not the generic RECORD_MALFORMED; the
            # requirements this test states are unchanged: 503, nothing saved, the damaged file intact, a next action, no reflected markup.
            self.assertEqual(s, 503); self.typed(h, "JOURNAL_DAMAGED", lang); self.assertNotIn("<b>x</b>", h)
            self.assertIn("n’y a pas été ajouté" if lang == "fr" else "was not added to it", h); self.assertIn('data-next-action="JOURNAL_DAMAGED"', h)
            self.assertIn("research.jsonl", h)
            if lang == "fr":
                self.assertIn("la ligne ", h); self.assertNotIn("record line", h.split("<details>")[0])
            s, h, _ = self.get(f"/project/calendar?pid=PJ-1&lang={lang}"); self.assertEqual(s, 503); self.typed(h, "JOURNAL_DAMAGED", lang)
        self.assertEqual(tree(self.ws), before, "no partial write, the damaged file is intact")

    def test_case_file_undecodable_or_missing(self):
        c = self.desk / "c/TSTCO/case.json"
        c.write_bytes(b'{"entity": "\xff\xfe"}')
        for lang in ("en", "fr"):
            s, h, _ = self.get(f"/workspace?company=TSTCO&lang={lang}"); self.assertEqual(s, 503); self.typed(h, "RECORD_ENCODING", lang)
        c.unlink()
        for lang in ("en", "fr"):
            s, h, _ = self.get(f"/workspace?company=TSTCO&lang={lang}"); self.assertEqual(s, 404); self.typed(h, "RECORD_MISSING", lang)

    def test_unreadable_listed_file_label_is_escaped_and_relative(self):
        os.chmod(self.desk / "c/TSTCO" / FNAME, 0)
        s, h, _ = self.get("/files/" + urllib.parse.quote(FNAME) + "?company=TSTCO&lang=fr")
        self.assertEqual(s, 503); self.typed(h, "RECORD_ACCESS_DENIED", "fr"); self.assertNotIn("<b>x<i>", h); self.assertNotIn("<i>", h.split("<main", 1)[1])

    def test_an_unexpected_fault_keeps_the_generic_500(self):
        real = K.v_company
        def boom(*a, **k):
            raise RuntimeError("internal fault with /secret/path")
        K.v_company = boom
        try:
            s, h, _ = self.get("/company?company=TSTCO&lang=fr")
        finally:
            K.v_company = real
        self.assertEqual(s, 500); self.assertIn('data-refusal="UNEXPECTED"', h); self.assertNotIn("/secret/path", h); self.assertNotIn("RECORD_", h)


class RefusalsAreTypedAndFrench(Base):
    def test_malformed_revision_reference_on_save_is_refused_not_500(self):
        for lang in ("en", "fr"):
            s, h, _ = self.post(f"/project/revisions/save?lang={lang}", {"lang": lang, "pid": "PJ-4", "old": "CC-1", "new": "CC-1", "token": "x"})
            self.assertEqual(s, 409, h[:300]); self.assertIn('data-refusal="SRCREV_REFERENCE"', h); self.assertNotIn("UNEXPECTED", h)
            if lang == "fr":
                self.assertIn("@RÉVISION", h); self.assertNotIn("a reference must be written", h)

    def test_unknown_saved_scenario_is_not_the_default_calculator(self):
        for lang in ("en", "fr"):
            s, h, _ = self.get(f"/workspace?company=TSTCO&sid=scn-000000000000&lang={lang}")
            self.assertEqual(s, 404); self.assertIn('data-refusal="SCENARIO_STORE"', h); self.assertNotIn('name="a"', h)
        self.assertIn("[SCENARIO_STORE]", h); self.assertNotIn("unknown scenario", h.split("<main", 1)[1]); self.assertIn("scénario", h)

    def test_french_refusal_text_is_french_for_known_codes(self):
        for code, detail in (("SCENARIO_STORE", "scenario journal chain broken"), ("THESIS", "ZZNR-T1 v1: stored digest mismatch"), ("RECORD_MISSING", "x"),
                             ("UNSUPPORTED_VERSION", "later"), ("PACKAGE_SCHEMA_UNSUPPORTED", "x"), ("CONTENT_DECISIONS_CHANGED", "x")):
            from v9.delta.contracts import DeltaRefusal
            p = K.refusal_parts(DeltaRefusal(code, detail), "fr"); self.assertEqual(p["code"], code)
            self.assertNotEqual(p["text"], f"{code}: {detail}"); self.assertNotIn(code + ":", p["text"])
            # R03-52 xj (R0352-XJ-CODELAST-01): English leads with the detail as a sentence; the code is shown after it as the reference
            en = K.refusal_parts(DeltaRefusal(code, detail), "en")["text"]; self.assertNotIn(code + ":", en); self.assertIn(detail[1:], en)


if __name__ == "__main__":
    unittest.main()
