"""R03-44 ye (order §10 'check ... research briefs ... exports'; R0344-YE-01). Worker check (Claude), not independent. FICTIONAL.
A financing comparison with a conversion alternative whose unsupported feature (PIK interest) leaves the share count undetermined: the brief
page and its print show 'share figures not determined' beside the stored claim, but on cb0937ea the brief's JSON export
(/project/financing/brief.json) carried 'new shares 333,333 million; existing holders keep 100000000/100333333 …' with nothing saying so.
The export now carries the same read-time corrections (corrections_at_reading); the brief, its claims and brief_digest are unchanged."""
import copy
import json
import pathlib
import tempfile
import unittest

from v9.delta import desk as K, financing as F, financing_view as FV, paycal as PC, practice as PR, research as R, rproject as P


def t(v):
    return {"value": v, "origin": "ASSUMPTION"}


def conv(name, feats=None):
    a = {"schema": F.SCHEMA, "fictional": True, "kind": "CONVERSION", "label": f"Conversion {name}", "money_unit": "USD", "share_unit": "shares", "price_unit": "USD per share",
         "terms": {"instrument": t("N7"), "original_principal": t("1000000"), "conversion_price": t("3"), "existing_shares": t("100000000"), "cash_interest_due": t("0"), "interest_date": t("2027-06-30"),
                   "date": t("2027-06-30"), "paying_use": t("debt"), "share_class": t("common"), "fractional_share_policy": t("ROUND_DOWN_NO_CASH")}}
    if feats:
        a["features"] = feats
    return a


class BriefJsonCorrections(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "w"); self.d = K.Desk(o["desk"]); st = R.ResearchStore(self.d.root)
        pid = P.create(self.d, name="fictional", question="q", cutoff="2026-12-31")["id"]
        cal = copy.deepcopy(F.fixture_calendar("F3")); cal["unit"] = "USD"; cal["opening_shares"] = "100000000"; cal["accounts"][0]["opening"] = "20"
        c = PC.save(self.d, cal, name="cal", project=pid)
        self.plain = F.save(self.d, conv("A"), project=pid); self.pik = F.save(self.d, conv("P", ["PIK_INTEREST"]), project=pid)
        self.cmp = F.save_comparison(self.d, st.get(c["id"]), [self.plain, self.pik], question="q", project=pid, name="cmp")

    def tearDown(self):
        self.tmp.cleanup()

    def export(self):
        b, ct, _fn = FV.brief_export(self.d, {"cmp": [self.cmp["id"]], "lang": ["en"]}, "json"); self.assertEqual(ct, "application/json"); return json.loads(b)

    def test_json_export_says_the_share_figures_are_not_determined(self):
        j = self.export(); cor = {c["alternative"]: c for c in j["read_time"]["corrections_at_reading"]}          # cb0937ea: KeyError (no corrections)
        p = cor[self.pik["id"]]
        self.assertEqual((p["code"], p["conversion_status"], p["use_share_figures"], p["unsupported_features"]), ("SHARES_NOT_DETERMINED", "CONVERSION_BLOCKED", False, ["PIK_INTEREST"]))
        self.assertEqual(p["claim"], f"shares-{self.pik['id']}"); self.assertTrue(any(c["id"] == p["claim"] for c in j["brief"]["claims"]))
        self.assertIn("non déterminés", p["fr"]); self.assertIn(" :", p["fr"])
        self.assertEqual(cor[self.plain["id"]]["code"], "SHARE_UNIT_NOT_MILLIONS"); self.assertTrue(cor[self.plain["id"]]["use_share_figures"])

    def test_brief_and_digest_unchanged(self):
        j = self.export(); br = FV._brief_for(self.d, R.ResearchStore(self.d.root).get(self.cmp["id"]))
        self.assertEqual(j["brief"]["brief_digest"], br["brief_digest"]); self.assertEqual(j["brief"]["claims"], json.loads(json.dumps(br["claims"])))
        from v9.delta import workspace as w                                    # R03-44 lead (IR44-S1-06): a recipient can recompute brief_digest from the export
        self.assertEqual(w.digest({k: v for k, v in j["brief"].items() if k != "brief_digest"}), j["brief"]["brief_digest"])


if __name__ == "__main__":
    unittest.main()
