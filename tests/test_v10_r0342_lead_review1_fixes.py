"""R03-42 lead: fixes for internal review set 1 (lead/review/INTERNAL_REVIEW_SET1_R03_42.json; internal (Claude), not independent).
Each test fails on 8234d7e6 (the merged worker code) and passes after the fix. FICTIONAL data only.
IR42-01 a definite shortfall was shown as UNKNOWN_INPUT whenever ANY kept-out item had an unknown date (an undated repayment, a 0.01 receipt
        against a 6 shortfall, a capex-only receipt). Only cash IN that may pay the use and could cover the unpaid amount decides it now.
IR42-02 the cutoff audit read a bare-date citation as its first instant: a citation dated only by the cutoff's own day (or inside the
        cutoff's minute) audited CLEAN. A citation not established at or before the cutoff is flagged (as eligibility() says UNKNOWN).
IR42-03 a document with several recorded publication times lost its date guard: a forward-looking 'will be completed' became OBSERVED.
IR42-04 a return comparison saved before WF-05 reopened as 'different result' (read as altered data); it is now named as a later rule.
IR42-05 a duplicate document intake reported 'not recorded' while it renamed the issuer, registered a ticker and wrote a second copy.
IR42-06/07 French separators in two new lines use a no-break space before ':' and ';'."""
import copy
import json
import pathlib
import tempfile
import unittest

from v9.delta import chronology as CH, dated_evidence as DE, desk as K, etf as EF, events_view as EV, fcontrol as FC, fplan as F, prep as PRP, research as R, rproject as P, srcindex as SI
from v9.delta import financing_view as FV, source_chrono as SC
from test_v10_r0342_wd_controlling import CASES, E, FAC, base, d, ob, pool, rc
from test_v10_r0342_wf_returns import ro

NB = " "


class TimingDecides(unittest.TestCase):                                   # IR42-01
    def cls(self, p):
        r = F.run(copy.deepcopy(p)); c = FC.controlling(r, p); return c["classification"], [x["code"] for x in c["controls"]]

    def test_only_cash_in_that_could_pay_makes_the_shortfall_unknown(self):
        op = {"as_of": d(1), "pools": [pool("ops", "4")]}
        tiny = base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RU", 4, "0.01", timing="UNKNOWN")])
        capex = base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RX", 4, "50", ["capex"], timing="UNKNOWN")])
        repay = base(opening=op, facilities=[dict(FAC, outstanding="10")], obligations=[ob("P10", 6, "10")],
                     actions=[{"id": "RPU", "kind": "REPAY", "facility": "F", "amount": "5", "date": None, "use": "debt", "entity": E, "label": "Repay 5", "origin": "ASSUMPTION"}])
        enough = base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RE", 4, "6", timing="UNKNOWN")])
        # R03-42 IR42-401..408 supersede IR42-01: no "cannot cure" proof is claimed; ANY undated item leaves the answer to timing (conservative)
        for p_ in (tiny, capex, repay):
            k, codes = self.cls(p_); self.assertEqual(k, "UNKNOWN_INPUT"); self.assertIn("TIMING_DECIDES", codes); self.assertNotIn("UNDATED_INFLOW_CANNOT_CURE", codes)
        self.assertIn("ITEM_NOT_RUN", self.cls(repay)[1]); self.assertNotIn("INFLOW_NOT_RUN", self.cls(repay)[1])   # still labelled: a repayment is not cash in
        k, codes = self.cls(enough); self.assertEqual(k, "UNKNOWN_INPUT"); self.assertIn("TIMING_DECIDES", codes)
        self.assertEqual(self.cls(CASES["undated_draw"])[0], "UNKNOWN_INPUT")                 # the worker's case (draw 20 against 6 unpaid) is unchanged

    def test_words_en_fr(self):
        op = {"as_of": d(1), "pools": [pool("ops", "4")]}
        p = base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RU", 4, "0.01", timing="UNKNOWN")])
        from v9.delta import funding_view as FUV
        en = FUV.result_html("en", F.run(copy.deepcopy(p)), p); fr = FUV.result_html("fr", F.run(copy.deepcopy(p)), p)
        self.assertIn("Whether P10 is paid may depend on when RU happens, which is not known", en)          # IR42-401..408 wording
        self.assertIn("Le paiement de P10 peut dépendre de la date de RU, qui n’est pas connue", fr.replace("&#x27;", "'").replace("&#x2019;", "’"))


class CutoffAudit(unittest.TestCase):                                     # IR42-02
    def test_citation_not_established_before_the_cutoff_is_flagged(self):
        for cut, av in (("2026-10-29T12:00:00Z", "2026-10-29"), ("2026-10-29T12:00:30Z", "2026-10-29T12:00Z"), ("2026-10-29T12:00:00-05:00", "2026-10-29")):
            self.assertEqual(CH.case_cutoff_audit({"information_cutoff": cut, "x": {"available_at": av}})["status"], "CITES_AFTER_CUTOFF", (cut, av))
            self.assertEqual(SC.eligibility(cutoff=cut, published=av)["state"], "AVAILABILITY_UNKNOWN")
        for cut, av in (("2026-10-29", "2026-10-29"), ("2026-10-29", "2026-10-29T23:59:59Z"), ("2026-10-29T12:00:00Z", "2026-10-28"), ("2026-10-29T12:00:30Z", "2026-10-29T12:00:30Z")):
            self.assertEqual(CH.case_cutoff_audit({"information_cutoff": cut, "x": {"available_at": av}})["status"], "CLEAN", (cut, av))
        self.assertEqual(CH.case_cutoff_audit({"information_cutoff": "2026-10-29T23:59:59Z", "x": {"available_at": "2026-10-29T23:59:59.5Z"}})["status"], "CITES_AFTER_CUTOFF")


class ForwardLookingWithSeveralTimes(unittest.TestCase):                  # IR42-03
    QUOTE = "The sale of the mine will be completed on November 20, 2026."

    def outcome(self, times):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); ws = t / "ws"; PRP.init(ws, label="lead (fictional)"); f = t / "fwd.html"; f.write_text(f"<html><body><p>FICTIONAL. {self.QUOTE}</p></body></html>")
            sha = PRP.add_document(ws, f, ticker="ZED", name="Zed (FICTIONAL)", url="fictional:lead/fwd", published=times[0], retrieved="2026-12-01T00:00:00Z", title="FICTIONAL", form="FICTIONAL")["sha256"]
            ip = SI.index_path(ws / "desk"); idx = json.loads(ip.read_text()); p0 = idx["documents"][sha]["publication"][0]
            for i, x in enumerate(times[1:], 2):
                idx["documents"][sha]["publication"].append(dict(p0, source_id=f'{p0["source_id"]}:{i}', published_at=x))
            ip.write_text(json.dumps(idx, sort_keys=True))
            dk = K.Desk(ws / "desk"); pid = P.create(dk, name="lead (fictional)", question="?", cutoff="2026-12-31")["id"]
            q = {"pid": pid, "kind": "EVENT", "subject": "Zed (FICTIONAL)", "title": "Mine sale", "role_1": "COMPLETED", "doc_1": sha, "quote_1": self.QUOTE, "date_1": "2026-11-20"}
            r = DE.evaluate(EV.build(dk, {k: [v] for k, v in q.items()}, "2026-12-31"))
            return r["at_cutoff"]["outcome"], r["all_documents"]["outcome"]

    def test_a_statement_about_a_later_date_is_never_an_observation(self):
        for times in (["2026-10-01"], ["2026-10-01", "2026-10-02"], ["2026-10-01", "2026-10-01T12:00:00Z"], ["2026-10-02", "2026-10-01"]):
            self.assertEqual(self.outcome(times), ("NOT_EVIDENCED", "NOT_EVIDENCED"), times)


class ReturnComparisonLaterRule(unittest.TestCase):                       # IR42-04
    def test_saved_before_wf05_is_named_as_a_later_rule(self):
        a, b = ro(), ro("ZZA", "10.25", fund={"share_class": "Advisor units"})
        old = EF.compare_returns(a, b, class_conflict_rule=False)
        self.assertEqual((old["state"], old["result_digest"]), ("SAME_BASIS", "700a97ef380f241e5445ec246518d0396a62ca87d832f0a7eb11e78d99cbf8ee"))   # the R03-41C digest
        rp = EF.reproduce_returns({"a": a, "b": b, "result": old})
        self.assertEqual((rp["state"], rp["rules"], rp["again"]["state"]), ("RECOMPUTED_UNDER_LATER_RULE", [{"code": "SAME_LISTING_CLASS_CONFLICT", "since": "R03-42 WF-05"}], "INCOMPATIBLE"))
        self.assertEqual(EF.reproduce_returns({"a": a, "b": b, "result": rp["again"]})["state"], "REPRODUCED")
        bad = dict(old, result_digest="0" * 64)
        self.assertEqual(EF.reproduce_returns({"a": a, "b": b, "result": bad})["state"], "NOT_REPRODUCED")


class DuplicateIntakeWritesNothing(unittest.TestCase):                    # IR42-05
    def test_duplicate_changes_no_issuer_ticker_or_file(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); ws = t / "ws"; PRP.init(ws, label="lead (fictional)"); f = t / "same.html"; f.write_text("<html><body><p>FICTIONAL same</p></body></html>")
            a = PRP.add_document(ws, f, ticker="ZED", name="Zed Co (FICTIONAL)", url="fictional:a", published="2026-10-01", retrieved="2026-12-01T00:00:00Z", title="F", form="F")
            snap = {p.relative_to(ws): p.read_bytes() for p in ws.rglob("*") if p.is_file()}
            b = PRP.add_document(ws, f, ticker="QQQX", name="Other Co (FICTIONAL)", url="fictional:b", published="2026-10-05", retrieved="2026-12-02T00:00:00Z", title="F", form="F")
            self.assertEqual({p.relative_to(ws): p.read_bytes() for p in ws.rglob("*") if p.is_file()}, snap)
            self.assertEqual((b["duplicate"], b["written"], b["ticker"], b["issuer"], b["path"]), (True, False, "ZED", "Zed Co (FICTIONAL)", a["path"]))
            self.assertEqual(b["not_recorded"], {"url": "fictional:b", "published_at": "2026-10-05", "ticker": "QQQX", "issuer": "Other Co (FICTIONAL)"})


class FrenchSeparators(unittest.TestCase):                                # IR42-06 / IR42-07
    def test_disagreement_line(self):
        h = FV.received_runs_html("fr", [{"kind": "SOURCE_REVISION", "record": "NOTE-1@1", "state": "NOT_REPRODUCED", "disagreements": [
            {"key": "k1", "child": "FP-1@2", "item": "P1", "stated": "10", "carried": "12"}, {"key": "k2", "child": "FP-1@2", "item": "P2", "stated": "1", "carried": "2"}]}])
        self.assertIn(f"FP-1@2 P1{NB}: l’enregistrement indique 10", h); self.assertIn(f"contient 12{NB}; k2", h); self.assertNotIn(" ; k2", h)

    def test_fork_refused_list_source(self):
        src = pathlib.Path(__import__("v9.delta.fork_view", fromlist=["x"]).__file__).read_text()
        self.assertIn('why = (f"{chr(0xa0)}; " if lang == "fr" else "; ").join(', src)


if __name__ == "__main__":
    unittest.main()
