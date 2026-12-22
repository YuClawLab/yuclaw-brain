"""R03-52 xw follow-up (lead request after 7bccc364).
  XW-WB-SAVED-01  a second return of a file whose same edit was already saved still offered "Save as a new draft" (WB.save then wrote no
                  draft): the page must not offer an action that cannot happen. It now shows the file as already saved, with a link to the
                  saved draft, EN and FR, and no save form; nothing is written.
  XW-WB-FRTYPO-01 French text written by the workbook generator (Result!A2 in templates 1 and 2, the "unité du plan" header) used a
                  straight apostrophe and an ordinary space before ";" and ":". It now uses ’ and U+00A0; formulas and values are unchanged.
Expected texts are written here. FICTIONAL figures; Claude worker xw; developer evidence."""
import html
import io
import pathlib
import re
import sys
import unittest

from openpyxl import load_workbook

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0351_xw_wb_return_robust import Base as _Base  # noqa: E402
from test_v10_r0351_xw_fx_live import edited  # noqa: E402
from v9.delta import fplan as FP, research as R, wbfund as WB, wbfund_view as WBV  # noqa: E402

SAVED = {"en": "Already saved: this same edit is draft {cid} v{crev}. Nothing more can be saved from this file.",
         "fr": "Déjà enregistré : cette même modification est le brouillon {cid} v{crev}. Rien de plus ne peut être enregistré à partir de ce fichier."}
OPEN = {"en": "Open the saved draft", "fr": "Ouvrir le brouillon enregistré"}


def norm(s):
    return re.sub(r"\s+", " ", s)


class SavedOnce(_Base):
    def page(self, data, lang, name):
        (self.inbox / name).write_bytes(data)
        out = WBV.v_wbfund(self.d, lang, {"pid": [self.proj["id"]], "wf": [name]}, "tok"); return out.decode() if isinstance(out, bytes) else out

    def test_second_return_shows_saved_draft_and_offers_no_save(self):
        _ex, data = self.export("en"); b = edited(data, {"Inputs!F4": "8000"})
        ins = self.inspect(b); res = WB.save(self.d, ins, ins["preview_id"], project=self.proj["id"], data=b); self.assertEqual(res["state"], "SAVED")
        kids = [r for r in self.st.records("FUNDING_PLAN") if (r["body"].get("derived_from") or {}).get("workbook_return")]; self.assertEqual(len(kids), 1)
        cid, crev = kids[0]["id"], kids[0]["revision"]; before = self.snap()
        same_edit_other_bytes = edited(data, {"Inputs!F4": 8000})                         # the same edit typed as a number: different bytes
        for lang in ("en", "fr"):
            for name, f in (("again.xlsx", b), ("again2.xlsx", same_edit_other_bytes)):
                with self.subTest(lang=lang, name=name):
                    p = self.page(f, lang, name); t = norm(html.unescape(re.sub(r"<[^>]+>", " ", p)))
                    self.assertNotIn("/project/wbfund/save", p)
                    self.assertIn(f'data-wb-consumed="ALREADY_SAVED" data-wb-child="{cid}@{crev}"', p)
                    self.assertIn(norm(SAVED[lang].format(cid=cid, crev=crev)), t); self.assertIn(OPEN[lang], t)
                    self.assertRegex(p, r'href="/project/funding\?[^"]*plan=' + re.escape(cid))
        self.assertEqual(self.snap(), before)
        self.assertEqual(len([r for r in self.st.records("FUNDING_PLAN") if (r["body"].get("derived_from") or {}).get("workbook_return")]), 1)


class FrTypo(_Base):
    BAD = re.compile(r"'| [;:!?]")

    def texts(self, data):
        wb = load_workbook(io.BytesIO(data)); return {f"{ws.title}!{c.coordinate}": c.value for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str)}

    def test_template2_french_generator_text(self):
        _ex, data = self.export("fr"); tx = self.texts(data)
        self.assertEqual(tx["Result!A2"], "Résultat brut de l’application ; YUCLAW recalcule le plan dans son unité et ne convertit rien")
        hdr = [v for v in tx.values() if "(unité du plan" in v]; self.assertTrue(hdr)
        for v in hdr:
            self.assertNotRegex(v, self.BAD, v); self.assertIn("rien n’est converti", v)
        _ex_en, data_en = self.export("en"); en = self.texts(data_en)
        self.assertEqual({k: v for k, v in tx.items() if str(v).startswith("=")}, {k: v for k, v in en.items() if str(v).startswith("=")})    # formulas unchanged

    def test_template1_french_generator_text(self):
        pl = FP._base("xw t1 (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": [FP._pool("30")]}); pl.update(money_unit="USD", currency="USD", semantics="yuclaw.fplan-semantics/4.1", horizon_end="2027-12-31")
        pl["obligations"] = [dict(FP._ob("PAY", 2, "6", label="Note (FICTIONAL)"), date="2027-03-31")]
        rec = FP.save(self.d, pl, FP.preview(pl)["token"], project=self.proj["id"])
        ex = WB.export(self.d, rec, project=self.proj["id"], editable=["ops"], lang="fr"); self.assertEqual(ex["body"]["template"], WB.TEMPLATE_ID)
        tx = self.texts((WB._folder(self.d) / ex["body"]["file"]).read_bytes())
        self.assertEqual(tx["Result!A2"], "Résultat brut de l’application ; YUCLAW recalcule le plan et arrondit au demi pair au centime")


if __name__ == "__main__":
    unittest.main()
