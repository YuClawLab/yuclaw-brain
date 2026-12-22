"""R03-37 W02: what one input must become, and why. Expected values were written before the implementation (evidence w02/EXPECTED_BEFORE_IMPLEMENTATION.json).
All data is FICTIONAL."""
import copy
import html as _html
import json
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
from test_v10_r0333_full_exact import LEG, mkspec  # noqa: E402
from test_v10_r0336_units import case  # noqa: E402
from v9.delta import desk as K, finverse as FI, fplan as F, package as PK, practice as PR, qinverse as Q, research as R, rproject as RP, thesis as T, thesis_export as XP, thesis_view as TV, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402
from v9.delta.store import DeltaStore  # noqa: E402

U = lambda b: _html.unescape(b.decode())  # noqa: E731
BASE = {"opening_usable_cash": "10", "operating_cash": {"2027": "50"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}


def due(**s):
    return {"key": "D", "kind": "scheduled", "label": {"en": "Term loan", "fr": "Prêt"}, "opening_principal": "1000", "schedule": s, "basis": "fictional loan agreement", "evidence": [{"fact_id": "zz:loan", "url": "https://example.invalid/loan"}]}


def q(c, b=BASE, **kw):
    return mkspec(c, b, **kw)


class Question(unittest.TestCase):
    def setUp(self):
        self.c = case("USD thousands; million shares", 1, 1, [due(**{"2027": "70.125"})])

    def test_unique_solution_fails_one_cent_lower(self):
        r = Q.solve(q(self.c), self.c, "operating_cash.2027", "0", "100", increment="0.00001"); b = r["nearest_permitted_short_of_it"]
        self.assertEqual((r["outcome"], r["required"], r["after"]["status"], r["after"]["binding_margin"], b["value"], b["holds"], r["forward_check"]), ("SOLVED", "60.125", "HOLDS", "0", "60.12499", False, True))
        self.assertEqual((r["binding_basis"][0]["key"], r["binding_basis"][0]["basis"], r["binding_basis"][0]["source"]["fact_id"]), ("D", "fictional loan agreement", "zz:loan"))

    def test_zero_change_impossible_unknown_and_cap_are_different_answers(self):
        go = lambda b=BASE, hi="60", **k: Q.solve(q(self.c, b), self.c, "operating_cash.2027", "0", hi, **k)  # noqa: E731
        self.assertEqual(go(dict(BASE, operating_cash={"2027": "61"}))["outcome"], "ALREADY_SATISFIED")
        r = go(); self.assertEqual((r["outcome"], r["best"]["value"], r["best"]["shortfall_quantity"]), ("NO_SOLUTION_IN_DOMAIN", "60", "0.125"))
        r = go(dict(BASE, capex={})); self.assertEqual((r["outcome"], r["missing"]), ("UNKNOWN_INPUTS", ["capex"]))
        r = go(hi="100", cap=3); self.assertEqual(r["outcome"], "INCOMPLETE_AT_CAP"); self.assertNotIn("required", r)

    def test_greatest_spending_that_still_holds(self):
        b = dict(BASE, operating_cash={"2027": "70.125"}, capex={"2027": "20"}); r = Q.solve(q(self.c, b), self.c, "capex.2027", "0", "50", increment="0.01")
        self.assertEqual((r["required"], r["direction"], r["nearest_permitted_short_of_it"]["value"], r["nearest_permitted_short_of_it"]["holds"]), ("10", "DECREASE", "10.01", False))

    def test_the_period_that_binds_decides(self):
        c = case("USD thousands; million shares", 1, 1, [due(**{"2027": "70.125", "2028": "4.875"})]); c["periods"].append({"key": "2028", "from": "2028"}); c["window_years"] = c["window_choices"] = ["2027", "2028"]; c["interest"]["by_period"]["2028"] = {"reference": "0"}
        b = {k: (dict(v, **{"2028": "0"}) if isinstance(v, dict) else v) for k, v in BASE.items()}; r = Q.solve(q(c, b), c, "operating_cash.2027", "0", "100")
        self.assertEqual((r["required"], r["after"]["binding_period"], [x["amount"] for x in r["binding_after"]]), ("65", "2028", ["4.875"])); self.assertIsNone(r["nearest_permitted_short_of_it"])

    def test_per_share_across_scales_and_a_variable_that_cannot_help(self):
        c = case("USD thousands; million shares", 1000, 10 ** 6); b = dict(BASE, opening_usable_cash="1000", operating_cash={"2027": "0"}, share_issuance={"2027": "0"}); s = q(c, b, template="cash_per_share", thr="0.4")
        self.assertEqual(Q.solve(s, c, "opening_usable_cash", "0", "5000")["required"], "1200"); self.assertEqual(Q.solve(s, c, "share_issuance.2027", "0", "5")["outcome"], "NO_SOLUTION_IN_DOMAIN")
        c["shares"]["baseline"]["value"] = "3/7"; s = q(c, dict(b, opening_usable_cash="1"), template="cash_per_share", thr="0.1")
        self.assertEqual(Q.solve(s, c, "opening_usable_cash", "0", "5000")["required"], "300/7")                    # an exact fraction; no 'next lower amount' is invented
        r = Q.solve(s, c, "opening_usable_cash", "0", "5000", increment="0.00001"); self.assertEqual((r["required"], r["nearest_permitted_short_of_it"]["holds"]), ("42.85715", False))

    def test_a_kink_is_located_exactly(self):
        # project cash may pay spending only up to its balance of 1/3 of the gap: the margin rises, then stays flat
        acc = [{"key": "ops", "kind": "unrestricted", "label": {"en": "ops"}, "opening": {"value": "0"}}, {"key": "prj", "kind": "project", "label": {"en": "prj"}, "opening": {"value": "7"}}]
        c = case("USD millions; million shares", 1, 1, accounts=acc); b = {"opening_usable_cash": "0", "operating_cash": {"2027": "0"}, "capex": {"2027": "20"}, "interest_override": {"2027": "0"}, "eligible_project_capex": {"2027": "20"}, "project_release": {"2027": "1"}}
        r = Q.solve(q(c, b, thr="-14"), c, "project_release.2027", "0", "30"); self.assertEqual((r["outcome"], r["required"]), ("SOLVED", "6")); self.assertGreater(r["segments"], 1)
        r = Q.solve(q(c, b, thr="-12.9"), c, "project_release.2027", "0", "30"); self.assertEqual((r["outcome"], r["best"]["shortfall_quantity"]), ("NO_SOLUTION_IN_DOMAIN", "0.1"))

    def test_strict_condition_has_no_smallest_amount_without_a_step(self):
        s = q(self.c, operator=">"); r = Q.solve(s, self.c, "operating_cash.2027", "0", "100"); self.assertEqual((r["required"], r["bound"]), ("60.125", "EXCLUSIVE"))
        with self.assertRaises(DeltaRefusal):
            Q.draft(s, self.c, r, {"thesis_id": "x", "version": 1})
        r = Q.solve(s, self.c, "operating_cash.2027", "0", "100", increment="0.00001"); self.assertEqual((r["required"], r["bound"], r["after"]["status"]), ("60.12501", "INCLUSIVE", "HOLDS"))

    def test_refusals(self):
        s = q(self.c); s["origins"][0]["origin"] = "SOURCE"; s["spec_digest"] = T.spec_digest(s)
        for args, kw in ((("opening_usable_cash", "0", "9"), {}), (("nothing", "0", "9"), {}), (("operating_cash.2027", "9", "0"), {}), (("operating_cash.2027", "0", "٩"), {}), (("operating_cash.2027", "0", "9"), {"increment": "0.000001"}), (("operating_cash.2027", "0", "9"), {"cap": 0})):
            with self.assertRaises(DeltaRefusal):
                Q.solve(s, self.c, *args, **kw)
        with self.assertRaises(DeltaRefusal):
            Q.solve(q(self.c, schema=LEG), self.c, "operating_cash.2027", "0", "100")

    def test_saved_witness_replays_from_the_draft_and_in_a_package(self):
        s = q(self.c); before = json.dumps([s, self.c], sort_keys=True); r = Q.solve(s, self.c, "operating_cash.2027", "0", "100", increment="0.01"); d = Q.draft(s, self.c, r, {"thesis_id": "T", "version": 1, "spec_digest": s["spec_digest"]})
        self.assertEqual((json.dumps([s, self.c], sort_keys=True), d["base"]["operating_cash"]["2027"], Q.replay(d, self.c)["state"]), (before, r["required"], "REPRODUCED"))
        data = PK.build({"thesis_bundle.zip": XP.build_bundle(d, self.c, T.run_thesis(d, self.c))}, entity="FICT", thesis_id="X", thesis_version=1, spec_schema=d["schema"]); v = PK.verify(data); self.assertEqual((v["result"], v["components"]["inverse_search"]["required"]), ("REPRODUCED", r["required"]))
        bad = copy.deepcopy(d); bad["inverse_witness"]["required"] = "1"; self.assertEqual(Q.replay(bad, self.c)["state"], "NOT_REPRODUCED")


def plan(**kw):
    p = {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "currency": "USD", "money_unit": "USD millions", "share_unit": "shares", "share_class": "common", "entity": "ZZ (FICTIONAL)", "opening_shares": "1000", "horizon_end": "2027-12-31", "label": "inverse fixture (fictional)",
         "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
         "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "0", "entity": "ZZ (FICTIONAL)", "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
         "obligations": [{"id": "PAY", "date": "2027-03-01", "amount": "0.5", "use": "debt", "entity": "ZZ (FICTIONAL)", "label": "Payment", "origin": "ASSUMPTION"}],
         "receipts": [{"id": "REC", "date": "2027-02-01", "amount": "0.2", "entity": "ZZ (FICTIONAL)", "timing": "CONFIRMED", "pool": "ops", "permitted_uses": "ANY", "label": "Receipt", "origin": "ASSUMPTION"}], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"}}
    p.update(kw); return p


class Funding(unittest.TestCase):
    def test_one_cent_step_finds_the_payment_exactly(self):
        r = FI.inverse(plan(), "REC", "0.4999999", "0.5000001", "1001", step="0.00000001"); x = FI.explain(plan(), r)
        self.assertEqual((r["outcome"], r["threshold"], x["just_below"]["value"], x["just_below"]["status"], x["after"]["status"], x["binding"]["id"], x["binding"]["origin"]), ("THRESHOLD_FOUND", "0.5", "0.49999999", "DOES_NOT_MEET", "MEETS", "PAY", "ASSUMPTION"))
        self.assertEqual(FI.inverse(plan(), "REC", "0", "1", "9", step="0.000000001")["reason"], "INVALID_DOMAIN"); self.assertEqual(FI.inverse(plan(semantics=F.SEMANTICS_V3), "REC", "0", "1", "9", step="0.1")["reason"], "INVALID_DOMAIN")

    def test_late_restricted_two_payments_and_cap(self):
        late = plan(); late["receipts"][0]["date"] = "2027-04-01"; self.assertEqual(FI.inverse(late, "REC", "0", "2", "99", step="0.1")["outcome"], "NO_SOLUTION")
        res = plan(); res["receipts"][0]["permitted_uses"] = ["construction"]; self.assertEqual(FI.inverse(res, "REC", "0", "2", "99", step="0.1")["outcome"], "INVALID_CANDIDATE")
        two = plan(); two["obligations"].append(dict(two["obligations"][0], id="PAY2", date="2027-05-01", amount="0.25")); r = FI.inverse(two, "REC", "0", "2", "99", step="0.05"); self.assertEqual(r["threshold"], "0.75")
        r = FI.inverse(plan(), "REC", "0", "2", "3", step="0.1"); self.assertEqual((r["outcome"], r["untested"]), ("INCOMPLETE_AT_CAP", ["0.3", "2"]))


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); o = PR.init(d / "p"); cls.desk = K.Desk(o["desk"]); st = TV.store_for(cls.desk)
        rec = st.get("ZZNR-T1"); c = st.case(rec["spec"]["case"]["digest"]); s = copy.deepcopy(rec["spec"]); s["schema"] = T.SPEC_SCHEMA_FULL; s.pop("spec_digest"); cls.q = st.save(s, thesis_id="Q-ZZNR-1"); cls.c = c
        cls.pj = RP.create(cls.desk, name="inverse (fictional)", question="q"); cls.pl = F.save(cls.desk, plan(), F.preview(plan())["token"], project=cls.pj["id"])
        DeltaStore(d / "ws", create=True); (d / "out").mkdir(); cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=pathlib.Path(o["desk"])); cls.P = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, data=None, **qq):
        class NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        u = path if path.startswith("/") and "?" in path else f"{path}?{urllib.parse.urlencode(qq)}"
        try:
            with urllib.request.build_opener(NR).open(urllib.request.Request(f"http://127.0.0.1:{self.P}{u}", data=urllib.parse.urlencode(data).encode() if data else None), timeout=60) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_question_page_en_fr_saves_one_draft_and_keeps_the_original(self):
        st = TV.store_for(self.desk); v = next(x for x in Q.variables(self.q["spec"], self.c) if x["path"] == "opening_usable_cash")
        self.assertEqual(Q.solve(self.q["spec"], self.c, v["path"], "0", "1000", increment="0.01")["outcome"], "ALREADY_SATISFIED")
        s = copy.deepcopy(self.q["spec"]); s["threshold"] = "100000"; s.pop("spec_digest"); self.__class__.q = st.save(s, thesis_id="Q-ZZNR-1")                # now the condition fails
        args = dict(tid="Q-ZZNR-1", v=self.q["version"], p=v["path"], lo="0", hi="900000", cap="200", go="1"); saved = []
        for lang, inc, words in (("en", "0.01", "must be"), ("fr", "0,01", "doit être")):
            s_, b, _ = self.req("/question/inverse", lang=lang, inc=inc, **args); h = U(b); self.assertEqual(s_, 200); self.assertIn('data-qinverse="SOLVED"', h); self.assertIn(words, h); self.assertIn("|FAILS", h)
            form = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', h[h.index('action="/question/inverse/save'):])); s_, b, hd = self.req("/question/inverse/save?lang=" + lang, form); self.assertEqual(s_, 303, b[:300]); saved.append(re.search(r"tid=([^&]+)", hd["Location"]).group(1))
            h = U(self.req(hd["Location"])[1]); self.assertIn('data-inverse-witness="REPRODUCED"', h)
        self.assertEqual(saved[0], saved[1]); self.assertEqual(st.get("Q-ZZNR-1", self.q["version"]), self.q)
        self.assertEqual(self.req("/question/inverse/save?lang=fr", dict(form, token="0" * 64))[0], 409)
        self.assertIn("/question/inverse?", U(self.req("/thesis", company="ZZNR", tid="Q-ZZNR-1", lang="en")[1]))

    def test_funding_page_en_fr_explains_refines_and_saves_with_declared_semantics(self):
        pid, pl = self.pj["id"], self.pl["id"]
        for lang, lo, hi, stp in (("en", "0.4", "0.6", "0.1"), ("fr", "0,4", "0,6", "0,1")):
            s_, b, _ = self.req("/project/funding/inverse", pid=pid, plan=pl, go="1", rcpt="REC", fpt="", lo=lo, hi=hi, stp=stp, cap="50", lang=lang); h = U(b); self.assertEqual(s_, 200); self.assertIn('data-outcome="THRESHOLD_FOUND"', h); self.assertIn('data-binding="PAY"', h); self.assertIn('data-inv-row="bb"', h)
            ref = re.search(r'data-refine="([^"]+)" href="([^"]+)"', h); self.assertEqual(ref.group(1), "0.0001"); self.assertIn('data-outcome="THRESHOLD_FOUND"', U(self.req(ref.group(2))[1]))
        form = dict(re.findall(r'name="(\w+)" value="([^"]*)"', h[h.index("/project/funding/inverse/save"):])); s_, b, hd = self.req("/project/funding/inverse/save?lang=fr", form); self.assertEqual(s_, 303, U(b)[-800:])
        from v9.delta import ppackage as PP
        data = PP.export3(self.desk, RP.get(self.desk, pid)); m = json.loads(__import__("zipfile").ZipFile(__import__("io").BytesIO(data)).read("MANIFEST.json")); self.assertIn(FI.STEP_SEMANTICS, m["required_semantics"])
        self.assertEqual([x["state"] for x in PP.verify3(data)["derived_searches"]["rows"]], ["REPRODUCED"])


if __name__ == "__main__":
    unittest.main()
