"""R03-11 W3: the 40/70/30/50/80 fixture and its release variants, restated here by hand; the engine trace must reconcile to
the engine and preserve CIFR's unknown prerequisites."""
import json
import pathlib
import tempfile
import unittest

import pytest

from v9.delta import cashtrace as CT, desk as K, thesis as T, thesis_fixtures as FX, trace_view as TV3
from v9.delta.contracts import DeltaRefusal

try:
    import xn_synthetic_fixtures as X
except ImportError:
    from tests import xn_synthetic_fixtures as X



def _r(v): return CT.ledger(CT.fixture(v))


def test_mandatory_fixture_base_gap_and_aggregate():
    r = _r("base"); b = r["base"]
    assert r["status"] == "FAILS" and b["first_unmet"]["id"] == "corp-debt" and b["first_unmet"]["shortfall"] == "10"
    assert b["end_balances"] == {"unrestricted": "0", "project_cash": "20"} and b["aggregate_end"] == "10" and b["end_total"] == "20"
    assert all(D_(v) >= 0 for row in b["rows"] for v in row["balances_after"].values())          # no funded negative balance is portrayed


def D_(v):
    from decimal import Decimal
    return Decimal(v)


def test_timely_late_unknown_release_differ():
    t, l, u = _r("timely"), _r("late"), _r("unknown")
    assert t["status"] == "HOLDS" and t["base"]["end_balances"] == {"unrestricted": "10", "project_cash": "0"}
    assert l["status"] == "FAILS" and l["base"]["first_unmet"]["shortfall"] == "10" and l["base"]["first_unmet"]["id"] == "corp-debt"
    assert u["status"] == "UNKNOWN_DEPENDS_ON_PREREQUISITE"
    assert {tuple(r_["unknown_included"]): r_["status"] for r_ in u["runs"]} == {(): "FAILS", ("release",): "HOLDS"}


def test_transfer_conserves_total_cash_and_is_paired():
    b = _r("timely")["base"]; row = next(x for x in b["rows"] if x["id"] == "release")
    assert sorted(float(m["delta"]) for m in row["movements"]) == [-20, 20]
    i = b["rows"].index(row); before = b["rows"][i - 1]["total_cash_after"]; assert row["total_cash_after"] == before


def test_transfer_cannot_move_more_than_balance_and_one_dollar_pays_once():
    lg = CT.fixture("timely"); lg["events"][-1]["amount"] = "200"
    b = CT.ledger(lg)["base"]; row = next(x for x in b["rows"] if x["id"] == "release"); assert row["transfer_moved"] == "70" and row["transfer_short"] == "130"
    assert sum(float(v) for v in b["end_balances"].values()) == sum(float(a["opening"]) for a in lg["accounts"]) + 30 - sum(float(r["paid"]) for r in b["rows"] if r["kind"] == "payment")


def test_binding_restriction_versus_hypothetical_policy_are_labelled_differently():
    a, b = _r("binding"), _r("hypothetical_policy")
    assert next(x for x in a["restrictions"] if x["account"] == "project_cash")["basis"] == "CONTRACT" and a["base"]["first_unmet"]["shortfall"] == "10"
    assert next(x for x in b["restrictions"] if x["account"] == "project_cash")["basis"] == "SCENARIO_POLICY" and b["status"] == "HOLDS"
    al = a["allocation"]; assert al["status"] == "ANALYSED" and al["tested_allocations"] == 4 and al["depends_on_policy"] is True
    listed = {"2026-07-01": ["project", "corp-debt"]}
    p_first = next(r for r in al["rows"] if r["policy"]["project"][0] == "project_cash" and r["sequence"] == listed); u_first = next(r for r in al["rows"] if r["policy"]["project"][0] == "unrestricted" and r["sequence"] == listed)
    assert p_first["first_unmet"]["shortfall"] == "10" and u_first["first_unmet"]["shortfall"] == "60"       # hand-checked: 40+30−50=20 left, 80−20=60 short


def test_same_day_order_is_not_silently_favourable():
    r = CT.ledger(CT.same_day_fixture()); assert r["status"] == "DEPENDS_ON_SAME_DAY_ORDER"
    pay_first = next(x for x in r["runs"] if x["order"] == "PAYMENTS_FIRST"); rec_first = next(x for x in r["runs"] if x["order"] == "RECEIPTS_FIRST")
    assert pay_first["status"] == "FAILS" and pay_first["first_unmet"]["shortfall"] == "20" and rec_first["status"] == "HOLDS"
    lg = CT.same_day_fixture(); lg["events"][0]["after"] = ["payment"]; lg["same_day_order"] = "RECEIPTS_FIRST"
    r2 = CT.ledger(lg); assert r2["status"] == "FAILS" and r2["orders_tested"] == ["RECEIPTS_FIRST"]              # a source-stated order is respected even against the tested order


def test_bad_inputs_refused():
    lg = CT.fixture("base"); lg["events"][0]["amount"] = None
    with pytest.raises(DeltaRefusal):
        CT.ledger(lg)
    lg = CT.fixture("unknown"); del lg["events"][-1]["assumed_date"]
    with pytest.raises(DeltaRefusal) as ei:
        CT.ledger(lg)
    assert "assumed date" in str(ei.value)
    lg = CT.fixture("base"); lg["unit"] = None
    with pytest.raises(DeltaRefusal):
        CT.ledger(lg)


def test_engine_trace_reconciles_on_a_restricted_fixture():
    c = FX.fixture_case(two_periods=True); s = FX.fixture_spec(c); s["spec_digest"] = T.spec_digest(s)
    tr = CT.trace_engine(s, c)
    assert tr["cross_check"] == "PASS" and tr["first_unmet"]["state"] == "UNMET" and tr["first_unmet"]["period"] == "P2" and tr["first_unmet"]["margin"] == "-140"          # hand: P1 120+100−(180−140)−150=30, project balance 200−140=60; P2 project pays only 60, so 30+100−(180−60)−150=−140
    assert CT.replay_engine(s, c, dict(tr, assumptions=None))["status"] == "REPRODUCED"
    bad = dict(tr, assumptions=None, trace_digest="x"); assert CT.replay_engine(s, c, bad)["status"] == "NOT_REPRODUCED"


class SyntheticCasesReconcileAndKeepUnknowns(unittest.TestCase):
    """R03-43 follow-up: was test_real_cases_reconcile_and_keep_cifr_unknowns over six real theses. The same behaviour on
    fictional stand-ins: the two practice theses (CAD and USD, read back from a thesis store like the real ones), a gated
    restricted case whose release prerequisite is UNKNOWN (CIFR-T1-hold's shape) and the same case with a dated holder put
    (CIFR-T1-put's shape). The real condition id (BP-NPA-CONSTR) and put date (2030-11-01) are real-record facts; the
    stand-ins assert the fictional ones, which is the same check."""

    def _check(self, s, c):
        tr = CT.trace_engine(s, c); self.assertEqual((tr["cross_check"], tr["mismatches"]), ("PASS", [])); self.assertTrue(tr["periods"])
        json.dumps(tr)
        return tr

    def test_practice_theses_from_a_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            from v9.delta import practice as PR
            PR.init(pathlib.Path(tmp) / "w"); st = T.ThesisStore(pathlib.Path(tmp) / "w/desk/theses")
            for tid in ("ZZNR-T1", "ZZCP-T1"):
                s = st.get(tid)["spec"]; tr = self._check(s, st.case(s["case"]["digest"])); self.assertEqual((tr["unknown_prerequisites"], tr["prerequisites"]), ([], []), tid)

    def test_gated_release_keeps_its_unknown_prerequisite(self):
        c, s = X.gated_case(); tr = self._check(s, c)
        self.assertTrue(tr["unknown_prerequisites"]); self.assertTrue(any(p["condition"] == X.COND for p in tr["prerequisites"]))
        self.assertEqual(tr["unknown_prerequisites"], [{"condition": X.COND, "account": "project", "prerequisite": "P-notice"}])

    def test_gated_release_with_put_keeps_the_put_date_visible(self):
        c, s = X.gated_case(put=True); tr = self._check(s, c)
        self.assertTrue(tr["unknown_prerequisites"]); self.assertTrue(any(p["condition"] == X.COND for p in tr["prerequisites"]))
        self.assertTrue(any(d["date"] == X.PUT_DATE for d in tr["dated_payments"]))                 # the dated put obligation stays visible


def test_pages_render_in_both_languages():
    for v, w_ in (("base", "short by"), ("timely", "All payments funded"), ("unknown", "Unknown"), ("late", "short by")):
        h = TV3.v_fixture("en", {"fixture": [v]}).decode(); assert w_ in h and "FICTIONAL" in h and "<table" in h
    h = TV3.v_fixture("fr", {"fixture": ["base"]}).decode(); assert "FICTIF" in h and "manque" in h and "pas un test" in h.replace("n'est", "")
