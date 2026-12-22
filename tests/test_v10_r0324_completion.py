"""R03-24 section 5 completion defects found on the installed runtime (worker-authored; fictional fixtures only).

R0324-C01  the funding-workbook page listed only plans template 1 can carry and said nothing about the others: in a research-preparation
           project whose plans are in USD millions (as every real-issuer deep case is) the page offered no plan and no reason. Each plan
           the workbook cannot carry is now listed with its reason(s), EN/FR; nothing about export eligibility changes.
"""
import copy, html, unittest

from v9.delta import desk as K, fplan as F, wbfund as WB, wbfund_view as WFV

import importlib.util, pathlib
_spec = importlib.util.spec_from_file_location("_r0323p", pathlib.Path(__file__).resolve().parent / "test_v10_r0323_preparation.py")
_m = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_m)


def page_of(d, lang, pid):
    p = WFV.v_wbfund(d, lang, {"pid": [pid]}, "tok")
    return p.decode("utf-8") if isinstance(p, bytes) else p


class WorkbookPageSaysWhy(_m.Base):
    # R03-31 W01 changed eligibility on purpose: a plan in millions is now carried by template 2 (option A, no conversion). The
    # R0324-C01 guard is kept with a plan neither template can carry (an action with a percent fee).
    def millions_plan(self, pid=None, percent_fee=False):
        b = copy.deepcopy(_m.plan_body()); b["money_unit"] = "USD millions"; b["label"] = "millions plan (fictional)"
        if percent_fee:
            ent = b["entity"]
            b["actions"] = [{"id": "EQ", "kind": "EQUITY", "gross": "10", "fee": {"percent": "1"}, "price": "1", "date": "2027-01-02", "timing": "CONFIRMED", "pool": "ops", "entity": ent,
                             "permitted_uses": "ANY", "share_class": "common", "label": "EQ", "origin": "ASSUMPTION"}]
        return F.save(self.d, b, F.preview(b)["token"], project=pid or self.pid)

    def test_millions_plan_is_now_offered_under_template_2(self):
        r = self.millions_plan(); self.assertEqual(WB.template_for(F.plan_body(r)), (WB.TEMPLATE_ID2, []))
        page = html.unescape(page_of(self.d, "en", self.pid)); self.assertNotIn("money unit must be whole currency units", page); self.assertNotIn("data-wb-cannot", page)

    def test_unsupported_plan_is_listed_with_its_reason_in_both_languages(self):
        r = self.millions_plan(percent_fee=True); self.assertTrue(WB.template_for(F.plan_body(r))[1])
        for lang, needle in (("en", "template 1 covers"), ("fr", "le modèle 1 ne couvre que")):
            page = html.unescape(page_of(self.d, lang, self.pid))
            self.assertIn('data-wb-cannot="1"', page); self.assertIn(r["id"], page); self.assertIn(needle, page)

    def test_supported_plan_is_still_offered_and_not_listed_as_unsupported(self):
        page = page_of(self.d, "en", self.pid)
        self.assertIn("/project/wbfund/export", page); self.assertNotIn("data-wb-cannot", page)

    def test_only_unsupported_plans_still_offer_no_export(self):
        d2pid = __import__("v9.delta.rproject", fromlist=["x"]).create(self.d, name="millions only", question="q")["id"]
        self.millions_plan(d2pid, percent_fee=True)
        page = page_of(self.d, "en", d2pid)
        self.assertNotIn("/project/wbfund/export", page); self.assertIn('data-wb-cannot="1"', page)


if __name__ == "__main__":
    unittest.main()
