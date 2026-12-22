"""R03-43 xf1 — IR43-S1-08: the amount-only view (fplan.amount_match) computed differences.shares_issued / shares_after from the engine's
recorded figures although both versions' share count is NOT DETERMINED (a conversion blocked: 18000000/7 and 15000000/7 single shares, no
share policy). It said 'shares after: change 0' while the blocked conversions differ; the compare page prints amount_match as JSON in its
technical section. Now the shared reading (fcontrol.share_reading) decides: None (not determined) when either side is UNDETERMINED; a
determined pair keeps its exact difference. FICTIONAL plans (lead/review/set1/probe_07). Worker check (Claude), not independent."""
import copy
import html
import json
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, fplan as F, funding_view as FV, practice as PR, research as R, rproject as P

E = "IR43 Fictional Co"


def d(n):
    return f"2026-12-{n:02d}"


def plan(principal, due, policy=None, price="7"):
    ins = {"id": "CV", "label": "Fictional convertible", "principal": "30", "conversion": {"form": "PRICE", "value": price, "origin": "ASSUMPTION"}, "share_policy": policy, "features": [], "origin": "ASSUMPTION",
           "partial_settlement": {"permitted": True, "origin": "ASSUMPTION", "text": "fictional"}}
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS_V4, "fictional": True, "label": "FICTIONAL IR43 review", "money_unit": "USD millions", "currency": "USD", "share_unit": "millions of shares",
            "share_class": "common", "entity": E, "opening_shares": "100", "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
            "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": d(1), "pools": [{"key": "ops", "label": "ops", "amount": "50", "entity": E, "currency": None, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "P", "date": d(6), "amount": due, "use": "debt", "label": "Payment P", "origin": "ASSUMPTION"}], "receipts": [], "facilities": [], "instruments": [ins],
            "actions": [{"id": "CV1", "kind": "CONVERT", "instrument": "CV", "principal": principal, "date": d(3), "entity": E, "label": "Convert", "origin": "ASSUMPTION"}], "ordering": {"same_day": "UNKNOWN"}}


def match(p1, p2):
    recs = [{"id": "FP-1", "revision": 1, "body": p1}, {"id": "FP-1", "revision": 2, "body": p2}]
    return F.amount_match(recs, F.compare([copy.deepcopy(p1), copy.deepcopy(p2)]))[0]


class AmountMatchShareReading(unittest.TestCase):
    def test_blocked_conversions_give_no_share_change(self):
        m = match(plan("18", "10"), plan("15", "12"))
        self.assertEqual(m["state"], "MATCHED")
        dd = m["differences"]
        self.assertIsNone(dd["shares_issued"]); self.assertIsNone(dd["shares_after"])                  # efa46508: "0" and "0"
        self.assertEqual(dd["share_reading"], ["UNDETERMINED", "UNDETERMINED"])

    def test_one_side_blocked_is_not_determined(self):
        dd = match(plan("18", "10", policy="FLOOR_NO_CASH", price="6"), plan("15", "12"))["differences"]
        self.assertIsNone(dd["shares_issued"]); self.assertIsNone(dd["shares_after"]); self.assertEqual(dd["share_reading"], ["DETERMINED", "UNDETERMINED"])

    def test_determined_pair_keeps_the_exact_difference(self):
        dd = match(plan("18", "10", price="6"), plan("12", "12", price="6"))["differences"]                # 18/6 = 3, 12/6 = 2 (millions of shares)
        self.assertEqual((dd["shares_issued"], dd["shares_after"]), ("-1", "-1")); self.assertEqual(dd["share_reading"], ["DETERMINED", "DETERMINED"])


class ComparePageJson(unittest.TestCase):
    def test_technical_json_shows_not_determined(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        dsk = K.Desk(PR.init(pathlib.Path(tmp.name) / "ws")["desk"]); st = R.ResearchStore(dsk.root)
        pj = P.create(dsk, name="amount match shares (fictional)", question="q", cutoff="2026-12-31")
        p1 = plan("18", "10"); r1 = F.save(dsk, p1, F.preview(p1)["token"], project=pj["id"], name="cv")
        par = st.history(r1["id"])[-1]; p2 = plan("15", "12")
        F.save(dsk, p2, F.preview(p2, target=par)["token"], parent=par, project=pj["id"], name="cv")
        for lang in ("en", "fr"):
            pg = FV.v_compare(dsk, lang, {"pid": [pj["id"]], "pl": [f'{r1["id"]}@1', r1["id"]], "lang": [lang]}, "x")
            h = html.unescape(pg.decode() if isinstance(pg, bytes) else pg)
            js = json.loads(re.search(r"<pre>(\{.*?\})</pre>", h, re.S).group(1))
            dd = js["amount_match"][0]["differences"]
            self.assertEqual((dd["shares_issued"], dd["shares_after"]), (None, None))                                        # efa46508: "0", "0"
            self.assertEqual(dd["share_reading"], ["UNDETERMINED", "UNDETERMINED"])


if __name__ == "__main__":
    unittest.main()
