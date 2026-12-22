"""R03-42 lead: fixes for internal review set 3 (IR42-301..312). FICTIONAL data only. Author tests (Claude), not independent.
Each test fails on bbba22a4 and passes after."""
import copy
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from v9.delta import content_review as CR, fcontrol as FC, fplan as F, ppackage as PP, rollback as RB, research as R, xlupdate as X  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402
from test_v10_r0342_wd_controlling import E, FAC, INS, base, d, draw, ob, pool, rc  # noqa: E402
from test_v10_r0342_wl_rollback_r0341c import Workspace, ro  # noqa: E402

REL = {"kind": "CHANGE", "basis": "SOURCE", "ref": "FICTIONAL agreement s.4", "new_uses": ["debt"]}


def tr(i, date, amount):
    return {"id": i, "kind": "TRANSFER", "date": date, "amount": amount, "from_pool": "esc", "from_uses": ["capex"], "to_pool": "ops", "entity": E,
            "restriction_rule": REL, "label": f"release {amount}", "origin": "ASSUMPTION"}


def cls(p):
    p0 = copy.deepcopy(p); r = F.run(copy.deepcopy(p)); c = FC.controlling(r, p)
    assert p == p0, "caller plan mutated"
    return c["classification"], [x["code"] for x in c["controls"]], c


class TimingNotBestAtOpening(unittest.TestCase):                                 # IR42-301 / 302 / 305 / 310
    def test_transfer_whose_source_is_funded_later(self):
        op = {"as_of": d(1), "pools": [pool("ops", "4"), pool("esc", "0", ["capex"])]}
        k, codes, _ = cls(base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RE", 3, "50", ["capex"], pool="esc")], actions=[tr("TU", None, "50")]))
        self.assertEqual(k, "UNKNOWN_INPUT"); self.assertIn("TIMING_DECIDES", codes)

    def test_two_undated_items_both_needed(self):
        op = {"as_of": d(1), "pools": [pool("ops", "4"), pool("esc", "0", ["capex"])]}
        k, codes, _ = cls(base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RU", 3, "50", ["capex"], pool="esc", date=None, timing="UNKNOWN")], actions=[tr("TU", None, "50")]))
        self.assertEqual(k, "UNKNOWN_INPUT")

    def test_dated_sweep_and_dated_redemption_consume_early_cash(self):
        op = {"as_of": d(1), "pools": [pool("ops", "4"), pool("esc", "0", ["capex"])]}
        tout = {"id": "TO", "kind": "TRANSFER", "date": d(2), "amount": "50", "from_pool": "ops", "from_uses": "ANY", "to_pool": "esc", "entity": E,
                "restriction_rule": {"kind": "CHANGE", "basis": "SOURCE", "ref": "FICTIONAL agreement s.9", "new_uses": ["capex"]}, "label": "sweep 50", "origin": "ASSUMPTION"}
        self.assertEqual(cls(base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RU", 3, "50", date=None, timing="UNKNOWN")], actions=[tout]))[0], "UNKNOWN_INPUT")
        op2 = {"as_of": d(1), "pools": [pool("ops", "4")]}
        rd = {"id": "RD30", "kind": "REDEEM", "instrument": "CV", "principal": "30", "date": d(3), "use": "debt", "entity": E, "label": "Redeem 30", "origin": "ASSUMPTION"}
        self.assertEqual(cls(base(opening=op2, instruments=[INS], actions=[rd], obligations=[ob("P10", 6, "10")], receipts=[rc("RU", 4, "30", date=None, timing="UNKNOWN")]))[0], "UNKNOWN_INPUT")

    def test_undated_expected_close_item_is_left_to_timing(self):                    # IR42-401..408: no cannot-cure claim
        op = {"as_of": d(1), "pools": [pool("ops", "5")]}
        k, codes, c = cls(base(opening=op, facilities=[FAC], actions=[draw("D20", 9, "20", timing="EXPECTED_ON_OR_ABOUT", date=None)], obligations=[ob("P15", 10, "15")]))
        self.assertEqual(k, "UNKNOWN_INPUT"); self.assertIn("TIMING_DECIDES", codes)

    def test_words_name_every_item(self):                                         # IR42-310
        from v9.delta import funding_view as FUV
        op = {"as_of": d(1), "pools": [pool("ops", "4")]}
        p = base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RA", 4, "0.01", timing="UNKNOWN"), rc("RB", 4, "0.01", timing="UNKNOWN")])
        r = F.run(copy.deepcopy(p))
        en, fr = FUV.result_html("en", r, p), FUV.result_html("fr", r, p)
        self.assertIn("may depend on when RA, RB happens", en); self.assertIn("peut dépendre de la date de RA, RB", fr)


class RollbackNoReaderAndMalformed(unittest.TestCase):                            # IR42-303 / 304
    def test_no_reader_targets_list_the_notes_as_silently_ignored(self):
        with tempfile.TemporaryDirectory() as t:
            w = Workspace(t); i_de = w.de(["2026-10-25", "2026-10-26"]); i_etf = w.etf(ro(), ro("ZZB", "10.25", "B"))
            r21 = {x["id"]: (x["outcome"], x["why"]) for x in RB.check(w.ws, "R03-21F")["records"]}
            r35 = {x["id"]: (x["outcome"], x["why"]) for x in RB.check(w.ws, "R03-35C")["records"]}
            self.assertEqual(r21[i_de], ("SILENTLY_IGNORED", "DATED_EVIDENCE_NO_READER")); self.assertEqual(r21[i_etf], ("SILENTLY_IGNORED", "ETF_RETURNS_NO_READER"))
            self.assertEqual(r35[i_de], ("SILENTLY_IGNORED", "DATED_EVIDENCE_NO_READER"))
            for lang in ("en", "fr"):
                self.assertNotIn("DATED_EVIDENCE_NO_READER", RB.text(RB.check(w.ws, "R03-21F"), lang))

    def test_malformed_records_are_listed_not_a_crash(self):
        bad = ({"schema": "yuclaw.dated-evidence/1", "statements": ["x", "y"]}, {"schema": "yuclaw.etf-return-comparison/1", "a": "x", "b": "y"})
        for body in bad:
            with tempfile.TemporaryDirectory() as t:
                w = Workspace(t); R.ResearchStore(w.d.root).save("NOTE", dict(body, project=w.pid), name="bad (FICTIONAL)")
                res = RB.check(w.ws, "R03-41C")
                # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01, post-freeze test update): this workspace's research was saved as research-record/2, which every
                # established target refuses as a whole (one RESEARCH row, REFUSED); the assertion about this test's own records is unchanged.
                self.assertEqual(res["verdict"], "UNSAFE"); self.assertEqual([x["why"] for x in res["records"]], ["RECORD_NOT_READABLE", "RESEARCH_FORMAT_NOT_READ"])
                for lang in ("en", "fr"):
                    RB.text(res, lang)


class Packages(unittest.TestCase):
    def test_rows_that_cannot_be_recomputed_are_not_reproduced_overall(self):          # IR42-306
        from v9.delta import financing_view as FV
        rec = {"kind": "SENSITIVITY", "id": "SN-1", "revision": 1, "body": {"plan": {"id": "FP-9", "revision": 1}, "tested": [], "total": 0}}
        v = PP.verify_drafts16({"records": [rec]}, [])
        self.assertTrue(v["rows"][0]["state"].startswith("NOT_REPRODUCIBLE")); self.assertEqual(v["state"], "NOT_ALL_REPRODUCIBLE")
        self.assertNotEqual(FV._vs("NOT_REPRODUCIBLE_HOLDINGS_MISSING", "fr"), "NOT_REPRODUCIBLE_HOLDINGS_MISSING")
        self.assertNotEqual(FV._vs("NOT_ALL_REPRODUCIBLE", "en"), "NOT_ALL_REPRODUCIBLE")

    def test_action_amount_by_plain_id_and_missing_item(self):                          # IR42-307
        child = {"obligations": [{"id": "P1", "amount": "10"}], "receipts": [], "opening": {"pools": []}, "actions": [{"id": "D1", "kind": "DRAW", "gross": "40"}]}
        part = [{"key": "k1", "kind": "FUNDING_PLAN", "disposition": "CHILD_CREATED", "child": "FP-1@2", "changes": [{"item": "D1", "field": "gross", "new": "55"}]},
                {"key": "k2", "kind": "FUNDING_PLAN", "disposition": "CHILD_CREATED", "child": "FP-1@2", "changes": [{"item": "P9", "field": "amount", "new": "5"}]},
                {"key": "k3", "kind": "FUNDING_PLAN", "disposition": "CHILD_CREATED", "child": "FP-1@2", "changes": [{"item": "D1", "field": "gross", "new": "40"}, {"item": "P1", "field": "amount", "new": "10"}]}]
        dis = PP._revision_disagreements(part, {("FP-1", 2): child}, None)
        self.assertEqual([(x["key"], x["carried"]) for x in dis], [("k1", "40"), ("k2", None)])


class Small(unittest.TestCase):
    def test_field_length_refusal_names_the_entry(self):                                # IR42-309
        from test_v10_r0342_wh_text_length import item, pair
        with self.assertRaises(DeltaRefusal) as cm:
            CR.check_item(dict(item(), assumptions=[pair("a", "a"), pair("a", "é" * 20_001)]))
        self.assertEqual(cm.exception.code, "CONTENT_FIELD_TOO_LONG"); self.assertIn("assumptions[1].fr", str(cm.exception))

    def test_formula_quoted_sheet_names_and_one_equals(self):                           # IR42-311
        ft = X._formula_text
        self.assertNotEqual(ft("==A1"), ft("=A1")); self.assertNotEqual(ft("='My  Sheet'!A1"), ft("='My Sheet'!A1"))
        self.assertNotEqual(ft("=MIN (A1,B1)"), ft("=MIN(A1,B1)")); self.assertEqual(ft("= MIN( A1 , B1 )"), ft("=MIN(A1,B1)"))

    def test_no_desk_server_ignores_a_desk_referer(self):                               # IR42-308
        from v9.delta import practice as PRC
        from v9.delta.web import DeltaServer
        with tempfile.TemporaryDirectory() as tmp:
            o = PRC.init(pathlib.Path(tmp) / "p"); s = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=None)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            try:
                P = s.server_address[1]
                q = urllib.request.Request(f"http://127.0.0.1:{P}/review/decide?lang=en", data=b"csrf=bad", headers={"Referer": f"http://127.0.0.1:{P}/desk?lang=en"})
                try:
                    urllib.request.urlopen(q, timeout=60)
                except urllib.error.HTTPError as e:
                    h = e.read().decode()
                self.assertIn('data-refusal="FORM_EXPIRED"', h); self.assertNotIn('href="/desk', h)
            finally:
                s.shutdown(); s.server_close()


if __name__ == "__main__":
    unittest.main()
