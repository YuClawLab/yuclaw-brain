"""R03-40 worker wc — fixes for the lead's internal review of integration 44eafc52 (FINDINGS.json). FICTIONAL data in temp dirs. Worker check.

IR40-02  the later-version guard checked the form's 'v', but /workspace/duplicate copies the LATEST version and save-version extends it: a
         later-build payload was copied into a new scenario/1 record, and a scenario/1 version was written on top of a later one. The store now
         refuses UNSUPPORTED_VERSION on the record actually copied or extended (every caller), nothing written.
IR40-05  a project saved by a later build was read as /1 by P.current() callers (question evidence: KeyError without 'members', or linked as
         the question's project). rproject.current() now returns readable projects only; /projects still names the later one.
Q3       package import caught every exception from ThesisStore.get, so a damaged or missing-but-evidenced theses journal was reported as
         "pinned thesis version not present". Only the two not-found refusals mean that now; typed refusals propagate."""
import copy
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0340_wc_unsupported_listing import Base, later  # noqa: E402
from v9.delta import desk as K, evidence_view as EVV, package as PK, practice as PR, project_view as PV, research as R, rproject as P, thesis as T  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def files(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(d).rglob("*")) if p.is_file() and not p.name.startswith(".")}


class IR4002LaterLatestVersion(Base):
    def setUp(self):
        super().setUp(); sd = self.dd / "scenarios"; ex = [json.loads(x) for x in (sd / "scenarios_exact.jsonl").read_text().splitlines() if x.strip()]; base = ex[-1]
        with open(sd / "scenarios_exact.jsonl", "a") as f:
            f.write(json.dumps(later(base, self.sid, ver=base["version"] + 1, prev=base["digest"], seq=len(ex) + 1), sort_keys=True) + "\n")
        self.before = files(sd)

    def post(self, path, data):
        self.get("/desk?x=1", "en"); port = self.srv.server_address[1]
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=urllib.parse.urlencode(dict(data, csrf=self.srv.csrf)).encode(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read().decode(errors="replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")

    def test_http_duplicate_and_save_version_with_v1_refuse_and_write_nothing(self):
        dg = self.d.store.history(self.sid)[-1]["digest"]
        for lang in ("en", "fr"):
            for path, data in (("/workspace/duplicate", {"company": "TSTCO", "sid": self.sid, "v": "1", "name": "dup with v1", "lang": lang}),
                               ("/workspace/duplicate", {"company": "TSTCO", "sid": self.sid, "name": "dup no v", "lang": lang}),
                               ("/workspace/save", {"company": "TSTCO", "sid": self.sid, "v": "1", "mode": "version", "base": dg, "name": "on top", "a": "{}", "lang": lang})):
                s, h = self.post(f"{path}?lang={lang}", data)
                self.assertEqual(s, 409, (path, data)); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h); self.no_leak(h)
        self.assertEqual(files(self.dd / "scenarios"), self.before)
        self.assertEqual([(h["version"], h["schema"]) for h in self.d.store.history(self.sid)], [(1, "yuclaw.delta.scenario/2"), (2, "yuclaw.delta.scenario/4")])

    def test_store_refuses_on_the_record_it_would_copy_or_extend(self):
        case = self.d.case("TSTCO")
        for fn in (lambda: self.d.store.duplicate(case, self.sid, "dup"), lambda: self.d.store.save(case, "on top", {}, scenario_id=self.sid), lambda: self.d.store.get(self.sid)):
            with self.assertRaises(DeltaRefusal) as c:
                fn()
            self.assertEqual(c.exception.code, "UNSUPPORTED_VERSION")
        self.assertEqual(self.d.store.get(self.sid, 1)["schema"], "yuclaw.delta.scenario/2")          # its readable version still opens
        self.assertEqual(self.get(f"/workspace?company=TSTCO&sid={self.sid}&v=1", "en")[0], 200)
        self.assertEqual(files(self.dd / "scenarios"), self.before)


class IR4005LaterProject(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0340wcIR5_")); o = PR.init(self.tmp / "p"); PR.seed_funding(self.tmp / "p"); self.d = K.Desk(o["desk"]); self.st = R.ResearchStore(self.d.root)
        src = self.st.current("PROJECT")[0]; b = copy.deepcopy(src["body"]); b["members"] = list(b.get("members") or []) + [{"kind": "QUESTION", "id": "ZZ-TID", "version": 1, "label": "q"}]
        b["schema"] = "yuclaw.research-project/2"; self.later = self.st.save("PROJECT", b, parent=src, name=src["name"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_question_evidence_link_never_uses_a_later_project(self):
        for lang in ("en", "fr"):
            lk = EVV._recon_link(self.d, lang, "ZZ-TID", {"version": 1}, None); self.assertNotIn(f'pid={self.later["id"]}', lk); self.assertIn("/projects", lk)
        b2 = {k: v for k, v in self.later["body"].items() if k != "members"}; self.st.save("PROJECT", b2, parent=self.later, name=self.later["name"])
        self.assertIn("/projects", EVV._recon_link(self.d, "en", "ZZ-TID", {"version": 1}, None))              # no KeyError: the body is not read

    def test_current_is_readable_only_and_projects_page_still_names_it(self):
        self.assertNotIn(self.later["id"], [r["id"] for r in P.current(self.d)]); self.assertEqual([r["id"] for r in P.later_projects(self.d)], [self.later["id"]])
        h = PV.v_projects(self.d, "en", {}, "x"); h = h.decode() if isinstance(h, bytes) else h
        self.assertIn(f'data-project-state="UNSUPPORTED_VERSION" data-project-id="{self.later["id"]}"', h)


class Q3PackageImport(unittest.TestCase):
    """The import decision only; the package verification is stubbed (a fictional review package with draft scenarios needs a thesis with
    competing readings, which the practice workspace does not have). The theses journals are fictional practice data."""
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0340wcQ3_")); o = PR.init(self.tmp / "a"); self.dd = pathlib.Path(o["desk"]); self.p = self.dd / "theses/theses.jsonl"
        g = T.ThesisStore(self.dd / "theses").get("ZZNR-T1"); self.dg = g["spec_digest"]; self.v = g["version"]
        sc = {"scenario_id": "SC-1", "record_digest": "0" * 64, "thesis": {"id": "ZZNR-T1", "version": self.v, "spec_digest": self.dg}}
        self._v, self._o = PK.verify, PK.open_package
        PK.verify = lambda data, apply_attempt=False: {"result": "REPRODUCED"}; PK.open_package = lambda data: ({}, {"research.json": {"scenarios": [dict(sc)]}})

    def tearDown(self):
        PK.verify, PK.open_package = self._v, self._o; shutil.rmtree(self.tmp, ignore_errors=True)

    def imp(self):
        return PK.import_research(b"fictional", self.dd)

    def test_not_present_cases_are_unchanged(self):
        lines = self.p.read_text().splitlines(True); self.p.write_text("".join(l for l in lines if '"ZZNR-T1"' not in l))
        r = self.imp(); self.assertEqual(r["imported"], 0); self.assertIn("not present in this workspace", r["refused"][0]["reason"])
        e = pathlib.Path(tempfile.mkdtemp(prefix="r0340wcQ3e_")); self.addCleanup(shutil.rmtree, e, True)
        r = PK.import_research(b"fictional", e); self.assertIn("not present in this workspace", r["refused"][0]["reason"])             # first use: no journal

    def test_damaged_journal_is_its_own_refusal(self):
        lines = self.p.read_text().splitlines(True); self.p.write_text(lines[0] + "{not json\n" + "".join(lines[1:])); before = files(self.dd)
        with self.assertRaises(DeltaRefusal) as c:
            self.imp()
        self.assertEqual(c.exception.code, "JOURNAL_DAMAGED"); self.assertEqual(files(self.dd), before)

    def test_missing_journal_with_evidence_is_its_own_refusal(self):
        (self.dd / "theses/stress").mkdir(exist_ok=True); (self.dd / "theses/stress/requests.jsonl").write_text(json.dumps({"request": {"thesis_id": "ZZNR-T1", "spec_digest": self.dg}}) + "\n")
        self.p.unlink(); before = files(self.dd)
        with self.assertRaises(DeltaRefusal) as c:
            self.imp()
        self.assertEqual(c.exception.code, "HISTORY_MISSING"); self.assertEqual(files(self.dd), before)

    def test_altered_version_is_its_own_refusal(self):
        recs = [json.loads(l) for l in self.p.read_text().splitlines() if l.strip()]; i = next(k for k, r in enumerate(recs) if r["thesis_id"] == "ZZNR-T1" and r["version"] == self.v)
        recs[i]["spec"]["threshold"] = "123456"; self.p.write_text("".join(T.canonical(r) + "\n" for r in recs))
        with self.assertRaises(DeltaRefusal) as c:
            self.imp()
        self.assertEqual(c.exception.code, "THESIS"); self.assertIn("stored digest mismatch", str(c.exception))


if __name__ == "__main__":
    unittest.main()
