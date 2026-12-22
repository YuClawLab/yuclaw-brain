"""R03-42 worker we (order §06, A06.03): bounded inverse searches on the customer path. All data is FICTIONAL.

R0342-WE-STEP-DERIVED: a plan draft saved from a range search with a permitted step (R03-37) could not be opened: the derived-from block
read its decimal bounds with int() and raised, and it always printed "step 1".
R0342-WE-STEP-WORDING: a range result said "the first value from L to U" and "every value from L to x was evaluated" although only the
permitted amounts (L, L+step, ...) were evaluated; an amount between two steps may satisfy the target (5.37 in the fixture below)."""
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
from unittest import mock  # noqa: E402

from test_v10_r0333_full_exact import mkspec  # noqa: E402
from test_v10_r0336_units import case  # noqa: E402
from v9.delta import desk as K, finverse as FI, fplan as F, funding_view as FV, practice as PR, qinverse as Q, qinverse_view as QV, rproject as RP, thesis as T, workspace as w  # noqa: E402
from v9.delta.store import DeltaStore  # noqa: E402

U = lambda b: _html.unescape(b.decode())  # noqa: E731


def plan(**kw):
    p = {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "currency": "USD", "money_unit": "USD millions", "share_unit": "shares", "share_class": "common", "entity": "ZZ (FICTIONAL)", "opening_shares": "1000", "horizon_end": "2027-12-31", "label": "R03-42 we step fixture (fictional)",
         "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
         "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "15", "entity": "ZZ (FICTIONAL)", "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
         "obligations": [{"id": "PAY", "date": "2027-03-01", "amount": "20.37", "use": "debt", "entity": "ZZ (FICTIONAL)", "label": "Payment", "origin": "ASSUMPTION"}],
         "receipts": [{"id": "REC", "date": "2027-02-01", "amount": "0.2", "entity": "ZZ (FICTIONAL)", "timing": "CONFIRMED", "pool": "ops", "permitted_uses": "ANY", "label": "Receipt", "origin": "ASSUMPTION"}],
         "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"}}
    p.update(kw); return p


class Library(unittest.TestCase):
    def test_range_statements_name_the_step_and_claim_nothing_between_steps(self):
        r = FI.inverse(plan(), "REC", "4.5", "6", "20", step="0.25")
        self.assertEqual((r["outcome"], r["threshold"]), ("THRESHOLD_FOUND", "5.5"))
        self.assertIn("first permitted amount (step 0.25)", r["statement"]); self.assertIn("between two permitted amounts were not evaluated", r["statement"]); self.assertNotIn("first value", r["statement"])
        self.assertEqual(FI.inverse(plan(), "REC", "5.37", "5.37", "1", step="0.01")["outcome"], "THRESHOLD_FOUND")          # the amount between two steps that does satisfy the target
        self.assertIn("(step 1)", FI.inverse(plan(), "REC", "0", "10", "20")["statement"])
        late = plan(); late["receipts"][0]["date"] = "2027-04-01"
        self.assertIn("every permitted amount (step 0.5)", FI.inverse(late, "REC", "0", "2", "20", step="0.5")["statement"])
        self.assertIn("no permitted amount (step 0.25)", FI.inverse(plan(), "REC", "4.5", "6", "2", step="0.25")["statement"])

    def test_derived_block_of_a_step_draft(self):
        r = FI.inverse(plan(), "REC", "4.5", "6", "20", step="0.25"); d = FI.draft_plan(plan(), {"id": "FP-X", "revision": 1}, r); res = F.run(d)
        en, fr = FV.derived_html("en", d, res), FV.derived_html("fr", d, res)
        self.assertIn('data-derived-range="4.5:6:0.25:20"', en); self.assertIn("step 0.25", en); self.assertIn("4.5–5.25", en); self.assertIn('data-derived-replay="REPRODUCED"', en)
        self.assertIn("pas 0,25", fr); self.assertIn("4,5–5,25", fr); self.assertNotIn("step 1,", en)
        r = FI.inverse(plan(), "REC", "0", "10", "20"); d = FI.draft_plan(plan(), {"id": "FP-X", "revision": 1}, r)
        self.assertIn('data-derived-range="0:10:1:20"', FV.derived_html("en", d, F.run(d)))                              # whole-number ranges read as before


def _fake(g):
    """An INJECTED margin function of operating_cash.2027 (not reachable product data) to exercise the solver's stated assumption."""
    def ev(spec_, case_, a):
        m = g(w.q(a["operating_cash"]["2027"]))
        return {"status": "HOLDS" if m >= 0 else "FAILS", "periods": [{"period": "2027", "value": w.xs(m), "margin": w.xs(m), "holds": m >= 0}], "binding_period": "2027", "binding_margin": w.xs(m),
                "missing": [], "result_digest": w.digest(w.xs(m)), "release_gates": [], "release_timing": [], "checkpoints": []}
    return ev


class QuestionMethod(unittest.TestCase):
    """R0342-WE-QINV-BEND: the one-input search accepts straight pieces from two interior checks, which is exact only for a margin that bends one way.
    A margin seen to bend the other way (here a V) was answered as SOLVED; it now abstains. Every answer states the assumption, EN and FR."""
    def setUp(self):
        self.c = case("USD thousands; million shares", 1, 1, [{"key": "D", "kind": "scheduled", "label": {"en": "Loan", "fr": "Prêt"}, "opening_principal": "1000", "schedule": {"2027": "70.125"}, "basis": "fictional", "evidence": []}])
        self.s = mkspec(self.c, {"opening_usable_cash": "10", "operating_cash": {"2027": "5"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}})

    def test_an_observed_bend_the_other_way_abstains(self):
        with mock.patch.object(T, "evaluate", _fake(lambda x: abs(x - 5) - 3)):
            r = Q.solve(self.s, self.c, "operating_cash.2027", "0", "10")
        self.assertEqual(r["outcome"], "UNSUPPORTED_MODEL"); self.assertNotIn("required", r); self.assertIn("bends both ways", r["why"])
        with mock.patch.object(T, "evaluate", _fake(lambda x: 3 - abs(x - 12))):                      # a tent (bends one way): still solved, nearest holding value 9
            r = Q.solve(self.s, self.c, "operating_cash.2027", "0", "20"); self.assertEqual((r["outcome"], r["required"]), ("SOLVED", "9"))

    def test_answers_state_the_method_and_its_assumption_en_fr(self):
        r = Q.solve(self.s, self.c, "operating_cash.2027", "0", "100", increment="0.00001")
        self.assertEqual((r["outcome"], r["required"], r["method"]["assumption"]), ("SOLVED", "60.125", "CONCAVE_MARGIN"))
        n = Q.solve(self.s, self.c, "operating_cash.2027", "0", "60")
        self.assertEqual((n["outcome"], n["method"]["assumption"]), ("NO_SOLUTION_IN_DOMAIN", "CONCAVE_MARGIN"))
        for lang, words in (("en", "would not be seen. It is not a search of every possible amount."), ("fr", "ne serait pas vue. Ce n’est pas une recherche de tous les montants possibles.")):
            for res in (r, n):
                h = QV.result_html(res, lang); self.assertIn('data-method="CONCAVE_MARGIN"', h); self.assertIn(words, _html.unescape(h))
        self.assertNotIn("method", Q.solve(self.s, self.c, "operating_cash.2027", "0", "100", cap=2))      # INCOMPLETE_AT_CAP: nothing was established


class Route(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); o = PR.init(d / "p"); cls.desk = K.Desk(o["desk"])
        cls.pj = RP.create(cls.desk, name="step inverse (fictional)", question="q"); cls.pl = F.save(cls.desk, plan(), F.preview(plan())["token"], project=cls.pj["id"])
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

    def test_saved_step_draft_opens_and_states_its_step_en_fr(self):
        pid, pl = self.pj["id"], self.pl["id"]
        for lang, lo, hi, stp, words, step_txt in (("en", "4.5", "6", "0.25", "first permitted amount (step 0.25)", "step 0.25"), ("fr", "4,5", "6", "0,25", "premier montant permis (pas de 0,25)", "pas 0,25")):
            s_, b, _ = self.req("/project/funding/inverse", pid=pid, plan=pl, go="1", rcpt="REC", fpt="", lo=lo, hi=hi, stp=stp, cap="50", lang=lang); h = U(b)
            self.assertEqual(s_, 200); self.assertIn('data-outcome="THRESHOLD_FOUND"', h); self.assertIn(words, h)
            self.assertNotIn("is the first value from", h); self.assertNotIn("est la première valeur de", h)
            form = dict(re.findall(r'name="(\w+)" value="([^"]*)"', h[h.index("/project/funding/inverse/save"):]))
            s_, b, hd = self.req(f"/project/funding/inverse/save?lang={lang}", form); self.assertEqual(s_, 303, U(b)[-600:])
            s_, b, _ = self.req(hd["Location"]); h = U(b)
            self.assertEqual(s_, 200, h[-1500:]); self.assertIn('data-derived="INVERSE"', h); self.assertIn('data-derived-range="4.5:6:0.25:50"', h); self.assertIn(step_txt, h); self.assertIn('data-derived-replay="REPRODUCED"', h)


    def test_a_saved_answer_from_an_older_revision_is_marked_stale_and_offers_the_same_search(self):
        """R0342-WE-STALE-DERIVED: after the source plan changed (payment 20.37 -> 21.37, new revision) the inverse draft still read
        'Derived from FP-x v1 ... reproduced' with nothing saying its answer was found on an older revision."""
        import copy
        from v9.delta import research as R
        pj = RP.create(self.desk, name="stale (fictional)", question="q"); src = F.save(self.desk, plan(), F.preview(plan())["token"], project=pj["id"]); pid = pj["id"]
        other = F.save(self.desk, plan(label="unrelated plan (fictional)"), F.preview(plan(label="unrelated plan (fictional)"))["token"], project=pid)
        s_, b, _ = self.req("/project/funding/inverse", pid=pid, plan=src["id"], go="1", rcpt="REC", fpt="", lo="4.5", hi="7", stp="0.25", cap="50", lang="en"); h = U(b)
        form = dict(re.findall(r'name="(\w+)" value="([^"]*)"', h[h.index("/project/funding/inverse/save"):])); s_, b, hd = self.req("/project/funding/inverse/save?lang=en", form); self.assertEqual(s_, 303)
        draft = re.search(r"plan=([^&]+)", hd["Location"]).group(1)
        p2 = copy.deepcopy(F.plan_body(other)); p2["opening"]["pools"][0]["amount"] = "16"; F.save(self.desk, p2, F.preview(p2, target=other)["token"], parent=other, project=pid)        # an unrelated plan changes
        h = U(self.req("/project/funding", pid=pid, plan=draft, lang="en")[1]); self.assertNotIn("data-derived-stale", h); self.assertIn('data-derived-replay="REPRODUCED"', h)
        p2 = copy.deepcopy(F.plan_body(src)); p2["obligations"][0]["amount"] = "21.37"; F.save(self.desk, p2, F.preview(p2, target=src)["token"], parent=src, project=pid)
        for lang, words in (("en", f"{src['id']} now has revision 2; this answer was found on revision 1"), ("fr", f"{src['id']} a maintenant la version 2\u00a0; cette réponse a été trouvée sur la version 1")):
            s_, b, _ = self.req("/project/funding", pid=pid, plan=draft, lang=lang); h = U(b); self.assertEqual(s_, 200)
            self.assertIn('data-derived-stale="NEWER_REVISION"', h); self.assertIn(words, h)
        again = re.search(r'data-derived-stale="NEWER_REVISION">[^<]*<a href="([^"]+)"', h).group(1)
        h = U(self.req(again)[1]); self.assertIn('data-outcome="THRESHOLD_FOUND"', h); self.assertIn('name="x" value="6.5"', h)               # 21.37 - 15 = 6.37: the next permitted amount is 6.5 (was 5.5)
        self.assertEqual(R.ResearchStore(self.desk.root).history(draft)[-1]["revision"], 1)                                                  # nothing was rewritten


class QuestionWitnessStale(Route):
    """R0342-WE-STALE-DERIVED (question side): a question saved from "What must change" kept saying 'reproduced' after its source question
    got a later version; it now says the value was found on the older version and links the same search on the latest one."""
    def test_question_witness_after_the_source_question_changes_en_fr(self):
        import copy
        from v9.delta import thesis_view as TV
        st = TV.store_for(self.desk); rec = st.get("ZZNR-T1"); c = st.case(rec["spec"]["case"]["digest"]); s = copy.deepcopy(rec["spec"]); s["schema"] = T.SPEC_SCHEMA_FULL; s.pop("spec_digest"); s["threshold"] = "100000"
        q = st.save(s, thesis_id="Q-R42-1"); v = "opening_usable_cash"
        h = U(self.req("/question/inverse", lang="en", tid="Q-R42-1", v=q["version"], p=v, lo="0", hi="900000", inc="0.01", cap="200", go="1")[1]); self.assertIn('data-qinverse="SOLVED"', h)
        form = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)"', h[h.index('action="/question/inverse/save'):])); s_, b, hd = self.req("/question/inverse/save?lang=en", form); self.assertEqual(s_, 303)
        made = re.search(r"tid=([^&]+)", hd["Location"]).group(1)
        h = U(self.req("/thesis", company="ZZNR", tid=made, lang="en")[1]); self.assertIn('data-inverse-witness="REPRODUCED"', h); self.assertNotIn("data-inverse-stale", h)
        s2 = copy.deepcopy(q["spec"]); s2.pop("spec_digest"); s2["threshold"] = "200000"; st.save(s2, thesis_id="Q-R42-1")
        for lang, words in (("en", "Stale value: Q-R42-1 now has version 2; this value was found on version 1"), ("fr", "Valeur périmée\u00a0: Q-R42-1 a maintenant la version 2\u00a0; cette valeur a été trouvée sur la version 1")):
            h = U(self.req("/thesis", company="ZZNR", tid=made, lang=lang)[1]); self.assertIn('data-inverse-stale="NEWER_VERSION"', h); self.assertIn(words, h)
        again = re.search(r'data-inverse-stale="NEWER_VERSION">[^<]*<a href="([^"]+)"', h).group(1)
        self.assertIn("v=2", again); self.assertIn('data-qinverse="SOLVED"', U(self.req(again)[1]))


if __name__ == "__main__":
    unittest.main()
