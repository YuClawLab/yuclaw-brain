"""R03-28 (fictional practice desks only).
W01 historical replay: a package carries the exact earlier plan versions that its saved runs, saved briefs and derived drafts are pinned to;
a fresh reader recomputes the old and the new result from their own bytes; an omitted, mismatched or conflicting version is a typed
limitation; an older reader refuses the new semantic explicitly.
W02 listed-domain inverse: a declared finite list of whole numbers (any spacing) is canonicalised, evaluated ascending, and the five
outcome names are kept; the saved draft and the package carry the list.
W03 dated receipts in the payment-date check: the dated plan engine decides due / paid on the due date / unpaid then, independently of
end cash; unknown dates and an unstated same-day order are unresolved; the form is validated by the server."""
import copy
import html
import io
import json
import pathlib
import re
import tempfile
import unittest
import zipfile

from v9.delta import authoring as A, brief_links as BL, desk as K, fbrief as FB, finverse as FI, fplan as F, funding_view as FV, ppackage as PP, practice as PR, question_view as QV, research as R, rproject as P, \
    thesis as T, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

E = "ZZ Replay Co (FICTIONAL)"


def plan(cash="40", receipts=(), label="FICTIONAL R03-28 plan"):
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "label": label, "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": None, "entity": E,
            "opening_shares": "1000", "horizon_end": "2027-01-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": cash, "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "DUE", "date": "2027-01-02", "amount": "60", "use": "debt", "entity": E, "label": "Due 60", "origin": "ASSUMPTION"}],
            "receipts": [{"id": rid, "date": dt, "amount": amt, "timing": "CONFIRMED", "entity": E, "permitted_uses": "ANY", "label": rid, "origin": "ASSUMPTION"} for rid, amt, dt in receipts],
            "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}


def U(b):
    return html.unescape(b.decode() if isinstance(b, bytes) else b)


def zipparts(data):
    z = zipfile.ZipFile(io.BytesIO(data)); return {n: json.loads(z.read(n)) for n in z.namelist()}


def rezip(parts, manifest_fix=True):
    m = parts["MANIFEST.json"]
    if manifest_fix:
        for k in m["components"]:
            m["components"][k]["sha256"] = PP._sha(PP._j(parts[k]))
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as z:
        for n, o in parts.items():
            z.writestr(n, PP._j(o))
    return bio.getvalue()


def two_version_desk(tmp):
    """v1: cash 40, 60 due day 2 (20 unpaid). v2: + an explicitly fictional receipt 20 on day 1 (0 unpaid). A saved brief on each version."""
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); pj = P.create(d, name="R03-28 replay (fictional)", question="q"); pid = pj["id"]
    v1 = F.save(d, plan(), F.preview(plan())["token"], project=pid)
    b1 = FB.save(d, v1, project=pid)
    p2 = plan(receipts=[("R1", "20", "2027-01-01")]); v2 = F.save(d, p2, F.preview(p2, target=v1)["token"], parent=v1, project=pid)
    b2 = FB.save(d, v2, project=pid)
    return d, pid, v1, v2, b1, b2


class HistoricalReplay(unittest.TestCase):
    def test_old_and_new_saved_results_recompute_from_their_own_versions(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, v1, v2, b1, b2 = two_version_desk(t)
            self.assertEqual((v1["id"], v1["revision"], v2["id"], v2["revision"]), (v1["id"], 1, v1["id"], 2))
            data = PP.export3(d, P.get(d, pid)); parts = zipparts(data)
            self.assertIn(PP.HISTORY_SEMANTICS, parts["MANIFEST.json"]["required_semantics"])
            pj = parts["plans.json"]; self.assertEqual([(r["id"], r["revision"]) for r in pj["records"]], [(v1["id"], 2)])
            self.assertEqual([(h["id"], h["revision"], h["pinned_by"]) for h in pj["historical_revisions"]], [(v1["id"], 1, [f'{b1["id"]}@1'])])
            self.assertEqual(pj["historical_revisions"][0]["body"]["receipts"], [])                    # the exact earlier bytes, not the latest version
            out = PP.verify3(data)
            rows = {x["record"]: x for x in out["drafts16"]["rows"]}
            r1, r2 = rows[f'{b1["id"]}@1'], rows[f'{b2["id"]}@1']
            self.assertEqual((r1["state"], r1["plan"], r1["plan_version"], r1["first_unpaid"]["unpaid"], r1["first_unpaid"]["paid"]), ("REPRODUCED", f'{v1["id"]}@1', "HISTORICAL", "20", "40"))
            self.assertEqual((r2["state"], r2["plan"], r2["plan_version"], r2["first_unpaid"]), ("REPRODUCED", f'{v1["id"]}@2', "CURRENT", None))
            self.assertEqual({x["plan"]: x["version"] for x in out["plans"]["rows"]}, {f'{v1["id"]}@2': "CURRENT", f'{v1["id"]}@1': "HISTORICAL"})
            self.assertEqual(out["historical"]["replayable"], 1)

    def test_received_page_shows_versions_results_and_next_steps(self):
        from v9.delta import financing_view as FNV
        with tempfile.TemporaryDirectory() as t:
            d, pid, v1, v2, b1, b2 = two_version_desk(t)
            data = PP.export3(d, P.get(d, pid))
            o2 = PR.init(pathlib.Path(t) / "recipient"); rd = K.Desk(o2["desk"]); inbox = rd.root / "packages" / "inbox"; inbox.mkdir(parents=True); (inbox / "p.zip").write_bytes(data)
            for lang in ("en", "fr"):
                h = U(FNV.v_received(rd, lang, {"f": ["p.zip"]}, "c"))
                self.assertIn(f'data-d16-plan="{v1["id"]}@1" data-d16-plan-version="HISTORICAL"', h); self.assertIn(f'data-d16-first="DUE@2027-01-02:20"', h)
                self.assertIn(f'data-d16-plan="{v1["id"]}@2" data-d16-plan-version="CURRENT"', h); self.assertIn('data-d16-first=""', h)
                self.assertIn(f'data-plan-key="{v1["id"]}@1"', h)
            parts = zipparts(data); parts["plans.json"]["historical_revisions"] = []; (inbox / "omitted.zip").write_bytes(rezip(parts))
            h = U(FNV.v_received(rd, "en", {"f": ["omitted.zip"]}, "c"))
            self.assertIn('data-d16-state="NOT_REPRODUCIBLE_PLAN_MISSING"', h); self.assertIn(f'data-d16-missing="{v1["id"]}@1"', h); self.assertIn("Next step", h)
            hf = U(FNV.v_received(rd, "fr", {"f": ["omitted.zip"]}, "c")); self.assertIn("Étape suivante", hf)

    def test_negative_controls_are_typed_and_never_use_another_version(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, v1, v2, b1, b2 = two_version_desk(t)
            parts = zipparts(PP.export3(d, P.get(d, pid))); key1 = f'{b1["id"]}@1'
            # (1) the historical member omitted (hashes recomputed: integrity holds, the version is simply absent)
            p1 = copy.deepcopy(parts); p1["plans.json"]["historical_revisions"] = []
            r = {x["record"]: x for x in PP.verify3(rezip(p1))["drafts16"]["rows"]}[key1]
            self.assertEqual((r["state"], r["missing"]), ("NOT_REPRODUCIBLE_PLAN_MISSING", f'{v1["id"]}@1')); self.assertNotIn("first_unpaid", r)
            # (2) the version's bytes changed but its recorded hash kept (outer hashes recomputed)
            p2 = copy.deepcopy(parts); p2["plans.json"]["historical_revisions"][0]["body"]["opening"]["pools"][0]["amount"] = "60"
            out2 = PP.verify3(rezip(p2)); r = {x["record"]: x for x in out2["drafts16"]["rows"]}[key1]
            self.assertEqual(r["state"], "NOT_REPRODUCIBLE_PLAN_MISMATCH"); self.assertEqual(out2["drafts16"]["state"], "NOT_REPRODUCED"); self.assertIn(f'{v1["id"]}@1', out2["historical"]["hash_mismatch"])
            # (3) a recomputed version hash with changed bytes is still caught by the brief's own pinned digest
            p3 = copy.deepcopy(parts); h3 = p3["plans.json"]["historical_revisions"][0]; h3["body"]["opening"]["pools"][0]["amount"] = "60"; h3["plan_sha256"] = PP._sha(PP._j(h3["body"]))
            r = {x["record"]: x for x in PP.verify3(rezip(p3))["drafts16"]["rows"]}[key1]; self.assertEqual(r["state"], "NOT_REPRODUCIBLE_PLAN_MISMATCH")
            # (4) a component changed without its manifest hash: refused before anything is replayed
            p4 = copy.deepcopy(parts); p4["plans.json"]["historical_revisions"][0]["body"]["opening"]["pools"][0]["amount"] = "60"
            self.assertEqual(PP.verify3(rezip(p4, manifest_fix=False))["integrity"]["code"], "PACKAGE_COMPONENT_CHANGED")
            # (5) two members claiming the same version: refused, never substituted
            p5 = copy.deepcopy(parts); dup = copy.deepcopy(p5["plans.json"]["records"][0]); p5["plans.json"]["historical_revisions"].append(dup | {"plan_sha256": PP._sha(PP._j(dup["body"]))})
            self.assertEqual(PP.verify3(rezip(p5))["integrity"]["code"], "PACKAGE_INVALID")
            # (6) declaration and content disagree
            p6 = copy.deepcopy(parts); p6["MANIFEST.json"]["required_semantics"].remove(PP.HISTORY_SEMANTICS)
            self.assertEqual(PP.verify3(rezip(p6))["integrity"]["code"], "PACKAGE_COMPONENT_MISSING")

    def test_an_older_reader_refuses_the_new_semantic(self):
        with tempfile.TemporaryDirectory() as t:
            d, pid, *_ = two_version_desk(t); data = PP.export3(d, P.get(d, pid)); saved = PP.SEMANTICS_IMPLEMENTED
            try:
                PP.SEMANTICS_IMPLEMENTED = tuple(s for s in saved if s != PP.HISTORY_SEMANTICS)
                out = PP.verify3(data)
            finally:
                PP.SEMANTICS_IMPLEMENTED = saved
            self.assertEqual((out["integrity"]["state"], out["integrity"]["code"]), ("REFUSED", "PACKAGE_SCHEMA_UNSUPPORTED")); self.assertEqual(out["plans"]["state"], "NOT_RUN")

    def test_a_package_without_superseded_pins_is_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); pid = P.create(d, name="t", question="q")["id"]
            v1 = F.save(d, plan(), F.preview(plan())["token"], project=pid); FB.save(d, v1, project=pid)
            parts = zipparts(PP.export3(d, P.get(d, pid)))
            self.assertNotIn(PP.HISTORY_SEMANTICS, parts["MANIFEST.json"]["required_semantics"]); self.assertFalse(set(PP.HISTORY_KEYS) & set(parts["plans.json"]))


class ListedDomainInverse(unittest.TestCase):
    P50 = staticmethod(lambda cash="50", day="2027-01-01": plan(cash=cash, receipts=[("R1", "0", day)]))

    def run_(self, vals, cap=10, cash="50", day="2027-01-01", lang="en"):
        calls = []
        def run(p):
            calls.append(1); return F.run(p)
        r = FI.inverse(self.P50(cash, day), "R1", "", "", cap, values=vals, run=run, lang=lang)
        return r, len(calls)

    def test_disclosed_controls(self):
        r, n = self.run_("0;6;12;18"); self.assertEqual((r["outcome"], r["threshold"], r["evaluated"], r["untested"], n), ("THRESHOLD_FOUND", "12", [0, 6, 12], [18], 3))
        self.assertEqual(r["schema"], FI.LIST_SCHEMA); self.assertTrue(r["tested"][0]["reused_baseline"])
        r, n = self.run_("0;6"); self.assertEqual((r["outcome"], r["evaluated"], r["untested"]), ("NO_SOLUTION", [0, 6], None))
        r, n = self.run_("0;6;12;18", cap=2); self.assertEqual((r["outcome"], r["reason"], r["evaluated"], r["untested"]), ("INCOMPLETE_AT_CAP", "CAP_REACHED", [0, 6], [12, 18]))
        self.assertNotIn("threshold", r)
        r, n = self.run_("12,0,6,12,18"); self.assertEqual((r["domain"]["values"], r["domain"]["submitted_count"], r["domain"]["duplicates_removed"], r["threshold"], n), ([0, 6, 12, 18], 5, [12], "12", 3))
        r, n = self.run_("0;6;12;18", cash="60"); self.assertEqual((r["outcome"], n), ("ALREADY_SATISFIED", 1))
        r, n = self.run_("0;6;12;18", day="2027-01-03"); self.assertEqual((r["outcome"], r["evaluated"]), ("NO_SOLUTION", [0, 6, 12, 18]))
        r, n = self.run_("6;12"); self.assertEqual((r["threshold"], r["reason"], n), ("12", None, 3))     # the zero-receipt baseline is still evaluated separately
        self.assertFalse(r["tested"][0]["reused_baseline"]); self.assertEqual(r["baseline"]["status"], "DOES_NOT_MEET")

    def test_invalid_domains_are_refused_before_any_computation(self):
        for vals, frag in (("0;-6", "negative"), ("0;6.5", "fractional"), ("", "empty"), ("0;x", "not a whole number"), ("0;６", "not a whole number")):
            r, n = self.run_(vals if vals else []); self.assertEqual((r["outcome"], r["reason"], n), ("INVALID_CANDIDATE", "INVALID_DOMAIN", 0)); self.assertIn(frag, r["detail"])
        r = FI.inverse(self.P50(), "R1", "0", "", 10, values="0;6"); self.assertEqual(r["reason"], "INVALID_DOMAIN")
        r, n = self.run_("0,6", lang="fr"); self.assertEqual((r["reason"], n), ("INVALID_DOMAIN", 0))                       # a French comma is a decimal sign: refused, not guessed
        r, n = self.run_("0;6;12", lang="fr"); self.assertEqual(r["threshold"], "12")
        r, n = self.run_(";".join(str(i) for i in range(1002))); self.assertEqual(r["reason"], "INVALID_DOMAIN")

    def test_saved_draft_carries_the_list_and_the_package_declares_it(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); pid = P.create(d, name="t", question="q")["id"]
            src = F.save(d, self.P50(), F.preview(self.P50())["token"], project=pid)
            res = FI.inverse(F.plan_body(src), "R1", "", "", 10, values="12;0;6;12;18"); ref = {"id": src["id"], "revision": 1}
            wp = FI.draft_plan(F.plan_body(src), ref, res)
            with self.assertRaises(DeltaRefusal):
                FI.save_draft(d, src, "R1", "", "", 10, target=None, value="12", inverse_token=FI.token(ref, res), preview_token=F.preview(wp)["token"], project=pid, context_states=[], values="0;6;12;18")   # another submission: stale token
            r_ = FI.save_draft(d, src, "R1", "", "", 10, target=None, value="12", inverse_token=FI.token(ref, res), preview_token=F.preview(wp)["token"], project=pid, context_states=[], values="12;0;6;12;18")
            body = F.plan_body(R.ResearchStore(d.root).history(r_["id"])[-1]); df = body["derived_from"]
            self.assertEqual((df["domain"]["kind"], df["domain"]["values"], df["evaluated"], df["not_evaluated"], df["threshold"], df["domain_semantics"]), ("LIST", [0, 6, 12, 18], [0, 6, 12], [18], "12", FI.LIST_SEMANTICS))
            for lang in ("en", "fr"):
                h = html.unescape(FV.derived_html(lang, body, F.run(body)))
                self.assertIn('data-derived-list="0;6;12;18"', h); self.assertIn('data-derived-threshold="12"', h); self.assertIn('data-derived-evaluated="0;6;12"', h); self.assertNotIn("data-derived-range", h)
            data = PP.export3(d, P.get(d, pid)); parts = zipparts(data)
            self.assertIn(PP.LIST_SEMANTICS, parts["MANIFEST.json"]["required_semantics"])
            ds = PP.verify3(data)["derived_searches"]; row = ds["rows"][0]
            self.assertEqual((ds["state"], row["state"], row["threshold"], row["evaluated"], row["domain"]["values"]), ("REPRODUCED", "REPRODUCED", "12", [0, 6, 12], [0, 6, 12, 18]))
            saved = PP.SEMANTICS_IMPLEMENTED
            try:
                PP.SEMANTICS_IMPLEMENTED = tuple(s for s in saved if s != PP.LIST_SEMANTICS)
                self.assertEqual(PP.verify3(data)["integrity"]["code"], "PACKAGE_SCHEMA_UNSUPPORTED")
            finally:
                PP.SEMANTICS_IMPLEMENTED = saved

    def test_page_shows_the_domain_before_running_and_keeps_the_list(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); pid = P.create(d, name="t", question="q")["id"]
            src = F.save(d, self.P50(), F.preview(self.P50())["token"], project=pid)
            q = {"pid": [pid], "plan": [src["id"]], "rcpt": ["R1"], "lo": [""], "hi": [""], "cap": ["2"], "vals": ["12;0;6;12;18"], "go": ["1"], "dv": ["1"]}
            for lang in ("en", "fr"):
                h = U(FV.v_inverse(d, lang, q, "c"))
                self.assertIn('data-domain-list="0;6;12;18"', h); self.assertIn('data-domain-counts="5:4:"', h); self.assertIn('data-domain-cap="2"', h); self.assertNotIn("data-outcome=", h)
                q2 = dict(q); q2.pop("dv"); h = U(FV.v_inverse(d, lang, q2, "c"))
                self.assertIn('data-outcome="INCOMPLETE_AT_CAP"', h); self.assertIn('data-untested-list="12;18"', h); self.assertIn('data-domain-evaluated="0;6"', h)
            h = U(FV.v_inverse(d, "en", dict(q, vals=["0;-6"]), "c")); self.assertIn('data-invalid-reason="INVALID_DOMAIN"', h)


def obligation_desk(tmp):
    """The R03-27 ZZXY-style fictional case: opening usable 40 (2026-12-31), 60 due 2027-01-02, no other 2027 flows."""
    o = PR.init(pathlib.Path(tmp) / "w"); d = K.Desk(o["desk"]); st = TV.store_for(d); TK = "ZZDR"
    case = dict(PR._case(TK, opening="40", obligation="0", ccy="USD", ev={"ob": [], "cash": None}),
                obligations=[{"key": "due", "kind": "scheduled", "label": {"en": "Payment due", "fr": "Paiement exigible"}, "opening_principal": "60", "schedule": {"2027": "60"}, "maturity": {"dates": {"2027": "2027-01-02"}, "status": "STATED"}, "basis": "fictional"}])
    case["entity"] = TK; case["unit"] = "USD units; shares"; case["accounts"][0]["opening"] = {"value": "40", "date": "2026-12-31"}
    case["shares"] = {"observations": [], "baseline": {"value": "100", "what": "fictional"}}
    spec = PR._spec(TK, case, ccy="USD", opening="40", inflow="0"); spec["unit"] = "USD units"; spec["spec_digest"] = T.spec_digest(spec)
    T.validate(spec, case); st.save_case(case); st.save(spec, thesis_id=f"{TK}-T1", note=PR.LABEL)
    return d, TK, case


def form(case, **rc):
    f = {k: "" for k in QV.FIELDS}
    f.update({"company": "ZZDR", "case": __import__("v9.delta.workspace", fromlist=["w"]).digest(case), "base": "ZZDR-T1.v1", "tpl": "OBLIGATION", "obl": "due|2027", "op": ">=", "thr": "0", "name": "Pay the 60 due 2027-01-02 (fictional)"})
    f.update(rc); return f


def rcp(i, amount, date="", when="DATE", occ="ASSUMED", origin="CUSTOMER_INPUT", ref="", note="fictional control"):
    return {f"rc_{i}_label": f"receipt {i} (fictional)", f"rc_{i}_amount": amount, f"rc_{i}_when": when, f"rc_{i}_date": date, f"rc_{i}_occ": occ, f"rc_{i}_origin": origin, f"rc_{i}_ref": ref, f"rc_{i}_note": note}


class DatedReceipts(unittest.TestCase):
    def check(self, d, tk, f):
        b = A.build(d, tk, f); self.assertEqual(b["problems"], []); T.validate(b["spec"], b["case"])
        ev = T.evaluate(b["spec"], b["case"], T.engine_assumptions(b["spec"])); c = ev["checkpoints"][0]
        return ev, c["dated"]

    def test_disclosed_controls_agree_with_the_plan_engine(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = obligation_desk(t)
            for rc, state, paid, unpaid, first in (({**rcp(1, "20", "2027-01-01")}, "PAID_WHEN_DUE", "60", "0", None),
                                                   ({**rcp(1, "20", "2027-01-03")}, "SHORT_WHEN_DUE", "40", "20", {"date": "2027-01-02", "amount": "20"}),
                                                   ({**rcp(1, "10", "2027-01-01"), **rcp(2, "10", "2027-01-03")}, "SHORT_WHEN_DUE", "50", "10", {"date": "2027-01-02", "amount": "10"}),
                                                   ({**rcp(1, "20", when="UNKNOWN")}, "UNRESOLVED_TIMING", "40", "20", None),
                                                   ({**rcp(1, "20", "2027-01-01", occ="CAPACITY")}, "SHORT_WHEN_DUE", "40", "20", {"date": "2027-01-02", "amount": "20"}),
                                                   ({**rcp(1, "20", "2027-01-02")}, "UNRESOLVED_SAME_DAY_ORDER", "40", "20", None)):
                ev, dc = self.check(d, tk, form(case, **rc))
                self.assertEqual((dc["state"], dc["paid_at_due"], dc["unpaid_at_due"], dc["first_unpaid"]), (state, paid, unpaid, first), rc)
                p = F.run(dc["plan"]); s0 = {x["order"]: x for x in [{"order": s_.get("order"), **next(o for o in s_["outcomes"]["obligations"] if o["id"] == "PAY")} for s_ in p["scenarios"]]}
                self.assertEqual(max(x["unpaid"] for x in s0.values()), unpaid)                     # the plan view of the same inputs agrees
                if state.startswith("UNRESOLVED"):
                    self.assertEqual(ev["status"], T.UNRESOLVED)
            ev, dc = self.check(d, tk, form(case, **rcp(1, "20", "2027-01-03")))
            self.assertEqual([(p_["period"], p_["holds"]) for p_ in ev["periods"]], [("2027", True), ("2027@2027-01-02", False)])   # end-of-horizon arithmetic holds; the on-time payment does not
            self.assertEqual((ev["status"], dc["end_cash"]), (T.FAILS, "20"))

    def test_server_validation(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = obligation_desk(t)
            for rc, code in ((rcp(1, "20", ""), "RECEIPT_DATE_MISSING"), (rcp(1, "20", "2027-01-03", when="UNKNOWN"), "RECEIPT_DATE_CONFLICT"), (rcp(1, "20", "2027-02-30"), "RECEIPT_DATE"),
                             (rcp(1, "20", "2028-01-03"), "RECEIPT_DATE"), (rcp(1, "-5", "2027-01-01"), "RECEIPT_AMOUNT"), (rcp(1, "x", "2027-01-01"), "RECEIPT_AMOUNT"),
                             (rcp(1, "20", "2027-01-01", origin="SOURCE", ref="CC-99@1"), "RECEIPT_SOURCE_MISSING"), (rcp(1, "20", "2027-01-01", origin="SOURCE"), "RECEIPT_SOURCE"),
                             (rcp(1, "20", "2027-01-01", origin="ASSUMPTION", note=""), "RECEIPT_NOTE"), (rcp(1, "20", "2027-01-01", occ="MAYBE"), "RECEIPT_OCCURRENCE")):
                b = A.build(d, tk, form(case, **rc)); self.assertIsNone(b["spec"], rc); self.assertIn(code, [p_["code"] for p_ in b["problems"]], rc)
                with self.assertRaises(DeltaRefusal):
                    A.save(d, tk, form(case, **rc))
            ok = A.build(d, tk, form(case, **rcp(1, "20", "2027-01-01")))["spec"]; bad = copy.deepcopy(ok); bad["checkpoints"][0]["receipts"][0]["date"] = None
            with self.assertRaises(DeltaRefusal):                                       # the engine refuses an unknown date that was not stated as unknown
                T.validate(bad, A.build(d, tk, form(case))["case"])

    def test_revision_keeps_the_original_and_the_page_reopens_with_the_dates(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = obligation_desk(t)
            r1 = A.save(d, tk, form(case, **rcp(1, "20", "2027-01-01")))
            f2 = form(case, **rcp(1, "20", "2027-01-03"), tid=r1["tid"], v=str(r1["version"])); r2 = A.save(d, tk, f2)
            st = TV.store_for(d); s1, s2 = st.get(r1["tid"], 1)["spec"], st.get(r1["tid"], 2)["spec"]
            self.assertEqual((s1["checkpoints"][0]["receipts"][0]["date"], s2["checkpoints"][0]["receipts"][0]["date"]), ("2027-01-01", "2027-01-03"))
            for lang in ("en", "fr"):
                h = html.unescape(QV.v_question(d, lang, {"company": [tk], "tid": [r1["tid"]], "v": ["1"]}, csrf="c").decode())
                self.assertIn('name="rc_1_date" value="2027-01-01"', h); self.assertIn('name="rc_1_note" value="fictional control"', h); self.assertIn('data-dated-state="PAID_WHEN_DUE"', h)
                q = {k: [v] for k, v in f2.items() if v}; q["company"] = [tk]
                h = html.unescape(QV.v_question(d, lang, dict(q, v=["1"]), csrf="c").decode())
                self.assertIn('data-rev-old="PAID_WHEN_DUE:0"', h); self.assertIn('data-rev-new="SHORT_WHEN_DUE:20"', h)
                h = html.unescape(TV.v_thesis(d, lang, tk, {"tid": [r1["tid"]], "v": ["2"]}, csrf="c").decode())
                self.assertIn('data-dated-first="2027-01-02:20"', h); self.assertIn('data-receipt-status="AFTER_DUE_DATE"', h); self.assertIn('data-period-end-arith="0"', h)
                h1 = html.unescape(TV.v_thesis(d, lang, tk, {"tid": [r1["tid"]], "v": ["1"]}, csrf="c").decode()); self.assertIn('data-dated-state="PAID_WHEN_DUE"', h1)

    def test_brief_carries_the_dated_trace(self):
        from v9.delta import research_brief as RB
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = obligation_desk(t)
            r1 = A.save(d, tk, form(case, **rcp(1, "10", "2027-01-01"), **rcp(2, "10", "2027-01-03"), **rcp(3, "20", "2027-01-01", occ="CAPACITY")))
            sp = TV.store_for(d).get(r1["tid"], 1)["spec"]; b = RB.compose(sp, TV.store_for(d).case(sp["case"]["digest"]), thesis_id=r1["tid"], thesis_version=1)
            c = {x["id"]: x for x in b["claims"]}
            self.assertEqual((c["payment_date"]["value"]["paid_at_due"], c["payment_date"]["value"]["unpaid_at_due"], c["payment_date"]["value"]["first_unpaid"]), ("50", "10", {"date": "2027-01-02", "amount": "10"}))
            self.assertIn("a later receipt does not make the payment on time", c["payment_date"]["en"]); self.assertIn("ne rend pas le paiement ponctuel", c["payment_date"]["fr"])
            self.assertIn("NOT_A_RECEIPT_CAPACITY", c["input-receipt-R3"]["en"]); self.assertIn("AFTER_DUE_DATE", c["input-receipt-R2"]["en"])

    def test_questions_without_receipts_are_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case = obligation_desk(t)
            b = A.build(d, tk, form(case)); self.assertNotIn("receipts", b["spec"]["checkpoints"][0]); self.assertNotIn("period_bounds", b["spec"]["checkpoints"][0])
            ev = T.evaluate(b["spec"], b["case"], T.engine_assumptions(b["spec"])); self.assertNotIn("dated", ev["checkpoints"][0]); self.assertEqual(ev["checkpoints"][0]["cash_at"], "-20")


if __name__ == "__main__":
    unittest.main()


class LanguageSwitchKeepsTheRequest(unittest.TestCase):
    """R0328-LANG-02: before R03-28 the language link of the inverse page dropped the receipt, bounds and run flag, and the question
    editor's link dropped the case, template and payment (only the global keys survived); a switch reset the request."""
    def test_page_scoped_keys(self):
        try:
            K.LANG_PATH.cur = "/project/funding/inverse"
            self.assertEqual(K.keep({"pid": ["PJ-1"], "plan": ["FP-1"], "rcpt": ["R1"], "lo": ["0"], "hi": ["20"], "vals": ["0;6"], "cap": ["3"], "go": ["1"]}),
                             {"pid": "PJ-1", "plan": "FP-1", "rcpt": "R1", "lo": "0", "hi": "20", "vals": "0;6", "cap": "3", "go": "1"})
            K.LANG_PATH.cur = "/question"
            kept = K.keep({"company": ["ZZXY"], "case": ["c"], "tpl": ["OBLIGATION"], "obl": ["due|2027"], "rc_1_date": ["2027-01-03"], "rc_1_when": ["DATE"], "rc_on": ["1"]})
            self.assertEqual(kept, {"company": "ZZXY", "case": "c", "tpl": "OBLIGATION", "obl": "due|2027", "rc_1_date": "2027-01-03", "rc_1_when": "DATE", "rc_on": "1"})
            K.LANG_PATH.cur = "/project/funding"
            self.assertNotIn("rcpt", K.keep({"rcpt": ["R1"]}))                                    # page-scoped: other pages are unchanged
        finally:
            K.LANG_PATH.cur = None
