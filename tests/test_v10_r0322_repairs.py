"""R03-22 repairs of gaps the section 5-7 clause exercise reproduced on R03-21F (worker-derived cases; fictional data only):
A01.04 typed event chronology on financing actions (semantics/3), A04.02 cash-per-diluted-share reachable from the guided question
controls, A03.02 checkpoint comparison of funding plans with the cited source version before/after. A01.02 and A11.03 are asserted in
tests/test_v10_r0322_clauses.py."""
import copy
import pathlib
import re
import tempfile
import unittest

from v9.delta import authoring as A, citectx as CX, desk as K, fplan as F, funding_view as FV, practice as PR, question_view as QV, research as R, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

E = "ZZ Fixture Co"


def plan(chron, kind="EQUITY", date="2027-01-10", timing="CONFIRMED"):
    a = {"id": "Q1", "kind": kind, "date": date, "entity": E, "label": "Q1", "origin": "ASSUMPTION", "use": "debt", "timing": timing, "fee": {"amount": "0"}, "pool": "ops", "permitted_uses": "ANY", "gross": "20", "price": "2", "share_class": "common", "chronology": chron}
    if kind == "DRAW":
        a.update(facility="FD"); a.pop("price")
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V3, "fictional": True, "label": "chronology (fictional)", "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common", "entity": E, "opening_shares": "1000",
            "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": "0", "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [], "receipts": [], "facilities": [{"id": "FD", "kind": "NON_REVOLVING", "capacity": "40", "outstanding": "0", "origin": "ASSUMPTION"}], "instruments": [], "actions": [a], "ordering": {"same_day": "UNKNOWN"}}


def ev(e, d, basis="ASSUMED"):
    return {"event": e, "date": d, "basis": basis}


class Chronology(unittest.TestCase):
    def test_distinct_events_are_kept_and_shown(self):
        p = plan([ev("ANNOUNCEMENT", "2027-01-02"), ev("PRICING", "2027-01-05"), ev("CLOSING", "2027-01-10"), ev("EXPIRY", "2027-06-30")])
        r = F.run(p); x = r["chronology"][0]
        self.assertEqual([e_["event"] for e_ in x["events"]], ["ANNOUNCEMENT", "PRICING", "CLOSING", "EXPIRY"]); self.assertEqual(x["settlement_date"], "2027-01-10")
        self.assertFalse(x["settlement_evidenced"])                                                      # typed dates are assumptions until evidenced
        self.assertTrue(any("not evidenced by a source" in l_ for l_ in r["claim"]["limits"]))
        for lang, words in (("en", ("announced 2027-01-02", "priced 2027-01-05", "closed 2027-01-10", "Event chronology")), ("fr", ("annoncé 2027-01-02", "prix fixé 2027-01-05", "clôturé 2027-01-10", "Chronologie des événements"))):
            h = FV.chronology_html(p, lang)
            for w_ in words:
                self.assertIn(w_, h)

    def test_announced_or_priced_only_never_becomes_a_closing(self):
        r = F.run(plan([ev("ANNOUNCEMENT", "2027-01-02"), ev("PRICING", "2027-01-05")], timing="EXPECTED_ON_OR_ABOUT"))
        x = r["chronology"][0]; self.assertIn("announced or priced only", x["note"])
        self.assertTrue(any(k["reason"] == "EXPECTED_CLOSE_NOT_CONFIRMED" for k in r["kept_out"]))       # forecast cash stays out until settlement is dated/confirmed

    def test_impossible_chronologies_are_refused(self):
        cases = {"order": [ev("PRICING", "2027-01-06"), ev("ANNOUNCEMENT", "2027-01-07")], "cash date": [ev("CLOSING", "2027-01-11")],
                 "exercise after expiry": [ev("EXERCISE", "2027-01-10"), ev("EXPIRY", "2027-01-09")], "duplicate": [ev("CLOSING", "2027-01-10"), ev("CLOSING", "2027-01-10")],
                 "unknown event": [ev("RUMOUR", "2027-01-01")], "bad date": [ev("CLOSING", "10/01/2027")], "source without ref": [ev("CLOSING", "2027-01-10", "SOURCE")]}
        for why, ch in cases.items():
            with self.assertRaises(DeltaRefusal, msg=why):
                F.validate(plan(ch))
        with self.assertRaises(DeltaRefusal):
            F.validate(plan([ev("EXERCISE", "2027-01-10")], kind="DRAW"))                              # exercise/expiry are not draw events
        p = plan([ev("CLOSING", "2027-01-10")]); p["semantics"] = F.SEMANTICS
        with self.assertRaises(DeltaRefusal) as cm:
            F.validate(p)
        self.assertEqual(cm.exception.code, "FPLAN_SEMANTICS")

    def test_editor_round_trip_and_french_refusal(self):
        q = {"fp_label": ["c"], "fp_unit": ["USD"], "fp_entity": [E], "fp_ac_1_id": ["Q1"], "fp_ac_1_kind": ["EQUITY"], "fp_ac_1_date": ["2027-01-10"], "fp_ac_1_amount": ["20"], "fp_ac_1_price": ["2"],
             "fp_ac_1_evann": ["2027-01-02"], "fp_ac_1_evcls": ["2027-01-10"]}
        p = FV.plan_from_form(q, "en"); self.assertEqual((p["semantics"], [e_["event"] for e_ in p["actions"][0]["chronology"]]), (F.SEMANTICS_V4, ["ANNOUNCEMENT", "CLOSING"]))   # R03-32: a new form draft is semantics/4 (semantics/3 rules + exact contract)
        self.assertTrue(F.has_v3_rules(p))
        f = FV.plan_to_form(p, "fr"); self.assertEqual((f["fp_ac_1_evann"], f["fp_ac_1_evcls"]), ("2027-01-02", "2027-01-10"))
        page = FV.editor("fr", "PRJ-1", f); self.assertIn("Clôturé le", page); self.assertIn('type="date" name="fp_ac_1_evcls"', page)
        q["fp_ac_1_evcls"] = ["2027-01-11"]
        with self.assertRaises(DeltaRefusal) as cm:
            F.validate(FV.plan_from_form(q, "fr"))
        self.assertIn("la date de trésorerie est la date de règlement", FV.refusal(cm.exception, "fr"))


class PerShareQuestion(unittest.TestCase):
    def test_guided_controls_author_the_cash_per_diluted_share_question(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); dg = A.eligibility(d, "ZZNR", None)["eligible"][0]["digest"]
            q = {"company": ["ZZNR"], "tpl": ["PER_SHARE"], "case": [dg], "base": ["ZZNR-T1.v1"], "through": ["2027"], "from": ["2027"], "op": [">="], "thr": ["0.25"], "name": ["per share (fictional)"]}
            for lang, words in (("en", ("Cash per diluted share", "divided by the scenario's own period-end diluted shares", "CAD per share")), ("fr", ("Trésorerie par action diluée", "divisée par les actions diluées", "CAD par action"))):
                # R03-52 xj (R0352-XJ-FRPOINT-01): the French page reads the typed floor by the French rule (decimal comma), like the funding editor
                h = __import__("html").unescape(QV.v_question(d, lang, dict(q, thr=["0,25"]) if lang == "fr" else q, csrf="c").decode())
                for w_ in words:
                    self.assertIn(w_, h)
                self.assertNotIn("CAD millions", re.findall(r"holds · [^<]*|tient · [^<]*", h)[0] if re.findall(r"holds · [^<]*|tient · [^<]*", h) else "")
            b = A.build(d, "ZZNR", {k: v[0] for k, v in q.items()}); self.assertEqual((b["spec"]["template"], b["spec"]["share_basis"]), ("cash_per_share", "scenario_period_end")); self.assertEqual(A.check(b["spec"], b["case"]), [])
            loc = QV.save_post(d, {k: v[0] for k, v in q.items()})
            tid = re.search(r"tid=([^&]+)", loc).group(1); self.assertEqual(TV.store_for(d).get(tid)["spec"]["template"], "cash_per_share")


if __name__ == "__main__":
    unittest.main()
