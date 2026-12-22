"""R03-44 ya (order §04): the AI Protection page answers an ordinary research customer in EN and FR, uses the five labels, stays read-only,
states whether recorded evidence belongs to THIS build (compared, never assumed), is reachable from the customer navigation, and /controls no
longer lists recorded PASS lines without saying whether they count for the installed build. Expected outcomes: evidence ya/EXPECTED_YA_R03_44.json
(PG*, BID*, CTRL01, NAV01), written before the implementation. FICTIONAL practice workspaces only."""
import base64
import datetime
import hashlib
import json
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

try:
    import r0344_ya_helpers as H
except ImportError:
    from tests import r0344_ya_helpers as H

from v9.delta import desk as K, owner_auth as OA, opmap as OM, practice as PR, protection_view as PV
from v9.delta.store import DeltaStore

# R03-45 zc (order §06, TEST_EXPECTATION_CHANGE recorded in zc/WORKER_REPORT.json): the order's sixteen questions first, then the four R03-44 answers.
# R03-44 keys kept: provider_state, this_build, external, approval, may_read, draft_actions, export_actions, tested; ai_enabled -> hosted_ai, unverified -> incomplete, missing -> uncertain.
QUESTIONS = ["hosted_ai", "local_provider", "provider_state", "from_config", "observed", "last_check", "which_build", "this_build", "external", "approval", "ai_calc", "inspect",
             "source_changed", "source_unavailable", "incomplete", "uncertain", "may_read", "draft_actions", "export_actions", "tested"]


def _now(days=0):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name)
        self.o = PR.init(self.root / "w"); self.desk = pathlib.Path(self.o["desk"]); self.s = H.Served(self.o["workspace"], self.o["out"], self.o["desk"])

    def tearDown(self):
        self.s.close(); self.tmp.cleanup()

    def page(self, lang="en", path="/protection"):
        st, h, _ = self.s.req(path, lang=lang); self.assertEqual(st, 200, h[:400]); return h


class ReadOnlyAndHonest(Base):
    def test_eleven_answers_in_both_languages_and_five_visible_labels(self):
        for lang in ("en", "fr"):
            h = self.page(lang); self.assertIn('data-protection="answers"', h)
            self.assertEqual(re.findall(r'data-answer="([a-z_]+)"', h), QUESTIONS)
            for k in QUESTIONS:
                dd = re.search(rf'<dd data-answer="{k}"[^>]*>(.*?)</dd>', h, re.S).group(1)
                self.assertGreater(len(H.text(dd).strip()), 40, k)
            t = H.text(h)
            for code, (en, fr) in {"IMPLEMENTED_SAFEGUARD": ("IMPLEMENTED SAFEGUARD", "MESURE DE PROTECTION EN PLACE"), "OBSERVED_BEHAVIOR": ("OBSERVED BEHAVIOR", "COMPORTEMENT OBSERVÉ"),
                                   "UNVERIFIED_CONTROL": ("UNVERIFIED CONTROL", "CONTRÔLE NON VÉRIFIÉ"), "OWNER_RESERVED_EXTENSION": ("OWNER-RESERVED EXTENSION", "EXTENSION RÉSERVÉE AU PROPRIÉTAIRE"),
                                   "KNOWN_LIMITATION": ("KNOWN LIMITATION", "LIMITE CONNUE")}.items():
                self.assertIn(en if lang == "en" else fr, t); self.assertIn(f'data-label="{code}"', h)
            reg = re.search(r'<section data-protection="register".*?</section>', h, re.S).group(0)
            rows = re.findall(r"<tr>(.*?)</tr>", reg, re.S)[1:]
            from v9.delta import protection_answers as PA
            self.assertEqual(len(rows), len(PA.SAFEGUARDS))
            for r in rows:                                                                  # exactly one label per row
                self.assertEqual(len(re.findall(r'data-label="([A-Z_]+)"', r)), 1)

    def test_no_score_and_no_forbidden_claim_in_either_language(self):
        for lang in ("en", "fr"):
            t = H.text(self.page(lang))
            hits = [m.group(0) for p in H.FORBIDDEN for m in re.finditer(p, t, re.I)]
            self.assertEqual(hits, [])

    def test_opening_the_page_writes_nothing(self):
        before = H.tree(self.root / "w")
        for lang in ("en", "fr", "en", "fr"):
            self.page(lang)
        self.assertEqual(H.changed(before, H.tree(self.root / "w")), []); self.assertFalse((self.desk / "protection_receipts.jsonl").exists())

    def test_answers_are_computed_from_this_build(self):
        d = OM.stored(); rs = d["routes"]; h = self.page("en")
        self.assertEqual(re.search(r'data-approval-operations="([^"]*)"', h).group(1).split(","), list(OA.OPERATIONS))
        self.assertEqual(int(re.search(r'data-export-routes="(\d+)"', h).group(1)), sum(1 for x in rs if "DOWNLOAD" in x["effects"]))
        self.assertEqual(int(re.search(r'data-draft-actions="(\d+)"', h).group(1)), sum(1 for x in rs if x["method"] == "POST" and "WRITES_LOCAL" in x["effects"]))
        self.assertEqual(re.search(r'data-answer="external" data-network-routes="(\d+)"', h).group(1), "0")
        self.assertIn('data-ai-processing="OFF"', h)
        self.assertIn(f"{OA.ACTION_TTL // 60} minutes", H.text(h))

    def test_recorded_provider_state_is_read_from_the_workspace_ledger(self):
        from v9.delta import fixtures as FX
        for lang in ("en", "fr"):
            self.assertIn('data-provider-state="NONE_RECORDED"', self.page(lang))
        DeltaStore(self.o["workspace"], create=False).put("TaskSetup", FX.task_record(self.o["workspace"]), op_id="ya:task-setup")
        for lang in ("en", "fr"):
            h = self.page(lang); self.assertIn('data-provider-state="RECORDED"', h); self.assertIn("offline-fixture fixture/1", H.text(h)); self.assertIn('data-ai-processing="OFF"', h)

    def test_unreadable_ledger_states_nothing_about_providers(self):
        from v9.delta import store as ST
        j = pathlib.Path(self.o["workspace"]) / ST.JOURNAL; j.write_bytes((j.read_bytes() if j.exists() else b"") + b"[1]\n")
        h = self.page("en"); self.assertIn('data-provider-state="UNAVAILABLE"', h)


def _fake_dist(site: pathlib.Path, files: dict, version="0.0.1-ya"):
    """A minimal installed 'yuclaw' distribution under `site`: METADATA + RECORD listing `files` {relative path: bytes as recorded}."""
    di = site / f"yuclaw-{version}.dist-info"; di.mkdir(parents=True)
    (di / "METADATA").write_text(f"Metadata-Version: 2.1\nName: yuclaw\nVersion: {version}\n")
    lines = [f"{p},sha256={base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b'=').decode()},{len(b)}" for p, b in files.items()]
    (di / "RECORD").write_text("\n".join(lines + [f"yuclaw-{version}.dist-info/METADATA,,", f"yuclaw-{version}.dist-info/RECORD,,"]) + "\n")
    return di


class BuildIdentity(Base):
    """BID01-03: a recorded rehearsal names the installed RECORD digest; it counts for this build only when the running code IS that package."""

    def _with_site(self, files, *, put_files=None):
        site = self.root / "site"; _fake_dist(site, files)
        for p, b in (put_files or {}).items():
            (site / p).parent.mkdir(parents=True, exist_ok=True); (site / p).write_bytes(b)
        sys.path.insert(0, str(site)); self.addCleanup(sys.path.remove, str(site))
        return site

    def test_bid01_running_code_that_is_not_the_installed_package_is_never_bound(self):
        mine = pathlib.Path(PV.__file__).read_bytes()
        self._with_site({"v9/delta/protection_view.py": mine})                          # an installed package exists, but this process runs other files
        b = PV.installed(); self.assertEqual(b["state"], "OBSERVED"); self.assertEqual(b["version"], "0.0.1-ya")
        (self.desk / PV.EVIDENCE_FILE).write_text(json.dumps({"checks": [{"check": "loopback only", "pass": True}], "observed_at": _now(1), "build": {"record_sha256": b["record_sha256"], "candidate": "FAKE"}}))
        for lang in ("en", "fr"):
            h = self.page(lang)
            self.assertNotIn('data-rehearsal-state="SUPPORTED"', h)                         # cb0937ea: SUPPORTED ('bound to this installed build')
            self.assertIn('data-build-match="NOT_THIS_CODE"', h); self.assertNotIn('data-build-binding="SAME"', h)
            self.assertIn('data-evidence-state="WRONG_BUILD"', h)

    def test_bid02_a_modified_product_file_is_detected(self):
        from v9.delta import protection_answers as PA
        site = self.root / "site2"; mine = pathlib.Path(PA.__file__).read_bytes(); other = b"x = 1\n"
        _fake_dist(site, {"v9/delta/protection_answers.py": mine, "v9/delta/other.py": other})
        for p, b in (("v9/delta/protection_answers.py", mine), ("v9/delta/other.py", b"x = 2\n")):
            (site / p).parent.mkdir(parents=True, exist_ok=True); (site / p).write_bytes(b)
        from importlib import metadata as M
        dist = next(d for d in M.distributions(path=[str(site)]) if d.metadata["Name"] == "yuclaw")
        r = PA.code_match(dist, here=site / "v9/delta/protection_answers.py"); self.assertEqual((r["match"], r["files"], r["differing"]), ("MODIFIED", 2, 1))
        (site / "v9/delta/other.py").write_bytes(other)
        r = PA.code_match(dist, here=site / "v9/delta/protection_answers.py"); self.assertEqual((r["match"], r["differing"]), ("MATCHES_RECORD", 0))
        self.assertEqual(PA.code_match(dist)["match"], "NOT_THIS_CODE")                     # this process's module is not in that site
        with mock.patch.object(PV, "installed", return_value={"state": "OBSERVED", "version": "9", "record_sha256": "a" * 64, "match": "MODIFIED", "files": 2, "differing": 1}):
            (self.desk / PV.EVIDENCE_FILE).write_text(json.dumps({"checks": [{"check": "c", "pass": True}], "observed_at": _now(1), "build": {"record_sha256": "a" * 64}}))
            h = self.page("en"); self.assertIn('data-build-match="MODIFIED"', h); self.assertNotIn('data-rehearsal-state="SUPPORTED"', h)

    def test_bid03_source_checkout_without_package(self):
        import importlib.metadata as M
        try:
            M.distribution("yuclaw")
            self.skipTest("an installed yuclaw distribution is importable here; BID01 covers that case")
        except M.PackageNotFoundError:
            pass
        for lang in ("en", "fr"):
            h = self.page(lang); self.assertIn('data-build-match="NOT_INSTALLED_PACKAGE"', h)


class ControlsRecordState(Base):
    def test_ctrl01_controls_says_whether_the_listed_checks_count_for_this_build(self):
        (self.desk / PV.EVIDENCE_FILE).write_text(json.dumps({"checks": [{"check": "loopback only", "pass": True}], "observed_at": _now(1), "build": {"record_sha256": "0" * 64, "candidate": "R03-OTHER"}}))
        prot = re.search(r'data-rehearsal-state="([A-Z_]+)"', self.page("en")).group(1)
        for lang, words in (("en", "not bound to this installed build"), ("fr", "non lié à cette version installée")):
            h = self.page(lang, "/controls")
            self.assertIn(f'data-rehearsal-state="{prot}"', h); self.assertEqual(prot, "WRONG_BUILD"); self.assertIn(words, H.text(h))
            self.assertIn(f'href="/protection?lang={lang}"', h)

    def test_no_record_adds_nothing(self):
        self.assertNotIn("data-rehearsal-state", self.page("en", "/controls"))


class Navigation(Base):
    def test_nav01_protection_is_in_the_customer_navigation(self):
        pid = None
        from v9.delta import rproject as P
        pid = P.create(K.Desk(self.o["desk"]), name="Nav (fictional)", question="Where is AI Protection?")["id"]
        pages = ["/desk", "/projects", f"/project?pid={pid}", "/canada", "/controls", "/protection", "/review/proposal/check", "/company?company=ZZNR"]
        for lang, label in (("en", "AI Protection"), ("fr", "Protection IA")):
            for p in pages:
                st, h, _ = self.s.req(p, lang=lang); self.assertEqual(st, 200, p)
                links = H.nav_links(h); hit = [x for x in links if x[0] == f"/protection?lang={lang}"]
                self.assertEqual(len(hit), 1, (p, lang, links)); self.assertEqual(hit[0][1], label)
                self.assertEqual(hit[0][2], p == "/protection", p)


if __name__ == "__main__":
    unittest.main()
