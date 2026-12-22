"""R03-52 xj (worker-authored; developer evidence by Claude, not independent). XJ-PRG-01 (lead order after xp's XP-GETFORM-PRG-01).

On bc0b96a6 the read-only forms of the question/scenario/funding views put what the user TYPED into the address (method="get"):
/question/inverse (bounds), /project/funding/{debt,search,dilution,stress,inverse} (terms, values, prices, stress values), the thesis
page's link-form into the plan editor (the plan's values as hidden fields), the legacy brief-server /scenario (fractions, price; its export
link and language link repeated them) and /review/proposal/check (proposed value and quotation; the reject form re-sent them).
Expected (by hand): each form posts to /form/view and is answered by 303 to the same page with only an opaque id and the language
(?fs=..&lang=..); the typed canary appears in no address, link, form action or language switch; the answer page reads exactly as the old
GET address answers (same data-* result attributes); reload, the other language and (for /scenario) the export work by the id alone;
nothing is saved by any of these forms; the proposal check page still offers no form that posts to a saving route, and /form/view refuses
saving pages with 400. FICTIONAL practice data only."""
import copy
import html as _h
import http.client
import json
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.parse

import html.parser

sys.path.insert(0, str(pathlib.Path(__file__).parent))


class _Forms(html.parser.HTMLParser):
    """The same form reading as tests/test_v10_r0352_xp_get_forms.py (copied so this test also runs on bc0b96a6 for its fail-before)."""
    def __init__(self):
        super().__init__(); self.forms = []; self.cur = None; self.sel = None; self.attrs_all = []

    def handle_starttag(self, tag, a):
        a = dict(a); self.attrs_all.append((tag, a))
        if tag == "form":
            self.cur = {"method": (a.get("method") or "get").lower(), "action": a.get("action") or "", "fields": []}; self.forms.append(self.cur)
        elif self.cur is not None and tag == "input" and a.get("name"):
            self.cur["fields"].append((a["name"], a.get("type") or "text", a.get("value") or ""))
        elif self.cur is not None and tag == "textarea" and a.get("name"):
            self.cur["fields"].append((a["name"], "textarea", ""))
        elif self.cur is not None and tag == "select" and a.get("name"):
            self.sel = a["name"]; self.cur["fields"].append((a["name"], "select", None))
        elif tag == "option" and self.sel and self.cur is not None:
            n, t, v = self.cur["fields"][-1]
            if v is None or "selected" in a:
                self.cur["fields"][-1] = (n, t, a.get("value") or "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.cur = None
        if tag == "select":
            self.sel = None


def _parse(h):
    p = _Forms(); p.feed(h); return p

from v9.delta import desk as K, practice as PR, thesis as T, thesis_view as TV   # noqa: E402
from v9.delta.web import DeltaServer                                             # noqa: E402

CANARY = "7731.25"                                                 # a number, so the typed field is also a valid input on numeric fields
ADDR = re.compile(r"^/[a-z/]+\?fs=[A-Za-z0-9_-]{16,}&lang=(en|fr)$")


def tree(p):
    return {str(f.relative_to(p)): f.stat().st_size for f in sorted(pathlib.Path(p).rglob("*")) if f.is_file()}


class _Srv:
    def req(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        h = {"Host": f"127.0.0.1:{self.port}"} | ({"Content-Type": "application/x-www-form-urlencoded", "Origin": f"http://127.0.0.1:{self.port}"} if body is not None else {})
        c.request(method, path, body=body, headers=h); r = c.getresponse(); return r.status, dict(r.getheaders()), r.read().decode("utf-8", "replace")

    def form_of(self, h, to, must=None):
        for f in _parse(h).forms:
            names = [n for n, _, _ in f["fields"]]
            tgt = dict((n, v) for n, _, v in f["fields"]).get("to") if f["action"].startswith("/form/view") else f["action"].split("?")[0]
            if tgt == to and (must is None or must in names):
                return f
        return None

    def submit(self, page, to, must, typed=(), extra=None):
        st, _, h = self.req("GET", page); self.assertEqual(st, 200, page)
        f = self.form_of(h, to, must); self.assertIsNotNone(f, f"{page}: no form for {to} with {must}")
        self.assertEqual(f["method"], "post", f"{page}: the form for {to} is GET: typed values go into the address")
        self.assertTrue(f["action"].startswith("/form/view"), f["action"])
        pairs = [(n, CANARY if n in typed else v) for n, t, v in f["fields"] if t not in ("submit",)] + list((extra or {}).items())
        st, hd, _ = self.req("POST", f["action"], urllib.parse.urlencode(pairs)); self.assertEqual(st, 303, page)
        loc = hd["Location"]; self.assertRegex(loc, ADDR); self.assertNotIn(CANARY, loc); self.assertTrue(loc.startswith(to + "?"), loc)
        st, _, h2 = self.req("GET", loc); self.assertEqual(st, 200, loc)
        for tag, a in _parse(h2).attrs_all:
            for k in ("href", "action", "src", "formaction"):
                self.assertNotIn(urllib.parse.quote(CANARY), a.get(k) or ""); self.assertNotIn(CANARY, a.get(k) or "", (tag, k))
        sw = re.findall(r'<a[^>]*href="([^"]*)"[^>]*hreflang|data-lang-switch="POST">(.*?)</form>', h2, re.S)
        self.assertNotIn(CANARY, json.dumps(sw))
        return loc, h2, pairs


class Funding(_Srv, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); w = pathlib.Path(cls.tmp.name) / "p"; o = PR.init(w); cls.seeds = PR.seed_funding(w); cls.root = pathlib.Path(o["root"])
        cls.desk = K.Desk(o["desk"]); st = TV.store_for(cls.desk); rec = st.get("ZZNR-T1"); s = copy.deepcopy(rec["spec"]); s["schema"] = T.SPEC_SCHEMA_FULL; s.pop("spec_digest")
        s["threshold"] = "100000"; cls.q = st.save(s, thesis_id="Q-ZZNR-1")
        cls.srv = DeltaServer(str(cls.root / "research/ledger"), str(cls.root / "out"), port=0, desk_dir=str(cls.root / "desk"))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start(); cls.port = cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def test_funding_forms_by_id_and_same_answer_as_the_old_address(self):
        F = self.seeds["F"]; pid = F["project"]
        for sub, plan, must, typed in (("debt", F["plans"]["K02:staged"], "ref", ("ref",)), ("search", F["plans"]["K02:staged"], "sv_1_vals", ("sv_1_name",)),
                                       ("dilution", F["plans"]["K02:staged"], "prices", ("prices",)), ("stress", F["plans"]["K02:staged"], "sh_1_vals", ("sh_1_shares",)),
                                       ("inverse", F["plans"]["K05"], "lo", ("cap",))):
            with self.subTest(sub=sub):
                before = tree(self.root / "desk")
                loc, h2, pairs = self.submit(f"/project/funding/{sub}?pid={pid}&plan={plan}&lang=en", f"/project/funding/{sub}", must, typed)
                old = "/project/funding/" + sub + "?" + urllib.parse.urlencode([(k, v) for k, v in pairs if k not in ("csrf", "to")] + [("lang", "en")])
                st, _, h_old = self.req("GET", old); self.assertEqual(st, 200)                                  # the old GET address still answers
                attrs = lambda h: sorted(re.findall(r'data-(?:result|outcome|state|first|unpaid|short|answer|status)[a-z-]*="[^"]*"', h))
                self.assertEqual(attrs(h2), attrs(h_old), sub)                                                    # the same answer
                self.assertEqual(self.req("GET", loc)[0], 200)                                                    # reload by id
                st, _, hf = self.req("GET", loc.replace("lang=en", "lang=fr")); self.assertEqual(st, 200); self.assertIn('lang="fr"', hf)
                self.assertEqual(tree(self.root / "desk"), before)                                                # nothing saved

    def test_question_inverse_by_id(self):
        v = next(x for x in __import__("v9.delta.qinverse", fromlist=["variables"]).variables(self.q["spec"], TV.store_for(self.desk).case(self.q["spec"]["case"]["digest"])) if x["path"] == "opening_usable_cash")
        loc, h2, _ = self.submit(f"/question/inverse?tid=Q-ZZNR-1&v={self.q['version']}&lang=en", "/question/inverse", "lo", ("lo",), extra={"go": "1"})
        st, _, h = self.req("GET", f"/question/inverse?tid=Q-ZZNR-1&v={self.q['version']}&p={v['path']}&lo=0&hi=900000&cap=200&go=1&lang=en")
        f = self.form_of(h, "/question/inverse", "lo"); pairs = [(n, val) for n, t, val in f["fields"]]
        pairs = [(n, {"p": v["path"], "lo": "0", "hi": "900000", "cap": "200"}.get(n, val)) for n, val in pairs] + [("go", "1")]
        st, hd, _ = self.req("POST", f["action"], urllib.parse.urlencode(pairs)); self.assertEqual(st, 303); self.assertNotIn("900000", hd["Location"])
        st, _, h3 = self.req("GET", hd["Location"]); self.assertEqual(st, 200)
        self.assertEqual(re.findall(r'data-qinverse="[A-Z_]+"', h3), re.findall(r'data-qinverse="[A-Z_]+"', h))   # the same answer as the old address

    def test_proposal_check_offers_no_saving_form_and_reject_writes_nothing(self):
        before = tree(self.root / "desk")
        for lang in ("en", "fr"):
            st, _, h = self.req("GET", f"/review/proposal/check?lang={lang}&example=unsupported_value"); self.assertEqual(st, 200)
            for f in _parse(h).forms:
                if f["method"] == "post":
                    to = dict((n, v) for n, _, v in f["fields"]).get("to")
                    self.assertTrue(f["action"].startswith(("/form/view", "/lang/switch")), f["action"]); self.assertIn(to, ("/review/proposal/check", None))
            rj = self.form_of(h, "/review/proposal/check", "decision") or next(f for f in _parse(h).forms if any(n == "go" for n, _, _ in f["fields"]) and len(f["fields"]) > 4)
            pairs = [(n, v) for n, t, v in rj["fields"]] + [("decision", "reject")]
            st, hd, _ = self.req("POST", rj["action"], urllib.parse.urlencode(pairs)); self.assertEqual(st, 303); self.assertRegex(hd["Location"], ADDR)
            st, _, h2 = self.req("GET", hd["Location"]); self.assertIn('data-rejected="1" data-writes="0"', h2)
            csrf = dict((n, v) for n, _, v in rj["fields"])["csrf"]
            st, _, _ = self.req("POST", "/form/view?lang=en", urllib.parse.urlencode({"csrf": csrf, "to": "/question/inverse/save", "x": "1"})); self.assertEqual(st, 400)
        self.assertEqual(tree(self.root / "desk"), before)

    def test_proposal_check_typed_quote_by_id(self):
        loc, h2, _ = self.submit("/review/proposal/check?lang=fr&example=right", "/review/proposal/check", "quote", ("quote", "value"))
        self.assertIn(_h.escape(CANARY), h2)                                                                     # the typed values are on the page, not in its address


class LegacyScenario(_Srv, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta import fixtures
        from test_v9_delta_brief import doc
        from test_v9_delta_scenario import INPUTS
        cls.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(cls.tmp.name); (root / "out").mkdir(); (root / "brief").mkdir()
        fixtures.run(str(root / "ws"), str(root / "out"))
        (root / "brief" / "X_brief.json").write_text(json.dumps(doc())); (root / "brief" / "X_scenario_inputs.json").write_text(json.dumps(INPUTS))
        cls.srv = DeltaServer(root / "ws", root / "out", "127.0.0.1", 0, brief_dir=root / "brief"); cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def test_scenario_by_id_export_and_language_by_id(self):
        st, _, h = self.req("GET", "/scenario?lang=en"); f = self.form_of(h, "/scenario", "price")
        self.assertIsNotNone(f); self.assertEqual(f["method"], "post")
        pairs = [(n, {"notes2032_put": "1", "price": CANARY}.get(n, v)) for n, t, v in f["fields"] if t != "checkbox"]   # an unticked box is not sent
        st, hd, _ = self.req("POST", f["action"], urllib.parse.urlencode(pairs)); self.assertEqual(st, 303)
        loc = hd["Location"]; self.assertRegex(loc, ADDR); self.assertNotIn(CANARY, loc)
        st, _, h2 = self.req("GET", loc); self.assertEqual(st, 200); self.assertNotIn(CANARY, " ".join(re.findall(r'href="([^"]*)"', h2)))
        st, _, h_old = self.req("GET", "/scenario?lang=en&notes2032_put=1&price=" + CANARY)
        cut = lambda h: re.sub(r"(?s)<form.*?</form>|<a [^>]*>", "", h)
        self.assertEqual(cut(h2), cut(h_old))                                                                    # the same answer as the old address
        exp = re.search(r'href="(/scenario/export\?[^"]+)"', h2).group(1); self.assertIn("fs=", exp)
        st, hd, _ = self.req("GET", _h.unescape(exp)); self.assertEqual(st, 200)
        sw = re.search(r'<a href="(\?[^"]*)">', h2).group(1); self.assertIn("fs=", sw); self.assertNotIn(CANARY, sw)


class SourceOnly(unittest.TestCase):
    def test_thesis_link_form_posts_by_id(self):
        from v9.delta import thesis_view as _tv                                     # R03-52 xv: the imported product's source, not <tests>/..
        src = pathlib.Path(_tv.__file__).read_text(encoding="utf-8")
        self.assertNotIn('<form method="get" action="/project/funding" data-dated-plan-link', src)
        self.assertIn('K.prg_open("/project/funding", lang, data="data-dated-plan-link")', src)


if __name__ == "__main__":
    unittest.main()
