import unittest

from v9.delta import peers


def f(tk, metric="capex_ppe_payments", t="H", s="2026-01-01", e="2026-06-30", unit="USD_million", concept="us-gaap:PaymentsToAcquirePropertyPlantAndEquipment", v="1"):
    return {"fact_id": f"fact:{tk}", "metric": metric, "period": {"type": t, "start": s, "end": e, "label": f"{t}:{s}..{e}"}, "unit": unit, "currency": "USD", "value": v, "locator": {"xbrl_concept": concept}}


class Peers(unittest.TestCase):
    def test_only_identical_keys_compare(self):
        r = peers.table("capex", {"AAA": f("AAA", v="5"), "BBB": f("BBB", v="9"), "CCC": f("CCC", t="FY", s="2025-01-01", e="2025-12-31"), "DDD": f("DDD", concept="ifrs-full:X"), "EEE": None})
        st = {x["ticker"]: x["status"] for x in r["rows"]}
        self.assertEqual(st, {"AAA": "COMPARABLE", "BBB": "COMPARABLE", "CCC": "NOT_COMPARABLE", "DDD": "NOT_COMPARABLE", "EEE": "NO_FACT"})
        self.assertIn("period type", r["rows"][2]["reason"]); self.assertIn("accounting basis", r["rows"][3]["reason"]); self.assertIsNone(r["rows"][2]["value"])
        self.assertEqual([x["ticker"] for x in r["rows"]], ["AAA", "BBB", "CCC", "DDD", "EEE"]); self.assertEqual(r["ranking"], "NONE")


if __name__ == "__main__":
    unittest.main()
