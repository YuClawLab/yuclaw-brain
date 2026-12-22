"""R03-42 wc (A01.02, A02.05, A02.06): one cutoff rule on the bridge and conflict pages, and an honest duplicate intake.
R0342-WC-CHRONO-04: /project/bridge and /project/conflicts compared an availability TIMESTAMP with the project's DATE cutoff as text, so a document
published at 12:00Z on the cutoff day was flagged 'after the cutoff' (the cutoff covers its whole UTC day, as the revision rule, the dated-evidence
rule and the question's derived-input check already read it). R0342-WC-INTAKE-02: adding bytes already in the workspace returned the new address
and publication time as if recorded. Expected values: evidence_r0342_*/wc/EXPECTED/SOURCE_FLOW_EXPECTED.json. FICTIONAL practice data."""
import pathlib
import tempfile
import unittest

from v9.delta import bridges as B, conflicts as CF, desk as K, practice as PR, prep as PRP, rproject as P, srcindex as SI, tables as TB


class CutoffDay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(self.o["desk"])

    def tearDown(self):
        self.tmp.cleanup()

    def oid(self, name, label):
        sha = self.o["documents"][name]; doc = TB.extract(SI.open_verified(self.d.root, sha)["raw"])
        return next(P.oid(sha, t["index"], r["values"][0]["row"], r["values"][0]["col"]) for t in doc["tables"] for r in t["rows"] if r["label"] == label)

    def shelf(self, cut, oids):
        r = P.create(self.d, name="wc (fictional)", question="Operating cash flow?", cutoff=cut)
        for x in oids:
            r = P.shelf_add(self.d, r, x, overrides={"entity": "ZZNR"})
        return r

    def test_bridge_published_on_the_cutoff_day_is_not_after_it(self):
        nine, six = self.oid("zznr_q3.htm", "Cash flows from operating activities"), self.oid("zznr_q2.htm", "Cash flows from operating activities")
        for cut, late in (("2026-11-05", False), ("2026-11-04", True), ("2026-11-06", False)):
            with self.subTest(cut=cut):
                p = B.preview(self.d, self.shelf(cut, [nine, six]), [nine, six], "SUBTRACT_NESTED")
                self.assertEqual((p["result"]["result"]["value"], p["after_cutoff"]), ("45", late))

    def test_conflict_flags_only_the_later_version(self):
        nine, rev = self.oid("zznr_q3.htm", "Cash flows from operating activities"), self.oid("zznr_q3_rev.htm", "Cash flows from operating activities")
        items = CF.build(self.d, self.shelf("2026-11-05", [nine, rev]))["items"]
        self.assertEqual([it["after_cutoff"] for it in items], [[rev]])

    def test_dash_is_never_a_zero_operand(self):
        dash, six = self.oid("zznr_q3.htm", "Decommissioning payments"), self.oid("zznr_q2.htm", "Cash flows from operating activities")
        r = P.create(self.d, name="wc (fictional)", question="dash", cutoff="2026-11-30")
        for x in (dash, six):
            r = P.shelf_add(self.d, r, x, overrides={"entity": "ZZNR", "metric": "cash flows from operating activities"})
        res = B.preview(self.d, r, [dash, six], "SUBTRACT_NESTED")["result"]
        self.assertEqual((res["state"], res.get("reason")), ("REFUSED", "OPERAND_HAS_NO_VALUE"))


class DuplicateIntake(unittest.TestCase):
    def test_second_add_of_the_same_bytes_says_what_is_recorded(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); ws = t / "ws"; PRP.init(ws, label="wc (fictional)"); f = t / "same.html"; f.write_text("<html><body><p>FICTIONAL same bytes</p></body></html>")
            kw = dict(ticker="ZED", name="Zed (FICTIONAL)", title="FICTIONAL", form="FICTIONAL")
            a = PRP.add_document(ws, f, url="fictional:wc/a", published="2026-10-01", retrieved="2026-12-01T00:00:00Z", **kw)
            self.assertNotIn("duplicate", a)
            b = PRP.add_document(ws, f, url="fictional:wc/b", published="2026-10-02", retrieved="2026-12-02T00:00:00Z", **kw)
            self.assertEqual((b["sha256"], b["duplicate"], b["published_at"], b["url"]), (a["sha256"], True, "2026-10-01", "fictional:wc/a"))
            self.assertEqual(b["not_recorded"], {"url": "fictional:wc/b", "published_at": "2026-10-02"})
            pubs = SI.load(ws / "desk")["documents"][a["sha256"]]["publication"]; self.assertEqual([p["published_at"] for p in pubs], ["2026-10-01"])
            c = PRP.add_document(ws, f, url="fictional:wc/a", published="2026-10-01", retrieved="2026-12-03T00:00:00Z", **kw)
            self.assertEqual((c["duplicate"], c["not_recorded"]), (True, None))


if __name__ == "__main__":
    unittest.main()
