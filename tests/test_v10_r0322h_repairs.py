"""R03-22H defect-only repairs found by the R03-23 separate-implementer review of R03-22G (evidence_r0323_completion_*/
R03_22G_REPAIR_REVIEW.json). Fictional, disposable artifacts only.

A9b   an extra file (extension module) next to a verified module is reported, not only *.py/*.pyc
A12   the checker refuses a non-isolated invocation; under -I a poisoned PYTHONPATH/user site neither runs nor changes the result
A14   *.egg-link records and directory (editable/source-tree) direct_url.json records are refused; a wheel's archive_info is not
FLOOR install.sh removes setuptools' startup hook from a NEW Python 3.10/3.11 venv so the strict check passes on the floor
B13   a stored amount that is not its cited value: the brief never calls the item SUPPORTED; the plan page says what is wrong (EN/FR)
"""
import hashlib, html, http.client, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading, unittest, urllib.parse, venv, zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPERS = pathlib.Path(os.environ.get("YUCLAW_HANDOFF_SOURCE", str(ROOT / "tools/candidate_handoff")))
CLEAN = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}


class Synthetic(unittest.TestCase):
    """A tiny candidate (yuclaw + openpyxl stand-ins) installed by plain file copy into a pip-less venv."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="r0322h-"); self.addCleanup(self.tmp.cleanup); self.root = pathlib.Path(self.tmp.name)
        self.env = self.root / "venv é"; venv.EnvBuilder(with_pip=False, symlinks=True).create(self.env)
        self.site = self.env / "lib" / ("python%d.%d" % sys.version_info[:2]) / "site-packages"
        self.c = self.root / "candidate"
        for sub in ("wheel", "wheelhouse", "pins"):
            (self.c / sub).mkdir(parents=True)
        main = self.wheel("yuclaw", "9.1.0", "v9", "wheel"); pin = self.wheel("openpyxl", "3.1.5", "openpyxl", "wheelhouse")
        rel = main.relative_to(self.c).as_posix(); h = hashlib.sha256(main.read_bytes()).hexdigest()
        (self.c / "CANDIDATE.json").write_text(json.dumps({"wheel": {"file": rel, "sha256": h}})); (self.c / "PAYLOAD.json").write_text(json.dumps({"files": [{"path": rel, "sha256": h}]}))
        (self.c / "pins/runtime.lock").write_text(f"wheelhouse/{pin.name} --hash=sha256:{hashlib.sha256(pin.read_bytes()).hexdigest()}\n")
        self.marker = self.root / "marker"

    def wheel(self, name, version, pkg, folder):
        out = self.c / folder / f"{name}-{version}-py3-none-any.whl"
        di = f"{name}-{version}.dist-info"
        files = {f"{pkg}/__init__.py": "VALUE = 1\n", f"{pkg}/mod.py": "X = 2\n", f"{di}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\nRequires-Python: >=3.10\n",
                 f"{di}/WHEEL": "Wheel-Version: 1.0\nGenerator: r0322h-test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
        import base64
        rec = "".join(f"{p},sha256={base64.urlsafe_b64encode(hashlib.sha256(d.encode()).digest()).rstrip(b'=').decode()},{len(d.encode())}\n" for p, d in files.items()) + f"{di}/RECORD,,\n"
        with zipfile.ZipFile(out, "w") as z:
            for p, data in list(files.items()) + [(f"{di}/RECORD", rec)]:
                z.writestr(p, data); t = self.site / p; t.parent.mkdir(parents=True, exist_ok=True); t.write_text(data)
        return out

    def run_check(self, *, isolated=True, env=None):
        out = self.root / "pf.json"
        if out.exists():
            out.unlink()
        argv = [sys.executable] + (["-I"] if isolated else []) + [str(HELPERS / "preflight.py"), "--candidate", str(self.c), "--venv", str(self.env), "--json", str(out)]
        p = subprocess.run(argv, capture_output=True, text=True, timeout=60, env=env or CLEAN)
        return p.returncode, json.loads(out.read_text())

    def assertBlocked(self, needle=None, **kw):
        rc, r = self.run_check(**kw)
        self.assertNotEqual(rc, 0); self.assertEqual(r["result"], "BLOCKED")
        if needle:
            self.assertIn(needle, json.dumps(r))
        return r

    def test_positive_control(self):
        rc, r = self.run_check(); self.assertEqual((rc, r["result"]), (0, "MINIMAL_RUNTIME_INSTALLABLE_OFFLINE"))

    def test_A9b_extension_module_next_to_a_verified_module_is_reported(self):
        for suffix in (".cpython-312-aarch64-linux-gnu.so", ".abi3.so", ".so", ".cpython-312-darwin.so"):
            f = self.site / "v9" / ("mod" + suffix); f.write_bytes(b"\x7fELF fictional")
            self.assertBlocked("v9/mod" + suffix + ":UNEXPECTED_FILE"); f.unlink()
        (self.site / "v9" / "data.bin").write_bytes(b"x"); self.assertBlocked("v9/data.bin:UNEXPECTED_FILE")

    def test_A12_non_isolated_invocation_is_refused(self):
        r = self.assertBlocked("INVOCATION_NOT_ISOLATED", isolated=False)
        self.assertEqual(r["invocation"]["state"], "INVOCATION_NOT_ISOLATED")

    def test_A12_poisoned_environment_has_no_effect_under_I(self):
        pdir = self.root / "pp"; pdir.mkdir(); code = f"open({str(self.marker)!r}, 'w').write('x')\n"
        (pdir / "sitecustomize.py").write_text(code); ub = self.root / "ub"; us = ub / "lib" / ("python%d.%d" % sys.version_info[:2]) / "site-packages"; us.mkdir(parents=True); (us / "usercustomize.py").write_text(code)
        st = self.root / "st.py"; st.write_text(code)
        env = dict(CLEAN, PYTHONPATH=str(pdir), PYTHONUSERBASE=str(ub), PYTHONSTARTUP=str(st), PYTHONHOME=str(self.root / "nohome"))
        rc, r = self.run_check(env=env); self.assertEqual(rc, 0); self.assertFalse(self.marker.exists())
        (self.site / "v9/mod.py").write_text("X = 3\n"); self.assertBlocked("v9/mod.py", env=env); self.assertFalse(self.marker.exists())

    def test_A14_egg_link_and_directory_direct_url_are_refused(self):
        (self.site / "yuclaw.egg-link").write_text("/somewhere/worktree\n.\n"); self.assertBlocked("yuclaw.egg-link:UNEXPECTED_REDIRECT"); (self.site / "yuclaw.egg-link").unlink()
        du = self.site / "yuclaw-9.1.0.dist-info" / "direct_url.json"
        du.write_text(json.dumps({"url": "file:///somewhere/worktree", "dir_info": {"editable": True}})); self.assertBlocked("yuclaw:EDITABLE_OR_SOURCE_TREE_INSTALL")
        du.write_text(json.dumps({"url": "file:///somewhere/worktree", "dir_info": {}})); self.assertBlocked("yuclaw:EDITABLE_OR_SOURCE_TREE_INSTALL")
        du.write_text("{not json"); self.assertBlocked("yuclaw:DIRECT_URL_UNREADABLE")
        du.write_text(json.dumps({"url": "file:///c/wheel/yuclaw-9.1.0-py3-none-any.whl", "archive_info": {"hashes": {"sha256": "0" * 64}}}))
        rc, r = self.run_check(); self.assertEqual(rc, 0, r)                                  # a normal wheel install record is not a redirect

    def test_helpers_invoke_python_isolated(self):
        sh = (HELPERS / "mac_check.sh").read_text()
        calls = re.findall(r"(?m)^\s*(?:if .*?)?python3(?: (-\S+))?", sh)
        self.assertTrue(calls); self.assertTrue(all(c == "-I" for c in calls), calls)
        ins = (HELPERS / "install.sh").read_text()
        for line in ins.splitlines():
            if re.search(r"\bpython3?\b|bin/python", line) and not line.lstrip().startswith("#"):
                self.assertIn(" -I ", line + " ", line)


@unittest.skipUnless(shutil.which("python3.10"), "python3.10 not on PATH")
class Floor(unittest.TestCase):
    def test_install_sh_on_python310_passes_the_strict_check(self):
        """FLOOR: a real `python3.10 -m venv` carries setuptools' distutils-precedence.pth; install.sh removes it offline."""
        with tempfile.TemporaryDirectory(prefix="r0322h-floor-") as t:
            t = pathlib.Path(t); b = t / "bin"; b.mkdir(); (b / "python3").symlink_to(shutil.which("python3.10"))
            syn = Synthetic("test_positive_control"); syn.setUp()
            try:
                shutil.copy(HELPERS / "install.sh", syn.c / "install.sh"); (syn.c / "mac_handoff").mkdir(); shutil.copy(HELPERS / "preflight.py", syn.c / "mac_handoff" / "preflight.py")   # R03-23: install.sh runs the ownership check first
                env = dict(CLEAN, PATH=f"{b}:/usr/bin:/bin"); target = t / "v é"
                p = subprocess.run(["sh", str(syn.c / "install.sh"), str(target)], capture_output=True, text=True, env=env, timeout=300)
                self.assertEqual(p.returncode, 0, p.stderr[-800:])
                site = target / "lib/python3.10/site-packages"
                self.assertFalse(list(site.glob("*.pth")), sorted(x.name for x in site.iterdir()))
                syn.env, syn.site = target, site
                # R03-24: the checker must be the interpreter that created the environment (interpreter start-up is verified first),
                # by the same path, as in install.sh/mac_check.sh where the same python3 on PATH does both
                out = t / "pf.json"; q = subprocess.run([str(b / "python3"), "-I", str(HELPERS / "preflight.py"), "--candidate", str(syn.c), "--venv", str(target), "--json", str(out)], capture_output=True, text=True, env=CLEAN, timeout=60)
                self.assertEqual(q.returncode, 0, out.read_text()[-1500:])
            finally:
                syn.tmp.cleanup()


class StoredMismatchReaders(unittest.TestCase):
    """B13: a plan stored with DUE 26 while it claims the cited 28/30 (a synthetic stand-in for a plan saved by an older runtime
    through an old workbook export) — readers must not show item-level support."""
    def setUp(self):
        import copy
        from v9.delta import citectx as CX, desk as K, fplan as F, funding_view as FV, practice as PR, research as R, rproject as P
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "w é", f15_whole_units=True); self.d = K.Desk(o["desk"]); self.o = o
        PR.seed_f15(self.d, o["root"], with_question=True, whole_units=True); a = PR.seed_action_sources(self.d, o["root"])
        self.pid = P.create(self.d, name="R03-22H readers (fictional)", question="q")["id"]; q = a["question"]
        cc = CX.save(self.d, CX.draft(CX.propose(self.d, q["tid"], q["version"], a["facts"]["repay"]), {"currency": "USD"}, use_source_mapping=False), project=self.pid)
        E = "ZZ Fixture Co"; st = R.ResearchStore(self.d.root)
        plan = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "label": "R03-22H L (fictional)", "money_unit": "USD", "currency": "USD", "share_unit": "shares", "share_class": "common", "entity": E,
                "opening_shares": "1000", "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
                "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": "40", "entity": E, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
                "obligations": [{"id": "DUE", "date": "2027-01-03", "amount": "30", "use": "debt", "entity": E, "label": "DUE", "origin": "SOURCE", "ref": {"id": cc["id"], "rev": cc["revision"], "field": "citation.value"},
                                 "context_ref": {"id": cc["id"], "rev": cc["revision"]}}], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
        plan = FV.bind_contexts(self.d, plan); self.good = F.save(self.d, plan, F.preview(plan)["token"], project=self.pid)
        bad = copy.deepcopy(F.plan_body(self.good)); bad["obligations"][0]["amount"] = "26"; bad["label"] = "R03-22H L — stored mismatch (synthetic older-runtime record)"; bad["project"] = self.pid
        self.bad = st.save("FUNDING_PLAN", bad, name=bad["label"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_brief_item_state_is_conflict_in_both_languages(self):
        from v9.delta import fbrief as FB
        b = FB.compose(self.d, self.bad); src = [c for c in b["claims"] if c["id"] == "src:DUE"][0]
        self.assertEqual(b["sources"][0]["state"], "CONFLICT"); self.assertNotIn("SUPPORTED", src["en"]); self.assertNotIn("SUPPORTED", src["fr"])
        self.assertIn("holds 26, which is not the cited value", src["en"]); self.assertIn("contient 26, qui n'est pas la valeur citée", src["fr"])
        g = FB.compose(self.d, self.good); self.assertEqual(g["sources"][0]["state"], "SUPPORTED"); self.assertNotIn("amount_conflict", g["sources"][0])   # unchanged for a consistent plan

    def page(self, plan_id, lang):
        from v9.delta import web
        s = web.DeltaServer(str(pathlib.Path(self.o["root"]) / "research/ledger"), str(pathlib.Path(self.o["root"]) / "out"), port=0, desk_dir=str(self.d.root)); threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); c.request("GET", "/project/funding?" + urllib.parse.urlencode({"pid": self.pid, "plan": plan_id, "lang": lang}), headers={"Host": "127.0.0.1"})
            r = c.getresponse(); return r.status, r.read().decode()
        finally:
            s.shutdown()

    def test_plan_page_says_what_is_wrong_in_both_languages(self):
        for lang, words, reason in (("en", "this plan holds 26: not the cited value", "is not that value, so the source does not support it"),
                                    ("fr", "ce plan contient 26\u00a0: ce n’est pas la valeur citée", "n’est pas cette valeur\u00a0; la source ne l’étaye donc pas")):
            st_, b = self.page(self.bad["id"], lang); t = html.unescape(b); self.assertEqual(st_, 200)
            self.assertIn('data-amount-conflict="DUE"', b); self.assertIn(words, t); self.assertIn(reason, t); self.assertIn("DUE (amount)", t)
            self.assertNotIn("— DUE:amount", t)
            st2, g = self.page(self.good["id"], lang); self.assertNotIn("data-amount-conflict", g)


if __name__ == "__main__":
    unittest.main()
