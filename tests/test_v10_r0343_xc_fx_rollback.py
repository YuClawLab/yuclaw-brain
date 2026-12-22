"""R03-43 worker xc — FX, calendars and rollback (order §06). FICTIONAL data in temp dirs only. Worker check (Claude), not independent.

Expected values come from the independent Fraction reference written before any product run
(evidence_r0343_*/xc/ARITHMETIC_REFERENCE/EXPECTED_FX_EIGHT_R03_43.json): CAD 7 at 1.6 CAD per USD = USD 4.375, 4.38 due, FAILS short 0.005;
the pre-R03-38 reading multiplies: USD 11.2, HOLDS slack 6.82. CAD 10 at 3 vs USD 1: /1 HOLDS 2.333333 (6-dp rule), /2 no answer
(CALC_PRECISION), old multiply HOLDS 29.

* surface 32 of 32 (R0341-FX-01): the stored checkpoint result (pcheck.results) carries the undeclared-quotation disclosure;
* WA-D6: rollback-check lists a calendar whose quotation word this build does not declare (this build: no answer; R03-21F/35C/37C multiply);
* R0342-WB-05: a cached history decision is not reused after the evidence file became unreadable or was swapped (same size and mtime);
* R0342-WB-04: rollback operation A binds a snapshot to THIS workspace's history, refuses an unrelated valid snapshot, says when it cannot tell.
On 4cfc2a72 every test class below fails (behaviourally, except the WB-04 library calls, which did not exist: the CLI option was refused)."""
import contextlib
import io
import json
import os
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import desk as K, history_presence as HP, paycal as PC, pcheck as CK, practice as PR, research as R, rollback as RB, rproject as P, srcindex as SI

NB = "\u00a0"


def cal(items, schema):
    return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL fx (R03-43 xc)",
            "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}


def rc(amt, rate, conv="from_per_to"):
    fx = {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL"}
    if conv is not None:
        fx["convention"] = conv
    return {"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": "2027-01-10", "label": "receipt", "currency": "CAD", "fx": fx}


def pay(amt):
    return {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": amt, "use": "debt", "date": "2027-01-20", "label": "payment"}


R03_42_KEYS = {"rev", "status", "first_failure", "slack", "end_total", "aggregate_end", "digest", "result_digest", "unknown_not_simulated"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xc_")); o = PR.init(self.tmp / "ws"); self.ws = self.tmp / "ws"; self.dd = pathlib.Path(o["desk"])
        self.d = K.Desk(self.dd); self.st = R.ResearchStore(self.dd); self.pj = P.create(self.d, name="R03-43 xc (fictional)", question="q", cutoff="2026-12-31")

    def tearDown(self):
        for p in self.tmp.rglob("*"):
            with contextlib.suppress(OSError):
                os.chmod(p, 0o700 if p.is_dir() else 0o600)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def existing(self, c, name):
        """A record as an earlier build's library call left it (the storage layer accepts any body; its writer is not recorded)."""
        r = self.st.save("SCHEDULE", dict(c, project=self.pj["id"], derived_from=None), name=name)
        self.pj = P.add_member(self.d, self.st.get(self.pj["id"]), {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": name}); return r


class StoredCheckpointDisclosure(Base):
    """Surface 32 of 32: the result a checkpoint STORES for an undeclared-quotation calendar says which reading it is."""

    def test_stored_result_carries_the_disclosure_and_keeps_its_answer(self):
        c1 = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "legacy /1")
        c2 = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), "exact /2")
        ck, _ = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="fictional")
        for c in (c1, c2):
            r = ck["body"]["results"][c["id"]]
            self.assertEqual((r["status"], r["slack"], r["first_failure"]["shortfall"]), ("FAILS", "-0.005", "0.005"))
            run = PC.run({k: v for k, v in c["body"].items() if k not in ("project", "derived_from")})
            self.assertEqual(r["result_digest"], run["result"]["result_digest"])           # the stored answer is the same with or without the note
            q = r["quotation_not_declared"]
            self.assertEqual((q["items"], q["schema"], q["reading"], q["writer"], q["history_is_current_answer"], q["explicit_migration_to"]),
                             (["RC"], c["body"]["schema"], "AS_STATED_DIVIDED", "NOT_RECORDED", False, PC.SCHEMA_QUOTED))
            self.assertEqual((q["before_r03_38"]["status"], q["before_r03_38"]["slack"]), ("HOLDS", "6.82"))

    def test_third_is_disclosed_even_where_this_build_gives_no_answer(self):
        t1 = self.existing(cal([rc("10", "3"), pay("1")], PC.SCHEMA), "third /1")
        t2 = self.existing(cal([rc("10", "3"), pay("1")], PC.SCHEMA_EXACT), "third /2")
        ck, _ = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="fictional")
        r1, r2 = ck["body"]["results"][t1["id"]], ck["body"]["results"][t2["id"]]
        self.assertEqual((r1["status"], r1["slack"]), ("HOLDS", "2.333333"))
        self.assertEqual((r1["quotation_not_declared"]["before_r03_38"]["status"], r1["quotation_not_declared"]["before_r03_38"]["slack"]), ("HOLDS", "29"))
        self.assertEqual(r2["status"], "NOT_EVALUATED"); self.assertIn("CALC_PRECISION", r2["reason"])
        self.assertEqual((r2["quotation_not_declared"]["before_r03_38"]["status"], r2["quotation_not_declared"]["before_r03_38"]["slack"]), ("HOLDS", "29"))

    def test_every_other_stored_result_is_unchanged(self):
        ok = self.existing(cal([rc("7", "0.625", "to_per_from"), pay("4.38")], PC.SCHEMA_EXACT), "declared to_per_from /2")
        q3 = PC.save(self.d, cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), name="declared /3", project=self.pj["id"])
        self.assertEqual(q3["body"]["schema"], PC.SCHEMA_QUOTED)
        self.pj = P.add_member(self.d, self.st.get(self.pj["id"]), {"kind": "SCHEDULE", "id": q3["id"], "rev": q3["revision"], "label": "declared /3"})
        ck, _ = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="fictional")
        for c in (ok, q3):
            self.assertEqual(set(ck["body"]["results"][c["id"]]), R03_42_KEYS)
            self.assertEqual((ck["body"]["results"][c["id"]]["status"], ck["body"]["results"][c["id"]]["slack"]), ("FAILS", "-0.005"))

    def test_a_repeat_writes_no_second_checkpoint(self):
        self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "legacy /1")
        ck, rec = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="fictional")
        n = len(self.st.current("CHECKPOINT")); ck2, _ = CK.checkpoint_and_attach(self.d, rec, note="fictional")
        self.assertEqual((ck2["id"], len(self.st.current("CHECKPOINT"))), (ck["id"], n))
        # a checkpoint stored by an earlier build has no disclosure: the repeat test ignores the additive field only
        self.assertEqual(CK._without_qnd(ck["body"]["results"]), {k: {f: x for f, x in v.items() if f != "quotation_not_declared"} for k, v in ck["body"]["results"].items()})


class RollbackUnknownQuotationWord(Base):
    """WA-D6: a quotation word this build does not declare: no answer here; R03-21F/35C/37C multiply (observed in xc/observed/*/compute)."""

    def test_listed_for_the_builds_that_multiply_and_not_for_those_that_refuse(self):
        w1 = self.existing(cal([rc("7", "1.6", "CAD_per_USD"), pay("4.38")], PC.SCHEMA), "word /1")
        w2 = self.existing(cal([rc("7", "1.6", "divide"), pay("4.38")], PC.SCHEMA_EXACT), "word /2")
        for tg, expect in (("R03-21F", {w1["id"]: "DIFFERENT_RESULT", w2["id"]: "REFUSED"}), ("R03-35C", {w1["id"]: "DIFFERENT_RESULT", w2["id"]: "DIFFERENT_RESULT"}),
                           ("R03-37C", {w1["id"]: "DIFFERENT_RESULT", w2["id"]: "DIFFERENT_RESULT"}), ("R03-38C", {}), ("R03-39C", {}), ("R03-40C", {}), ("R03-41C", {})):
            res = RB.check(self.ws, tg)
            got = {x["id"]: x["outcome"] for x in res["records"] if x["kind"] == "SCHEDULE"}
            self.assertEqual(got, expect, tg)
            for x in res["records"]:
                if x.get("why") == "CAL_QUOTATION_WORD_NOT_READ":
                    self.assertEqual((x["detail"]["current"], x["detail"]["target"], x["detail"]["items"]), ("CALENDAR_INPUT", "HOLDS 6.82", ["RC"]))
        fr = RB.text(RB.check(self.ws, "R03-37C"), "fr")
        self.assertIn(f"ne lit pas ce mot et multiplie le taux{NB}: HOLDS 6,82", fr); self.assertIn(f"(CALENDAR_INPUT){NB}; R03-37C", fr)
        self.assertIn("does not read the word and multiplies the rate: HOLDS 6.82", RB.text(RB.check(self.ws, "R03-35C"), "en"))

    def test_declared_words_and_reciprocals_are_not_listed(self):
        self.existing(cal([rc("7", "0.625", "to_per_from"), pay("4.38")], PC.SCHEMA), "declared reciprocal /1")
        self.existing(cal([rc("10", "0.333333", "to_per_from"), pay("1")], PC.SCHEMA_EXACT), "rounded reciprocal /2")
        self.existing(cal([rc("7", "1.6", None), pay("4.38")], PC.SCHEMA), "no word /1 (read to_per_from by every build)")
        for tg in RB.TARGETS:
            self.assertEqual([x for x in RB.check(self.ws, tg)["records"] if x["kind"] == "SCHEDULE" and x["why"] != "CAL_FORMAT_NOT_READ"], [], tg)

    def test_the_current_writer_refuses_an_unknown_word(self):
        from v9.delta.contracts import DeltaRefusal
        for w in ("CAD_per_USD", "FROM_PER_TO", ""):
            with self.assertRaises(DeltaRefusal):
                PC.save(self.d, cal([rc("7", "1.6", w), pay("4.38")], PC.SCHEMA_EXACT), name="w", project=self.pj["id"])


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root reads files whatever their mode")
class StaleCacheAfterReadFailure(Base):
    """R0342-WB-05: one long-running process; the evidence file becomes unreadable (or is swapped) with its size and mtime unchanged."""

    def setUp(self):
        super().setUp(); HP._cache.clear(); SI._cache.clear()
        self.th = self.dd / "theses" / "theses.jsonl"; self.cards = self.dd / "changes" / "cards.jsonl"; self.cards.parent.mkdir(parents=True, exist_ok=True)
        self.cards.write_text(json.dumps({"card": {"thesis_id": "NOT-A-THESIS", "old": {}, "new": {}}}) + "\n")

    def test_unreadable_evidence_is_not_answered_from_the_cache(self):
        first = HP.evaluate(self.th)["evidence"]                               # readable: a decision is cached
        st0 = os.stat(self.cards); os.chmod(self.cards, 0)
        st1 = os.stat(self.cards); self.assertEqual((st0.st_size, st0.st_mtime_ns), (st1.st_size, st1.st_mtime_ns))
        with self.assertRaises(PermissionError):                               # never "no evidence" from the earlier answer
            HP.evaluate(self.th)
        os.chmod(self.cards, 0o600)                                            # visibility returns: the decision is made again and is the same as before
        self.assertEqual(HP.evaluate(self.th)["evidence"], first)

    def test_a_swapped_file_of_the_same_size_and_mtime_is_read_again(self):
        a = HP._stat(self.cards); st0 = os.stat(self.cards)
        other = self.cards.with_name("other.jsonl"); other.write_bytes(self.cards.read_bytes().replace(b"NOT-A-THESIS", b"NOT-B-THESIS"))
        os.utime(other, ns=(st0.st_atime_ns, st0.st_mtime_ns)); os.replace(other, self.cards)
        st1 = os.stat(self.cards); self.assertEqual((st0.st_size, st0.st_mtime_ns), (st1.st_size, st1.st_mtime_ns))
        self.assertNotEqual(a, HP._stat(self.cards))

    def test_source_ledger_cache_does_not_hide_a_read_failure(self):
        led = self.tmp / "ledger.jsonl"; led.write_text("")
        self.assertEqual(SI.ledger_records(led)["sources"], {})
        os.chmod(led, 0)
        with self.assertRaises(PermissionError):
            SI.ledger_records(led)


class SnapshotBinding(unittest.TestCase):
    """R0342-WB-04: two workspaces whose snapshots and checksums are individually valid; the procedure binds only this workspace's own."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xc_snap_"))
        for n in ("A", "B"):
            o = PR.init(cls.tmp / n); P.create(K.Desk(o["desk"]), name=f"project {n} (fictional)", question=f"q {n}", cutoff="2026-12-31")
        shutil.copytree(cls.tmp / "A", cls.tmp / "A_snap"); shutil.copytree(cls.tmp / "B", cls.tmp / "B_snap")
        P.create(K.Desk(cls.tmp / "A" / "desk"), name="work after the upgrade (fictional)", question="q2", cutoff="2026-12-31")
        cls.dA, cls.dB = RB.folder_digest(cls.tmp / "A_snap"), RB.folder_digest(cls.tmp / "B_snap")
        (cls.tmp / "A_snap.sha256").write_text(cls.dA + "  -\n")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_own_snapshot_is_bound(self):
        r = RB.bind_snapshot(self.tmp / "A_snap", self.tmp / "A", str(self.tmp / "A_snap.sha256"))
        self.assertEqual((r["verdict"], r["digest"]["matches"], r["build_identity"]), ("BOUND", True, "NOT_RECORDED_IN_SNAPSHOT"))
        self.assertTrue(all(h["state"] == "PREFIX" for h in r["histories"])); self.assertEqual(r["snapshot_counts"]["PROJECT"], 1)

    def test_unrelated_valid_snapshot_is_not_bound(self):
        r = RB.bind_snapshot(self.tmp / "B_snap", self.tmp / "A", self.dB)       # B's snapshot passes against its OWN digest ...
        self.assertTrue(r["digest"]["matches"])
        self.assertEqual((r["verdict"], r["reason"]["code"]), ("NOT_BOUND", "DIVERGES"))   # ... and is still refused for workspace A
        self.assertIn("Do not restore this snapshot", RB.snapshot_text(r, "en")); self.assertIn(f"Ne restaurez pas cette copie{NB}:", RB.snapshot_text(r, "fr"))

    def test_digest_of_another_snapshot_is_a_mismatch(self):
        r = RB.bind_snapshot(self.tmp / "A_snap", self.tmp / "A", self.dB)
        self.assertEqual((r["verdict"], r["reason"]["code"]), ("NOT_BOUND", "DIGEST_MISMATCH"))

    def test_corrupted_truncated_missing_and_empty(self):
        t = pathlib.Path(tempfile.mkdtemp(prefix="c_", dir=self.tmp))
        shutil.copytree(self.tmp / "A_snap", t / "flip"); j = t / "flip/desk/review/research.jsonl"; b = bytearray(j.read_bytes()); b[40] ^= 1; j.write_bytes(bytes(b))
        self.assertEqual(RB.bind_snapshot(t / "flip", self.tmp / "A")["reason"]["code"], "DIVERGES")
        shutil.copytree(self.tmp / "A", t / "short"); j = t / "short/desk/review/research.jsonl"; j.write_bytes(j.read_bytes()[:10])
        self.assertEqual(RB.bind_snapshot(self.tmp / "A_snap", t / "short")["reason"]["code"], "LONGER_THAN_WORKSPACE")
        shutil.copytree(self.tmp / "A", t / "lost"); (t / "lost/desk/review/research.jsonl").unlink()
        self.assertEqual(RB.bind_snapshot(self.tmp / "A_snap", t / "lost")["reason"]["code"], "MISSING_IN_WORKSPACE")
        shutil.copytree(self.tmp / "A_snap", t / "empty")
        for p in (t / "empty/desk").rglob("*.jsonl"):
            p.unlink()
        r = RB.bind_snapshot(t / "empty", self.tmp / "A"); self.assertEqual((r["verdict"], r["reason"]["code"]), ("CANNOT_PROVE", "NO_HISTORY"))
        self.assertIn("cannot be tied to this workspace", RB.snapshot_text(r, "en"))
        from v9.delta.contracts import DeltaRefusal
        for bad in ((t / "nothing_here", self.tmp / "A", None), (self.tmp / "A_snap", self.tmp / "A", "not-a-digest"), (self.tmp / "A", self.tmp / "A", None)):
            with self.assertRaises(DeltaRefusal) as cm:
                RB.bind_snapshot(*bad)
            self.assertEqual(cm.exception.code, "ROLLBACK_SNAPSHOT")

    def test_cli_exit_codes_and_nothing_written(self):
        from v9.delta.cli import main
        before = RB.folder_digest(self.tmp / "A")
        for args, rc_ in ((["--snapshot", str(self.tmp / "A_snap"), "--snapshot-sha256", str(self.tmp / "A_snap.sha256")], 0), (["--snapshot", str(self.tmp / "B_snap")], 4),
                          (["--snapshot", str(self.tmp / "missing")], 1)):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(main(["rollback-check", "--workspace", str(self.tmp / "A"), *args, "--lang", "fr"]), rc_, args)
            self.assertNotIn(str(self.tmp), out.getvalue() + err.getvalue())    # no private path in the output
        self.assertEqual(RB.folder_digest(self.tmp / "A"), before)


if __name__ == "__main__":
    unittest.main()
