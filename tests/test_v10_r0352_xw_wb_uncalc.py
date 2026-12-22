"""R03-52 xw (MASTER s5, return safety; XW-WB-UNCALC-02): the unrecalculated-copy warning is visible on the funding workbook's export
page, on every return state (preview, no edit, stale) and on every recovery (refused) screen, in English and French; a retry names the
exact copy it inspected (SHA-256 of the bytes in the returned-workbook folder) and never turns a missing recalculation into a verified balance.
Expected texts are written here (not read from the product). FICTIONAL figures; Claude worker xw; developer evidence."""
import hashlib
import html
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0351_xw_wb_return_robust import Base as _Base, mod  # noqa: E402
from test_v10_r0351_xw_fx_live import edited  # noqa: E402
from v9.delta import wbfund_view as WBV  # noqa: E402

WARN = {"en": "A copy saved without recalculation (Calculate Now in Excel) stores no calculated result. YUCLAW never uses the spreadsheet’s figures: it recalculates every value from the permitted inputs when the workbook is returned, and shows a missing recalculation as NOT recalculated, never as a verified balance.",
        "fr": "Une copie enregistrée sans recalcul (Calculer maintenant dans Excel) ne contient aucun résultat calculé. YUCLAW n’utilise jamais les chiffres du tableur : il recalcule chaque valeur à partir des entrées permises au retour du classeur et affiche un recalcul manquant comme NON recalculé, jamais comme un solde vérifié."}


class Uncalc(_Base):
    def raw(self, lang, q):
        out = WBV.v_wbfund(self.d, lang, q, "tok"); return out.decode() if isinstance(out, bytes) else out

    def where(self, page):
        return re.findall(r'data-uncalc="([a-z]+)"', page)

    def text(self, page):
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))

    def returned(self, data, lang, name="r.xlsx"):
        (self.inbox / name).write_bytes(data); return self.raw(lang, {"pid": [self.proj["id"]], "wf": [name]})

    def test_export_page_warns_in_both_languages(self):
        self.export()
        for lang in ("en", "fr"):
            with self.subTest(lang=lang):
                p = self.raw(lang, {"pid": [self.proj["id"]]})
                self.assertEqual(self.where(p), ["export"]); self.assertIn(re.sub(r"\s+", " ", WARN[lang]), self.text(p))
                self.assertIn(html.escape(WARN[lang], quote=False), p)                      # raw: French no-break space before the colon kept

    def test_every_return_state_warns(self):
        _ex, data = self.export()
        cases = {"PREVIEW": edited(data, {"Inputs!F4": "8000"}), "NO_EDIT": data,
                 "REFUSED": edited(data, {"FX!L11": "=AMT_POO_OPS/1500"})}
        for lang in ("en", "fr"):
            for state, b in cases.items():
                with self.subTest(lang=lang, state=state):
                    p = self.returned(b, lang)
                    self.assertIn(f'data-wb-state="{state}"', p)
                    self.assertEqual(self.where(p), ["export", "recovery" if state == "REFUSED" else "return"]); self.assertEqual(self.text(p).count(re.sub(r"\s+", " ", WARN[lang])), 2)

    def test_refused_before_inspection_is_a_recovery_screen_with_the_warning(self):
        for lang in ("en", "fr"):
            with self.subTest(lang=lang):
                p = self.returned(b"not a workbook", lang, "broken.xlsx")
                self.assertIn('data-wb-state="REFUSED"', p); self.assertEqual(self.where(p), ["export", "recovery"])

    def test_retry_names_the_exact_copy_and_keeps_the_original(self):
        _ex, data = self.export(); orig = self.snap()
        first, second = edited(data, {"Inputs!F4": "8000"}), edited(data, {"Inputs!F4": "7200"})
        for b in (first, second):                                                   # the person saves again under the same name and retries
            p = self.returned(b, "en", "retry.xlsx")
            self.assertEqual(re.findall(r'data-wb-file-sha256="([0-9a-f]{64})"', p), [hashlib.sha256(b).hexdigest()])
            self.assertIn("NOT recalculated", self.text(p)); self.assertNotIn("verified balance:", self.text(p))
        self.assertEqual(self.snap(), orig)                                         # inspection wrote nothing; the exported original is preserved


if __name__ == "__main__":
    unittest.main()
