"""R03-42 worker we (order §06, A06.01/A06.02/A06.04): the eleven-lever recovery example, equally small repairs, an infeasible lever,
ties, interactions, an interrupted search and staleness after a source change. All data is FICTIONAL. Author tests (worker, Claude);
they are not the Codex held-out cases (see the evidence folder's CODEX_HELDOUT_TEMPLATE.md).

Expected values come from we/EXPECTED/EXPECTED_R03_42_WE.json (exact enumeration, written before the run)."""
import copy
import html as _html
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v9.delta import desk as K, fplan as F, practice as PR, research as R, rproject as RP, stress as S, stress_view as SV  # noqa: E402
from v9.delta.store import DeltaStore  # noqa: E402

B = {"origin": "ASSUMPTION", "note": {"en": "FICTIONAL R03-42 lever", "fr": "levier FICTIF R03-42"}}
C = lambda a: {"unit": "USD millions", "amount": str(a)}  # noqa: E731
U = lambda b: _html.unescape(b.decode())  # noqa: E731


def ledger():
    return {"schema": "yuclaw.dated-ledger/2", "label": "FICTIONAL R03-42 we eleven-lever ledger", "entity": "FICT-R42", "unit": "USD millions", "financing_policy": "NO_NEW_FINANCING_INFLOWS",
            "same_day_order": "RECEIPTS_BEFORE_PAYMENTS", "floor": "0", "opening": {"value": "10", "date": "2027-01-01", "basis": "fictional"},
            "events": [{"id": "P1", "kind": "payment", "date": "2027-07-01", "amount": "30", "label": "contractual payment (fictional)", "contractual": True, "origin": "ASSUMPTION"},
                       {"id": "R0", "kind": "receipt", "date": "2027-08-15", "amount": "5", "label": "receipt (fictional)", "origin": "ASSUMPTION"},
                       {"id": "P2", "kind": "payment", "date": "2027-09-01", "amount": "5", "label": "discretionary payment (fictional)", "discretionary": True, "origin": "ASSUMPTION"}]}


def levers():
    add = lambda i, a, d, c: {"id": i, "kind": "ADDITIONAL_OPERATING_CASH", "label": {"en": f"+{a} on {d}", "fr": f"+{a} le {d}"}, "amount": str(a), "date": d, "binding": B, "cost": C(c)}  # noqa: E731
    return [add("L1", 20, "2027-06-30", 20), add("L2", 12, "2027-06-30", 12), add("L3", 8, "2027-06-30", 8), add("L4", 30, "2027-07-15", 30),
            {"id": "L5", "kind": "NEW_FINANCING", "label": {"en": "borrow 20", "fr": "emprunter 20"}, "binding": B},
            {"id": "L6", "kind": "RESCHEDULE_OBLIGATION", "label": {"en": "move 20 of P1 to 1 October (hypothetical)", "fr": "reporter 20 de P1 au 1er octobre (hypothétique)"}, "event": "P1", "amount": "20", "to_date": "2027-10-01",
             "binding": {"origin": "ASSUMPTION", "note": {"en": "FICTIONAL hypothetical option", "fr": "option hypothétique FICTIVE"}, "hypothetical": True}, "cost": C(0)},
            {"id": "L7", "kind": "DEFER_DISCRETIONARY", "label": {"en": "postpone P2 to 1 December", "fr": "reporter P2 au 1er décembre"}, "event": "P2", "to_date": "2027-12-01", "binding": B, "discretionary_basis": "fictional", "cost": C(0)},
            {"id": "L8", "kind": "ELIGIBLE_RELEASE", "label": {"en": "release 25 (prerequisite unknown)", "fr": "déblocage de 25 (condition inconnue)"}, "amount": "25", "date": "2027-06-30", "binding": B, "prerequisites": [{"id": "consent", "observed": "UNKNOWN"}]},
            {"id": "L9", "kind": "ADVANCE_RECEIPT", "label": {"en": "5 of R0 by 30 June", "fr": "5 de R0 au 30 juin"}, "event": "R0", "amount": "5", "to_date": "2027-06-30", "binding": B, "cost": C(1)},
            add("L10", 15, "2027-06-30", 15), add("L11", 20, "2027-06-30", 20)]


NS = lambda ms: sorted([sorted(m, key=lambda i: int(i[1:])) for m in ms], key=lambda m: (len(m), m))  # noqa: E731


class ElevenLevers(unittest.TestCase):
    def test_every_lever_accounted_minimality_observed_ties_and_interaction(self):
        cs = S.ledger_recovery_sets(ledger(), levers())
        self.assertEqual(([x["id"] for x in cs["separate_policy"]], [x["id"] for x in cs["refused"]], [x["id"] for x in cs["levers"]], [x["id"] for x in cs["not_evaluated"]]),
                         (["L5"], ["L8"], ["L1", "L2", "L3", "L4", "L6", "L7"], ["L9", "L10", "L11"]))
        self.assertEqual((cs["evaluated"], cs["minimality"], cs["complete"]), (64, "AMONG_TESTED_COMBINATIONS_ONLY", False))
        self.assertEqual(NS(m["levers"] for m in cs["minimal_successful_sets"]), [["L1"], ["L2", "L3"], ["L4", "L6"]])
        self.assertEqual(NS(cs["ranking"]["non_dominated"]), [["L1"], ["L2", "L3"]])                                # equal declared cost 20: a tie, not a winner
        self.assertEqual([t["lever"] for t in cs["timing"] if t["too_late_for_first_failure"]], ["L4"])
        r46 = next(r for r in cs["results"] if sorted(r["levers"]) == ["L4", "L6"]); self.assertEqual((r46["status"], r46["conditional_on"]), ("HOLDS", ["L6"]))
        self.assertEqual(next(r for r in cs["results"] if r["levers"] == ["L4"])["status"], "FAILS")
        for m in cs["minimal_successful_sets"]:
            row = next(r for r in cs["results"] if sorted(r["levers"]) == sorted(m["levers"]))
            self.assertEqual(S.replay_ledger_combination(ledger(), levers(), row["witness"])["status"], "REPRODUCED")

    def test_the_cap_hides_an_equally_small_repair_that_listing_order_reveals(self):
        by = {x["id"]: x for x in levers()}
        re_ = S.ledger_recovery_sets(ledger(), [by[i] for i in ("L9", "L10", "L11", "L1", "L2", "L3", "L4", "L6", "L7", "L5", "L8")])
        self.assertEqual(NS(m["levers"] for m in re_["minimal_successful_sets"]), [["L1"], ["L11"], ["L2", "L10"], ["L2", "L3"], ["L3", "L10"]])
        self.assertEqual(re_["minimality"], "AMONG_TESTED_COMBINATIONS_ONLY")
        six = S.ledger_recovery_sets(ledger(), [by[i] for i in ("L1", "L2", "L3", "L4", "L6", "L7", "L5", "L8")])
        self.assertEqual((six["minimality"], six["complete"]), ("ESTABLISHED_FOR_THE_LISTED_LEVERS", True))

    def test_one_by_one_page_names_every_lever_kind_en_fr(self):
        """R0342-WE-REC-TABLE: a lever kind without a label (RESCHEDULE_OBLIGATION) made the one-by-one table raise KeyError."""
        one = S.ledger_recovery(ledger(), levers())
        for lang, words in (("en", "part of a dated payment moved later"), ("fr", "partie d’un paiement daté reportée")):
            h = SV.recovery_table(one, lang, "USD millions"); self.assertIn('data-recovery="INCOMPLETE"', h); self.assertIn(words, _html.unescape(h))
        self.assertEqual([r["id"] for r in one["not_evaluated"]], ["L9", "L10", "L11"])


E0 = "ZZ (FICTIONAL)"


def fp(opts):
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "currency": "USD", "money_unit": "USD millions", "share_unit": "millions of shares", "share_class": "common", "entity": E0, "opening_shares": "100", "horizon_end": "2027-12-31",
            "label": "R03-42 we recovery (fictional)", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
            "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "Operating account", "amount": "10", "entity": E0, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "P1", "date": "2027-01-04", "amount": "30", "use": "debt", "entity": E0, "label": "Payment", "origin": "ASSUMPTION"}], "receipts": [],
            "facilities": [{"id": "F", "kind": "NON_REVOLVING", "capacity": "30", "label": "Facility (fictional)", "origin": "ASSUMPTION"}], "instruments": [], "actions": [], "ordering": {"same_day": "RECEIPTS_FIRST", "basis": "ASSUMPTION"}, "options": opts}


def draw(i, d, g):
    return {"id": i, "kind": "DRAW", "facility": "F", "gross": str(g), "date": f"2027-01-0{d}", "entity": E0, "permitted_uses": "ANY", "label": f"Draw {g}", "origin": "ASSUMPTION", "timing": "CONFIRMED"}


def eq(i, d, g, uses="ANY"):
    return {"id": i, "kind": "EQUITY", "gross": str(g), "price": "1", "date": f"2027-01-0{d}", "entity": E0, "permitted_uses": uses, "label": f"Equity {g}", "origin": "ASSUMPTION", "timing": "CONFIRMED"}


OPTS = [draw("O1", 2, 20), eq("O2", 2, 12), eq("O3", 2, 8), draw("O4", 6, 30), eq("O5", 2, 20, ["equipment"]), eq("O7", 2, 20)]


class FundingRecovery(unittest.TestCase):
    def test_equal_repairs_interaction_infeasible_and_interrupted(self):
        base = {k: v for k, v in fp(OPTS).items() if k != "options"}
        self.assertEqual(sorted(F.recover(base, OPTS)["minimal"]), [["O1"], ["O7"]])
        few = [o for o in OPTS if o["id"] not in ("O1", "O7")]; rc = F.recover(base, few)
        self.assertEqual(rc["minimal"], [["O2", "O3"]]); single = {r["set"][0]: r["status"] for r in rc["rows"] if len(r["set"]) == 1}
        self.assertEqual((single["O2"], single["O3"], single["O4"], single["O5"]), ("DOES_NOT_MEET",) * 4)
        n = {"k": 0}
        def stop():
            n["k"] += 1; return n["k"] > 3
        st = F.recover(base, OPTS, should_stop=stop); again = F.recover(base, OPTS)
        self.assertEqual((st["complete"], st["minimal"], len(st["untested_sets"])), (False, [], 61)); self.assertIn("an untested set is not excluded", st["claim_text"])
        self.assertEqual([r["result_digest"] for r in st["rows"]], [r["result_digest"] for r in again["rows"][:3]])


class WitnessStale(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); o = PR.init(d / "p"); cls.desk = K.Desk(o["desk"])
        DeltaStore(d / "ws", create=True); (d / "out").mkdir(); cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=pathlib.Path(o["desk"])); cls.P = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, data=None, **qq):
        class NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        u = path if "?" in path else f"{path}?{urllib.parse.urlencode(qq)}"
        try:
            with urllib.request.build_opener(NR).open(urllib.request.Request(f"http://127.0.0.1:{self.P}{u}", data=urllib.parse.urlencode(data).encode() if data else None), timeout=60) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_saved_recovery_witness_after_the_source_plan_changes(self):
        pj = RP.create(self.desk, name="recovery stale (fictional)", question="q"); pid = pj["id"]; p = fp(OPTS); src = F.save(self.desk, p, F.preview(p)["token"], project=pid)
        h = U(self.req("/project/funding/recovery", pid=pid, plan=src["id"], go="1", fpt="", lang="en")[1])
        form = dict(re.findall(r'name="(\w+)" value="([^"]*)"', h[h.index("/project/funding/witness/save"):h.index("</form>", h.index("/project/funding/witness/save"))]))
        s_, b, hd = self.req("/project/funding/witness/save?lang=en", form); self.assertEqual(s_, 303, U(b)[-500:]); wit = re.search(r"plan=([^&]+)", hd["Location"]).group(1)
        self.assertNotIn("data-derived-stale", U(self.req("/project/funding", pid=pid, plan=wit, lang="fr")[1]))
        p2 = copy.deepcopy(F.plan_body(src)); p2["obligations"][0]["amount"] = "45"; F.save(self.desk, p2, F.preview(p2, target=src)["token"], parent=src, project=pid)
        h = U(self.req("/project/funding", pid=pid, plan=wit, lang="fr")[1]); self.assertIn('data-derived-stale="NEWER_REVISION"', h); self.assertIn("Réponse périmée :", h)
        again = re.search(r'data-derived-stale="NEWER_REVISION">[^<]*<a href="([^"]+)"', h).group(1)
        h = U(self.req(again)[1]); self.assertIn('data-status="MEETS"', h); self.assertNotIn(">O1</td>", h)        # with 45 due, one option alone no longer meets
        self.assertEqual(R.ResearchStore(self.desk.root).history(wit)[-1]["revision"], 1)


if __name__ == "__main__":
    unittest.main()
