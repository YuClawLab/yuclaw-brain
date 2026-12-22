"""Customer desk over HTTP: views, EN/FR state preservation, scenario save/duplicate/reopen with CSRF, workbook export,
whitelisted files, escaping and brief parity checks. Uses a temporary desk and a real loopback server on port 0."""
import html
import io
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from openpyxl import load_workbook

from v9.delta import desk, finbook, workspace as w
from v9.delta.store import DeltaStore
from v9.delta.web import DeltaServer
from test_v9_delta_workspace import CIFR

I = lambda en, fr: {"text": {"en": en, "fr": fr}, "refs": []}
BRIEF = {"schema": desk.COMPANY_BRIEF_SCHEMA, "entity": "TESTCO", "as_of": "2026-10-29", "title": {"en": "TestCo brief", "fr": "Note TestCo"},
         "status": {"en": "draft", "fr": "brouillon"}, "conclusion": [{"en": "2030 is heavy <b>", "fr": "2030 est lourd <b>"}],
         "what_changed": [I("a", "a-fr")], "why_it_matters": [I("b", "b-fr")], "could_change": [I("c", "c-fr")], "next_evidence": [I("d", "d-fr")],
         "questions": [{"q": {"en": "q1?", "fr": "q1 ?"}}], "sources": [{"label": {"en": "10-Q", "fr": "10-Q"}, "url": "https://www.sec.gov/x", "date": "2026-08-04"}],
         "limitations": [{"en": "lim", "fr": "lim-fr"}], "model_changes": [{"item": {"en": "principal", "fr": "principal"}, "before": "1", "after": "2", "status": {"en": "REVIEW_REQUIRED", "fr": "REVUE REQUISE"}, "basis": {"en": "x", "fr": "x"}}]}


class Desk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); root = d / "desk"; (root / "c/files/TSTCO").mkdir(parents=True)
        (root / "c/case.json").write_text(json.dumps(CIFR)); (root / "c/brief.json").write_text(json.dumps(BRIEF)); (root / "c/files/TSTCO/a.md").write_text("# hello\n")
        (root / "c/files/secret.txt").write_text("no")
        meta = {"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": ["TSTCO"], "technology": ["OTHER"]}, "freshness_note": {"en": "f", "fr": "f"},
                "companies": {"TSTCO": {"name": "TestCo Inc.", "pool": "neocloud", "case": "c/case.json", "brief": "c/brief.json", "files_dir": "c/files/TSTCO",
                                         "files": [{"name": "a.md", "label": {"en": "A", "fr": "A"}, "kind": "md", "sha256": "0" * 64, "bytes": 8}],
                                         "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "checked", "fr": "vérifié"}}, "latest_filing": {"form": "10-Q", "filing_date": "2026-08-04"}},
                              "OTHER": {"name": "Other <script>Corp", "pool": "technology", "files_dir": "c/files/OTHER", "coverage": {"state": "IDENTITY_ONLY", "detail": {"en": "d", "fr": "d"}},
                                        "freshness": {"label": {"en": "checked", "fr": "vérifié"}}, "latest_filing": None}}}
        (root / "DESK.json").write_text(json.dumps(meta)); DeltaStore(d / "ws", create=True); (d / "out").mkdir()
        cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=root); cls.P = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def get(self, p):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.P}{p}", timeout=20) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def post(self, p, data, follow=False):
        req = urllib.request.Request(f"http://127.0.0.1:{self.P}{p}", data=urllib.parse.urlencode(data).encode(), method="POST")
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
        try:
            with opener.open(req, timeout=20) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_desk_lists_without_ranking_and_escapes(self):
        st, b = self.get("/desk?lang=en"); s = b.decode()
        self.assertEqual(st, 200); self.assertIn("No ranking", s); self.assertIn("Other &lt;script&gt;Corp", s); self.assertNotIn("<script>", s)
        st, b = self.get("/desk?lang=fr&state=BRIEF"); s = b.decode(); self.assertIn("Aucun classement", s); self.assertIn("TSTCO", s); self.assertNotIn("OTHER", s)
        sw = html.unescape(re.search(r'<a href="([^"]+)" lang="en"', s).group(1)); self.assertIn("state=BRIEF", sw)

    def test_company_brief_sections_and_language_switch_keeps_state(self):
        st, b = self.get("/company?company=TSTCO&lang=en&sid=scn-000000000000&ws=2028"); s = b.decode()
        for k in ("What changed", "Why it matters", "What could change this interpretation", "Next evidence to check", "2030 is heavy &lt;b&gt;"):
            self.assertIn(k, s)
        sw = html.unescape(re.search(r'<a href="([^"]+)" lang="fr"', s).group(1)); q = urllib.parse.parse_qs(urllib.parse.urlsplit(sw).query)
        self.assertEqual((q["company"], q["ws"], q["lang"]), (["TSTCO"], ["2028"], ["fr"]))
        st, b = self.get(sw); self.assertIn("Ce qui a changé", b.decode())

    def test_workspace_propagation_and_export(self):
        base = "/workspace?company=TSTCO&lang=en&oc_2027=900&oc_2028=1100&oc_2029=1300&cx_2027=700&cx_2028=600&cx_2029=500"
        st, b = self.get(base); s = b.decode(); self.assertEqual(st, 200)
        st2, b2 = self.get(base.replace("cx_2028=600", "cx_2028=800")); self.assertNotEqual(b, b2)
        st, x = self.get(base.replace("/workspace?", "/workspace/export?") + "&put_notes2032=1")
        wb = load_workbook(io.BytesIO(x)); self.assertEqual(wb.sheetnames[:3], ["Overview", "Sources", "Assumptions"])
        asm = wb["Assumptions"]; vals = {r[0].value: r[1].value for r in asm.iter_rows(min_row=2)}
        self.assertEqual(str(vals["Capex (excl. capitalized interest) 2028"]), "600")
        st, b = self.get("/workspace?company=TSTCO&put_notes2032=0.6&conv_notes2032=0.6"); self.assertIn("SCENARIO_PATHS", b.decode())

    def test_save_requires_csrf_then_reopen_reproduces_and_duplicate(self):
        a = {"operating_cash": {"2027": "900"}, "capex": {"2027": "700"}, "issues": {"notes2032": {"put_fraction": "1"}}}
        st, _, _ = self.post("/workspace/save?lang=en", {"company": "TSTCO", "name": "Put all", "a": json.dumps(a)}); self.assertEqual(st, 403)
        tok = self.srv.csrf
        st, _, h = self.post("/workspace/save?lang=en", {"csrf": tok, "company": "TSTCO", "name": "Put all", "a": json.dumps(a), "mode": "new"}); self.assertEqual(st, 303)
        sid = urllib.parse.parse_qs(urllib.parse.urlsplit(h["Location"]).query)["sid"][0]
        st, b = self.get(f"/workspace?company=TSTCO&sid={sid}"); s = b.decode(); self.assertIn("reproduced exactly", s); self.assertIn("2,241.694", s)
        st, b = self.get(f"/workspace?company=TSTCO&sid={sid}&lang=fr&cx_2027=800"); s = b.decode()
        self.assertIn("Cascade de trésorerie 2027", s); self.assertNotIn("waterfall 2027 ·", s)
        st, _, h = self.post("/workspace/duplicate?lang=fr", {"csrf": tok, "company": "TSTCO", "sid": sid, "name": "Copie"}); self.assertEqual(st, 303)
        dup = urllib.parse.parse_qs(urllib.parse.urlsplit(h["Location"]).query)["sid"][0]; self.assertNotEqual(dup, sid)
        self.assertEqual(self.srv.desk.store.get(dup)["parent"]["scenario_id"], sid)
        st, b, _ = self.post("/workspace/save?lang=en", {"csrf": tok, "company": "TSTCO", "name": "bad", "a": json.dumps({"issues": {"notes2032": {"put_fraction": "2"}}}), "mode": "new"})
        self.assertEqual(st, 409); self.assertEqual(len(self.srv.desk.store.records()), 2)
        st, b, _ = self.post("/workspace/save?lang=en", {"csrf": tok, "company": "TSTCO", "name": "x", "a": "[]", "mode": "new"}); self.assertEqual(st, 409)

    def test_files_whitelist(self):
        self.assertEqual(self.get("/files/a.md?company=TSTCO")[0], 200)
        for p in ("/files/..%2Fsecret.txt?company=TSTCO", "/files/secret.txt?company=TSTCO", "/files/a.md?company=OTHER", "/files/a.md?company=..%2F"):
            self.assertEqual(self.get(p)[0], 404, p)

    def test_print_view_and_updates_absent(self):
        st, b = self.get("/print?company=TSTCO&lang=fr"); s = b.decode(); self.assertIn("@media print", s); self.assertNotIn("<nav", s); self.assertIn("Ce qui a changé", s)
        self.assertEqual(self.get("/updates?company=TSTCO")[0], 200)

    def test_brief_parity_check(self):
        self.assertEqual(desk.check_brief(BRIEF), [])
        bad = json.loads(json.dumps(BRIEF)); bad["what_changed"][0]["text"]["fr"] = ""; bad["questions"] *= 6; bad["sources"][0]["url"] = "http://x"
        p = desk.check_brief(bad); self.assertTrue(any("missing EN or FR" in x for x in p)); self.assertIn("more than five questions", p); self.assertTrue(any("https" in x for x in p))


if __name__ == "__main__":
    unittest.main()


class FourCaseBase(unittest.TestCase):
    def test_attribution_levels_use_the_given_base_not_a_changed_scenario(self):
        from test_v9_delta_workspace import FourCases
        case = FourCases.CASE; A = FourCases.BASE; Dsc = json.loads(json.dumps(A)); Dsc["capex"]["2029"] = "700"; Dsc["issues"] = {"notes2032": {"put_fraction": "1"}}
        ok = desk.attribution_html(case, A, "en", "A"); wrong = desk.attribution_html(case, Dsc, "en")
        self.assertIn("A 26.962", ok); self.assertIn("D -1,023.038", ok); self.assertNotIn("A 26.962", wrong)


class FixedBaseline(unittest.TestCase):
    """The comparison baseline stays the saved compared scenario when the displayed inputs change — on screen and in the export."""
    def test_display_change_does_not_move_baseline(self):
        from test_v9_delta_workspace import FourCases
        case = FourCases.CASE
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d); root = d / "desk"; (root / "c").mkdir(parents=True); (root / "c/case.json").write_text(json.dumps(case))
            (root / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": ["TSTCO"]}, "freshness_note": {"en": "f", "fr": "f"},
                "companies": {"TSTCO": {"name": "T", "pool": "neocloud", "case": "c/case.json", "files_dir": "c", "files": [], "coverage": {"state": "MODEL", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "x", "fr": "x"}}}}}))
            DeltaStore(d / "ws", create=True); (d / "out").mkdir()
            srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=root); P = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                A = srv.desk.store.save(case, "A", FourCases.BASE)["scenario_id"]
                q = urllib.parse.urlencode({"company": "TSTCO", "compare": A, "ws": "2028", "oc_2028": "1100", "oc_2029": "1300", "oc_2030": "1500", "cx_2028": "600", "cx_2029": "900", "cx_2030": "400", "open": "500", "put_notes2032": "1"})
                page = urllib.request.urlopen(f"http://127.0.0.1:{P}/workspace?{q}").read().decode()
                self.assertIn("A 26.96175", page)                                        # base A unchanged although the display shows capex 2029 = 900 and a put
                self.assertNotIn("A 26.962 ", page)                                      # R03-38 W02: an exact value is never shown rounded (it was 26.962 here, 26.96175 in the workbook)
                x = urllib.request.urlopen(f"http://127.0.0.1:{P}/workspace/export?{q}").read()
                ov = " ".join(str(c.value) for r in load_workbook(io.BytesIO(x))["Overview"].iter_rows() for c in r if c.value is not None)
                self.assertIn("26.96175", ov); self.assertNotIn("-373.03825", ov)          # export four-case base = compared scenario
                cap = {r[0].value: r[1].value for r in load_workbook(io.BytesIO(x))["Assumptions"].iter_rows(min_row=2)}
                self.assertEqual(float(cap["Capex (excl. capitalized interest) 2029"]), 900.0)   # the exported SELECTION is the displayed scenario
            finally:
                srv.shutdown(); srv.server_close()


from decimal import Decimal as D


class LiveConsequence(unittest.TestCase):
    """The decision summary's consequence is computed from the scenario on screen; the brief's fixed sentence is labelled a reference."""
    def test_consequence_follows_selected_scenario(self):
        from test_v9_delta_workspace import FourCases
        case = FourCases.CASE; put = json.loads(json.dumps(FourCases.BASE)); put["issues"] = {"notes2032": {"put_fraction": "1"}}
        ra, rb = w.run(case, FourCases.BASE), w.run(case, put); y = ra["window"][-1]
        la, lb = desk.live_consequence(ra, "A", "en"), desk.live_consequence(rb, "B", "en")
        self.assertNotEqual(la, lb)
        ops_b = (rb["accounts"]["by_year"][y]["close"] if rb.get("accounts") else None)
        self.assertIn(desk.num(rb["waterfall"][y]["closing_usable_cash"], "en") if not ops_b else "", lb)
        self.assertIn("financing requirement", lb); self.assertIn("First year with a funding gap", lb)
        b = {"decision_summary": {"question": {"en": "q", "fr": "q"}, "consequence": {"en": "FIXED SENTENCE", "fr": "PHRASE FIXE"}}}
        h = desk.decision_html(b, "en", lb)
        self.assertLess(h.index(lb[:20]), h.index("FIXED SENTENCE")); self.assertIn("Reference computation", h)
        self.assertIn("pas une conclusion de solvabilité", desk.live_consequence(ra, "A", "fr") if D(ra["waterfall"][y]["closing_usable_cash"]) >= 0 else "pas une conclusion de solvabilité")
        self.assertIn("opening cash not entered", desk.live_consequence(w.run(case, {}), "x", "en"))

    def test_accounts_case_without_opening_cash_and_with_put(self):
        from test_v9_delta_workspace import ContractFunding
        case = ContractFunding.CASE
        self.assertIn("opening cash not entered", desk.live_consequence(w.run(case, {}), "x", "en"))     # refused-input fallback page must not crash
        r = w.run(case, ContractFunding.BASE | {"issues": {"notes2032": {"put_fraction": "1"}}}); y = r["window"][-1]; row = r["accounts"]["by_year"][y]
        s = desk.live_consequence(r, "put", "en")
        self.assertIn(desk.num(row["close"]["ops"] if "ops" in row["close"] else next(v for k, v in row["close"].items() if r["accounts"]["kinds"][k] == "unrestricted"), "en"), s)
        self.assertIn(desk.num(row["consolidated_close"], "en"), s)
        self.assertEqual("hides a shortfall" in s, bool(row["hidden_shortfall"]))


class VariantPropagation(unittest.TestCase):
    """One control (the schedule variant) changes the summary, the page tables, the printed brief and the recalculated
    workbook together; inputs without a form control (transfers, per-account releases) survive the change."""
    def test_variant_and_carried_inputs_reach_every_output(self):
        from test_v9_delta_workspace import ScheduleVariants, ContractFunding
        case = ScheduleVariants.CASE
        a = ContractFunding.BASE | {"interest_case": "contract", "debt_service_release": {"ds_cc": {"2030": "300"}}, "issues": {"notes2032": {"put_fraction": "1"}}}
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d); root = d / "desk"; (root / "c").mkdir(parents=True); (root / "c/case.json").write_text(json.dumps(case))
            br = dict(BRIEF, decision_summary={"question": {"en": "q", "fr": "q"}, "consequence": {"en": "FIXED REFERENCE", "fr": "RÉFÉRENCE FIXE"}, "next_source": {"en": "Q3 10-Q", "fr": "10-Q T3"},
                                               "kinds": {"hypothetical": [{"en": "operating cash", "fr": "exploitation"}]}, "ids": ["case TSTCO"]})
            (root / "c/brief.json").write_text(json.dumps(br))
            (root / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": ["TSTCO"]}, "freshness_note": {"en": "f", "fr": "f"},
                "companies": {"TSTCO": {"name": "T", "pool": "neocloud", "case": "c/case.json", "brief": "c/brief.json", "files_dir": "c", "files": [], "coverage": {"state": "MODEL", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "x", "fr": "x"}}}}}))
            DeltaStore(d / "ws", create=True); (d / "out").mkdir()
            srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=root); P = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                got = {}
                for sv in ("", "late"):
                    aa = a | ({"schedule_variant": sv} if sv else {}); res = w.run(case, aa)
                    q = urllib.parse.urlencode(dict(desk.query_from_assumptions(case, aa), company="TSTCO", lang="en"))
                    self.assertIn("ax", q)                                                               # transfers and per-account releases are carried
                    page = urllib.request.urlopen(f"http://127.0.0.1:{P}/workspace?{q}").read().decode()
                    live = html.unescape(re.search(r'data-live="1">([^<]*)', page).group(1))
                    with w.exact_full():                                                                     # R03-38 W02: an unsaved scenario is exact; shown with every exact decimal
                        self.assertEqual(live, desk.live_consequence(w.run(case, aa), desk.t("ds_unsaved", "en"), "en"))          # the summary is THIS scenario's result
                        self.assertIn(desk.num(res["accounts"]["by_year"]["2030"]["close"]["ops"], "en"), live)
                    pr = html.unescape(urllib.request.urlopen(f"http://127.0.0.1:{P}/print?{q}").read().decode()); self.assertIn(live, pr)
                    self.assertLess(page.index('data-live="1"'), page.index("FIXED REFERENCE"))                    # live consequence before the labelled reference
                    x = urllib.request.urlopen(f"http://127.0.0.1:{P}/workspace/export?{q}").read()
                    rcx = finbook.recalc_check(x, d / f"rc{sv or 'base'}"); self.assertIn(rcx["status"], ("PASS", "SKIPPED"), rcx)
                    ob = " ".join(str(c.value) for r in load_workbook(io.BytesIO(x))["Obligations"].iter_rows() for c in r if c.value is not None)
                    got[sv] = (live, res, ob)
                self.assertNotEqual(got[""][0], got["late"][0])
                self.assertIn("1506.28", got["late"][2].replace(",", "")); self.assertNotIn("1506.28", got[""][2].replace(",", ""))   # the workbook carries the selected schedule
                self.assertEqual(D(got["late"][1]["accounts"]["by_year"]["2030"]["applied"]["ds_cc"]), D("300"))                   # the carried release still applies under the variant
            finally:
                srv.shutdown(); srv.server_close()


class PacketRender(unittest.TestCase):
    def test_packet_labels_render_in_both_languages(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d); (root / "p.json").write_text(json.dumps({"items": [{"id": "RP1", "company": "TSTCO", "status": {"en": "OPEN", "fr": "OUVERT"}, "interpretation": {"en": "i", "fr": "i"},
                                                                                       "evidence": "e", "recommendation": "r", "competing": {"en": "c", "fr": "c"}, "effect": "x"}]}))
            (root / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "pools": {}, "companies": {}, "freshness_note": {"en": "f", "fr": "f"}, "packet": "p.json"}))
            dk_ = desk.Desk(root)
            for lang in ("en", "fr"):
                pg = desk.v_packet(dk_, lang).decode()
                self.assertIn(desk.t("p_reco", lang), pg); self.assertIn(desk.t("p_evidence", lang), pg); self.assertNotIn("{esc(", pg); self.assertIn("OPEN" if lang == "en" else "OUVERT", pg)
