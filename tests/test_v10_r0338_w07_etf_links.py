"""R03-38 W07: saved company-to-fund links say WHY they are stale (changed holdings, a changed company condition, a newer copy of the quoted
company document) and are reachable from the catalog ETF and company cards; an unstated hedging/distribution policy is said to be unstated.
Fictional, isolated workspace; every document is written by this test."""
import json
import os
import pathlib
import re
import shutil
import tempfile
import unittest

from v9.delta import canada_view as CV, desk as K, etf_view as EV, etfrel as ER, fplan as F, holdings_view as HV, practice as PR, prep as PRP, research as R, rproject as P

HEAD = '﻿Fund Holdings as of,"Dec 31, 2026"\n \nTicker,Name,Sector,Asset Class,Market Value,Weight (%),Notional Value,Shares,Price,Location,Exchange,Currency,FX Rate,Market Currency\n'
ROW = lambda tk, nm, w: f'"{tk}","{nm}","Energy","Equity","{w}","{w}","{w}","10.00","1.00","Canada","Toronto Stock Exchange","CAD","1.00","CAD"\n'
CASH = '"CAD","CAD CASH","Cash and/or Derivatives","Cash","199.00","19.90","199.00","199.00","1.00","Canada","-","CAD","1.00","CAD"\n'
NOTE = "<html><body><p>FICTIONAL CONTROL DOCUMENT</p><p>{t}</p></body></html>"
QUOTE = "Northern Resources deferred its January payment to March."


def tree(root):
    out = {}
    for dp, dns, fns in os.walk(root):
        for n in dns + fns:
            p = pathlib.Path(dp) / n; s = p.stat(); out[str(p)] = (s.st_size, s.st_mtime_ns)
    return out


class Links(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp()); self.ws = self.tmp / "ws"; PRP.init(self.ws, label="R03-38 W07 test (FICTIONAL)")
        (self.ws / "desk/canada/CATALOG_v1.json").write_text(json.dumps(PR.catalog(), ensure_ascii=False)); (self.ws / "desk/canada/CURRENT.txt").write_text("CATALOG_v1.json\n")
        self.d = K.Desk(self.ws / "desk"); self.pid = P.create(self.d, name="w07", question="q")["id"]
        self.h1 = self.add("h1.csv", HEAD + ROW("QQ", "NORTHERN", "50.00") + ROW("RR", "R CORP", "30.00") + CASH, "ZZEF", "fictional:t/zzef.csv", "2027-01-05")
        self.hp = self.add("hp.csv", HEAD + ROW("QQ", "NORTHERN", "40.00") + ROW("SS", "S CORP", "30.00") + CASH, "ZZPT", "fictional:t/zzpt.csv", "2027-01-05")
        self.s1 = self.add("n1.html", NOTE.format(t=QUOTE), "ZZNR", "fictional:t/notice", "2027-01-06")
        self.snap(self.h1, "ZZEF"); self.snap(self.hp, "ZZPT")
        for fund in ("ZZEF", "ZZPT"):
            self.assertEqual(EV.post(self.d, "/project/etf/save", {"pid": self.pid, "fund": fund, "company": "ZZNR", "cond": "STATEMENT", "csha": self.s1, "cq": QUOTE, "cdate": "2027-01-06"}, {}, "en", "x")[0], "redirect")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def add(self, name, body, tk, url, pub):
        p = self.tmp / name; p.write_text(body, encoding="utf-8")
        return PRP.add_document(self.ws, p, ticker=tk, name=tk, url=url, published=pub, retrieved=pub + "T00:00:00Z", title=f"FICTIONAL {name}", form="FICTIONAL")["sha256"]

    def snap(self, sha, fund):
        q = {"sha": sha, "mode": "CSV", "fund": fund, "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "MARKET_VALUE", "cov": "COMPLETE", "map": "QQ=ZZNR", "pid": self.pid}
        q["token"] = HV._token(HV.snapshot(self.d, {k: [v] for k, v in q.items()})); self.assertEqual(HV.post(self.d, "/project/holdings/save", q, {}, "en", "x")[0], "redirect")

    def states(self):
        return {x["fund"]: (x["state"]["state"], [r_["code"] for r_ in x["state"]["reasons"]]) for x in EV.links_for(self.d, company="ZZNR")}

    def test_changed_holding_then_newer_company_document_each_named(self):
        self.assertEqual(self.states(), {"ZZEF": ("CURRENT", []), "ZZPT": ("CURRENT", [])})
        snaps = lambda: {f: r["body"] for f, r in EV._snaps(self.d, self.pid).items()}
        self.assertEqual(ER.overlap(snaps()["ZZEF"], snaps()["ZZPT"])["overlap"], "0.40")
        h2 = self.add("h2.csv", HEAD + ROW("QQ", "NORTHERN", "35.00") + ROW("RR", "R CORP", "45.00") + CASH, "ZZEF", "fictional:t/zzef.csv", "2027-01-12"); self.snap(h2, "ZZEF")
        self.assertEqual(self.states(), {"ZZEF": ("STALE", ["HOLDINGS_CHANGED"]), "ZZPT": ("CURRENT", [])})                       # only the link whose fund changed
        self.assertEqual(ER.overlap(snaps()["ZZEF"], snaps()["ZZPT"])["overlap"], "0.35")
        self.add("n2.html", NOTE.format(t="Northern Resources paid in full."), "ZZNR", "fictional:t/notice", "2027-01-21")
        self.assertEqual(self.states(), {"ZZEF": ("STALE", ["NEWER_COMPANY_DOCUMENT", "HOLDINGS_CHANGED"]), "ZZPT": ("STALE", ["NEWER_COMPANY_DOCUMENT"])})
        for lang, word in (("en", "a newer copy of the statement"), ("fr", "une copie plus récente")):
            html = EV.v_etf(self.d, lang, {"pid": [self.pid]}, "x").decode()
            self.assertEqual(re.findall(r'data-link-state="(\w+)"', html), ["STALE", "STALE"]); self.assertIn(word, html); self.assertIn('data-stale-reason="HOLDINGS_CHANGED"', html)
            self.assertIn('data-condition="STATEMENT"', html)

    def test_identical_bytes_retrieved_again_do_not_make_a_link_stale(self):
        p = self.tmp / "n1_again.html"; p.write_text(NOTE.format(t=QUOTE), encoding="utf-8")
        PRP.add_document(self.ws, p, ticker="ZZNR", name="ZZNR", url="fictional:t/notice", published="2027-01-06", retrieved="2027-01-30T00:00:00Z", title="again", form="FICTIONAL")
        self.assertEqual(self.states(), {"ZZEF": ("CURRENT", []), "ZZPT": ("CURRENT", [])})

    def test_plan_condition_change_is_named(self):
        st = R.ResearchStore(self.d.root)
        plan = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "label": "FICTIONAL ZZNR condition", "money_unit": "CAD", "currency": "CAD", "share_unit": "shares", "share_class": "common", "entity": "ZZNR (fictional)",
                "opening_shares": "1000", "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
                "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": "15", "entity": "ZZNR (fictional)", "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
                "obligations": [{"id": "P20", "date": "2027-01-05", "amount": "20", "use": "debt", "entity": "ZZNR (fictional)", "label": "Payment 20", "origin": "ASSUMPTION"}], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
        rp = F.save(self.d, plan, F.preview(plan)["token"], project=self.pid)
        self.assertEqual(EV.post(self.d, "/project/etf/save", {"pid": self.pid, "fund": "ZZPT", "company": "ZZNR", "plan": rp["id"], "cond": "PLAN"}, {}, "en", "x")[0], "redirect")
        lid = st.current("COMPANY_LINK")[-1]["id"]; get = lambda: next(x for x in EV.links_for(self.d, company="ZZNR") if x["id"] == lid)
        self.assertEqual(get()["state"]["state"], "CURRENT")
        p2 = json.loads(json.dumps(plan)); p2["opening"]["pools"][0]["amount"] = "25"
        par = st.get(rp["id"]); F.save(self.d, p2, F.preview(p2, target=par)["token"], parent=par, project=self.pid)
        self.assertEqual([r_["code"] for r_ in get()["state"]["reasons"]], ["CONDITION_CHANGED"])
        html = EV.v_etf(self.d, "fr", {"pid": [self.pid]}, "x").decode(); self.assertIn('data-condition="PLAN"', html); self.assertIn("ouvrir le plan de financement", html)

    def test_catalog_cards_reach_the_saved_links_and_write_nothing(self):
        before = tree(self.ws)
        for lang in ("en", "fr"):
            e_ = CV.v_etf(self.d, lang, {"t": ["ZZEF"]}).decode(); c_ = CV.v_company(self.d, lang, {"t": ["ZZNR"]}).decode()
            self.assertIn('data-saved-links="1"', e_); self.assertIn('data-saved-links="2"', c_)
            self.assertIn(f'pid={self.pid}', c_)
            self.assertIn('data-fx-policy="NOT_STATED"', e_); self.assertIn('data-dist-policy="NOT_STATED"', e_)
            self.assertIn("politique de couverture (non indiquée)" if lang == "fr" else "hedging policy (not stated)", e_)
            self.assertNotIn('data-saved-links', CV.v_etf(self.d, lang, {"t": ["ZZSW"]}).decode())
            EV.v_etf(self.d, lang, {"pid": [self.pid], "ov": ["1"], "ova": ["ZZEF"], "ovb": ["ZZPT"]}, "x")
        self.assertEqual(tree(self.ws), before)


if __name__ == "__main__":
    unittest.main()
