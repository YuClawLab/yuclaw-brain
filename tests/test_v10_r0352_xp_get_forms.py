"""R03-52 xp (XP-GETFORM-PRG-01; lead order item 5, ENG-R0352-09 follow-up): read-only forms whose fields carry what the user TYPED
must not put those values in an address. 69 method="get" forms were classified one by one (tests/data/r0352_xp_get_forms.json):
SENSITIVE_TYPED forms outside the question/scenario/funding views now post to /form/view and are answered by POST-redirect-GET (only an
opaque id and the language in the address); NAVIGATION forms (selections of existing ids, filters, dates of a view) stay GET; sensitive
forms in xj's views are listed for xj and not edited here.

1. Guard over the source: every method="get" form left is in the classification file and is not a SENSITIVE_TYPED form owned by xp
   (a new sensitive GET form fails this test).
2. Real HTTP on a FICTIONAL practice workspace: the served page's own form is filled with a canary in every typed field and submitted
   exactly as a browser would; the canary never appears in any address (request line, Location), link, form action, image source or the
   language-switch link; the answer page is reopened by its id (GET, reload) and in the other language; an unknown or foreign id
   answers 410 and saves nothing; the old GET address still answers (compatibility).
Expected values written by hand."""
import html.parser
import http.client
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLASS = json.loads((ROOT / "tests" / "data" / "r0352_xp_get_forms.json").read_text(encoding="utf-8"))
CANARY = "ZZCANARY7731"


def _route(lines, i):
    l = lines[i]
    m = re.search(r'action="([^"{]+)"', l) or re.search(r'fm\("([^"]+)"', l) or re.search(r'href\("([^"]+)"', l)
    if m:
        return m.group(1)
    m = re.search(r'action="\{e\((\w+)\)', l)
    if m:
        return "{" + m.group(1) + "}"
    for j in range(i, max(0, i - 14), -1):
        m = re.search(r'fm\("([^"]+)"', lines[j])
        if m:
            return m.group(1)
    return None


class SourceGuard(unittest.TestCase):
    def test_no_sensitive_get_form_left_in_xp_scope(self):
        # R03-52 xj (XJ-PRG-01): now for EVERY owner (xj's listed forms are converted) and per (module, route) with several rows: a GET form
        # left on a key is accepted only when that key has a NAVIGATION row kept GET (e.g. the plan choice on /project/funding/inverse).
        known = {}
        for c in CLASS["forms"]:
            known.setdefault((c["module"], c["route"]), []).append(c)
        bad, unknown = [], []
        import v9.delta as _vd                                                       # R03-52 xv: scan the IMPORTED product (the installed
        srcs = sorted(pathlib.Path(_vd.__file__).resolve().parent.glob("*.py"))        # copy in the installed suite); <tests>/../v9 was an
        self.assertGreater(len(srcs), 50, "no product sources found to scan")          # empty glob there, so the check passed vacuously
        for f in srcs:
            lines = f.read_text(encoding="utf-8").splitlines()
            for i, l in enumerate(lines):
                if 'method="get"' not in l:
                    continue
                key = (f.name, _route(lines, i)); cs = known.get(key)
                if cs is None:
                    unknown.append(f"{f.name}:{i + 1} {key[1]}")
                elif not any(c["class"] == "NAVIGATION" and c["disposition"] == "GET" for c in cs):
                    bad.append(f"{f.name}:{i + 1} {key[1]}")
        self.assertEqual(unknown, [], "a new GET form must be classified in tests/data/r0352_xp_get_forms.json (sensitive ones must not be GET)")
        self.assertEqual(bad, [], "typed values would enter the address")

    def test_classification_is_complete_and_consistent(self):
        self.assertEqual(CLASS["schema"], "yuclaw.r0352-xp-get-forms/1")
        for c in CLASS["forms"]:
            self.assertIn(c["class"], ("SENSITIVE_TYPED", "NAVIGATION"))
            self.assertIn(c["owner"], ("xp", "xj"))
            if c["class"] == "SENSITIVE_TYPED":                                              # R03-52 xj: every owner; none left sensitive-GET
                self.assertEqual(c["disposition"], "POST_PRG", c)
            if c["disposition"] == "OPEN_CONFLICT":
                self.assertIn("NOT converted", c["why"])                                     # an open row always says why
        self.assertEqual([c["route"] for c in CLASS["forms"] if c["disposition"] in ("OPEN_CONFLICT", "LIST_FOR_XJ")], [])   # R03-52 xj: the proposal check converted (lead decision)
        from v9.delta import formstate as FS
        prg = {c["route"] for c in CLASS["forms"] if c["disposition"] == "POST_PRG"}
        self.assertEqual(prg, set(FS.TARGETS))


class _Forms(html.parser.HTMLParser):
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
            if v is None:
                self.cur["fields"][-1] = (n, t, a.get("value") or "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.cur = None
        if tag == "select":
            self.sel = None


def _parse(h):
    p = _Forms(); p.feed(h); return p


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); ws = pathlib.Path(cls.tmp.name) / "practice é"
        r = subprocess.run([sys.executable, "-B", "-m", "v9.delta", "practice-init", str(ws)], capture_output=True, text=True, timeout=300, cwd=str(ROOT))
        assert r.returncode == 0, r.stderr[-800:]
        cls.p = subprocess.Popen([sys.executable, "-B", "-m", "v9.delta", "start", str(ws), "--port", "0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(ROOT))
        line = cls.p.stdout.readline(); cls.port = int(line.split("127.0.0.1:")[1].split("/")[0])
        threading.Thread(target=cls.p.stdout.read, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.p.terminate(); cls.p.wait(timeout=30); cls.tmp.cleanup()

    def req(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        hd = {"Content-Type": "application/x-www-form-urlencoded"} if body is not None else {}
        c.request(method, path, body=body, headers=hd); r = c.getresponse(); data = r.read().decode("utf-8", "replace")
        return r.status, dict(r.getheaders()), data

    def submit(self, page, must_have, fill=None):
        st, _, h = self.req("GET", page); self.assertEqual(st, 200, page)
        form = next((f for f in _parse(h).forms if any(n == must_have for n, _, _ in f["fields"])), None)
        self.assertIsNotNone(form, f"{page}: no form with {must_have}")
        pairs = []; ids = {"sha": "0" * 64, "pid": "", "company": "", "tid": ""}        # identifiers are not typed values
        for n, t, v in form["fields"]:
            if n in ids and t not in ("hidden", "select"):
                pairs.append((n, ids[n])); continue
            if t in ("hidden", "select", "submit", "radio", "checkbox", "date"):
                pairs.append((n, v))
            else:
                pairs.append((n, (fill or {}).get(n, CANARY)))
        body = urllib.parse.urlencode(pairs)
        if form["method"] == "get":
            path = form["action"] + ("&" if "?" in form["action"] else "?") + body
            return {"method": "get", "address": path, "status": None, "location": None, "page": self.req("GET", path)[2]}
        st, hd, _ = self.req("POST", form["action"], body)
        loc = hd.get("Location")
        page = self.req("GET", loc)[2] if loc else ""
        return {"method": "post", "address": form["action"], "status": st, "location": loc, "page": page}

    def assert_no_canary_in_addresses(self, r):
        self.assertEqual(r["method"], "post", "the form is still GET: what was typed goes into the address")
        self.assertEqual(r["status"], 303)
        self.assertNotIn(CANARY, r["address"]); self.assertNotIn(CANARY, r["location"] or "")
        self.assertRegex(r["location"], r"^/[a-z/]+\?fs=[A-Za-z0-9_-]{16,}&lang=(en|fr)$")
        p = _parse(r["page"])
        for tag, a in p.attrs_all:
            for k in ("href", "action", "src", "formaction"):
                self.assertNotIn(CANARY, a.get(k) or "", (tag, k))
        return r["location"]

    def test_desk_search(self):
        loc = self.assert_no_canary_in_addresses(self.submit("/desk?lang=en", "q"))
        st, _, h = self.req("GET", loc); self.assertEqual(st, 200)                     # reload by id
        st, _, h = self.req("GET", loc.replace("lang=en", "lang=fr")); self.assertEqual(st, 200)

    def test_notebook_weights_and_question(self):
        loc = self.assert_no_canary_in_addresses(self.submit("/notebook?lang=en", "total", fill={"w1": "60.25", "w2": "39.75", "w3": "", "total": "100", "cut": ""}))
        self.assertNotIn("60.25", loc); self.assertNotIn("39.75", loc)

    def test_review_board_notes(self):
        self.assert_no_canary_in_addresses(self.submit("/review/board?lang=fr", "c1n"))

    def test_unknown_or_foreign_id_is_gone_and_target_list_is_closed(self):
        st, _, h = self.req("GET", "/desk?fs=AAAAAAAAAAAAAAAAAAAAAAAA&lang=en"); self.assertEqual(st, 410); self.assertIn('data-form-state="GONE"', h)
        st, _, h = self.req("GET", "/desk?lang=en"); csrf = re.search(r'name="csrf" value="([^"]+)"', h)
        self.assertIsNotNone(csrf, "no form token on the desk page")
        st, hd, _ = self.req("POST", "/form/view?lang=en", urllib.parse.urlencode({"csrf": csrf.group(1), "to": "/desk", "q": "x"}))
        self.assertEqual(st, 303); loc = hd["Location"]
        st, _, _ = self.req("GET", loc.replace("/desk", "/notebook")); self.assertEqual(st, 410)              # bound to its page
        st, _, _ = self.req("POST", "/form/view?lang=en", urllib.parse.urlencode({"csrf": csrf.group(1), "to": "/question/save", "q": "x"}))
        self.assertEqual(st, 400)                                                                             # only read-only pages
        st, _, _ = self.req("POST", "/form/view?lang=en", urllib.parse.urlencode({"csrf": "wrong", "to": "/desk", "q": "x"}))
        self.assertEqual(st, 403)

    def test_old_get_address_still_answers(self):
        st, _, _ = self.req("GET", "/desk?lang=en&q=" + CANARY); self.assertEqual(st, 200)


if __name__ == "__main__":
    unittest.main()
