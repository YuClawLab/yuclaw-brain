"""R03-40 worker we (order item 8), DEF-WE-01: on a FRENCH company card, the six-element listing table printed the sponsor-file
citation in English ("XEG holdings file, 2026-11-02") and showed issuer quotations without the French original-excerpt label that the
rest of the card uses (canada_view._q). Found while rendering the catalog patch v2 in EN/FR. The English page is unchanged.
Fictional, isolated workspace: the practice catalog plus fictional fields written by this test."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import canada_view as CV, desk as K, events_view as EV, practice as PR, prep as PRP

CARD = {"ticker": "ZZNR", "name": "Northern Resources (FICTIONAL)", "issuer_key": "fictional:ZZNR",
        "listing": {"status": "TSX_CAD_LINE_OBSERVED_IN_SPONSOR_FILE", "listing_id": "XTSE:ZZNR:CAD", "next_source": None, "evidence": [
            {"quote": "Northern Resources common shares trade on the Toronto Stock Exchange (TSX) under the symbol ZZNR", "url": "fictional:annual-report"},
            {"fund": "ZZEF", "as_of": "2026-10-29", "weight": "1.00", "completeness": "COMPLETE", "status": "OBSERVED_IN_SPONSOR_FILE", "mic": "XTSE",
             "exchange": "Toronto Stock Exchange", "trading_currency": "CAD", "valuation_currency": "CAD", "tsx_cad_line": True}]}}


class ListingCiteFr(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp()); self.ws = self.tmp / "ws"; PRP.init(self.ws, label="R03-40 we test (FICTIONAL)")
        c = PR.catalog(); z = c["companies"]["ZZNR"]
        z.update({k: v for k, v in CARD.items() if k != "ticker"}); z.update({"exposure": "fictional", "reporting_currency": "CAD (fictional)", "card_status": "FICTIONAL", "etf_weights": [], "observations": [], "gaps": []})
        (self.ws / "desk/canada/CATALOG_v1.json").write_text(json.dumps(c, ensure_ascii=False)); (self.ws / "desk/canada/CURRENT.txt").write_text("CATALOG_v1.json\n")
        self.d = K.Desk(self.ws / "desk")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def table(self, lang):
        h = CV.v_company(self.d, lang, {"t": ["ZZNR"]}).decode("utf-8")
        a = h.index("data-listing="); return h[a:h.index("</table>", a)]

    def test_fr_sponsor_file_citation_is_french(self):
        fr = self.table("fr")
        self.assertNotIn("holdings file", fr)                                                   # failed on 3d5ea69a: 'ZZEF holdings file, 2026-10-29'
        self.assertIn("fichier des positions du FNB ZZEF, 2026-10-29", fr)

    def test_fr_issuer_quotation_is_labelled_as_original_english(self):
        fr = self.table("fr")
        self.assertIn("extrait original (anglais)\u00a0: «\u00a0Northern Resources common shares trade", fr)  # failed on 3d5ea69a: bare English quotation; R03-42 wf (WF-01): no-break spaces (French typography rule)

    def test_en_table_is_unchanged(self):
        en = self.table("en")
        self.assertIn("ZZEF holdings file, 2026-10-29", en)
        self.assertIn("Northern Resources common shares trade on the Toronto Stock Exchange (TSX) under the symbol ZZNR", en)
        self.assertNotIn("extrait original", en); self.assertNotIn("“Northern", en)

    def test_values_and_states_are_not_translated(self):
        fr = self.table("fr")
        for v in ('data-dimension="trading_currency" data-state="SUPPORTED"', "CAD", "ZZNR", 'data-dimension="effective_interval" data-state="NOT_ESTABLISHED"'):
            self.assertIn(v, fr)

    def test_hostile_text_stays_escaped(self):
        card = json.loads(json.dumps(CARD)); card["listing"]["evidence"][0]["quote"] = "<script>x</script> Northern Resources TSX ZZNR"
        card["listing"]["evidence"][1]["fund"] = "<b>ZZ</b>"
        h = EV.card_listing_html("fr", card)
        self.assertNotIn("<script>", h); self.assertNotIn("<b>ZZ</b>", h); self.assertIn("&lt;b&gt;ZZ&lt;/b&gt;", h)


if __name__ == "__main__":
    unittest.main()
