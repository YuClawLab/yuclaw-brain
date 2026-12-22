"""R03-42 lead: fixes for internal review set 2 (IR42-201..214). FICTIONAL data only. Author tests (Claude), not independent.
Each test fails on d27b25d2 (the IR42-201/202/204 regressions came from the set-1 fixes) and passes after."""
import copy
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from v9.delta import chronology as CH, content_review as CR, corrections as CO, etf as EF, fcontrol as FC, financing_view as FV, fplan as F, ppackage as PP, xlupdate as X  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402
from test_v10_r0342_wd_controlling import E, base, d, ob, pool, rc  # noqa: E402
from test_v10_r0342_wf_returns import ro  # noqa: E402
from test_v10_r0342_wh_text_length import item, pair  # noqa: E402


def cls(p):
    r = F.run(copy.deepcopy(p)); c = FC.controlling(r, p); return c["classification"], [x["code"] for x in c["controls"]]


class UndatedCash(unittest.TestCase):                                              # IR42-201 / 202 / 203
    def test_undated_release_transfer_leaves_the_answer_to_timing(self):
        op = {"as_of": d(1), "pools": [pool("ops", "4"), pool("esc", "100", ["capex"])]}
        t = {"id": "TU", "kind": "TRANSFER", "date": None, "amount": "50", "from_pool": "esc", "from_uses": ["capex"], "to_pool": "ops", "entity": E,
             "restriction_rule": {"kind": "CHANGE", "basis": "SOURCE", "ref": "FICTIONAL agreement s.4", "new_uses": ["debt"]}, "label": "release 50", "origin": "ASSUMPTION"}
        c, codes = cls(base(opening=op, obligations=[ob("P10", 6, "10")], actions=[t]))
        self.assertEqual(c, "UNKNOWN_INPUT"); self.assertIn("TIMING_DECIDES", codes); self.assertNotIn("ITEM_NOT_RUN", codes)
        self.assertEqual(cls(base(opening=op, obligations=[ob("P10", 6, "10")], actions=[dict(t, date=d(4))]))[0], "COVERED")

    def test_receipt_in_its_own_larger_unit_is_read_as_the_engine_reads_it(self):
        op = {"as_of": d(1), "pools": [pool("ops", "4000")]}
        c, codes = cls(base(money_unit="USD thousands", opening=op, obligations=[ob("P10", 6, "10000")], receipts=[rc("RM", 4, "8", timing="UNKNOWN", unit="USD millions")]))
        self.assertEqual(c, "UNKNOWN_INPUT"); self.assertIn("TIMING_DECIDES", codes)

    def test_net_of_withheld_fee_is_still_left_to_timing(self):                       # IR42-401..408: no cannot-cure claim
        op = {"as_of": d(1), "pools": [pool("ops", "4")]}
        eq = {"id": "EQ", "kind": "EQUITY", "gross": "20", "fee": {"amount": "18"}, "price": "1", "date": None, "timing": "UNKNOWN", "pool": "ops", "entity": E, "permitted_uses": "ANY", "label": "Issue", "origin": "ASSUMPTION"}
        c, codes = cls(base(opening=op, obligations=[ob("P10", 6, "10")], actions=[eq]))
        self.assertEqual(c, "UNKNOWN_INPUT"); self.assertIn("TIMING_DECIDES", codes)

    def test_other_entity_receipt_is_left_to_timing_and_the_words_exist(self):
        op = {"as_of": d(1), "pools": [pool("ops", "4")]}
        p = base(opening=op, obligations=[ob("P10", 6, "10")], receipts=[rc("RO", 4, "20", entity="Other sub (FICTIONAL)", timing="UNKNOWN")])
        r = F.run(copy.deepcopy(p)); c = FC.controlling(r, p)
        self.assertEqual(c["classification"], "UNKNOWN_INPUT")
        from v9.delta import funding_view as FUV
        for lang, w_ in (("en", "may depend on when RO happens"), ("fr", "peut dépendre de la date de RO")):
            h = FUV.result_html(lang, r, p); self.assertIn(w_, h); self.assertIn("RO", h)


class CutoffAsGiven(unittest.TestCase):                                            # IR42-204 / 214
    def test_replacement_dated_on_the_cutoff_day_is_before_it(self):
        old = {"as_of": "2026-10-29", "facts": {"rev": {"value": "10", "available_at": "2026-10-30", "url": "fictional:late"}}}
        new = {"as_of": "2026-10-29", "facts": {"rev": {"value": "10", "available_at": "2026-10-29", "url": "fictional:on-time"}}}
        self.assertEqual(CH.case_cutoff_audit(new)["status"], "CLEAN")
        self.assertEqual([r["replacement_state"] for r in CO.citation_rows(old, new, {})], ["REPLACEMENT_BEFORE_CUTOFF"])

    def test_overlap_is_labelled_not_after(self):
        a = CH.case_cutoff_audit({"information_cutoff": "2026-10-29T12:00:00Z", "x": {"available_at": "2026-10-29"}, "y": {"available_at": "2026-10-30"}})
        self.assertEqual(a["status"], "CITES_AFTER_CUTOFF")
        c = {"information_cutoff": "2026-10-29T12:00:00Z", "x": {"available_at": "2026-10-29"}, "y": {"available_at": "2026-10-30"}}
        self.assertEqual(CH.violation_relations(c), {"x": "NOT_ESTABLISHED_BEFORE", "y": "AFTER_CUTOFF"})
        self.assertEqual(set(a), {"cutoff", "status", "violations"})                  # stored inside comparison digests: shape unchanged
        self.assertIn("IR42-02", CH.AUDIT_RULE)


class EtfLaterRule(unittest.TestCase):                                             # IR42-205
    def test_received_overall_is_not_reproduced_and_page_names_rule_and_stored(self):
        a, b = ro(), ro("ZZA", "10.25", fund={"share_class": "Advisor units"})
        old = EF.compare_returns(a, b, class_conflict_rule=False)
        body = {"schema": PP.ETF_RETURN_CMP_SEMANTICS, "project": "P1", "a": a, "b": b, "result": old}
        v = PP.verify_drafts16({"records": [{"kind": "NOTE", "id": "NOTE-1", "revision": 1, "body": body}]}, [])
        self.assertEqual(v["state"], "RECOMPUTED_UNDER_LATER_RULE"); self.assertEqual(v["rows"][0]["stored_result"], old["state"])
        for lang in ("en", "fr"):
            h = FV.received_etf_html(lang, v, v["rows"])
            self.assertIn('data-d16-later-rule="SAME_LISTING_CLASS_CONFLICT"', h); self.assertIn(f'data-d16-stored="{old["state"]}"', h)
            self.assertNotIn(">RECOMPUTED_UNDER_LATER_RULE<", h)


class Small(unittest.TestCase):
    def test_sourced_action_amount_disagreement_is_reported(self):                  # IR42-206
        child = {"obligations": [{"id": "P1", "amount": "10"}], "receipts": [], "opening": {"pools": []}, "actions": [{"id": "D1", "kind": "DRAW", "gross": "40"}]}
        part = [{"key": "k2", "kind": "FUNDING_PLAN", "disposition": "CHILD_CREATED", "child": "FP-1@2", "changes": [{"item": "D1:gross", "field": "gross", "new": "55"}]},
                {"key": "k3", "kind": "FUNDING_PLAN", "disposition": "CHILD_CREATED", "child": "FP-1@2", "changes": [{"item": "D1:gross", "field": "gross", "new": "40"}]}]
        self.assertEqual([x["key"] for x in PP._revision_disagreements(part, {("FP-1", 2): child}, None)], ["k2"])

    def test_french_received_runs_reasons(self):                                    # IR42-207
        rows = [{"record": "NOTE-9@1", "kind": "PLAN_BRIEF", "state": "NOT_REPRODUCIBLE_PLAN_MISMATCH", "plan": "FP-1@2", "plan_version": "HISTORICAL", "why": "the carried plan version does not match the version this brief was saved on"},
                {"record": "NOTE-8@1", "kind": "PLAN_BRIEF", "state": "NOT_REPRODUCIBLE_PLAN_MISSING", "plan": "FP-1@1", "missing": "FP-1@1", "why": "the exporter could not carry it (NOT_IN_PRODUCER_STORE)"}]
        h = FV.received_runs_html("fr", rows)
        self.assertNotIn("does not match", h); self.assertIn("ne correspond pas", h); self.assertIn("pas dans l’espace", h); self.assertIn("PLAN_BRIEF\u00a0:", h)

    def test_too_long_is_not_missing(self):                                         # IR42-208
        for it in (dict(item(), scope=pair("s" * 20_001, "s")), dict(item(), assumptions=[pair("a", "é" * 20_001)]), dict(item(), title=pair("t" * 20_001, "t"))):
            with self.assertRaises(DeltaRefusal) as cm:
                CR.check_item(it)
            self.assertEqual(cm.exception.code, "CONTENT_FIELD_TOO_LONG")
        with self.assertRaises(DeltaRefusal) as cm:                                  # IR42-309: which entry
            CR.check_item(dict(item(), assumptions=[pair("a", "a"), pair("a", "é" * 20_001)]))
        self.assertIn("assumptions[1].fr", str(cm.exception))
        from v9.delta import contracts as C_
        self.assertIn("CONTENT_FIELD_TOO_LONG", C_.REFUSALS_FR); self.assertIn("CONTENT_FIELD_TOO_LONG", C_.ACTIONS)

    def test_intersection_space_and_string_spaces_are_not_layout(self):            # IR42-210
        ft = X._formula_text
        self.assertEqual(ft("= CLOSE_P1 - THRESHOLD"), ft("=CLOSE_P1-THRESHOLD"))
        self.assertNotEqual(ft("=CLOSE_P1-THRESH OLD"), ft("=CLOSE_P1-THRESHOLD"))
        self.assertNotEqual(ft('=IF(A1>0,"a b","c")'), ft('=IF(A1>0,"ab","c")'))
        self.assertEqual(ft('=IF( A1 > 0 , "a b" ,"c")'), ft('=IF(A1>0,"a b","c")'))

    def test_binding_view_french_colons(self):                                      # IR42-212
        from v9.delta import binding_view as BV                                    # the module actually imported (installed copy in the wheel tests)
        s = pathlib.Path(BV.__file__).read_text()
        self.assertNotIn('" :" if fr', s)


class NoDeskFormExpired(unittest.TestCase):                                        # IR42-209
    def test_links_on_a_server_without_desk_answer(self):
        from v9.delta import practice as PR
        from v9.delta.web import DeltaServer
        with tempfile.TemporaryDirectory() as tmp:
            o = PR.init(pathlib.Path(tmp) / "p"); s = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=None)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            try:
                def req(path, data=None):
                    try:
                        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}{path}", data=data), timeout=60) as x:
                            return x.status, x.read().decode()
                    except urllib.error.HTTPError as e:
                        return e.code, e.read().decode()
                st, h = req("/review/decide?lang=fr", b"csrf=bad")
                self.assertEqual(st, 403); self.assertIn('data-refusal="FORM_EXPIRED"', h)
                links = [l for l in re.findall(r'href="([^"]+)"', h) if l.startswith("/")]
                self.assertTrue(links)
                for l in links:
                    self.assertEqual(req(l.replace("&amp;", "&"))[0], 200, l)
            finally:
                s.shutdown(); s.server_close()


if __name__ == "__main__":
    unittest.main()
