"""R03-27 W02: the declared finite domain of a funding plan (served control), domain shown before running, impossible combinations listed
and never counted (R0327-SENS-03), a saved cursor bound to its plan version and domain (R0327-SENS-01), the declaration kept through an
editor round trip (R0327-SENS-02) and the per-combination witness with its dated first failure and forward replay. Fictional inputs only."""
import copy
import html
import json
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, fplan as F, funding_view as FV, practice as PR, research as R, revision_view as RV, rproject as P, srcrev as SR
from v9.delta.contracts import DeltaRefusal

E = "ZZ Fixture Co (FICTIONAL)"


def plan(capacity="15", spec=True):
    p = {"schema": "yuclaw.funding-plan/1", "semantics": "yuclaw.fplan-semantics/2", "fictional": True, "label": "FICTIONAL R03-27 test plan", "money_unit": "USD", "currency": "USD", "share_unit": "shares",
         "share_class": "common", "entity": E, "opening_shares": "1000", "horizon_end": "2027-01-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
         "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "40", "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
         "facilities": [{"id": "F", "kind": "NON_REVOLVING", "capacity": capacity, "outstanding": "0", "origin": "ASSUMPTION"}],
         "actions": [{"id": d, "kind": "DRAW", "facility": "F", "gross": "10", "fee": {"amount": "0"}, "date": "2027-01-01", "timing": "CONFIRMED", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": d, "origin": "ASSUMPTION"} for d in ("DX", "DY")],
         "obligations": [{"id": "DUE", "date": "2027-01-02", "amount": "60", "use": "debt", "entity": E, "label": "Due 60", "origin": "ASSUMPTION"}]}
    if spec:
        p["sensitivity"] = {"axes": [{"name": "X", "values": [False, True]}, {"name": "Y", "values": [False, True]}], "include": {"DX": ["X"], "DY": ["Y"]}}
    return p


def axes(p):
    return [(a["name"], a["values"]) for a in p["sensitivity"]["axes"]]


def page(b):
    return html.unescape(b.decode() if isinstance(b, bytes) else b)


class Engine(unittest.TestCase):
    def test_impossible_combination_is_listed_with_its_reason_and_never_counted(self):
        p = plan(); r = SR.sensitivity(p, axes(p), SR.apply_spec(p["sensitivity"]))
        both = next(x for x in r["tested"] if x["combo"] == {"X": True, "Y": True})
        self.assertEqual(both["excluded"]["reason"], ["CAPACITY_EXCEEDED"]); self.assertEqual(r["excluded"], [3])
        self.assertEqual(r["matters"]["X"]["differs_in_tested_context"], [{"Y": False}]); self.assertEqual(r["matters"]["Y"]["differs_in_tested_context"], [{"X": False}])
        self.assertEqual([x["outcome"]["unpaid"] for x in r["tested"][:3]], [{"DUE": "20"}, {"DUE": "10"}, {"DUE": "10"}])

    def test_a_feasible_domain_has_no_exclusions_and_the_joint_case_pays(self):
        p = plan(capacity="25"); r = SR.sensitivity(p, axes(p), SR.apply_spec(p["sensitivity"]))
        self.assertEqual(r["excluded"], []); self.assertEqual([x["outcome"]["unpaid"]["DUE"] for x in r["tested"]], ["20", "10", "10", "0"])
        self.assertEqual(r["matters"]["X"]["differs_in_tested_context"], [{"Y": False}, {"Y": True}])

    def test_capped_then_resumed_equals_one_shot_and_nothing_is_counted_twice(self):
        p = plan(capacity="25"); one = SR.sensitivity(p, axes(p), SR.apply_spec(p["sensitivity"]))
        a = SR.sensitivity(p, axes(p), SR.apply_spec(p["sensitivity"]), cap=1); b = SR.sensitivity(p, axes(p), SR.apply_spec(p["sensitivity"]), cap=4, start=a["cursor"], prior=a["tested"])
        self.assertEqual([x["index"] for x in b["tested"]], [0, 1, 2, 3]); self.assertEqual([x["outcome"] for x in b["tested"]], [x["outcome"] for x in one["tested"]]); self.assertEqual(a["untested"], [{"X": False, "Y": True}, {"X": True, "Y": False}, {"X": True, "Y": True}])

    def test_validate_spec_refuses_what_cannot_be_declared(self):
        p = plan()
        for bad, word in ((dict(p["sensitivity"], include={"ZZ": ["X"]}), "not a listed action"), ({"axes": [{"name": "X", "values": [False, True]}], "include": {"DX": ["X"]}, "set": [{"action": "DX", "field": "gross", "axis": "X"}]}, "not a declared value list"),
                          ({"axes": [{"name": "X", "values": [False, True]}, {"name": "Q", "values": [False, True]}], "include": {"DX": ["X"]}}, "not used"), ({"axes": [{"name": "A", "values": ["5", "x"]}], "set": [{"action": "DX", "field": "gross", "axis": "A"}]}, "not a non-negative amount"),
                          ({"axes": [{"name": "A", "values": ["5"]}], "set": [{"action": "DX", "field": "date", "axis": "A"}]}, "field must be"), ({"axes": [{"name": "1A", "values": [False, True]}], "include": {"DX": ["1A"]}}, "condition name"), ({"axes": []}, "no declared")):
            with self.assertRaises(DeltaRefusal) as cm:
                SR.validate_spec(p, bad)
            self.assertEqual(cm.exception.code, "SENS_SPEC"); self.assertIn(word, str(cm.exception))
        self.assertEqual(SR.validate_spec(p, p["sensitivity"]), [("X", [False, True]), ("Y", [False, True])])

    def test_run_matches_binds_a_cursor_to_its_plan_version_and_domain(self):
        rb = {"plan": {"id": "FP-1", "revision": 1}, "axes": [{"name": "X", "values": [False, True]}]}
        self.assertIsNone(SR.run_matches(rb, {"id": "FP-1", "revision": 1}, [("X", [False, True])]))
        self.assertIn("revision 2", SR.run_matches(rb, {"id": "FP-1", "revision": 2}, [("X", [False, True])]))
        self.assertIn("FP-2", SR.run_matches(rb, {"id": "FP-2", "revision": 1}, [("X", [False, True])]))
        self.assertIn("declared conditions changed", SR.run_matches(rb, {"id": "FP-1", "revision": 1}, [("X", [False, True]), ("Y", [False, True])]))


class Served(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "w"); self.d = K.Desk(o["desk"]); self.st = R.ResearchStore(self.d.root)
        self.pid = P.create(self.d, name="R03-27 test (fictional)", question="q")["id"]
        p = plan(capacity="25", spec=False); self.rec = F.save(self.d, p, F.preview(p)["token"], project=self.pid)

    def tearDown(self):
        self.tmp.cleanup()

    def q(self, **kw):
        return {k: [v] for k, v in {"pid": self.pid, "plan": self.rec["id"], **kw}.items()}

    def declare(self, lang="en", **fields):
        f = {"ax1_name": "X", "ax1_kind": "BOOL", "ax1_inc": "DX", "ax2_name": "Y", "ax2_kind": "BOOL", "ax2_inc": "DY", "ax3_name": "amt", "ax3_kind": "VALUES", "ax3_values": "5; 10", "ax3_set": "DY", "ax3_field": "gross", **fields}
        pv = page(RV.v_sensitivity(self.d, lang, self.q(sdp="1", rev=str(self.rec["revision"]), **f), csrf="c"))
        tok = re.search(r'name="token" value="([^"]+)"', pv)
        return pv, (tok.group(1) if tok else None), f

    def test_declaration_preview_shows_the_domain_and_save_makes_a_new_plan_version_once(self):
        pv, tok, f = self.declare()
        self.assertIn('data-total="8"', pv); self.assertIn("Order: lexicographic", pv); self.assertIn("Save the declaration (new plan version)", pv)
        kind, loc = RV.post(self.d, "/project/sensitivity/declare", {"pid": self.pid, "plan": self.rec["id"], "rev": "1", "token": tok, **f}, {}, "en", "c")
        self.assertEqual(kind, "redirect"); self.assertEqual(self.st.history(self.rec["id"])[-1]["revision"], 2)
        self.assertEqual(F.plan_body(self.st.history(self.rec["id"])[-1])["sensitivity"]["set"], [{"action": "DY", "field": "gross", "axis": "amt"}])
        again = RV.post(self.d, "/project/sensitivity/declare", {"pid": self.pid, "plan": self.rec["id"], "rev": "1", "token": tok, **f}, {}, "en", "c")
        self.assertEqual(again[0], "redirect"); self.assertEqual(len(self.st.history(self.rec["id"])), 2)          # a retried save returns the same version
        self.assertEqual(F.plan_body(self.st.history(self.rec["id"])[0]).get("sensitivity"), None)                   # the original version is unchanged

    def test_an_invalid_declaration_is_refused_with_entries_kept_in_both_languages(self):
        for lang, word in (("en", "not a listed action"), ("fr", "La déclaration n’est pas valide")):
            pv, tok, _ = self.declare(lang=lang, ax1_inc="NOPE")
            self.assertIsNone(tok); self.assertIn(word, pv); self.assertIn('value="NOPE"', pv)

    def test_domain_is_shown_before_running_and_tests_run_only_on_request(self):
        _, tok, f = self.declare(); RV.post(self.d, "/project/sensitivity/declare", {"pid": self.pid, "plan": self.rec["id"], "rev": "1", "token": tok, **f}, {}, "en", "c")
        before = page(RV.v_sensitivity(self.d, "en", self.q(cap="3"), csrf="c"))
        self.assertIn('data-total="8"', before); self.assertNotIn("data-combo=", before); self.assertIn("Plan inputs held fixed", before); self.assertIn("ASSUMPTION", before)
        ran = page(RV.v_sensitivity(self.d, "en", self.q(cap="3", go="1"), csrf="c"))
        self.assertEqual(len(re.findall(r'data-combo="', ran)), 3); self.assertEqual(len(re.findall(r"data-untested=", ran)), 5)

    def test_saved_cursor_refused_after_the_plan_changes_and_nothing_mixed_is_saved(self):
        _, tok, f = self.declare(); RV.post(self.d, "/project/sensitivity/declare", {"pid": self.pid, "plan": self.rec["id"], "rev": "1", "token": tok, **f}, {}, "en", "c")
        kind, loc = RV.post(self.d, "/project/sensitivity/save", {"pid": self.pid, "plan": self.rec["id"], "rev": "2", "cap": "3", "run": ""}, {}, "en", "c")
        run = re.search(r"run=([^&]+)", loc).group(1)
        r2 = self.st.history(self.rec["id"])[-1]; b = F.plan_body(r2); b["obligations"][0]["amount"] = "61"; F.save(self.d, b, F.preview(b, target=r2)["token"], parent=r2, project=self.pid)
        for lang, word in (("en", "cannot continue"), ("fr", "ne peut pas continuer")):
            pg = page(RV.v_sensitivity(self.d, lang, self.q(run=run, cap="5", go="1"), csrf="c"))
            self.assertIn(f'data-stale-run="{run}"', pg); self.assertIn(word, pg); self.assertNotIn("data-combo=", pg)
        n0 = len(self.st.current("SENSITIVITY"))
        res = RV.post(self.d, "/project/sensitivity/save", {"pid": self.pid, "plan": self.rec["id"], "rev": "3", "cap": "5", "run": run}, {}, "en", "c")
        self.assertEqual(res[1], 409); self.assertEqual(len(self.st.current("SENSITIVITY")), n0)

    def test_resume_on_the_same_version_continues_the_cursor_and_offers_witnesses(self):
        _, tok, f = self.declare(); RV.post(self.d, "/project/sensitivity/declare", {"pid": self.pid, "plan": self.rec["id"], "rev": "1", "token": tok, **f}, {}, "en", "c")
        _, loc = RV.post(self.d, "/project/sensitivity/save", {"pid": self.pid, "plan": self.rec["id"], "rev": "2", "cap": "3", "run": ""}, {}, "en", "c"); run = re.search(r"run=([^&]+)", loc).group(1)
        _, loc2 = RV.post(self.d, "/project/sensitivity/save", {"pid": self.pid, "plan": self.rec["id"], "rev": "2", "cap": "5", "run": run}, {}, "en", "c"); run2 = re.search(r"run=([^&]+)", loc2).group(1)
        rb = self.st.get(run2)["body"]; self.assertEqual([x["index"] for x in rb["tested"]], list(range(8))); self.assertEqual(rb["cursor"], 8); self.assertTrue(rb["complete"])
        one = SR.sensitivity(F.plan_body(self.st.history(self.rec["id"])[-1]), axes(F.plan_body(self.st.history(self.rec["id"])[-1])), SR.apply_spec(F.plan_body(self.st.history(self.rec["id"])[-1])["sensitivity"]))
        self.assertEqual([x["outcome"] for x in rb["tested"]], [x["outcome"] for x in one["tested"]])
        shown = page(RV.v_sensitivity(self.d, "en", self.q(run=run2), csrf="c")); self.assertIn('data-prefix-replayed="MATCH"', shown); self.assertEqual(shown.count(">witness<"), 8)

    def test_witness_shows_the_dated_first_failure_and_replays_from_the_pinned_version(self):
        _, tok, f = self.declare(); RV.post(self.d, "/project/sensitivity/declare", {"pid": self.pid, "plan": self.rec["id"], "rev": "1", "token": tok, **f}, {}, "en", "c")
        _, loc = RV.post(self.d, "/project/sensitivity/save", {"pid": self.pid, "plan": self.rec["id"], "rev": "2", "cap": "8", "run": ""}, {}, "en", "c"); run = re.search(r"run=([^&]+)", loc).group(1)
        rb = self.st.get(run)["body"]; i = next(x["index"] for x in rb["tested"] if x["combo"] == {"X": True, "Y": False, "amt": "5"})
        r2 = self.st.history(self.rec["id"])[-1]; b = F.plan_body(r2); b["obligations"][0]["amount"] = "61"; F.save(self.d, b, F.preview(b, target=r2)["token"], parent=r2, project=self.pid)   # a newer version exists
        for lang in ("en", "fr"):
            w = page(RV.v_sensitivity(self.d, lang, self.q(run=run, w=str(i)), csrf="c"))
            self.assertIn('data-w-replay="REPRODUCED"', w); self.assertIn('data-w-first="DUE@2027-01-02:10"', w); self.assertIn(f'data-w-plan="{self.rec["id"]}@2"', w); self.assertIn('data-w-newer="1"', w)
            self.assertIn('data-w-action="DY" data-w-included="0"', w); self.assertIn('data-w-action="DX" data-w-included="1"', w)
        both = next(x["index"] for x in rb["tested"] if x["combo"] == {"X": True, "Y": True, "amt": "10"})
        w = page(RV.v_sensitivity(self.d, "en", self.q(run=run, w=str(both)), csrf="c")); self.assertIn('data-w-replay="REPRODUCED"', w); self.assertIn('data-w-first=""', w)

    def test_unknown_plan_or_run_ids_are_refused_not_dropped(self):
        """R0327-SENS-04: an unknown plan id, a non-run id or a plan of another project is a stated refusal (DeltaRefusal -> 409 page)."""
        for q in (self.q(plan="FP-999"), self.q(run=self.rec["id"]), self.q(run="SN-999")):
            with self.assertRaises(DeltaRefusal):
                RV.v_sensitivity(self.d, "en", q, csrf="c")
        other = P.create(self.d, name="other (fictional)", question="q")["id"]
        res = RV.post(self.d, "/project/sensitivity/save", {"pid": other, "plan": self.rec["id"], "rev": "1", "cap": "3", "run": ""}, {}, "en", "c")
        self.assertEqual(res[1], 409); self.assertEqual(self.st.current("SENSITIVITY"), [])

    def test_editor_round_trip_keeps_the_declared_domain(self):
        _, tok, f = self.declare(); RV.post(self.d, "/project/sensitivity/declare", {"pid": self.pid, "plan": self.rec["id"], "rev": "1", "token": tok, **f}, {}, "en", "c")
        r2 = self.st.history(self.rec["id"])[-1]; form = FV.plan_to_form(F.plan_body(r2), "en"); q = {k: [v] for k, v in form.items()}; q.update({"plan": [self.rec["id"]], "rev": ["2"]})
        kept = FV.carry_base(self.d, FV.plan_from_form(q, "en"), q)
        self.assertEqual(kept["sensitivity"], F.plan_body(r2)["sensitivity"])


if __name__ == "__main__":
    unittest.main()
