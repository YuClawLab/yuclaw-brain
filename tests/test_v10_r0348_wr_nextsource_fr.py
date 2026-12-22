"""R03-48 wr (R0348-WR-NEXTSOURCE-FR-01, from R0344-YH-HXE-NEXTSOURCE / R0344-YH-ZGD-MRFP-STALE). worker check (Claude). FICTIONAL card rows only.

Before (30f57341): the two phrases proposed for the HXE next source and the ZGD unknown list had no French, so an ETF card in French would show them
in English the moment the owner applied the proposed catalog patch. After: the French page shows the French phrase; the English page is unchanged.
The French expected text was written by hand for this test, not read from product output."""
import html
import json
import pathlib
import re
import shutil
import tempfile
import unittest

from v9.delta import canada_view as CV, desk as K, prep as PRP

HXE_EN = "quarterly portfolio disclosure as at 2026-09-30 (collateral and swap positions nearest the cutoff); the 2026 interim report (positions at 2026-06-30) is archived"
HXE_FR = "divulgation trimestrielle du portefeuille au 2026-09-30 (garanties et positions de swap les plus proches de la date limite) ; le rapport intermédiaire 2026 (positions au 2026-06-30) est archivé"
ZGD_EN = "holdings near the cutoff: the 2026 semi-annual management report of fund performance (period ended 2026-06-30) has not been retrieved"
ZGD_FR = "positions proches de la date limite : le rapport semestriel de la direction sur le rendement du fonds 2026 (période close le 2026-06-30) n'a pas été récupéré"


def etf(t, **kw):
    c = {"schema": "yuclaw.etf.card/1", "ticker": t, "listing_id": f"XTSE:{t}:CAD", "sponsor": "Fictional Sponsor", "pool": "energy", "exposure": f"Fictional exposure {t}", "structure": "physical_equity",
         "trading_currency": "CAD", "fees": [], "observations": [], "holdings": None, "unknown": [], "sources": [], "fx_policy": None, "distribution_policy": None}
    c.update(kw)
    return c


CAT = {"schema": "yuclaw.canada.catalog/1", "issuer_keys": {}, "look_through": {}, "overlap": {}, "checks": {}, "companies": {},
       "etfs": {"ZXS": etf("ZXS", structure="synthetic_total_return_swap", holdings_unavailable="fictional swap fund: the swap positions are not on the page", next_source=HXE_EN),
                "ZXG": etf("ZXG", holdings={"as_of": "2025-11-30", "completeness": "PARTIAL", "weight_total": "10.00", "rows": [{"ticker": "ZQA", "name": "A", "asset_class": "Equity", "weight": "10.00"}]}, unknown=[ZGD_EN])}}


def text(b):
    return html.unescape(re.sub(r"<[^>]+>", " ", b.decode() if isinstance(b, bytes) else b))


class ProposedPhrasesAreBilingual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="r0348wr_nsfr_")
        ws = pathlib.Path(cls.tmp) / "ws"; PRP.init(ws, label="R03-48 wr next-source FR (FICTIONAL)")
        (ws / "desk/canada").mkdir(parents=True, exist_ok=True)
        (ws / "desk/canada/CATALOG_v7.json").write_text(json.dumps(CAT, ensure_ascii=False)); (ws / "desk/canada/CURRENT.txt").write_text("CATALOG_v7.json\n")
        cls.desk = K.Desk(ws / "desk")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def page(self, t, lang):
        return text(CV.v_etf(self.desk, lang, {"t": [t]}))

    def test_french_next_source_is_french(self):
        p = self.page("ZXS", "fr")
        self.assertIn(HXE_FR, p)
        self.assertNotIn("quarterly portfolio disclosure", p)

    def test_french_unknown_is_french(self):
        p = self.page("ZXG", "fr")
        self.assertIn(ZGD_FR, p)
        self.assertNotIn("semi-annual management report", p)

    def test_english_pages_show_the_english_phrase(self):
        self.assertIn(HXE_EN, self.page("ZXS", "en"))
        self.assertIn(ZGD_EN, self.page("ZXG", "en"))


if __name__ == "__main__":
    unittest.main()
