"""R03-44 yf (order §13, XA-INT-ALTURL). Worker check (Claude), not independent. FICTIONAL practice data only.
1. A mirror address serving bytes that are ALREADY in the current case (applied from the original address) was predicted and reported as
   COMPUTED_DRAFT with the reason 'an earlier interrupted import of this snapshot produced this case version; completed once', and the
   preview listed the target question under 'Gets a new draft version' although nothing was interrupted and no version was made.
   Now: NO_FINANCIAL_CHANGE, the reason names the address the bytes were recorded from, and no question is listed as getting a draft.
2. A revision delivered ONLY at a mirror address was saved without `supersedes_sha256`: the mirror was a different identity from the
   original address the source index records for those very bytes. The recorded publication address now counts as the same address.
3. One fictional case each for the chronology controls (multiple timestamps, date-only, offsets, after-cutoff revision, correction,
   conflicting statements), through the importer's own rule functions. The approved date-only reading (UTC day) is unchanged (CHRONO-03)."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import binding_view as BV, bindings as B, desk as K, practice as PR, thesis as T, watch_adapter as WA

URL = "https://fictional.invalid/zznr/q3.htm"
MIRROR = "https://fictional.invalid/mirror/zznr_q3_rev.htm"
PATH = "obligations.0.schedule.2027"


def proposal(url):
    return {"schema": B.SCHEMA, "entity": "ZZNR", "source_url": url, "document_class": "FICTIONAL quarterly report", "metric": "FICTIONAL mapping of a reported figure", "unit": "CAD millions",
            "scale": "1", "currency": "CAD", "observation": "2026-09-30", "measure": "DURATION", "available_at": "2026-11-05T12:00:00Z", "target_thesis": "ZZNR-T1", "target_path": PATH,
            "case_as_of": "2026-12-31", "pattern": r"Cash flows from operating activities\s+(\d+)"}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name)
        o = PR.init(t / "w"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"]); self.q3, self.q3r = o["documents"]["zznr_q3.htm"], o["documents"]["zznr_q3_rev.htm"]
        src = self.root / PR.SRC; f = json.loads((src / "FETCH.json").read_text()); self.rev = next(x for x in f["documents"] if x["name"] == "zznr_q3_rev.htm")
        f["documents"] = [x for x in f["documents"] if x["name"] != "zznr_q3_rev.htm"]; (src / "FETCH.json").write_text(json.dumps(f))
        self.hold = t / "held"; self.hold.mkdir(); shutil.move(str(src / "zznr_q3_rev.htm"), self.hold / "zznr_q3_rev.htm")

    def tearDown(self):
        self.tmp.cleanup()

    def deliver(self, folder, url, retrieved="2026-11-21T01:00:00Z"):    # a later delivery log without its own availability time
        d = self.root / "v10/sources" / folder; d.mkdir(parents=True); shutil.copy(self.hold / "zznr_q3_rev.htm", d / "zznr_q3_rev.htm")
        ent = dict(self.rev, url=url, final_url=url, retrieved_at=retrieved); ent.pop("available_at", None)
        (d / "FETCH.json").write_text(json.dumps({"documents": [ent]}))

    def current(self):
        st = T.ThesisStore(self.d.root / "theses"); cur = st.get("ZZNR-T1"); return st, cur, st.case(cur["spec"]["case"]["digest"])


class MirrorOfAppliedBytes(_Base):
    def test_mirror_is_no_financial_change_with_a_true_reason(self):
        self.deliver("rev", URL); r = B.dry_run(self.d, proposal(URL)); a = B.apply_isolated(self.d, proposal(URL), r["preview_digest"])
        self.assertEqual((a["changed_theses"], self.current()[1]["version"]), (["ZZNR-T1"], 2))
        self.deliver("mirror", MIRROR, retrieved="2026-11-23T01:00:00Z")
        pm = B.dry_run(self.d, proposal(MIRROR))
        self.assertEqual(pm["predicted"]["state"], "NO_FINANCIAL_CHANGE")                           # cb0937ea: COMPUTED_DRAFT
        self.assertNotIn("interrupted", pm["predicted"]["reason"]); self.assertIn(URL, pm["predicted"]["reason"])
        self.assertEqual(pm["affected"]["gets_new_draft_version"], [])                                # cb0937ea: ["ZZNR-T1"]
        for lang, label in (("en", "Gets a new draft version"), ("fr", "Reçoit une nouvelle version de brouillon")):
            html = BV._dry_html(self.d, pm, lang, None, {})
            self.assertIn(label, html); seg = html.split(label, 1)[1].split("</li>", 1)[0]; self.assertNotIn("ZZNR-T1", seg)
        am = B.apply_isolated(self.d, proposal(MIRROR), pm["preview_digest"])
        self.assertTrue(am["matches_preview"]); self.assertEqual(am["changed_theses"], []); self.assertEqual(self.current()[1]["version"], 2)

    def test_genuine_interruption_keeps_its_recovery_wording(self):
        """Control: the recovery path itself is unchanged when the bytes were recorded from THIS address and a card is missing."""
        self.deliver("rev", URL); r = B.dry_run(self.d, proposal(URL))
        B._append_rule(self.d.root, B.to_rule(proposal(URL)))
        inbox = pathlib.Path(self.tmp.name) / "inbox"; inbox.mkdir(); b, sha = B._sim_report(URL, "f-1"); (inbox / f"report-{sha}.json").write_bytes(b)
        rc = pathlib.Path(self.tmp.name) / "rc"
        s1 = WA.import_reports(self.d.root, inbox=inbox, receipts=rc, roots=B._roots(self.d), offline=False, fail_after="spec_saved")
        self.assertEqual(s1["reports"][0]["state"], "FAILED_RETRYABLE")
        f = WA.import_reports(self.d.root, inbox=inbox, receipts=rc, roots=B._roots(self.d), offline=False)["reports"][0]["findings"][0]
        self.assertEqual((f["state"], f.get("recovered"), f["drafts"][0]["status"]), ("COMPUTED_DRAFT", True, "RECOVERED_CARD"))
        self.assertIn("interrupted", f["reason"]); self.assertTrue(r["predicted"]["state"] == "COMPUTED_DRAFT")


class RevisionOnlyAtMirror(_Base):
    def test_mirror_revision_keeps_the_original_identity_and_chronology(self):
        self.deliver("mirror-only", MIRROR, retrieved="2026-11-23T01:00:00Z")
        r = B.dry_run(self.d, proposal(MIRROR))
        self.assertEqual([(c["path"], str(c["old"]), str(c["new"])) for c in r["predicted"]["changed"]], [(PATH, "100", "116")])
        self.assertEqual(next(c for c in r["checks"] if c["check"] == "chronology")["available_at"], "2026-11-20T12:00:00Z")   # own publication, not the typed time
        a = B.apply_isolated(self.d, proposal(MIRROR), r["preview_digest"]); self.assertTrue(a["matches_preview"])
        st, cur, case = self.current(); ent = next(s for s in case["sources"] if s.get("sha256") == self.q3r)
        self.assertEqual((cur["version"], str(WA._get(case, PATH)), ent["url"], ent["available_at"]), (2, "116", MIRROR, "2026-11-20T12:00:00Z"))
        self.assertEqual(ent.get("supersedes_sha256"), [self.q3])                                     # cb0937ea: absent
        self.assertEqual(str(case.get("information_cutoff")), "2026-12-31")
        v1 = st.get("ZZNR-T1", 1); self.assertEqual(str(WA._get(st.case(v1["spec"]["case"]["digest"]), PATH)), "100")


class ChronologyControls(unittest.TestCase):
    """One fictional case per control (expected values: evidence yf/EXPECTED/EXPECTED_ALTURL.json, written before the run)."""
    CASES = (("date-only (approved UTC-day reading)", "2026-12-31", "2026-12-31", "WITHIN_CUTOFF", "SOURCE_CORRECTION"),
             ("offset west: 20:00 -05:00 is the next UTC day", "2026-12-31T20:00:00-05:00", "2026-12-31", "AFTER_CUTOFF", "NEW_DISCLOSURE"),
             ("offset east: 08:00 +14:00 is the previous UTC day", "2027-01-01T08:00:00+14:00", "2026-12-31", "WITHIN_CUTOFF", "SOURCE_CORRECTION"),
             ("revision published after the research cutoff", "2026-11-20T12:00:00Z", "2026-11-10", "AFTER_CUTOFF", "NEW_DISCLOSURE"),
             ("correction available within the cutoff", "2026-11-05T12:00:00Z", "2026-11-10", "WITHIN_CUTOFF", "SOURCE_CORRECTION"))

    def test_relation_and_kind(self):
        for name, avail, cut, rel, kind in self.CASES:
            with self.subTest(name):
                self.assertEqual((WA.cutoff_relation(avail, cut), WA.revision_kind(avail, {"information_cutoff": cut})), (rel, kind))

    def test_multiple_and_conflicting_recorded_times(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); root = pathlib.Path(o["root"]); q3r = o["documents"]["zznr_q3_rev.htm"]
            ip = root / "v10/sources/index_r0312/SOURCE_INDEX.json"; idx = json.loads(ip.read_text()); pubs = idx["documents"][q3r]["publication"]
            pubs.append(dict(pubs[0], source_id="fictional:second-record", published_at="2026-11-22T09:00:00Z")); ip.write_text(json.dumps(idx))
            snap = {"sha256": q3r, "available_at": None}
            self.assertEqual(WA.snapshot_available_at(o["desk"], snap, "2026-11-05T12:00:00Z"), "2026-11-22T09:00:00Z")          # latest; never earlier
            pubs[:] = [dict(pubs[0], published_at="2026-11-09T10:00:00Z"), dict(pubs[0], source_id="fictional:conflict", published_at="2026-11-11T10:00:00Z")]; ip.write_text(json.dumps(idx))
            got = WA.snapshot_available_at(o["desk"], snap, "2026-11-01T00:00:00Z")
            self.assertEqual((got, WA.cutoff_relation(got, "2026-11-10")), ("2026-11-11T10:00:00Z", "AFTER_CUTOFF"))


if __name__ == "__main__":
    unittest.main()
