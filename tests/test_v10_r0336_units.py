"""R03-36 (R35-UNITS-01 / CODEX-R35-UNITS-01): the scenario engine does not convert money and share scales, so a case whose scales differ or
cannot be read is refused before anything is calculated, saved or exported. Expected outcomes were written before the implementation in
evidence_r0336_*/w01_units/EXPECTED_BEFORE_IMPLEMENTATION.json. All data is FICTIONAL."""
import html as _html
import io
import json
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v9_delta_desk import BRIEF  # noqa: E402
from test_v10_r0333_full_exact import DATED, FULL, LEG, ev_of, mkspec  # noqa: E402
from v9.delta import desk as K, finbook as FB, thesis as T, thesis_export as XP, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402
from v9.delta.store import DeltaStore  # noqa: E402

M = {"USD units": 1, "USD thousands": 10 ** 3, "USD millions": 10 ** 6}
S = {"shares": 1, "thousand shares": 10 ** 3, "million shares": 10 ** 6}
GRID = [(f"{m}; {s}", mf, sf) for m, mf in M.items() for s, sf in S.items()]
UNKNOWN = (None, "", "USD millions", "USD; shares", "USD m; million shares", "millions; million shares", "USD millions; shares outstanding (m)", "USD millions; millions of shares",
           "USD millions; million shares; thousand shares", "USD Millions; Million Shares", "USD millions; million shares (thousands)")
U = lambda b: _html.unescape(b.decode())  # noqa: E731


def st(v):
    return w.xs(v)


def case(unit, mf=1, sf=1, obligations=(), **kw):
    c = {"schema": w.CASE_SCHEMA, "entity": "FICT", "label": "FICTIONAL R03-36", "as_of": "2026-12-31", "unit": unit, "version": 1, "periods": [{"key": "2027", "from": "2027"}], "window_years": ["2027"], "window_choices": ["2027"],
         "shares": {"observations": [], "baseline": {"value": st(w.Fraction(3000000, sf)), "what": "fictional", "definition": {"en": "fictional count", "fr": "nombre fictif"}}}, "obligations": list(obligations), "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "fictional"},
         "cash": {}, "long_obligations": [], "limitations": []}
    c.update(kw)
    if unit is None:
        del c["unit"]
    return c


def inputs(mf=1, op=1000000, **kw):
    return {"opening_usable_cash": "0", "operating_cash": {"2027": st(w.Fraction(op, mf))}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}, "target_per_share": "0.5", **kw}


CONV = {"key": "N", "kind": "convertible", "label": {"en": "notes", "fr": "billets"}, "principal": "100", "conversion_rate_per_1000": "10", "maturity": "2027-12-01", "basis": "fictional", "evidence": []}


def old_build():
    """A saved record as an earlier build wrote it: no scale was read, so nothing was refused or converted."""
    return mock.patch.object(w, "case_scales", lambda c: {"state": "MATCHED", "unit": c.get("unit"), "money": 1, "shares": 1})


class Engine(unittest.TestCase):
    def refused(self, fn, *a, **k):
        with self.assertRaises(DeltaRefusal) as e:
            fn(*a, **k)
        self.assertEqual(e.exception.code, "SCENARIO_UNITS"); return str(e.exception)

    def test_nine_combinations_exact_and_recorded_contracts(self):
        n = 0
        for unit, mf, sf in GRID:
            for exact in (True, False):
                if mf != sf and not exact:                                                  # R03-37: the exact contract converts; the recorded 6-decimal one still refuses
                    self.assertIn("use different scales", self.refused(w.contract_run, case(unit, mf, sf), inputs(mf), exact)); continue
                r = w.contract_run(case(unit, mf, sf), inputs(mf), exact)["waterfall"]["2027"]; n += 1
                self.assertEqual(r["per_share"], "1/3" if exact else "0.333333")
                self.assertEqual((w.q(r["hurdle_operating_cash"]) * mf, w.q(r["hurdle_gap"]) * mf), (1500000, 500000), unit)
        self.assertEqual(n, 12)

    def test_target_gap_just_below_at_and_above_in_every_matched_scale(self):
        for unit, mf, sf in GRID:
            if mf == sf:
                for op, gap in ((1499999, 1), (1500000, 0), (1500001, -1)):
                    self.assertEqual(w.q(w.contract_run(case(unit, mf, sf), inputs(mf, op), True)["waterfall"]["2027"]["hurdle_gap"]) * mf, gap)

    def test_unknown_or_ambiguous_units_are_refused_and_a_neutral_note_is_not(self):
        for u in UNKNOWN:
            self.assertEqual(w.case_scales(case(u))["state"], "UNKNOWN", u); self.assertIn("does not state both scales", self.refused(w.contract_run, case(u), inputs(), True))
        self.assertEqual(w.contract_run(case("USD millions; million shares (fictional)", 10 ** 6, 10 ** 6), inputs(10 ** 6), True)["waterfall"]["2027"]["per_share"], "1/3")

    def test_sensitivity_attribution_and_workbook_are_refused_and_matched_workbook_formula_is_kept(self):
        bad = case("USD thousands; million shares", 1000, 10 ** 6); ok = case("USD thousands; thousand shares", 1000, 1000)
        self.refused(w.sensitivity, bad, inputs(1000), ("capex.2027", ["0"]), ("operating_cash.2027", ["1"]), "waterfall.2027.per_share")
        self.refused(w.four_cases, dict(bad, obligations=[dict(CONV, put_date="2027-06-01")], attribution={"put_issue": "N", "capex_period": "2027", "capex_add": "1", "put_period": "2027", "later_period": "2027"}), inputs(1000, capex={"2027": "1"}))
        res = w.contract_run(ok, inputs(1000), True)
        self.refused(FB.financing_workbook, bad, res)
        from openpyxl import load_workbook
        with w.exact_full():
            wb = load_workbook(io.BytesIO(FB.financing_workbook(ok, res)))
        row = next(r for r in wb["Cash bridge"].iter_rows() if "/shr_" in str(r[1].value)); self.assertEqual(row[2].value, "1/3")

    def test_refused_saves_write_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            store = w.ScenarioStore(pathlib.Path(t) / "s"); good = case("USD units; shares"); rec = store.save(good, "ok", inputs()); leg = store.save(good, "old", inputs(), contract="legacy")
            files = lambda: {p.name: p.read_bytes() for p in store.root.iterdir()}  # noqa: E731
            before = files()
            for u, mf, sf in [(x, 1, 1) for x in UNKNOWN]:
                bad = case(u, mf, sf)
                self.refused(store.save, bad, "new", inputs(mf)); self.refused(store.save, bad, "ok", inputs(mf), scenario_id=rec["scenario_id"])
                self.refused(store.save, bad, "old", inputs(mf), scenario_id=leg["scenario_id"], contract="exact"); self.refused(store.duplicate, bad, rec["scenario_id"], "copy")
            self.assertEqual(files(), before)

    def test_saved_records_open_as_recorded_and_stay_unchanged(self):
        for exact in ("exact", "legacy"):
            with tempfile.TemporaryDirectory() as t:
                store = w.ScenarioStore(pathlib.Path(t) / "s"); bad = case("USD thousands; million shares", 1000, 10 ** 6)
                with old_build():
                    rec = store.save(bad, "recorded", inputs(1000), contract=exact); self.assertEqual(store.reopen(bad, rec["scenario_id"])["result"]["waterfall"]["2027"]["per_share"][:8], "1000/3" if exact == "exact" else "333.3333")
                before = {p.name: p.read_bytes() for p in store.root.iterdir()}; ro = store.reopen(bad, rec["scenario_id"])
                self.assertEqual((ro["status"], ro["replays_as_recorded"], ro["result"]["result_digest"]), ("RECORDED_SCALE_LIMITED", True, rec["result_digest"])); self.assertIn("Preview the converted version", ro["limitation"])
                self.refused(store.duplicate, bad, rec["scenario_id"], "copy"); self.assertEqual({p.name: p.read_bytes() for p in store.root.iterdir()}, before)

    def test_amounts_saved_in_one_unit_are_not_read_in_another(self):
        with tempfile.TemporaryDirectory() as t:
            store = w.ScenarioStore(pathlib.Path(t) / "s"); a = case("USD thousands; thousand shares", 1000, 1000); b = case("USD millions; million shares", 10 ** 6, 10 ** 6)
            rec = store.save(a, "r", inputs(1000)); ro = store.reopen(b, rec["scenario_id"])
            self.assertEqual((ro["status"], ro["result"]), ("UNITS_CHANGED", None)); self.refused(store.duplicate, b, rec["scenario_id"], "c"); self.refused(store.save, b, "r", inputs(10 ** 6), scenario_id=rec["scenario_id"])
            self.assertEqual(store.reopen(a, rec["scenario_id"])["status"], "REPRODUCED")


class Thesis(unittest.TestCase):
    BASE = staticmethod(lambda mf: {"opening_usable_cash": st(w.Fraction(1000000, mf)), "operating_cash": {"2027": "0"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}})

    def test_typed_spec3_per_share_is_one_third_in_all_nine(self):
        for unit, mf, sf in GRID:
            c = case(unit, mf, sf); s = mkspec(c, self.BASE(mf), template="cash_per_share", thr="0.3"); ev = ev_of(s, c)
            self.assertEqual((ev["status"], ev["periods"][0]["value"]), ("HOLDS", "1/3"), unit)

    def test_conversion_shares_in_a_mismatched_case_leave_the_question_open(self):
        for unit, mf, sf, want in (("USD thousands; million shares", 1000, 10 ** 6, "UNRESOLVED"), ("USD thousands; thousand shares", 1000, 1000, "HOLDS")):
            c = case(unit, mf, sf, [CONV]); b = dict(self.BASE(mf), issues={"N": {"put_fraction": "0", "convert_fraction": "1", "share_settled_fraction": "1"}})
            ev = ev_of(mkspec(c, b, template="cash_per_share", thr="0.3"), c); self.assertEqual(ev["status"], want)
            self.assertEqual(any("CONVERSION_SHARE_SCALE" in m for m in ev["missing"]), want == "UNRESOLVED")
            if want == "UNRESOLVED":                                                          # a saved spec/3 question; a new one is spec/4 and converts (R03-37)
                from v9.delta import thesis_view as TV
                self.assertIn("save a new version, which converts them", TV.miss_text(ev["missing"], "en")); self.assertIn("une seule échelle", TV.miss_text(ev["missing"], "fr"))
            self.assertEqual(ev_of(mkspec(c, b), c)["status"], "HOLDS")                         # a cash question does not depend on shares

    def test_formula_workbook_needs_an_exact_question_when_scales_differ(self):
        c = case("USD thousands; million shares", 1000, 10 ** 6); s = mkspec(c, self.BASE(1000), schema=LEG)
        with self.assertRaises(DeltaRefusal) as e:
            XP.witness_workbook(s, c, T.engine_assumptions(s), "x")
        self.assertEqual(e.exception.code, "SCENARIO_UNITS"); self.assertTrue(XP.thesis_workbook(s, T.run_thesis(s, c), "en"))

    def test_recorded_per_share_answers_are_kept_labelled_and_get_no_new_version(self):
        from v9.delta import thesis_view as TV
        c = case("USD thousands; million shares", 1000, 10 ** 6); ok = case("USD thousands; thousand shares", 1000, 1000)
        for schema in (LEG, DATED):
            s = mkspec(c, self.BASE(1000), schema=schema, template="cash_per_share", thr="0.3"); ev = ev_of(s, c); self.assertEqual(ev["periods"][0]["value"], "333.333333")
            for lang, words in (("en", "not a valid current answer"), ("fr", "pas une réponse valable")):
                self.assertIn(words, _html.unescape(TV.contract_html(s, c, ev, lang)))
            self.assertNotIn("data-scale-limited", TV.contract_html(mkspec(ok, self.BASE(1000), schema=schema, template="cash_per_share", thr="0.3"), ok, ev, "en"))
            with tempfile.TemporaryDirectory() as t:
                store = T.ThesisStore(pathlib.Path(t) / "q"); store.save_case(c)
                with self.assertRaises(DeltaRefusal) as e:
                    store.save(s, thesis_id="Q-X")
                self.assertEqual((e.exception.code, store.records()), ("THESIS_UNITS", []))
                self.assertEqual(store.save(mkspec(c, self.BASE(1000), schema=FULL, template="cash_per_share", thr="0.3"), thesis_id="Q-X")["version"], 1)


class Routes(unittest.TestCase):
    """The real EN/FR pages: a mismatched company, an unreadable one and a matched one stated in thousands."""

    @classmethod
    def setUpClass(cls):
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); root = d / "desk"; meta = {}
        cls.C = {"MISM": case("USD thousands; million shares", 1000, 10 ** 6, entity="MISM"), "UNKN": case("USD m", entity="UNKN"), "THOU": case("USD thousands; thousand shares", 1000, 1000, entity="THOU")}
        for k, c in cls.C.items():
            (root / f"{k}/files").mkdir(parents=True); (root / f"{k}/case.json").write_text(json.dumps(c)); (root / f"{k}/brief.json").write_text(json.dumps(BRIEF))
            meta[k] = {"name": k, "pool": "neocloud", "case": f"{k}/case.json", "brief": f"{k}/brief.json", "files_dir": f"{k}/files", "files": [], "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}},
                       "freshness": {"label": {"en": "checked", "fr": "vérifié"}}, "latest_filing": None}
        (root / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": list(meta)}, "freshness_note": {"en": "f", "fr": "f"}, "companies": meta})); DeltaStore(d / "ws", create=True); (d / "out").mkdir()
        cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=root); cls.P = cls.srv.server_address[1]
        with old_build():
            cls.rec = cls.srv.desk.store.save(cls.C["MISM"], "Recorded earlier", inputs(1000))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, data=None, **q):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        u = f"http://127.0.0.1:{self.P}{path}?{urllib.parse.urlencode(q)}"; body = urllib.parse.urlencode(data).encode() if data else None
        try:
            with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(u, data=body), timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def journals(self):
        return {p.name: p.read_bytes() for p in self.srv.desk.store.root.iterdir() if p.name != ".lock"}

    def test_refused_company_shows_no_result_and_writes_nothing(self):
        words = {("UNKN", "en"): "does not state both scales clearly", ("UNKN", "fr"): "n’indique pas clairement les deux échelles"}
        before = self.journals(); q = K.query_from_assumptions(self.C["UNKN"], inputs(1000))
        for (tkr, lang), msg in words.items():
            for extra in ({}, q):
                s_, b = self.req("/workspace", company=tkr, lang=lang, **extra); h = U(b); self.assertEqual(s_, 200); self.assertIn(msg, h); self.assertIn('data-refusal="SCENARIO_UNITS"', h)
                for gone in ("/workspace/export", "/workspace/save", "data-live", "1000/3", "data-contract"):
                    self.assertNotIn(gone, h)
            s_, b = self.req("/workspace/export", company=tkr, lang=lang); self.assertEqual(s_, 400); self.assertIn(msg, U(b)); self.assertNotIn("SCENARIO_UNITS:", U(b))
            s_, b = self.req("/workspace/save", {"csrf": self.srv.csrf, "company": tkr, "a": json.dumps(inputs(1000)), "name": "n", "mode": "new"}, lang=lang)
            self.assertEqual((s_, U(b).count(msg)), (409, 1)); self.assertEqual(self.req("/print", company=tkr, lang=lang)[0], 200)
        self.assertEqual(self.journals(), before)

    def test_saved_record_is_labelled_recorded_in_page_and_print(self):
        before = self.journals(); sid = self.rec["scenario_id"]
        for lang, words in (("en", "not a current answer"), ("fr", "pas une réponse actuelle")):
            for path in ("/workspace", "/print"):
                s_, b = self.req(path, company="MISM", sid=sid, lang=lang); h = U(b); self.assertEqual(s_, 200); self.assertIn(words, h)
                self.assertIn('data-recorded-limited="RECORDED_SCALE_LIMITED"', h); self.assertIn('<s data-unreliable="per_share">1000/3', h); self.assertNotIn("data-live", h)
            self.assertEqual(self.req("/workspace/export", company="MISM", sid=sid, lang=lang)[0], 400)
        s_, b = self.req("/workspace/duplicate", {"csrf": self.srv.csrf, "company": "MISM", "sid": sid, "name": "copy"}, lang="fr"); self.assertEqual(s_, 409); self.assertIn("Consultez l’aperçu de la version convertie", U(b))
        self.assertEqual(self.journals(), before)

    def test_matched_thousands_page_states_its_own_unit(self):
        for lang, money, shares, bad in (("en", "USD thousands", "thousand shares", "$m"), ("fr", "milliers de USD", "milliers d’actions", "M$")):
            s_, b = self.req("/workspace", company="THOU", lang=lang); h = U(b); self.assertEqual(s_, 200); self.assertIn(money, h); self.assertIn(f"({shares})", h); self.assertNotIn(bad, h); self.assertNotIn("(m)", h)
            self.assertEqual(self.req("/workspace/export", company="THOU", lang=lang)[0], 200)


if __name__ == "__main__":
    unittest.main()
