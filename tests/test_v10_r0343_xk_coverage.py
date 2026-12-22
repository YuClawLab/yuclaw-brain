"""R03-43 xk (R0343-XK-COV-01): the coverage table of a dated holdings snapshot keeps each kind of non-issuer weight apart.

Before: a sponsor file's 'Cash Collateral and Margins' and 'Futures' lines, and the weight the document does not state, were all folded
into one 'Not attributed to an issuer' figure, together with listing-only equity, so a reader could not tell collateral, derivatives and
missing attribution apart (order §11 item 3). A file whose own weights total more than 100% was shown without saying so.
After: one 'of which' row per kind, under the document's own label (never reclassified), and a note when the stated total is over 100%;
the saved snapshot and coverage_summary (used by packages) are unchanged.
Expected values: evidence xk/EXPECTED_COVERAGE_PARTS_R03_43.json (tools/expected_coverage_parts_r0343_xk.py, no product import).
All data FICTIONAL. worker check (Claude)."""
import html
import pathlib
import re
import shutil
import tempfile
import unittest
from decimal import Decimal as D

from v9.delta import desk as K, etf_view as EV, etfrel as ER, holdings_view as HV, prep as PRP, rproject as P

NB = " "
HEAD = '﻿Fund Holdings as of,"Dec 31, 2026"\n \nTicker,Name,Sector,Asset Class,Market Value,Weight (%),Notional Value,Shares,Price,Location,Exchange,Currency,FX Rate,Market Currency\n'
ROW = lambda tk, nm, ac, w: f'"{tk}","{nm}","Energy","{ac}","{w}","{w}","{w}","10.00","1.00","Canada","Toronto Stock Exchange","CAD","1.00","CAD"\n'
A = HEAD + ROW("QQ", "NORTHERN RESOURCES", "Equity", "12.50") + ROW("RR", "R CORP", "Equity", "30.00") + ROW("CAD", "CAD CASH", "Cash", "0.40") \
    + ROW("MARGIN", "CAD MARGIN", "Cash Collateral and Margins", "0.30") + ROW("FUT", "FICTIONAL INDEX FUTURE", "Futures", "0.05")
B = HEAD + ROW("QQ", "NORTHERN RESOURCES", "Equity", "60.01") + ROW("RR", "R CORP", "Equity", "39.91") + ROW("CAD", "CAD CASH", "Cash", "0.10")
EXPECTED = {"A": {"not_issuer_attributed": "0.871", "parts": [("OTHER", "Cash Collateral and Margins", "0.003"), ("OTHER", "Futures", "0.0005"), ("UNKNOWN", "", "0.5675")], "over_100": False},
            "B": {"not_issuer_attributed": "0.3991", "parts": [], "over_100": True}}


def text(h):
    return re.sub(r"[ \t\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


class Coverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xkcov_")); ws = cls.tmp / "ws"; PRP.init(ws, label="R03-43 xk coverage (FICTIONAL)")
        cls.sha = {}
        for k, body, fund in (("A", A, "ZZA"), ("B", B, "ZZB")):
            p = cls.tmp / f"{k}.csv"; p.write_text(body, encoding="utf-8")
            cls.sha[k] = PRP.add_document(ws, p, ticker=fund, name=f"{fund} (FICTIONAL)", url=f"fictional:cov/{k}", published="2027-01-05", retrieved="2027-01-05T00:00:00Z", title=f"FICTIONAL {k}", form="FICTIONAL")["sha256"]
        cls.d = K.Desk(ws / "desk"); cls.pid = P.create(cls.d, name="coverage (FICTIONAL)", question="q")["id"]
        cls.q = {k: {"pid": cls.pid, "sha": cls.sha[k], "mode": "CSV", "fund": f, "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "MARKET_VALUE", "cov": "COMPLETE", "map": "QQ=ZZNR"} for k, f in (("A", "ZZA"), ("B", "ZZB"))}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def snap(self, k):
        return HV.snapshot(self.d, {x: [v] for x, v in self.q[k].items()})

    def page(self, k, lang):
        return HV.v_holdings(self.d, lang, {x: [v] for x, v in (self.q[k] | {"go": "1"}).items()}, "x").decode("utf-8")

    def test_parts_kept_apart_under_the_documents_own_labels(self):
        for k in ("A", "B"):
            s = self.snap(k); cov = ER.coverage_summary(s)
            self.assertEqual(D(cov["not_issuer_attributed"]), D(EXPECTED[k]["not_issuer_attributed"]))
            self.assertEqual([(x["type"], x["label"], D(x["weight"])) for x in HV.coverage_parts(s)], [(t, lab, D(w)) for t, lab, w in EXPECTED[k]["parts"]])

    def test_preview_page_shows_each_part_en_and_fr(self):
        h = self.page("A", "en")
        got = re.findall(r'data-cov-part="(\w+)" data-cov-part-label="([^"]*)" data-cov-part-weight="([^"]*)"', h)
        self.assertEqual([(t, lab, D(w)) for t, lab, w in got], [(t, lab, D(w)) for t, lab, w in EXPECTED["A"]["parts"]])
        t = text(h)
        self.assertIn("of which — other position, as the document labels it “Cash Collateral and Margins” 0.30%", t)
        self.assertIn("of which — other position, as the document labels it “Futures” 0.05%", t)
        self.assertIn("of which — weight the document does not state (100% minus its stated total) 56.75%", t)
        f = text(self.page("A", "fr"))
        self.assertIn(f"dont — autre position, selon le libellé du document «{NB}Cash Collateral and Margins{NB}»", f)
        self.assertIn(f"pondération que le document n’indique pas (100{NB}% moins son total indiqué)", f)

    def test_over_100_percent_is_said_not_rescaled(self):
        h = self.page("B", "en"); self.assertIn('data-cov-over-100="1.0002"', h)
        self.assertIn("The document's own weights total more than 100%; shown as stated, never rescaled.", text(h))
        f = self.page("B", "fr"); self.assertIn(f"totalisent plus de 100{NB}%{NB}; affichées telles quelles", text(f))
        self.assertNotIn("data-cov-over-100", self.page("A", "en")); self.assertNotIn("data-cov-part=", h)

    def test_saved_snapshot_and_summary_unchanged_and_relationship_page_shows_parts(self):
        q = dict(self.q["A"]); q["token"] = HV._token(self.snap("A"))
        r = HV.post(self.d, "/project/holdings/save", q, {}, "en", "x"); self.assertEqual(r[0], "redirect")
        b = EV._snaps(self.d, self.pid)["ZZA"]["body"]
        self.assertNotIn("parts", ER.coverage_summary(b)); self.assertEqual(b["positions"], self.snap("A")["positions"]); self.assertNotIn("coverage_parts", b)
        h = EV.v_etf(self.d, "en", {"pid": [self.pid]}, "x").decode("utf-8")
        self.assertIn('data-cov-part="OTHER" data-cov-part-label="Futures"', h)


if __name__ == "__main__":
    unittest.main()
