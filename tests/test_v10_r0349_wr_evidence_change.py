"""R03-49 wr — R0349-WR-EVCHANGE-01 (order s5: when evidence changes, including same-address revisions: show the affected drafts, preserve
the old answer, withdraw obsolete support, preview the precise change, recompute only after confirmation). FICTIONAL practice workspace
(ZZNR, fictional.invalid); synthetic watch receipts only. Worker check (Claude), not independent.

52b950d9: there is no evidence-change preview (no v9.delta.evchange) and a watch report naming a bound document whose bytes changed at the
same address recomputes at once (COMPUTED_DRAFT, a new thesis version) — no preview, no confirmation, no list of affected drafts or of the
support the new version replaces. Independent expected values: the revised report states 116 where the cited one states 115."""
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import bindings as B, desk as K, practice as PR, thesis as T, watch_adapter as WA, watch_intake as WI
from v9.delta.contracts import DeltaRefusal

URL = "https://fictional.invalid/zznr/q3.htm"


def proposal():
    return {"schema": B.SCHEMA, "entity": "ZZNR", "source_url": URL, "document_class": "FICTIONAL quarterly report", "metric": "FICTIONAL mapping of a reported figure", "unit": "CAD millions", "scale": "1",
            "currency": "CAD", "observation": "2026-09-30", "measure": "DURATION", "available_at": "2026-11-05T12:00:00Z", "target_thesis": "ZZNR-T1",
            "target_path": "obligations.0.schedule.2027", "case_as_of": "2026-12-31", "pattern": r"Cash flows from operating activities\s+(\d+)"}


def tree(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(root).rglob("*")) if p.is_file() and not p.name.endswith(".lock")}


class Base(unittest.TestCase):
    hold = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name)
        o = PR.init(t / "w"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"]); self.q3, self.q3r = o["documents"]["zznr_q3.htm"], o["documents"]["zznr_q3_rev.htm"]
        src = self.root / PR.SRC; f = json.loads((src / "FETCH.json").read_text()); self.rev = next(x for x in f["documents"] if x["name"] == "zznr_q3_rev.htm")
        f["documents"] = [x for x in f["documents"] if x["name"] != "zznr_q3_rev.htm"]; (src / "FETCH.json").write_text(json.dumps(f))
        self.hold_dir = t / "held"; self.hold_dir.mkdir(); shutil.move(str(src / "zznr_q3_rev.htm"), self.hold_dir / "zznr_q3_rev.htm")
        r = B.dry_run(self.d, proposal()); a = B.apply_isolated(self.d, proposal(), r["preview_digest"]); assert a["matches_preview"]   # bound to the cited version (115)
        self.st = T.ThesisStore(self.d.root / "theses"); self.v_bound = self.st.get("ZZNR-T1")["version"]
        if self.hold:
            cf = self.d.root / "changes" / "watch_config.json"; cfg = json.loads(cf.read_text()) if cf.exists() else {}
            cf.write_text(json.dumps(dict(cfg, evidence_change="PREVIEW_FIRST")))
        self.t = t

    def tearDown(self):
        self.tmp.cleanup()

    def deliver(self, at="2026-11-20T12:00:00Z"):                             # the revised report arrives at the SAME address
        d = self.root / "v10/sources/later"; d.mkdir(parents=True, exist_ok=True); shutil.copy(self.hold_dir / "zznr_q3_rev.htm", d / "zznr_q3_rev.htm")
        (d / "FETCH.json").write_text(json.dumps({"documents": [dict(self.rev, available_at=at)]}))

    def watch_report(self, fid="wr-synthetic-1"):                             # a synthetic watch receipt naming the document
        inbox = self.t / f"inbox-{fid}"; inbox.mkdir()
        b = json.dumps({"schema": WI.REPORT_SCHEMA, "observed_at": "2026-11-22T00:00:00Z", "findings": [{"id": fid, "source": URL, "fact": "FICTIONAL: the report was revised", "decision": "WATCH"}]}, sort_keys=True).encode()
        (inbox / f"report-{hashlib.sha256(b).hexdigest()}.json").write_bytes(b)
        res = WA.import_reports(self.d.root, inbox=inbox, receipts=self.t / f"rc-{fid}", roots=B._roots(self.d), offline=False)
        return res["reports"][0]["findings"][0]


class DefaultIsUnchanged(Base):
    hold = False

    def test_without_opt_in_the_watch_still_computes_at_once(self):
        self.deliver(); f = self.watch_report()
        self.assertEqual(f["state"], "COMPUTED_DRAFT"); self.assertGreater(self.st.get("ZZNR-T1")["version"], self.v_bound)


class PreviewFirst(Base):
    def test_watch_holds_the_change_and_writes_no_draft(self):
        self.deliver(); f = self.watch_report()
        self.assertEqual(f["state"], "HELD_FOR_PREVIEW")                                                    # 52b950d9: COMPUTED_DRAFT
        self.assertEqual(self.st.get("ZZNR-T1")["version"], self.v_bound)

    def test_preview_shows_change_drafts_answers_and_withdrawn_support_without_writing(self):
        from v9.delta import evchange as E                                                                  # 52b950d9: ModuleNotFoundError
        self.assertEqual(E.preview(self.d, URL)["status"], "NO_CHANGE")                                     # the cited version is current
        self.deliver(); before = tree(self.d.root); p = E.preview(self.d, URL)
        self.assertEqual(tree(self.d.root), before); self.assertEqual(p["writes"], "NONE")
        self.assertEqual(p["status"], "CHANGE_PENDING"); self.assertEqual(p["snapshot"]["sha256"], self.q3r)
        self.assertEqual([(x["old"], x["new"]) for x in p["predicted"]["changed"]], [("115", "116")])
        d = next(x for x in p["affected_drafts"] if x["thesis_id"] == "ZZNR-T1")
        self.assertTrue(d["bound"]); self.assertEqual(d["version_now"], self.v_bound)
        self.assertEqual(d["answer_now"]["version"], self.v_bound); self.assertIsNotNone(d["answer_after_confirmation"])
        self.assertIn({"thesis_id": "ZZNR-T1", "version": self.v_bound, "sha256": self.q3, "replaced_by": self.q3r, "state": "WITHDRAWN_ON_CONFIRMATION"}, p["withdrawn_support"])
        self.assertTrue(p["preview_digest"])

    def test_confirm_recomputes_once_matching_the_preview_and_keeps_the_old_answer(self):
        from v9.delta import evchange as E
        self.deliver(); self.watch_report(); p = E.preview(self.d, URL)
        c = E.confirm(self.d, URL, p["preview_digest"])
        self.assertTrue(c["matches_preview"]); self.assertEqual(c["changed_theses"], ["ZZNR-T1"]); self.assertTrue(c["old_answers_preserved"])
        old = self.st.get("ZZNR-T1", self.v_bound); self.assertEqual(old["version"], self.v_bound)          # the earlier version stays readable
        case = self.st.case(self.st.get("ZZNR-T1")["spec"]["case"]["digest"])
        new_src = next(s for s in case["sources"] if s.get("sha256") == self.q3r)
        self.assertEqual(new_src.get("supersedes_sha256"), [self.q3]); self.assertEqual(new_src["available_at"], "2026-11-20T12:00:00Z")
        self.assertEqual(E.preview(self.d, URL)["status"], "NO_CHANGE")
        with self.assertRaises(DeltaRefusal) as cm:
            E.confirm(self.d, URL, p["preview_digest"])
        self.assertEqual(cm.exception.code, "EVIDENCE_NOTHING_TO_CONFIRM")

    def test_a_stale_preview_writes_nothing(self):
        from v9.delta import evchange as E
        self.deliver(); p = E.preview(self.d, URL)
        self.deliver(at="2026-11-21T12:00:00Z")                                                             # same bytes, another recorded availability
        before = tree(self.d.root)
        with self.assertRaises(DeltaRefusal) as cm:
            E.confirm(self.d, URL, p["preview_digest"])
        self.assertEqual(cm.exception.code, "EVIDENCE_PREVIEW_STALE"); self.assertEqual(tree(self.d.root), before)

    def test_customer_text_both_languages(self):
        from v9.delta import evchange as E
        self.deliver(); p = E.preview(self.d, URL)
        en, fr = E.render(p, "en"), E.render(p, "fr")
        self.assertIn("115 → 116", en); self.assertIn("Answer now (kept)", en); self.assertIn("Nothing has been recomputed", en)
        self.assertIn("115 → 116", fr); self.assertIn("Réponse actuelle (conservée)", fr); self.assertIn("Rien n’a été recalculé", fr)
        self.assertIn(" : ", fr); self.assertNotIn(" ; ", fr); self.assertNotIn("'", fr)
        for page in (en, fr):
            self.assertNotIn("obligations.0", page); self.assertNotIn("/tmp", page); self.assertNotIn("WITHDRAWN_ON", page); self.assertNotIn("Traceback", page)


if __name__ == "__main__":
    unittest.main()
