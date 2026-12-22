"""R03-44 yf — order §15 research priority on a project's source questions. Worker check (Claude), not independent. FICTIONAL calendar.
Expected values: evidence yf/EXPECTED/EXPECTED_PRIORITY.json, written by expected_priority.py (independent arithmetic, no product import)
before this test ran.
Covers: future financing, debt maturity, eligible cash, dilution, missing FX direction, company-to-ETF exposure, uncertain source dates,
conflicting disclosures. Ranking is by effect on the conclusion (category, then a fact that flips it alone before one that flips it only
with others), never by insertion order or by how many fields are missing. Each ranked question shows which value flips it (one change at a
time from the current reading); facts that must be resolved together are listed in either direction (two adverse facts that only fail
together were not listed on cb0937ea); a margin-only question is no longer described as 'cannot repair the earlier failure' when nothing fails."""
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, paycal as PC, practice as PRA, project_view2 as PV2, research as R, rproject as P, workplan as WP

EXP = {"category": {"t1": "NOT_ANALYSED", "t2": "NOT_ANALYSED", "t3": "NO_MODELED_EFFECT", "t4": "MARGIN_ONLY", "t5": "CAN_CHANGE_RESULT", "t6": "CAN_CHANGE_RESULT",
                    "t7": "CAN_CHANGE_RESULT", "t8": "CAN_CHANGE_RESULT", "t9": "CAN_CHANGE_RESULT", "t10": "CAN_CHANGE_RESULT"},
       "adverse": [["t5", "t8"]], "display": ["t9", "t10", "t5", "t6", "t7", "t8", "t4", "t3", "t1", "t2"],
       "alone": {"t3": ("HOLDS", "30"), "t4": ("HOLDS", "30"), "t5": ("HOLDS", "10"), "t6": ("HOLDS", "80"), "t7": ("HOLDS", "60"), "t8": ("HOLDS", "12"), "t9": ("FAILS", "-20"), "t10": ("FAILS", "-20")}}
TASKS = [("Dilution: shares issued under the option plan", "Proxy circular, equity plan note", "per-share conclusions (not the cash condition)", None),
         ("Company-to-ETF exposure weight", "Fund holdings file", "ETF exposure (not the cash condition)", None),
         ("Uncertain date of the later receipt", "Customer contract", "end balance", ("jun30", "late", "date", "2027-06-30")),
         ("Size of the later receipt", "Customer contract", "end balance", ("l20", "late", "amount", "20")),
         ("Conflicting disclosures of the note amount", "Indenture, quarterly report note 7", "note payment", ("c140", "note", "amount", "140")),
         ("Future financing", "Financing agreement", "note payment", ("f50", "fin", "amount", "50")),
         ("Eligible cash: escrow released to the operating account", "Escrow agreement", "note payment", ("elig", "esc", "account", "unrestricted")),
         ("Missing FX direction (EUR 40 at 1.25)", "Rate source with its quotation", "note payment", ("div", "fx", "amount", "32")),
         ("Uncertain source date of the FX receipt", "Dated payment notice", "note payment", ("apr15", "fx", "date", "2027-04-15")),
         ("Debt maturity date", "Indenture", "note payment", ("jan15", "note", "date", "2027-01-15"))]


def calendar():
    acc = [{"key": "unrestricted", "opening": "100", "allowed_uses": ["debt"], "restriction_basis": "IMPLEMENTATION_LIMIT"},
           {"key": "restricted", "opening": "0", "allowed_uses": ["capex"], "restriction_basis": "IMPLEMENTATION_LIMIT"}]
    rc = lambda i, d, amt, ac: {"id": i, "kind": "receipt", "date": d, "amount": amt, "account": ac, "label": i, "status": "ASSUMED"}  # noqa: E731
    return {"schema": PC.SCHEMA, "label": "FICTIONAL R03-44 priority", "fictional": True, "currency": "USD", "unit": "USD millions", "accounts": acc,
            "items": [{"id": "note", "kind": "payment", "date": "2027-03-31", "amount": "120", "use": "debt", "label": "Note payment", "status": "DISCLOSED"},
                      rc("fin", "2027-02-15", "0", "unrestricted"), rc("esc", "2027-01-31", "30", "restricted"), rc("fx", "2027-02-28", "50", "unrestricted"), rc("late", "2027-06-01", "10", "unrestricted")]}


def plan_body():
    p = WP.blank("PJ-x", None)
    for field, doc, aff, alt in TASKS:
        alts = [{"id": alt[0], "label": alt[0], "changes": [{"item": alt[1], "field": alt[2], "value": alt[3]}]}] if alt else []
        p = WP.add_task(p, field=field, document=doc, affects=aff, alternatives=alts)
    return p


class Priority(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PRA.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"]); self.st = R.ResearchStore(self.d.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_engine_categories_and_facts_to_resolve_together(self):
        ev = WP.evaluate(calendar(), plan_body()["tasks"])
        self.assertEqual({q["id"]: q["category"] for q in ev["questions"]}, EXP["category"]); self.assertEqual(ev["assignments_tested"], 256)
        self.assertEqual([sorted(i["tasks"]) for i in ev["interactions"]], EXP["adverse"])          # cb0937ea: [] (only failing-to-holding pairs were looked for)
        i = ev["interactions"][0]; self.assertEqual((i["base_margin"], i["a_alone"], i["b_alone"], i["both"]), ("30", "10", "12", "-8"))

    def test_page_ranks_by_effect_and_shows_the_flipping_value(self):
        proj = P.create(self.d, name="FICTIONAL priority", question="Can the note be paid?")
        cal = PC.save(self.d, calendar(), project=proj["id"]); proj = P.add_member(self.d, proj, {"kind": "SCHEDULE", "id": cal["id"], "rev": cal["revision"], "label": "cal"})
        body = plan_body(); body["project"] = proj["id"]
        body = dict(body, evaluation=WP.evaluate(calendar(), body["tasks"]), calendar={"id": cal["id"], "rev": cal["revision"]})
        wp = WP.save(self.d, body, name="plan"); P.add_member(self.d, P.get(self.d, proj["id"]), {"kind": "WORKPLAN", "id": wp["id"], "rev": None, "label": "plan"})
        for lang in ("en", "fr"):
            b = PV2.v_plan(self.d, lang, {"pid": [proj["id"]]}, "x"); html = b.decode() if isinstance(b, bytes) else b
            self.assertEqual(re.findall(r'data-rank="\d+" data-task="(t\d+)"', html), EXP["display"])                         # cb0937ea: insertion order, no rank
            for tid, (st_, m) in EXP["alone"].items():
                self.assertIn(f'data-alone-task="{tid}" data-alone-status="{st_}" data-alone-margin="{m}"', html)
            self.assertIn('data-together="t5 t8"', html)
            t4 = html.split('data-task="t4"')[1].split("</tr>")[0]
            self.assertNotIn("earlier failure", t4); self.assertNotIn("échec antérieur", t4)
            self.assertIn('data-witness-task="t6"', html)                                                                   # a joint-only fact names one combination where it flips


if __name__ == "__main__":
    unittest.main()
