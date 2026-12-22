"""R03-45 worker za (order §35, P0; §41 "remaining two observations"): rollback-check assesses R03-43C and R03-44C by OBSERVATION, never by a
whitelist. Worker check (Claude), not independent. FICTIONAL data only (temp dirs); no real rollback, no older application run here.

On 85da5e77 `rollback-check --target R03-43C` (and R03-44C) was refused ROLLBACK_TARGET and nothing was checked (R03-44 post-seal
R0344-LEAD-RBK-43C). The rows below come from the installed sealed readers (venv bytes = sealed wheel bytes) reading throwaway copies:
evidence_r0345_*/za/observed/ROLLBACK_B_R03_45.json (harness za/scripts/rollback_b.py; expectations written first: za/expected/).
  R03-43C: three R03-44 read-time corrections of a saved funding plan are absent (undeclared transfer source -> it states coverage; same-day label
           scope -> it states a confirmed failure; a cash settlement after the horizon -> no 'not complete funding'); it discloses an opening
           account in another currency (no row: the R03-43 xf1 row used to be listed for every target).
  R03-44C: every kind on this branch is read as this build reads it.
  R03-21F..R03-41C: the R03-43 kinds xc established for R03-42C only are read the same way by them (were 'not established': NO_KNOWN_DIFFERENCE),
           plus share counts after a blocked share step (before R0342-WD-01) and, for R03-21F/35C/37C, a batch completed on retry shown as interrupted.
Also: a target named by another candidate id or a wheel with another sha256 is refused ROLLBACK_TARGET_IDENTITY; saved-field tables a target was
never observed for give CANNOT_DETERMINE (exit 4), never NO_KNOWN_DIFFERENCE."""
import copy
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

from v9.delta import batch as BA, contracts as C, desk as K, fplan as F, jsonl_tail as JT, paycal as PC, ppackage as PP, practice as PR, research as R, rollback as RB, rproject as P, wb_return as WR
from v9.delta.contracts import DeltaRefusal

ROOT = pathlib.Path(__file__).resolve().parents[1]
NB = " "
E = "ZZ Example Co"
OLDER = ("R03-21F", "R03-35C", "R03-37C", "R03-38C", "R03-39C", "R03-40C", "R03-41C")


def d(n):
    return f"2026-12-{n:02d}"


def plan(**kw):
    p = {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "label": "FICTIONAL R03-45 za plan", "money_unit": "USD millions", "currency": "USD", "share_unit": "millions of shares",
         "share_class": "common", "entity": E, "opening_shares": "100", "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
         "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": d(1), "pools": []}, "obligations": [], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw)
    return p


def pool(amount, uses="ANY", key="ops", label="Operating account"):
    return {"key": key, "label": label, "amount": amount, "entity": E, "currency": None, "permitted_uses": uses, "origin": "ASSUMPTION"}


def x14(from_uses, p25="5"):
    """R03-44 yc fixture: a hypothetical release of 20 from a project-restricted account; blank source uses -> not computed as stated."""
    rel = {"id": "REL20", "kind": "TRANSFER", "amount": "20", "date": d(2), "from_pool": "proj", "to_pool": "ops", "entity": E, "label": "Hypothetical release 20", "origin": "ASSUMPTION",
           "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": "ANY"}}
    if from_uses is not None:
        rel["from_uses"] = from_uses
    return plan(opening={"as_of": d(1), "pools": [pool("10"), pool("30", ["project_capex"], key="proj", label="Project-restricted account")]},
                obligations=[{"id": "P25", "date": d(3), "amount": p25, "use": "debt", "label": "Payment P25", "origin": "ASSUMPTION"}], actions=[rel])


def cal(accounts, items, **kw):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL R03-45 za", "entity": E, "accounts": accounts, "items": items, **kw}


def acct(key, opening, uses, **kw):
    return {"key": key, "opening": opening, "allowed_uses": uses, "restriction_basis": "SCENARIO_POLICY", **kw}


def pay(i, amount, dd):
    return {"id": i, "kind": "payment", "status": "ASSUMED", "amount": amount, "use": "debt", "date": dd, "label": i}


NOTMIG = cal([acct("ops", "50", ["debt"]), acct("res", "5", ["debt"])],
             [{"id": "R1", "kind": "receipt", "status": "ASSUMED", "amount": "20", "account": "ops", "date": "2027-01-10", "label": "R1"}, dict(pay("PA", "20", "2027-01-10"), after=["R1"]),
              dict(pay("PM", "2", "2027-02-01"), recurrence={"freq": "monthly", "count": 3}),
              {"id": "T1", "kind": "transfer", "status": "ASSUMED", "amount": "3", "from": "res", "to": "ops", "date": "2027-01-05", "label": "T1"}],
             unit="USD millions", same_day={"declared_order": "RECEIPTS_FIRST", "source": "FICTIONAL indenture s.4"}, note_for_reader="FICTIONAL extra field")
SAMEDAY = cal([acct("ops", "25", ["debt"])], [{"id": "R1", "kind": "receipt", "status": "ASSUMED", "amount": "20", "account": "ops", "date": "2027-01-10", "label": "R1"},
                                             pay("PA", "20", "2027-01-10"), pay("PB", "20", "2027-01-10")], unit="USD millions")


def post_horizon_plan():
    p = F._base("FICT redemption after the horizon", opening={"as_of": "2027-01-01", "pools": [F._pool("50")]}); p["semantics"] = F.NEW_DRAFT_SEMANTICS; p["horizon_end"] = "2027-12-31"
    p["instruments"] = [{"id": "N", "label": "Fictional note N", "principal": "100", "maturity": {"date": "2028-06-30", "origin": "ASSUMPTION"}, "conversion": None, "share_policy": None, "features": [], "origin": "ASSUMPTION"}]
    p["actions"] = [{"id": "RD", "kind": "REDEEM", "instrument": "N", "principal": "100", "date": "2028-06-30", "use": "debt", "entity": F.E0, "label": "Redeem N at maturity", "origin": "ASSUMPTION"}]
    return p


def blocked_conversion():
    """R03-44 ye dc06e: 1,000,000 converting at 3 with no fractional-share rule (blocked)."""
    e_ = "YE Fictional Co"
    return {"schema": "yuclaw.funding-plan/1", "semantics": "yuclaw.fplan-semantics/4", "fictional": True, "label": "FICTIONAL", "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common",
            "entity": e_, "opening_shares": "100000000", "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": "2026-12-01", "pools": [{"key": "ops", "label": "ops", "amount": "20", "entity": e_, "currency": None, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [], "receipts": [], "facilities": [],
            "instruments": [{"id": "N7", "label": "Fictional note", "principal": "1000000", "conversion": {"form": "PRICE", "value": "3", "origin": "ASSUMPTION"}, "share_policy": None, "features": [], "origin": "ASSUMPTION"}],
            "actions": [{"id": "C1M", "kind": "CONVERT", "instrument": "N7", "principal": "1000000", "date": "2026-12-03", "entity": e_, "label": "Convert", "origin": "ASSUMPTION"}], "ordering": {"same_day": "UNKNOWN"}}


# R03-48 lead: the child PREPENDS the test root to PYTHONPATH, never replaces it (an installed run puts the installed site there).
def cli(*args):
    return subprocess.run([sys.executable, "-B", "-m", "v9.delta", "rollback-check", *args], capture_output=True, text=True, cwd=tempfile.gettempdir(), env=dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH"))))))


class _Ws(unittest.TestCase):
    """One workspace holding the R03-44 kinds (made through the product's own save functions) and one fresh practice workspace."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="za_")); cls.ws = cls.tmp / "ws"; o = PR.init(cls.ws); cls.o = o
        cls.d = K.Desk(o["desk"]); cls.st = R.ResearchStore(cls.d.root); cls.ids = {}
        for name, p in (("TRANSFER", x14(None)), ("SAMEDAY", F.migrate_legacy(copy.deepcopy(SAMEDAY), [])), ("HORIZON", post_horizon_plan()), ("BLOCKED", blocked_conversion()), ("PLAIN", x14(["project_capex"], p25="25")),
                        ("NOTMIG", F.migrate_legacy(copy.deepcopy(NOTMIG), []))):
            pj = P.create(cls.d, name=f"{name} (fictional)", question="q", cutoff="2026-12-31")
            cls.ids[name] = F.save(cls.d, copy.deepcopy(p), F.preview(copy.deepcopy(p))["token"], project=pj["id"], name=name)["id"]
        pj = P.create(cls.d, name="account in CAD (fictional)", question="q", cutoff="2026-12-31")
        cls.ids["ACCT"] = PC.save(cls.d, cal([acct("ops", "10", ["debt"]), acct("cad", "5", ["debt"], currency="CAD")], [pay("P1", "12", "2027-01-10")]), name="acct", project=pj["id"])["id"]
        pj = P.create(cls.d, name="batch crash (fictional)", question="q", cutoff="2026-12-31"); sc = PC.save(cls.d, PR.calendar_period_payment(), name="batch cal", project=pj["id"])
        rec = P.add_member(cls.d, cls.st.get(pj["id"]), {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": "cal"})
        b = copy.deepcopy(rec["body"]); b["batch_draft"] = [{"id": "r1", "target": sc["id"], "item": "receipt", "field": "amount", "new": "60", "source": {"sha": o["documents"]["zznr_q3.htm"]}, "period": None}]
        rec = P.revise(cls.d, rec, b); pv = BA.preview(cls.d, rec, rec["body"]["batch_draft"], ["r1"])["preview_id"]
        try:
            BA.save(cls.d, rec, rec["body"]["batch_draft"], ["r1"], pv, note="", fail_after="before_publish")
        except RuntimeError:
            pass
        rec = P.get(cls.d, pj["id"]); cls.ids["BATCH"] = BA.save(cls.d, rec, rec["body"]["batch_draft"], ["r1"], pv, note="retry (fictional)")["batch"]["id"]
        cls.fresh = cls.tmp / "fresh"; PR.init(cls.fresh)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def rows(self, target, ws=None):
        return {(x["id"], x["why"]): x for x in RB.check(ws or self.ws, target)["records"]}


class RecognisedTargets(_Ws):
    def test_r0343c_identity_and_observed_rows(self):
        t = RB.TARGETS["R03-43C"]                                              # 85da5e77: KeyError / ROLLBACK_TARGET (nothing checked)
        self.assertEqual((t["candidate"], t["commit"][:8], t["wheel_sha256"][:8]), ("R03-43C_cb0937ea80d6", "cb0937ea", "6ab876c6"))
        res = RB.check(self.ws, "R03-43C"); rows = {(x["id"], x["why"]): x for x in res["records"] if x["why"] != "RESEARCH_FORMAT_NOT_READ"}
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
        # it is asserted here and left out of the R03-43C plan rows compared below.
        self.assertEqual([x["kind"] for x in res["records"] if x["why"] == "RESEARCH_FORMAT_NOT_READ"], ["RESEARCH"])
        self.assertEqual(res["verdict"], "UNSAFE")
        self.assertEqual(set(rows), {(self.ids["TRANSFER"], "FUNDING_TRANSFER_SOURCE_NOT_CHECKED"), (self.ids["SAMEDAY"], "FUNDING_SAMEDAY_LABEL_NOT_SCOPED"),
                                     (self.ids["HORIZON"], "FUNDING_AFTER_HORIZON_NOT_DISCLOSED")})
        tr = rows[(self.ids["TRANSFER"], "FUNDING_TRANSFER_SOURCE_NOT_CHECKED")]
        self.assertEqual((tr["outcome"], tr["detail"]["current"], tr["detail"]["target"]), ("DIFFERENT_RESULT", "UNKNOWN_INPUT / NOT_SHOWN", "COVERED / LISTED_OBLIGATIONS_COVERED"))
        sd = rows[(self.ids["SAMEDAY"], "FUNDING_SAMEDAY_LABEL_NOT_SCOPED")]
        self.assertEqual((sd["outcome"], sd["detail"]["items"], sd["detail"]["current"], sd["detail"]["target"]), ("DIFFERENT_RESULT", ["PA"], "ORDER_DEPENDENT", "FAILED_OBLIGATION (DAY_SHORTFALL_PRIORITY_UNKNOWN)"))
        self.assertEqual(rows[(self.ids["HORIZON"], "FUNDING_AFTER_HORIZON_NOT_DISCLOSED")]["outcome"], "SILENTLY_IGNORED")
        self.assertNotIn((self.ids["ACCT"], "CAL_ACCOUNT_CURRENCY_NOT_DISCLOSED"), rows)   # R03-43C discloses it (observed)
        self.assertEqual(RB.check(self.fresh, "R03-43C")["verdict"], "NO_KNOWN_DIFFERENCE")

    def test_r0344c_identity_reads_every_kind_here_the_same(self):
        t = RB.TARGETS["R03-44C"]
        self.assertEqual((t["candidate"], t["commit"][:8], t["wheel_sha256"][:8]), ("R03-44C_85da5e770cb4", "85da5e77", "2ab41697"))
        res = RB.check(self.ws, "R03-44C")
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
        # every other kind still reads the same in R03-44C: that row is the only one.
        self.assertEqual((res["verdict"], [x["why"] for x in res["records"]], res["evidence"]["not_assessed_tables"]), ("UNSAFE", ["RESEARCH_FORMAT_NOT_READ"], []))

    def test_cli_exit_codes_and_candidate_id(self):
        r = cli("--workspace", str(self.ws), "--target", "R03-43C", "--json"); self.assertEqual(r.returncode, 4, r.stderr[-400:])
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
        # so the exit code for this saved workspace is 4 (UNSAFE) with that row only; the fresh workspace below still gives 0.
        r = cli("--workspace", str(self.ws), "--target", "R03-44C_85da5e770cb4", "--json"); self.assertEqual(r.returncode, 4, r.stderr[-400:])
        self.assertEqual([x["why"] for x in json.loads(r.stdout)["records"]], ["RESEARCH_FORMAT_NOT_READ"])
        self.assertEqual(json.loads(r.stdout)["target"]["identity_checked"], "CANDIDATE_ID")
        r = cli("--workspace", str(self.fresh), "--target", "R03-43C"); self.assertEqual(r.returncode, 0, r.stderr[-400:])

    def test_r0342c_keeps_its_rows_and_gains_the_r0344_ones(self):
        rows = self.rows("R03-42C")
        self.assertEqual(rows[(self.ids["ACCT"], "CAL_ACCOUNT_CURRENCY_NOT_DISCLOSED")]["outcome"], "SILENTLY_IGNORED")   # unchanged (xf1, observed again)
        for k, why in (("TRANSFER", "FUNDING_TRANSFER_SOURCE_NOT_CHECKED"), ("SAMEDAY", "FUNDING_SAMEDAY_LABEL_NOT_SCOPED"), ("HORIZON", "FUNDING_AFTER_HORIZON_NOT_DISCLOSED")):
            self.assertIn((self.ids[k], why), rows)
        self.assertNotIn((self.ids["BLOCKED"], "FUNDING_SHARES_SHOWN_AS_DETERMINED"), rows)          # R03-42C withholds the count (observed)
        self.assertNotIn(self.ids["PLAIN"], {k[0] for k in rows})


class OlderTargets(_Ws):
    def test_blocked_share_step_before_r0342(self):
        for t in ("R03-35C", "R03-41C"):
            r = self.rows(t)[(self.ids["BLOCKED"], "FUNDING_SHARES_SHOWN_AS_DETERMINED")]
            self.assertEqual((r["outcome"], r["detail"]["current"], r["detail"]["target"], r["detail"]["items"]), ("DIFFERENT_RESULT", "NOT_DETERMINED", "100000000", ["C1M"]), t)

    def test_migration_notes_before_r0343(self):
        """Addendum (expected first): R03-35C..R03-42C show a migrated plan without the notes naming what was not carried over (observed)."""
        for t in ("R03-35C", "R03-41C", "R03-42C"):
            r = self.rows(t)[(self.ids["NOTMIG"], "FUNDING_MIGRATION_NOTES_NOT_SHOWN")]
            self.assertEqual((r["outcome"], r["detail"]["items"]), ("SILENTLY_IGNORED", ["CALENDAR_TRANSFER", "FIELD_NOT_CARRIED", "ITEM_ORDER", "RECURRING_ITEM", "SAME_DAY_ORDER"]), t)
        self.assertEqual([k[1] for k in self.rows("R03-21F") if k[0] == self.ids["NOTMIG"]], ["FUNDING_PLAN_SEMANTICS_NOT_READ"])
        for t in ("R03-43C", "R03-44C"):
            self.assertNotIn(self.ids["NOTMIG"], {k[0] for k in self.rows(t)}, t)
        self.assertIn(self.ids["SAMEDAY"], {k[0] for k in self.rows("R03-42C") if k[1] == "FUNDING_MIGRATION_NOTES_NOT_SHOWN"})   # uncarried fields too

    def test_batch_completed_on_retry(self):
        for t in OLDER:
            got = (self.ids["BATCH"], "BATCH_COMPLETED_SHOWN_INTERRUPTED") in self.rows(t)
            self.assertEqual(got, t in ("R03-21F", "R03-35C", "R03-37C"), t)
        self.assertNotIn((self.ids["BATCH"], "BATCH_COMPLETED_SHOWN_INTERRUPTED"), self.rows("R03-43C"))

    def test_workbook_and_package_rules_apply_to_older_targets(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="za_wb_")); self.addCleanup(shutil.rmtree, tmp, True)
        ws = tmp / "w"; PR.init(ws); dk = K.Desk(ws / "desk")
        pj = P.create(dk, name="wb (fictional)", question="q"); pj = P.add_member(dk, pj, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})
        sc = PC.save(dk, dict(PR.calendar_period_payment("USD"), schema=PC.SCHEMA_EXACT), project=pj["id"], name="cal"); pj = P.add_member(dk, pj, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]})
        with mock.patch.object(WR, "unit_mismatch", return_value=[]):          # recorded as an older build records it
            ex = WR.export(dk, pj, "ZZNR-T1", 1, sc, {"IN_OC_2027": {"item": "receipt", "field": "amount"}})
        f = PR.seed_f15(dk, ws)
        from v9.delta import srcrev as SR
        SR.save(dk, SR.preview_document(dk, f["documents"]["s0"], f["documents"]["s1"], project=f["project"])); data = PP.export3(dk, P.get(dk, f["project"]))
        z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist() if n != PP.DRAFTS16}; m = json.loads(parts["MANIFEST.json"]); m["components"].pop(PP.DRAFTS16)
        parts["MANIFEST.json"] = json.dumps(m).encode(); b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as zz:
            for n, v in parts.items():
                zz.writestr(n, v)
        inbox = pathlib.Path(dk.root) / "packages/inbox"; inbox.mkdir(parents=True, exist_ok=True); (inbox / "cut.zip").write_bytes(b.getvalue())
        for t in ("R03-41C", "R03-35C"):
            whys = {x["why"] for x in RB.check(ws, t)["records"] if x["id"] == ex["id"] or x["kind"] == "PACKAGE"}
            self.assertEqual(whys, {"WB_EXPLAIN_SHEET_NOT_RECOGNISED", "WB_UNIT_NOT_CHECKED", "PACKAGE_COMPONENT_NOT_CHECKED"}, t)
            self.assertTrue(all(x["basis"] == RB.BASIS_ZA for x in RB.check(ws, t)["records"] if x["kind"] in ("PACKAGE", "WB_RETURN")))
        self.assertEqual([x for x in RB.check(ws, "R03-43C")["records"] if x["kind"] in ("PACKAGE", "WB_RETURN")], [])

    def test_previously_predicted_unsafe_older_builds_stay_unsafe(self):
        for t in ("R03-21F", "R03-35C", "R03-37C"):
            res = RB.check(self.ws, t); self.assertEqual(res["verdict"], "UNSAFE", t)
        self.assertEqual(self.rows("R03-21F")[(self.ids["ACCT"], "CAL_FORMAT_NOT_READ")]["outcome"], "REFUSED")
        self.assertEqual(self.rows("R03-21F")[(self.ids["PLAIN"], "FUNDING_PLAN_SEMANTICS_NOT_READ")]["outcome"], "REFUSED")


class TargetIdentity(_Ws):
    def refused(self, *a, **kw):
        with self.assertRaises(DeltaRefusal) as cm:
            RB.check(*a, **kw)
        return cm.exception

    def test_missing_and_unknown_target(self):
        for t in (None, "", "   "):
            self.assertEqual(self.refused(self.ws, t).code, "ROLLBACK_TARGET")
        e = self.refused(self.ws, "R03-99C"); self.assertEqual(e.code, "ROLLBACK_TARGET"); self.assertIn("nothing was checked", str(e))
        r = cli("--workspace", str(self.ws)); self.assertEqual(r.returncode, 1); self.assertEqual(json.loads(r.stderr)["refusal"], "ROLLBACK_TARGET")

    def test_wrong_target_identity(self):
        e = self.refused(self.ws, "R03-43C_000000000000"); self.assertEqual(e.code, "ROLLBACK_TARGET_IDENTITY")   # 85da5e77: ROLLBACK_TARGET (unknown)
        r = cli("--workspace", str(self.ws), "--target", "R03-43C_ffffffffffff", "--lang", "fr")
        self.assertEqual(r.returncode, 1); j = json.loads(r.stderr); self.assertEqual(j["refusal"], "ROLLBACK_TARGET_IDENTITY")
        self.assertIn("rien n’a été vérifié", j["text"]); self.assertNotIn("Traceback", r.stderr)

    def test_changed_target_digest(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="za_whl_")); self.addCleanup(shutil.rmtree, tmp, True)
        w = tmp / "yuclaw-9.1.0-py3-none-any.whl"; w.write_bytes(b"FICTIONAL wheel bytes")
        e = self.refused(self.ws, "R03-43C", w); self.assertEqual(e.code, "ROLLBACK_TARGET_IDENTITY"); self.assertIn("nothing was checked", str(e))
        r = cli("--workspace", str(self.ws), "--target", "R03-43C", "--target-wheel", str(w)); self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stderr)["refusal"], "ROLLBACK_TARGET_IDENTITY")
        self.assertEqual(self.refused(self.ws, "R03-43C", tmp / "missing.whl").code, "ROLLBACK_TARGET_IDENTITY")
        sha = hashlib.sha256(w.read_bytes()).hexdigest()
        with mock.patch.dict(RB.TARGETS["R03-43C"], wheel_sha256=sha):          # the same bytes as recorded: checked, then assessed
            res = RB.check(self.fresh, "R03-43C", w)
        self.assertEqual((res["verdict"], res["target"]["identity_checked"]), ("NO_KNOWN_DIFFERENCE", "WHEEL_SHA256"))


class StaleEvidence(_Ws):
    def test_unassessed_saved_fields_never_read_as_success(self):
        with mock.patch.object(C, "ADDITIVE_FIELDS_R0399_FICTIONAL", {"some-record": ("new_field",)}, create=True):
            res = RB.check(self.fresh, "R03-44C")
            self.assertEqual((res["verdict"], res["evidence"]["not_assessed_tables"]), ("CANNOT_DETERMINE", ["ADDITIVE_FIELDS_R0399_FICTIONAL"]))
            en, fr = RB.text(res, "en"), RB.text(res, "fr")
            self.assertIn("This is not a successful check", en); self.assertIn("ADDITIVE_FIELDS_R0399_FICTIONAL", en)
            self.assertIn(f"Ce n’est pas une vérification réussie{NB}:", fr)
            self.assertEqual(RB.check(self.ws, "R03-43C")["verdict"], "UNSAFE")        # established rows still decide
        self.assertEqual(RB.check(self.fresh, "R03-44C")["verdict"], "NO_KNOWN_DIFFERENCE")

    def test_every_declared_table_was_observed_for_every_target(self):
        declared = sorted(n for n in dir(C) if n.startswith("ADDITIVE_FIELDS_"))
        for t in RB.TARGETS:
            self.assertEqual(RB.unassessed_tables(t), [], (t, declared))


class Distinctions(_Ws):
    """Order §35: safe under tested conditions / unsafe / compatible with named loss / cannot determine / target unsupported / nothing checked."""

    """Already covered elsewhere and not repeated here (target-independent operation A / history checks): missing snapshot, wrong workspace snapshot,
    partial data loss (BOUND_WITH_LOSS), wrongly linked live files -> tests/test_v10_r0343_xf2_rollback_snapshot.py, _xf3_rollback.py, _xf5_rollback_linked.py;
    missing / partly put-back history for R03-21F..R03-41C -> _r0341_lead_review2_fixes.py, _r0341_lead_review3_fixes.py; corrupted journal -> _r0340_wa_history.py."""

    def snap(self, src, name):
        dst = pathlib.Path(tempfile.mkdtemp(prefix="za_s_")) / name; self.addCleanup(shutil.rmtree, dst.parent, True); shutil.copytree(src, dst); return dst

    def test_history_cases_for_the_new_targets(self):
        w = self.snap(self.ws, "hist"); p = w / "desk/review/scenarios.jsonl"; p.parent.mkdir(parents=True, exist_ok=True); rec = b'{"a": 1}\n'
        p.write_bytes(rec + b'{"partial'); JT.quarantine(p, len(rec), b'{"partial'); p.unlink()                # a lost history an interrupted-save copy names
        self.assertIn(("HISTORY", "review/scenarios.jsonl", "HISTORY_READ_AS_EMPTY"), [(x["kind"], x["name"], x["why"]) for x in RB.check(w, "R03-21F")["records"]])
        for t in ("R03-43C", "R03-44C"):                                       # they refuse it themselves, as this build does (history_presence:
            self.assertNotIn("HISTORY", [x["kind"] for x in RB.check(w, t)["records"]], t)   # R03-43 changed only how the file is opened)
        w2 = self.snap(self.ws, "damaged"); j = w2 / "desk/review/research.jsonl"; j.write_bytes(j.read_bytes() + b"{not json\n")
        with self.assertRaises(DeltaRefusal) as cm:
            RB.check(w2, "R03-44C")                                             # corrupted history: nothing checked, never a verdict
        self.assertEqual(cm.exception.code, "JOURNAL_DAMAGED")

    def test_incompatible_record_versions(self):
        w = self.snap(self.fresh, "sem5"); dk = K.Desk(w / "desk"); pj = P.create(dk, name="p (fictional)", question="q", cutoff="2026-12-31")
        s5 = R.ResearchStore(dk.root).save("FUNDING_PLAN", dict(plan(), semantics="yuclaw.fplan-semantics/5", project=pj["id"]), name="s5")
        for t in ("R03-43C", "R03-44C"):
            # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
            # it is left out of the plan rows compared here.
            self.assertEqual([(x["id"], x["outcome"], x["why"]) for x in RB.check(w, t)["records"] if x["why"] != "RESEARCH_FORMAT_NOT_READ"], [(s5["id"], "REFUSED", "FUNDING_PLAN_SEMANTICS_NOT_READ")])

    def test_nothing_checked_for_a_folder_that_is_no_workspace(self):
        with self.assertRaises(DeltaRefusal) as cm:
            RB.check(self.tmp / "nowhere", "R03-43C")
        self.assertEqual(cm.exception.code, "ROLLBACK_WORKSPACE")


class Text(_Ws):
    def test_en_fr(self):
        res = RB.check(self.ws, "R03-41C"); en, fr = RB.text(res, "en"), RB.text(res, "fr")
        self.assertIn("this build gives no share count after the plan", en); self.assertIn("affiche le nombre du moteur", fr)
        self.assertIn("R03-21F à R03-42C" + NB + ":", fr)
        for k in ("FUNDING_MIGRATION_NOTES_NOT_SHOWN", "FUNDING_TRANSFER_SOURCE_NOT_CHECKED", "FUNDING_SAMEDAY_LABEL_NOT_SCOPED", "FUNDING_AFTER_HORIZON_NOT_DISCLOSED", "FUNDING_SHARES_SHOWN_AS_DETERMINED",
                  "BATCH_COMPLETED_SHOWN_INTERRUPTED", "CANNOT_DETERMINE"):
            f = RB.T["fr"][k]; self.assertNotIn("'", f); self.assertNotIn(" ;", f); self.assertNotIn(" :", f); self.assertIn(k, RB.T["en"])
        self.assertIn("ROLLBACK_TARGET_IDENTITY", C.REFUSALS_FR); self.assertIn("ROLLBACK_TARGET_IDENTITY", C.ACTIONS)
        for s in (C.REFUSALS_FR["ROLLBACK_TARGET_IDENTITY"], C.ACTIONS["ROLLBACK_TARGET_IDENTITY"]["fr"]):
            self.assertNotIn("'", s); self.assertNotIn(" ;", s); self.assertNotIn(" :", s)


if __name__ == "__main__":
    unittest.main()
