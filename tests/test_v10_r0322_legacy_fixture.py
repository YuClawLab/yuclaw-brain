"""R03-22 W05: the portable FICTIONAL legacy template-1 workbook fixture (practice-init --legacy-workbook) drives the SAME production
copy path as the documented legacy workflow (served /workbook preview -> confirm -> one new copy -> recalculation; CLI xl-approve),
with an explicit fictional confirmation. Spark validates the fixture and the route; genuine Excel recalculation is Codex's on the Mac."""
import hashlib
import http.client
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import desk as K, practice as PR, xlupdate as X


class LegacyFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(self.tmp.name) / "legacy é"
        r = subprocess.run([sys.executable, "-m", "v9.delta", "practice-init", str(root), "--legacy-workbook"], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-400:]); self.o = json.loads(r.stdout); self.lw = self.o["legacy_workbook"]
        self.desk = pathlib.Path(self.o["desk"]); self.wb = self.desk / "workbooks/inbox" / self.lw["workbook"]

    def tearDown(self):
        self.tmp.cleanup()

    def serve(self):
        from v9.delta import web
        s = web.DeltaServer(self.o["workspace"], self.o["out"], port=0, desk_dir=self.o["desk"]); threading.Thread(target=s.serve_forever, daemon=True).start(); return s

    @staticmethod
    def req(s, method, path, form=None):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=300); h = {"Host": "127.0.0.1"}
        if form is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded"
        c.request(method, path, body=urllib.parse.urlencode(form) if form is not None else None, headers=h); r = c.getresponse(); return r.status, r.read().decode()

    def test_fixture_is_fictional_and_its_expectations_are_the_engines(self):
        self.assertEqual(self.lw["changed_inputs"], {"IN_PRIN_2027": {"old": "100", "new": "90"}})
        self.assertEqual((self.lw["expected_before"]["CLOSE_2027"], self.lw["expected_after_recalculation"]["CLOSE_2027"]), ("30", "40"))
        self.assertEqual(hashlib.sha256(self.wb.read_bytes()).hexdigest(), self.lw["sha256"])
        self.assertIn("FICTIONAL", self.lw["workbook"])

    def test_served_preview_confirm_copy_and_retry_in_both_languages(self):
        s = self.serve(); orig = self.wb.read_bytes()
        try:
            for lang, created, already in (("en", "Copy created", "already created"), ("fr", "Copie créée", "déjà créée")):
                st, page = self.req(s, "POST", f"/workbook/preview?lang={lang}", {"csrf": s.csrf, "company": "ZZNR", "tid": "ZZNR-T1", "wb": self.lw["workbook"]})
                self.assertEqual(st, 200, page[-500:]); self.assertIn("IN_PRIN_2027", page)
                op = re.search(r'name="op" value="([^"]+)"', page).group(1)
                st, page = self.req(s, "POST", f"/workbook/confirm?lang={lang}", {"csrf": s.csrf, "op": op})
                self.assertEqual(st, 200, page[-800:])
                self.assertTrue(created in page or already in page.lower() or "Copie créée" in page, page[-800:])
            apps = X.ApprovalStore(self.desk / "workbooks/approvals").applications(); self.assertEqual(len(apps), 1)         # the second language's confirmation is the same copy
            copies = sorted((self.desk / "workbooks/out").glob("*.xlsx")); self.assertEqual(len(copies), 1)
            self.assertEqual(self.wb.read_bytes(), orig)
            import openpyxl
            ref = X.name_targets(copies[0].read_bytes())["fields"]["IN_PRIN_2027"]; sh, cell = ref.split("!")
            self.assertEqual(ref, X.name_targets(orig)["fields"]["IN_PRIN_2027"])
            v_new = openpyxl.load_workbook(copies[0])[sh][cell.replace("$", "")].value; v_old = openpyxl.load_workbook(self.wb)[sh][cell.replace("$", "")].value
            self.assertEqual((str(v_old), str(v_new)), ("100", "90"))                                   # exactly the one changed input
        finally:
            s.shutdown()

    def test_cli_route_reports_recalculation_against_the_engine(self):
        base = [sys.executable, "-m", "v9.delta", "xl-approve", "--desk", str(self.desk), "--company", "ZZNR", "--thesis", "ZZNR-T1", "--workbook", self.lw["workbook"]]
        o = json.loads(subprocess.run(base, capture_output=True, text=True, timeout=120).stdout)
        w = json.loads(subprocess.run(base + ["--confirm", o["confirmation_code"]], capture_output=True, text=True, timeout=600).stdout)
        self.assertEqual(w["original_after"], "UNCHANGED")
        rs = w.get("recalc_state") or (w.get("recalc") or {}).get("status")
        self.assertTrue(rs, w)
        if str(rs).startswith("RECALCULATED"):                    # LibreOffice on Spark (a library, not Excel); Excel is observed on the Mac
            chk = w.get("check") or {}
            self.assertNotEqual(chk.get("status"), "MISMATCH", chk)


if __name__ == "__main__":
    unittest.main()
