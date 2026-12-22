"""R03-44 yh (order §17, §18; R10 / WF-06 follow-up; ZGD attribution): what a Canadian company or ETF card can and cannot say.

Before (cb0937ea):
  * an ETF card or /canada/compare showed "Trading currency CAD" for every fund and nothing about the currency of the holdings, although a complete
    sponsor file states each line's market currency: two CAD lines read as the same currency exposure (R10: same trading currency is not the same
    exposure or hedging);
  * a company card listed only the funds with a recorded weight: a fund whose snapshot shows only its top positions (ZGD: 10 lines, 29.9 %, dated
    2025-11-30) or that has no holdings table (HXE) was simply absent, which reads as "not held";
  * the header showed the exchange line ("TSX/CAD line: XTSE:…:CAD") with no date, although it rests on ONE dated sponsor-file observation;
  * a company card said nothing about corporate actions, so an absence read as "none".
After: each is stated from the card's own records (read-only; nothing stored; no weight estimated; nothing rescaled).
Expected values below were computed BY HAND from the fictional rows (Decimal sums). All data FICTIONAL. worker check (Claude)."""
import html
import json
import pathlib
import re
import shutil
import tempfile
import unittest

from v9.delta import canada_view as CV, desk as K, prep as PRP

NB = " "
ROW = lambda tk, w, mc, ac="Equity": {"ticker": tk, "name": f"{tk} FICTIONAL", "asset_class": ac, "weight": w, "exchange": "Fictional Exchange", "valuation_currency": mc, "market_currency": mc, "location": "Fictional"}


def etf(t, holdings=None, **kw):
    c = {"schema": "yuclaw.etf.card/1", "ticker": t, "listing_id": f"XTSE:{t}:CAD", "sponsor": "Fictional Sponsor", "pool": "resources", "exposure": f"Fictional exposure {t}", "structure": "physical_equity",
         "trading_currency": "CAD", "fees": [], "observations": [], "holdings": holdings, "unknown": [], "sources": [], "fx_policy": None, "distribution_policy": None}
    c.update(kw)
    return c


CAT = {"schema": "yuclaw.canada.catalog/1", "issuer_keys": {"ZQA": "fict:ZQA", "ZQB": "fict:ZQB"}, "look_through": {}, "overlap": {}, "checks": {},
       "etfs": {
           # complete file, mixed market currencies: CAD 40.10 + 0.04 (cash) = 40.14; USD 59.85; lines total 99.99
           "ZFA": etf("ZFA", {"as_of": "2027-01-04", "completeness": "COMPLETE", "weight_total": "99.99", "rows": [ROW("ZQA", "40.10", "CAD"), ROW("ZQX", "59.85", "USD"), ROW("CAD", "0.04", "CAD", "Cash")]},
                      fx_policy="NOT_STATED_ON_PRODUCT_PAGE (not inferred from the CAD trading line)"),
           # complete file, CAD only, does NOT hold ZQA; holds ZQB although the company card records no weight for it
           "ZFB": etf("ZFB", {"as_of": "2027-01-04", "completeness": "COMPLETE", "weight_total": "100.00", "rows": [ROW("ZQB", "70.00", "CAD"), ROW("ZQY", "30.00", "CAD")]},
                      fx_policy="N/A (as published; the page does not say whether foreign-currency exposure is hedged — not inferred)"),
           # partial snapshot: 2 lines, 22.50 %, no market-currency column
           "ZFC": etf("ZFC", {"as_of": "2026-11-30", "completeness": "PARTIAL", "weight_total": "22.50", "note": "fictional top positions only", "rows": [{"ticker": "ZQY", "name": "Y", "asset_class": "Equity", "weight": "12.50"}, {"ticker": "ZQZ", "name": "Z", "asset_class": "Equity", "weight": "10.00"}]},
                      fx_policy="Seeks to hedge the fictional U.S. dollar value of its portfolio to the Canadian dollar"),
           # synthetic: no holdings table
           "ZFD": etf("ZFD", None, structure="synthetic_total_return_swap", holdings_unavailable="fictional swap fund: the swap positions are not on the page")},
       "companies": {
           "ZQA": {"ticker": "ZQA", "name": "Zqa Fictional Mines", "issuer_key": "fict:ZQA", "pool": "resources", "exposure": "fictional miner", "reporting_currency": "USD (fictional)", "card_status": "IDENTITY_ONLY",
                   "listing": {"status": "TSX_CAD_LINE_OBSERVED_IN_SPONSOR_FILE", "listing_id": "XTSE:ZQA:CAD", "next_source": None,
                               "evidence": [{"fund": "ZFA", "as_of": "2027-01-04", "weight": "40.10", "completeness": "COMPLETE", "status": "OBSERVED_IN_SPONSOR_FILE", "mic": "XTSE", "exchange": "Fictional Exchange", "trading_currency": "CAD", "valuation_currency": "CAD", "tsx_cad_line": True}]},
                   "etf_weights": [{"fund": "ZFA", "as_of": "2027-01-04", "weight": "40.10", "completeness": "COMPLETE"}], "observations": [], "gaps": []},
           "ZQB": {"ticker": "ZQB", "name": "Zqb Fictional Pipelines", "issuer_key": "fict:ZQB", "pool": "resources", "exposure": "fictional pipeline", "reporting_currency": "CAD (fictional)", "card_status": "IDENTITY_ONLY",
                   "listing": {"status": "TSX_CAD_LINE_FROM_ISSUER_DOCUMENT", "listing_id": "XTSE:ZQB:CAD", "next_source": None, "evidence": [{"quote": "Zqb's common shares are listed on the TSX under the symbol ZQB", "url": "fictional:zqb"}]},
                   "etf_weights": [], "observations": [], "gaps": [], "corporate_actions": [{"event": "fictional name change on 2020-01-01", "consequence": "older documents use the former name"}]}}}


def text(h):
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


class Cards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0344yhcards_")); ws = cls.tmp / "ws"; PRP.init(ws, label="R03-44 yh cards (FICTIONAL)")
        (ws / "desk/canada").mkdir(parents=True, exist_ok=True)
        (ws / "desk/canada/CATALOG_v7.json").write_text(json.dumps(CAT, ensure_ascii=False)); (ws / "desk/canada/CURRENT.txt").write_text("CATALOG_v7.json\n")
        cls.d = K.Desk(ws / "desk")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def page(self, fn, lang, **q):
        return fn(self.d, lang, {k: [v] for k, v in q.items()}).decode("utf-8")

    # ---------------------------------------------------------------- R10: trading currency vs holdings currency
    def test_complete_file_states_its_market_currency_mix_en_fr(self):
        en = self.page(CV.v_etf, "en", t="ZFA")
        self.assertIn('data-currency-mix="STATED"', en)                                  # failed on cb0937ea: no such statement
        self.assertIn("2027-01-04, complete sponsor file, cash lines included, weights as published and never rescaled: CAD 40.14 %, USD 59.85 % (lines total 99.99 %).", text(en))
        fr = text(self.page(CV.v_etf, "fr", t="ZFA"))
        self.assertIn(f"jamais remis à l’échelle{NB}: CAD 40,14 %, USD 59,85 % (total des lignes 99,99 %).", fr)
        self.assertIn(f"ce n’est pas une déclaration de couverture", fr)

    def test_partial_or_missing_holdings_say_not_available(self):
        self.assertIn('data-currency-mix="NOT_AVAILABLE"', self.page(CV.v_etf, "en", t="ZFC"))
        self.assertIn("not available — partial snapshot (top positions only) without a market-currency column", text(self.page(CV.v_etf, "en", t="ZFC")))
        self.assertIn("not available — no holdings table on this card", text(self.page(CV.v_etf, "en", t="ZFD")))
        self.assertIn(f"indisponible — instantané partiel", text(self.page(CV.v_etf, "fr", t="ZFC")))

    def test_every_etf_card_and_compare_say_a_cad_line_is_not_an_exposure(self):
        for t in CAT["etfs"]:
            for lang in ("en", "fr"):
                self.assertIn('data-r10="TRADING_CURRENCY_IS_NOT_EXPOSURE"', self.page(CV.v_etf, lang, t=t))
        cmp_ = self.page(CV.v_compare, "en", t1="ZFA", t2="ZFB")
        self.assertIn('data-r10="TRADING_CURRENCY_IS_NOT_EXPOSURE"', cmp_)
        self.assertIn("The same trading currency does not establish the same currency exposure of the holdings or the same hedging policy.", text(cmp_))
        self.assertEqual(re.findall(r'data-currency-mix="(\w+)"', cmp_), ["STATED", "STATED"])
        self.assertIn("CAD 100.00 % (lines total 100.00 %)", text(cmp_))                 # ZFB: 70.00 + 30.00
        fr = text(self.page(CV.v_compare, "fr", t1="ZFA", t2="ZFC"))
        self.assertIn("Une même devise de négociation n’établit ni la même exposition au change des positions ni la même politique de couverture.", fr)
        self.assertIn("Positions par devise de marché (datées)", fr)

    # ---------------------------------------------------------------- R0344-YH-FXMARK-01: the hedging marker follows the text, not the field's presence
    def test_fx_policy_marker_is_stated_only_when_a_policy_is_stated(self):
        got = {t: re.findall(r'data-fx-policy="(\w+)"', self.page(CV.v_etf, "en", t=t)) for t in CAT["etfs"]}
        self.assertEqual(got, {"ZFA": ["NOT_STATED"], "ZFB": ["NOT_STATED"], "ZFC": ["STATED"], "ZFD": ["NOT_STATED"]})   # failed on cb0937ea: ZFA, ZFB STATED

    # ---------------------------------------------------------------- funds with no recorded weight (ZGD attribution)
    def test_company_card_says_what_each_unweighted_fund_can_show(self):
        en = self.page(CV.v_company, "en", t="ZQA")
        got = dict((f, s) for s, f in re.findall(r'data-attribution="(\w+)" data-fund="(\w+)"', en))
        self.assertEqual(got, {"ZFB": "NOT_IN_COMPLETE_FILE", "ZFC": "UNKNOWN_PARTIAL_SNAPSHOT", "ZFD": "UNKNOWN_NO_HOLDINGS"})   # failed on cb0937ea: absent
        t = text(en)
        self.assertIn("ZFC unknown: only the top positions are shown and this issuer is not among them; that does not show it is not held 2 lines (22.50 %) shown, 2026-11-30", t)
        self.assertIn("ZFB no line of the complete sponsor file maps to this issuer complete sponsor file, 2027-01-04", t)
        self.assertIn("a fund missing from the ‘Held in’ table is not shown to be a fund that does not hold the company", t)
        b = self.page(CV.v_company, "en", t="ZQB")                                         # a line in a complete file with no weight on the card is said so
        self.assertIn('data-attribution="LINE_IN_FILE_NOT_RECORDED" data-fund="ZFB"', b)
        self.assertIn("complete sponsor file, 2027-01-04 · 70.00 %", text(b))
        fr = text(self.page(CV.v_company, "fr", t="ZQA"))
        self.assertIn(f"inconnu{NB}: seules les principales positions sont indiquées", fr)
        self.assertIn("2 lignes (22,50 %) indiquées, 2026-11-30", fr)

    # ---------------------------------------------------------------- one dated observation is not a listing interval
    def test_header_line_says_how_it_is_known(self):
        a = text(self.page(CV.v_company, "en", t="ZQA"))
        self.assertIn("XTSE:ZQA:CAD (observed in the ZFA holdings file dated 2027-01-04; one date only, not a listing interval)", a)   # failed on cb0937ea
        self.assertIn("XTSE:ZQB:CAD (from issuer-document quotations; no listing interval stated)", text(self.page(CV.v_company, "en", t="ZQB")))
        fr = text(self.page(CV.v_company, "fr", t="ZQA"))
        self.assertIn(f"(observée dans le fichier des positions du FNB ZFA daté du 2027-01-04{NB}; une seule date, pas une période d’inscription)", fr)

    def test_corporate_actions_none_recorded_is_not_none_occurred(self):
        a = self.page(CV.v_company, "en", t="ZQA")
        self.assertIn('data-corporate-actions="NONE_RECORDED"', a)
        self.assertIn("Corporate actions: none recorded on this card. The card was not built from a corporate-action search, so an absence here is not evidence that none occurred.", text(a))
        b = self.page(CV.v_company, "en", t="ZQB")
        self.assertIn('data-corporate-actions="RECORDED"', b); self.assertIn("fictional name change on 2020-01-01 — older documents use the former name", text(b))
        self.assertIn(f"Opérations sur titres{NB}: aucune inscrite sur cette fiche.", text(self.page(CV.v_company, "fr", t="ZQA")))

    def test_nothing_is_written(self):
        before = sorted((p.relative_to(self.d.root), p.stat().st_mtime_ns) for p in self.d.root.rglob("*") if p.is_file())
        for t in CAT["companies"]:
            self.page(CV.v_company, "en", t=t)
        for t in CAT["etfs"]:
            self.page(CV.v_etf, "fr", t=t)
        self.page(CV.v_compare, "en", t1="ZFA", t2="ZFD")
        self.assertEqual(before, sorted((p.relative_to(self.d.root), p.stat().st_mtime_ns) for p in self.d.root.rglob("*") if p.is_file()))


if __name__ == "__main__":
    unittest.main()
