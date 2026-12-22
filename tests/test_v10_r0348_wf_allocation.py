"""R03-48 wf (order s09; R0343-XD-ALLOC-02; owner choice ALLOCATION stays open). A stated allocation of eligible cash, traced pool by pool.
FICTIONAL figures; throwaway folders. Worker check (Claude), not independent.

Expected values come from two references written in this file, never from product code:
* enumerate_feasible(): every whole-unit split of every payment over its eligible pools (exhaustive), answering "can every payment be paid
  by SOME allocation";
* greedy(): an independent re-statement of the two stated rules (most / least restricted first) on the same small cases.
All tests are NEW (the module does not exist on 30f57341: evidence wf/before_30f57341_allocation.txt), except the mandatory-example engine
figures which pin existing behaviour."""
import html as _html
import itertools
import pathlib
import random
import re
import sys
import tempfile
import unittest
from fractions import Fraction as Fr

from v9.delta import allocation as A, desk as K, fplan as FP, funding_view as FV, prep, rproject
from v9.delta.contracts import DeltaRefusal

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0343_xd_alloc import plan as mandatory  # noqa: E402


def vis(h):
    h = h[1] if isinstance(h, tuple) else h
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h.decode() if isinstance(h, bytes) else h)))


# ---------------------------------------------------------------- independent references
def eligible(pool, pay):
    return pool["entity"] == pay["entity"] and pool["kind"] in ("UNRESTRICTED", "RESTRICTED") and (pool["uses"] == "ANY" or pay["use"] in pool["uses"])


def enumerate_feasible(pools, pays):
    """Exhaustive: payments in date order; each payment split over its eligible pools in whole units, every split tried."""
    def rec(bal, i):
        if i == len(pays):
            return True
        p = pays[i]; el = [k for k, pl in pools.items() if eligible(pl, p)]
        for split in itertools.product(*[range(int(bal[k]) + 1) for k in el]):
            if sum(split) == p["amount"]:
                nb = dict(bal)
                for k, x in zip(el, split):
                    nb[k] -= x
                if rec(nb, i + 1):
                    return True
        return False
    return rec({k: Fr(v["opening"]) for k, v in pools.items()}, 0)


def greedy(pools, pays, widest):
    bal = {k: Fr(v["opening"]) for k, v in pools.items()}; unmet = {}
    width = lambda k: 10 ** 6 if pools[k]["uses"] == "ANY" else len(pools[k]["uses"])  # noqa: E731
    for p in pays:
        el = sorted((k for k, pl in pools.items() if eligible(pl, p)), key=lambda k: ((-width(k)) if widest else width(k), k))
        left = Fr(p["amount"])
        for k in el:
            t = min(left, bal[k]); bal[k] -= t; left -= t
        unmet[p["id"]] = left
    return unmet, bal


def spec_of(pools, pays, **kw):
    return dict({"schema": A.SCHEMA, "currency": "USD", "pools": [dict(v, key=k, opening=str(v["opening"])) for k, v in pools.items()],
                 "events": [{"id": p["id"], "kind": "payment", "date": p["date"], "amount": str(p["amount"]), "use": p["use"], "entity": p["entity"]} for p in pays]}, **kw)


SMALL_POOLS = {"ops": {"kind": "UNRESTRICTED", "entity": "E", "uses": "ANY", "opening": 3}, "proj": {"kind": "RESTRICTED", "entity": "E", "uses": ["capex"], "opening": 2}}
SMALL_PAYS = [{"id": "CPX", "date": "2027-01-01", "amount": 2, "use": "capex", "entity": "E"}, {"id": "DBT", "date": "2027-01-02", "amount": 3, "use": "debt", "entity": "E"}]


class FlexibleCashFirstBlocksLaterPayment(unittest.TestCase):
    def test_reference_enumeration(self):
        self.assertTrue(enumerate_feasible(SMALL_POOLS, SMALL_PAYS))                 # some allocation pays everything
        self.assertEqual(greedy(SMALL_POOLS, SMALL_PAYS, widest=False)[0], {"CPX": 0, "DBT": 0})
        self.assertEqual(greedy(SMALL_POOLS, SMALL_PAYS, widest=True)[0], {"CPX": 0, "DBT": 2})   # flexible cash first blocks the later debt

    def test_product_states_and_stated_rule(self):
        r = A.run(spec_of(SMALL_POOLS, SMALL_PAYS))
        self.assertEqual(r["payment_states"], {"CPX": "PAID", "DBT": "ALLOCATION_DEPENDENT"})
        for pol, widest in (("NARROWEST_FIRST", False), ("WIDEST_FIRST", True)):
            r = A.run(spec_of(SMALL_POOLS, SMALL_PAYS, allocation={"policy": pol, "basis": "ASSUMPTION"}))
            want, bal = greedy(SMALL_POOLS, SMALL_PAYS, widest)
            for s in r["scenarios"]:
                self.assertEqual({k: Fr(v["unmet"]) for k, v in s["payments"].items()}, want)
                self.assertEqual({k: Fr(v["closing"]) for k, v in s["pools"].items()}, bal)
            self.assertEqual(r["payment_states"]["DBT"], "PAID" if not widest else "SHORT_WHEN_DUE")

    def test_random_small_cases_against_both_references(self):
        rnd = random.Random(4803); n = 0
        uses_opts = ["ANY", ["a"], ["b"], ["a", "b"]]
        while n < 150:
            pools = {f"p{i}": {"kind": "UNRESTRICTED" if u == "ANY" else "RESTRICTED", "entity": "E", "uses": u, "opening": rnd.randint(0, 3)} for i, u in enumerate(rnd.sample(uses_opts, rnd.randint(1, 3)))}
            pays = [{"id": f"x{j}", "date": f"2027-01-0{j + 1}", "amount": rnd.randint(0, 4), "use": rnd.choice("ab"), "entity": "E"} for j in range(rnd.randint(1, 3))]
            feasible = enumerate_feasible(pools, pays); n += 1
            for pol, widest in (("NARROWEST_FIRST", False), ("WIDEST_FIRST", True)):
                r = A.run(spec_of(pools, pays, allocation={"policy": pol, "basis": "ASSUMPTION"}))
                got = {k: Fr(v["unmet"]) for k, v in r["scenarios"][0]["payments"].items()}
                self.assertEqual(got, greedy(pools, pays, widest)[0])
                if all(v == 0 for v in got.values()):
                    self.assertTrue(feasible)                                       # a stated rule never 'pays' what no allocation can pay


class MandatoryExampleUnderAStatedRule(unittest.TestCase):
    """The plan engine itself is unchanged (both rules tested, DEBT ORDER_DEPENDENT): pinned. The stated rule reads COVERED at R 140."""

    def test_engine_unchanged_and_reading(self):
        for R_, nf_unmet, wf_unmet in (("0", Fr(110), Fr(110)), ("110", Fr(0), Fr(110)), ("140", Fr(0), Fr(110)), ("180", Fr(0), Fr(110))):
            p = mandatory(R_); res = FP.run(p)
            nf = A.plan_reading(p, res, "NARROWEST_FIRST", "ASSUMPTION"); wf = A.plan_reading(p, res, "WIDEST_FIRST", "ASSUMPTION")
            self.assertEqual(nf["states"]["DEBT"], "PAID" if nf_unmet == 0 else "SHORT_WHEN_DUE")
            self.assertEqual(wf["states"]["DEBT"], "SHORT_WHEN_DUE")
            self.assertEqual(nf["all_paid"], nf_unmet == 0)
            self.assertEqual(res["result_digest"], FP.run(mandatory(R_))["result_digest"])
            sp = A.from_plan(p); sp["allocation"] = {"policy": "NARROWEST_FIRST", "basis": "ASSUMPTION"}
            self.assertEqual({Fr(s["payments"]["DEBT"]["unmet"]) for s in A.run(sp)["scenarios"]}, {nf_unmet})
        self.assertEqual(FP.run(mandatory("140"))["obligation_states"]["DEBT"], "ORDER_DEPENDENT")

    def test_break_even_release_and_last_useful_date(self):
        sp = A.from_plan(mandatory("140"))
        be = A.break_even_transfer(sp, "REL", policy="NARROWEST_FIRST", order="RECEIPTS_FIRST")
        self.assertEqual((be["smallest_working"], be["working_ranges"], be["verified_below"]), ("110", [["110", "200"]], True))   # R - 110 >= 0
        self.assertIsNone(A.break_even_transfer(sp, "REL", policy="WIDEST_FIRST", order="RECEIPTS_FIRST")["smallest_working"])   # no release helps
        lu = A.last_useful_date(sp, "REL", policy="NARROWEST_FIRST", order="RECEIPTS_FIRST")
        self.assertEqual((lu["last_useful"], lu["verified_day_after"]), ("2027-06-30", True))         # the capex due date (transfers before payments)
        self.assertEqual(A.last_useful_date(sp, "REL", policy="NARROWEST_FIRST", order="PAYMENTS_FIRST")["last_useful"], "2027-06-29")

    def test_page_control_en_fr(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t) / "demo"; prep.init(root, label="Fictional"); d = K.Desk(root / "desk")
            pid = rproject.create(d, name="Sample", question="Test")["id"]; p = mandatory("140")
            rec = FP.save(d, p, FP.preview(p)["token"], project=pid)
            for lang, words in (("en", ("Under most restricted cash first (an assumption (hypothetical)): every listed obligation is paid when due", "DEBT: the plan reads not decided (order or allocation); under this rule paid.",
                                        "this statement is not saved", "Opening", "Closing")),
                                ("fr", ("Selon trésorerie la plus restreinte d’abord (une hypothèse)", "DEBT : le plan indique non tranché (ordre ou affectation) ; selon cette règle, payé.",
                                        "cette indication n’est pas enregistrée", "Ouverture", "Clôture"))):
                q = {"pid": [pid], "plan": [rec["id"]], "alc": ["NARROWEST_FIRST"], "alb": ["ASSUMPTION"]}
                v = vis(FV.v_funding(d, lang, q, "tok"))
                for w_ in words:
                    self.assertIn(w_, v)
                v0 = vis(FV.v_funding(d, lang, {"pid": [pid], "plan": [rec["id"]]}, "tok"))
                self.assertIn("teste les deux règles" if lang == "fr" else "tests both rules", v0)
            bad = vis(FV.v_funding(d, "fr", {"pid": [pid], "plan": [rec["id"]], "alc": ["NARROWEST_FIRST"], "alb": ["SOURCE"]}, "tok"))
            self.assertIn("Cette affectation indiquée n’est pas valide", bad)


def pool(kind, opening, uses="ANY", entity="E", **kw):
    return dict({"kind": kind, "opening": str(opening), "uses": uses, "entity": entity}, **kw)


def req(pools, events, **kw):
    return dict({"schema": A.SCHEMA, "currency": "USD", "pools": [dict(v, key=k) for k, v in pools.items()], "events": events}, **kw)


PAY = lambda i, d, a, use="debt", ent="E": {"id": i, "kind": "payment", "date": d, "amount": str(a), "use": use, "entity": ent}  # noqa: E731


class PoolKindsTransfersAndFloors(unittest.TestCase):
    def test_unknown_committed_and_contingent_are_not_free_cash(self):
        for kind, extra in (("UNKNOWN", {}), ("COMMITTED", {"uses": ["capex"]}), ("CONTINGENT", {"condition": {"state": "UNKNOWN"}}), ("CONTINGENT", {"condition": {"state": "FALSE"}})):
            r = A.run(req({"x": pool(kind, 10, **extra)}, [PAY("P", "2027-01-02", 5)]))
            self.assertEqual((r["payment_states"]["P"], r["scenarios"][0]["payments"]["P"]["held_not_eligible"][0]["balance"]), ("SHORT_WHEN_DUE", "10"))
        r = A.run(req({"x": pool("CONTINGENT", 10, condition={"state": "TRUE"})}, [PAY("P", "2027-01-02", 5)]))
        self.assertEqual(r["payment_states"]["P"], "PAID")

    def test_empty_source_never_moves_zero_silently(self):
        ev = [{"id": "T", "kind": "transfer", "date": "2027-01-01", "amount": "5", "from": "a", "to": "b", "authorized": "TRUE"}, PAY("P", "2027-01-02", 5)]
        r = A.run(req({"a": pool("UNRESTRICTED", 0), "b": pool("UNRESTRICTED", 0)}, ev))
        t = r["scenarios"][0]["transfers"][0]
        self.assertEqual((t["requested"], t["permitted"], t["available"], t["moved"], t["short"], t["reasons"]), ("5", "5", "0", "0", "5", ["SOURCE_EMPTY"]))

    def test_transfer_checks_and_unknown_authorization(self):
        base = {"a": pool("UNRESTRICTED", 8, floor="3"), "b": pool("UNRESTRICTED", 0, uses=["debt"])}
        ev = lambda auth: [{"id": "T", "kind": "transfer", "date": "2027-01-01", "amount": "6", "from": "a", "to": "b", "authorized": auth}, PAY("P", "2027-01-02", 5, use="debt")]  # noqa: E731
        t = A.run(req(base, ev("TRUE")))["scenarios"][0]["transfers"][0]
        self.assertEqual((t["available"], t["moved"], t["short"], t["reasons"]), ("5", "5", "1", ["PARTIAL_SOURCE_BALANCE"]))     # 8 above a floor of 3
        t = A.run(req(base, ev("FALSE")))["scenarios"][0]["transfers"][0]
        self.assertEqual((t["permitted"], t["moved"], t["reasons"]), ("0", "0", ["NOT_AUTHORIZED"]))
        r = A.run(req(base, ev("UNKNOWN")))
        self.assertEqual(r["payment_states"]["P"], "PAID")                               # a pays directly (ANY); unknown authorization is shown both ways
        self.assertEqual({s["authorization_unknown_read_as"] for s in r["scenarios"]}, {"UNKNOWN", "TRUE"})
        only_b = {"a": pool("UNRESTRICTED", 8, uses=["capex"]), "b": pool("UNRESTRICTED", 0, uses=["debt"])}
        self.assertEqual(A.run(req(only_b, ev("UNKNOWN")))["payment_states"]["P"], "AUTHORIZATION_DEPENDENT")
        restricted = {"a": pool("RESTRICTED", 8, uses=["capex"]), "b": pool("UNRESTRICTED", 0)}
        self.assertEqual(A.run(req(restricted, ev("TRUE")))["scenarios"][0]["transfers"][0]["reasons"], ["NO_RELEASE_TO_DESTINATION"])
        restricted["a"]["release_to"] = ["b"]
        self.assertEqual(A.run(req(restricted, ev("TRUE")))["scenarios"][0]["transfers"][0]["moved"], "6")
        two = {"a": pool("UNRESTRICTED", 8, entity="Sub"), "b": pool("UNRESTRICTED", 0, entity="E")}
        self.assertEqual(A.run(req(two, ev("TRUE")))["scenarios"][0]["transfers"][0]["reasons"], ["ENTITY_BOUNDARY"])

    def test_consolidated_masks_local_inability(self):
        pools = {"par": pool("UNRESTRICTED", 10, entity="Parent"), "sub": pool("UNRESTRICTED", 50, entity="Sub")}
        local = A.run(req(pools, [PAY("P", "2027-01-02", 30, ent="Parent")]))
        self.assertEqual((local["payment_states"]["P"], local["scenarios"][0]["payments"]["P"]["unmet"]), ("SHORT_WHEN_DUE", "20"))
        cons = A.run(req({k: dict(v, entity="Group") for k, v in pools.items()}, [PAY("P", "2027-01-02", 30, ent="Group")]))
        self.assertEqual(cons["payment_states"]["P"], "PAID")                              # 10 + 50 >= 30 only when entities are merged

    def test_floor_protected_versus_report_only(self):
        pools = {"a": pool("UNRESTRICTED", 10, floor="4")}
        prot = A.run(req(pools, [PAY("P", "2027-01-02", 8)]))
        self.assertEqual((prot["payment_states"]["P"], prot["scenarios"][0]["payments"]["P"]["unmet"]), ("SHORT_WHEN_DUE", "2"))
        rep = A.run(req(pools, [PAY("P", "2027-01-02", 8)], floor_mode="REPORT_ONLY"))
        self.assertEqual(rep["payment_states"]["P"], "PAID")                               # paid in full, but the reserve is breached
        b = rep["scenarios"][0]["reserve_breaches"][0]
        self.assertEqual((b["pool"], b["floor"], b["balance_after"]), ("a", "4", "2"))

    def test_release_date(self):
        pools = {"r": pool("RESTRICTED", 10, uses=["capex"], release={"date": "2027-02-01", "uses": ["debt"], "basis": "HYPOTHETICAL"})}
        r = A.run(req(pools, [PAY("P1", "2027-01-15", 4), PAY("P2", "2027-02-15", 4)]))
        self.assertEqual(r["scenarios"][0]["payments"]["P1"]["held_not_eligible"][0]["reason"], "RELEASED_ONLY_LATER")
        self.assertEqual(r["payment_states"], {"P1": "SHORT_WHEN_DUE", "P2": "PAID"})

    def test_reconciliation_once_per_movement(self):
        sp = A.from_plan(mandatory("140")); sp["allocation"] = {"policy": "NARROWEST_FIRST", "basis": "ASSUMPTION"}
        for s in A.run(sp)["scenarios"]:
            for k, v in s["pools"].items():
                mv = sum((Fr(m["delta"]) for m in s["movements"] if m["pool"] == k), Fr(0))
                self.assertEqual(Fr(v["closing"]) - Fr(v["opening"]), mv)
                self.assertEqual(Fr(v["opening"]) + Fr(v["receipts"]) + Fr(v["transfers_in"]) - Fr(v["draws"]) - Fr(v["transfers_out"]), Fr(v["closing"]))
                self.assertGreaterEqual(Fr(v["closing"]), 0)
            self.assertEqual(sum(Fr(v["closing"]) for v in s["pools"].values()), Fr(320) + 100 - 180 - 150)   # nothing double-counted

    def test_refusals(self):
        good = req({"a": pool("UNRESTRICTED", 1)}, [PAY("P", "2027-01-02", 1)])
        for bad, code in ((dict(good, allocation={"policy": "SOMETHING", "basis": "ASSUMPTION"}), "ALLOC_INPUT"), (dict(good, allocation={"policy": "STATED_ORDER", "basis": "ASSUMPTION", "order": []}), "ALLOC_INPUT"),
                          (dict(good, allocation={"policy": "NARROWEST_FIRST", "basis": "SOURCE"}), "ALLOC_INPUT"), (dict(good, events=[dict(PAY("P", None, 1))]), "ALLOC_UNDATED"),
                          (dict(good, events=[PAY("P", "2027-01-02", "1e3")]), "ALLOC_INPUT")):
            with self.subTest(code=code), self.assertRaises(DeltaRefusal) as ex:
                A.run(bad)
            self.assertEqual(ex.exception.code, code)
        with self.assertRaises(DeltaRefusal) as ex:
            A.fs(Fr(1, 3))
        self.assertEqual(ex.exception.code, "ALLOC_PRECISION")


if __name__ == "__main__":
    unittest.main()
