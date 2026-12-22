"""R03-40 wb worker regressions (FICTIONAL data only, temporary folders; nothing here touches a real desk).

R0340-ERR-01: with the research-preparation marker unreadable, every ENGLISH page answered 503 with only
"PREPARATION_MARKER_UNREADABLE: ISOLATED_WORKSPACE.json cannot be read; nothing was exported" (no next action; "nothing was exported" is
wrong on a page view). Expected outcomes: evidence_r0340_*/wb/err01/ERR01_EXPECTED_BEFORE_IMPLEMENTATION.json."""
import html as _html
import io
import json
import os
import pathlib
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0337_w03_review import Base  # noqa: E402


def plain(h: str) -> str:
    """Page text without tags, entities decoded, no-break spaces as spaces (French typography)."""
    import re
    return _html.unescape(re.sub(r"<[^>]+>", "", h)).replace("\u00a0", " ")


class _Served(Base):
    def setUp(self):
        super().setUp()
        from v9.delta.store import DeltaStore
        from v9.delta.web import DeltaServer
        DeltaStore(self.root / "led", create=True); (self.root / "out").mkdir()
        self.srv = DeltaServer(self.root / "led", self.root / "out", port=0, desk_dir=self.d.root)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.err = io.StringIO(); self._real = sys.stderr; sys.stderr = self.err

    def tearDown(self):
        sys.stderr = self._real; self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def url(self, path):
        return f"http://127.0.0.1:{self.srv.server_address[1]}{path}"

    def get(self, path):
        try:
            with urllib.request.urlopen(self.url(path), timeout=60) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def post(self, path, form):
        data = urllib.parse.urlencode(dict(form, csrf=self.srv.csrf)).encode()
        req = urllib.request.Request(self.url(path), data=data, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "file permissions do not apply to root")
class MarkerUnreadablePages(_Served):
    """R0340-ERR-01 (fails on 3d5ea69a: the English page had no next action and said 'nothing was exported')."""
    ROUTES = ("/", "/owner", "/projects", "/desk")

    def marker(self):
        return self.d.root / "ISOLATED_WORKSPACE.json"

    def check_pages(self, cause_en, cause_fr):
        for route in self.ROUTES:
            for lang in ("en", "fr"):
                s, h = self.get(f"{route}?lang={lang}"); t = plain(h)
                self.assertEqual(s, 503, (route, lang)); self.assertIn('data-refusal="PREPARATION_MARKER_UNREADABLE"', h)
                self.assertIn(f'lang="{lang}"', h[:400]); self.assertNotIn(str(self.root), h); self.assertNotIn("Traceback", h)
                self.assertNotIn("nothing was exported", t, (route, lang))
                self.assertIn('data-next-action="PREPARATION_MARKER_UNREADABLE"', h, (route, lang))
                if lang == "en":
                    self.assertIn(cause_en, t); self.assertIn("then open this page again", t)
                    self.assertIn("Was anything saved? No. Nothing was saved or changed: this page only reads.", t)
                else:
                    self.assertIn(cause_fr, t); self.assertIn("puis rouvrez cette page", t); self.assertIn("Quelque chose a-t-il été enregistré ? Non. Rien n’a été enregistré ni modifié", t)
                    self.assertNotIn("cannot be read", t.split("détail technique")[0])

    def test_unreadable_marker_page_states_cause_saved_and_next_action_in_both_languages(self):
        os.chmod(self.marker(), 0)
        try:
            self.check_pages("ISOLATED_WORKSPACE.json (this workspace's research-preparation marker) cannot be read; the marker was not changed", "ISOLATED_WORKSPACE.json ne peut pas être lu")
        finally:
            os.chmod(self.marker(), 0o644)
        self.assertEqual(self.get("/projects?lang=en")[0], 200)

    def test_unknown_preparation_status_is_named_as_such(self):
        raw = self.marker().read_bytes(); m = json.loads(raw); m["preparation"] = {"schema": "yuclaw.research-preparation/9", "state": "RESEARCH_PREPARATION"}
        self.marker().write_text(json.dumps(m))
        try:
            self.check_pages("carries an unknown preparation status; the marker was not changed", "indique un statut de préparation inconnu")
        finally:
            self.marker().write_bytes(raw)

    def test_a_post_answering_a_page_compares_the_workspace_before_saying_nothing_was_saved(self):
        os.chmod(self.marker(), 0)
        try:
            for lang in ("en", "fr"):
                s, h = self.post(f"/workbook/preview?lang={lang}", {"company": "ZZNR"}); t = plain(h)
                if s == 404:                                            # no saved question for this fictional company: try a page-answering POST that exists
                    s, h = self.post(f"/operations/cancel?lang={lang}", {"op": "nope"}); t = plain(h)
                self.assertEqual(s, 503, lang); self.assertIn('data-refusal="PREPARATION_MARKER_UNREADABLE"', h)
                self.assertIn("Nothing was saved: the workspace files are as they were before this request." if lang == "en" else "Rien n’a été enregistré : les fichiers de l’espace sont tels qu’avant cette demande.", t)
        finally:
            os.chmod(self.marker(), 0o644)

    def test_an_export_still_says_nothing_was_exported(self):
        from v9.delta import prep as PRP
        from v9.delta.contracts import DeltaRefusal
        os.chmod(self.marker(), 0)
        try:
            with self.assertRaises(DeltaRefusal) as e:
                PRP.record(self.d.root)
            self.assertTrue(str(e.exception).endswith("; nothing was exported"), str(e.exception))
        finally:
            os.chmod(self.marker(), 0o644)



class FrenchCatalogColons(unittest.TestCase):
    """R03-40 wb (handoff from worker we): French catalog/company card labels ended with ':' without the no-break space (U+00A0) the house
    style puts before it (fails on 3d5ea69a: 32 colons without it on the French list, ETF and company card pages). Catalog data values (fictional sponsor text) are not
    labels and are removed before the scan."""
    def test_every_label_colon_on_french_catalog_pages_has_a_no_break_space(self):
        import re
        import shutil
        import tempfile
        from v9.delta import canada_view as CV, desk as K, practice as PR
        tmp = pathlib.Path(tempfile.mkdtemp())
        try:
            o = PR.init(tmp / "ws"); d = K.Desk(o["desk"]); cat = PR.catalog()
            data = set()

            def walk(v):
                if isinstance(v, str):
                    data.add(v)
                elif isinstance(v, dict):
                    [walk(x) for x in v.values()]
                elif isinstance(v, list):
                    [walk(x) for x in v]
            walk(cat)
            pages = [("list", CV.v_list(d, "fr", {}))]                    # the compare page also shows events_view text (worker we's file): handed off
            pages += [(f"etf {t}", CV.v_etf(d, "fr", {"t": [t]})) for t in cat["etfs"]] + [(f"company {t}", CV.v_company(d, "fr", {"t": [t]})) for t in cat["companies"]]
            bad = []
            for name, b in pages:
                txt = _html.unescape(re.sub(r"<(style|script)[^>]*>.*?</\1>", " ", b.decode(), flags=re.S)); txt = re.sub(r"<[^>]+>", "\n", txt)
                for v in sorted(data, key=len, reverse=True):
                    if len(v) > 12 and ":" in v:
                        txt = txt.replace(v, " ")
                bad += [f"{name}: …{txt[max(0, m.start() - 30):m.end() + 3]}…" for m in re.finditer(r"(?<! ):(?=[\s ]|$)", txt)]
            self.assertEqual(bad, [])
            self.assertGreaterEqual(len(pages), 6)
        finally:
            shutil.rmtree(tmp)


class FrenchCodeInventory(unittest.TestCase):
    """R03-40 wb (order item 3, R0339-LIM-02): driven by tests/data/r0340_wb_fr_codes.json, the inventory of every typed refusal code in
    v9/delta. No code a browser request can reach falls back to the generic French sentence or to a family sentence; each has a next action
    in both languages unless its message already says what to do; the translated detail templates stay translated."""

    @classmethod
    def setUpClass(cls):
        cls.inv = json.loads((pathlib.Path(__file__).parent / "data" / "r0340_wb_fr_codes.json").read_text(encoding="utf-8"))
        from v9.delta import contracts as C, desk as K
        cls.C, cls.K = C, K

    def test_every_reachable_code_has_its_own_french_meaning(self):
        bad = {}
        for code in self.inv["http_reachable"]:
            if code in ("SCENARIO_UNITS", "THESIS_UNITS"):                     # rendered by desk.units_text from desk.REFUSAL_FR
                continue
            text, specific = self.K._fr_code(code)
            if not specific or text == self.C.GENERIC_FR:
                bad[code] = text
        self.assertEqual(bad, {}, f"{len(bad)} customer-reachable codes fall back to the generic or family French sentence")

    def test_the_french_refusal_never_shows_the_generic_sentence_and_escapes_its_detail(self):
        from v9.delta.contracts import DeltaRefusal
        bad = []
        for code in self.inv["http_reachable"]:
            h = self.K.refusal_html(DeltaRefusal(code, "<b>zz</b> /tmp/private"), "fr", ("/desk", "Bureau"))
            if self.C.GENERIC_FR in h or "<b>zz</b>" in h:
                bad.append(code)
        self.assertEqual(bad, [])

    def test_every_reachable_code_says_what_to_do_next_in_both_languages(self):
        act = getattr(self.K, "next_action", None)
        self.assertIsNotNone(act, "desk.next_action is missing")
        missing = [c for c in self.inv["http_reachable"] if c not in self.inv["action_in_message"]
                   and not (act(c, "fr") and (act(c, "en") or c in self.inv["en_action_in_message"]))]       # listed: the English detail itself says what to do
        self.assertEqual(missing, [])
        plain_fr = self.K.refusal_plain(self.C.DeltaRefusal("BOARD_COLUMN", "the note is empty"), "fr")
        self.assertIn(act("BOARD_COLUMN", "fr"), plain_fr)

    def test_every_typed_code_in_the_source_is_classified(self):
        import re
        src = pathlib.Path(__file__).resolve().parents[1] / "v9" / "delta"
        seen = set()
        for f in src.glob("*.py"):
            seen |= set(re.findall(r'DeltaRefusal\(\s*"([A-Z][A-Z0-9_]+)"', f.read_text(encoding="utf-8")))
        known = set(self.inv["http_reachable"]) | set(self.inv["not_customer_reachable"])
        self.assertEqual(sorted(seen - known), [], "a new typed code needs its French meaning and a place in the inventory (wb tools/inventory.py, tools/test_data.py)")

    def test_translated_detail_templates_stay_translated(self):
        import re
        lost = []
        for t in self.inv["translated_detail_templates"]:
            sample = re.sub(r"\{[^{}]*\}", "ZZ9", t)
            if not self.K._fr_detail(sample):
                lost.append(t)
        self.assertEqual(lost[:5], [])
        self.assertGreaterEqual(len(self.inv["translated_detail_templates"]), 800)


class FrenchRendererFallbacks(unittest.TestCase):
    """R03-40 wb: renderers with their own refusal tables show the shared French meaning (never the bare code or the English message) and
    the next action; a malformed form is a typed refusal."""

    def test_workbook_return_refusal_is_french_with_next_action(self):
        from v9.delta import desk as K, wbfund_view as WFV
        fr = WFV.code_txt("WB_INVALID", "not a readable .xlsx package", "fr", full=True)
        self.assertIn("Ce classeur n’est pas valide", fr); self.assertNotIn("not a readable", fr); self.assertIn(K.next_action("WB_INVALID", "fr"), fr)
        en = WFV.code_txt("WB_INVALID", "not a readable .xlsx package", "en", full=True)
        self.assertIn(K.next_action("WB_INVALID", "en"), en)
        self.assertNotIn("FIN_ACCOUNT", WFV.code_txt("FIN_ACCOUNT", "receiving account X is not an account of this calendar; nothing was run", "fr"))

    def test_review_action_with_a_malformed_item_is_a_typed_refusal(self):
        import tempfile
        from v9.delta import review_ws as RW
        from v9.delta.contracts import DeltaRefusal
        with self.assertRaises(DeltaRefusal) as cm:
            RW.DraftStore(pathlib.Path(tempfile.mkdtemp()) / "review").act(tempfile.mkdtemp(), item_id="no-colon", action="SAVE_DRAFT", reading=0, actor_label="t")
        self.assertEqual(cm.exception.code, "REVIEW_ACTION")

    def test_english_package_reason_has_a_next_action(self):
        from v9.delta import desk as K
        self.assertTrue(K.reason_text("PACKAGE_INVALID: not a readable package (truncated or not a zip)", "en").endswith(K.next_action("PACKAGE_INVALID", "en")))


if __name__ == "__main__":
    unittest.main()
