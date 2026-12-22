"""R03-11 W10: package /4 carries the new draft objects, old readers refuse it, integrity checks hold, import creates drafts only.

R03-43 follow-up (worker xn): this copied the real desk (CNQ-T2, AEM-T1-replay, v10/corrections, archived R03-10 example
packages). It now runs on a fictional practice desk (tests/xn_synthetic_fixtures.practice_desk, ZZNR-T1 with one open
question) where ZZNR / ZZNR-T1 stand in for CNQ / CNQ-T2 and the authored question covers 2027 (real: Y1..Y2). Assertions are
unchanged.

R03-44 (worker ym): the two tests xn left skipped now run on fictional data.
  * test_package_carries_and_replays_new_objects: tests/ym_fx_g4.correction_desk gives ZZCP-T9-replay v1 (stand-in for AEM-T1-replay
    v1) a prepared CITATION_ONLY correction whose case cites through a citation list (facility.facts), with both fictional filings
    archived in the workspace; the original body (priority, board with one note, package, verify) is restored unchanged.
  * test_old_packages_still_read: the "old package" is written by an OLDER sealed release (the unmodified R03-21F rollback reader,
    checked file by file against its sealed wheel before use) on its own fictional practice workspace, then verified by this tree.
    The original reading of the R03-10 candidate's archived real-desk example packages is kept as
    test_real_r0310_example_packages_still_read, run only under YUCLAW_TESTS_PRIVATE_DATA=1 (REAL_RECORD_PROPERTY)."""
import base64, copy, hashlib, io, json, os, pathlib, subprocess, tempfile, unittest, zipfile

from v9.delta import authoring as A, board as BD, corrections as CO, desk as K, package as PK, package_drafts as PD, priority_view as PV, research as R, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

try:
    import xn_synthetic_fixtures as X
except ImportError:
    from tests import xn_synthetic_fixtures as X
try:
    import ym_fx_g4 as YF
except ImportError:
    from tests import ym_fx_g4 as YF

PROJECT = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029")
OLD_ID = "R03-21F_526046b65045"                                                   # the sealed rollback reference (order: rollback rehearsal)
OLD_WHEEL = PROJECT / "run/v10/candidates" / OLD_ID / "wheel/yuclaw-9.1.0-py3-none-any.whl"
OLD_PY = pathlib.Path("/nonexistent/yuclaw-test-scratch/r0340/post/r21f_venv/bin/python")
OLD_WRITER = """
import pathlib, sys
from v9.delta import desk as K, package as PK, practice as PR
o = PR.init(pathlib.Path(sys.argv[1]) / "w"); d = K.Desk(o["desk"])
pathlib.Path(sys.argv[1], "old_package.zip").write_bytes(PK.from_desk(d, "ZZNR-T1")); print(PK.SCHEMA)
"""


def _old_reader_matches_its_wheel() -> list:
    """Files of the installed older reader that differ from its sealed wheel's RECORD (read-only; [] = unmodified)."""
    site = next(OLD_PY.parent.parent.glob("lib/python3*/site-packages")); bad = []
    with zipfile.ZipFile(OLD_WHEEL) as z:
        rec = next(n for n in z.namelist() if n.endswith(".dist-info/RECORD"))
        for line in z.read(rec).decode().splitlines():
            name, h, _n = line.rsplit(",", 2)
            if not name.startswith("v9/") or not h.startswith("sha256="):
                continue
            f = site / name
            got = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(f.read_bytes()).digest()).rstrip(b"=").decode() if f.is_file() else None
            if got != h:
                bad.append(name)
    return bad


def _with_manifest(blob: bytes, mutate) -> bytes:
    z = zipfile.ZipFile(io.BytesIO(blob)); files = {n: z.read(n) for n in z.namelist()}; mutate(files)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z2:
        for k, v in files.items():
            z2.writestr(k, v)
    return b.getvalue()


def _resha(files, name):
    import hashlib
    m = json.loads(files["MANIFEST.json"]); m["components"][name]["sha256"] = hashlib.sha256(files[name]).hexdigest(); files["MANIFEST.json"] = json.dumps(m).encode()


def _authored(d):
    st = TV.store_for(d); el = A.eligibility(d, "ZZNR", None)["eligible"][-1]
    q = A.save(d, "ZZNR", {"company": "ZZNR", "cutoff": "", "case": el["digest"], "base": f'ZZNR-T1.v{st.get("ZZNR-T1")["version"]}', "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">=", "thr": "1000", "name": "test floor"})
    return q["tid"], PK.from_desk(d, q["tid"])


def _edit_authored(blob, edit):
    def mutate(files):
        dr = json.loads(files["drafts.json"]); edit(dr["authored"][0]); files["drafts.json"] = json.dumps(dr).encode(); _resha(files, "drafts.json")
    return _with_manifest(blob, mutate)


def _stale_digest(a):
    a["spec"]["threshold"] = "9999"


def _resealed_digest(a):
    from v9.delta import thesis as T
    a["spec"]["threshold"] = "9999"; a["spec"].pop("spec_digest"); a["spec"]["spec_digest"] = T.spec_digest(a["spec"])


def _case_edited(a):
    a["case"]["accounts"][0]["opening"]["value"] = "1"


def _other_version(a):
    a["version"] = a["version"] + 1


class DraftObjectsInPackages(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup); self.tmp = pathlib.Path(self._tmp.name)
        self.d = X.practice_desk(self.tmp / "a", unknown=True)

    def test_package_carries_and_replays_new_objects(self):
        d = YF.correction_desk(self.tmp / "corr"); R.mark_isolated(d.root, "test"); tid = YF.CORR_TID
        PV.save_post(d, {"company": "ZZCP", "tid": tid, "v": "1"}); rec = R.ResearchStore(d.root).save("BOARD", BD.build_board(d, [{"thesis_id": tid, "version": 1, "name": "replay"}]), name="b"); BD.annotate(d, rec["id"], target={"column": "replay"}, text="note")
        data = PK.from_desk(d, tid, version=1); v = PK.verify(data); dr = v["components"]["drafts"]
        self.assertTrue(v["result"] == "REPRODUCED" and dr["status"] == "REPRODUCED" and "NOT_PERFORMED" in dr["semantic_source_verification"])
        ar = dr["arithmetic_replay"]; self.assertTrue(ar["corrections"] and ar["corrections"][0]["classification"] == "CITATION_ONLY" and ar["boards"][0]["status"] == "REPRODUCED" and ar["boards"][0]["notes"] == 1 and ar["briefs"][0]["status"] == "REPRODUCED" and ar["traces"][0]["status"] == "REPRODUCED")
        man = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json")); self.assertEqual(man["schema"], PK.SCHEMA)

    def test_integrity_refusals(self):
        data = PK.from_desk(self.d, "ZZNR-T1")
        with self.assertRaises(DeltaRefusal) as ei:
            PK.open_package(_with_manifest(data, lambda f: f.__setitem__("../evil", b"x")))
        self.assertEqual(ei.exception.code, "PACKAGE_INTEGRITY")
        def tamper(f):
            j = json.loads(f["drafts.json"]); j["authored"].append({"thesis_id": "x", "version": 1, "approved": True, "spec": {}, "case": {}}); f["drafts.json"] = json.dumps(j).encode(); _resha(f, "drafts.json")
        with self.assertRaises(DeltaRefusal) as ei:
            PK.open_package(_with_manifest(data, tamper))
        self.assertEqual(ei.exception.code, "PACKAGE_AUTHORITY_REFUSED")
        def unknown(f):
            j = json.loads(f["drafts.json"]); j["future_field"] = 1; f["drafts.json"] = json.dumps(j).encode(); _resha(f, "drafts.json")
        with self.assertRaises(DeltaRefusal) as ei:
            PK.open_package(_with_manifest(data, unknown))
        self.assertEqual(ei.exception.code, "UNSUPPORTED_COMPONENT_FIELD")

    def test_newer_schema_refused(self):
        """The second half of test_old_packages_still_read_and_newer_schema_refused (the first half is test_old_packages_still_read below)."""
        data = PK.from_desk(self.d, "ZZNR-T1")
        def bump(f):
            m = json.loads(f["MANIFEST.json"]); m["schema"] = m["reader_min"] = "yuclaw.case.package/99"; f["MANIFEST.json"] = json.dumps(m).encode()
        with self.assertRaises(DeltaRefusal) as ei:
            PK.open_package(_with_manifest(data, bump))
        self.assertEqual(ei.exception.code, "UNSUPPORTED_PACKAGE_VERSION")

    def test_old_packages_still_read(self):
        """A package written by the older sealed release R03-21F (fictional practice workspace, its own process) still verifies here."""
        if not (OLD_PY.exists() and OLD_WHEEL.exists()):
            self.skipTest(f"ENVIRONMENT: the sealed older reader {OLD_ID} (venv or wheel) is not present on this machine")
        self.assertEqual(_old_reader_matches_its_wheel(), [])                         # the older reader is unmodified before it is relied on
        work = self.tmp / "old"; work.mkdir()
        env = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": str(work)}
        r = subprocess.run([str(OLD_PY), "-I", "-c", OLD_WRITER, str(work)], cwd=work, env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        old = (work / "old_package.zip").read_bytes(); v = PK.verify(old)
        self.assertEqual(v["result"], "REPRODUCED")
        man = json.loads(zipfile.ZipFile(io.BytesIO(old)).read("MANIFEST.json")); self.assertTrue(man["schema"].startswith("yuclaw.case.package/") and "ZZNR-T1" in json.dumps(man))

    @unittest.skipUnless(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") == "1", "REAL_RECORD_PROPERTY: the R03-10 candidate's archived example packages "
                         "(run/v10/candidates/R03-10_64911902be2d/examples/*_package.zip) hold real-desk content; read-only opt-in YUCLAW_TESTS_PRIVATE_DATA=1. "
                         "Synthetic twin: test_old_packages_still_read")
    def test_real_r0310_example_packages_still_read(self):
        old = sorted((PROJECT / "run/v10/candidates/R03-10_64911902be2d/examples").glob("*_package.zip"))
        self.assertTrue(old)
        v = PK.verify(old[0].read_bytes()); self.assertEqual(v["result"], "REPRODUCED")

    def test_import_creates_only_drafts_idempotently(self):
        d = self.d
        r0 = A.save(d, "ZZNR", {"company": "ZZNR", "cutoff": "", "case": A.eligibility(d, "ZZNR", None)["eligible"][-1]["digest"], "base": f'ZZNR-T1.v{TV.store_for(d).get("ZZNR-T1")["version"]}', "tpl": "FLOOR", "from": "2027", "through": "2027", "op": ">=", "thr": "500", "name": "pkg"})
        PV.save_post(d, {"company": "ZZNR", "tid": "ZZNR-T1", "v": ""})
        data = PK.from_desk(d, r0["tid"])
        d2 = X.practice_desk(self.tmp / "other", unknown=True)                     # another isolated workspace (real: a second copy of the real desk)
        res = PD.import_drafts(PK.open_package(data)[1]["drafts.json"], d2.root); self.assertTrue(res["authored"][0]["state"] == "IMPORTED_AS_DRAFT" and not res["refused"])
        res2 = PD.import_drafts(PK.open_package(data)[1]["drafts.json"], d2.root); self.assertEqual(res2["authored"][0]["state"], "ALREADY_PRESENT")
        self.assertEqual(TV.store_for(d2).get(r0["tid"])["spec"]["status"], "DRAFT")

    def test_authored_question_replay_is_bound_to_the_sealed_bundle(self):
        tid, data = _authored(self.d); v = PK.verify(data); e = v["components"]["drafts"]["arithmetic_replay"]["authored"]
        self.assertTrue(v["result"] == "REPRODUCED" and [(x["thesis_id"], x["status"], x["bound_to_sealed_bundle"], x["problems"]) for x in e] == [(tid, "REPRODUCED", True, [])])

    def test_an_authored_draft_changed_after_packaging_does_not_reproduce_or_import(self):
        for i, (edit, code) in enumerate([(_stale_digest, "SPEC_EDITED"), (_resealed_digest, "SPEC_DIFFERS_FROM_BUNDLE"), (_other_version, "NOT_THE_PACKAGED_THESIS")]):
            with self.subTest(code=code):
                tid, data = _authored(self.d); bad = _edit_authored(data, edit); v = PK.verify(bad); e = v["components"]["drafts"]["arithmetic_replay"]["authored"][0]
                self.assertTrue(v["result"] == "NOT_REPRODUCED" and v["components"]["drafts"]["status"] == "NOT_REPRODUCED" and e["status"] == "NOT_REPRODUCED" and e["bound_to_sealed_bundle"] is False and any(p.startswith(code) for p in e["problems"]), e)
                target = self.tmp / f"elsewhere{i}"; target.mkdir()
                with self.assertRaises(DeltaRefusal) as ei:
                    PK.import_research(bad, target)
                self.assertTrue(ei.exception.code == "PACKAGE_NOT_REPRODUCED" and not (target / "theses").exists())

    def test_an_authored_case_changed_after_packaging_is_refused_outright(self):
        _, data = _authored(self.d); bad = _edit_authored(data, _case_edited); target = self.tmp / "elsewhere"; target.mkdir()
        for call in (lambda: PK.verify(bad), lambda: PK.import_research(bad, target)):
            with self.assertRaises(DeltaRefusal) as ei:
                call()
            self.assertTrue(ei.exception.code == "THESIS_SPEC" and "STALE_CASE" in str(ei.exception))
        self.assertFalse((target / "theses").exists())


if __name__ == "__main__":
    unittest.main()
