"""R03-48 wf round 2 (IR43-S6-03; owner choice SAMEDAY-PER-SCENARIO open): opt-in read-only per-scenario same-day reading
(yuclaw.sameday-per-scenario-reading/1). Expected values are hand arithmetic below. The engine result, its digest and the page's
read_states are unchanged. NEW: v9.delta.sameday does not exist on 1b16cc9e (evidence wf/before_1b16cc9e_sameday.txt). Worker check (Claude)."""
import copy
import html as _html
import re
import unittest

from v9.delta import fcontrol as FC, fplan as F
from test_v10_r0344_yc_cash_answers import SAMEDAY, acct, cal, pay

N = lambda s: re.sub(r"\s+", " ", _html.unescape(s))  # noqa: E731


def load():
    from v9.delta import sameday as SD
    return SD


class ReceiptsFirstDayPaid(unittest.TestCase):
    """opening 25, receipt 20, PA 20 and PB 20 on one day. Payments first: 25 pays one in full and 5 of the other (day short 40 - 25 = 15),
    which one depends on priority. Receipts first: 25 + 20 = 45 >= 40, both paid in every priority order."""

    def setUp(self):
        self.p = F.migrate_legacy(copy.deepcopy(SAMEDAY), []); self.res = F.run(copy.deepcopy(self.p))

    def test_per_scenario_rows(self):
        SD = load(); d0 = self.res["result_digest"]; r = SD.reading(self.p, self.res)
        pf = next(s for s in r["scenarios"] if s["name"].startswith("PAYMENTS_FIRST")); rf = next(s for s in r["scenarios"] if s["name"].startswith("RECEIPTS_FIRST"))
        self.assertEqual(pf["states"], {"PA": "DAY_SHORTFALL_PRIORITY_UNKNOWN", "PB": "DAY_SHORTFALL_PRIORITY_UNKNOWN"})
        self.assertEqual(pf["groups"][0]["day_shortfall_listed_order"], str(40 - 25))
        self.assertEqual(rf["states"], {"PA": "PAID", "PB": "PAID"}); self.assertEqual(rf["groups"][0]["varying_payments"], [])
        self.assertEqual(rf["engine_states"], {"PA": "DAY_SHORTFALL_PRIORITY_UNKNOWN", "PB": "DAY_SHORTFALL_PRIORITY_UNKNOWN"})   # the engine's first-scenario label
        self.assertEqual(r["states"], {"PA": "ORDER_DEPENDENT", "PB": "ORDER_DEPENDENT"})
        self.assertEqual(r["states"], FC.read_states(self.res, self.p))                                                       # agrees with the page's reading
        self.assertEqual(F.run(copy.deepcopy(self.p))["result_digest"], d0)

    def test_en_fr(self):
        SD = load(); r = SD.reading(self.p, self.res)
        en, fr = N(SD.html(r, "en", esc=_html.escape)), N(SD.html(r, "fr", esc=_html.escape))
        self.assertIn('data-sameday-per-scenario="2"', en)
        self.assertIn("In RECEIPTS_FIRST/NARROWEST_FIRST, payment PA reads paid in full; the recorded result labels it short on the day, priority not stated.", en)
        self.assertIn("le paiement PA se lit payé en totalité ; le résultat enregistré l’étiquette insuffisant ce jour-là, priorité non indiquée.", fr)


class WidestFirstPriority(unittest.TestCase):
    """ops 20 (debt, rent), dbt 20 (debt only); PD 20 (debt) and PR 20 (rent) on one day, no receipts. Narrowest first: PD from dbt, PR from
    ops: both paid. Widest first: PD first takes ops 20, PR (rent: ops only) gets 0; PR first takes ops, PD takes dbt: both paid. So in the
    widest-first scenarios PR's result depends on the unstated priority; the engine, labelling from the first (narrowest) scenario, states it
    plainly short there."""

    def test_short_row_becomes_priority_unknown(self):
        SD = load()
        p = F.migrate_legacy(cal([acct("ops", "20", ["debt", "rent"]), acct("dbt", "20", ["debt"])], [pay("PD", "20", "2027-01-10"), dict(pay("PR", "20", "2027-01-10"), use="rent")]), [])
        res = F.run(copy.deepcopy(p)); r = SD.reading(p, res)
        rows = {(x["scenario"], x["payment"]): (x["engine"], x["per_scenario"]) for x in r["changed_scenario_rows"]}
        self.assertEqual(rows, {("PAYMENTS_FIRST/WIDEST_FIRST", "PR"): ("SHORT_WHEN_DUE", "DAY_SHORTFALL_PRIORITY_UNKNOWN"),
                                ("RECEIPTS_FIRST/WIDEST_FIRST", "PR"): ("SHORT_WHEN_DUE", "DAY_SHORTFALL_PRIORITY_UNKNOWN")})
        self.assertEqual(r["states"], {"PD": "PAID", "PR": "ORDER_DEPENDENT"}); self.assertEqual(r["changed_states"], {})


class Boundaries(unittest.TestCase):
    def test_short_in_every_order_unchanged(self):
        SD = load(); c2 = copy.deepcopy(SAMEDAY); c2["accounts"][0]["opening"] = "5"                                         # 5 + 20 = 25 < 40 in both orders
        p = F.migrate_legacy(c2, []); res = F.run(copy.deepcopy(p)); r = SD.reading(p, res)
        self.assertEqual(r["states"], res["obligation_states"]); self.assertEqual(r["changed_scenario_rows"], [])
        self.assertEqual(SD.html(r, "en", esc=_html.escape).count("<li"), 0)

    def test_not_read(self):
        SD = load(); r = SD.reading(F.fixture("K01"))                                                                        # a semantics/1 plan keeps its recorded rules
        self.assertEqual((r["state"], r["reason"]), ("NOT_READ", "SEMANTICS_1")); self.assertEqual(SD.html(r, "en", esc=_html.escape), "")


if __name__ == "__main__":
    unittest.main()
