"""R03-52 xr (ENG-R0352-08, the R0348:W-J-01 remainder): a workspace's research history that was copied from another workspace, emptied,
cut back to an earlier line, or changed without changing any record's digest was read silently. New records are written as
research-record/2 (workspace-bound byte chain + head); the reader refuses each case with a typed stored-data refusal and writes nothing.
Records saved in the /1 format read exactly as before. Expected outcomes are written from the order text, not from product output.
All data FICTIONAL (temporary folders only)."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import contracts as C, desk as K, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal

BODY = lambda n: {"text": f"fictional note {n}", "about": "ZZFIX (fictional)"}                     # noqa: E731


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0352xr_hist_"))
        self.a = self.tmp / "deskA"; self.b = self.tmp / "deskB"; self.a.mkdir(); self.b.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def saved(self, root, n=2):
        st = R.ResearchStore(root)
        for i in range(n):
            st.save("NOTE", BODY(i))
        return st

    def code(self, root):
        with self.assertRaises(DeltaRefusal) as cm:
            R.ResearchStore(root).records()
        return cm.exception.code

    def snapshot(self, root):
        d = pathlib.Path(root) / "review"
        return {p.name: p.read_bytes() for p in sorted(d.iterdir()) if p.is_file()}


class CleanControl(_Base):
    def test_new_records_are_bound_and_read_back(self):
        st = self.saved(self.a, 3); rs = R.ResearchStore(self.a).records()
        self.assertEqual([r["id"] for r in rs], ["NT-1", "NT-2", "NT-3"])
        self.assertEqual({r["schema"] for r in rs}, {"yuclaw.research-record/2"})
        self.assertEqual([r["chain"]["seq"] for r in rs], [1, 2, 3])
        self.assertTrue(st.identity_path.is_file() and st.head_path.is_file())
        self.assertEqual(st.save("NOTE", BODY(0))["id"], "NT-1")                                        # the same save twice: one record
        self.assertEqual(len(R.ResearchStore(self.a).records()), 3)

    def test_whole_workspace_copy_reads(self):
        self.saved(self.a); shutil.copytree(self.a / "review", self.b / "review", dirs_exist_ok=True)
        self.assertEqual(len(R.ResearchStore(self.b).records()), 2)                                   # a whole copy (a backup restore) is the same history


class ConcurrentSave(_Base):
    def test_a_save_between_the_line_read_and_the_head_read_is_not_damage(self):
        """Found by the full suite (test_v10_r0345_zc_authority parallel saves, 1 in 3 runs): a reader that read the lines just before
        another save appended one and rewrote the head counted only its own lines against the new head (JOURNAL_DAMAGED)."""
        from v9.delta import jsonl_tail as JT
        self.saved(self.a, 2); st = R.ResearchStore(self.a); real = JT.records
        def records_then_save(path):
            out = real(path); JT.records = real; R.ResearchStore(self.a).save("NOTE", BODY(9)); return out   # one save lands between the reads
        JT.records = records_then_save
        try:
            got = st.records()
        finally:
            JT.records = real
        self.assertEqual([r["id"] for r in got], ["NT-1", "NT-2"]); self.assertEqual(len(R.ResearchStore(self.a).records()), 3)


class OldFormatUnchanged(_Base):
    def old_line(self, n):
        rec = {"schema": "yuclaw.research-record/1", "kind": "NOTE", "id": f"NT-{n}", "revision": 1, "parent_revision": None, "name": "", "supersedes": None, "is_owner_decision": False, "body": BODY(n)}
        rec["record_digest"] = w.digest({k: v for k, v in rec.items() if k != "id"}); rec["created_at"] = "2026-12-01T00:00:00Z"
        return json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n"

    def test_v1_history_reads_exactly_as_before_and_writes_no_marker(self):
        (self.a / "review").mkdir(); p = self.a / "review" / "research.jsonl"; p.write_text(self.old_line(1) + self.old_line(2))
        rs = R.ResearchStore(self.a).records()
        self.assertEqual([(r["id"], r["schema"]) for r in rs], [("NT-1", "yuclaw.research-record/1"), ("NT-2", "yuclaw.research-record/1")])
        self.assertEqual(sorted(x.name for x in (self.a / "review").iterdir()), ["research.jsonl"])

    def test_first_new_save_chains_over_old_lines(self):
        (self.a / "review").mkdir(); p = self.a / "review" / "research.jsonl"; p.write_text(self.old_line(1))
        R.ResearchStore(self.a).save("NOTE", BODY(7)); self.assertEqual(len(R.ResearchStore(self.a).records()), 2)
        t = p.read_text(); p.write_text(t.replace('"kind": "NOTE"', '"kind":  "NOTE"', 1))             # same JSON, same digest, other bytes
        self.assertEqual(self.code(self.a), "JOURNAL_DAMAGED")


class Refused(_Base):
    def test_emptied(self):
        self.saved(self.a); (self.a / "review" / "research.jsonl").write_bytes(b"")
        self.assertEqual(self.code(self.a), "HISTORY_INCOMPLETE")

    def test_cut_back_to_an_earlier_line(self):
        self.saved(self.a, 3); p = self.a / "review" / "research.jsonl"; ls = p.read_bytes().split(b"\n")
        p.write_bytes(b"\n".join(ls[:2]) + b"\n")
        self.assertEqual(self.code(self.a), "HISTORY_INCOMPLETE")

    def test_deleted(self):
        self.saved(self.a); (self.a / "review" / "research.jsonl").unlink()
        self.assertEqual(self.code(self.a), "HISTORY_MISSING")

    def test_copied_from_another_workspace(self):
        self.saved(self.a, 1); self.saved(self.b, 2)
        shutil.copy2(self.b / "review" / "research.jsonl", self.a / "review" / "research.jsonl")
        self.assertEqual(self.code(self.a), "HISTORY_OTHER_WORKSPACE")
        shutil.copy2(self.b / "review" / "research.head.json", self.a / "review" / "research.head.json")
        self.assertEqual(self.code(self.a), "HISTORY_OTHER_WORKSPACE")

    def test_lines_reordered(self):
        self.saved(self.a, 2); p = self.a / "review" / "research.jsonl"; ls = p.read_bytes().split(b"\n")
        p.write_bytes(ls[1] + b"\n" + ls[0] + b"\n")
        self.assertEqual(self.code(self.a), "JOURNAL_DAMAGED")

    def test_middle_line_removed_is_damage_not_loss(self):
        self.saved(self.a, 3); p = self.a / "review" / "research.jsonl"; ls = p.read_bytes().split(b"\n")
        p.write_bytes(ls[0] + b"\n" + ls[2] + b"\n")
        self.assertEqual(self.code(self.a), "JOURNAL_DAMAGED")

    def test_interrupted_last_save_still_reads_then_saves(self):
        self.saved(self.a, 2); p = self.a / "review" / "research.jsonl"; b = p.read_bytes(); p.write_bytes(b[:-25])   # a write killed inside the last line
        self.assertEqual(len(R.ResearchStore(self.a).records()), 1)                                         # R0339-WB-JOURNAL rule, as before
        R.ResearchStore(self.a).save("NOTE", BODY(8)); self.assertEqual([r["chain"]["seq"] for r in R.ResearchStore(self.a).records()], [1, 2])

    def test_head_or_identity_removed(self):
        # lead follow-up (R03-52): a typed code of its own with the owner restart offered (tests/test_v10_r0352_xr_marker.py)
        self.saved(self.a); (self.a / "review" / "research.head.json").unlink()
        self.assertEqual(self.code(self.a), "HISTORY_MARKER_MISSING")
        shutil.rmtree(self.a / "review"); self.saved(self.a); (self.a / "review" / "research.identity.json").unlink()
        self.assertEqual(self.code(self.a), "HISTORY_MARKER_MISSING")

    def test_nothing_written_when_refused(self):
        self.saved(self.a); p = self.a / "review" / "research.jsonl"; p.write_bytes(b""); before = self.snapshot(self.a)
        with self.assertRaises(DeltaRefusal) as cm:
            R.ResearchStore(self.a).save("NOTE", BODY(9))
        self.assertEqual(cm.exception.code, "HISTORY_INCOMPLETE"); self.assertEqual(self.snapshot(self.a), before)


class Wording(unittest.TestCase):
    def test_new_code_is_a_stored_data_failure_in_en_and_fr(self):
        self.assertEqual(C.READ_FAILURES.get("HISTORY_OTHER_WORKSPACE"), 503)
        exc = DeltaRefusal("HISTORY_OTHER_WORKSPACE", "x")
        en, fr = K.refusal_html(exc, "en"), K.refusal_html(exc, "fr")
        self.assertIn('data-refusal="HISTORY_OTHER_WORKSPACE"', en); self.assertIn("another workspace", en)
        self.assertIn("autre espace", fr); self.assertNotIn(" :", fr.replace("&#x27;", "’"))


if __name__ == "__main__":
    unittest.main()
