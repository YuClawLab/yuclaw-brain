"""R03-16B-FIX F15.01-F15.11: native type map, closed-set dispositions, C1 re-resolved from exact new bytes, value propagation (30 -> 28),
assumption warnings, the missing-locator partial proposal, request identity, five interrupt boundaries with fresh-process retries and
old-record replay. Fictional practice workspace (isolated); the documents are written by v9.delta.practice, not issuer documents."""
import copy
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

from v9.delta import citectx as CX, desk as K, fbrief as FB, fplan as F, practice as PR, research as R, srcrev as SR
from v9.delta.contracts import DeltaRefusal

MAP = json.loads((pathlib.Path(__file__).parent / "fixtures/r0316fix/REVISION_TYPE_MAP_v1.json").read_text())


class Fixture(unittest.TestCase):
    KW = {}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.root = o["root"]; self.d = K.Desk(o["desk"]); self.st = R.ResearchStore(self.d.root)
        self.f = PR.seed_f15(self.d, self.root, **self.KW); self.docs = self.f["documents"]

    def tearDown(self):
        self.tmp.cleanup()

    def pv(self, new="s1"):
        return SR.preview_document(self.d, self.docs["s0"], self.docs[new], project=self.f["project"])

    def disp(self, pv):
        return {d["key"].split("@")[0]: d for d in pv["partition"]}

    def visible_ids(self):
        com = SR.committed_txns(self.d)
        return sorted(f'{r["id"]}@{r["revision"]}' for k in ("FUNDING_PLAN", "CITATION_CONTEXT", "NOTE", "CONTEXT_BINDING", "SOURCE_REVISION") for r in self.st.current(k) if SR.visible(r, com))


class F1501TypeMap(unittest.TestCase):
    def test_required_children_are_mapped_and_every_discovered_kind_has_a_rule(self):
        req = {r.get("required_in_F15") for r in MAP["rules"] if r.get("required_in_F15")}
        self.assertEqual({x.split(" ")[0] for x in req}, {"C1", "P1", "B1"})
        kinds = {r["kind"] for r in MAP["rules"]}; self.assertIn("ANY OTHER KIND", kinds); self.assertIn("ANY KIND in another project", kinds)
        explicit = [k for k in MAP["discovery"]["found_in_stores"] if k in kinds]                         # the rest fall under the explicit ANY OTHER KIND rule
        self.assertTrue({"CITATION_CONTEXT", "FUNDING_PLAN", "NOTE", "FUNDING_EXPORT", "CONTEXT_BINDING"} <= set(explicit))
        self.assertEqual(MAP["dispositions"], list(SR.DISPOSITIONS))


class F1502To1505Positive(Fixture):
    def test_partition_is_closed_and_each_member_has_one_disposition(self):
        pv = self.pv(); m = pv["manifest"]; d = self.disp(pv)
        self.assertTrue(m["partition_closed"]); self.assertEqual(m["disposition_total"], m["union"]); self.assertEqual(len({x["key"] for x in pv["partition"]}), m["union"])
        self.assertEqual(sum(m["dispositions"].values()), m["union"]); self.assertEqual(m["graph_and_text"] + m["text_only"] + (m["raw_graph_hits"] - m["graph_and_text"]), m["union"])
        f = self.f
        for k in ("C1", "C2", "P1", "P2", "P3", "B1", "B2"):
            self.assertEqual(d[f[k]]["disposition"], "CHILD_CREATED", k)
        self.assertEqual(d[f["H1"]]["disposition"], "UNKNOWN_IMPACT"); self.assertEqual(d[f["X1"]]["disposition"], "NOT_VERSIONED_BY_DESIGN"); self.assertIn("export again", d[f["X1"]]["next"])
        self.assertEqual(d[f["P9"]]["disposition"], "OUT_OF_PROJECT"); self.assertEqual(m["completeness"], "PARTIAL"); self.assertEqual(m["partial_set"]["unknown_impact"], [f'{f["H1"]}@1'])

    def test_c1_is_resolved_from_the_new_bytes_not_the_old_position_or_number(self):
        c = next(c for c in self.pv()["children"] if c["key"] == f'{self.f["C1"]}@1'); d = c["derived"]
        self.assertEqual((d["value"], d["currency"], d["scale"], d["period"]["measurement_date"]), ("28", "USD", "1000000", "2027-01-03"))
        self.assertEqual((d["locator"]["row"], d["locator"]["row_label"], d["locator"]["doc_sha256"]), (2, "Payment due", self.docs["s1"]))   # S1 moved the line down one row
        self.assertEqual(c["body"]["citation"]["sha256"], self.docs["s1"]); self.assertEqual(c["body"]["citation"]["value"], "28")
        old_pos = SR.reresolve.__doc__; self.assertIn("never the old position", SR.__doc__)

    def test_due_30_to_28_and_assumptions_keep_their_value_with_a_warning(self):
        ch = {c["key"]: c for c in self.pv()["children"]}; p1 = ch[f'{self.f["P1"]}@1']; p2 = ch[f'{self.f["P2"]}@1']
        self.assertEqual((p1["old"]["paid"], p1["old"]["end_cash"], p1["new"]["paid"], p1["new"]["end_cash"]), ({"DUE": "30"}, "0", {"DUE": "28"}, "2"))
        self.assertEqual((p2["old"]["paid"], p2["old"]["end_cash"], p2["new"]["paid"], p2["new"]["end_cash"]), ({"DUE": "30", "FEE": "4"}, "6", {"DUE": "28", "FEE": "4"}, "8"))
        pool = p2["body"]["opening"]["pools"][0]; self.assertEqual(pool["amount"], "40"); self.assertEqual(pool["origin"], "ASSUMPTION"); self.assertEqual(pool["context_warning"]["code"], "SUPPORTING_CONTEXT_CHANGED")
        self.assertEqual((pool["context_warning"]["old_value"], pool["context_warning"]["new_value"]), ("30", "28"))
        p3 = ch[f'{self.f["P3"]}@1']; self.assertEqual(p3["body"]["opening"]["pools"][0]["amount"], "10")            # unrelated assumption unchanged

    def test_save_writes_the_children_regenerates_the_brief_and_old_records_replay(self):
        old = {k: self.st.get(self.f[k], 1) for k in ("C1", "P1", "B1", "P2", "B2")}
        old_b1 = FB.replay(self.d, old["B1"]); self.assertEqual(old_b1["state"], "REPRODUCED")
        res = SR.save(self.d, self.pv()); self.assertEqual(res["state"], "COMMITTED")
        made = {m["key"]: m for m in res["made"]}
        b1n = self.st.get(made[f'{self.f["B1"]}@1']["id"]); p1n = self.st.get(made[f'{self.f["P1"]}@1']["id"]); c1n = self.st.get(made[f'{self.f["C1"]}@1']["id"])
        self.assertEqual(b1n["body"]["plan"], {"id": p1n["id"], "rev": 1, "digest": F.digest(F.plan_body(p1n)), "fin_digest": F.fin_digest(F.plan_body(p1n))})
        self.assertEqual(b1n["body"]["sources"][0]["context"], {"id": c1n["id"], "rev": 1}); self.assertEqual(b1n["body"]["sources"][0]["document"], self.docs["s1"])
        self.assertEqual(b1n["body"]["result"]["end_cash"], "2"); self.assertEqual(b1n["body"]["result"]["obligations"], [{"id": "DUE", "paid": "28", "unpaid": "0"}])
        self.assertEqual(p1n["body"]["obligations"][0]["context_ref"]["id"], c1n["id"]); self.assertEqual(c1n["body"]["citation"]["value"], "28")
        for k, rec in old.items():                                                                       # old versions untouched and replayable
            self.assertEqual(self.st.history(rec["id"])[-1]["revision"], 1, k); self.assertEqual(self.st.get(rec["id"], 1)["body"], rec["body"], k)
        self.assertEqual(FB.replay(self.d, old["B1"])["state"], "REPRODUCED"); self.assertEqual(FB.replay(self.d, b1n)["state"], "REPRODUCED")
        self.assertEqual(F.run(F.plan_body(old["P1"]))["scenarios"][0]["outcomes"]["end_cash"], "0")
        self.assertEqual(CX.check(self.d, old["C1"])["state"], CX.check(self.d, old["C1"])["state_if_current"])     # not made stale by the new branch
        x1 = self.st.get(self.f["X1"]); self.assertEqual(x1["revision"], 1); self.assertEqual(x1["body"]["plan"]["id"], self.f["P3"])   # the export stays bound to its plan
        self.assertEqual(self.st.history(self.f["P9"])[-1]["revision"], 1); self.assertFalse([m for m in res["made"] if m["key"].startswith(self.f["P9"])])   # out of project: never written
        prop = self.st.get(res["proposal"]["id"])["body"]; self.assertEqual(prop["completeness"], "PARTIAL"); self.assertTrue(prop["manifest"]["partition_closed"])


class F1506MissingLocator(Fixture):
    def test_missing_cell_blocks_the_whole_downstream_branch_and_saves_an_explicitly_partial_proposal(self):
        pv = self.pv("s1_missing"); d = self.disp(pv); f = self.f
        self.assertEqual((d[f["C1"]]["disposition"], d[f["C1"]]["reason"]), ("UNRESOLVED", "LOCATOR_NOT_FOUND"))
        for k in ("P1", "P2"):
            self.assertEqual(d[f[k]]["disposition"], "UNRESOLVED"); self.assertIn(f'{f["C1"]}@1', d[f[k]]["blocked_by"])
        for k in ("B1", "B2"):
            self.assertEqual(d[f[k]]["disposition"], "UNRESOLVED"); self.assertEqual(d[f[k]]["reason"], "BLOCKED_BY_UNRESOLVED_PLAN")
        self.assertEqual(d[f["H1"]]["disposition"], "UNKNOWN_IMPACT"); self.assertEqual(d[f["C2"]]["disposition"], "CHILD_CREATED")       # independent resolvable branch
        self.assertEqual(sorted(c["key"].split("@")[0] for c in pv["children"]), sorted([f["C2"], f["P3"]]))                             # declared partial set
        self.assertEqual(pv["manifest"]["completeness"], "PARTIAL"); self.assertEqual(sorted(pv["manifest"]["partial_set"]["children"]), sorted([f'{f["C2"]}@1', f'{f["P3"]}@1']))
        res = SR.save(self.d, pv); made = [m["key"].split("@")[0] for m in res["made"]]
        for k in ("C1", "P1", "P2", "B1", "B2"):
            self.assertNotIn(f[k], made)
        prop = self.st.get(res["proposal"]["id"])["body"]; self.assertEqual(prop["completeness"], "PARTIAL")
        self.assertIn(f'{f["C1"]}@1', prop["partial_set"]["unresolved"])
        self.assertFalse([r for r in self.st.current("FUNDING_PLAN") if (r["body"].get("derived_from") or {}).get("plan", {}).get("id") in (f["P1"], f["P2"])])   # no placeholder plan with the stale amount


class F1507Identity(Fixture):
    def test_identity_is_stable_and_binds_content_targets_dependencies_and_contract(self):
        a, b = self.pv(), self.pv(); self.assertEqual(a["logical_request"], b["logical_request"])
        self.assertNotEqual(a["logical_request"], self.pv("s1_missing")["logical_request"])                                                    # different content
        self.assertNotEqual(a["logical_request"], SR.preview_document(self.d, self.docs["s0"], self.docs["s1"], project=self.f["project"], cutoff={"utc": "2027-01-15T23:59:59Z"})["logical_request"])
        h = self.st.get(self.f["H1"]); self.st.save("NOTE", dict(h["body"], text=h["body"]["text"] + " (edited)"), parent=h, name=h["name"])
        self.assertNotEqual(a["logical_request"], self.pv()["logical_request"])                                                                # a dependency digest changed
        with self.assertRaises(DeltaRefusal) as cm:
            SR.save(self.d, a)
        self.assertEqual(cm.exception.code, "SRCREV_STALE_PREVIEW")


RETRY = """
import sys, json, pathlib
sys.path.insert(0, sys.argv[1])
from v9.delta import desk as K, srcrev as SR
d = K.Desk(pathlib.Path(sys.argv[2])); f = json.loads(sys.argv[3])
pv = SR.preview_document(d, f["documents"]["s0"], f["documents"]["s1"], project=f["project"])
print(json.dumps({"lr": pv["logical_request"], "res": SR.save(d, pv)}))
"""


class F1508To1509Interrupts(Fixture):
    POINTS = ["before_prepared", "before_children", "after:C1", "after:P1", "after:B1", "before_commit", "after_commit"]

    def test_five_boundaries_old_or_committed_set_and_fresh_process_retry_creates_each_child_once(self):
        import v9
        for point in self.POINTS:
            with self.subTest(point):
                self.tearDown(); self.setUp()
                pv = self.pv(); before = self.visible_ids(); lr = pv["logical_request"]; key = {"C1": self.f["C1"], "P1": self.f["P1"], "B1": self.f["B1"]}
                ip = point if not point.startswith("after:") else f'after:{key[point[6:]]}@1'
                with self.assertRaises(DeltaRefusal):
                    SR.save(self.d, pv, _interrupt=ip)
                if point == "after_commit":
                    self.assertGreater(len(self.visible_ids()), len(before))                                                       # the committed complete eligible set
                else:
                    self.assertEqual(self.visible_ids(), before)                                                                   # the old complete set; staging invisible
                r = subprocess.run([sys.executable, "-c", RETRY, str(pathlib.Path(v9.__file__).parents[1]), str(self.d.root), json.dumps(self.f)], capture_output=True, text=True, timeout=300)
                self.assertEqual(r.returncode, 0, r.stderr[-1500:]); out = json.loads(r.stdout.strip().splitlines()[-1])
                self.assertEqual(out["lr"], lr); self.assertIn(out["res"]["state"], ("COMMITTED", "ALREADY_COMMITTED"))
                txn = lr[:20]; tagged = [x for x in self.st.records() if x["body"].get("revision_txn") == txn and x["kind"] != "SOURCE_REVISION"]
                keys = [(x["body"].get("derived_from") or {}).get("source_revision", {}).get("key") for x in tagged]
                self.assertEqual(len(keys), len(set(keys)), keys)                                                                  # one record per intended child
                self.assertEqual(len([x for x in self.st.records("SOURCE_REVISION") if x["body"].get("revision_txn") == txn]), 1)
                self.assertEqual(sorted(k for k in keys if "#" not in k), sorted(c["key"] for c in pv["children"]))
                self.assertEqual(SR.save(self.d, self.pv())["state"], "ALREADY_COMMITTED")                                         # identity unchanged after commit
                for k in ("C1", "P1", "B1"):
                    self.assertEqual(self.st.history(self.f[k])[-1]["revision"], 1)

    def test_the_resume_link_carries_the_exact_request_including_the_cutoff(self):
        """The interrupted proposal's Resume link must rebuild the same logical request (a dropped cutoff would start a second request)."""
        import re as _re
        from v9.delta import revision_view as RV
        cut = {"date": "2027-01-15", "calendar": "UTC_END_OF_DAY"}; pv = SR.preview_document(self.d, self.docs["s0"], self.docs["s1"], project=self.f["project"], cutoff=cut)
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv, _interrupt=f'after:{self.f["P1"]}@1')
        h = RV.v_revisions(self.d, "en", {"pid": [self.f["project"]]}, "t"); h = h.decode() if isinstance(h, bytes) else h
        href = _re.search(r'<li data-incomplete="[0-9a-f]+">[^<]*<a href="([^"]+)"', h).group(1).replace("&amp;", "&")
        q = dict(x.split("=", 1) for x in href.split("?", 1)[1].split("&")); self.assertEqual(q.get("cutoff"), "2027-01-15")
        again = SR.preview_document(self.d, q["doc_old"], q["doc_new"], project=self.f["project"], cutoff={"date": q["cutoff"], "calendar": "UTC_END_OF_DAY"})
        self.assertEqual(again["logical_request"], pv["logical_request"]); self.assertEqual(SR.save(self.d, again)["state"], "COMMITTED")
        txn = pv["logical_request"][:20]; keys = [(x["body"].get("derived_from") or {}).get("source_revision", {}).get("key") for x in self.st.records() if x["body"].get("revision_txn") == txn and x["kind"] != "SOURCE_REVISION"]
        self.assertEqual(len(keys), len(set(keys)))

    def test_quarantine_keeps_staged_children_invisible(self):
        pv = self.pv(); before = self.visible_ids()
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv, _interrupt=f'after:{self.f["P1"]}@1')
        SR.quarantine(self.d, pv["logical_request"][:20]); self.assertEqual(self.visible_ids(), before)
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv)


class F1510Portability(Fixture):
    def package(self):
        from v9.delta import ppackage as PP, rproject as P
        data = PP.export3(self.d, P.get(self.d, self.f["project"])); import io, zipfile
        z = zipfile.ZipFile(io.BytesIO(data)); m = json.loads(z.read("MANIFEST.json")); d16 = json.loads(z.read(PP.DRAFTS16)) if PP.DRAFTS16 in z.namelist() else {}
        return data, m, d16, PP.verify3(data)

    def test_incomplete_revision_is_excluded_with_explicit_status_then_committed_references_replay(self):
        from v9.delta import pcheck as CK, pfork as PF, rproject as P
        pv = self.pv()
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv, _interrupt=f'after:{self.f["B1"]}@1')
        txn = pv["logical_request"][:20]; staged = {(r["id"], r["revision"]) for r in self.st.staged()}
        self.assertTrue(staged)
        data, m, d16, v = self.package()
        self.assertEqual([x["txn"] for x in d16.get("excluded_incomplete_revisions") or []], [txn]); self.assertTrue(d16["excluded_incomplete_revisions"][0]["status"].startswith("EXCLUDED"))
        self.assertFalse({(r["id"], r["revision"]) for r in d16["records"]} & staged)
        ck, _ = CK.checkpoint_and_attach(self.d, P.get(self.d, self.f["project"]), note="fork while a revision is incomplete"); fp = PF.preview(self.d, ck, name="fork A")
        self.assertEqual([x["txn"] for x in fp["closure"]["excluded_incomplete_revisions"]], [txn]); self.assertFalse({(r["id"], r["rev"]) for r in fp["closure"]["records"]} & staged)
        res = SR.save(self.d, self.pv()); self.assertEqual(res["state"], "COMMITTED")
        data, m, d16, v = self.package()
        self.assertIn("yuclaw.funding-brief/1", m["required_semantics"]); self.assertIn("yuclaw.source-revision-semantics/2", m["required_semantics"]); self.assertNotIn("excluded_incomplete_revisions", d16)
        rows = {r["record"]: r for r in v["drafts16"]["rows"]}; made = {x["key"]: x for x in res["made"]}
        b1n = made[f'{self.f["B1"]}@1']; self.assertEqual(rows[f'{b1n["id"]}@1']["state"], "REPRODUCED"); self.assertEqual(rows[f'{self.f["B1"]}@1']["state"], "REPRODUCED")
        self.assertEqual(rows[f'{res["proposal"]["id"]}@1']["state"], "REPRODUCED"); self.assertEqual(v["drafts16"]["state"], "REPRODUCED", v["drafts16"])
        ck2, _ = CK.checkpoint_and_attach(self.d, P.get(self.d, self.f["project"]), note="fork after commit"); fp2 = PF.preview(self.d, ck2, name="fork B")
        fr = PF.fork(self.d, ck2, name="fork B", token=fp2["token"]); vf = PF.verify(self.d, fr); self.assertEqual(vf["state"], "PASS", [r for r in vf["rows"] if not (r["projection_equal"] and r["references_rewritten"])])
        imap = fr["id_map"]; nb = self.st.get(imap[f'{b1n["id"]}@1'].split("@")[0])["body"]; np_ = self.st.get(imap[f'{made[self.f["P1"] + "@1"]["id"]}@1'].split("@")[0])
        self.assertEqual(nb["plan"]["id"], np_["id"]); self.assertEqual(np_["body"]["obligations"][0]["ref"]["id"], imap[f'{made[self.f["C1"] + "@1"]["id"]}@1'].split("@")[0])
        self.assertEqual(FB.replay(self.d, self.st.get(imap[f'{b1n["id"]}@1'].split("@")[0]))["state"], "REPRODUCED")

    def test_sealed_r0316b_reader_refuses_the_new_semantics_explicitly(self):
        """The actual sealed R03-16B wheel (unchanged) must refuse a package that needs the repaired semantics (old-reader refusal)."""
        whl = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run/v10/candidates/R03-16B_3ddca70471cb/wheel/yuclaw-9.1.0-py3-none-any.whl")
        if not whl.is_file():
            self.skipTest("sealed R03-16B wheel not on this host")
        SR.save(self.d, self.pv()); data, m, _d, _v = self.package(); pk = pathlib.Path(self.tmp.name) / "pkg.zip"; pk.write_bytes(data)
        code = "import sys, json; sys.path.insert(0, sys.argv[1]); from v9.delta import ppackage as PP\nr = PP.verify3(open(sys.argv[2], 'rb').read()); i = r['integrity']\nprint(PP.__file__); print(json.dumps(i if isinstance(i, dict) else {'state': i}))"
        import os
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}                    # the wheel first; the worktree is not on the path (cwd = a temporary folder)
        r = subprocess.run([sys.executable, "-c", code, str(whl), str(pk)], capture_output=True, text=True, timeout=120, cwd=self.tmp.name, env=env)
        self.assertEqual(r.returncode, 0, r.stderr[-800:]); lines = r.stdout.strip().splitlines(); self.assertTrue(lines[0].startswith(str(whl)), lines[0])      # the sealed wheel, not this worktree
        i = json.loads(lines[-1]); self.assertEqual((i["state"], i["code"]), ("REFUSED", "PACKAGE_SCHEMA_UNSUPPORTED")); self.assertIn("funding-brief", i["reason"]); self.assertIn("source-revision-semantics/2", i["reason"])


class F1511Complete(Fixture):
    KW = {"with_h1": False, "with_other_project": False, "with_export": False}

    def test_without_unknown_or_unresolved_members_the_proposal_is_complete(self):
        pv = self.pv(); self.assertEqual(pv["manifest"]["completeness"], "COMPLETE"); self.assertTrue(pv["impact"]["all_updated_claim"])
        self.assertEqual(SR.save(self.d, pv)["completeness"], "COMPLETE")


class AssociationRootKept(Fixture):
    def test_codex_d3_shape_a_context_depending_on_a_context_gets_an_explicit_disposition(self):
        c1 = self.st.get(self.f["C1"]); body = copy.deepcopy(c1["body"]); body["depends_on"] = [self.f["C2"]]; body.pop("binding")
        cc = self.st.save("CITATION_CONTEXT", dict(body, binding=c1["body"]["binding"]), name="probe C (depends on C2)")
        c2 = self.st.get(self.f["C2"]); b2 = copy.deepcopy(c2["body"]); b2["request"] = {"currency": "CAD"}
        c2b = self.st.save("CITATION_CONTEXT", b2, parent=c2, name=c2["name"])
        try:
            pv = SR.preview(self.d, c2, c2b, project=self.f["project"])
        except DeltaRefusal as exc:
            self.fail(f"the preview could not account for every dependent: {exc}")
        d = self.disp(pv)
        self.assertIn(cc["id"], d, "a graph dependent context must have a disposition"); self.assertTrue(pv["manifest"]["partition_closed"])
        self.assertEqual(d[cc["id"]]["disposition"], "UNRESOLVED"); self.assertEqual(d[cc["id"]]["reason"], "NO_TYPED_DERIVATION")
        self.assertTrue(pv["manifest"]["partition_closed"])


if __name__ == "__main__":
    unittest.main()
