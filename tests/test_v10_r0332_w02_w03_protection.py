"""R03-32 W02/W03: the AI Protection / Protection IA page after the Codex review of R03-31C.

W02: one display policy for every record-derived text (paths replaced as a whole; Unix, Windows, UNC, home, relative, file: URLs,
punctuation-wrapped and invisible-character-laced); explicit read boundaries (no symbolic link at the final or a parent component,
no hard link, regular file inside the workspace, size bound) for the purpose marker, the rehearsal record, the research journal and the
received inbox. W03: honest states (missing, unavailable, malformed, not tested, future-dated, wrong build, stale, recorded failure,
supported), observed-now kept apart from design statements, returned-workbook evidence from import records only, and an
"independent:" checker shown as an unverified claim. Every file here is a fictional fixture inside the test's own temporary folder."""
import datetime, hashlib, html, http.client, json, os, pathlib, re, socket, subprocess, tempfile, threading, unittest, urllib.parse
from unittest import mock

from v9.delta import desk as K, protection_view as PV, research as R, rproject as P

CANARY = "FICTIONAL_SECRET_CANARY"
PATHS = [f"/private/{CANARY}/a.txt", f"C:\\Users\\{CANARY}\\b.json", f"\\\\server\\{CANARY}\\c", f"file:///home/{CANARY}/d", f"~/{CANARY}/e", f"../{CANARY}/f",
         f"(/srv/{CANARY}/g)", f'"/opt/{CANARY}/h"', f"key:/var/{CANARY}/i", f"/x/{CANARY}\u200b/j", f"/y/\u202e{CANARY}/k", f"C:/Users/{CANARY}/l"]


def tree(root: pathlib.Path) -> str:
    """Names, types, bytes and modification times of everything under root (links are not followed)."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        st = os.lstat(p); h.update(str(p.relative_to(root)).encode()); h.update(str((st.st_mode, st.st_size, st.st_mtime_ns)).encode())
        if p.is_file() and not p.is_symlink():
            h.update(p.read_bytes())
    return h.hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        from v9.delta import practice as PR
        init = PR.init(pathlib.Path(self.tmp.name) / "fictional"); self.init = init; self.root = pathlib.Path(init["desk"]); self.d = K.Desk(self.root)
        self.foreign = pathlib.Path(self.tmp.name) / "foreign_project"; self.foreign.mkdir()

    def evidence(self, obj=None, raw=None):
        (self.root / PV.EVIDENCE_FILE).write_text(raw if raw is not None else json.dumps(obj), encoding="utf-8")

    def page(self, lang="en"):
        return PV.v_protection(self.d, lang, {}).decode("utf-8")

    def now(self, **kw):
        return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def same_build(self):
        return mock.patch.object(PV, "installed", return_value={"state": "OBSERVED", "version": "9.1.0", "record_sha256": "a" * 64})


class DisplayPolicy(Base):
    def test_safe_text_replaces_every_path_form(self):
        for p in PATHS:
            with self.subTest(p=p):
                out = PV.safe_text("check " + p + " done"); self.assertNotIn(CANARY, out); self.assertIn("[path]", out)
        self.assertEqual(PV.safe_text("N/A 3/5 and/or https://example.org/x"), "N/A 3/5 and/or https://example.org/x")     # not paths; a URL is shown as text (never a link)
        self.assertIn("[chemin]", PV.safe_text("/a/b", "fr")); self.assertTrue(PV.safe_text("x" * 5000).endswith("…"))

    def test_canaries_in_every_displayed_field_never_reach_the_page_en_fr(self):
        from v9.delta import research as R_
        (self.root / R_.ISOLATION_MARKER).write_text(json.dumps({"purpose": "fictional " + " ".join(PATHS)}))
        checks = [{"check": f"check {p}", "pass": True} for p in PATHS]
        with self.same_build():
            self.evidence({"checks": checks, "observed_at": self.now(days=-1), "build": {"record_sha256": "a" * 64, "candidate": "cand " + PATHS[0]}, "checked_by": "independent:" + PATHS[1],
                           "limits": ["limit " + p for p in PATHS], "evidence": " ".join(PATHS), "environment": " ".join(PATHS)})
            st = R.ResearchStore(self.root)
            st.save("CITATION_CONTEXT", {"recorded_state": "SUPPORTED " + PATHS[2], "project": "PJ-x"}, name="fictional context")
            for lang in ("en", "fr"):
                p = self.page(lang)
                with self.subTest(lang=lang):
                    self.assertNotIn(CANARY, p); self.assertIn("[chemin]" if lang == "fr" else "[path]", p)
                    self.assertNotIn(str(self.tmp.name), p)
                    self.assertEqual([a for a in re.findall(r"<a [^>]*>", p) if not a.startswith('<a href="/')], ['<a class="skip" href="#main">'])   # only the page's own routes (and the shell's skip link); record text never becomes a link
        raw = json.loads((self.root / PV.EVIDENCE_FILE).read_text()); self.assertEqual(raw["checks"][0]["check"], "check " + PATHS[0])    # the raw record is unchanged


class ReadBoundaries(Base):
    def test_final_component_symlinks_are_not_followed(self):
        (self.foreign / "marker.json").write_text(json.dumps({"purpose": "FOREIGN_PURPOSE_CANARY"}))
        (self.foreign / "ev.json").write_text(json.dumps({"checks": [{"check": "FOREIGN_CHECK_CANARY", "pass": True}], "observed_at": self.now()}))
        os.symlink(self.foreign / "marker.json", self.root / R.ISOLATION_MARKER) if not (self.root / R.ISOLATION_MARKER).exists() else None
        if not (self.root / R.ISOLATION_MARKER).is_symlink():
            (self.root / R.ISOLATION_MARKER).unlink(); os.symlink(self.foreign / "marker.json", self.root / R.ISOLATION_MARKER)
        os.symlink(self.foreign / "ev.json", self.root / PV.EVIDENCE_FILE)
        self.assertIsNone(PV.purpose(self.root))
        for lang in ("en", "fr"):
            p = self.page(lang); self.assertNotIn("FOREIGN_PURPOSE_CANARY", p); self.assertNotIn("FOREIGN_CHECK_CANARY", p)
            self.assertIn('data-purpose-state="UNAVAILABLE"', p); self.assertIn('data-rehearsal-state="UNAVAILABLE"', p)

    def test_parent_directory_symlinks_and_hard_links_are_not_followed(self):
        fr = self.foreign / "review"; fr.mkdir()
        (fr / "research.jsonl").write_text(json.dumps({"schema": "yuclaw.research-record/1", "kind": "CITATION_CONTEXT", "id": "CC-9", "revision": 1, "body": {"recorded_state": "FOREIGN_STORE_CANARY"}, "created_at": self.now()}) + "\n")
        rv = self.root / "review"
        if rv.exists():
            for x in sorted(rv.rglob("*"), reverse=True):
                x.unlink() if x.is_file() or x.is_symlink() else x.rmdir()
            rv.rmdir()
        os.symlink(fr, rv)
        (self.foreign / "packages" / "inbox").mkdir(parents=True); (self.foreign / "packages" / "inbox" / "x.zip").write_bytes(b"PK")
        pk = self.root / "packages"
        if pk.exists() and not pk.is_symlink():
            for x in sorted(pk.rglob("*"), reverse=True):
                x.unlink() if x.is_file() or x.is_symlink() else x.rmdir()
            pk.rmdir()
        os.symlink(self.foreign / "packages", pk)
        hard = self.foreign / "hard.json"; hard.write_text(json.dumps({"checks": [{"check": "HARDLINK_CANARY", "pass": True}], "observed_at": self.now()})); os.link(hard, self.root / PV.EVIDENCE_FILE)
        s = PV.status(self.d)
        self.assertEqual((s["records"]["journal"], s["received_state"], s["rehearsal"]["state"]), ("UNAVAILABLE", "UNAVAILABLE", "UNAVAILABLE"))
        for lang in ("en", "fr"):
            p = self.page(lang)
            for c in ("FOREIGN_STORE_CANARY", "HARDLINK_CANARY"):
                self.assertNotIn(c, p)
            self.assertIn('data-inbox-state="UNAVAILABLE"', p)

    def test_malformed_and_oversized_inputs_are_honest(self):
        self.evidence(raw="\xff\xfe not json"); self.assertEqual(PV.status(self.d)["rehearsal"]["state"], "MALFORMED")
        self.evidence(raw="x" * (PV.MAX_RECORD_BYTES + 1)); self.assertEqual(PV.status(self.d)["rehearsal"]["state"], "UNAVAILABLE")
        (self.root / "review").mkdir(exist_ok=True); (self.root / "review" / "research.jsonl").write_text('{"schema": "yuclaw.research-record/1", "kind": "X"}\nnot json\n{"a": 1}\n')
        self.assertEqual(PV.status(self.d)["records"]["journal"], "MALFORMED")
        with mock.patch.object(PV, "MAX_STORE_BYTES", 10):
            self.assertEqual(PV.status(self.d)["records"]["journal"], "UNAVAILABLE")
        os.mkfifo(self.root / "fifo.json")
        self.assertEqual(PV.local_file(self.root, ("fifo.json",), 100)[0], "UNAVAILABLE")                     # never blocks on a non-regular file


class States(Base):
    CH = [{"check": "loopback only", "pass": True}]

    def state(self, rec, same=True):
        self.evidence(rec)
        if same:
            with self.same_build():
                return PV.status(self.d)["rehearsal"]
        return PV.status(self.d)["rehearsal"]

    def test_every_state_is_distinct(self):
        B = {"record_sha256": "a" * 64}
        cases = [({"checks": self.CH, "observed_at": self.now(days=-1), "build": B}, "SUPPORTED"),
                 ({"checks": self.CH, "observed_at": self.now(minutes=2), "build": B}, "SUPPORTED"),            # within the 5-minute clock-skew allowance: age 0, not "fresher"
                 ({"checks": self.CH, "observed_at": "2099-01-01T00:00:00+00:00", "build": B}, "FUTURE_DATED"),
                 ({"checks": self.CH, "observed_at": self.now(hours=1), "build": B}, "FUTURE_DATED"),
                 ({"checks": self.CH, "observed_at": "yesterday", "build": B}, "MALFORMED"),
                 ({"checks": self.CH, "build": B}, "MALFORMED"),
                 ({"checks": [], "observed_at": self.now(days=-1), "build": B}, "NOT_TESTED"),
                 ({"checks": self.CH, "observed_at": self.now(days=-1), "build": {"record_sha256": "b" * 64}}, "WRONG_BUILD"),
                 ({"checks": self.CH, "observed_at": self.now(days=-1)}, "WRONG_BUILD"),
                 ({"checks": self.CH, "observed_at": self.now(days=-45), "build": B}, "STALE"),
                 ({"checks": self.CH + [{"check": "refusal", "pass": False}], "observed_at": self.now(days=-1), "build": B}, "RECORDED_FAILURE")]
        for rec, want in cases:
            with self.subTest(want=want, at=rec.get("observed_at")):
                r = self.state(rec); self.assertEqual(r["state"], want)
                if want == "SUPPORTED":
                    self.assertGreaterEqual(r["age_days"], 0)
        r = self.state({"checks": self.CH, "observed_at": "2099-01-01T00:00:00+00:00", "build": {"record_sha256": "b" * 64}})
        self.assertEqual((r["state"], r["also"]), ("FUTURE_DATED", ["WRONG_BUILD"]))
        for lang in ("en", "fr"):
            self.evidence({"checks": self.CH, "observed_at": "2099-01-01T00:00:00+00:00", "build": B})
            with self.same_build():
                p = self.page(lang)
            self.assertIn('data-rehearsal-state="FUTURE_DATED"', p); self.assertNotIn('data-rehearsal-state="SUPPORTED"', p)

    def test_independent_is_a_claim_never_authenticated(self):
        with self.same_build():
            self.evidence({"checks": self.CH, "observed_at": self.now(days=-1), "build": {"record_sha256": "a" * 64}, "checked_by": "independent:Codex"})
            for lang in ("en", "fr"):
                p = self.page(lang)
                self.assertIn('data-checked-by="CLAIMED_INDEPENDENT_UNVERIFIED"', p); self.assertNotIn('data-checked-by="INDEPENDENT"', p)


class ObservedVsDesignAndImports(Base):
    def test_design_statements_are_labelled_and_not_observations(self):
        for lang in ("en", "fr"):
            p = self.page(lang)
            obs = p.split('data-protection="observed"')[1].split("</section>")[0]; des = p.split('data-protection="design"')[1].split("</section>")[0]
            self.assertIn("data-design-model", des); self.assertIn("data-design-server", des); self.assertNotIn("data-design", obs)
            self.assertIn("does not verify" if lang == "en" else "ne les vérifie pas", des); self.assertIn("data-offline-setting", obs)
            self.assertIn('data-parser-isolation="CONFINED_WORKER"', p)                         # R03-48 wp: TEST_EXPECTATION_CHANGE (owner order: parsers now confined)

    def test_returned_workbook_evidence_counts_imports_not_exports(self):
        from v9.delta import fplan as F, wbfund as WB
        st = R.ResearchStore(self.root); pid = P.create(self.d, name="imports", question="q")["id"]
        p_ = F._base("protection import fixture", semantics=F.SEMANTICS_V4, money_unit="USD", share_unit="shares", opening={"as_of": F._d(1), "pools": [F._pool("15")]},
                     obligations=[F._ob("DUE", 3, "20")], actions=[F._eq("EQ10", 2, "5", price="1")])
        rec = F.save(self.d, p_, F.preview(p_)["token"], project=pid)
        folder = pathlib.Path(self.tmp.name) / "exp"; ex = WB.export(self.d, rec, project=pid, editable=["EQ10"], lang="en", folder=folder)
        s = PV.status(self.d)["records"]; self.assertEqual((s["imports"]["state"], s["imports"]["count"], s["exports"]["count"]), ("NONE_RECORDED", 0, 1))
        p = self.page(); self.assertIn('data-exports="1"', p)
        data = (folder / ex["body"]["file"]).read_bytes(); ins = WB.inspect(self.d, data, "x.xlsx", project=pid)
        self.assertEqual(ins["state"], "NO_EDIT"); s = PV.status(self.d)["records"]; self.assertEqual(s["imports"]["count"], 0)          # an unchanged file is not an import
        cell = ex["body"]["allowlist"][0]["cell"].split("!")[1]
        import io, zipfile
        def edit(b):
            z = zipfile.ZipFile(io.BytesIO(b)); bio = io.BytesIO()
            with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as o:
                for i in z.infolist():
                    x = z.read(i.filename)
                    if i.filename == "xl/worksheets/sheet1.xml":
                        x = re.sub(rf'<c r="{cell}"([^>]*?)(/>|>.*?</c>)', lambda m: f'<c r="{cell}"' + (re.search(r'\ss="\d+"', m.group(1)).group(0) if re.search(r'\ss="\d+"', m.group(1)) else "") + '><v>6</v></c>', x.decode(), count=1, flags=re.S).encode()
                    o.writestr(i.filename, x)
            return bio.getvalue()
        d2 = edit(data); ins = WB.inspect(self.d, d2, "x.xlsx", project=pid); self.assertEqual(ins["state"], "PREVIEW", ins.get("problems"))
        WB.save(self.d, ins, ins["preview_id"], project=pid, data=d2)
        s = PV.status(self.d)["records"]; self.assertEqual((s["imports"]["state"], s["imports"]["count"], s["imports"]["consumed_exports"]), ("RECORDED", 1, 1))
        p = self.page("fr"); self.assertIn('data-state="RECORDED"', p)


class ReadOnlyAndRoute(Base):
    def test_opening_changes_nothing_and_makes_no_network_process_or_model_call(self):
        P.create(self.d, name="ro", question="q"); self.evidence({"checks": [{"check": "x", "pass": True}], "observed_at": self.now(days=-1)})
        (self.root / R.ISOLATION_MARKER).write_text(json.dumps({"purpose": "fictional /private/x/y"}))
        before = tree(self.root)
        with mock.patch.object(socket, "socket", side_effect=AssertionError("socket")), mock.patch.object(socket, "create_connection", side_effect=AssertionError("connect")), \
                mock.patch.object(subprocess, "Popen", side_effect=AssertionError("process")):
            for lang in ("en", "fr"):
                self.page(lang)
        self.assertEqual(before, tree(self.root))

    def test_served_route_with_canaries_en_fr(self):
        from v9.delta import web
        with self.same_build():
            self.evidence({"checks": [{"check": "c " + PATHS[0], "pass": True}], "observed_at": self.now(days=-1), "checked_by": "independent:" + PATHS[3], "limits": [PATHS[1]], "evidence": PATHS[2]})
        s = web.DeltaServer(self.init["workspace"], self.init["out"], port=0, desk_dir=str(self.root))
        threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(s.shutdown)
        before = tree(self.root)
        for lang in ("en", "fr"):
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); c.request("GET", "/protection?" + urllib.parse.urlencode({"lang": lang}), headers={"Host": "127.0.0.1"})
            r = c.getresponse(); body = html.unescape(r.read().decode())
            self.assertEqual(r.status, 200); self.assertNotIn(CANARY, body); self.assertIn('data-checked-by="CLAIMED_INDEPENDENT_UNVERIFIED"', body)
        self.assertEqual(before, tree(self.root))


if __name__ == "__main__":
    unittest.main()
