"""R03-49 wf (order s3B ALLOCATION; lead repro lead/first_cycle/ALLOCATION_GAP_ON_52b950d9.json): the customer's stated allocation is
SAVED on a new plan revision (yuclaw.fplan-semantics/4.1, yuclaw.fplan-allocation/1) and survives restart, reopen, edit, fork, comparison
and package replay. Before (52b950d9): the per-view rule answered 109 NOT_ALL_PAID / 110, 111 ALL_PAID but nothing was saved; reopening
the plan tested both rules again.

Independent expectations (hand derivation, USD millions, FICTIONAL R03-43 mandatory example): opening usable 120 + receipt 100 = 220;
release R of 200 project-restricted cash to capex-only cash; capex 180 (2027-06-30), debt 150 (2027-12-31, usable cash only).
  most restricted first : capex draws min(R,180) released + (180-R) usable; usable left 40+R; debt unpaid max(0, 110-R)
                          -> R=109: 1, R=110: 0, R=111: 0; restricted cash unused at the end 200-R.
  least restricted first: capex draws 180 usable; usable left 40; debt unpaid 110 for every R.
  released cash only    : capex unpaid 180-R (71/70/69); debt paid from 220.
All figures FICTIONAL."""
import copy
import html as _html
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
import zipfile
from decimal import Decimal as D
from unittest import mock

from v9.delta import contracts as C, desk as K, fplan as FP, funding_view as FV, pcheck as CK, pfork as PF, ppackage as PP, practice as PR, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

try:
    from tests.test_v10_r0343_xd_alloc import plan as mandatory
except ImportError:                                                           # unittest run from inside tests/
    from test_v10_r0343_xd_alloc import plan as mandatory

V41 = "yuclaw.fplan-semantics/4.1"
USABLE, PROJ, REL = "ZZ Example Co|ANY", "ZZ Example Co|project_reserve", "ZZ Example Co|project_capex"


def stated(R_, policy="NARROWEST_FIRST", pools=None, purpose=("project_capex",), basis="ASSUMPTION", **kw):
    p = mandatory(R_); p.update(kw); p["semantics"] = V41
    rule = {"policy": policy, "purpose": list(purpose) if purpose != "ANY" else "ANY"}
    if pools is not None:
        rule["pools"] = list(pools)
    p["allocation"] = {"schema": "yuclaw.fplan-allocation/1", "basis": basis, "rules": [rule]}
    return p


def unpaid(res, oid):
    vals = {x["unpaid"] for s in res["scenarios"] for x in s["outcomes"]["obligations"] if x["id"] == oid}
    assert len(vals) == 1, vals
    return D(vals.pop())


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class SavedRuleAnswers(unittest.TestCase):
    def test_109_110_111_under_the_saved_rule(self):
        from v9.delta import fstated as S
        for R_, debt_unpaid, claim in (("109", 1, "NOT_SHOWN"), ("110", 0, "LISTED_OBLIGATIONS_COVERED"), ("111", 0, "LISTED_OBLIGATIONS_COVERED")):
            p = stated(R_); res = FP.run(p); r = int(R_)
            self.assertEqual(res["allocations_tested"], ["STATED"], R_)
            self.assertEqual(unpaid(res, "DEBT"), D(max(0, 110 - r)), R_); self.assertEqual(unpaid(res, "CAPEX"), D(0))
            self.assertEqual(res["obligation_states"], {"CAPEX": "PAID", "DEBT": "PAID" if debt_unpaid == 0 else "SHORT_WHEN_DUE"})
            self.assertEqual(res["claim"]["state"], claim, R_)
            if claim != "NOT_SHOWN":                                           # the statement names the saved rule and its basis
                self.assertIn("saved rule, ASSUMPTION", res["claim"]["text"]); self.assertTrue(any("an assumption, not a source fact" in x for x in res["claim"]["limits"]))
            for t in S.trace(p, res):
                cap = next(x for x in t["payments"] if x["id"] == "CAPEX")
                self.assertEqual({d["lot"]: D(d["amount"]) for d in cap["draws"]}, {REL: D(r), USABLE: D(180 - r)})
                self.assertEqual({u["lot"]: D(u["amount"]) for u in t["unused_restricted"]}, {PROJ: D(200 - r)})
                f = t["first_shortfall"]
                if debt_unpaid:
                    self.assertEqual((f["id"], f["date"], D(f["unpaid"]), f["cause"]), ("DEBT", "2027-12-31", D(1), "ELIGIBLE_CASH_USED_UP"))
                    self.assertEqual(f["held_not_usable"], [{"lot": PROJ, "balance": "91", "reason": "NOT_ELIGIBLE_FOR_THIS_USE"}])
                else:
                    self.assertIsNone(f)

    def test_the_other_ordering_and_a_ranking(self):
        for R_ in ("109", "110", "111"):
            r = int(R_)
            for pol, pools in (("WIDEST_FIRST", None), ("STATED_ORDER", [USABLE, REL])):
                res = FP.run(stated(R_, pol, pools))
                self.assertEqual((unpaid(res, "CAPEX"), unpaid(res, "DEBT")), (D(0), D(110)), (R_, pol))
            res = FP.run(stated(R_, "STATED_ORDER", [REL]))                    # usable cash left out of capex by the rule
            self.assertEqual((unpaid(res, "CAPEX"), unpaid(res, "DEBT")), (D(180 - r), D(0)), R_)

    def test_fails_in_every_ordering_vs_changes_with_ordering(self):
        from v9.delta import fstated as S
        self.assertEqual(S.sweep(mandatory("109"))["classification"], "FAILS_IN_EVERY_TESTED_ORDERING")
        for R_ in ("110", "111"):
            sw = S.sweep(mandatory(R_))
            self.assertEqual((sw["classification"], sw["scope"], sw["tested"]), ("CHANGES_WITH_ORDERING", "EVERY_RANKING", 2), R_)
            self.assertEqual({tuple(x["ranking"]): x["outcome"] for x in sw["rows"]}, {(REL, USABLE): "ALL_PAID", (USABLE, REL): "NOT_ALL_PAID"})
        p = mandatory("180"); p["obligations"][1]["amount"] = "40"                 # usable 40 left even when it pays capex first
        self.assertEqual(S.sweep(p)["classification"], "PAID_IN_EVERY_TESTED_ORDERING")

    def test_old_plans_and_old_readers_unchanged(self):
        res = FP.run(mandatory("110"))                                           # semantics/4: both rules still tested, digest unaffected by this build
        self.assertEqual((res["allocations_tested"], res["obligation_states"]["DEBT"]), (["NARROWEST_FIRST", "WIDEST_FIRST"], "ORDER_DEPENDENT"))
        bad = mandatory("110"); bad["allocation"] = stated("110")["allocation"]
        with self.assertRaises(DeltaRefusal) as cm:
            FP.run(bad)
        self.assertEqual(cm.exception.code, "FPLAN_SEMANTICS")
        old = ("yuclaw.fplan-semantics/", tuple(x for x in C.FORMATS["fplan.semantics"][1] if x != V41))
        with mock.patch.dict(C.FORMATS, {"fplan.semantics": old}):                 # a build without /4.1 refuses it, typed, before any answer
            self.assertTrue(C.later_version("fplan.semantics", V41))

    def test_missing_eligibility_never_becomes_money_and_no_double_count(self):
        from v9.delta import fstated as S
        p = stated("110", "STATED_ORDER", ["ZZ Example Co|unknown_pool", REL, USABLE])
        res = FP.run(p); self.assertEqual(res["stated_allocation"]["listed_not_in_plan"], ["ZZ Example Co|unknown_pool"])
        self.assertEqual(unpaid(res, "DEBT"), D(0))
        p2 = stated("110", "STATED_ORDER", [PROJ, REL], purpose="ANY")             # project-reserve cash is ranked but never eligible for capex or debt
        res2 = FP.run(p2); self.assertEqual(res2["stated_allocation"]["listed_not_eligible"], {"CAPEX": [PROJ], "DEBT": [PROJ, REL]})
        self.assertEqual((unpaid(res2, "CAPEX"), unpaid(res2, "DEBT")), (D(70), D(150)))   # debt: no ranked pool is eligible -> nothing drawn
        for t in S.trace(p2, res2):                                               # every unit of cash is counted once: openings + receipts = paid + closing
            paid = sum((D(x["paid"]) for x in t["payments"]), D(0))
            s = next(s for s in res2["scenarios"] if s["name"] == t["name"])
            self.assertEqual(paid + sum((D(v) for v in s["outcomes"]["end_by_lot"].values()), D(0)), D(320) + D(100))

    def test_rule_validation(self):
        for rule, code in (({"policy": "STATED_ORDER", "purpose": "ANY"}, "FPLAN_INPUT"), ({"policy": "SOMETIMES", "purpose": "ANY"}, "FPLAN_INPUT"),
                           ({"policy": "NARROWEST_FIRST", "purpose": "ANY", "from": "2027-12-31", "to": "2027-01-01"}, "FPLAN_INPUT"),
                           ({"policy": "NARROWEST_FIRST", "purpose": "ANY", "from": "2027-06-30T00:00"}, "FPLAN_INPUT")):
            p = stated("110"); p["allocation"]["rules"] = [rule]
            with self.assertRaises(DeltaRefusal) as cm:
                FP.validate(p)
            self.assertEqual(cm.exception.code, code, rule)
        p = stated("110", basis="SOURCE")
        with self.assertRaises(DeltaRefusal):                                    # a source basis names its reference
            FP.validate(p)

    def test_date_window_leaves_other_payments_to_both_rules(self):
        p = stated("110"); p["allocation"]["rules"][0]["to"] = "2027-05-31"       # capex (06-30) is outside the window
        res = FP.run(p)
        self.assertEqual(res["allocations_tested"], ["NARROWEST_FIRST", "WIDEST_FIRST"]); self.assertEqual(res["stated_allocation"]["uncovered_multi_pool"], ["CAPEX"])
        self.assertEqual(res["obligation_states"]["DEBT"], "ORDER_DEPENDENT")


class SavedRulePersists(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.proj = P.create(self.d, name="ALLOC (fictional)", question="q")
        p = mandatory("110"); self.v1 = FP.save(self.d, p, FP.preview(p)["token"], project=self.proj["id"])
        from v9.delta import fstated as S
        dr = S.draft(FP.plan_body(self.v1), stated("110")["allocation"], None)
        self.v2 = FP.save(self.d, dr, FP.preview(dr, target=self.v1)["token"], parent=self.v1, project=self.proj["id"], name=self.v1["name"])

    def test_restart_reopen_edit(self):
        st = R.ResearchStore(self.d.root)                                        # a new store object: what a restart reads
        b2 = FP.plan_body(st.get(self.v1["id"], 2)); res = FP.run(b2)
        self.assertEqual((b2["semantics"], res["allocations_tested"], res["obligation_states"]["DEBT"]), (V41, ["STATED"], "PAID"))
        self.assertEqual(FP.replay(self.d, st.get(self.v1["id"], 2), res["result_digest"])["status"], "REPRODUCED")
        self.assertEqual(FP.run(FP.plan_body(st.get(self.v1["id"], 1)))["obligation_states"]["DEBT"], "ORDER_DEPENDENT")    # v1 unchanged
        q = {k: [v] for k, v in FV.plan_to_form(b2, "en").items()}; q.update({"plan": [self.v1["id"]], "rev": ["2"], "fp_ob_2_amount": ["149"]})
        e3 = FV.bind_contexts(self.d, FV.carry_base(self.d, FV.plan_from_form(q, "en"), q))
        self.assertEqual((e3["semantics"], e3["allocation"]), (V41, b2["allocation"]))
        v3 = FP.save(self.d, e3, FP.preview(e3, target=st.get(self.v1["id"], 2))["token"], parent=st.get(self.v1["id"], 2), project=self.proj["id"])
        self.assertEqual((v3["revision"], FP.run(FP.plan_body(v3))["allocations_tested"]), (3, ["STATED"]))

    def test_fork_compare_and_package_replay(self):
        from v9.delta import fstated_view as SV
        ck, _proj = CK.checkpoint_and_attach(self.d, P.get(self.d, self.proj["id"]), note="alloc")
        pv = PF.preview(self.d, ck, name="fork"); fk = PF.fork(self.d, ck, name="fork", token=pv["token"])
        st = R.ResearchStore(self.d.root)
        forked = [r for r in st.current("FUNDING_PLAN") if r["body"].get("project") == fk["project"]]
        self.assertEqual([(r["body"]["semantics"], r["body"]["allocation"]["rules"][0]["policy"]) for r in forked], [(V41, "NARROWEST_FIRST")])
        cmp = FP.compare([FP.plan_body(st.get(self.v1["id"], 1)), FP.plan_body(st.get(self.v1["id"], 2))])
        self.assertNotIn("reading_rules", cmp["columns"][0]); self.assertEqual(cmp["columns"][1]["reading_rules"]["allocation"]["basis"], "ASSUMPTION")
        for lang, words in (("en", "most restricted eligible cash first (project_capex) — your assumption"), ("fr", "trésorerie admissible la plus restreinte d’abord (project_capex) — votre hypothèse")):
            self.assertIn(words, _html.unescape(SV.compare_cell(lang, cmp["columns"][1])))
        pkg = PP.export3(self.d, P.get(self.d, self.proj["id"]))
        man = json.loads(zipfile.ZipFile(io.BytesIO(pkg)).read("MANIFEST.json")); self.assertIn(V41, man["required_semantics"])
        v = PP.verify3(pkg); self.assertEqual(v["plans"]["state"], "REPRODUCED")
        old = PP.SEMANTICS_IMPLEMENTED
        try:
            PP.SEMANTICS_IMPLEMENTED = tuple(x for x in old if x != V41); out = PP.verify3(pkg)
        finally:
            PP.SEMANTICS_IMPLEMENTED = old
        self.assertEqual((out["integrity"]["code"], out["plans"]), ("PACKAGE_SCHEMA_UNSUPPORTED", {"state": "NOT_RUN"}))

    def test_page_shows_trace_and_ordering_en_fr(self):
        for lang, words in (("en", ["Saved allocation: which cash pays each obligation", "Restricted cash not used at the end: Project-restricted (project_reserve) 90.",
                                    "The answer changes with the ordering: which cash pays first decides it.", "Every listed obligation is paid in full when due in this scenario."]),
                            ("fr", ["Affectation enregistrée : quelle trésorerie paie chaque obligation", "Trésorerie restreinte inutilisée à la fin : Project-restricted (project_reserve) 90.",
                                    "La réponse change avec l’ordre : la trésorerie utilisée en premier décide."])):
            h = FV.v_funding(self.d, lang, {"pid": [self.proj["id"]], "plan": [self.v1["id"]]}, "tok"); h = _html.unescape(h.decode() if isinstance(h, bytes) else h)
            for w in words:
                self.assertIn(w, h, lang)
            sec = h[h.index("data-saved-rules-of="):h.index('data-rules-form="1"')]
            self.assertNotIn("ZZ Example Co|", re.sub(r"<[^>]+>", " ", sec))     # no internal pool keys in the visible text of the saved-rule section
            self.assertIn('data-trace-payment="CAPEX"', h)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _req(url, data=None):
    try:
        with urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(url, data=data), timeout=60) as r:
            return r.status, r.read().decode(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), dict(e.headers)


def _fields(page, action):
    m = re.search(r'<form method="post" action="([^"]*' + re.escape(action) + r'[^"]*)">(.*?)</form>', page, re.S)
    out = [(n, _html.unescape(v)) for n, v in re.findall(r'<input[^>]*name="([^"]*)"[^>]*value="([^"]*)"', m.group(2))]
    for n, opts in re.findall(r'<select name="([^"]*)"[^>]*>(.*?)</select>', m.group(2), re.S):
        sel = re.findall(r'<option value="([^"]*)" selected', opts) or re.findall(r'<option value="([^"]*)"', opts)[:1]
        out.append((n, _html.unescape(sel[0])))
    return _html.unescape(m.group(1)), out


class ServedPreviewConfirm(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"])
        self.pid = P.create(self.d, name="ALLOC web (fictional)", question="q")["id"]
        p = mandatory("110"); self.v1 = FP.save(self.d, p, FP.preview(p)["token"], project=self.pid)
        from v9.delta.web import DeltaServer
        self.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def revisions(self):
        return [h["revision"] for h in R.ResearchStore(self.d.root).history(self.v1["id"])]

    def test_preview_confirm_repeat_stale_csrf(self):
        for lang in ("en", "fr"):
            with self.subTest(lang=lang):
                if lang == "fr":
                    self.tearDown(); self.setUp()
                _s, pg, _h = _req(f"{self.base}/project/funding?pid={self.pid}&plan={self.v1['id']}&lang={lang}")
                act, f = _fields(pg, "/project/funding/rules/preview")
                f = [(k, v) for k, v in f if k not in ("al_policy", "al_purpose")] + [("al_policy", "NARROWEST_FIRST"), ("al_purpose", "project_capex")]
                s, pv, _h = _req(self.base + act, urllib.parse.urlencode(f).encode()); self.assertEqual(s, 200)
                self.assertIn('data-claim-new="LISTED_OBLIGATIONS_COVERED"', pv); self.assertEqual(self.revisions(), [1])      # a preview writes nothing
                sact, sf = _fields(pv, "/project/funding/rules/save")
                s1, _b, h1 = _req(self.base + sact, urllib.parse.urlencode(sf).encode()); self.assertEqual(s1, 303, _b[:300])
                s2, _b, h2 = _req(self.base + sact, urllib.parse.urlencode(sf).encode()); self.assertEqual(s2, 303)
                self.assertEqual(h1.get("Location"), h2.get("Location")); self.assertEqual(self.revisions(), [1, 2])       # a repeated confirm makes no second version
                stale = [(k, ("WIDEST_FIRST" if k == "al_policy" else v)) for k, v in sf]                                  # the entries changed after the preview
                s3, b3, _h = _req(self.base + sact, urllib.parse.urlencode(stale).encode()); self.assertEqual(s3, 409); self.assertEqual(self.revisions(), [1, 2])
                self.assertIn("preview again" if lang == "en" else "prévisualis", _html.unescape(b3).lower())
                forged = [(k, ("forged" if k == "csrf" else v)) for k, v in sf]
                s4, _b, _h = _req(self.base + sact, urllib.parse.urlencode(forged).encode()); self.assertNotIn(s4, (200, 303)); self.assertEqual(self.revisions(), [1, 2])


if __name__ == "__main__":
    unittest.main()
