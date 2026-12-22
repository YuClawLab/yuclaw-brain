"""R03-42 worker we (order §06, A07.01–A07.03): from a failed condition to the missing evidence and the threshold that could change it,
and from a proposed source to the questions it would change, without reconstructing ids. All data is FICTIONAL (practice desks).

R0342-WE-PRIO-THRESHOLD: the evidence-priority page placed a question as "can change the result" but linked only to the generic
search page; the value at which it changes the answer had to be found by re-entering the input and a range by hand.
R0342-WE-BIND-NAV: a binding preview and its confirmation named affected questions as bare ids (no link).
R0342-WE-BIND-CHRONO: the preview said "a later document opens a new information set" for every document, whether it was available
before or after the case cutoff; it now says which one this arrival is (the importer's own comparison)."""
import html as _html
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0333_full_exact import mkspec  # noqa: E402
from test_v10_r0336_units import case as mkcase  # noqa: E402
from v9.delta import bindings as B, desk as K, practice as PR, priority as P, thesis as T, thesis_view as TV, workspace as w  # noqa: E402
from v9.delta.store import DeltaStore  # noqa: E402

U = lambda b: _html.unescape(b.decode())  # noqa: E731
setc = lambda path, v: [{"op": "set", "paths": [path], "value": v}]  # noqa: E731
UNKNOWNS = [{"id": "U1-op", "question": "What operating cash does the 2027 plan disclose?", "affects": "operating cash 2027", "source_to_seek": "2027 operating plan (fictional)", "resolves_when": "the plan figure is located",
             "candidates": [{"label": "55", "changes": setc("operating_cash.2027", "55")}, {"label": "70", "changes": setc("operating_cash.2027", "70")}]},
            {"id": "U2-int", "question": "Is the interest charge 0 or 2?", "affects": "interest 2027", "source_to_seek": "loan agreement (fictional)", "resolves_when": "rate clause located",
             "candidates": [{"label": "0", "changes": setc("interest_override.2027", "0")}, {"label": "2", "changes": setc("interest_override.2027", "2")}]},
            {"id": "U3-none", "question": "Is there an undisclosed guarantee?", "affects": "obligations", "source_to_seek": "notes (fictional)", "resolves_when": "located", "candidates": []},
            {"id": "U4-late", "question": "Does the Q1 2027 report restate opening cash?", "affects": "opening cash", "source_to_seek": "Q1 2027 report (fictional)", "resolves_when": "published",
             "candidates": [{"label": "10", "changes": setc("opening_usable_cash", "10")}, {"label": "25", "changes": setc("opening_usable_cash", "25"), "available_at": "2027-03-01T12:00:00Z"}]}]
PROP = {"entity": "ZZFX", "source_url": "https://fictional.invalid/zzfx/obligations.htm", "document_class": "FICTIONAL", "metric": "payment due", "unit": "USD", "scale": "1", "currency": "USD",
        "observation": "2027-01-03", "measure": "POINT_IN_TIME", "available_at": "2026-12-01T12:00:00Z", "target_thesis": "ZZFX-T1", "target_path": "obligations.0.schedule.2027", "case_as_of": "2026-12-31", "pattern": r"Payment due\s+(\d+)"}


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); o = PR.init(d / "p", f15_whole_units=True); cls.desk = K.Desk(o["desk"]); PR.seed_f15(cls.desk, o["root"], with_question=True, whole_units=True)
        c = mkcase("USD thousands; million shares", 1, 1, [{"key": "D", "kind": "scheduled", "label": {"en": "Loan", "fr": "Prêt"}, "opening_principal": "1000", "schedule": {"2027": "70.125"}, "basis": "fictional", "evidence": []}], entity="ZZNR")
        s = mkspec(c, {"opening_usable_cash": "10", "operating_cash": {"2027": "50"}, "capex": {"2027": "5"}, "interest_override": {"2027": "0"}}, entity="ZZNR", case={"entity": "ZZNR", "version": 1, "digest": w.digest(c)}, unknowns=UNKNOWNS)
        st = TV.store_for(cls.desk); st.save_case(c); cls.q = st.save(s, thesis_id="ZZNR-R42", note="FICTIONAL R03-42 we")
        DeltaStore(d / "ws", create=True); (d / "out").mkdir(); cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=pathlib.Path(o["desk"])); cls.P = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, data=None, **qq):
        class NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        u = path if "?" in path else f"{path}?{urllib.parse.urlencode(qq)}"
        try:
            with urllib.request.build_opener(NR).open(urllib.request.Request(f"http://127.0.0.1:{self.P}{u}", data=urllib.parse.urlencode(data).encode() if data else None), timeout=60) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)


class Priority(Server):
    def test_categories_and_the_threshold_link_en_fr(self):
        a = P.analyse_thesis(self.q["spec"], TV.store_for(self.desk).case(self.q["spec"]["case"]["digest"]), thesis_id="ZZNR-R42", version=1)
        self.assertEqual({q["id"]: q["category"] for q in a["questions"]}, {"U1-op": "CAN_CHANGE_RESULT", "U2-int": "MARGIN_ONLY", "U3-none": "NOT_ANALYSED", "U4-late": "STRUCTURAL_BLOCKER"})
        for lang, words in (("en", "Search for the exact value of operating_cash.2027 at which the answer changes, between the recorded readings (55 to 70); the search may find none"), ("fr", "Chercher la valeur exacte de operating_cash.2027 à laquelle la réponse change, entre les lectures enregistrées (55 à 70)\u00a0; la recherche peut n’en trouver aucune")):
            s_, b, _ = self.req("/thesis/priority", company="ZZNR", tid="ZZNR-R42", v="1", lang=lang); h = U(b); self.assertEqual(s_, 200, h[-800:])
            self.assertIn(words, h); self.assertNotIn('data-threshold-link="U3-none"', h); self.assertNotIn('data-threshold-link="U4-late"', h)
            href = re.search(r'data-threshold-link="U1-op" href="([^"]+)"', h).group(1)
            g = U(self.req(href)[1]); self.assertIn('data-qinverse="SOLVED"', g); self.assertIn("65.125" if lang == "en" else "65,125", g)
        self.assertIn('data-threshold-link="U2-int"', h)                                                       # margin only: its range shows that no value there changes the answer
        g = U(self.req(re.search(r'data-threshold-link="U2-int" href="([^"]+)"', h).group(1))[1]); self.assertIn('data-qinverse="NO_SOLUTION_IN_DOMAIN"', g)


class Binding(Server):
    def form(self, lang):
        h = U(self.req("/review/binding", lang=lang)[1]); return re.search(r'name="csrf" value="([^"]+)"', h).group(1)

    def test_preview_links_affected_questions_states_chronology_and_confirm_links_the_new_version(self):
        for lang, words, late_words in (("en", "applying it would correct the reading within the same information set", "applying it would make a new version whose cutoff moves to 2027-01-05T12:00:00Z"),
                                        ("fr", "l’appliquer corrigerait la lecture dans le même ensemble d’information", "l’appliquer créerait une nouvelle version dont la date limite passe à 2027-01-05T12:00:00Z")):
            csrf = self.form(lang)
            s_, b, _ = self.req(f"/review/binding/preview?lang={lang}", dict(PROP, csrf=csrf)); h = U(b); self.assertEqual(s_, 200, h[-800:])
            self.assertIn('data-chronology="WITHIN_CUTOFF"', h); self.assertIn(words, h)
            href = re.search(r'<li data-consequence="ZZFX-T1"[^>]*><a data-affected-link="ZZFX-T1" href="([^"]+)"', h).group(1)
            g = U(self.req(href)[1]); self.assertIn("ZZFX-T1", g); self.assertIn("<h1", g)
            h = U(self.req(f"/review/binding/preview?lang={lang}", dict(PROP, csrf=csrf, available_at="2027-01-05T12:00:00Z"))[1]); self.assertIn('data-chronology="AFTER_CUTOFF"', h); self.assertIn(late_words, h)
        unrelated = U(self.req("/review/binding/preview?lang=en", dict(PROP, csrf=csrf, entity="ZZNR"))[1]); self.assertNotIn("data-consequence=", unrelated)
        before = TV.store_for(self.desk).get("ZZNR-R42")["spec_digest"]
        h = U(self.req("/review/binding/preview?lang=en", dict(PROP, csrf=csrf))[1]); tok = re.search(r'name="token" value="([^"]+)"', h).group(1)
        s_, b, _ = self.req("/review/binding/apply?lang=en", dict(PROP, csrf=csrf, token=tok)); h = U(b); self.assertEqual(s_, 200, h[-600:])
        self.assertIn('data-changed-theses="ZZFX-T1"', h); g = U(self.req(re.search(r'data-affected-link="ZZFX-T1" href="([^"]+)"', h).group(1))[1]); self.assertIn("ZZFX-T1", g)
        self.assertEqual(TV.store_for(self.desk).get("ZZFX-T1")["version"], 2); self.assertEqual(TV.store_for(self.desk).get("ZZNR-R42")["spec_digest"], before)   # the unrelated question is unchanged


if __name__ == "__main__":
    unittest.main()
