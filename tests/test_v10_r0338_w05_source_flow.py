"""R03-38 W05: a changed source arrives -> impact preview (old/new document identity, publication and availability at the cutoff,
the inventory by category, remaining uncertainty) -> an explicitly saved new draft. Fictional practice workspace only (isolated); the
synthetic documents below are written by this test and are not issuer documents. Watch reports are synthetic and imported from a
temporary inbox only."""
import hashlib
import json
import os
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, fplan as F, practice as PR, research as R, revision_view as RV, srcindex as SI, srcrev as SR
from v9.delta.contracts import DeltaRefusal

URL = "https://fictional.invalid/zzfx/obligations.htm"
EARLY = {"date": "2026-11-25", "calendar": "UTC_END_OF_DAY"}       # after S0 (2026-11-20) and before S1 (2026-12-01)
LATE = {"date": "2026-12-05", "calendar": "UTC_END_OF_DAY"}


def tree(root) -> dict:
    """Every file and folder under the workspace with size and mtime: a read-only route must leave this identical."""
    out = {}
    for dp, dns, fns in os.walk(root):
        for n in dns + fns:
            p = pathlib.Path(dp) / n; s = p.stat(); out[str(p)] = (s.st_size, s.st_mtime_ns, p.is_dir())
    return out


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"])
        self.st = R.ResearchStore(self.d.root); self.f = PR.seed_f15(self.d, self.root); self.s0, self.s1 = self.f["documents"]["s0"], self.f["documents"]["s1"]; self.pid = self.f["project"]

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, name, html, *, pub="2026-12-01T12:00:00Z", ret="2026-12-02T01:00:00Z", write=True, url=URL):
        """A synthetic document added to this isolated archive (and, with write=False, an index entry whose bytes were never archived)."""
        b = html.encode(); sha = hashlib.sha256(b).hexdigest()
        if write:
            (self.root / PR.SRC / name).write_bytes(b)
        ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text())
        idx["documents"][sha] = {"bytes": len(b), "derived_from": [], "events": [{"content_type": "text/html", "final_url": url, "log": "synthetic (R03-38 test)", "reconstructed": False, "retrieved_at": ret, "url": url}],
                                 "media_type": "text/html", "paths": [f"{PR.SRC}/{name}"], "roles": ["FIXTURE"], "sha256": sha,
                                 "publication": [{"source_id": f"fictional:{name}", "version": 1, "url": url, "title": name, "form": "FICTIONAL", "issuer": "fictional", "accession": None, "published_at": pub, "published_at_status": "OBSERVED", "rights": "FICTIONAL"}] if pub else []}
        ip.write_text(json.dumps(idx, sort_keys=True)); return sha

    def doc(self, caption, rows, head=None):
        return PR._doc("Fixture Co obligations (synthetic R03-38)", PR._t(caption, [head or PR.F15_DUE], rows))

    def pv(self, new, cutoff=None, old=None):
        return SR.preview_document(self.d, old or self.s0, new, project=self.pid, cutoff=cutoff)

    def disp(self, pv):
        return {x["key"].split("@")[0]: x for x in pv["partition"]}

    def page(self, lang, **q):
        b = RV.v_revisions(self.d, lang, {k: [v] for k, v in dict(pid=self.pid, **q).items()}, "tok")
        return b.decode() if isinstance(b, bytes) else b


class DocumentsAndAvailability(Flow):
    def test_same_url_different_bytes_shows_both_identities_and_the_cutoff_decides_save(self):
        pv = self.pv(self.s1, EARLY); dd = pv["documents"]
        self.assertEqual(dd["relation"]["code"], "SAME_ADDRESS_DIFFERENT_BYTES")
        self.assertEqual((dd["old"]["sha256"], dd["old"]["published_at"], dd["old"]["urls"]), (self.s0, "2026-11-20T12:00:00Z", [URL]))
        self.assertEqual((dd["new"]["sha256"], dd["new"]["published_at"]), (self.s1, "2026-12-01T12:00:00Z"))
        self.assertEqual([r_["retrieved_at"] for r_ in dd["new"]["retrievals"]], ["2026-12-02T01:00:00Z"])
        self.assertEqual((dd["old"]["availability"]["state"], dd["new"]["availability"]["state"]), ("AVAILABLE", "UNAVAILABLE"))
        self.assertEqual(pv["save_blocked"]["code"], "SRCREV_NOT_AVAILABLE_AT_CUTOFF")
        before = tree(self.root)
        with self.assertRaises(DeltaRefusal) as cm:
            SR.save(self.d, pv, project=self.pid)
        self.assertEqual(cm.exception.code, "SRCREV_NOT_AVAILABLE_AT_CUTOFF"); self.assertEqual(tree(self.root), before)          # nothing written
        ok = self.pv(self.s1, LATE); self.assertIsNone(ok["save_blocked"]); self.assertEqual(ok["documents"]["new"]["availability"]["state"], "AVAILABLE")
        self.assertIsNone(self.pv(self.s1)["save_blocked"])                                                                         # no cutoff: drafts as of now

    def test_unknown_publication_is_not_availability_even_if_retrieved_before_the_cutoff(self):
        sha = self.add("syn_nopub.htm", self.doc(PR.USD, [["Payment due", "29"], ["Service fee", "4"]]), pub=None, ret="2026-11-21T02:00:00Z")
        pv = self.pv(sha, EARLY)
        self.assertEqual(pv["documents"]["new"]["publication_status"], "NOT_STATED"); self.assertEqual(pv["documents"]["new"]["availability"]["state"], "UNKNOWN")
        self.assertEqual(pv["save_blocked"]["state"], "UNKNOWN")

    def test_duplicate_arrival_is_one_document_and_identical_bytes_revise_nothing(self):
        ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text())
        idx["documents"][self.s0]["events"].append({"content_type": "text/html", "final_url": URL, "log": "synthetic second retrieval", "reconstructed": False, "retrieved_at": "2026-12-03T01:00:00Z", "url": URL})
        ip.write_text(json.dumps(idx, sort_keys=True))
        self.assertEqual(sum(1 for s in SI.snapshots(self.d.root, URL) if s["sha256"] == self.s0), 1)
        html = self.page("en", go="1", mode="doc", doc_old=self.s0, doc_new=self.s0)
        self.assertIn(f'data-arrival-dup="{self.s0}"', html); self.assertNotIn(f'data-arrival="{self.s0}:{self.s0}"', html)
        self.assertIn('data-refused="SRCREV_NO_CHANGE"', html); self.assertIn('data-doc-relation="IDENTICAL_BYTES"', html)
        with self.assertRaises(DeltaRefusal) as cm:
            self.pv(self.s0)
        self.assertEqual(cm.exception.code, "SRCREV_NO_CHANGE")

    def test_missing_archived_bytes_new_is_refused_and_old_is_stated_as_uncertainty(self):
        gone = self.add("syn_gone.htm", self.doc(PR.USD, [["Payment due", "29"]]), write=False)
        html = self.page("en", go="1", mode="doc", doc_old=self.s0, doc_new=gone)
        self.assertIn(f'data-arrival="{self.s0}:{gone}" data-arrival-bytes="NOT_ON_FILE"', html); self.assertIn('data-refused="SRCREV_INPUT"', html)
        (self.root / PR.SRC / "zzfx_s0.htm").unlink()                                                     # the OLD pinned bytes disappear from the archive
        pv = self.pv(self.s1)
        self.assertEqual(pv["documents"]["old"]["bytes_state"], "SOURCE_MISSING")
        self.assertIn("old document", [u["key"] for u in pv["by_category"]["categories"]["uncertainty"]])


class Inventory(Flow):
    def test_categories_cover_claims_inputs_calculations_briefs_exports_packages_and_uncertainty(self):
        pv = self.pv(self.s1); bc = pv["by_category"]; c = bc["categories"]; f = self.f
        keys = lambda cat: sorted(x["key"].split("@")[0] for x in c[cat])
        self.assertEqual(keys("claims"), sorted(["CB-1", "CB-2", f["C1"], f["C2"]]))
        self.assertEqual(keys("calculations"), sorted([f["P1"], f["P2"], f["P3"], f["P9"]]))
        self.assertEqual(keys("briefs"), sorted([f["B1"], f["B2"]])); self.assertEqual(keys("workbook_exports"), [f["X1"]])
        self.assertIn([f["H1"]], [[x["key"].split("@")[0]] for x in c["uncertainty"]])
        due = [x for x in c["inputs"] if x["item"] == "DUE"]; self.assertEqual(sorted((x["old"], x["new"]) for x in due), [("30", "28"), ("30", "28")])
        self.assertTrue(any(x.get("warning") == "SUPPORTING_CONTEXT_CHANGED" for x in c["inputs"]))
        self.assertTrue(bc["packages"]["exported_on_download"]); self.assertEqual(c["questions"], []); self.assertEqual(c["etf_relationships"], [])
        n = sum(len(v) for k, v in c.items() if k not in ("inputs", "questions", "uncertainty")); self.assertEqual(n, pv["manifest"]["union"])   # every partition member is in exactly one category
        for lang in ("en", "fr"):
            html = self.page(lang, go="1", mode="doc", doc_old=self.s0, doc_new=self.s1)
            for cat in ("claims", "inputs", "questions", "calculations", "briefs", "workbook_exports", "etf_relationships", "packages", "uncertainty"):
                self.assertIn(f'data-category="{cat}"', html)
            self.assertIn('data-package-note="1"', html); self.assertIn('data-documents="1"', html)
        self.assertIn("d’une date limite", self.page("fr", go="1", mode="doc", doc_old=self.s0, doc_new=self.s1))

    def test_etf_holdings_and_company_links_pinned_to_the_document_are_traced_not_unknown(self):
        snap = {"schema": "yuclaw.etf-holdings/1", "fund": "ZZEF", "as_of": "2026-11-20", "weight_basis": "NAV", "coverage": "PARTIAL", "fictional": True, "project": self.pid,
                "identity": {"exchange": "TSX (fictional)", "share_class": "common units", "trading_currency": "CAD"}, "positions": [{"type": "DIRECT_EQUITY", "issuer": "ZZFX", "weight": "0.05"}, {"type": "UNKNOWN", "weight": "0.95"}],
                "source": {"doc_sha256": self.s0, "bytes_verified": True, "publication": {"date": "2026-11-20", "calendar": "UTC_END_OF_DAY"}}}
        h = self.st.save("ETF_HOLDINGS", snap, name="Holdings (synthetic, pinned to S0)")
        link = self.st.save("COMPANY_LINK", {"schema": "yuclaw.company-etf-link/1", "project": self.pid, "fund": "ZZEF", "company": "ZZFX", "relationship": "DIRECT",
                                             "condition": {"kind": "DOCUMENT_STATEMENT", "issuer": "ZZFX", "statement": {"doc_sha256": self.s0, "quote": "Payment due"}, "condition_digest": "x"},
                                             "snapshots": {"ZZEF": {"id": h["id"], "rev": h["revision"]}}}, name="ZZFX in ZZEF (synthetic)")
        pv = self.pv(self.s1); dp = self.disp(pv)
        self.assertEqual((dp[h["id"]]["disposition"], dp[h["id"]]["reason"]), ("UNRESOLVED", "HOLDINGS_RELOAD_REQUIRED"))
        self.assertEqual(dp[link["id"]]["disposition"], "NOT_VERSIONED_BY_DESIGN"); self.assertNotIn(link["id"], pv["impact"]["impact_unknown"])
        self.assertEqual(sorted(x["key"].split("@")[0] for x in pv["by_category"]["categories"]["etf_relationships"]), sorted([h["id"], link["id"]]))
        self.assertIn(h["id"], [x["key"].split("@")[0] for x in pv["by_category"]["categories"]["uncertainty"]])


class SyntheticChanges(Flow):
    def test_changed_units_currency_and_period_never_flow_into_a_plan(self):
        th = self.add("syn_units.htm", self.doc("(in thousands of U.S. dollars)", [["Payment due", "30000"], ["Service fee", "4000"]]))
        dp = self.disp(self.pv(th))
        for p in ("P1", "P2"):
            self.assertEqual((dp[self.f[p]]["disposition"], dp[self.f[p]]["reason"]), ("UNRESOLVED", "CONTEXT_UNIT_OR_CURRENCY_CONFLICT"))
        cad = self.add("syn_cad.htm", self.doc(PR.CAD, [["Payment due", "30"], ["Service fee", "4"]]))
        self.assertEqual(self.disp(self.pv(cad))[self.f["P1"]]["reason"], "CONTEXT_UNIT_OR_CURRENCY_CONFLICT")
        per = self.add("syn_period.htm", self.doc(PR.USD, [["Payment due", "30"], ["Service fee", "4"]], head="February 3, 2027"))
        self.assertEqual(self.disp(self.pv(per))[self.f["C1"]]["reason"], "LOCATOR_NOT_FOUND")

    def test_changed_entity_in_an_association_is_a_context_conflict_never_no_change(self):
        a = SR.snapshot(entity="ZZ Fixture Co", currency="USD", unit_scale="USD_million", value="30", period={"end": "2027-01-03"})
        b = SR.snapshot(entity="ZZ Fixture Holdings", currency="USD", unit_scale="USD_million", value="30", period={"end": "2027-01-03"})
        dif = SR.diff(a, b); self.assertEqual((dif["class"], dif["support"]), ("CONTEXT_CONFLICT", "BLOCKED"))

    def test_conflicting_facts_and_withdrawn_support_stay_unresolved(self):
        cf = self.add("syn_conflict.htm", self.doc(PR.USD, [["Payment due", "30"], ["Payment due", "31"], ["Service fee", "4"]]))
        self.assertEqual(self.disp(self.pv(cf))[self.f["C1"]]["reason"], "LOCATOR_AMBIGUOUS")
        dp = self.disp(self.pv(self.f["documents"]["s1_missing"]))
        self.assertEqual(dp[self.f["C1"]]["reason"], "LOCATOR_NOT_FOUND"); self.assertEqual(dp[self.f["P1"]]["disposition"], "UNRESOLVED")

    def test_wrong_quote_location_the_old_position_is_never_reused(self):
        pv = self.pv(self.s1); c1 = next(c for c in pv["children"] if c["key"].startswith(self.f["C1"] + "@"))
        old = self.st.get(self.f["C1"], 1)["body"]["locator"]
        self.assertEqual(c1["derived"]["value"], "28"); self.assertNotEqual(c1["derived"]["locator"]["row"], old["row"])      # S1 put a new line above

    def test_same_numbers_new_bytes_is_provenance_only_and_results_do_not_move(self):
        pr = self.add("syn_prov.htm", self.doc(PR.USD, [["Payment due", "30"], ["Service fee", "4"], ["Other", "1"]]))
        pv = self.pv(pr)
        for r_ in pv["recalculated"]:
            self.assertEqual(r_["old"]["end_cash"], r_["new"]["end_cash"]); self.assertEqual(r_["old"]["paid"], r_["new"]["paid"])
        self.assertTrue(all(x["old"] == x["new"] for x in pv["by_category"]["categories"]["inputs"]))


class Save(Flow):
    def test_save_is_atomic_idempotent_preserves_originals_and_refuses_stale_previews(self):
        old = {k: json.dumps(self.st.get(self.f[k], 1)["body"], sort_keys=True) for k in ("C1", "P1", "B1")}
        old_res = F.run(F.plan_body(self.st.get(self.f["P1"], 1)))["result_digest"]
        pv = self.pv(self.s1); res = SR.save(self.d, pv, project=self.pid)
        self.assertEqual(res["state"], "COMMITTED")
        again = SR.save(self.d, self.pv(self.s1), project=self.pid); self.assertEqual(again["state"], "ALREADY_COMMITTED"); self.assertEqual(again["proposal"], res["proposal"])
        for k, v in old.items():
            self.assertEqual(json.dumps(self.st.get(self.f[k], 1)["body"], sort_keys=True), v)
        self.assertEqual(F.run(F.plan_body(self.st.get(self.f["P1"], 1)))["result_digest"], old_res)                    # the earlier result replays
        with self.assertRaises(DeltaRefusal) as cm:                                                                      # the earlier cutoff stays on the old document
            SR.save(self.d, self.pv(self.s1, EARLY), project=self.pid)
        self.assertEqual(cm.exception.code, "SRCREV_NOT_AVAILABLE_AT_CUTOFF")
        stale = self.pv(self.f["documents"]["s1_missing"]); n0 = len(self.st.records())
        c2 = self.st.get(self.f["C2"]); self.st.save("CITATION_CONTEXT", dict(c2["body"], note="edited after the preview"), parent=c2, name="edited after the preview")   # a dependency moves
        with self.assertRaises(DeltaRefusal) as cm:
            SR.save(self.d, stale, project=self.pid)
        self.assertEqual(cm.exception.code, "SRCREV_STALE_PREVIEW"); self.assertEqual(len(self.st.records()), n0 + 1)                      # only the edit itself

    def test_view_save_refused_at_an_early_cutoff_writes_nothing_and_offers_no_button(self):
        html = self.page("en", go="1", mode="doc", doc_old=self.s0, doc_new=self.s1, cutoff="2026-11-25")
        self.assertIn('data-save-blocked="SRCREV_NOT_AVAILABLE_AT_CUTOFF"', html); self.assertIn('data-save-offered="0"', html)
        pv = self.pv(self.s1, EARLY); before = tree(self.root)
        kind, code, _b = RV.post(self.d, "/project/revisions/save", {"pid": self.pid, "mode": "doc", "doc_old": self.s0, "doc_new": self.s1, "cutoff": "2026-11-25", "token": pv["logical_request"], "csrf": "tok"}, {}, "fr", "tok")
        self.assertEqual((kind, code), ("html", 409)); self.assertEqual(tree(self.root), before)

    def test_preview_routes_write_nothing_in_either_language(self):
        extra = self.add("syn_units.htm", self.doc("(in thousands of U.S. dollars)", [["Payment due", "30000"], ["Service fee", "4000"]]))
        before = tree(self.root)
        for lang in ("en", "fr"):
            for new, cut in ((self.s1, ""), (self.s1, "2026-11-25"), (extra, ""), (self.s0, ""), (self.f["documents"]["s1_missing"], "2026-12-05")):
                self.page(lang, go="1", mode="doc", doc_old=self.s0, doc_new=new, cutoff=cut)
            self.page(lang)
        self.assertEqual(tree(self.root), before)


class WatchLeads(Flow):
    def test_a_synthetic_watch_report_stays_a_lead_and_creates_no_revision(self):
        from v9.delta import watch_adapter as WA
        inbox = pathlib.Path(self.tmp.name) / "inbox"; inbox.mkdir()
        b = json.dumps({"schema": "yuclaw.private-watch-report/1", "observed_at": "2026-12-02T02:00:00Z", "coverage": "FICTIONAL synthetic watch report (R03-38)",
                        "findings": [{"id": "zzfx-revised", "source": URL, "fact": "Fixture Co revised its obligations table (fictional).", "decision": "TEST", "publication_date": "2026-12-01", "event_date": "2026-12-01"}]}).encode()
        (inbox / f"report-{hashlib.sha256(b).hexdigest()}.json").write_bytes(b)
        before = len(self.st.records())
        WA.import_reports(self.d.root, inbox=inbox, receipts=pathlib.Path(self.tmp.name) / "receipts", roots=[str(self.root / PR.SRC)], offline=True)
        self.assertEqual(len(self.st.records()), before); self.assertEqual(self.st.records("SOURCE_REVISION"), [])
        self.assertEqual(SR.incomplete(self.d), [])


if __name__ == "__main__":
    unittest.main()
