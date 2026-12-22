"""R03-19 W02 (A06.03): bounded one-variable receipt inverse — five closed outcomes, the order's literal cases, domain/cap
boundaries, negative semantics, and the served EN/FR form with an explicit save through the existing draft flow."""
import html
import http.client
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.parse

from v9.delta import finverse as I, fplan as F, research as R, rproject as P

E0 = F.E0


def plan(opening="15", due="20", rec="0", rday=3, *, receipt=None, **kw):
    r_ = {"id": "R1", "date": F._d(rday), "amount": rec, "pool": "ops", "entity": E0, "permitted_uses": F.ANY, "label": "Receipt", "origin": "ASSUMPTION", "timing": "CONFIRMED"} | (receipt or {})
    p = F._base("inverse", semantics=F.SEMANTICS, opening={"as_of": F._d(1), "pools": [F._pool(opening)]}, obligations=[F._ob("P20", 4, due)], receipts=[r_])
    p.update(kw)
    return p


class Counting:
    def __init__(self):
        self.n = 0

    def __call__(self, p):
        self.n += 1
        return F.run(p)


class LiteralCases(unittest.TestCase):
    def test_threshold_found_at_5_with_4_failing(self):
        r = I.inverse(plan(), "R1", 0, 10, 11)
        self.assertEqual((r["outcome"], r["threshold"], r["reason"]), ("THRESHOLD_FOUND", "5", None))
        st = {x["value"]: x["status"] for x in r["tested"]}
        self.assertEqual(st, {"0": "DOES_NOT_MEET", "1": "DOES_NOT_MEET", "2": "DOES_NOT_MEET", "3": "DOES_NOT_MEET", "4": "DOES_NOT_MEET", "5": "MEETS"})
        self.assertTrue(r["tested"][0]["reused_baseline"]); self.assertEqual(r["untested"], [6, 10])
        self.assertEqual(r["tested"][4]["first_unmet"], {"id": "P20", "date": F._d(4), "due": "20", "paid": "19", "unpaid": "1"})
        self.assertEqual(r["forward_result"]["obligation_states"], {"P20": "PAID"})

    def test_already_satisfied_runs_no_search(self):
        c = Counting(); r = I.inverse(plan(opening="20"), "R1", 0, 10, 11, run=c)
        self.assertEqual((r["outcome"], r["tested"], r["searched"], c.n), ("ALREADY_SATISFIED", [], False, 1))
        self.assertEqual(r["baseline_amount"], "0"); self.assertNotIn("threshold", r)

    def test_no_solution_only_after_every_value_is_evaluated(self):
        r = I.inverse(plan(), "R1", 0, 4, 5)
        self.assertEqual(r["outcome"], "NO_SOLUTION"); self.assertEqual([x["value"] for x in r["tested"]], ["0", "1", "2", "3", "4"])
        self.assertTrue(all(x["status"] == "DOES_NOT_MEET" for x in r["tested"]))

    def test_incomplete_at_cap_is_never_no_solution_and_cap6_finds_5(self):
        c = Counting(); r = I.inverse(plan(), "R1", 0, 10, 5, run=c)
        self.assertEqual((r["outcome"], r["reason"], r["untested"]), ("INCOMPLETE_AT_CAP", "CAP_REACHED", [5, 10]))
        self.assertEqual([x["value"] for x in r["tested"]], ["0", "1", "2", "3", "4"]); self.assertLessEqual(c.n, 5 + 1)
        self.assertEqual(c.n, r["forward_runs"]); self.assertEqual(c.n, 5)                  # baseline 0 is in the domain: reused, counted once
        r6 = I.inverse(plan(), "R1", 0, 10, 6)
        self.assertEqual((r6["outcome"], r6["threshold"]), ("THRESHOLD_FOUND", "5"))

    def test_invalid_requests(self):
        for args, frag in (((5, 4, 1), "exceeds"), (("1.5", 4, 1), "whole number"), ((0, 10, 0), "cap"), ((0, 10, -1), "whole number"), ((0, 1001, 5), "1002 values"),
                           ((0, 10, 1002), "cap"), ((True, 10, 5), "whole number"), (("٣", 10, 5), "ASCII"), ((-1, 10, 5), "whole number")):
            r = I.inverse(plan(), "R1", *args)
            self.assertEqual((r["outcome"], r["reason"]), ("INVALID_CANDIDATE", "INVALID_REQUEST"), args); self.assertIn(frag, r["detail"], args)
            self.assertNotIn("threshold", r)


class Boundaries(unittest.TestCase):
    def test_minimum_at_domain_boundary_claims_nothing_below(self):
        r = I.inverse(plan(), "R1", 5, 10, 3)
        self.assertEqual((r["outcome"], r["threshold"], r["reason"]), ("THRESHOLD_FOUND", "5", "MINIMUM_AT_DOMAIN_BOUNDARY")); self.assertIn("nothing is claimed below 5", r["statement"])

    def test_single_value_domains_and_largest_allowed(self):
        self.assertEqual(I.inverse(plan(), "R1", 4, 4, 1)["outcome"], "NO_SOLUTION")
        self.assertEqual(I.inverse(plan(), "R1", 5, 5, 1)["outcome"], "THRESHOLD_FOUND")
        c = Counting(); r = I.inverse(plan(due="1015"), "R1", 0, 1000, 1001, run=c)               # 1,001 values, cap 1,001: x = 1000
        self.assertEqual((r["outcome"], r["threshold"], r["untested"]), ("THRESHOLD_FOUND", "1000", None)); self.assertLessEqual(c.n, 1001 + 1)
        r2 = I.inverse(plan(due="1016"), "R1", 0, 1000, 1001)
        self.assertEqual(r2["outcome"], "NO_SOLUTION")

    def test_baseline_outside_domain_is_not_counted_as_visited(self):
        c = Counting(); r = I.inverse(plan(rec="2"), "R1", 3, 10, 2, run=c)
        self.assertEqual(r["outcome"], "INCOMPLETE_AT_CAP"); self.assertEqual([x["value"] for x in r["tested"]], ["3", "4"]); self.assertEqual(c.n, 3)

    def test_baseline_in_domain_is_reused_and_counted(self):
        c = Counting(); r = I.inverse(plan(rec="2"), "R1", 0, 10, 3, run=c)
        self.assertEqual([(x["value"], x["reused_baseline"]) for x in r["tested"]], [("0", False), ("1", False), ("2", True)]); self.assertEqual(c.n, 3)

    def test_late_receipt_cannot_repair_a_missed_payment(self):
        r = I.inverse(plan(rday=5), "R1", 0, 10, 11)
        self.assertEqual(r["outcome"], "NO_SOLUTION")
        self.assertEqual(r["tested"][-1]["end_cash"], "10"); self.assertEqual(r["tested"][-1]["first_unmet"]["id"], "P20")   # cash at the end is positive; the payment was still short when due


class Negative(unittest.TestCase):
    def _reason(self, p, rid="R1", **kw):
        r = I.inverse(p, rid, 0, 10, 11, **kw)
        self.assertEqual(r["outcome"], "INVALID_CANDIDATE"); self.assertNotIn("threshold", r)
        return r["reason"]

    def test_receipt_semantics(self):
        self.assertEqual(self._reason(plan(receipt={"currency": "CAD"})), "CURRENCY_MISMATCH")
        self.assertEqual(self._reason(plan(receipt={"permitted_uses": ["equipment"]})), "UNSUPPORTED_RESTRICTION")
        self.assertEqual(self._reason(plan(receipt={"permitted_uses": "UNKNOWN"})), "RECEIPT_USES_UNKNOWN")
        self.assertEqual(self._reason(plan(receipt={"entity": "Other Fixture Co"})), "ENTITY_MISMATCH")
        self.assertEqual(self._reason(plan(receipt={"facility": "F"})), "PRINCIPAL_OR_DEPENDENT_TERMS")
        self.assertEqual(self._reason(plan(receipt={"origin": "SOURCE", "ref": "x"})), "SOURCE_STATED_AMOUNT")
        self.assertEqual(self._reason(plan(receipt={"timing": "UNKNOWN"})), "CHRONOLOGY_UNKNOWN")
        self.assertEqual(self._reason(plan(receipt={"unit": "USD thousands"})), "UNIT_MISMATCH")
        self.assertEqual(self._reason(plan(), rid="NOPE"), "VARIABLE_NOT_FOUND")
        p = plan(); p["facilities"] = [F._fac()]; p["actions"] = [F._draw("D5", 2, "5")]
        self.assertEqual(self._reason(p, rid="D5"), "FINANCING_RECEIPT_OUT_OF_SCOPE")                  # a draw changes principal

    def test_source_and_issuer_states(self):
        for st in ("MISSING", "SOURCE_MISSING", "CONFLICT", "PARTLY_CHECKED", "STALE", "NOT_CHECKED_LIMIT"):
            self.assertEqual(self._reason(plan(), context_states=[{"item": "P20", "state": st}]), "SOURCE_CONTEXT_NOT_SUPPORTED", st)
        self.assertEqual(I.inverse(plan(), "R1", 0, 10, 11, context_states=[{"item": "P20", "state": "SUPPORTED"}])["outcome"], "THRESHOLD_FOUND")

    def test_invalid_baseline_and_undecidable_predicate(self):
        p = plan(); p["money_unit"] = "XYZ"
        self.assertEqual(self._reason(p), "INVALID_BASELINE")
        same = plan(rday=4)                                                    # receipt and payment on the same day, order not stated
        r = I.inverse(same, "R1", 0, 10, 11)
        self.assertIn(r["outcome"], ("INVALID_CANDIDATE",)); self.assertIn(r["reason"], ("PREDICATE_UNDECIDABLE", "CANDIDATE_UNDECIDABLE"))

    def test_an_item_kept_out_for_unknown_timing_makes_the_request_invalid(self):
        """Found by the R03-19 content pilot: an undated obligation is left out of the run, so 'every listed obligation paid' was vacuously met."""
        p = plan(opening="20"); p["obligations"].append({"id": "PX", "date": None, "amount": "50", "use": "debt", "label": "undated", "origin": "ASSUMPTION"})
        self.assertEqual(F.run(p)["claim"]["state"], "NOT_SHOWN")
        self.assertEqual(self._reason(p), "PREDICATE_UNDECIDABLE")
        q = plan(); q["receipts"].append({"id": "R9", "date": None, "amount": "3", "pool": "ops", "entity": E0, "permitted_uses": F.ANY, "label": "undated receipt", "origin": "ASSUMPTION", "timing": "CONFIRMED"})
        self.assertEqual(self._reason(q), "PREDICATE_UNDECIDABLE")

    def test_interruption_is_never_a_threshold(self):
        calls = iter([False, False, True])
        r = I.inverse(plan(), "R1", 0, 10, 11, should_stop=lambda: next(calls))
        self.assertEqual((r["outcome"], r["reason"], r["untested"]), ("INVALID_CANDIDATE", "RUN_INTERRUPTED", [2, 10])); self.assertEqual(len(r["tested"]), 2)

    def test_search_writes_nothing_and_draft_reproduces(self):
        with tempfile.TemporaryDirectory() as td:
            d = type("D", (), {"root": pathlib.Path(td), "meta": {}})(); R.mark_isolated(d.root, "test"); st = R.ResearchStore(d.root)
            p = plan(); rec = F.save(d, p, F.preview(p)["token"]); n0 = len(st.records("FUNDING_PLAN"))
            res = I.inverse(F.plan_body(rec), "R1", 0, 10, 11); self.assertEqual(len(st.records("FUNDING_PLAN")), n0)
            wp = I.draft_plan(F.plan_body(rec), rec, res)
            self.assertEqual(F.run(wp)["result_digest"], res["forward_result"]["result_digest"]); self.assertEqual(wp["receipts"][0]["amount"], "5")
            self.assertEqual(wp["derived_from"]["from_record"], {"id": rec["id"], "revision": 1})
            with self.assertRaises(Exception):
                I.draft_plan(F.plan_body(rec), rec, I.inverse(F.plan_body(rec), "R1", 0, 4, 5))       # NO_SOLUTION is not savable


# ---------------------------------------------------------------- the served form, EN and FR, over HTTP
class Served(unittest.TestCase):
    def setUp(self):
        from v9.delta import desk as K, practice as PR, web
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "ws"); self.d = K.Desk(o["desk"])
        self.pj = P.create(self.d, name="inverse", question="smallest receipt")
        self.p = plan(); self.rec = F.save(self.d, self.p, F.preview(self.p)["token"], project=self.pj["id"], name="inverse base")
        root = pathlib.Path(o["root"]); self.s = web.DeltaServer(str(root / "research/ledger"), str(root / "out"), port=0, desk_dir=str(o["desk"])); threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def tearDown(self):
        self.s.shutdown(); self.s.server_close(); self.tmp.cleanup()

    def _req(self, method, path, form=None):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_address[1], timeout=60)
        body = urllib.parse.urlencode(form) if form is not None else None
        c.request(method, path, body=body, headers={"Host": "127.0.0.1", **({"Content-Type": "application/x-www-form-urlencoded"} if body else {})}); r = c.getresponse()
        return r.status, r.getheader("Location"), r.read().decode("utf-8", "replace")

    def _search(self, lang, **kw):
        q = {"lang": lang, "pid": self.pj["id"], "plan": self.rec["id"], "go": "1", "rcpt": "R1", "fpt": "", "lo": "0", "hi": "10", "cap": "11"} | kw
        return self._req("GET", "/project/funding/inverse?" + urllib.parse.urlencode(q))

    @staticmethod
    def _form(page, action):
        m = re.search(r'<form method="post" action="([^"]*%s[^"]*)">(.*?)</form>' % re.escape(action), page, re.S)
        return html.unescape(m[1]), {k: html.unescape(v) for k, v in re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', m[2])}

    def test_every_outcome_renders_in_both_languages(self):
        for lang, word in (("en", "First satisfying value found"), ("fr", "Première valeur satisfaisante trouvée")):
            st, _l, page = self._search(lang); self.assertEqual(st, 200)
            self.assertIn('data-outcome="THRESHOLD_FOUND"', page); self.assertIn(word, html.unescape(page)); self.assertIn('data-untested="6-10"', page)
        cases = {"INCOMPLETE_AT_CAP": {"cap": "5"}, "NO_SOLUTION": {"hi": "4", "cap": "5"}, "INVALID_CANDIDATE": {"lo": "5", "hi": "4"}}
        for want, kw in cases.items():
            for lang in ("en", "fr"):
                st, _l, page = self._search(lang, **kw); self.assertEqual(st, 200); self.assertIn(f'data-outcome="{want}"', page, (want, lang))
                self.assertNotIn("/project/funding/inverse/save", page)
        st, _l, page = self._search("fr", lo="1,5")
        self.assertIn('data-invalid-reason="INVALID_REQUEST"', page)
        p2 = plan(opening="20"); r2 = F.save(self.d, p2, F.preview(p2)["token"], project=self.pj["id"], name="already")
        st, _l, page = self._search("en", plan=r2["id"]); self.assertIn('data-outcome="ALREADY_SATISFIED"', page)
        p3 = plan(receipt={"currency": "CAD"}); r3 = F.save(self.d, p3, F.preview(p3)["token"], project=self.pj["id"], name="cad")
        st, _l, page = self._search("en", plan=r3["id"]); self.assertIn('data-invalid-reason="CURRENCY_MISMATCH"', page)
        p4 = plan(receipt={"entity": "Other Fixture Co"}); r4 = F.save(self.d, p4, F.preview(p4)["token"], project=self.pj["id"], name="issuer")
        st, _l, page = self._search("fr", plan=r4["id"]); self.assertIn('data-invalid-reason="ENTITY_MISMATCH"', page)

    def test_explicit_save_makes_one_ordinary_draft_and_the_original_replays(self):
        for lang in ("en", "fr"):
            st, _l, page = self._search(lang)
            action, form = self._form(page, "/project/funding/inverse/save")
            st, loc, _b = self._req("POST", action, form); self.assertEqual(st, 303, _b[:300])
            new_id = urllib.parse.parse_qs(urllib.parse.urlsplit(loc).query)["plan"][0]
            r = R.ResearchStore(self.d.root).get(new_id)
            self.assertEqual(r["body"]["receipts"][0]["amount"], "5"); self.assertEqual(r["body"]["derived_from"]["from_record"], {"id": self.rec["id"], "revision": 1})
            self.assertEqual(F.run(F.plan_body(r))["result_digest"], r["body"]["derived_from"]["tested_result_digest"])
        r0 = F.run(F.plan_body(self.rec)); self.assertEqual(F.replay(self.d, self.rec, r0["result_digest"])["status"], "REPRODUCED")
        self.assertEqual(R.ResearchStore(self.d.root).history(self.rec["id"])[-1]["revision"], 1)

    def test_stale_or_tampered_save_is_refused_and_writes_nothing(self):
        st, _l, page = self._search("en"); action, form = self._form(page, "/project/funding/inverse/save")
        n0 = len(R.ResearchStore(self.d.root).records("FUNDING_PLAN"))
        bad = dict(form, x="6"); st, _l, body = self._req("POST", action, bad); self.assertEqual(st, 409)
        bad = dict(form, itok="0" * 64); st, _l, body = self._req("POST", action, bad); self.assertEqual(st, 409)
        p2 = plan(opening="16"); F.save(self.d, p2, F.preview(p2, target=self.rec)["token"], parent=self.rec, project=self.pj["id"])   # the plan changed after the search
        st, _l, body = self._req("POST", action, form); self.assertEqual(st, 409); self.assertIn("newer revision", html.unescape(body))
        self.assertEqual(len(R.ResearchStore(self.d.root).records("FUNDING_PLAN")), n0 + 1)

    def test_csrf_and_escaping(self):
        st, _l, page = self._search("en"); action, form = self._form(page, "/project/funding/inverse/save")
        st, _l, _b = self._req("POST", action, dict(form, csrf="wrong")); self.assertEqual(st, 403)
        st, _l, page = self._search("en", rcpt='<script>alert(1)</script>')
        self.assertNotIn("<script>alert", page); self.assertIn('data-invalid-reason="VARIABLE_NOT_FOUND"', page)


if __name__ == "__main__":
    unittest.main()
