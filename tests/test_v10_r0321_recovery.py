"""R03-21 W03: the local start command, its diagnostics, the 'installed' identity and package recovery refusals.
Fictional practice workspaces only (practice-init), in temp folders with spaces and non-ASCII characters."""
import hashlib
import io
import json
import os
import pathlib
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import zipfile

import v9 as _v9

ROOT = pathlib.Path(_v9.__file__).resolve().parents[1]               # wherever the code under test is imported from (source tree or installed wheel)
ENV = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT)] + [x for x in os.environ.get("PYTHONPATH", "").split(os.pathsep) if x]))


def cli(*args, timeout=120):
    return subprocess.run([sys.executable, "-m", "v9.delta", *args], capture_output=True, text=True, timeout=timeout, env=ENV)


def tree(p):
    h = hashlib.sha256()
    for f in sorted(x for x in pathlib.Path(p).rglob("*") if x.is_file()):
        h.update(str(f.relative_to(p)).encode() + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


class Start(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.ws = pathlib.Path(cls.tmp.name) / "Dossier é avec espaces"
        r = cli("practice-init", str(cls.ws), "--question-journey"); assert r.returncode == 0, r.stderr
        cls.qj = json.loads(r.stdout)["question_journey"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def launch(self, *extra):
        p = subprocess.Popen([sys.executable, "-m", "v9.delta", "start", str(self.ws), *extra], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV)
        line = p.stdout.readline(); return p, line

    def test_start_serves_an_existing_unicode_workspace_on_a_free_loopback_port_and_changes_nothing(self):
        before = tree(self.ws); p, line = self.launch()
        try:
            self.assertIn("delta workbench on http://127.0.0.1:", line); port = int(line.split("127.0.0.1:")[1].split("/")[0])
            for lang in ("en", "fr"):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{self.qj['start'].replace('lang=en', 'lang=' + lang)}", timeout=60) as r:
                    self.assertEqual(r.status, 200)
        finally:
            p.send_signal(signal.SIGINT); p.wait(timeout=20)
        self.assertEqual(tree(self.ws), before)                                   # starting and reading never seeds or rewrites the desk

    def test_a_taken_port_is_named_and_nothing_is_stopped(self):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(); port = s.getsockname()[1]
        try:
            r = cli("serve", "--workspace", str(self.ws / "research/ledger"), "--desk", str(self.ws / "desk"), "--out", str(self.ws / "out"), "--port", str(port), timeout=30)
            self.assertEqual(r.returncode, 1); j = json.loads(r.stderr); self.assertEqual(j["refusal"], "PORT_IN_USE"); self.assertIn("--port 0", j["detail"])
            s2 = socket.create_connection(("127.0.0.1", port), timeout=5); s2.close()             # the other listener is untouched
        finally:
            s.close()

    def test_all_interface_host_is_a_typed_refusal(self):
        for cmd in (["serve", "--workspace", str(self.ws / "research/ledger"), "--desk", str(self.ws / "desk"), "--out", str(self.ws / "out")], ["start", str(self.ws)]):
            r = cli(*cmd, "--host", "0.0.0.0", "--port", "0", timeout=30)
            self.assertEqual(r.returncode, 1, r.stderr[-300:]); self.assertEqual(json.loads(r.stderr)["refusal"], "LOOPBACK_ONLY"); self.assertNotIn("Traceback", r.stderr)

    def test_missing_workspace_or_desk_is_refused_and_nothing_is_created(self):
        missing = pathlib.Path(self.tmp.name) / "pas là"
        r = cli("start", str(missing), timeout=30); self.assertEqual(json.loads(r.stderr)["refusal"], "WORKSPACE_MISSING"); self.assertFalse(missing.exists())
        r = cli("serve", "--workspace", str(self.ws / "research/ledger"), "--desk", str(missing / "desk"), "--out", str(self.ws / "out"), "--port", "0", timeout=30)
        self.assertEqual(json.loads(r.stderr)["refusal"], "DESK_MISSING"); self.assertFalse(missing.exists())

    def test_installed_reports_where_the_code_is_imported_from(self):
        r = cli("installed"); j = json.loads(r.stdout)
        self.assertTrue(j["v9_delta_imported_from"].endswith(os.path.join("v9", "delta", "__init__.py"))); self.assertIn("platform", j)
        if j["yuclaw"] is None:                                                   # a source checkout, not an installed wheel: said so, exit 1
            self.assertEqual((r.returncode, j["imports_from_installed_wheel"]), (1, False))


class PackageRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta import desk as K, ppackage as PP, practice as PR, rproject as P
        cls.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(cls.tmp.name) / "w", f15_whole_units=True); d = K.Desk(o["desk"])
        f = PR.seed_f15(d, o["root"], with_question=True, whole_units=True)
        from v9.delta import citectx as CX, fplan as F, funding_view as FV
        cc = {k: CX.save(d, CX.draft(CX.propose(d, f["Q"]["question"]["tid"], 1, f["Q"]["facts"][k]), {"currency": "USD"}, use_source_mapping=False), project=f["project"]) for k in ("due", "fee")}
        q = {"pid": [f["project"]], "fp_label": ["P"], "fp_unit": ["USD"], "fp_entity": ["ZZ Fixture Co"], "fp_asof": ["2027-01-01"], "fp_horizon": ["2027-02-28"], "fp_next_none": ["1"], "fp_pl_1_key": ["ops"], "fp_pl_1_amount": ["40"], "fp_pl_1_uses": ["ANY"]}
        for n_, (oid, amt, k) in enumerate((("DUE", "30", "due"), ("FEE", "4", "fee")), 1):
            q |= {f"fp_ob_{n_}_id": [oid], f"fp_ob_{n_}_date": ["2027-01-03"], f"fp_ob_{n_}_amount": [amt], f"fp_ob_{n_}_use": ["debt"], f"fp_ob_{n_}_ctx": [f'{cc[k]["id"]}@1'], f"fp_ob_{n_}_ctxsrc": ["1"]}
        plan = FV.bind_contexts(d, FV.plan_from_form(q, "en")); F.save(d, plan, F.preview(plan)["token"], project=f["project"])
        cls.pkg = PP.export3(d, P.get(d, f["project"]))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rezip(self, drop=None, manifest=None):
        src = zipfile.ZipFile(io.BytesIO(self.pkg)); bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
            for i in src.infolist():
                if i.filename == drop:
                    continue
                b = src.read(i.filename)
                if manifest and i.filename == "MANIFEST.json":
                    b = json.dumps(manifest(json.loads(b))).encode()
                z.writestr(i, b)
        return bio.getvalue()

    def test_every_declared_component_absent_is_a_typed_refusal(self):
        from v9.delta import ppackage as PP
        from v9.delta.contracts import DeltaRefusal
        names = [n for n in zipfile.ZipFile(io.BytesIO(self.pkg)).namelist() if n != "MANIFEST.json"]
        self.assertIn("plans.json", names)
        for n in names:                                                   # verify3 reports a refusal (integrity REFUSED + code); it never crashes
            r = PP.verify3(self.rezip(drop=n))
            self.assertEqual((r["integrity"]["state"], r["integrity"]["code"]), ("REFUSED", "PACKAGE_COMPONENT_MISSING"), n)
            self.assertEqual(r["plans"]["state"], "NOT_RUN")

    def test_an_unknown_required_semantic_is_refused_not_dropped(self):
        from v9.delta import ppackage as PP
        from v9.delta.contracts import DeltaRefusal
        bad = self.rezip(manifest=lambda m: m | {"required_semantics": list(m.get("required_semantics") or []) + ["yuclaw.not-yet-defined/1"]})
        r = PP.verify3(bad)
        self.assertEqual((r["integrity"]["state"], r["integrity"]["code"]), ("REFUSED", "PACKAGE_SCHEMA_UNSUPPORTED")); self.assertIn("nothing was imported", r["integrity"]["reason"])
        self.assertEqual(r["plans"]["state"], "NOT_RUN")

    def test_cli_reports_a_missing_component_as_a_refusal(self):
        p = pathlib.Path(self.tmp.name) / "sans plans.zip"; p.write_bytes(self.rezip(drop="plans.json"))
        r = cli("project-verify3", str(p)); self.assertNotIn("Traceback", r.stderr); self.assertNotEqual(r.returncode, 0)
        self.assertIn("PACKAGE_COMPONENT_MISSING", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
