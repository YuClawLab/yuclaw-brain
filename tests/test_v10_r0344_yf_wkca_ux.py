"""R03-44 yf (R0342-WK-CA-01 user-experience gaps; order §13 'source replacement'). Worker check (Claude), not independent. FICTIONAL.
The approved rule is kept: a newer issuer report at a DIFFERENT address is never matched to a saved company link automatically (widening is
owner-reserved). What was misleading: the CURRENT link offered no recheck, the recheck page said 'Nothing has changed since this link was
saved' and offered no way to choose a document. Now a CURRENT statement link offers 'check the quotation in another document', the page says
that another address is never matched automatically, and lists the archived documents to choose from."""
import json
import pathlib
import sys
import unittest

from v9.delta import etf_view as EV

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0339_wc_transitions as WC  # noqa: E402


class OtherAddressReport(WC.Base):
    def test_current_link_offers_an_explicit_document_choice(self):
        n2 = self.add("n2.html", WC.NOTE.format(a=WC.INTRO, b=WC.QUOTE), "ZZNR", "fictional:t/notice-2027-03", "2027-03-02")      # another address
        self.assertEqual(self.states()[(self.pid, "ZZEF")], ("CURRENT", []))                     # the rule is unchanged: no automatic cross-address claim
        for lang in ("en", "fr"):
            proj = WC.page(EV.v_etf(self.d, lang, {"pid": [self.pid]}, "x"))
            self.assertIn(f'data-recheck-other="{self.cl}"', proj)                                  # cb0937ea: no recheck offered on a CURRENT link
            html = self.recheck_page(lang)
            self.assertNotIn("Nothing has changed since this link was saved", html); self.assertNotIn("Rien n’a changé depuis l’enregistrement de ce lien", html)
            self.assertIn("data-document-choice=", html); self.assertIn(f'value="{n2}"', html)       # cb0937ea: no document choice
            html = self.recheck_page(lang, sha=n2, cdate="2027-03-02"); self.assertIn('data-locate="FOUND"', html); self.assertIn('data-save-offered="1"', html)
        v1 = json.dumps(self.st.get(self.cl, 1), sort_keys=True)
        x, r = self.recheck_save(sha=n2, cdate="2027-03-02"); self.assertEqual(r[0], "redirect")
        h = self.st.history(self.cl); self.assertEqual(h[-1]["body"]["condition"]["statement"]["doc_sha256"], n2); self.assertEqual(json.dumps(self.st.get(self.cl, 1), sort_keys=True), v1)


if __name__ == "__main__":
    unittest.main()
