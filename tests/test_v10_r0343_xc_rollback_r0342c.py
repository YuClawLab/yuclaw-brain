"""R03-43 worker xc (follow-up, operation B): R03-42C (sealed 4cfc2a72) as a rollback-check target. FICTIONAL data only.

On 933c6f51 `rollback-check --target R03-42C` was refused (ROLLBACK_TARGET). R03-42C reads the R03-42 kinds as this build does, but four R03-43
record kinds differ (observed with the installed R03-42C reader on throwaway copies: evidence_r0343_*/xc/r0342c/ROLLBACK_B_R03_42C.json):
  - its funding list calculates every plan of a project, so a plan it refuses (e.g. semantics/5) refuses /project/funding for the other plans (xb);
  - it does not know the 'Dated answer' sheet of a workbook export: each text cell is an unsupported addition on every return (R0343-XW-03);
  - a workbook export recorded without the currency/scale check is previewed and saved as is (R0343-XW-01: refused here at return);
  - a received project package with drafts16.json removed with its manifest entry replays SELF_CONSISTENT (xe: refused here).
The checkpoint quotation_not_declared entry and the migrated plan's receipt currency / migration.fx_not_converted read the same (no row)."""
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

from v9.delta import desk as K, fplan as F, paycal as PC, pcheck as CK, ppackage as PP, practice as PR, research as R, rollback as RB, rproject as P, wb_return as WR

ROOT = pathlib.Path(__file__).resolve().parents[1]
MAP = {"IN_OC_2027": {"item": "receipt", "field": "amount"}}
NB = " "


def plan(label, **kw):
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "currency": "USD", "money_unit": "USD millions", "share_unit": "shares", "share_class": "common", "entity": "ZZ (FICTIONAL)", "opening_shares": "1000",
            "horizon_end": "2027-12-31", "label": label, "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "15", "entity": "ZZ (FICTIONAL)", "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "PAY", "date": "2027-03-01", "amount": "20.37", "use": "debt", "entity": "ZZ (FICTIONAL)", "label": "Payment", "origin": "ASSUMPTION"}],
            "receipts": [{"id": "REC", "date": "2027-02-01", "amount": "0.2", "entity": "ZZ (FICTIONAL)", "timing": "CONFIRMED", "pool": "ops", "permitted_uses": "ANY", "label": "Receipt", "origin": "ASSUMPTION"}],
            "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"}} | kw


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.ws = pathlib.Path(self.tmp.name) / "ws"; PR.init(self.ws); self.d = K.Desk(self.ws / "desk"); self.st = R.ResearchStore(self.d.root)

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self, target="R03-42C"):
        return RB.check(self.ws, target)

    def wb_project(self, ccy):
        pj = P.create(self.d, name="wb (fictional)", question="q"); pj = P.add_member(self.d, pj, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})
        sc = PC.save(self.d, dict(PR.calendar_period_payment(ccy), schema=PC.SCHEMA_EXACT), project=pj["id"], name="cal"); pj = P.add_member(self.d, pj, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]})
        return pj, sc


class Target(Base):
    def test_r0342c_is_a_target_with_its_sealed_identity(self):
        t = RB.TARGETS["R03-42C"]                                              # 933c6f51: KeyError / ROLLBACK_TARGET
        self.assertEqual((t["candidate"], t["commit"][:8], t["wheel_sha256"][:8]), ("R03-42C_4cfc2a728d0d", "4cfc2a72", "f641550f"))
        self.assertEqual(self.rows()["verdict"], "NO_KNOWN_DIFFERENCE")

    def test_cli_exit_codes(self):   # R03-48 lead: the child prepends the test root to PYTHONPATH, never replaces it (installed runs)
        r = subprocess.run([sys.executable, "-B", "-m", "v9.delta", "rollback-check", "--workspace", str(self.ws), "--target", "R03-42C", "--json"], capture_output=True, text=True, cwd=self.tmp.name, env=dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH"))))))
        self.assertEqual(r.returncode, 0, r.stderr[-400:]); self.assertEqual(json.loads(r.stdout)["verdict"], "NO_KNOWN_DIFFERENCE")
        pj = P.create(self.d, name="p (fictional)", question="q", cutoff="2026-12-31"); self.st.save("FUNDING_PLAN", dict(plan("s5"), semantics="yuclaw.fplan-semantics/5", project=pj["id"]), name="s5")
        r = subprocess.run([sys.executable, "-B", "-m", "v9.delta", "rollback-check", "--workspace", str(self.ws), "--target", "R03-42C"], capture_output=True, text=True, cwd=self.tmp.name, env=dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH"))))))
        self.assertEqual(r.returncode, 4, r.stderr[-400:])


class FundingPage(Base):
    def test_a_plan_beside_a_refused_plan_is_listed_and_a_plan_alone_is_not(self):
        pj = P.create(self.d, name="p (fictional)", question="q", cutoff="2026-12-31"); p = plan("cur"); s = F.save(self.d, p, F.preview(p)["token"], project=pj["id"], name="cur")
        s5 = self.st.save("FUNDING_PLAN", dict(plan("s5"), semantics="yuclaw.fplan-semantics/5", project=pj["id"]), name="s5")
        pj2 = P.create(self.d, name="q (fictional)", question="q", cutoff="2026-12-31"); a = F.save(self.d, plan("alone"), F.preview(plan("alone"))["token"], project=pj2["id"], name="alone")
        rows = {x["id"]: x for x in self.rows()["records"]}
        self.assertEqual((rows[s["id"]]["outcome"], rows[s["id"]]["why"], rows[s["id"]]["format"]), ("REFUSED", "FUNDING_PAGE_REFUSED_BY_OTHER_PLAN", "yuclaw.fplan-semantics/5"))
        self.assertEqual(rows[s5["id"]]["why"], "FUNDING_PLAN_SEMANTICS_NOT_READ"); self.assertNotIn(a["id"], rows)
        # R03-45 za: observed with the installed R03-35C..R03-41C readers (za/observed/ROLLBACK_B_R03_45.json): they also refuse the page (was: not established)
        self.assertIn(s["id"], {x["id"] for x in self.rows("R03-35C")["records"] if x["why"] == "FUNDING_PAGE_REFUSED_BY_OTHER_PLAN"})


class Workbooks(Base):
    def test_explanation_sheet_is_listed_with_its_cell_count(self):
        pj, sc = self.wb_project("CAD"); ex = WR.export(self.d, pj, "ZZNR-T1", 1, sc, MAP)
        r = [x for x in self.rows()["records"] if x["id"] == ex["id"]]
        self.assertEqual([x["why"] for x in r], ["WB_EXPLAIN_SHEET_NOT_RECOGNISED"]); self.assertGreater(r[0]["detail"]["lines"], 10)
        # R03-45 za: observed with the installed R03-21F..R03-41C readers: the same 37 unsupported additions (was: not established, no row)
        self.assertEqual([x["why"] for x in self.rows("R03-41C")["records"] if x["id"] == ex["id"]], ["WB_EXPLAIN_SHEET_NOT_RECOGNISED"])

    def test_export_recorded_without_the_unit_check_is_a_different_result(self):
        pj, sc = self.wb_project("USD")
        with mock.patch.object(WR, "unit_mismatch", return_value=[]):          # recorded as R03-42C records it
            ex = WR.export(self.d, pj, "ZZNR-T1", 1, sc, MAP)
        r = {x["why"]: x for x in self.rows()["records"] if x["id"] == ex["id"]}
        self.assertEqual(r["WB_UNIT_NOT_CHECKED"]["outcome"], "DIFFERENT_RESULT")
        self.assertEqual((r["WB_UNIT_NOT_CHECKED"]["detail"]["current"], r["WB_UNIT_NOT_CHECKED"]["detail"]["target"]), ("CAD (CAD millions)", "USD (USD millions)"))


class Packages(Base):
    def test_received_package_missing_a_declared_component(self):
        f = PR.seed_f15(self.d, self.ws)
        from v9.delta import srcrev as SR
        SR.save(self.d, SR.preview_document(self.d, f["documents"]["s0"], f["documents"]["s1"], project=f["project"])); data = PP.export3(self.d, P.get(self.d, f["project"]))
        inbox = pathlib.Path(self.d.root) / "packages/inbox"; inbox.mkdir(parents=True, exist_ok=True); (inbox / "ok.zip").write_bytes(data)
        self.assertEqual([x for x in self.rows()["records"] if x["kind"] == "PACKAGE"], [])
        z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist() if n != PP.DRAFTS16}; m = json.loads(parts["MANIFEST.json"]); m["components"].pop(PP.DRAFTS16)
        parts["MANIFEST.json"] = json.dumps(m).encode(); b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as zz:
            for n, v in parts.items():
                zz.writestr(n, v)
        (inbox / "cut.zip").write_bytes(b.getvalue()); t0 = sorted(p.name for p in inbox.iterdir())
        r = [x for x in self.rows()["records"] if x["kind"] == "PACKAGE"]
        self.assertEqual([(x["name"], x["outcome"], x["why"]) for x in r], [("packages/inbox/cut.zip", "DIFFERENT_RESULT", "PACKAGE_COMPONENT_NOT_CHECKED")])
        self.assertEqual(sorted(p.name for p in inbox.iterdir()), t0)


class SameReading(Base):
    def test_checkpoint_quotation_not_declared_gives_no_row(self):
        pj = P.create(self.d, name="ck (fictional)", question="q", cutoff="2026-12-31")
        c = {"schema": PC.SCHEMA, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
             "items": [{"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": "7", "account": "ops", "date": "2027-01-10", "label": "rc", "currency": "CAD", "fx": {"rate": "1.6", "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": "from_per_to"}},
                       {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4.38", "use": "debt", "date": "2027-01-20", "label": "pay"}]}
        r = self.st.save("SCHEDULE", dict(c, project=pj["id"], derived_from=None), name="cal"); P.add_member(self.d, self.st.get(pj["id"]), {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": "cal"})
        ck, _ = CK.checkpoint_and_attach(self.d, self.st.get(pj["id"]), note="fictional"); self.assertIn("quotation_not_declared", ck["body"]["results"][r["id"]])
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
        # the checkpoint's undeclared quotation still gives no row of its own.
        recs = self.rows()["records"]
        self.assertEqual([x for x in recs if x["why"] != "RESEARCH_FORMAT_NOT_READ"], []); self.assertEqual([x["kind"] for x in recs], ["RESEARCH"])


class Text(Base):
    def test_en_fr_text_and_scope(self):
        pj, sc = self.wb_project("CAD"); WR.export(self.d, pj, "ZZNR-T1", 1, sc, MAP); res = self.rows()
        en, fr = RB.text(res, "en"), RB.text(res, "fr")
        self.assertIn("'Dated answer'", en); self.assertIn(f"«{NB}Réponse datée{NB}»", fr); self.assertIn(f"R03-21F à R03-42C{NB}:", fr)   # R03-45 za: scope widened by observation
        for k in ("FUNDING_PAGE_REFUSED_BY_OTHER_PLAN", "WB_EXPLAIN_SHEET_NOT_RECOGNISED", "WB_UNIT_NOT_CHECKED", "PACKAGE_COMPONENT_NOT_CHECKED"):
            f = RB.T["fr"][k]; self.assertNotIn("'", f); self.assertNotIn(" ;", f); self.assertNotIn(" :", f)


if __name__ == "__main__":
    unittest.main()
