"""R03-44 yf (XA-INT-MC2-MC4, order §13 'source currency and unit', 'derived financial value'). Worker check (Claude), not independent. FICTIONAL.
MC2 is not a defect: a '1,000' cell under '(in thousands of Canadian dollars)' IS 1 CAD million (the check reads the caption's scale; a
'1000 CAD_million' citation of that cell does not match). MC4 is confirmed in part: the check computed the number's own reading (SIGN_OPPOSITE
for a '(65)' cell cited as 65; INCONSISTENT for a wrong scale) but the citation-check page showed only the context fields, so a field-complete
check read SUPPORTED. The page now states the number's reading next to the fields. Display only: ctxbind.check state and digest unchanged."""
import unittest

from v9.delta import context_view as CV, ctxbind as CB, practice as PR, tables as TB


def _cell(doc, label, caption_word):
    for t in doc["tables"]:
        if caption_word in (t.get("caption") or ""):
            for row in t["rows"]:
                if row["label"].startswith(label):
                    return t["index"], row["row"], row["values"][0]["col"]
    raise AssertionError(label)


class QuantityReadingShown(unittest.TestCase):
    CASES = (("Deferred charges", "thousands", "1", "COMPATIBLE"), ("Deferred charges", "thousands", "1000", "INCONSISTENT"),
             ("Capital expenditures", "millions", "65", "SIGN_OPPOSITE"), ("Capital expenditures", "millions", "-65", "COMPATIBLE"))

    def test_cases(self):
        raw = PR.DOCS["zznr_q3.htm"][3].encode(); doc = TB.extract(raw)
        for label, cap, val, want in self.CASES:
            with self.subTest(label=label, value=val):
                ti, ri, ci = _cell(doc, label, cap); pr = CB.propose(raw, ti, ri, ci)
                res = CB.check({"locator": pr["locator"], "fields": pr["fields"], "quote": label}, {"currency": "CAD", "period": {"type": "DURATION", "end": "2026-09-30"}}, raw,
                               cite_value=val, cite_unit="CAD_million", quote=label)
                self.assertEqual(res["quantity"]["state"], want)
                self.assertEqual(res["state"], "PARTLY_CHECKED")                                     # the stored check state is not changed by this repair
                for lang in ("en", "fr"):
                    html = CV._result(lang, {"state": "SUPPORTED", "fields": res["fields"], "quantity": res["quantity"]})
                    shown = 'data-quantity-state="%s"' % want in html
                    self.assertEqual(shown, want != "COMPATIBLE", (lang, html[:300]))               # cb0937ea: never shown
                    if shown and lang == "fr":
                        self.assertIn(" :", html); self.assertNotIn(" :", html.replace(" :", ""))


if __name__ == "__main__":
    unittest.main()
