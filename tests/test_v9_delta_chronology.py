"""One availability rule: a derived value is never public before its latest input; as-of sets exclude it and anything
built on it until then; corrections are new versions (old kept); future-dated terms stay representable; replays no-op."""
import tempfile
import unittest

from v9.delta import chronology as ch
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore

T = lambda d: {"label": f"POINT:{d}", "type": "POINT", "start": None, "end": d}


def fact(fid, value, avail, *, src="s:q", derived=None, period="2026-06-30", obs="2026-10-29T03:55:17Z", **kw):
    f = {"fact_id": fid, "entity": "TST", "metric": fid.split(":")[-1].split(".")[0], "period": T(period), "epistemic": "DERIVED" if derived else "OBSERVED", "value": value,
         "unit": "USD_million", "currency": "USD", "source_id": src, "source_version": 1, "locator": {"quote": fid}, "available_at": avail, "observed_at": obs}
    if derived:
        f["derived_from"] = derived
    return f | kw


SRC = [{"source_id": "s:q", "published_at": None, "published_at_status": "UNKNOWN", "notes": "10-Q; filed 2026-08-04", "available_as_of": "2026-10-29T03:55:17Z"},
       {"source_id": "s:8k", "published_at": "2026-10-16T21:26:24Z", "published_at_status": "OBSERVED", "notes": "8-K", "available_as_of": "2026-10-29T03:49:09Z"}]


class Chronology(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.s = DeltaStore(self.tmp.name + "/l")
        self.s.put("Fact", fact("f:TST:principal", "1733", "2026-08-04T00:00:00Z"), op_id="chrono:test:p")
        self.s.put("Fact", fact("f:TST:residual", "6.6", "2026-10-16T21:26:24Z", src="s:8k", period="2026-10-16"), op_id="chrono:test:r")
        self.s.put("Fact", fact("f:TST:maturity", None, "2026-10-16T21:26:24Z", src="s:8k", period="2032-11-01", epistemic="UNKNOWN"), op_id="chrono:test:m")

    def tearDown(self):
        self.tmp.cleanup()

    def test_store_refuses_derived_value_dated_before_its_inputs(self):
        with self.assertRaises(DeltaRefusal) as cm:
            self.s.put("Fact", fact("f:TST:coupon", "123.5", "2026-08-04T00:00:00Z", derived=["f:TST:principal", "f:TST:residual"]), op_id="chrono:test:c1")
        self.assertEqual(cm.exception.code, "DERIVED_BEFORE_INPUTS"); self.assertIn("f:TST:residual", str(cm.exception))

    def test_as_of_sets_and_correction_chain(self):
        facts = self.s.records("Fact")
        bad = fact("f:TST:coupon", "123.5", "2026-08-04T00:00:00Z", derived=["f:TST:principal", "f:TST:residual"])        # a legacy record written before the guard
        allf = facts + [dict(bad, kind="Fact")]
        self.assertEqual([v["binding_input"] for v in ch.violations(allf, SRC)], ["f:TST:residual"])
        aug = {f["fact_id"] for f in ch.eligible(allf, "2026-08-05T23:59:59Z", SRC)}
        self.assertEqual(aug, {"f:TST:principal"})                                    # neither the legacy record nor the residual
        # R03-52 xr (L-CHRONO-CONSISTENCY): on its own day a DATE-precision fact is not established (time unknown; owner rule G6 open)
        self.assertEqual({f["fact_id"] for f in ch.eligible(allf, "2026-08-04T23:59:59Z", SRC)}, set())
        self.assertEqual([x["fact_id"] for x in ch.same_day_unknown(allf, "2026-08-04T23:59:59Z", SRC)], ["f:TST:principal"])
        self.assertNotIn("f:TST:principal", {f["fact_id"] for f in ch.eligible(allf, "2026-08-04T12:00:00Z", SRC)})   # DATE precision: end of day
        good = dict(bad, fact_id="f:TST:coupon:r2", available_at="2026-10-16T21:26:24Z", supersedes="f:TST:coupon", supersede_reason="availability correction", observed_at="2026-10-30T05:00:00Z")
        allf2 = allf + [dict(good, kind="Fact")]
        self.assertEqual(ch.violations(allf2, SRC), [])
        before = {f["fact_id"] for f in ch.eligible(allf2, "2026-10-16T21:26:23Z", SRC)}; after = {f["fact_id"] for f in ch.eligible(allf2, "2026-10-16T21:26:24Z", SRC)}
        self.assertNotIn("f:TST:coupon:r2", before); self.assertIn("f:TST:coupon:r2", after); self.assertNotIn("f:TST:coupon", after)   # old kept in the journal, not current
        self.assertIn("f:TST:maturity", after)                                        # a 2032 maturity known on 16 Oct is eligible then

    def test_missing_input_is_ineligible_and_replay_is_a_noop(self):
        e = ch.effective({"x": fact("x", "1", "2026-10-20T00:00:00Z", derived=["nope"])}, "x")
        self.assertIsNone(e["available"]); self.assertEqual(e["missing"], ["nope"])
        ok = fact("f:TST:coupon", "123.5", "2026-10-16T21:26:24Z", derived=["f:TST:principal", "f:TST:residual"], src="s:8k")
        self.assertFalse(self.s.put("Fact", ok, op_id="chrono:test:c2")[1]); self.assertTrue(self.s.put("Fact", ok, op_id="chrono:test:c2")[1])

    def test_source_availability_meanings(self):
        self.assertEqual(ch.source_available(SRC[0]), ("2026-08-04T23:59:59Z", "DATE")); self.assertEqual(ch.source_available(SRC[1]), ("2026-10-16T21:26:24Z", "TIMESTAMP"))


if __name__ == "__main__":
    unittest.main()


class Retrieved(unittest.TestCase):
    def test_newly_retrieved_document_counts_from_publication_not_retrieval(self):
        src = [{"source_id": "s:ind", "published_at": "2026-08-24T21:07:32Z", "published_at_status": "OBSERVED", "notes": "6-K exhibit", "available_as_of": "2026-10-30T04:59:26Z"}]
        f = fact("f:TST:accretion", None, "2026-08-24T21:07:32Z", src="s:ind", period="2034-02-15", observed="2026-10-30T04:59:26Z", epistemic="UNKNOWN") if False else \
            {"fact_id": "f:TST:accretion", "entity": "TST", "metric": "terms", "period": T("2034-02-15"), "epistemic": "UNKNOWN", "value": None, "unit": "count", "currency": None, "source_id": "s:ind",
             "source_version": 1, "locator": {"quote": "x"}, "available_at": "2026-08-24T21:07:32Z", "observed_at": "2026-10-30T04:59:26Z", "kind": "Fact"}
        self.assertEqual(ch.source_available(src[0]), ("2026-08-24T21:07:32Z", "TIMESTAMP"))
        self.assertEqual([x["fact_id"] for x in ch.eligible([f], "2026-08-24T21:07:32Z", src)], ["f:TST:accretion"])
        self.assertEqual(ch.eligible([f], "2026-08-04T23:59:59Z", src), [])          # a retrospective August view excludes it, although it was retrieved later
