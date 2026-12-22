"""R03-41 lead — fixes for internal review set 2 (lead/review/INTERNAL_REVIEW_SET2_R03_41.json; internal, not Codex). FICTIONAL data in temp dirs.
IR41-S2-01 /controls: a PRESENT but shorter journal is refused (HISTORY_INCOMPLETE), not counted.
IR41-S2-02 fork: a checkpoint carrying an existing /1-/2 calendar with an undeclared from_per_to rate is refused before anything is written
           (preview says why, EN/FR); never re-saved undeclared.
IR41-S2-03 rollback-check: a lost thesis history is listed for builds without the history decision (DIFFERENT_RESULT, read as empty) and,
           for R03-40C, as counted on its controls page; the verdict is UNSAFE.
IR41-S2-06 French rollback-check text: no-break space before ";" and ":".
Existing undeclared calendars are written the way the pre-R03-38 library call did (ResearchStore.save), as in test_v10_r0341_wa_fx_rollback."""
import copy
import hashlib
import io
import json
import pathlib
import shutil
import sys
import tempfile
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v9.delta import changes as CH, desk as K, paycal as PC, pcheck as CK, pfork as PF, ppackage as PP, practice as PR, project_view2 as PV2, research as R, rollback as RB, rproject as P, thesis_view as TV  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def cal(items, schema):
    return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL fx", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}


def rc(amt, rate, conv="from_per_to"):
    return {"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": "2027-01-10", "label": "receipt", "currency": "CAD", "fx": {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}}


def pay(amt):
    return {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": amt, "use": "debt", "date": "2027-01-20", "label": "payment"}


def files(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(d).rglob("*")) if p.is_file()}


def fresh():
    t = pathlib.Path(tempfile.mkdtemp(prefix="r0341_ir2_")); o = PR.init(t / "ws"); dd = pathlib.Path(o["desk"]); d = K.Desk(dd); st = R.ResearchStore(dd)
    pj = P.create(d, name="IR2 (fictional)", question="q", cutoff="2026-12-31")
    return t, d, st, pj


def existing(d, st, pj, c, name):
    r = st.save("SCHEDULE", dict(c, project=pj["id"], derived_from=None), name=name)
    pj = P.add_member(d, st.get(pj["id"]), {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": name}); return r, pj
import unittest  # noqa: E402
from v9.delta import controls as CT, fork_view as FV, jsonl_tail as JT  # noqa: E402


class ReviewSet2(unittest.TestCase):
    def setUp(self):
        self.t, self.d, self.st, self.pj = fresh()

    def tearDown(self):
        shutil.rmtree(self.t, True)

    def test_s2_01_controls_shorter_journal(self):
        ts = TV.store_for(self.d); v1 = ts.get("ZZNR-T1"); c2 = copy.deepcopy(ts.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional"); p = self.d.root / "changes/cards.jsonl"; b = p.read_bytes()
        p.write_bytes(b + b'{"partial'); JT.quarantine(p, len(b), b'{"partial'); p.write_bytes(b"")      # an empty copy put back
        with self.assertRaises(DeltaRefusal) as cm:
            CT.status(self.d)
        self.assertEqual(cm.exception.code, "HISTORY_INCOMPLETE")

    def test_s2_02_fork_refused_nothing_written(self):
        r, pj = existing(self.d, self.st, self.pj, cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), "existing /2 fx")
        ck, pj = CK.checkpoint_and_attach(self.d, P.get(self.d, pj["id"]), note="s2")
        pv = PF.preview(self.d, ck, name="S2 fork"); self.assertEqual(pv["closure"]["state"], "REFUSED")
        self.assertEqual([(x["id"], x["rule"]) for x in pv["closure"]["refused"]], [(r["id"], "QUOTATION_NOT_DECLARED")])
        for lang in ("en", "fr"):
            h = FV.preview_html(lang, pv); self.assertIn(K.esc(FV.QUOTATION_NOT_DECLARED[lang]), h)
        before = files(self.d.root)
        with self.assertRaises(DeltaRefusal) as cm:
            PF.fork(self.d, ck, name="S2 fork", token=pv["token"])
        self.assertEqual(cm.exception.code, "FORK_REFUSED"); self.assertEqual(files(self.d.root), before)
        r3 = existing(self.d, self.st, self.pj, cal([rc("7", "1.6", "to_per_from"), pay("4.38")], PC.SCHEMA_EXACT), "declared multiply")[0]   # a stated to_per_from is not refused
        self.assertEqual(PC.undeclared_quotation(cal([rc("7", "1.6", "to_per_from"), pay("4.38")], PC.SCHEMA_EXACT)), []); self.assertTrue(r3)

    def test_s2_03_rollback_check_lost_history(self):
        ts = TV.store_for(self.d); v1 = ts.get("ZZNR-T1"); c2 = copy.deepcopy(ts.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional")
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01, post-freeze test update): this workspace's research was saved as research-record/2, which every
        # established target refuses as a whole (one RESEARCH row, REFUSED); the assertion about this test's own records is unchanged.
        before = {tg: [x["why"] for x in RB.check(self.t / "ws", tg)["records"]] for tg in ("R03-39C", "R03-38C", "R03-40C")}
        self.assertEqual({tg: v for tg, v in before.items() if v != ["RESEARCH_FORMAT_NOT_READ"]}, {}, before)
        ts.path.unlink(); snap = files(self.d.root)
        for tg, why in (("R03-39C", "HISTORY_READ_AS_EMPTY"), ("R03-38C", "HISTORY_READ_AS_EMPTY"), ("R03-21F", "HISTORY_READ_AS_EMPTY")):   # R03-40C: IR41-S3-03 (it refuses a lost thesis journal itself)
            res = RB.check(self.t / "ws", tg); self.assertEqual(res["verdict"], "UNSAFE", tg)
            self.assertIn(("HISTORY", "theses/theses.jsonl", why), [(x["kind"], x["name"], x["why"]) for x in res["records"]])
            for lang in ("en", "fr"):
                self.assertIn("theses/theses.jsonl", RB.text(res, lang))
        self.assertEqual(files(self.d.root), snap)                                                  # writes nothing

    def test_s2_06_french_spacing(self):
        existing(self.d, self.st, self.pj, cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "existing /1 fx")
        txt = RB.text(RB.check(self.t / "ws", "R03-21F"), "fr")
        self.assertNotRegex(txt, r"\S [;:!?]"); self.assertIn(" ; ", txt); self.assertIn(" : ", txt)


if __name__ == "__main__":
    unittest.main()
