"""R03-26 W01-W03: ETF return comparison, holdings snapshots from pinned documents, company links, coverage and overlap (fictional inputs)."""
import copy
import json
import pathlib
import tempfile
import unittest
import zipfile

from v9.delta import desk as K, etf as EF, etfrel as ER, prep as PRP, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

PAGE = """<html><body><p><b>FICTIONAL CONTROL DOCUMENT - NOT A REAL FUND</b></p><h1>{name}</h1>
<p>Average annual total returns (%) as at December 31, 2026.</p><p>Performance is based on net asset value (NAV).</p><p>Distributions are reinvested.</p><p>Returns are net of fees.</p>
<p>Market price returns assume distributions are not reinvested.</p>
<table><tr><th></th><th>1y</th><th>3y</th></tr><tr><td>NAV total return (%)</td><td>{n1}</td><td>{n3}</td></tr><tr><td>Market price return (%)</td><td>{m1}</td><td>{m3}</td></tr></table>
<p>Management expense ratio {mer}% for the year ended December 31, 2026</p><p>Management fee {mg}%</p></body></html>"""
CSV = '﻿Fund Holdings as of,"Dec 31, 2026"\n \nTicker,Name,Sector,Asset Class,Market Value,Weight (%),Notional Value,Shares,Price,Location,Exchange,Currency,FX Rate,Market Currency\n' \
      '"QQ","Q CORP","Energy","Equity","500.00","50.00","500.00","10.00","50.00","Canada","Toronto Stock Exchange","CAD","1.00","CAD"\n' \
      '"RR","R CORP","Energy","Equity","300.00","30.00","300.00","10.00","30.00","Canada","Toronto Stock Exchange","CAD","1.00","CAD"\n' \
      '"CAD","CAD CASH","Cash and/or Derivatives","Cash","199.00","19.90","199.00","199.00","1.00","Canada","-","CAD","1.00","CAD"\n'
CSV2 = CSV.replace('"RR","R CORP","Energy","Equity","300.00","30.00"', '"SS","S CORP","Energy","Equity","300.00","30.00"').replace('"50.00","500.00","10.00"', '"40.00","500.00","10.00"')


def ws_with_docs():
    tmp = pathlib.Path(tempfile.mkdtemp()); ws = tmp / "ws"; PRP.init(ws, label="R03-26 test (fictional)")
    files = {}
    for tk, kw in (("FA", dict(name="Fund A", n1="10.00", n3="5.00", m1="9.50", m3="4.80", mer="0.50", mg="0.45")), ("FB", dict(name="Fund B", n1="12.00", n3="6.00", m1="11.40", m3="5.70", mer="0.40", mg="0.35"))):
        p = tmp / f"{tk}.html"; p.write_text(PAGE.format(**kw), encoding="utf-8"); files[tk] = PRP.add_document(ws, p, ticker=tk, name=kw["name"] + " (FICTIONAL)", url=f"fictional:t/{tk}", published="2027-01-05", retrieved="2027-01-05T00:00:00Z", title=f"FICTIONAL {kw['name']}", form="FICTIONAL")
    for tk, body in (("HA", CSV), ("HB", CSV2)):
        p = tmp / f"{tk}.csv"; p.write_text(body, encoding="utf-8"); files[tk] = PRP.add_document(ws, p, ticker=tk, name=tk + " (FICTIONAL)", url=f"fictional:t/{tk}", published="2027-01-05", retrieved="2027-01-05T00:00:00Z", title=f"FICTIONAL holdings {tk}", form="FICTIONAL")
    d = K.Desk(ws / "desk"); rec = P.create(d, name="t", question="q")
    return tmp, ws, d, rec, {k: v["sha256"] for k, v in files.items()}


def side(sha, cell, fund, s, **over):
    q = {f"s{s}": sha, f"c{s}": cell, f"fund_{s}": fund, f"mic_{s}": "XTSE", f"cls_{s}": "units", f"ccy_{s}": "CAD", f"end_{s}": "2026-12-31", f"endq_{s}": "as at December 31, 2026",
         f"meas_{s}": "ANNUALIZED", f"measq_{s}": "Average annual total returns (%)", f"pn_{s}": "NAV", f"pnq_{s}": "Performance is based on net asset value (NAV).", f"ri_{s}": "REINVESTED", f"riq_{s}": "Distributions are reinvested.",
         f"ft_{s}": "NET_OF_FEES", f"ftq_{s}": "Returns are net of fees.", f"sp_{s}": "NO_CORPORATE_ACTION_KNOWN"}
    q.update({f"{k}_{s}" if not k.startswith(("s", "c")) or "_" in k else k: v for k, v in over.items()})
    return q


class ReturnComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.ws, cls.d, cls.rec, cls.sha = ws_with_docs()

    def obs(self, qa, qb):
        from v9.delta import etfcmp_view as EC
        q = {k: [v] for k, v in {**qa, **qb}.items()}
        return EC.observation(self.d, q, "a"), EC.observation(self.d, q, "b")

    def test_interval_from_header_only(self):
        self.assertEqual([EF.interval_months(h) for h in ("1y", "3 yr", "6 mo", "10 Years", "YTD", "Incept.", "2025", "1 an")], [12, 36, 6, 120, None, None, None, 12])

    def test_same_basis_shows_difference_not_ranking(self):
        a, b = self.obs(side(self.sha["FA"], "0:1:1", "FA", "a"), side(self.sha["FB"], "0:1:1", "FB", "b"))
        r = EF.compare_returns(a, b)
        self.assertEqual(r["state"], "SAME_BASIS"); self.assertEqual(r["difference_pp"], "-2.00"); self.assertIsNone(r["ranking"])
        self.assertIn("NO_CORPORATE_ACTION_KNOWN_A", r["assumptions"]); self.assertEqual(a["value"]["read_from"], "CELL")

    def test_interval_mismatch_incompatible(self):
        a, b = self.obs(side(self.sha["FA"], "0:1:1", "FA", "a"), side(self.sha["FB"], "0:1:2", "FB", "b"))
        r = EF.compare_returns(a, b); self.assertEqual(r["state"], "INCOMPATIBLE"); self.assertIn("INTERVAL_DIFFERS", r["incompatible"]); self.assertIsNone(r["difference_pp"])

    def test_price_vs_nav_incompatible(self):
        qb = side(self.sha["FB"], "0:2:1", "FB", "b"); qb.update(pn_b="MARKET_PRICE", pnq_b="Market price returns assume distributions are not reinvested.", ri_b="NOT_REINVESTED", riq_b="Market price returns assume distributions are not reinvested.")
        r = EF.compare_returns(*self.obs(side(self.sha["FA"], "0:1:1", "FA", "a"), qb))
        self.assertEqual(r["state"], "INCOMPATIBLE"); self.assertIn("PRICE_NAV_DIFFERS", r["incompatible"]); self.assertIn("REINVESTMENT_DIFFERS", r["incompatible"])

    def test_unknown_reinvestment_limited(self):
        qb = side(self.sha["FB"], "0:1:1", "FB", "b"); qb.update(ri_b="NOT_STATED", riq_b="")
        r = EF.compare_returns(*self.obs(side(self.sha["FA"], "0:1:1", "FA", "a"), qb)); self.assertEqual(r["state"], "LIMITED"); self.assertIn("REINVESTMENT_NOT_STATED", r["limited"]); self.assertIsNone(r["difference_pp"])

    def test_split_not_verified_limited(self):
        qb = side(self.sha["FB"], "0:1:1", "FB", "b"); qb.update(sp_b="NOT_VERIFIED")
        r = EF.compare_returns(*self.obs(side(self.sha["FA"], "0:1:1", "FA", "a"), qb)); self.assertEqual(r["state"], "LIMITED"); self.assertIn("SPLIT_ADJUSTMENT_NOT_VERIFIED_B", r["limited"])

    def test_fee_period_absent_never_netted(self):
        qa = side(self.sha["FA"], "0:1:1", "FA", "a"); qa.update(fee_a="0.50", feeq_a="Management expense ratio 0.50% for the year ended December 31, 2026", feep_a="for the year ended December 31, 2026")
        qb = side(self.sha["FB"], "0:1:1", "FB", "b"); qb.update(fee_b="0.35", feeq_b="Management fee 0.35%")
        r = EF.compare_returns(*self.obs(qa, qb)); self.assertEqual(r["fees"]["state"], "FEE_PERIOD_NOT_STATED"); self.assertEqual(r["difference_pp"], "-2.00")
        qb.update(fee_b="0.40", feeq_b="Management expense ratio 0.40% for the year ended December 31, 2026", feep_b="for the year ended December 31, 2026")
        self.assertEqual(EF.compare_returns(*self.obs(qa, qb))["fees"]["state"], "SAME_STATED_PERIOD")

    def test_quote_not_in_source_refused(self):
        qb = side(self.sha["FB"], "0:1:1", "FB", "b"); qb.update(pnq_b="Performance is based on market price.")
        with self.assertRaises(DeltaRefusal) as c:
            self.obs(side(self.sha["FA"], "0:1:1", "FA", "a"), qb)
        self.assertEqual(c.exception.code, "QUOTE_NOT_IN_SOURCE")

    def test_period_end_must_match_quote(self):
        qa = side(self.sha["FA"], "0:1:1", "FA", "a"); qa.update(end_a="2026-12-30")
        with self.assertRaises(DeltaRefusal) as c:
            self.obs(qa, side(self.sha["FB"], "0:1:1", "FB", "b"))
        self.assertEqual(c.exception.code, "PERIOD_END_MISMATCH")

    def test_missing_document_and_identity(self):
        with self.assertRaises(DeltaRefusal) as c:
            self.obs(side("0" * 64, "0:1:1", "FA", "a"), side(self.sha["FB"], "0:1:1", "FB", "b"))
        self.assertEqual(c.exception.code, "NO_DOCUMENT")
        qa = side(self.sha["FA"], "0:1:1", "FA", "a"); qa["cls_a"] = ""
        with self.assertRaises(DeltaRefusal) as c:
            self.obs(qa, side(self.sha["FB"], "0:1:1", "FB", "b"))
        self.assertEqual(c.exception.code, "ETF_IDENTITY")

    def test_saved_reopen_recheck_and_package(self):
        from v9.delta import etfcmp_view as EC, ppackage as PP
        qa, qb = side(self.sha["FA"], "0:1:1", "FA", "a"), side(self.sha["FB"], "0:1:1", "FB", "b")
        a, b = self.obs(qa, qb); res = EF.compare_returns(a, b); form = {**qa, **qb, "pid": self.rec["id"], "token": EC._token(a, b, res)}
        out = EC.post(self.d, "/project/etfcmp/save", form, {}, "en", "x"); self.assertEqual(out[0], "redirect")
        bad = dict(form, token="0" * 64); self.assertEqual(EC.post(self.d, "/project/etfcmp/save", bad, {}, "en", "x")[1], 409)
        saved = EC.saved(self.d, self.rec["id"]); self.assertEqual(len(saved), 1)
        self.assertEqual(EC.recheck(self.d, saved[0]["body"]["a"])["state"], "CURRENT")
        html = EC.v_etfcmp(self.d, "fr", {"pid": [self.rec["id"]], "id": [saved[0]["id"]]}, "x").decode()
        self.assertIn('data-reproduced="1"', html); self.assertIn("même base indiquée", html)
        data = PP.export3(self.d, P.get(self.d, self.rec["id"])); m = json.loads(zipfile.ZipFile(__import__("io").BytesIO(data)).read("MANIFEST.json"))
        self.assertIn("yuclaw.etf-return-comparison/1", m["required_semantics"])
        v = PP.verify3(data); row = next(x for x in v["drafts16"]["rows"] if x["kind"] == "ETF_RETURN_COMPARISON")
        self.assertEqual((row["state"], row["result"], row["difference_pp"]), ("REPRODUCED", "SAME_BASIS", "-2.00"))
        self.assertTrue(all(s_["bytes"].startswith("MISSING") for s_ in row["sources"]))


class Holdings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.ws, cls.d, cls.rec, cls.sha = ws_with_docs()

    def snap(self, sha, fund, **kw):
        from v9.delta import holdings_view as HV
        q = {"sha": sha, "mode": "CSV", "fund": fund, "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "MARKET_VALUE", "cov": "COMPLETE", "map": "QQ=Q"}; q.update(kw)
        return HV.snapshot(self.d, {k: [v] for k, v in q.items()})

    def test_csv_snapshot_coverage_not_rescaled(self):
        s = self.snap(self.sha["HA"], "HA"); c = ER.coverage_summary(s)
        self.assertEqual((c["weights_stated_total"], c["issuer_attributed"], c["listing_only"], c["cash"], c["positions_total"]), ("0.999", "0.50", "0.30", "0.199", "1.000"))
        self.assertEqual(s["unattributed_remainder"], "0.001"); self.assertEqual(s["positions"][0]["shares"], "10.00")

    def test_refusals(self):
        for kw, code in (({"basis": ""}, "ETF_INPUT"), ({"cls": ""}, "ETF_IDENTITY"), ({"sha": "0" * 64}, "NO_DOCUMENT")):
            with self.assertRaises(DeltaRefusal) as c:
                self.snap(kw.pop("sha", self.sha["HA"]), "HA", **kw)
            self.assertEqual(c.exception.code, code)

    def test_lines_mode_quotes_checked_and_swap_reference(self):
        lines = "SWAP | 60 | index swap | NAV total return (%) | ref: QQ=25\nCASH | 40 | collateral | Distributions are reinvested."
        s = self.snap(self.sha["FA"], "SW", mode="LINES", asof="2026-12-31", asofq="as at December 31, 2026", basis="NET_ASSETS", lines=lines)
        self.assertEqual(s["positions"][0]["index_constituents"][0], {"issuer": "Q", "name": "QQ", "issuer_mapping": "USER_DECLARED", "weight": "0.25", "relationship": "REFERENCE_INDEX_CONSTITUENT (not owned)"})
        c = ER.coverage_summary(s); self.assertEqual((c["issuer_attributed"], c["swap_economic_exposure"]), ("0", "UNKNOWN"))
        v = ER.look_through({"SW": s}, "SW", "Q"); self.assertEqual(ER.company_link(v, {})["relationship"], "REFERENCE_ONLY")
        with self.assertRaises(DeltaRefusal) as cm:
            self.snap(self.sha["FA"], "SW", mode="LINES", asof="2026-12-31", asofq="as at December 31, 2026", basis="NET_ASSETS", lines="CASH | 40 | collateral | not in this document")
        self.assertEqual(cm.exception.code, "QUOTE_NOT_IN_SOURCE")

    def test_overlap_rule(self):
        a, b = self.snap(self.sha["HA"], "HA"), self.snap(self.sha["HB"], "HB")
        ov = ER.overlap(a, b); self.assertEqual((ov["status"], ov["overlap"], ov["common_keys"]), ("COMPUTED", "0.40", 1))
        b2 = copy.deepcopy(b); b2["as_of"] = "2026-11-30"; self.assertEqual(ER.overlap(a, b2)["status"], "REFUSED")
        sw = self.snap(self.sha["FA"], "SW", mode="LINES", asof="2026-12-31", asofq="as at December 31, 2026", basis="MARKET_VALUE", lines="SWAP | 100 | swap | NAV total return (%)")
        r = ER.overlap(a, sw); self.assertEqual(r["status"], "REFUSED"); self.assertTrue(any("SWAP" in x for x in r["reasons"]))

    def test_link_details_statement_condition_and_substitution(self):
        from v9.delta import etf_view as EV, holdings_view as HV
        s = self.snap(self.sha["HA"], "HA"); q = {"sha": self.sha["HA"], "mode": "CSV", "fund": "HA", "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "MARKET_VALUE", "cov": "COMPLETE", "map": "QQ=Q", "pid": self.rec["id"]}
        q["token"] = HV._token(s); self.assertEqual(HV.post(self.d, "/project/holdings/save", q, {}, "en", "x")[0], "redirect")
        cond = EV._stmt_condition(self.d, self.sha["FA"], "Distributions are reinvested.", "2027-01-15", "Q")
        dt = EV.details({"HA": s}, "HA", "Q", cond)
        self.assertEqual(dt["lines"][0]["weight"], "0.50"); self.assertIn("HOLDING_AT_CONDITION_DATE_UNKNOWN", dt["assumptions"]); self.assertIn("an ETF cash distribution", dt["not_claimed"])
        with self.assertRaises(DeltaRefusal):
            EV._stmt_condition(self.d, self.sha["FA"], "not in the document", None, "Q")
        form = {"pid": self.rec["id"], "fund": "HA", "company": "Q", "cond": "STATEMENT", "csha": self.sha["FA"], "cq": "Distributions are reinvested.", "cdate": "2027-01-15"}
        n0 = len(R.ResearchStore(self.d.root).current("COMPANY_LINK"))
        self.assertEqual(EV.post(self.d, "/project/etf/save", dict(form, relationship="REFERENCE_ONLY"), {}, "en", "x")[1], 409)
        self.assertEqual(len(R.ResearchStore(self.d.root).current("COMPANY_LINK")), n0)
        self.assertEqual(EV.post(self.d, "/project/etf/save", form, {}, "en", "x")[0], "redirect")
        lk = R.ResearchStore(self.d.root).current("COMPANY_LINK")[-1]["body"]
        self.assertEqual((lk["relationship"], lk["condition"]["kind"], lk["details"]["lines"][0]["shares"]), ("DIRECT", "DOCUMENT_STATEMENT", "10.00"))
        self.assertEqual(EV.post(self.d, "/project/etf/save", dict(form, company="NOPE"), {}, "en", "x")[0], "redirect")
        self.assertEqual(R.ResearchStore(self.d.root).current("COMPANY_LINK")[-1]["body"]["relationship"], "NO_TRACED_LINK")


if __name__ == "__main__":
    unittest.main()


class StaleOnlyDependents(unittest.TestCase):
    """R0326-STALE-02: a saved link turns stale when its fund or a traversed held fund changes, and only then."""

    def test_dependent_vs_unrelated_change(self):
        import re as _re
        from v9.delta import etf_view as EV, practice as PR
        tmp = pathlib.Path(tempfile.mkdtemp())
        import subprocess, sys
        subprocess.run([sys.executable, "-m", "v9.delta", "practice-init", str(tmp / "p"), "--funding"], check=True, capture_output=True, cwd=str(pathlib.Path(__file__).resolve().parents[1]))
        d = K.Desk(tmp / "p" / "desk"); st = R.ResearchStore(d.root); pid = next(p["id"] for p in P.current(d) if p["name"].startswith("Route E"))
        EV.post(d, "/project/etf/save", {"pid": pid, "fund": "PARENT", "company": "Q", "plan": "", "cutoff": ""}, {}, "en", "x")
        state = lambda: _re.findall(r'data-link-state="(\w+)"', EV.v_etf(d, "en", {"pid": [pid]}, "x").decode())
        def revise(fund):
            r_ = next(x for x in st.current("ETF_HOLDINGS") if x["body"]["fund"] == fund and x["body"].get("project") == pid)
            b = json.loads(json.dumps(r_["body"])); b["label"] = f"fictional revision of {fund}"; st.save("ETF_HOLDINGS", b, parent=r_, name=f"{fund} rev")
        self.assertEqual(state(), ["CURRENT"]); revise("OPT"); self.assertEqual(state(), ["CURRENT"]); revise("F"); self.assertEqual(state(), ["STALE"])
        self.assertEqual(EV.deps({"A": {"positions": [{"type": "HELD_FUND", "fund": "B"}]}, "B": {"positions": []}, "C": {"positions": []}}, "A"), {"A", "B"})


class SavedFormsCarryProject(unittest.TestCase):
    """The served save forms carry the project id (a form without it is refused with a page, never a crash)."""

    def test_holdings_and_cmp_forms(self):
        import re as _re
        from v9.delta import etfcmp_view as EC, holdings_view as HV
        tmp, ws, d, rec, sha = ws_with_docs()
        q = {"pid": rec["id"], "sha": sha["HA"], "mode": "CSV", "fund": "HA", "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "MARKET_VALUE", "cov": "COMPLETE", "go": "1"}
        html = HV.v_holdings(d, "en", {k: [v] for k, v in q.items()}, "x").decode()
        form = _re.search(r'<form method="post"[^>]*data-save-offered="1">(.*?)</form>', html, _re.S).group(1)
        self.assertIn('name="pid" value="%s"' % rec["id"], form)
        self.assertEqual(HV.post(d, "/project/holdings/save", {"token": "x"}, {}, "en", "x")[1], 409)
        self.assertEqual(EC.post(d, "/project/etfcmp/save", {"token": "x"}, {}, "en", "x")[1], 409)
