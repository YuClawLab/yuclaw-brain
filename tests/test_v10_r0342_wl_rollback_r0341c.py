"""R03-42 worker wl (order §04, operation B): R03-41C (sealed 3dee21eb) as a rollback-check target. FICTIONAL data only.

On d27b25d2 `rollback-check --target R03-41C` was refused (ROLLBACK_TARGET), and no target was told about three record kinds whose reading
changed in R03-42 (observed with every sealed reader on throwaway copies: evidence_r0342_*/wl/ROLLBACK_B_R03_41C.json):
  - dated evidence citing a document with several recorded publication times (R03-42 wc: published=null + publications_recorded): R03-37C..R03-41C
    read only `published` and show AVAILABILITY_UNKNOWN;
  - a saved ETF return comparison where one ticker on one exchange carries two share classes (R03-42 WF-05): R03-35C..R03-41C show SAME_BASIS;
  - a funding-plan draft from a range search with a step (R0342-WE-STEP-DERIVED): R03-35C..R03-41C cannot show the page (int() of a decimal
    bound) or describe the search as step 1.
R03-41C's /controls refuses a lost or cut-short history as this build does, so the R03-40C /controls rows do not apply to it."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

from v9.delta import dated_evidence as DE, desk as K, etf as EF, events_view as EV, finverse as FI, fplan as F, prep as PRP, research as R, rollback as RB, rproject as P, srcindex as SI

ROOT = pathlib.Path(__file__).resolve().parents[1]
CUT = "2026-10-29"
QUOTE = "The sale of the mine was completed on October 20, 2026."
NB = " "


def st(v):
    return {"state": "STATED", "value": v, "quote": f"FICTIONAL {v}"}


def ro(ticker="ZZA", val="12.50", side="A", **kw):
    o = {"schema": EF.RETURN_OBS_SCHEMA, "side": side, "fund": {"ticker": ticker, "mic": "XTSE", "share_class": "units", "trading_currency": "CAD", "identity_basis": "DECLARED"},
         "value": {"raw": val, "read_from": "CELL"}, "interval": {"header": "1y", "months": 12}, "period_end": st("2026-09-30"), "measure": st("ANNUALIZED"), "price_nav": st("NAV"),
         "reinvestment": st("REINVESTED"), "fee_treatment": st("NET_OF_FEES"), "unit": st("percent"), "split": {"value": "NO_CORPORATE_ACTION_KNOWN"},
         "source": {"title": "FICTIONAL fund facts", "form": "FICTIONAL", "published": "2026-10-05", "doc_sha256": "0" * 64, "url": None}}
    for k, v in kw.items():
        o[k] = (o[k] | v) if k == "fund" else v
    return o


def plan(label):
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "currency": "USD", "money_unit": "USD millions", "share_unit": "shares", "share_class": "common", "entity": "ZZ (FICTIONAL)", "opening_shares": "1000", "horizon_end": "2027-12-31", "label": label,
            "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "15", "entity": "ZZ (FICTIONAL)", "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "PAY", "date": "2027-03-01", "amount": "20.37", "use": "debt", "entity": "ZZ (FICTIONAL)", "label": "Payment", "origin": "ASSUMPTION"}],
            "receipts": [{"id": "REC", "date": "2027-02-01", "amount": "0.2", "entity": "ZZ (FICTIONAL)", "timing": "CONFIRMED", "pool": "ops", "permitted_uses": "ANY", "label": "Receipt", "origin": "ASSUMPTION"}],
            "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"}}


class Workspace:
    """A research-preparation workspace with a project at cutoff 2026-10-29 (the R03-42 wc / we / wf fixtures, saved with the routes' own bodies)."""
    def __init__(self, root):
        self.ws = pathlib.Path(root) / "ws"; PRP.init(self.ws, label="wl (fictional)"); self.d = K.Desk(self.ws / "desk")
        self.pid = P.create(self.d, name="wl (fictional)", question="?", cutoff=CUT)["id"]; self.n = 0

    def de(self, times):
        self.n += 1; f = self.ws.parent / f"doc{self.n}.html"; f.write_text(f"<html><body><p>FICTIONAL {self.n}. {QUOTE}</p></body></html>")
        sha = PRP.add_document(self.ws, f, ticker="ZED", name="Zed (FICTIONAL)", url=f"fictional:wl/{self.n}", published=times[0], retrieved="2026-12-01T00:00:00Z", title="FICTIONAL", form="FICTIONAL")["sha256"]
        if len(times) > 1:                                                    # a second recorded publication time of the same bytes (as the wc test does)
            ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text()); p0 = idx["documents"][sha]["publication"][0]
            idx["documents"][sha]["publication"] += [dict(p0, source_id=f'{p0["source_id"]}:{i}', published_at=x) for i, x in enumerate(times[1:], 2)]; ip.write_text(json.dumps(idx, sort_keys=True))
        q = {"pid": self.pid, "kind": "EVENT", "subject": "Zed (FICTIONAL)", "title": "Mine sale", "role_1": "COMPLETED", "doc_1": sha, "quote_1": QUOTE, "date_1": "2026-10-20"}
        b = EV.build(self.d, {k: [v] for k, v in q.items()}, CUT)
        return R.ResearchStore(self.d.root).save("NOTE", dict(b, project=self.pid, result=DE.evaluate(b)), name="Mine sale (FICTIONAL)")["id"]

    def etf(self, a, b, *, rule=True):
        res = EF.compare_returns(a, b, class_conflict_rule=rule)               # rule=False: the result a build before R03-42 saved
        body = {"schema": EF.RETURN_CMP_SCHEMA, "project": self.pid, "a": a, "b": b, "result": res, "research_preparation": None, "not_claimed": []}
        return R.ResearchStore(self.d.root).save("NOTE", body, name="ETF return comparison (FICTIONAL)")["id"]

    def draft(self, lo, hi, step):
        base = plan(f"wl {lo}-{hi}-{step} (FICTIONAL)"); src = F.save(self.d, base, F.preview(base)["token"], project=self.pid, name=base["label"])
        res = FI.inverse(F.plan_body(src), "REC", lo, hi, "20", step=step); p2 = FI.draft_plan(F.plan_body(src), src, res)
        return F.save(self.d, p2, F.preview(p2)["token"], project=self.pid, name=p2["label"])["id"]


def rows(ws, target):
    return {x["id"]: (x["outcome"], x["why"], x["detail"]) for x in RB.check(ws, target)["records"]}


class Target(unittest.TestCase):
    def test_r0341c_is_a_known_target_with_its_sealed_identity(self):
        tg = RB.TARGETS["R03-41C"]                                            # d27b25d2: KeyError (and the CLI refused with ROLLBACK_TARGET)
        self.assertEqual((tg["candidate"], tg["commit"], tg["wheel_sha256"]), ("R03-41C_3dee21eb05ed", "3dee21eb05eda6f07629acc822aae4d249ee3d77", "543acb13cc39236ac3007a505ec2988f2694f01698db5aa0d4dae82c28919c97"))
        h = subprocess.run([sys.executable, "-B", "-m", "v9.delta", "rollback-check", "--help"], capture_output=True, text=True, cwd=ROOT).stdout
        self.assertIn("R03-40C or R03-41C", " ".join(h.split()))


class RecordKinds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); w = cls.w = Workspace(cls.tmp.name)
        cls.ids = {"agree": w.de(["2026-10-25", "2026-10-26"]), "split": w.de(["2026-10-25", "2026-11-02"]), "one": w.de(["2026-10-25"]), "offset": w.de(["2026-10-20T20:00:00-05:00"]),
                   "etf42": w.etf(ro(), ro("ZZA", "10.25", "B", fund={"share_class": "Advisor units"})), "etf41": w.etf(ro(), ro("ZZA", "10.25", "B", fund={"share_class": "Advisor units"}), rule=False),
                   "etf_other": w.etf(ro(), ro("ZZB", "10.25", "B")), "etf_case": w.etf(ro(), ro("ZZA", "10.25", "B", fund={"share_class": "Units"})),
                   "step_dec": w.draft("4.5", "6", "0.25"), "step_whole": w.draft("0", "10", "2"), "range": w.draft("0", "10", None)}

    @property
    def r41(self):
        return rows(self.w.ws, "R03-41C")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_dated_evidence_with_several_publication_times(self):
        o, why, d = self.r41[self.ids["agree"]]
        self.assertEqual((o, why), ("DIFFERENT_RESULT", "DATED_EVIDENCE_PUBLICATIONS_NOT_READ"))
        self.assertEqual((d["current"], d["target"]), ({"at_cutoff": "OBSERVED", "all_documents": "OBSERVED"}, {"at_cutoff": "AVAILABILITY_UNKNOWN", "all_documents": "AVAILABILITY_UNKNOWN"}))
        self.assertEqual(self.r41[self.ids["split"]][2]["current"], {"at_cutoff": "AVAILABILITY_UNKNOWN", "all_documents": "OBSERVED"})   # differs over all documents
        self.assertNotIn(self.ids["one"], self.r41); self.assertNotIn(self.ids["offset"], self.r41)                 # one time (an offset kept beside the UTC value): same reading

    def test_etf_comparison_one_listing_two_classes(self):
        self.assertEqual(self.r41[self.ids["etf42"]][:2], ("DIFFERENT_RESULT", "ETF_CLASS_RULE_NOT_APPLIED"))
        self.assertEqual(self.r41[self.ids["etf41"]][:2], ("DIFFERENT_RESULT", "ETF_CLASS_RULE_NOT_APPLIED_SAVED_SAME"))     # saved before the upgrade: R03-41C says reproduced
        d = self.r41[self.ids["etf42"]][2]
        self.assertEqual((d["current"]["state"], d["current"]["incompatible"], d["target"]["state"], d["target"]["difference_pp"]), ("INCOMPATIBLE", ["SAME_LISTING_CLASS_CONFLICT"], "SAME_BASIS", "2.25"))
        self.assertNotIn(self.ids["etf_other"], self.r41); self.assertNotIn(self.ids["etf_case"], self.r41)

    def test_plan_draft_from_a_stepped_range_search(self):
        self.assertEqual(self.r41[self.ids["step_dec"]][:2], ("REFUSED", "FUNDING_PLAN_STEP_RANGE_FAILS"))
        o, why, d = self.r41[self.ids["step_whole"]]; self.assertEqual((o, why, d["current"], d["target"]), ("DIFFERENT_RESULT", "FUNDING_PLAN_STEP_SHOWN_AS_ONE", "2", "1"))
        self.assertNotIn(self.ids["range"], self.r41)

    def test_older_targets_by_their_readers(self):
        r21, r35, r40 = rows(self.w.ws, "R03-21F"), rows(self.w.ws, "R03-35C"), rows(self.w.ws, "R03-40C")
        self.assertEqual(r21[self.ids["agree"]][:2], ("SILENTLY_IGNORED", "DATED_EVIDENCE_NO_READER"))     # IR42-303: no reader: silently ignored, listed
        self.assertEqual(r35[self.ids["agree"]][:2], ("SILENTLY_IGNORED", "DATED_EVIDENCE_NO_READER"))
        self.assertEqual(r40[self.ids["agree"]][1], "DATED_EVIDENCE_PUBLICATIONS_NOT_READ")
        self.assertEqual(r21[self.ids["etf42"]][:2], ("SILENTLY_IGNORED", "ETF_RETURNS_NO_READER")); self.assertEqual(r35[self.ids["etf42"]][1], "ETF_CLASS_RULE_NOT_APPLIED")
        self.assertEqual(r21[self.ids["step_dec"]][1], "FUNDING_PLAN_SEMANTICS_NOT_READ")            # already refused for its semantics: one row only
        self.assertEqual(r35[self.ids["step_dec"]][1], "FUNDING_PLAN_STEP_RANGE_FAILS")

    def test_text_en_fr_and_exit_codes(self):
        res = RB.check(self.w.ws, "R03-41C"); en, fr = RB.text(res, "en"), RB.text(res, "fr")
        self.assertIn("reads only a single publication time", en); self.assertIn(f"plusieurs heures de publication enregistrées{NB}; R03-41C ne lit qu’une seule heure", fr)
        self.assertIn("à la date limite", fr); self.assertIn("écart 2,25", fr); self.assertIn("un pas de 0,25", fr); self.assertIn("step of 0.25", en)
        for x in res["records"]:
            self.assertIn(x["why"], RB.T["fr"]); self.assertIn(x["why"], RB.T["en"])
        run = lambda ws: subprocess.run([sys.executable, "-B", "-m", "v9.delta", "rollback-check", "--workspace", str(ws), "--target", "R03-41C", "--json"], capture_output=True, text=True, cwd=ROOT)   # noqa: E731
        r = run(self.w.ws); self.assertEqual((r.returncode, json.loads(r.stdout)["verdict"]), (4, "UNSAFE"))
        with tempfile.TemporaryDirectory() as t:
            n = Workspace(t); n.de(["2026-10-25"]); n.etf(ro(), ro("ZZB", "10.25", "B")); n.draft("0", "10", None)
            # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
            # every other record of this workspace still reads the same in R03-41C (no other row).
            r = run(n.ws); d_ = json.loads(r.stdout)
            self.assertEqual((r.returncode, d_["verdict"], [x["why"] for x in d_["records"]]), (4, "UNSAFE", ["RESEARCH_FORMAT_NOT_READ"]))


class Histories(unittest.TestCase):
    def test_r0341c_refuses_lost_and_cut_short_histories_on_controls_too(self):
        import copy
        from v9.delta import changes as CH, practice as PR, thesis_view as TV
        with tempfile.TemporaryDirectory() as t:
            ws = pathlib.Path(t) / "ws"; PR.init(ws); d = K.Desk(ws / "desk"); ts = TV.store_for(d); v1 = ts.get("ZZNR-T1")
            c2 = copy.deepcopy(ts.case(v1["spec"]["case"]["digest"])); c2["version"] = 2; CH.intake(d.root, "ZZNR-T1", c2, note="fictional"); b = ts.path.read_bytes()
            ts.path.write_bytes(b.split(b"\n")[0] + b"\n")                                    # an older, shorter copy put back
            self.assertEqual(RB.check(ws, "R03-41C")["verdict"], "NO_KNOWN_DIFFERENCE")       # d27b25d2: refused (unknown target)
            self.assertEqual([x["why"] for x in RB.check(ws, "R03-40C")["records"] if x["kind"] == "HISTORY"], ["HISTORY_COUNTED_ON_CONTROLS_THESES"])
            ts.path.unlink()
            self.assertEqual(RB.check(ws, "R03-41C")["verdict"], "NO_KNOWN_DIFFERENCE")
            self.assertIn("HISTORY_READ_AS_EMPTY", [x["why"] for x in RB.check(ws, "R03-39C")["records"]])


if __name__ == "__main__":
    unittest.main()
