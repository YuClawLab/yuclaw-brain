"""R03-42 worker wa — R0341-FX-01: the undeclared-quotation disclosure survives every surface that shows, stores or carries the calendar's
result (order §03 ¶3). FICTIONAL data in temp dirs only. Worker check (Claude), not independent.

An EXISTING /1 or /2 calendar with an item rate stated 'from_per_to' is written here as the sealed pre-R03-38 builds' library call wrote it
(the body plus project and derived_from; R03-37C's validate() never read fx.convention; reproduced from raw fixtures in
wa/FX_RECONSTRUCTION_R03_42.json). A checkpoint saved by such a build stores ITS reading (rate multiplied: HOLDS, slack 6.82); that stored
body is written here by hand, exactly as R03-37C wrote it (observed: wa/observed/base_3dee21eb/write/R03-37C.json).
Expected values are the independent Fraction reference (wa/ARITHMETIC_REFERENCE): 7 CAD / 1.6 = 4.375 USD, 4.38 due, FAILS short 0.005;
the old multiply 11.2, HOLDS slack 6.82.

On 3dee21eb (before) the project page, the checkpoint page, the checkpoint comparison, the CSV/JSON export, the frontier page and the
recipient's package replay showed one reading without saying that the format leaves the quotation undeclared; the checkpoint page showed
the stored HOLDS as the answer and the comparison reported 'Result changed HOLDS -> FAILS' although no input changed."""
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import desk as K, frontier as F, paycal as PC, pcheck as CK, ppackage as PP, practice as PR, project_view as PV, project_view2 as PV2, research as R, rproject as P

NB = " "


def files(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(d).rglob("*")) if p.is_file()}


def cal(items, schema):
    return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL fx", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}


def rc(amt, rate, conv="from_per_to"):
    return {"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": "2027-01-10", "label": "receipt", "currency": "CAD", "fx": {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}}


def pay(amt):
    return {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": amt, "use": "debt", "date": "2027-01-20", "label": "payment"}


def h(x):
    if isinstance(x, tuple):
        x = x[1]
    return x.decode() if isinstance(x, (bytes, bytearray)) else x


OLD = {"status": "HOLDS", "slack": "6.82", "end_total": "6.82", "aggregate_end": "6.82", "first_failure": None}     # what R03-37C stored (hand-typed)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0342wa_")); o = PR.init(self.tmp / "ws"); self.dd = pathlib.Path(o["desk"]); self.d = K.Desk(self.dd)
        self.st = R.ResearchStore(self.dd); self.pj = P.create(self.d, name="R03-42 wa (fictional)", question="q", cutoff="2026-12-31")
        self.c1 = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "legacy /1")
        self.c2 = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), "exact /2")
        self.ok = self.existing(cal([rc("7", "0.625", "to_per_from"), pay("4.38")], PC.SCHEMA_EXACT), "ordinary to_per_from")
        body = CK._body(self.d, self.st.get(self.pj["id"]), note="written by a pre-R03-38 build (fictional)")
        for k in (self.c1["id"], self.c2["id"]):
            body["results"][k] = dict(body["results"][k], **OLD)            # the reading R03-37C stored: rate multiplied
        self.ck_old = self.st.save("CHECKPOINT", body, name="Checkpoint (pre-R03-38 build)")
        self.pj = CK.attach(self.d, self.st.get(self.pj["id"]), self.ck_old)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def existing(self, c, name):
        r = self.st.save("SCHEDULE", dict(c, project=self.pj["id"], derived_from=None), name=name)
        self.pj = P.add_member(self.d, self.st.get(self.pj["id"]), {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": name}); return r

    def q(self, **k):
        return {a: [str(b)] for a, b in k.items()}


class ProjectPage(Base):
    def test_project_page_discloses_each_undeclared_calendar_en_fr(self):
        before = files(self.dd)
        for lang in ("en", "fr"):
            t = h(PV.v_project(self.d, lang, self.q(pid=self.pj["id"]), "x"))
            self.assertEqual(t.count('role="note" data-quotation-not-declared="RC"'), 2, lang)
            self.assertEqual(t.count('data-compare-basis="SAME_CALENDAR_VERSION"'), 2, lang)     # the page's "since the last checkpoint" table: no input changed
            self.assertIn('data-quotation-current="FAILS:-0.005" data-quotation-history-value="HOLDS:6.82" data-valid-answer="false"', t)
        self.assertIn("Versions before R03-38 multiplied the rate", h(PV.v_project(self.d, "en", self.q(pid=self.pj["id"]), "x")))
        self.assertIn(f"Lecture actuelle (taux divisé){NB}:", h(PV.v_project(self.d, "fr", self.q(pid=self.pj["id"]), "x")))
        self.assertEqual(files(self.dd), before)


class CheckpointPage(Base):
    def test_stored_result_is_labelled_stored_and_the_current_reading_shown(self):
        before = files(self.dd)
        for lang, words in (("en", ("Stored in this checkpoint", "Recomputed now by this version", "does not record which version")), ("fr", ("Enregistré dans ce point de contrôle", "Recalculé maintenant", "n’indique pas quelle version"))):
            t = h(PV2.v_checkpoint(self.d, lang, self.q(pid=self.pj["id"], ck=self.ck_old["id"]), "x"))
            for k in (self.c1["id"], self.c2["id"]):
                self.assertIn(f'data-stored-result="HOLDS:6.82" data-now-result="FAILS:-0.005" data-differs="1"', t)
            self.assertEqual(t.count('data-stored-equals="BEFORE_R03_38_READING"'), 2)
            self.assertIn('data-writer="NOT_RECORDED"', t)
            for w_ in words:
                self.assertIn(w_, t)
            self.assertIn(f'data-stored-result="FAILS:-0.005" data-now-result="FAILS:-0.005" data-differs="0"', t)     # the ordinary calendar: stored = now
        self.assertEqual(files(self.dd), before)

    def test_library_stored_vs_now(self):
        from v9.delta import fxdisclose as FX
        sv = FX.stored_vs_now(self.ck_old["body"]["results"][self.c1["id"]], self.st.get(self.c1["id"])["body"])
        self.assertEqual((sv["stored"]["status"], sv["stored"]["slack"], sv["now"]["status"], sv["now"]["slack"]), ("HOLDS", "6.82", "FAILS", "-0.005"))
        self.assertEqual((sv["writer"], sv["stored_equals"], sv["differs"]), ("NOT_RECORDED", "BEFORE_R03_38_READING", True))


class Compare(Base):
    def test_same_calendar_version_is_not_reported_as_an_input_change(self):
        ck_new, _ = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="now (fictional)")
        c = CK.compare(self.d, self.ck_old, ck_new)
        rows = [r for r in c["rows"] if r["class"] == "CONDITION_RESULT"]
        self.assertEqual({r["schedule"] for r in rows}, {self.c1["id"], self.c2["id"]})
        for r in rows:
            self.assertEqual((r["a"], r["b"], r["basis"]), ("HOLDS", "FAILS", "SAME_CALENDAR_VERSION"))
            self.assertEqual(r["quotation_not_declared"]["items"], ["RC"])
        self.assertFalse([r for r in c["rows"] if r["class"] in ("NUMERIC_INPUT", "CALENDAR_TIMING")])
        for lang, w_ in (("en", "no input changed"), ("fr", "aucune donnée n’a changé")):
            t = h(PV2.v_compare(self.d, lang, self.q(pid=self.pj["id"], a=self.ck_old["id"], b=ck_new["id"]), "x"))
            self.assertEqual(t.count('data-compare-basis="SAME_CALENDAR_VERSION"'), 2); self.assertIn(w_, t)

    def test_a_real_input_change_keeps_its_ordinary_classification(self):
        ck1, _ = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="one")
        c3 = self.st.get(self.ok["id"]); new = PC.set_field(PV.PC_cal(c3), "PAY", "amount", "4.30")
        r = PC.save(self.d, new, parent=c3, name=c3["name"], project=self.pj["id"])
        pj = self.st.get(self.pj["id"]); ms = [dict(m, rev=r["revision"]) if m["id"] == r["id"] else m for m in pj["body"]["members"]]
        b = json.loads(json.dumps(pj["body"])); b["members"] = ms; pj = P.revise(self.d, pj, b)
        ck2, _ = CK.checkpoint_and_attach(self.d, pj, note="two")
        c = CK.compare(self.d, ck1, ck2); rows = [x for x in c["rows"] if x["schedule"] == self.ok["id"]]
        self.assertIn("NUMERIC_INPUT", {x["class"] for x in rows})
        self.assertFalse([x for x in rows if x.get("basis") == "SAME_CALENDAR_VERSION"])


class Export(Base):
    def test_csv_and_json_rows_say_the_quotation_is_not_declared(self):
        csv_ = h(PV2.v_export(self.d, "en", self.q(pid=self.pj["id"], fmt="csv"), "x")); js = json.loads(h(PV2.v_export(self.d, "en", self.q(pid=self.pj["id"], fmt="json"), "x")))
        rc_rows = [r for r in js["rows"] if r["item"] == "RC"]
        self.assertEqual(sorted((r["record"].split("@")[0], r["value"], r["transformation"]) for r in rc_rows),
                         sorted([(self.c1["id"], "4.375", "FX_QUOTATION_NOT_DECLARED_BY_FORMAT"), (self.c2["id"], "4.375", "FX_QUOTATION_NOT_DECLARED_BY_FORMAT"), (self.ok["id"], "4.375", "")]))
        self.assertEqual(csv_.count("FX_QUOTATION_NOT_DECLARED_BY_FORMAT"), 2)
        q = {x["record"].split("@")[0]: x for x in js["quotation_not_declared"]}
        self.assertEqual(set(q), {self.c1["id"], self.c2["id"]})
        self.assertEqual((q[self.c1["id"]]["current"]["status"], q[self.c1["id"]]["before_r03_38"]["slack"], q[self.c1["id"]]["history_is_current_answer"], q[self.c1["id"]]["writer"]), ("FAILS", "6.82", False, "NOT_RECORDED"))
        for lang in ("en", "fr"):
            self.assertEqual(h(PV2.v_export(self.d, lang, self.q(pid=self.pj["id"]), "x")).count("data-quotation-not-declared="), 2)

    def test_ordinary_calendar_export_unchanged(self):
        d2 = self.tmp / "ws2"; o = PR.init(d2); dd = K.Desk(o["desk"]); pj = P.create(dd, name="plain", question="q")
        r = R.ResearchStore(dd.root).save("SCHEDULE", dict(cal([rc("7", "0.625", "to_per_from"), pay("4.38")], PC.SCHEMA_EXACT), project=pj["id"], derived_from=None), name="plain")
        pj = P.add_member(dd, R.ResearchStore(dd.root).get(pj["id"]), {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": "plain"})
        js = json.loads(h(PV2.v_export(dd, "en", self.q(pid=pj["id"], fmt="json"), "x")))
        self.assertNotIn("quotation_not_declared", js); self.assertEqual({x["transformation"] for x in js["rows"]}, {""})


class PackageReplay(Base):
    def test_recipient_sees_both_readings(self):
        data = PP.export3(self.d, self.st.get(self.pj["id"]))
        v = PP.verify3(data); q = {x["record"].split("@")[0]: x for x in v["quotation_not_declared"]}
        self.assertEqual(set(q), {self.c1["id"], self.c2["id"]})
        self.assertEqual((q[self.c2["id"]]["current"]["status"], q[self.c2["id"]]["current"]["slack"], q[self.c2["id"]]["before_r03_38"]["status"], q[self.c2["id"]]["history_is_current_answer"]), ("FAILS", "-0.005", "HOLDS", False))
        for lang, w_ in (("en", "does not declare the rate quotation"), ("fr", "ne déclare pas le sens de cotation")):
            t = h(PV2.v_package(self.d, lang, self.q(pid=self.pj["id"]), "x"))
            self.assertIn('data-package-quotation-not-declared="2"', t); self.assertIn(w_, t)


class Frontier(Base):
    def test_frontier_page_discloses(self):
        c1 = self.st.get(self.c1["id"]); req = F.request(PV.PC_cal(c1), [{"item": "PAY", "field": "amount", "values": ["4", "4.375", "5"]}])
        fr = F.save(self.d, c1, req, project=self.pj["id"], name="explore PAY (fictional)")
        for lang in ("en", "fr"):
            t = h(PV2.v_explore(self.d, lang, self.q(pid=self.pj["id"], fr=fr["id"]), "x"))
            self.assertIn('data-quotation-not-declared="RC"', t)


ALT = {"schema": "yuclaw.financing-alternative/1", "fictional": True, "money_unit": "USD", "share_unit": "shares", "price_unit": "USD per share", "kind": "DEBT", "label": "Debt draw (fictional)",
       "terms": {k: {"value": v, "origin": "ASSUMPTION"} for k, v in {"amount": "1", "fees": "0", "availability_date": "2027-01-15", "borrower": "ZZ Example Co", "receiving_account": "ops", "maturity": "2028-03-01",
                                                                     "coupon_basis": "STATED_CASH_EVENTS", "cash_interest_events": [], "paying_use": "debt"}.items()}}


class FinancingAndLibrary(Base):
    def test_financing_comparison_fresh_and_saved_disclose(self):
        from v9.delta import financing as FN, financing_view as FV
        ar = FN.save(self.d, dict(ALT), project=self.pj["id"], name="Debt draw (fictional)")
        for lang in ("en", "fr"):
            self.assertIn('data-quotation-not-declared="RC"', h(FV.v_compare(self.d, lang, self.q(pid=self.pj["id"], sc=self.c1["id"], alts=ar["id"]), "x")))
        res = FN.compare(PV.PC_cal(self.st.history(self.c1["id"])[-1]), [FN._alt_body(self.st.get(ar["id"]))], question="q")
        FV.post(self.d, "/project/financing/compare/save", {"pid": self.pj["id"], "sc": self.c1["id"], "alts": ar["id"], "result_digest": res["result_digest"], "name": "saved (fictional)", "company": ""}, {}, "en", "x")
        cmp_ = next(c for c in self.st.current("FIN_COMPARISON") if c["body"].get("project") == self.pj["id"])
        for lang in ("en", "fr"):
            self.assertIn('data-quotation-not-declared="RC"', h(FV.v_compare(self.d, lang, self.q(pid=self.pj["id"], cmp=cmp_["id"]), "x")))
        self.assertNotIn('data-quotation-not-declared=', h(FV.v_compare(self.d, "en", self.q(pid=self.pj["id"], sc=self.ok["id"], alts=ar["id"]), "x")))

    def test_library_run_flags_only_undeclared(self):
        r1 = PC.run(PV.PC_cal(self.st.get(self.c1["id"]))); r3 = PC.run(PV.PC_cal(self.st.get(self.ok["id"])))
        self.assertEqual(r1["quotation_not_declared"]["items"], ["RC"]); self.assertEqual(r1["quotation_not_declared"]["writer"], "NOT_RECORDED")
        self.assertNotIn("quotation_not_declared", r3)
        self.assertEqual((r1["status"], r1["worst"]["slack"]), ("FAILS", "-0.005"))                # the answer itself is unchanged

    def test_cli_financing_compare_prints_the_disclosure(self):
        import contextlib, io as _io
        from v9.delta import cli
        (self.tmp / "c.json").write_text(json.dumps(PV.PC_cal(self.st.get(self.c1["id"])))); (self.tmp / "a.json").write_text(json.dumps(dict(ALT, id="DB-1")))
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_ = cli.main(["financing-compare", str(self.tmp / "c.json"), str(self.tmp / "a.json")])
        self.assertEqual(rc_, 0); out = json.loads(buf.getvalue())
        self.assertEqual((out["quotation_not_declared"]["items"], out["quotation_not_declared"]["before_r03_38"]["status"]), (["RC"], "HOLDS"))


class FrenchTypography(unittest.TestCase):
    def test_quotation_history_french_uses_no_break_spaces(self):
        for k, v in PV2.QH_T.items():
            fr = v["fr"]
            for p in (" :", " ;", " ?", " !"):
                self.assertNotIn(p, fr, k)

    def test_new_strings(self):
        from v9.delta import fxdisclose as FX
        for k, v in FX.T["fr"].items():
            for s in (v.values() if isinstance(v, dict) else [v]):
                for p in (" :", " ;", " ?", " !", "'"):
                    self.assertNotIn(p, s, k)


if __name__ == "__main__":
    unittest.main()
