"""The future-time guard applies to completed actions only; contractual and economic future dates stay valid."""
import pathlib
import tempfile
import unittest

from v9.delta import fixtures, proposal as prop
from v9.delta.contracts import DeltaRefusal, MONEY_UNIT
from v9.delta.store import DeltaStore


class TimeScope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(self.tmp.name); (root / "out").mkdir()
        fixtures.run(str(root / "ws"), str(root / "out")); self.st = DeltaStore(root / "ws", create=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_future_contractual_and_economic_dates_are_valid(self):
        f = fixtures._fact("f:mat2032", "notes_maturity", "FY2032", "850", MONEY_UNIT, "src:base", "mature on November 1, 2032")
        f["period"] = {"label": "POINT:2032-11-01", "type": "POINT", "start": None, "end": "2032-11-01"}
        self.st.put("Fact", f, op_id="t:time:mat2032")                                                    # contractual maturity in the future
        o = {"obligation_id": "obl:future", "entity": "FICT", "counterparty": "Holders", "payer": "FICT", "payee": "Holders", "obligation_kind": "CONVERTIBLE", "stage": "CONTRACT", "unit": MONEY_UNIT,
             "currency": "USD", "amounts": {"drawn_or_recognized": {"value": "850", "epistemic": "OBSERVED"}}, "dates": {"start": "2026-10-16", "end": None, "maturity": "2032-11-01"},
             "source_id": "src:base", "locator": {"quote": "x"}, "available_at": fixtures.T0, "observed_at": fixtures.T0}
        self.st.put("Obligation", o, op_id="t:time:obl:future")                                            # future maturity date accepted
        g = fixtures._fact("f:rfs", "dc_ready_for_service_planned", "Q3 2027", None, "MW", "src:base", "Q3 2027"); g["epistemic"] = "UNKNOWN"
        g["period"] = {"label": "POINT:2027-09-30", "type": "POINT", "start": None, "end": "2027-09-30"}
        self.st.put("Fact", g, op_id="t:time:rfs2027")                                                     # announced future service date accepted

    def test_future_completed_action_times_are_refused(self):
        for field in ("observed_at",):
            f = fixtures._fact("f:x", "capex", "FY2028", "1", MONEY_UNIT, "src:base", "x"); f[field] = "2099-01-01T00:00:00Z"
            with self.assertRaisesRegex(DeltaRefusal, "FUTURE_TIMESTAMP"):
                self.st.put("Fact", f, op_id="t:time:obsfut")
        w = {"withdrawal_id": "w:fut", "proposal_id": "prop:dividend", "reason": "x", "withdrawn_by_role": "DRAFTER", "withdrawn_at": "2099-01-01T00:00:00Z"}
        with self.assertRaisesRegex(DeltaRefusal, "FUTURE_TIMESTAMP"):
            self.st.put("ProposalWithdrawal", w, op_id="t:time:wfut")

    def test_withdrawal_is_not_a_review_and_blocks_approval(self):
        self.st.put("ProposalWithdrawal", {"withdrawal_id": "w1", "proposal_id": "prop:dividend:rebased", "superseded_by": "prop:x", "reason": "superseded draft", "withdrawn_by_role": "DRAFTER",
                                           "withdrawn_at": fixtures.T0}, op_id="t:time:withdraw1")
        self.assertEqual(prop.state(self.st, "prop:dividend:rebased")["state"], "WITHDRAWN")
        self.assertEqual([d for d in self.st.records("ReviewDecision") if d["proposal_id"] == "prop:dividend:rebased"], [])
        with self.assertRaisesRegex(DeltaRefusal, "WITHDRAWN"):
            prop.review(self.st, proposal_id="prop:dividend:rebased", decision_id="dw", reviewer_label="o", decision="approve", reason="r", op_id="t:time:dec:w")


if __name__ == "__main__":
    unittest.main()
