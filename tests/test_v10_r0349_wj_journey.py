"""R03-49 wj (order s6): defects found by the connected customer journey C49 (journey_r0349.py, Playwright over a served workspace).
Every test runs a real server on a FICTIONAL practice workspace (practice-init) and reads the served pages, EN and FR. Worker check (Claude),
not independent. Expected wording is written here by hand (not copied from product output).

  (R0349-WJ-CITEFIELDS-01, /project/cite field names and states, is ROUTED to the lead, who fixes it on the integration branch)
  R0349-WJ-CTXSTATE-01    the plan page's "Source contexts of plan items" showed the stored state PARTLY_CHECKED instead of words
  R0349-WJ-404-01         an unknown funding plan, or a plan version that does not exist, answered 409 (conflict) instead of 404
  R0349-WJ-ETFEMPTY-01    /project/etf of a project without holdings said only "None." (no way forward)
  R0349-WJ-RULESKEEP-01   a refused reading-rule preview (impossible date) re-showed the form with the saved values, losing what was typed
  R0349-WJ-NUMHINT-01     the English editor (English number rule) told the customer to write 1 234,5 after a bad amount
  R0349-WJ-ALLOCFR-01     the saved-allocation limit line stayed English on the French plan page and showed the code ASSUMPTION in English
  R0349-WJ-PROTCODE-01    AI Protection ("What happens when a source changes?") named the stored code DOCUMENT_CHANGED as the example label
  R0349-WJ-RECVFR-01      the received-package page showed MATCHED, SOURCE_CONTEXT_NOT_CHECKED:<id> and an English reason on the French page
All figures FICTIONAL."""
import html as _html
import io
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import citectx as CX, desk as K, fplan as FP, funding_view as FV, practice as PR, rproject as P

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0343_xd_alloc import plan as mandatory  # noqa: E402

SHA_S0 = "be8b02a22a1efe9700b5ae1f20a474121b54e2797c656cd4143a2c1619589989"


def visible(h: str) -> str:
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h)
    h = re.sub(r"(?is)<details\b.*?</details>", " ", h)
    h = re.sub(r"(?is)<(code|pre)\b.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"(?s)<[^>]+>", " ", h))).replace(" ", " ")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Served(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import argparse, contextlib, json
        from v9.delta import cli
        cls.tmp = tempfile.TemporaryDirectory(); buf = io.StringIO()                       # the same workspace as `practice-init --question-journey --action-sources --financing --funding`
        with contextlib.redirect_stdout(buf):
            cli.cmd_practice_init(argparse.Namespace(dir=str(pathlib.Path(cls.tmp.name) / "p"), question_journey=True, action_sources=True, financing=True, funding=True, legacy_workbook=False))
        o = json.loads(buf.getvalue()); cls.o = o; cls.d = K.Desk(o["desk"])
        from v9.delta.web import DeltaServer
        cls.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def get(self, path, **q):
        try:
            with urllib.request.urlopen(self.base + path + ("?" + urllib.parse.urlencode(q, doseq=True) if q else ""), timeout=120) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def post(self, path, form, lang):
        req = urllib.request.Request(self.base + path + "?lang=" + lang, data=urllib.parse.urlencode(dict(form, csrf=self.srv.csrf), doseq=True).encode())
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=120) as r:
                return r.status, r.read().decode(), r.headers.get("Location")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), e.headers.get("Location")

    def project(self, name="C49 test (fictional)"):
        return P.create(self.d, name=name, question="Can it pay? (fictional)")["id"]


class ContextState(Served):
    def test_plan_source_context_state_in_words(self):                                    # R0349-WJ-CTXSTATE-01
        pid = self.project()
        prop = CX.propose_at(self.d, "ZZFX-T1", 1, "fact:ZZFX:payment-due (fictional)", SHA_S0, 0, 1, 1)
        cc = CX.save(self.d, CX.draft(prop, {"currency": "USD", "period": {"type": "POINT", "end": "2027-01-03"}}, use_source_mapping=False), project=pid)
        self.assertEqual(CX.check(self.d, cc)["state"], "PARTLY_CHECKED")                # only currency and date stated: partly checked
        f = FV.plan_to_form(FP.fixture("K05"), "en")
        f.update({"fp_exact": "1", "fp_horizon": "2027-01-31", "fp_pl_1_amount": "40", "fp_ob_1_id": "DUE", "fp_ob_1_date": "2027-01-03", "fp_ob_1_amount": "30", "fp_ob_1_ctx": f'{cc["id"]}@1'})
        q = {k: [v] for k, v in f.items()}
        plan = FV.bind_contexts(self.d, FV.plan_from_form(q, "en")); tok = FP.preview(plan, context_states=FV._ctx(self.d, plan))["token"]
        rec = FP.save(self.d, FV.bind_contexts(self.d, FV.plan_from_form(q, "en")), tok, project=pid, name=plan["label"])
        for lang, word in (("en", "only partly checked"), ("fr", "vérifié en partie seulement")):
            st, h = self.get("/project/funding", pid=pid, plan=rec["id"], lang=lang); self.assertEqual(st, 200)
            sec = h[h.index('data-contexts="1"'):]; sec = sec[:sec.index("</section>")]
            self.assertIn('data-ctx-state="PARTLY_CHECKED"', sec)
            self.assertNotIn("PARTLY_CHECKED", visible(sec), lang); self.assertIn(word, visible(sec), lang)


class NotFound(Served):
    def test_unknown_plan_or_version_is_404(self):                                         # R0349-WJ-404-01
        F = self.o.get("funding_projects") or {}
        pid, plan = F["F"]["project"], F["F"]["plans"]["K02:staged"]
        for lang in ("en", "fr"):
            st, _ = self.get("/project/funding", pid=pid, plan=plan, rev="1", lang=lang); self.assertEqual(st, 200)
            st, h = self.get("/project/funding", pid=pid, plan=plan, rev="99", lang=lang); self.assertEqual(st, 404, lang)
            self.assertNotIn(f'data-plan="{plan}" data-rev="1"', h)                          # never the latest in its place
            st, _ = self.get("/project/funding", pid=pid, plan="FP-99999", lang=lang); self.assertEqual(st, 404, lang)
            st, _ = self.get("/project/funding.json", pid=pid, plan=plan, rev="99", lang=lang); self.assertIn(st, (404,), lang)
        other = F["F15"]["other_project"]                                                     # a plan of another project stays a refusal (unchanged: 409)
        st, _ = self.get("/project/funding", pid=other, plan=F["F15"]["P1"], rev="1", lang="en"); self.assertIn(st, (400, 404, 409))


class EtfEmpty(Served):
    def test_empty_state_says_what_to_do(self):                                            # R0349-WJ-ETFEMPTY-01
        pid = self.project()
        for lang, words in (("en", ("No dated holdings snapshot in this project yet", "Read a holdings statement")),
                            ("fr", ("Aucun relevé d’avoirs daté dans ce projet pour l’instant", "Lire un relevé d’avoirs"))):
            st, h = self.get("/project/etf", pid=pid, lang=lang); self.assertEqual(st, 200)
            v = visible(h)
            for w in words:
                self.assertIn(w, v, lang)
            self.assertIn(f'href="/project/holdings?pid={pid}&amp;lang={lang}"', h)


class RulesKeep(Served):
    def test_refused_rule_preview_keeps_what_was_typed(self):                              # R0349-WJ-RULESKEEP-01
        pid = self.project(); p = mandatory("110"); rec = FP.save(self.d, p, FP.preview(p)["token"], project=pid)
        for lang in ("en", "fr"):
            form = {"pid": pid, "plan": rec["id"], "rev": "1", "al_policy": "WIDEST_FIRST", "al_purpose": "project_capex", "al_from": "2027-02-30", "al_to": "2027-12-31",
                    "al_basis": "ASSUMPTION", "al_ref": "note typed «C49»", "sd_rule": "PER_SCENARIO"}
            st, h, _ = self.post("/project/funding/rules/preview", form, lang); self.assertEqual(st, 409, lang)
            m = re.search(r'<section class="noprint" data-rules-form="1">(.*?)</section>', h, re.S); self.assertIsNotNone(m, lang); f_ = m.group(1)
            self.assertIn('value="2027-02-30"', f_); self.assertIn('value="2027-12-31"', f_); self.assertIn(_html.escape("note typed «C49»", quote=True), f_)
            self.assertRegex(f_, r'<option value="WIDEST_FIRST" selected'); self.assertRegex(f_, r'<option value="project_capex" selected'); self.assertRegex(f_, r'<option value="PER_SCENARIO" selected')
            self.assertEqual([r_["revision"] for r_ in __import__("v9.delta.research", fromlist=["x"]).ResearchStore(self.d.root).history(rec["id"])], [1])   # nothing saved


class NumberHint(Served):
    def test_english_rule_hint_is_english(self):                                           # R0349-WJ-NUMHINT-01
        pid = self.project(); f = FV.plan_to_form(FP.fixture("K05"), "en"); f.update({"pid": pid, "fpm": "preview", "fp_numlang": "en", "fp_ob_1_amount": "abc"})
        st, h, _ = self.post("/project/funding/preview", f, "en"); self.assertEqual(st, 200)
        flash = visible(re.search(r'<p class="flash" role="alert">(.*?)</p>', h, re.S).group(1))
        self.assertIn("abc", flash); self.assertNotIn("Write the number with a comma for decimals", flash)          # the French rule alone was prescribed
        self.assertIn("1,234.5 under the English rule", flash)
        f.update({"fp_numlang": "fr", "fp_ob_1_amount": "abc"})
        st, h, _ = self.post("/project/funding/preview", f, "fr"); self.assertEqual(st, 200)
        flash = visible(re.search(r'<p class="flash" role="alert">(.*?)</p>', h, re.S).group(1))
        self.assertIn("1 234,5", flash)


class AllocationLimitFr(Served):
    def test_saved_rule_limit_in_words(self):                                              # R0349-WJ-ALLOCFR-01
        pid = self.project(); p = mandatory("110"); p["semantics"] = "yuclaw.fplan-semantics/4.1"
        p["allocation"] = {"schema": "yuclaw.fplan-allocation/1", "basis": "ASSUMPTION", "rules": [{"policy": "NARROWEST_FIRST", "purpose": ["project_capex"]}]}
        rec = FP.save(self.d, p, FP.preview(p)["token"], project=pid)
        st, h = self.get("/project/funding", pid=pid, plan=rec["id"], lang="fr"); self.assertEqual(st, 200); v = visible(h)
        self.assertNotIn("which eligible cash pays first is the saved allocation rule", v); self.assertNotIn("the result holds only if", v)
        self.assertIn("la trésorerie admissible utilisée en premier suit la règle d’affectation enregistrée (votre hypothèse)", v)
        self.assertIn("le résultat ne vaut que si la trésorerie est affectée ainsi", v)
        st, h = self.get("/project/funding", pid=pid, plan=rec["id"], lang="en"); v = visible(h)
        self.assertNotIn("(ASSUMPTION)", v); self.assertIn("which eligible cash pays first is the saved allocation rule (your assumption)", v)


class ReceivedFr(Served):
    def test_received_package_reasons_in_words(self):                                      # R0349-WJ-RECVFR-01
        F = self.o.get("funding_projects") or {}; pid = F["F15"]["project"]
        with urllib.request.urlopen(self.base + f"/project/package?pid={pid}&download=1&lang=en", timeout=120) as r:
            zb = r.read()
        inbox = pathlib.Path(self.o["desk"]) / "packages" / "inbox"; inbox.mkdir(parents=True, exist_ok=True); (inbox / "p.zip").write_bytes(zb)
        st, h = self.get("/project/received", f="p.zip", lang="fr"); self.assertEqual(st, 200); v = visible(h)
        self.assertIn("MATCHED", h)                                                           # still in the technical details
        self.assertNotIn(" MATCHED ", v); self.assertNotIn("the exact document was not supplied", v)
        self.assertIn("le document exact n’a pas été fourni", v)
        self.assertNotRegex(v, r"\b[A-Z]+(?:_[A-Z]+)+:[A-Z]")                                 # no CODE:ITEM claim reason in what the customer reads
        st, h = self.get("/project/received", f="p.zip", lang="en"); v = visible(h)
        self.assertNotIn(" MATCHED ", v); self.assertIn("the exact document was not supplied", v)



class ProtectionWords(Served):
    def test_source_change_answer_in_words(self):                                         # R0349-WJ-PROTCODE-01
        for lang, w in (("en", "for example, marked “the document changed”"), ("fr", "par exemple, signalé «\u00a0le document a changé\u00a0»")):
            st, h = self.get("/protection", lang=lang); self.assertEqual(st, 200)
            v = visible(h).replace("\u00a0", " ")
            self.assertNotIn("DOCUMENT_CHANGED", v, lang); self.assertIn(w.replace("\u00a0", " "), v, lang)
            self.assertIn(w, _html.unescape(h), lang)                                   # French: no-break spaces inside the guillemets

if __name__ == "__main__":
    unittest.main()
