"""R03-51 xf (MASTER §05 ALLOCATION): heuristic ordering versus proven feasibility.

XF-ALLOC-SPLIT-01 (wrong answer on ae3b93ab): three accounts A (uses x) 10, B (uses x, p) 10, C (uses x, y, z) 10; payment X 15 (use x) on
2027-02-01, payment P 10 (use p, only B may pay it) on 2027-03-01. Most restricted first takes A 10 + B 5 for X; least restricted first
takes C 10 + B 5: both leave B with 5, so P is short 5 under both tested rules and the funding page said "Confirmed: a listed payment is
not paid when due in every tested case". By hand: X from A 10 + C 5 leaves B 10, which pays P: every payment is paid. The shortfall is
not confirmed; which cash pays which payment decides it.

XF-ALLOC-SPLIT-02 (wrong answer on ae3b93ab): two accounts A (uses x, y) 10, B (uses x, z) 10; X 10 (x), then Y 5 (y), then Z 5 (z). Both
rankings of A and B fail (A first: Y short 5; B first: Z short 5) and the ordering check said "Not every obligation is paid in any tested
ordering: the shortfall does not come from the ordering". By hand: X from A 5 + B 5 pays everything.

The R03-43 mandatory example is recreated here from its original data (USD millions, FICTIONAL): usable 120 at 2027-01-01, operating
receipt 100 on 2027-03-31, project-restricted 200, release R of restricted cash to capex-only on 2027-04-30, capex 180 (2027-06-30),
debt 150 (2027-12-31, usable cash only). By hand: capex + debt = 330; cash that may pay them = usable 220 + released R. R = 109: 329 < 330,
so NO allocation pays both (at least 1 unpaid); R = 110: 330, payable exactly (capex 110 released + 70 usable, debt 150 usable); most
restricted first pays (debt unpaid max(0, 110 - R)), least restricted first leaves debt unpaid 110.

Independent references in this file: an integer enumeration of every split of every payment (each amount is an integer, so an integral
optimum exists and the enumeration is complete) written from the plan's stated pools and obligations, not from the engine's ledger."""
import copy
import html as _html
import itertools
import random
import re
import unittest
from decimal import Decimal as D

from v9.delta import fcontrol as FC, fplan as FP, fstated as S, fstated_view as SV, funding_view as FV

E0 = FP.E0


def _plan(pools, obligations, receipts=(), transfers=()):
    p = FP._base("R03-51 xf allocation (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [FP._pool(str(a), uses=u, key=k, label=k.upper()) for k, a, u in pools]})
    p["horizon_end"] = "2027-12-31"; p["semantics"] = FP.NEW_DRAFT_SEMANTICS
    p["obligations"] = [dict(FP._ob(i, 1, str(a), use=u), date=d) for i, a, u, d in obligations]
    p["receipts"] = [{"id": i, "date": d, "amount": str(a), "pool": k, "entity": E0, "permitted_uses": u, "label": i, "origin": "ASSUMPTION", "timing": "CONFIRMED"} for i, a, k, u, d in receipts]
    p["actions"] = [{"id": i, "kind": "TRANSFER", "date": d, "amount": str(a), "from_pool": fk, "from_uses": fu, "to_pool": tk,
                     "restriction_rule": {"kind": "RELEASE", "basis": "HYPOTHETICAL", "new_uses": tu}, "entity": E0, "label": i, "origin": "ASSUMPTION"} for i, a, fk, fu, tk, tu, d in transfers]
    return p


def mid():
    return _plan([("a", 10, ["x"]), ("b", 10, ["x", "p"]), ("c", 10, ["x", "y", "z"])], [("X", 15, "x", "2027-02-01"), ("P", 10, "p", "2027-03-01")])


def two():
    return _plan([("a", 10, ["x", "y"]), ("b", 10, ["x", "z"])], [("X", 10, "x", "2027-02-01"), ("Y", 5, "y", "2027-03-01"), ("Z", 5, "z", "2027-04-01")])


def mandatory(R):
    return _plan([("ops", 120, "ANY"), ("proj", 200, ["project_reserve"])], [("CAPEX", 180, "project_capex", "2027-06-30"), ("DEBT", 150, "debt", "2027-12-31")],
                 receipts=[("OPC", 100, "ops", "ANY", "2027-03-31")], transfers=[("REL", R, "proj", ["project_reserve"], "rel", ["project_capex"], "2027-04-30")])


def text(h):
    return re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))        # keeps U+00A0 (French typography)


# ---------------------------------------------------------------- the independent reference: enumerate every integer split
def brute(pools, obligations, receipts=(), transfers=()):
    """Minimum total unpaid over EVERY split of every payment between the pools whose stated uses permit it (integer amounts), events in
    date order (dates distinct). A transfer moves min(stated, balance) of the source into a pool with the new uses. Written from the stated
    pools only: no engine code."""
    keys = [k for k, _a, _u in pools] + [tk for _i, _a, _fk, _fu, tk, _tu, _d in transfers]
    uses = {k: u for k, _a, u in pools}; uses.update({tk: tu for _i, _a, _fk, _fu, tk, tu, _d in transfers})
    bal0 = {k: 0 for k in keys}; bal0.update({k: a for k, a, _u in pools})
    ev = sorted([(d, "R", (k, a)) for _i, a, k, _u, d in receipts] + [(d, "T", (fk, tk, a)) for _i, a, fk, _fu, tk, _tu, d in transfers] + [(d, "P", (a, u)) for _i, a, u, d in obligations])

    def ok(k, u):
        return uses[k] == "ANY" or u in uses[k]

    def go(n, bal):
        if n == len(ev):
            return 0
        _d, kind, x = ev[n]
        if kind == "R":
            b = dict(bal); b[x[0]] += x[1]
            return go(n + 1, b)
        if kind == "T":
            b = dict(bal); m = min(x[2], b[x[0]]); b[x[0]] -= m; b[x[1]] += m
            return go(n + 1, b)
        amt, u = x; el = [k for k in keys if ok(k, u)]; best = None
        for split in itertools.product(*[range(min(bal[k], amt) + 1) for k in el]):
            if sum(split) > amt:
                continue
            b = dict(bal)
            for k, v in zip(el, split):
                b[k] -= v
            r = amt - sum(split) + go(n + 1, b)
            best = r if best is None or r < best else best
        return best if best is not None else amt + go(n + 1, bal)
    return go(0, bal0)


class SplitPaysNotConfirmedShort(unittest.TestCase):
    """XF-ALLOC-SPLIT-01: the funding page and its states (fails on ae3b93ab)."""

    def test_reference_by_enumeration(self):
        self.assertEqual(brute([("a", 10, ["x"]), ("b", 10, ["x", "p"]), ("c", 10, ["x", "y", "z"])], [("X", 15, "x", "2027-02-01"), ("P", 10, "p", "2027-03-01")]), 0)

    def test_engine_record_unchanged_reading_corrected(self):
        p = mid(); res = FP.run(p)
        self.assertEqual(res["obligation_states"], {"X": "PAID", "P": "SHORT_WHEN_DUE"})                      # the record (and its digest) is unchanged
        self.assertEqual({s["name"]: next(o["unpaid"] for o in s["outcomes"]["obligations"] if o["id"] == "P") for s in res["scenarios"]},
                         {n: "5" for n in ("PAYMENTS_FIRST/NARROWEST_FIRST", "PAYMENTS_FIRST/WIDEST_FIRST", "RECEIPTS_FIRST/NARROWEST_FIRST", "RECEIPTS_FIRST/WIDEST_FIRST")})
        ctl = FC.controlling(res, p)
        self.assertEqual(ctl["classification"], "ALLOCATION_DEPENDENT")
        self.assertNotEqual(ctl["answer_kind"]["kind"], "CONFIRMED_FAILURE")
        sp = next(c for c in ctl["controls"] if c["code"] == "ALLOCATION_SPLIT_PAYS")
        w = {k: {a.split("|")[1]: D(v) for a, v in d.items()} for k, d in sp["witness"].items()}
        self.assertEqual(sum(w["X"].values()), D(15)); self.assertEqual(sum(w["P"].values()), D(10))
        self.assertEqual(set(w["P"]), {"p,x"})                                                               # only B may pay P
        for k in ("x", "p,x", "x,y,z"):                                                                      # never more than an account holds
            self.assertLessEqual(sum(d.get(k, D(0)) for d in w.values()), D(10))
        self.assertEqual(FC.read_states(res, p), {"X": "PAID", "P": "ORDER_DEPENDENT"})

    def test_page_en_fr(self):
        p = mid(); res = FP.run(p)
        for lang, must, mustnot in (("en", ["Not a confirmed shortfall", "an exact check of every split", "depends on which eligible cash pays first"], "Confirmed: a listed payment is not paid when due"),
                                    ("fr", ["Manque non confirmé :", "vérification exacte de chaque répartition", "dépend de la trésorerie admissible utilisée en premier"], "Confirmé : un paiement listé n’est pas payé")):
            h = FV.result_html(lang, res, p); t = text(h)
            for m in must:
                self.assertIn(m, t, lang)
            self.assertNotIn(mustnot, t, lang)
            self.assertIn('data-control="ALLOCATION_SPLIT_PAYS"', h)
            self.assertIn('data-state="ORDER_DEPENDENT" data-state-recorded="SHORT_WHEN_DUE" data-depends="ALLOCATION"', h)


class SplitPaysOrderingSweep(unittest.TestCase):
    """XF-ALLOC-SPLIT-02: every ranking fails but a split pays (fails on ae3b93ab)."""

    def test_reference_by_enumeration(self):
        self.assertEqual(brute([("a", 10, ["x", "y"]), ("b", 10, ["x", "z"])], [("X", 10, "x", "2027-02-01"), ("Y", 5, "y", "2027-03-01"), ("Z", 5, "z", "2027-04-01")]), 0)

    def test_sweep(self):
        sw = S.sweep(two())
        self.assertEqual({x["outcome"] for x in sw["rows"]}, {"NOT_ALL_PAID"}); self.assertEqual(sw["scope"], "EVERY_RANKING")
        self.assertEqual(sw["classification"], "PAYABLE_BY_A_SPLIT_ONLY")
        self.assertEqual(sw["exact"]["classification"], "PAYABLE")

    def test_sweep_page_en_fr(self):
        for lang, must, mustnot in (("en", "splitting payments between pools does", "the shortfall does not come from the ordering"),
                                    ("fr", "une répartition des paiements entre réserves y parvient", "le manque ne vient pas de l’ordre")):
            t = text(SV.sweep_html(lang, two()))
            self.assertIn(must, t); self.assertNotIn(mustnot, t)


class MandatoryExample109And110(unittest.TestCase):
    """The original R03-43 data: 109 short under every allocation (proven, not only tested), 110 and 111 payable; two different outcomes at 110."""

    def test_reference_by_enumeration(self):
        for R, want in ((109, 1), (110, 0), (111, 0), (100, 10)):
            self.assertEqual(brute([("ops", 120, "ANY"), ("proj", 200, ["project_reserve"])], [("CAPEX", 180, "project_capex", "2027-06-30"), ("DEBT", 150, "debt", "2027-12-31")],
                                   receipts=[("OPC", 100, "ops", "ANY", "2027-03-31")], transfers=[("REL", R, "proj", ["project_reserve"], "rel", ["project_capex"], "2027-04-30")]), want, R)

    def test_tested_orderings_by_hand(self):
        for R in (109, 110, 111):
            res = FP.run(mandatory(R))
            by = {s["allocation"]: D(next(o["unpaid"] for o in s["outcomes"]["obligations"] if o["id"] == "DEBT")) for s in res["scenarios"]}
            self.assertEqual(by, {"NARROWEST_FIRST": D(max(0, 110 - R)), "WIDEST_FIRST": D(110)}, R)

    def test_exact_check(self):
        from v9.delta import allocexact as AX
        x = AX.check(mandatory(109), FP.run(mandatory(109)))
        self.assertEqual((x["classification"], x["unpaid_at_least"]), ("SHORT_UNDER_EVERY_ALLOCATION", "1"))
        self.assertEqual(len(x["runs"]), 2)                                                                   # both same-day orders
        for R in (110, 111):
            x = AX.check(mandatory(R), FP.run(mandatory(R)))
            self.assertEqual(x["classification"], "PAYABLE", R)
            w = {k: {a.split("|")[1]: D(v) for a, v in d.items()} for k, d in x["witness"].items()}
            self.assertEqual(w["DEBT"], {"ANY": D(150)}, R)                                                  # debt may draw on usable cash only
            self.assertEqual(sum(w["CAPEX"].values()), D(180)); self.assertLessEqual(w["CAPEX"].get("project_capex", D(0)), D(R))
            self.assertEqual(w["CAPEX"].get("ANY", D(0)) + w["DEBT"]["ANY"], D(220))                          # usable 220 used exactly
        ctl = FC.controlling(FP.run(mandatory(109)), mandatory(109))
        self.assertEqual(ctl["classification"], "FAILED_OBLIGATION")
        self.assertEqual(next(c for c in ctl["controls"] if c["code"] == "NO_ALLOCATION_PAYS")["unpaid_at_least"], "1")
        t = text(FV.result_html("en", FP.run(mandatory(109)), mandatory(109)))
        self.assertIn("Proven, not only tested", t); self.assertIn("at least 1 stays unpaid in total", t)
        t = text(FV.result_html("fr", FP.run(mandatory(109)), mandatory(109)))
        self.assertIn("Démontré, pas seulement testé :", t); self.assertIn("au moins 1 reste impayé au total", t)
        sw = S.sweep(mandatory(109)); self.assertEqual((sw["classification"], sw["exact"]["classification"]), ("FAILS_IN_EVERY_TESTED_ORDERING", "SHORT_UNDER_EVERY_ALLOCATION"))
        sw = S.sweep(mandatory(110)); self.assertEqual((sw["classification"], sw["exact"]["classification"]), ("CHANGES_WITH_ORDERING", "PAYABLE"))


class AgainstEnumeration(unittest.TestCase):
    """The exact check against the independent enumeration on generated small plans (deterministic seed)."""

    def _cases(self, n, with_transfer):
        rnd = random.Random(5151 + with_transfer); uses = ["u1", "u2", "u3"]; out = []
        while len(out) < n:
            k = rnd.randint(2, 3); sets = rnd.sample([["u1"], ["u2"], ["u1", "u2"], ["u1", "u3"], ["u2", "u3"], ["u1", "u2", "u3"]], k)
            pools = [(f"p{i}", rnd.randint(0, 6), s_) for i, s_ in enumerate(sets)]
            ob = [(f"O{i}", rnd.randint(1, 7), rnd.choice(uses), f"2027-0{2 * i + 2}-01") for i in range(rnd.randint(2, 3))]
            rc = [("RC", rnd.randint(1, 5), "p0", sets[0], "2027-03-15")] if rnd.random() < 0.5 else []
            tr = [("TR", rnd.randint(1, 6), "p1", sets[1], "pt", [rnd.choice(uses)], "2027-02-15")] if with_transfer else []
            out.append((pools, ob, rc, tr))
        return out

    def test_no_transfers_equal(self):
        from v9.delta import allocexact as AX
        seen = {"PAYABLE": 0, "SHORT_UNDER_EVERY_ALLOCATION": 0}
        for pools, ob, rc, tr in self._cases(60, False):
            p = _plan(pools, ob, rc, tr); res = FP.run(p); x = AX.check(p, res); ref = brute(pools, ob, rc, tr)
            with self.subTest(pools=pools, ob=ob, rc=rc):
                if ref == 0:
                    self.assertEqual(x["classification"], "PAYABLE")
                else:
                    self.assertEqual((x["classification"], D(x["unpaid_at_least"])), ("SHORT_UNDER_EVERY_ALLOCATION", D(ref)))
                seen[x["classification"]] = seen.get(x["classification"], 0) + 1
                tested_best = min(D(s["outcomes"]["unpaid_total"]) for s in res["scenarios"])                  # a tested rule never beats the optimum
                self.assertGreaterEqual(tested_best, D(ref))
        self.assertGreater(seen["PAYABLE"], 5); self.assertGreater(seen["SHORT_UNDER_EVERY_ALLOCATION"], 5)

    def test_with_transfers_never_contradicts(self):
        from v9.delta import allocexact as AX
        for pools, ob, rc, tr in self._cases(40, True):
            p = _plan(pools, ob, rc, tr); x = AX.check(p, FP.run(p)); ref = brute(pools, ob, rc, tr)
            with self.subTest(pools=pools, ob=ob, rc=rc, tr=tr):
                if x["classification"] == "PAYABLE":
                    self.assertEqual(ref, 0)
                elif x["classification"] == "SHORT_UNDER_EVERY_ALLOCATION":
                    self.assertGreaterEqual(D(ref), D(x["unpaid_at_least"])); self.assertGreater(ref, 0)

    def test_replay_rejects_a_bad_witness(self):
        from v9.delta import allocexact as AX
        p = mid(); res = FP.run(p); c, sim, _u, _p = FP._scenario(p, "RECEIPTS_FIRST", "NARROWEST_FIRST", None, "BEFORE_PAYMENTS")
        lg, seq = c["ledger"], sim["effective_sequence"]; a, b, cc = (f"{E0}|x", f"{E0}|p,x", f"{E0}|x,y,z")
        self.assertTrue(AX.replay(lg, seq, {"X": {a: 10, cc: 5}, "P": {b: 10}}))
        for bad in ({"X": {a: 10, b: 5}, "P": {b: 10}},          # B drawn twice: 15 > 10
                    {"X": {a: 10, cc: 5}, "P": {a: 10}},         # A may not pay P
                    {"X": {a: 10, cc: 4}, "P": {b: 10}},         # X not paid in full
                    {"X": {a: 11, cc: 4}, "P": {b: 10}}):        # more than A holds
            self.assertFalse(AX.replay(lg, seq, bad), bad)

    def test_out_of_scope_is_not_determined(self):
        from v9.delta import allocexact as AX
        p = mid(); p["obligations"].append(dict(FP._ob("U", 1, "3", use="x"), date=None))                   # an undated obligation: nothing inferred
        res = FP.run(p); x = AX.check(p, res)
        self.assertEqual((x["classification"], x["reason"]), ("NOT_DETERMINED", "ITEM_LEFT_OUT_OR_BLOCKED"))
        ctl = FC.controlling(res, p); self.assertNotIn("ALLOCATION_SPLIT_PAYS", [c["code"] for c in ctl["controls"]])

    def test_saved_rule_is_not_second_guessed(self):
        """A customer's saved allocation (semantics/4.1) decides the payments it covers: the exact check does not override it."""
        p = mid(); p["semantics"] = "yuclaw.fplan-semantics/4.1"
        p["allocation"] = {"schema": "yuclaw.fplan-allocation/1", "basis": "ASSUMPTION", "rules": [{"policy": "NARROWEST_FIRST", "purpose": "ANY"}]}
        res = FP.run(p); self.assertEqual(res["allocations_tested"], ["STATED"])
        ctl = FC.controlling(res, p)
        self.assertEqual(ctl["classification"], "FAILED_OBLIGATION"); self.assertNotIn("ALLOCATION_SPLIT_PAYS", [c["code"] for c in ctl["controls"]])
        self.assertEqual(FC.read_states(res, p)["P"], "SHORT_WHEN_DUE")


class StressAndSearchAgree(unittest.TestCase):
    """XF-ALLOC-SPLIT-03 (fails on ae3b93ab): the stress headline used the engine's SHORT_WHEN_DUE and called the removal of a draw a
    counterexample although a split of the remaining cash pays every payment (the plan page says 'not decided' for the same plan).
    By hand: mid() plus a draw D1 of 5 into the (x, p) account on 2027-02-15: under both rules B holds 5 + 5 = 10 for P -> works.
    Without D1: both rules leave P short 5, but X from A 10 + C 5 leaves B 10 for P -> not a failure."""

    def plan(self):
        p = mid(); p["facilities"] = [FP._fac(capacity="100")]
        p["actions"] = [FP._draw("D1", 1, "5", uses=["x", "p"], date="2027-02-15")]
        return p

    def test_removal_is_not_a_counterexample(self):
        from v9.delta import fstress as FS
        self.assertEqual(FP.run(self.plan())["obligation_states"], {"X": "PAID", "P": "PAID"})
        r = FS.removals(self.plan(), k=1)
        self.assertEqual(r["tried"][0]["removed"], ["D1"]); self.assertEqual(r["tried"][0]["outcome"], "UNDECIDED")
        self.assertFalse(r["tried"][0]["breaks"]); self.assertIsNone(r["counterexample"])

    def test_search_outcome(self):
        from v9.delta import msearch as MS
        p = mid(); res = FP.run(p)
        self.assertEqual(MS._outcome(res, p), ("UNDECIDED", ["P"]))
        p = mandatory(109); res = FP.run(p)
        self.assertEqual(MS._outcome(res, p), ("FAILS", {"obligation": "DEBT", "date": "2027-12-31"}))


class InverseThreshold(unittest.TestCase):
    """XF-ALLOC-SPLIT-04 (fails on ae3b93ab): A (x) 10, B (x, p) 5, C (x, y, z) 10; X 15 (x) on 2027-02-01; unrestricted receipt RC on
    2027-02-15; P 10 (p) on 2027-03-01. Both tested rules drain B for X, so P needs RC >= 10; a split (X from A 10 + C 5) leaves B 5, so
    RC >= 5 pays P. The inverse search said THRESHOLD_FOUND 10 (5..9 'does not meet'); the smallest amount depends on the allocation."""

    def plan(self):
        return _plan([("a", 10, ["x"]), ("b", 5, ["x", "p"]), ("c", 10, ["x", "y", "z"])], [("X", 15, "x", "2027-02-01"), ("P", 10, "p", "2027-03-01")],
                     receipts=[("RC", 0, "ops", "ANY", "2027-02-15")])

    def test_reference(self):
        for v, want in ((4, 1), (5, 0), (9, 0), (10, 0)):
            self.assertEqual(brute([("a", 10, ["x"]), ("b", 5, ["x", "p"]), ("c", 10, ["x", "y", "z"]), ("ops", 0, "ANY")], [("X", 15, "x", "2027-02-01"), ("P", 10, "p", "2027-03-01")],
                                   receipts=[("RC", v, "ops", "ANY", "2027-02-15")]), want, v)

    def test_no_threshold_above_a_split_answer(self):
        from v9.delta import finverse as I
        res = I.inverse(self.plan(), "RC", 0, 12, 20, target="P")
        self.assertNotEqual(res["outcome"], "THRESHOLD_FOUND")
        self.assertEqual((res["outcome"], res["reason"]), ("INVALID_CANDIDATE", "CANDIDATE_UNDECIDABLE"))
        self.assertEqual([t["status"] for t in res["tested"]], ["DOES_NOT_MEET"] * 5 + ["INVALID"])      # 0..4 proven short (5 + v < 10), 5 not decided
        self.assertIn("PAYABLE_BY_A_SPLIT", res["tested"][-1]["why"])


if __name__ == "__main__":
    unittest.main()
