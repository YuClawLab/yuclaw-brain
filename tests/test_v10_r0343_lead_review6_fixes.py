"""R03-43 lead: internal review set 6 (IR43-S6-01, IR43-S6-02). The migration preview states no per-payment unpaid amount and no day
shortfall for a payment whose state is priority-open in ANY tested order of the migrated draft (the engine's same-day row is built from its
first tested order only; its listed-order amounts are hidden by fplan.compare). FICTIONAL calendars, function level."""
import copy, re, unittest
from v9.delta import paycal as PC, fplan as F, funding_view as FV

BASE = {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL review6", "entity": "ZZ Example Co"}
def acc(k, o, uses=("debt",)): return {"key": k, "opening": o, "allowed_uses": list(uses), "restriction_basis": "IMPLEMENTATION_LIMIT"}
def pay(i, a, d, use="debt"): return {"id": i, "kind": "payment", "status": "ASSUMED", "amount": a, "use": use, "date": d, "label": i}
def rec(i, a, d, ac): return {"id": i, "kind": "receipt", "status": "ASSUMED", "amount": a, "account": ac, "date": d, "label": i}
CASES = {
    "G": dict(BASE, accounts=[acc("ops", "25")], items=[rec("R1", "5", "2027-01-10", "ops"), pay("PA", "20", "2027-01-10"), pay("PB", "20", "2027-01-10")]),
    "H": dict(BASE, accounts=[acc("ops", "25")], items=[rec("R1", "20", "2027-01-10", "ops"), pay("PA", "20", "2027-01-10"), pay("PB", "20", "2027-01-10")]),
    "J": dict(BASE, accounts=[acc("ops", "15", ("debt", "capex")), acc("res", "10", ("debt",))], items=[pay("PA", "20", "2027-01-10"), pay("PB", "10", "2027-01-10", "capex")]),
}


def draft_part(text):
    """Every 'draft …' clause of the payment-by-payment sentence (calendar clauses keep their own amounts)."""
    return re.findall(r"(?:draft|brouillon) ([^;.]*)", text)


class MigrationPreviewAmounts(unittest.TestCase):
    def test_no_day_shortfall_or_unpaid_amount_for_priority_open_payments(self):
        for name, cal in CASES.items():
            plan = F.migrate_legacy(copy.deepcopy(cal), [])
            a = FV.migration_answer(copy.deepcopy(cal), plan)
            for row in a["payments"]:
                d = row["draft"]
                if d["state"] in ("DAY_SHORTFALL_PRIORITY_UNKNOWN", "NOT_DETERMINED_ELIGIBILITY_UNKNOWN"):
                    self.assertEqual(d["unpaid"], [], (name, row)); self.assertNotIn("day_shortfall", d.get("day") or {}, (name, row))
            for lg in ("en", "fr"):
                html = re.sub("<[^>]+>", "", FV._migration_answer_html(lg, copy.deepcopy(cal), plan))
                self.assertNotRegex(html, r"short by|à court de", (name, lg))
                for clause in draft_part(html):
                    if "priority" in clause or "priorité" in clause:
                        self.assertNotRegex(clause, r"\d+ (?:or|ou) \d+", (name, lg, clause))

    def test_case_g_pb_is_not_stated_unpaid_in_the_draft(self):
        cal = CASES["G"]; plan = F.migrate_legacy(copy.deepcopy(cal), [])
        pb = next(r for r in FV.migration_answer(copy.deepcopy(cal), plan)["payments"] if r["id"] == "PB")
        self.assertEqual(pb["draft"]["state"], "DAY_SHORTFALL_PRIORITY_UNKNOWN"); self.assertEqual(pb["draft"]["unpaid"], [])


if __name__ == "__main__":
    unittest.main()
