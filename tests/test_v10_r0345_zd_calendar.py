"""R03-45 zd (order §12) — the first unmet payment on the payment-calendar page: date, required amount, cash that may pay it when due,
shortfall, the controlling restriction and the chronology of the eligible cash. Worker check (Claude), not independent.

Expected values were written first (fractions.Fraction, no product import): evidence_r0345_*/zd/EXPECTED/expected_r0345_zd.py, group FU:
ops 30 (debt, opex), proj 200 (capex only, CONTRACT); +20 on 2027-02-15, opex 15 on 2027-03-01, capex 50 on 2027-03-15, debt 40 on 2027-03-31
-> DEBT required 40, eligible available 35, paid 35, short 5; proj holds 150 that may not pay debt; ops 30 -> 50 -> 35 -> 0.
On 85da5e77 the page shows only 'First payment that fails: Debt service, 2027-03-31. Shortfall: 5' and a 'Balance after' column of 150
on the same row (total cash including the restricted account); paycal has no first_unmet (evidence observed/tests_calendar_on_base_85da5e77.txt).
FICTIONAL data only (temp dirs)."""
import copy
import pathlib
import tempfile
import unittest

from v9.delta import paycal as PC

NB = " "


def acc(key, opening, uses, basis="IMPLEMENTATION_LIMIT"):
    return {"key": key, "opening": opening, "allowed_uses": uses, "restriction_basis": basis}


FU = {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL zd first unmet",
      "accounts": [acc("ops", "30", ["debt", "opex"]), acc("proj", "200", ["capex"], "CONTRACT")],
      "items": [{"id": "RIN", "kind": "receipt", "status": "ASSUMED", "amount": "20", "account": "ops", "date": "2027-02-15", "label": "Operating inflow"},
                {"id": "OPX", "kind": "payment", "status": "ASSUMED", "amount": "15", "use": "opex", "date": "2027-03-01", "label": "Operating costs"},
                {"id": "CPX", "kind": "payment", "status": "ASSUMED", "amount": "50", "use": "capex", "date": "2027-03-15", "label": "Project capex"},
                {"id": "DEBT", "kind": "payment", "status": "ASSUMED", "amount": "40", "use": "debt", "date": "2027-03-31", "label": "Debt service"}]}
T08 = {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD millions", "fictional": True, "label": "FICTIONAL zd T08", "accounts": [acc("ops", "4", ["debt"])],
       "items": [{"id": "P10", "kind": "payment", "status": "ASSUMED", "amount": "10", "use": "debt", "date": "2027-01-06", "label": "P10"},
                 {"id": "R6", "kind": "receipt", "status": "ASSUMED", "amount": "6", "account": "ops", "date": "2027-01-06", "label": "R6"}]}


class FirstUnmet(unittest.TestCase):
    def test_library(self):
        fu = PC.first_unmet(copy.deepcopy(FU))
        self.assertEqual((fu["id"], fu["date"], fu["required"], fu["eligible_available"], fu["paid"], fu["shortfall"], fu["eligible_accounts"]),
                         ("DEBT", "2027-03-31", "40", "35", "35", "5", ["ops"]))
        self.assertEqual(fu["held_not_eligible"], [{"account": "proj", "amount": "150", "allowed_uses": ["capex"], "restriction_basis": "CONTRACT"}])
        self.assertEqual([(c["id"], c["change"], c["eligible_after"]) for c in fu["chronology"]], [(None, None, "30"), ("RIN", "20", "50"), ("OPX", "-15", "35"), ("DEBT", "-35", "0")])
        self.assertEqual(fu["other_orders"], {"RECEIPTS_FIRST": {"shortfall": "5"}})
        self.assertEqual(PC.run(copy.deepcopy(FU))["result"]["result_digest"], PC.run(copy.deepcopy(FU))["result"]["result_digest"])

    def test_none_when_every_payment_is_met(self):
        c = copy.deepcopy(FU); c["items"][3]["amount"] = "35"
        self.assertIsNone(PC.first_unmet(c))

    def test_same_day_dependency_named(self):
        fu = PC.first_unmet(copy.deepcopy(T08))
        self.assertEqual((fu["order"], fu["shortfall"], fu["other_orders"]), ("PAYMENTS_FIRST", "6", {"RECEIPTS_FIRST": {"shortfall": "0"}}))
        self.assertEqual(fu["held_not_eligible"], [])

    def test_calendar_page_en_fr(self):
        from v9.delta import desk as K, practice as PR, project_view2 as PV2, research as R, rproject as P
        with tempfile.TemporaryDirectory() as t:
            dk = K.Desk(PR.init(pathlib.Path(t) / "ws")["desk"]); st = R.ResearchStore(dk.root)
            pj = P.create(dk, name="first unmet (fictional)", question="q", cutoff="2026-12-31")
            c = PC.save(dk, copy.deepcopy(FU), name="cal-fu", project=pj["id"])
            P.add_member(dk, st.get(pj["id"]), {"kind": "SCHEDULE", "id": c["id"], "rev": c["revision"], "label": "cal-fu"})
            want = {"en": ["Why it is not met:", "Debt service (debt) on 2027-03-31: required 40; cash that may pay it when due 35 (ops); paid 35; short 5.",
                           "Controlling restriction: proj holds 150 that may not pay debt (it may pay: capex; basis: contract).",
                           "In the other tested order (receipts before payments) it is short 5.", "How the cash that may pay it reached that point (payments before receipts)",
                           "Total cash after (all accounts, restricted included)"],
                    "fr": ["Pourquoi il n’est pas couvert" + NB + ":", "Debt service (debt) le 2027-03-31" + NB + ": requis 40" + NB + "; trésorerie qui peut le payer à l’échéance 35 (ops)" + NB + "; payé 35" + NB + "; manque 5.",
                           "Restriction déterminante" + NB + ": proj détient 150 qui ne peut pas payer debt (usages permis" + NB + ": capex" + NB + "; base" + NB + ": contrat).",
                           "Dans l’autre ordre testé (encaissements avant paiements), le manque est de 5.", "Trésorerie totale après (tous les comptes, restreints compris)"]}
            for lang in ("en", "fr"):
                h = PV2.v_calendar(dk, lang, {"pid": [pj["id"]], "lang": [lang], "sc": [c["id"]]}, "x"); h = h.decode() if isinstance(h, bytes) else h
                import html as _h
                txt = _h.unescape(h)
                self.assertIn('data-first-unmet-explained="DEBT" data-eligible-available="35" data-shortfall="5"', h)
                self.assertIn('data-controlling-restriction="proj"', h)
                for w in want[lang]:
                    self.assertIn(w, txt, (lang, w))
                self.assertLess(h.index("data-first-unmet-explained"), h.index("data-cash-answer-kind"))


if __name__ == "__main__":
    unittest.main()
