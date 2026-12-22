"""R03-45 zh (order s28 Canadian company and ETF intelligence, s30 research-universe limits). worker check (Claude). FICTIONAL rows only.

Before (16104411):
  * /canada/compare with three funds showed the holdings overlap of the first two only; the other two pairs were silently absent;
  * etf.overlap() matched a line with no issuer key by its ticker alone, so two different exchanges' lines with one ticker counted as one issuer
    (ZXA-ZXB gave 52.00 instead of 44.00), and the result said nothing about each side's unmatched, cash, derivative, collateral or other weight;
  * the look-through table folded cash, FX forwards, collateral and unclassified lines into one "cash and other" figure;
  * the compare table showed a partial snapshot's "top 3" without saying it was partial, and gave no listing line, sponsor or holdings coverage;
  * no page stated the limits of the research universe (fixed member counts and each member's state).
After: each is stated from the catalog's own records (read-only; nothing stored; nothing rescaled; no weight estimated).
Expected values were written by hand BEFORE the implementation ran: run/v10/evidence_r0345_*/zh/expected/EXPECTED_OVERLAP_LOOKTHROUGH_R03_45_ZH.md."""
import html
import json
import pathlib
import re
import shutil
import tempfile
import unittest

from v9.delta import canada_view as CV, desk as K, etf as EF, prep as PRP

NB = " "


def ROW(tk, w, ex="Fictional Exchange A", ac="Equity", mc="CAD"):
    return {"ticker": tk, "name": f"{tk} FICTIONAL", "asset_class": ac, "weight": w, "exchange": ex, "valuation_currency": mc, "market_currency": mc, "location": "Fictional"}


def etf(t, holdings=None, **kw):
    c = {"schema": "yuclaw.etf.card/1", "ticker": t, "listing_id": f"XTSE:{t}:CAD", "sponsor": "Fictional Sponsor", "pool": "resources", "exposure": f"Fictional exposure {t}", "structure": "physical_equity",
         "trading_currency": "CAD", "fees": [], "observations": [], "holdings": holdings, "unknown": [], "sources": [], "fx_policy": None, "distribution_policy": None}
    c.update(kw)
    return c


ZXA_ROWS = [ROW("ZQA", "20.00"), ROW("ZQAU", "5.00", "Fictional Exchange B", mc="USD"), ROW("ZQB", "30.00"), ROW("QQX", "10.00"), ROW("QQW", "2.00"), ROW("QQY", "23.00", "-"),
            ROW("CAD", "4.00", "-", "Cash"), ROW("FXF", "0.50", "-", "FX"), ROW("COL", "1.00", "-", "Cash Collateral and Margins"), ROW("MYS", "4.50", "-", "Other")]
ZXB_ROWS = [ROW("ZQA", "12.00"), ROW("ZQB", "35.00"), ROW("ZQC", "20.00"), ROW("QQX", "8.00", "Fictional Exchange B"), ROW("QQW", "3.00"), ROW("QQZ", "17.00"), ROW("CAD", "5.00", "-", "Cash")]
KEYS = {"ZQA": "fict:ZQA", "ZQAU": "fict:ZQA", "ZQB": "fict:ZQB", "ZQC": "fict:ZQC"}
CAT = {"schema": "yuclaw.canada.catalog/1", "issuer_keys": KEYS, "look_through": {}, "overlap": {}, "checks": {},
       "etfs": {"ZXA": etf("ZXA", {"as_of": "2027-01-04", "completeness": "COMPLETE", "weight_total": "100.00", "rows": ZXA_ROWS}, fx_policy="Hedges the fictional US dollar exposure to CAD"),
                "ZXB": etf("ZXB", {"as_of": "2027-01-04", "completeness": "COMPLETE", "weight_total": "100.00", "rows": ZXB_ROWS}, fx_policy="Hedges the fictional US dollar exposure to CAD"),
                "ZXC": etf("ZXC", {"as_of": "2026-11-30", "completeness": "PARTIAL", "weight_total": "22.50", "note": "fictional top positions only",
                                   "rows": [{"ticker": "ZQA", "name": "A", "asset_class": "Equity", "weight": "12.50"}, {"ticker": "ZQZ", "name": "Z", "asset_class": "Equity", "weight": "10.00"}]}),
                "ZXD": etf("ZXD", None, structure="synthetic_total_return_swap", holdings_unavailable="fictional swap fund: the swap positions are not on the page", pool="energy"),
                "ZXE": etf("ZXE", None, holdings_unavailable="fictional: no holdings retrieved", next_source="fictional full holdings file", fx_policy="Does not hedge (fictional)", pool="energy")},
       "companies": {
           "ZQA": {"ticker": "ZQA", "name": "Zqa Fictional Mines", "issuer_key": "fict:ZQA", "pool": "resources", "exposure": "fictional miner", "reporting_currency": "USD (fictional)", "card_status": "SOURCED_CASH_CASE (fictional)",
                   "field_status": {"cash_case": "SOURCED_CASH_CASE"},
                   "listing": {"status": "TSX_CAD_LINE_OBSERVED_IN_SPONSOR_FILE", "listing_id": "XTSE:ZQA:CAD", "next_source": None, "evidence": [{"fund": "ZXA", "as_of": "2027-01-04", "weight": "20.00", "completeness": "COMPLETE"}]},
                   "etf_weights": [{"fund": "ZXA", "as_of": "2027-01-04", "weight": "25.00", "completeness": "COMPLETE"}], "observations": [{"what": "fictional cash", "value": "1", "unit": "USD", "quote": "fictional"}], "gaps": []},
           "ZQB": {"ticker": "ZQB", "name": "Zqb Fictional Pipelines", "issuer_key": "fict:ZQB", "pool": "resources", "exposure": "fictional pipeline", "reporting_currency": "CAD (fictional)", "card_status": "IDENTITY_EXPOSURE_AND_1_SOURCED_OBSERVATION",
                   "listing": {"status": "TSX_CAD_LINE_FROM_ISSUER_DOCUMENT", "listing_id": "XTSE:ZQB:CAD", "next_source": None, "evidence": [{"quote": "fictional quote", "url": "fictional:zqb"}]},
                   "etf_weights": [], "observations": [{"what": "fictional debt", "value": "2", "unit": "CAD", "quote": "fictional"}], "gaps": []},
           "ZQE": {"ticker": "ZQE", "name": "Zqe Fictional Energy", "issuer_key": "fict:ZQE", "pool": "energy", "exposure": "fictional producer", "reporting_currency": "CAD (fictional)", "card_status": "IDENTITY_ONLY",
                   "listing": {"status": "NOT_ESTABLISHED", "listing_id": None, "next_source": "fictional exchange listing record", "evidence": []}, "etf_weights": [], "observations": [], "gaps": ["fictional gap"]},
           "ZQF": {"ticker": "ZQF", "name": "Zqf Fictional Identity Entry", "pool": "energy"}}}


def text(h):
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


class Library(unittest.TestCase):
    def test_overlap_matches_unkeyed_lines_only_on_the_same_exchange_line(self):
        ov = EF.overlap(CAT["etfs"]["ZXA"], CAT["etfs"]["ZXB"], KEYS)
        self.assertEqual(ov["status"], "COMPUTED")
        self.assertEqual(ov["overlap_percent"], "44.00")                 # 12.00 + 30.00 + QQW 2.00; 16104411 gave 52.00 (QQX on two exchanges = one issuer)
        self.assertEqual(ov["line_matched_percent"], "2.00")
        a, b = ov["sides"]
        self.assertEqual({k: a[k + "_weight"] for k in ("issuer_keyed", "line_only", "no_identity", "cash", "derivative", "collateral", "other_unclassified", "held_fund", "file_residual")},
                         {"issuer_keyed": "55.00", "line_only": "12.00", "no_identity": "23.00", "cash": "4.00", "derivative": "0.50", "collateral": "1.00", "other_unclassified": "4.50", "held_fund": "0", "file_residual": "0.00"})
        self.assertEqual({k: b[k + "_weight"] for k in ("issuer_keyed", "line_only", "no_identity", "cash")}, {"issuer_keyed": "67.00", "line_only": "28.00", "no_identity": "0", "cash": "5.00"})
        self.assertEqual(a["merged_issuer_lines"], [{"issuer": "fict:ZQA", "lines": 2, "weight": "25.00"}])
        self.assertEqual(b["merged_issuer_lines"], [])

    def test_overlap_parts_sum_to_one_hundred(self):
        from decimal import Decimal as D
        ov = EF.overlap(CAT["etfs"]["ZXA"], CAT["etfs"]["ZXB"], KEYS)
        for sd in ov["sides"]:
            self.assertEqual(sum(D(sd[k]) for k in sd if k.endswith("_weight")), D(100))

    def test_look_through_keeps_cash_derivatives_collateral_and_other_apart(self):
        lt = EF.look_through(CAT["etfs"]["ZXA"], "fict:ZQA", KEYS, set())
        self.assertEqual((lt["weight"], lt["cash_weight"], lt["derivative_weight"], lt["collateral_weight"], lt["other_unclassified_weight"], lt["cash_and_other_weight"], lt["unmatched_weight"]),
                         ("25.00", "4.00", "0.50", "1.00", "4.50", "10.00", "35.00"))   # KeyError on 16104411: only cash_and_other 10.00

    def test_non_equity_kind_reads_the_sponsor_word(self):
        self.assertEqual([EF.non_equity_kind(a) for a in ("Cash", "Money Market", "FX", "Futures", "Cash Collateral and Margins", "Other", "", None)],
                         ["CASH", "CASH", "DERIVATIVE", "DERIVATIVE", "COLLATERAL", "OTHER", "OTHER", "OTHER"])


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0345zh_")); ws = cls.tmp / "ws"; PRP.init(ws, label="R03-45 zh canada (FICTIONAL)")
        (ws / "desk/canada").mkdir(parents=True, exist_ok=True)
        (ws / "desk/canada/CATALOG_v7.json").write_text(json.dumps(CAT, ensure_ascii=False)); (ws / "desk/canada/CURRENT.txt").write_text("CATALOG_v7.json\n")
        cls.d = K.Desk(ws / "desk")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def page(self, fn, lang, **q):
        return fn(self.d, lang, {k: [v] for k, v in q.items()}).decode("utf-8")

    def test_compare_of_three_funds_shows_every_pair(self):
        en = self.page(CV.v_compare, "en", t1="ZXA", t2="ZXB", t3="ZXC")
        self.assertEqual(re.findall(r'data-overlap-pair="([^"]+)" data-overlap="(\w+)"', en),
                         [("ZXA~ZXB", "COMPUTED"), ("ZXA~ZXC", "REFUSED"), ("ZXB~ZXC", "REFUSED")])   # 16104411: the ZXA–ZXB pair only
        self.assertEqual(en.count('data-overlap-rule="1"'), 1)                         # the identity rule once, after the pairs
        t = text(en)
        self.assertIn("Overlap on 2027-01-04: 44.00% (sum of the smaller weight of each common issuer; complete same-date physical snapshots). of which 2.00 % through lines without an issuer key, matched only on the same exchange line.", t)
        self.assertIn("Holdings overlap ZXB–ZXC Overlap not computed: ZXC: PARTIAL snapshot (2026-11-30); different snapshot dates 2027-01-04 vs 2026-11-30", t)
        self.assertIn("equity lines with no issuer key and no exchange (not matched) 23.00 0.00", t)
        self.assertIn("derivatives (as classed by the sponsor) 0.50 0.00", t)
        self.assertIn("One issuer on several lines counted once: ZXA: fict:ZQA (2 lines, 25.00 %).", t)
        fr = text(self.page(CV.v_compare, "fr", t1="ZXA", t2="ZXB", t3="ZXC"))
        self.assertIn(f"dont 2,00 % par des lignes sans clé d’émetteur", fr)
        self.assertIn(f"Un émetteur sur plusieurs lignes est compté une fois{NB}: ZXA{NB}: fict:ZQA (2 lignes, 25,00 %).", fr)
        self.assertIn("garanties et marges 1,00 0,00", fr)

    def test_compare_rows_state_listing_sponsor_and_holdings_coverage(self):
        t = text(self.page(CV.v_compare, "en", t1="ZXA", t2="ZXC", t3="ZXD"))
        self.assertIn("2026-11-30: top 3 22.50% (partial snapshot)", t)                    # 16104411: no 'partial' on the top-3 figure
        self.assertIn("Listing line · sponsor XTSE:ZXA:CAD · Fictional Sponsor XTSE:ZXC:CAD · Fictional Sponsor XTSE:ZXD:CAD · Fictional Sponsor", t)
        self.assertIn("Holdings date and coverage (of 100) 2027-01-04, complete sponsor file: 10 lines, 100.00 % listed 2026-11-30, partial: 2 lines, 22.50 % shown; 77.50 % not shown (never rescaled) "
                      "no holdings on this card — fictional swap fund: the swap positions are not on the page", t)
        fr = text(self.page(CV.v_compare, "fr", t1="ZXA", t2="ZXC"))
        self.assertIn(f"2026-11-30, partiel{NB}: 2 lignes, 22,50 % indiqués{NB}; 77,50 % non indiqués (jamais remis à l’échelle)", fr)

    def test_hedging_keeps_three_distinct_states(self):
        """WORKS_ON_TARGET (R03-43 xk rule, verified with the order's three cases): same stated policy / different stated policy / unstated."""
        got = {}
        for pair in (("ZXA", "ZXB"), ("ZXA", "ZXE"), ("ZXA", "ZXC")):
            got[pair] = re.findall(r'data-hedging="(\w+)"', self.page(CV.v_compare, "en", t1=pair[0], t2=pair[1]))
        self.assertEqual(got, {("ZXA", "ZXB"): ["SAME"], ("ZXA", "ZXE"): ["DIFFERENT"], ("ZXA", "ZXC"): ["NOT_STATED"]})

    def test_card_look_through_table_splits_cash_and_other(self):
        en = self.page(CV.v_etf, "en", t="ZXA")
        self.assertEqual(re.findall(r'data-lt-part="(\w+)">([\d.]+)<', en),
                         [("cash_weight", "4.00"), ("derivative_weight", "0.50"), ("collateral_weight", "1.00"), ("other_unclassified_weight", "4.50")])
        self.assertIn("cash and other 10.00", text(en))                                    # the existing total is kept
        self.assertIn("dont garanties et marges 1,00", text(self.page(CV.v_etf, "fr", t="ZXA")))

    def test_universe_limits_keep_every_member_counted(self):
        en = self.page(CV.v_list, "en")
        counts = {}
        for key, n in re.findall(r'data-universe="([^"]+)" data-count="(\d+)"', en):
            counts[key] = int(n)
        self.assertEqual({k: v for k, v in counts.items() if v}, {
            "energy:u_co:UNSUPPORTED": 1, "energy:u_co:UNAVAILABLE": 1,                    # ZQE no observation; ZQF identity-only entry
            "energy:u_listing:MISSING_SOURCE": 1, "energy:u_listing:UNAVAILABLE": 1,
            "energy:u_etf:MISSING_SOURCE": 1, "energy:u_etf:NOT_APPLICABLE": 1,              # ZXE next source named; ZXD swap-based
            "resources:u_co:SUPPORTED": 1, "resources:u_co:PARTIALLY_SUPPORTED": 1,
            "resources:u_listing:PARTIALLY_SUPPORTED": 2,                                    # one dated observation is not an interval
            "resources:u_etf:SUPPORTED": 2, "resources:u_etf:PARTIALLY_SUPPORTED": 1})
        self.assertEqual(re.findall(r'data-denominator="(\d+)"', en), ["2", "2", "2", "2", "2", "3"])
        t = text(en)
        self.assertIn("The US-listed research pools (neocloud and ecosystem, large technology, US-listed oil) are separate and are not part of this catalog.", t)
        self.assertIn("Resources — ETFs: holdings 3 2 1 0 0 0 0 supported: ZXA, ZXB; partially supported: ZXC", t)
        fr = text(self.page(CV.v_list, "fr"))
        self.assertIn(f"Énergie — FNB{NB}: positions 2 0 0 0 0 1 1 source manquante{NB}: ZXE{NB}; sans objet selon la définition d’origine{NB}: ZXD", fr)

    def test_register_refuses_a_moved_denominator(self):
        reg = CV.universe_register(CAT)
        self.assertEqual(sum(r["denominator"] for r in reg), 2 * 2 + 2 * 2 + 2 + 3)
        for r in reg:
            self.assertEqual(sum(len(v) for v in r["states"].values()), r["denominator"])

    def test_company_conclusion_is_not_an_etf_return_prediction(self):
        t = text(self.page(CV.v_company, "en", t="ZQA"))
        self.assertIn("A company cash shortfall does not imply an equal fall in the share price or the ETF.", t)


if __name__ == "__main__":
    unittest.main()
