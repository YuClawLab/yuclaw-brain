"""R03-27 W01 c, W04 d, W05 d (fictional practice desks only): a zero scenario share count gives no per-share ratio instead of crashing
the case engine (R0327-SHARES-01); a binding dry run shows the inputs an arrival would change and the computed consequence before
anything is saved (and still writes nothing); the brief's connected-records section is read-only and empty when nothing is linked."""
import copy
import hashlib
import html
import json
import pathlib
import re
import tempfile
import unittest

from v9.delta import binding_view as BV, bindings as B, brief_links as BL, brief_view as BFV, desk as K, fplan as F, funding_view as FV, pcheck as PC, practice as PR, project_view2 as PV2, research as R, rproject as P, thesis as T, thesis_view as TV, workspace as w


def zero_share_desk(tmp):
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); st = TV.store_for(d)
    case = PR._case("ZZCP", opening="50", obligation="100", ccy="USD", ev={"ob": [], "cash": None}); case["shares"] = {"observations": [], "baseline": {"value": "0", "what": "fictional: none"}}; case["version"] = 2
    spec = PR._spec("ZZCP", case, ccy="USD", opening="50", inflow="0"); st.save_case(case); st.save(spec, thesis_id="ZZCP-T9", note=PR.LABEL)
    return d, spec, case


class ZeroShares(unittest.TestCase):
    def test_engine_gives_no_ratio_over_zero_shares(self):
        with tempfile.TemporaryDirectory() as t:
            d, spec, case = zero_share_desk(t)
            res = w.run(case, T.engine_assumptions(spec)); self.assertIsNone(res["waterfall"]["2027"]["per_share"]); self.assertEqual(res["waterfall"]["2027"]["shares_period_end"], "0")
            ps = dict(spec, template="cash_per_share", share_basis="scenario_period_end", threshold="0.01"); ps["spec_digest"] = T.spec_digest(ps)
            ev = T.evaluate(ps, case, T.engine_assumptions(ps)); self.assertEqual(ev["status"], T.UNRESOLVED)
            for lang in ("en", "fr"):
                page = html.unescape(TV.v_thesis(d, lang, "ZZCP", {"tid": ["ZZCP-T9"], "v": ["1"]}, csrf="c").decode())   # raised DivisionByZero before the repair
                self.assertIn("ZZCP-T9", page); self.assertNotIn("Cash and share consequence" if lang == "en" else "Conséquence sur la trésorerie et les actions", page)


def journey_desk(tmp):
    o = PR.init(pathlib.Path(tmp) / "w", f15_whole_units=True); d = K.Desk(o["desk"]); PR.seed_f15(d, o["root"], with_question=True, whole_units=True)
    return d


PROPOSAL = {"schema": B.SCHEMA, "entity": "ZZFX", "source_url": "https://fictional.invalid/zzfx/obligations.htm", "document_class": "FICTIONAL", "metric": "payment due", "unit": "USD", "scale": "1", "currency": "USD",
            "observation": "2027-01-03", "measure": "POINT_IN_TIME", "available_at": "2026-12-01T12:00:00Z", "target_thesis": "ZZFX-T1", "target_path": "obligations.0.schedule.2027", "case_as_of": "2026-12-31", "pattern": r"Payment due\s+(\d+)"}


class ArrivalPreview(unittest.TestCase):
    def test_dry_run_shows_changed_inputs_and_consequence_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            d = journey_desk(t)
            snap = lambda: sorted((str(p.relative_to(d.root)), hashlib.sha256(p.read_bytes()).hexdigest()) for p in d.root.rglob("*") if p.is_file() and "__pycache__" not in str(p))
            before = snap(); r = B.dry_run(d, dict(PROPOSAL)); self.assertEqual(snap(), before)
            self.assertEqual(r["status"], "PREDICTED"); self.assertEqual(r["predicted"]["changed"][0]["old"], "30"); self.assertEqual(r["predicted"]["changed"][0]["new"], "28")
            c = r["consequences"][0]; self.assertEqual(c["thesis_id"], "ZZFX-T1"); self.assertEqual((c["now"]["status"], c["now"]["binding_margin"]), (T.HOLDS, "6"))
            self.assertEqual((c["after_arrival"]["status"], c["after_arrival"]["binding_margin"]), (T.HOLDS, "8")); self.assertEqual(c["after_arrival"]["version"], 2)
            for lang, word in (("en", "Inputs that would change"), ("fr", "Données qui changeraient")):
                h = html.unescape(BV._dry_html(d, r, lang, "c", dict(PROPOSAL)))
                self.assertIn(word, h); self.assertIn('data-changed-old="30"', h); self.assertIn('data-changed-new="28"', h); self.assertIn('data-after="', h)
            self.assertEqual(TV.store_for(d).get("ZZFX-T1")["version"], 1)                         # the desk's question is unchanged

    def test_refusals_keep_their_states(self):
        with tempfile.TemporaryDirectory() as t:
            d = journey_desk(t)
            self.assertEqual(B.dry_run(d, dict(PROPOSAL, entity="ZZNR"))["status"], "REFUSED")
            self.assertEqual(B.dry_run(d, dict(PROPOSAL, scale="1000"))["status"], "REFUSED")
            self.assertEqual(B.dry_run(d, dict(PROPOSAL, source_url="https://fictional.invalid/zzfx/absent.htm"))["status"], "SOURCE_MISSING")
            self.assertNotIn("consequences", B.dry_run(d, dict(PROPOSAL, entity="ZZNR")))


class ConnectedRecords(unittest.TestCase):
    def test_nothing_linked_renders_nothing_and_the_pinned_brief_is_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            d = journey_desk(t)
            self.assertEqual(BL.html(d, "ZZFX-T1", 1, "en"), ""); c = BL.collect(d, "ZZFX-T1")
            self.assertEqual((c["plans"], c["runs"], c["derived"], c["requests"], c["competing"]), ([], [], [], [], []))
            exp = BFV.export(d, {"tid": ["ZZFX-T1"], "v": ["1"]}, "ZZFX"); self.assertNotIn(b"Connected records", exp if isinstance(exp, bytes) else exp.encode())


E = "ZZ Compound Co (FICTIONAL)"
RPLAN = {"schema": "yuclaw.funding-plan/1", "semantics": "yuclaw.fplan-semantics/2", "fictional": True, "label": "FICTIONAL R03-27 recovery test", "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common",
         "entity": E, "opening_shares": "1000", "horizon_end": "2027-01-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
         "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "40", "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
         "facilities": [{"id": "FX", "kind": "NON_REVOLVING", "capacity": "10", "outstanding": "0", "origin": "ASSUMPTION"}],
         "options": [{"id": "OX", "kind": "DRAW", "facility": "FX", "gross": "10", "fee": {"amount": "0"}, "date": "2027-01-01", "timing": "CONFIRMED", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": "OX", "origin": "ASSUMPTION", "use": "debt"},
                     {"id": "OY", "kind": "EQUITY", "gross": "10", "fee": {"amount": "0"}, "price": "1", "share_class": None, "date": "2027-01-01", "timing": "CONFIRMED", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": "OY", "origin": "ASSUMPTION", "use": "debt"}],
         "obligations": [{"id": "DUE", "date": "2027-01-02", "amount": "60", "use": "debt", "entity": E, "label": "Due 60", "origin": "ASSUMPTION"}]}


class RecoveryAcrossCheckpoints(unittest.TestCase):
    def test_witness_draft_pairs_with_its_source_and_states_its_derivation(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); st = R.ResearchStore(d.root); pj = P.create(d, name="t", question="q"); pid = pj["id"]
            src = F.save(d, RPLAN, F.preview(RPLAN)["token"], project=pid)
            ck1, _ = PC.checkpoint_and_attach(d, P.get(d, pid), note="before")
            base = {k: v for k, v in RPLAN.items() if k != "options"}; rc = F.recover(base, RPLAN["options"], target="DUE"); self.assertIn(["OX", "OY"], [sorted(x) for x in rc["minimal"]])
            wp = F.witness_plan(base, RPLAN["options"], ["OX", "OY"], rc)
            kind, loc = FV.post(d, "/project/funding/witness/save", {"pid": pid, "plan": src["id"], "rev": "1", "fpt": "DUE", "set": "OX,OY", "token": F.preview(wp)["token"]}, {}, "en", "c")
            self.assertEqual(kind, "redirect"); wid = re.search(r"plan=([^&]+)", loc).group(1)
            ck2, _ = PC.checkpoint_and_attach(d, P.get(d, pid), note="after")
            c = PC.compare(d, ck1, ck2)
            self.assertEqual(c["plans_compared"], [{"a": f'{src["id"]}@1', "b": f"{wid}@1"}]); self.assertTrue(c["financial_change"]); self.assertEqual(c["plans_only"], {"a": [], "b": []})
            self.assertIn("payment_states", [r_["field"] for r_ in c["rows"] if r_["class"] == "CONDITION_RESULT"])
            for lang in ("en", "fr"):
                h = html.unescape(PV2.compare_table(lang, c)); self.assertNotIn("No financial change" if lang == "en" else "Aucun changement financier", h)
            only = dict(c, rows=[], plans_compared=[], plans_only={"a": [], "b": [wid]}, financial_change=False)
            self.assertIn(f'data-plans-only="b:{wid}"', PV2.compare_table("en", only)); self.assertNotIn("No financial change", PV2.compare_table("en", only))
            body = F.plan_body(st.history(wid)[-1]); h = FV.derived_html("en", body, F.run(body))
            self.assertIn('data-derived="RECOVERY_WITNESS"', h); self.assertIn('data-derived-set="OX,OY"', h); self.assertIn('data-derived-replay="REPRODUCED"', h)
            self.assertIn('data-derived-replay="NOT_REPRODUCED"', FV.derived_html("fr", body, dict(F.run(body), result_digest="x"))); self.assertEqual(FV.derived_html("en", RPLAN, F.run(base)), "")


if __name__ == "__main__":
    unittest.main()
