"""R03-39 W04 (worker wd): two catalog-card display defects found while disposing of the 82 reconciliation items.
DEF-WD-01: an ETF card without sponsor identity evidence printed no unit class / series line at all, so an unstated share class was hidden
           (six of the ten catalog ETFs). Every ETF card now says its class/series, or that none is stated (EN/FR).
DEF-WD-02: the company card's listing-evidence line attributed every quotation to the FIRST evidence document's address; a quotation from
           an issuer web page was shown with the address of the annual report. Each quotation now carries its own address.
Fictional, isolated workspace: the practice catalog plus fictional fields written by this test."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import canada_view as CV, desk as K, practice as PR, prep as PRP


class Cards(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp()); self.ws = self.tmp / "ws"; PRP.init(self.ws, label="R03-39 wd test (FICTIONAL)")
        c = PR.catalog()
        c["etfs"]["ZZPT"]["share_class"] = "units; no class or series is named (ETF Facts dated 2026-06-19)"
        z = c["companies"]["ZZNR"]
        z.update({"listing": {"status": "TSX_CAD_LINE_FROM_ISSUER_DOCUMENT", "listing_id": "XTSE:ZZNR:CAD", "next_source": None, "evidence": [
            {"quote": "Northern Resources common shares trade on the Toronto Stock Exchange (TSX) under the symbol ZZNR", "url": "fictional:annual-report"},
            {"quote": "TSX:ZZNR CAD $1.00 Wed Jan 06", "url": "fictional:issuer-quote-page"}]},
            "issuer_key": "fictional:ZZNR", "exposure": "fictional", "reporting_currency": "CAD (fictional)", "card_status": "FICTIONAL", "etf_weights": [], "observations": [], "gaps": []})
        z.setdefault("name", "Northern Resources (FICTIONAL)")
        (self.ws / "desk/canada/CATALOG_v1.json").write_text(json.dumps(c, ensure_ascii=False)); (self.ws / "desk/canada/CURRENT.txt").write_text("CATALOG_v1.json\n")
        self.d = K.Desk(self.ws / "desk")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def page(self, fn, lang, t):
        return fn(self.d, lang, {"t": [t]}).decode("utf-8")

    def test_def_wd_01_unstated_share_class_is_said_to_be_unstated(self):
        en = self.page(CV.v_etf, "en", "ZZEF"); fr = self.page(CV.v_etf, "fr", "ZZEF")
        self.assertIn('data-share-class="NOT_STATED"', en); self.assertIn("Share class: <span", en); self.assertIn("not stated", en)
        self.assertIn('data-share-class="NOT_STATED"', fr); self.assertIn("Catégorie de parts", fr); self.assertIn("non indiquée", fr)

    def test_def_wd_01_stated_share_class_is_shown(self):
        en = self.page(CV.v_etf, "en", "ZZPT")
        self.assertIn('data-share-class="STATED"', en); self.assertIn("units; no class or series is named (ETF Facts dated 2026-06-19)", en)

    def test_def_wd_02_each_quotation_carries_its_own_address(self):
        for lang, lab in (("en", "Evidence"), ("fr", "Preuve")):
            h = self.page(CV.v_company, lang, "ZZNR")
            a = h.index(f'<p class="mut">{lab}{chr(160) + ":" if lang == "fr" else ":"} '); p_ = h[a:h.index("</p>", a)]   # the listing-evidence line (R03-40 wb: French colon after a no-break space)
            i1, i2 = p_.find("Northern Resources common shares trade"), p_.find("TSX:ZZNR CAD $1.00")
            self.assertTrue(0 < i1 < i2)
            self.assertIn("fictional:annual-report", p_[i1:i2])                                 # the first quotation's own address follows it
            self.assertIn("fictional:issuer-quote-page", p_[i2:])                               # the web-page quotation carries its own address
            self.assertNotIn("fictional:annual-report", p_[i2:])                                # and is not attributed to the report

if __name__ == "__main__":
    unittest.main()
