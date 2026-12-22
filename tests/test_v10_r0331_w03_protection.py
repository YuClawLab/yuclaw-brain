"""R03-32 note: expectations updated for the R03-32 W02/W03 repair (Codex review of R03-31C): a malformed record is MALFORMED (distinct from
UNAVAILABLE), a record not bound to this build is WRONG_BUILD (other conditions listed in data-also), a recorded failure is RECORDED_FAILURE
(never SUPPORTED), an "independent:" checker is a CLAIM (never authenticated), paths are replaced as a whole ("[path]"), and record counts
are "records exist" (NONE_RECORDED when absent), never a pass.
R03-31 W03: the AI Protection / Protection IA read-only view on the real route, EN/FR, with fictional fixtures for missing, stale,
malformed, worker-only and independently checked records; escaping and path boundaries; opening the page writes nothing and opens
no network socket. Wording checks guard against badges, scores and claims the records do not support."""
import datetime, hashlib, http.client, json, os, pathlib, re, socket, tempfile, threading, unittest, urllib.parse
from unittest import mock

from v9.delta import desk as K, protection_view as PV, research as R, rproject as P

RLO = "\u202e"


def tree_digest(root: pathlib.Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(str(p.relative_to(root)).encode()); h.update(b"D" if p.is_dir() else p.read_bytes() if p.is_file() else b"L")
    return h.hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        from v9.delta import practice as PR
        init = PR.init(pathlib.Path(self.tmp.name) / "fictional"); root = pathlib.Path(init["desk"]); self.init = init
        self.d = K.Desk(root); self.root = root

    def evidence(self, obj=None, raw=None):
        (self.root / PV.EVIDENCE_FILE).write_text(raw if raw is not None else json.dumps(obj), encoding="utf-8")

    def page(self, lang="en"):
        b = PV.v_protection(self.d, lang, {}); return b.decode("utf-8") if isinstance(b, bytes) else b

    def now(self, days=0):
        return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class States(Base):
    def test_missing_record(self):
        for lang in ("en", "fr"):
            p = self.page(lang); self.assertIn('data-rehearsal-state="MISSING"', p)
        self.assertIn("Protection IA", self.page("fr")); self.assertIn("AI Protection", self.page("en"))

    def test_malformed_and_unreadable_records_are_unavailable_not_passing(self):
        for raw in ("{not json", json.dumps({"checks": "PASS"}), json.dumps({"checks": [{"check": "x", "pass": "yes"}]}), json.dumps([1, 2])):
            with self.subTest(raw=raw[:20]):
                self.evidence(raw=raw); p = self.page()
                self.assertIn('data-rehearsal-state="MALFORMED"', p); self.assertNotIn('data-check-pass="1"', p)
        self.evidence(raw="x" * (PV.MAX_RECORD_BYTES + 1)); self.assertIn('data-rehearsal-state="UNAVAILABLE"', self.page())

    def test_symlinked_record_is_not_followed(self):
        outside = pathlib.Path(self.tmp.name) / "outside.json"; outside.write_text(json.dumps({"checks": [{"check": "outside secret", "pass": True}]}))
        os.symlink(outside, self.root / PV.EVIDENCE_FILE); p = self.page()
        self.assertIn('data-rehearsal-state="UNAVAILABLE"', p); self.assertNotIn("outside secret", p)

    def test_empty_checks_is_not_tested(self):
        self.evidence({"checks": []}); self.assertIn('data-rehearsal-state="NOT_TESTED"', self.page())

    def test_old_or_unbound_record_is_stale_and_worker_only(self):
        self.evidence({"checks": [{"check": "loopback only", "pass": True}], "observed_at": self.now(45)})
        p = self.page(); self.assertIn('data-rehearsal-state="WRONG_BUILD"', p); self.assertIn('data-also="STALE"', p); self.assertIn('data-checked-by="WORKER_ONLY"', p); self.assertIn('data-build-binding="NONE"', p)
        self.evidence({"checks": [{"check": "loopback only", "pass": True}], "observed_at": self.now(1), "build": {"record_sha256": "0" * 64, "candidate": "R03-OTHER"}})
        p = self.page(); self.assertIn('data-rehearsal-state="WRONG_BUILD"', p); self.assertIn('data-build-binding="OTHER"', p)

    def test_fresh_record_for_this_build_and_independent_checker_as_recorded(self):
        b = PV.installed()
        with mock.patch.object(PV, "installed", return_value={"state": "OBSERVED", "version": "9.1.0", "record_sha256": "a" * 64}):
            self.evidence({"checks": [{"check": "loopback only", "pass": True}, {"check": "package refusal", "pass": False}], "observed_at": self.now(2),
                           "build": {"record_sha256": "a" * 64, "candidate": "R03-31C_fixture"}, "checked_by": "independent:Codex"})
            for lang in ("en", "fr"):
                p = self.page(lang)
                self.assertIn('data-rehearsal-state="RECORDED_FAILURE"', p); self.assertIn('data-checked-by="CLAIMED_INDEPENDENT_UNVERIFIED"', p); self.assertIn("Codex", p)
                self.assertIn('data-check-pass="0"', p)                                          # a recorded FAIL is shown, never folded into a badge
        self.assertIn(b["state"], ("OBSERVED", "NOT_INSTALLED_PACKAGE"))


class Boundaries(Base):
    def test_escaping_reveal_and_paths(self):
        self.evidence({"checks": [{"check": f"<script>alert(1)</script> {RLO}cod.exe", "pass": True}], "observed_at": self.now(1),
                       "evidence": "/home/someone/private/run/evidence_x/SECRET_NAME.json and C:\\Users\\x\\a.json", "environment": "spark /etc/hosts"})
        p = self.page()
        self.assertNotIn("<script>alert", p); self.assertIn("&lt;script&gt;", p); self.assertNotIn(RLO, p); self.assertIn("[U+202E]", p)
        self.assertNotIn("/home/someone", p); self.assertNotIn("SECRET_NAME", p); self.assertIn("[path]", p); self.assertNotIn("C:\\Users", p); self.assertNotIn("/etc/", p)
        self.assertNotIn(str(self.root.parent), p)                                               # the workspace is named, not located

    def test_opening_writes_nothing_and_opens_no_socket(self):
        pid = P.create(self.d, name="W03 fixture", question="q")["id"]
        self.evidence({"checks": [{"check": "x", "pass": True}], "observed_at": self.now(1)})
        before = tree_digest(self.root)
        with mock.patch.object(socket, "socket", side_effect=AssertionError("network socket opened on page view")):
            self.page("en"); self.page("fr")
        self.assertEqual(before, tree_digest(self.root)); self.assertTrue(pid)

    def test_empty_workspace_creates_no_folder(self):
        rv = self.root / "review"
        if rv.is_dir() and not any(rv.iterdir()):
            rv.rmdir()
        self.assertFalse(rv.exists()); before = tree_digest(self.root); self.page()
        self.assertFalse((self.root / "review").exists()); self.assertEqual(before, tree_digest(self.root))

    def test_records_are_counted_from_existing_kinds(self):
        P.create(self.d, name="W03 fixture", question="q"); p = self.page()
        self.assertIn('data-state="NONE_RECORDED"', p)                                           # no workbook import or source context yet

    def test_wording_has_no_badge_score_or_unsupported_claim(self):
        self.evidence({"checks": [{"check": "x", "pass": True}], "observed_at": self.now(1)})
        for lang in ("en", "fr"):
            import html as _h
            p = _h.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<style>.*?</style>", "", self.page(lang), flags=re.S))).lower()
            p = p.replace("no protection score or probability is computed", "").replace("aucun score ni aucune probabilité de protection n’est calculé", "")
            for bad in ("secure", "sécurisé", "score", "probability", "probabilité", "canadian hosted", "hébergé au canada", "certified as", "is offline"):
                self.assertNotIn(bad, p, (lang, bad))
            self.assertIsNone(re.search(r"\d\s*%", p), lang); self.assertTrue("still read inside this program" in p or "encore lus dans ce programme" in p, lang)       # R03-48 wp TEST_EXPECTATION_CHANGE (was "not_isolated")
        self.assertIn("worker", re.sub(r"<[^>]+>", " ", self.page("en")).lower())


class Route(Base):
    def test_served_route_en_fr(self):
        from v9.delta import web
        s = web.DeltaServer(self.init["workspace"], self.init["out"], port=0, desk_dir=str(self.root))
        threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(s.shutdown)
        for lang, title in (("en", "AI Protection"), ("fr", "Protection IA")):
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); c.request("GET", "/protection?" + urllib.parse.urlencode({"lang": lang}), headers={"Host": "127.0.0.1"})
            r = c.getresponse(); body = r.read().decode()
            self.assertEqual(r.status, 200); self.assertIn(title, body); self.assertNotIn("<script", body); self.assertIn("default-src 'none'", r.getheader("Content-Security-Policy"))
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); c.request("GET", "/controls", headers={"Host": "127.0.0.1"})
        self.assertIn("/protection", c.getresponse().read().decode())


if __name__ == "__main__":
    unittest.main()
