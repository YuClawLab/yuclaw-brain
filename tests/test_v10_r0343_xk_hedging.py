"""R03-43 xk (WF-06): currency hedging in every ETF return-comparison result view. worker check (Claude). FICTIONAL documents only.
On 4cfc2a72 a hedged and an unhedged CAD line compared SAME_BASIS and only one note at the bottom of /project/etfcmp said hedging is not
recorded: the result heading, the difference line, the saved list, the library result, the package row and the received page did not.
/canada/compare answered "Yes: the five elements are stated and equal" with no hedging policy on either card.
Now every view says hedging is not established; the saved /1 result, its digest and its state are unchanged (a hedging field is an
owner/contract decision: isolated /2 proposal in the R03-43 xk evidence)."""
import html
import io
import json
import pathlib
import re
import tempfile
import unittest
import zipfile

from v9.delta import dated_evidence as DE, desk as K, etf as EF, etfcmp_view as EC, events_view as EV, prep as PRP, rproject as P

NB = " "
PIN_R10 = "e82064aecd322c5055eff0d8099f6e8b14455a188ef94918bc95266b7ba585a8"      # R10 pair digest, computed on 3dee21eb (R03-42 wf) and unchanged since
PAGE = """<html><body><p><b>FICTIONAL CONTROL DOCUMENT - NOT A REAL FUND</b></p><h1>{name}</h1>
<p>Average annual total returns (%) as at December 31, 2026.</p><p>Performance is based on net asset value (NAV).</p><p>Distributions are reinvested.</p><p>Returns are net of fees.</p>
<p>{hedge}</p>
<table><tr><th></th><th>1y</th><th>3y</th></tr><tr><td>NAV total return (%)</td><td>{n1}</td><td>{n3}</td></tr></table></body></html>"""


def text(h):
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


def st(v):
    return {"state": "STATED", "value": v, "quote": f"FICTIONAL {v}"}


def ro(ticker="ZZA", val="12.50", **kw):
    o = {"schema": EF.RETURN_OBS_SCHEMA, "side": "A", "fund": {"ticker": ticker, "mic": "XTSE", "share_class": "units", "trading_currency": "CAD", "identity_basis": "DECLARED"},
         "value": {"raw": val, "read_from": "CELL"}, "interval": {"header": "1y", "months": 12}, "period_end": st("2026-09-30"), "measure": st("ANNUALIZED"), "price_nav": st("NAV"),
         "reinvestment": st("REINVESTED"), "fee_treatment": st("NET_OF_FEES"), "unit": st("percent"), "split": {"value": "NO_CORPORATE_ACTION_KNOWN"},
         "fee": {"state": "STATED", "value_percent": "0.60", "quote": "Management expense ratio 0.60%", "period": "as at 2025-12-31"},
         "source": {"title": "FICTIONAL fund facts", "form": "FICTIONAL", "published": "2026-10-05", "doc_sha256": "0" * 64, "url": None, "locator": {"table": 0, "row": 1, "col": 1}, "row_label": "NAV total return (%)", "header": "1y"}}
    for k, v in kw.items():
        o[k] = (o[k] | v) if k == "fund" else v
    return o


def outside_forms(page: str, marker: str) -> bool:
    """The marker is printed: not inside a <form> (print CSS hides forms) and not in a .noprint element."""
    i = page.find(marker)
    before = page[:i]
    return i >= 0 and before.rfind("<form") <= before.rfind("</form>") and 'class="noprint"' not in page[before.rfind("<section"):i]


class LibraryResult(unittest.TestCase):
    def test_r10_hedging_not_recorded_digest_and_state_unchanged(self):
        a, b = ro(), ro("ZZB", "10.25")                                          # R10: ZZA CAD-hedged, ZZB unhedged, both CAD: /1 cannot say
        r = EF.compare_returns(a, b)
        self.assertEqual((r["state"], r["difference_pp"], r["result_digest"]), ("SAME_BASIS", "2.25", PIN_R10))
        self.assertEqual((r["hedging"]["state"], r["hedging"]["established"]), ("NOT_RECORDED", False))   # failed on 4cfc2a72: no hedging key
        s = EF.saved_result(r); self.assertNotIn("hedging", s); self.assertEqual(EF._rdigest(s), PIN_R10)
        self.assertEqual(EF.reproduce_returns({"a": a, "b": b, "result": s})["state"], "REPRODUCED")      # a pre-R03-43 saved body

    def test_every_state_carries_the_disclosure(self):
        for b in (ro("ZZB", "10.25", fund={"trading_currency": "USD"}), ro("ZZB", "10.25", reinvestment={"state": "NOT_STATED", "value": None, "quote": None})):
            r = EF.compare_returns(ro(), b); self.assertNotEqual(r["state"], "SAME_BASIS"); self.assertEqual(r["hedging"]["state"], "NOT_RECORDED")


class ResultPage(unittest.TestCase):
    def test_heading_line_and_difference_say_not_established(self):
        a, b = ro(), ro("ZZB", "10.25"); r = EF.compare_returns(a, b)
        en, fr = EC.result_html("en", "P1", a, b, r), EC.result_html("fr", "P1", a, b, r)
        self.assertIn('data-hedging="NOT_RECORDED" data-hedging-established="0"', en)          # failed on 4cfc2a72
        self.assertIn("Result: same stated basis — currency hedging not established", text(en))
        self.assertIn(f"Résultat{NB}: même base indiquée — couverture de change non établie", text(fr))
        self.assertIn("2.25 — may include a currency-hedge result (hedging not established)", text(en))
        self.assertIn(f"2,25 — peut inclure un résultat de couverture de change", text(fr))
        self.assertIn(f"Couverture de change{NB}: non établie.", text(fr))
        self.assertIn('data-hedging-not-recorded="1"', en)                                      # the R03-42 note is kept

    def test_incompatible_result_still_names_hedging_without_a_difference(self):
        a, b = ro(), ro("ZZB", "10.25", fund={"trading_currency": "USD"}); r = EF.compare_returns(a, b)
        en = EC.result_html("en", "P1", a, b, r)
        self.assertIn('data-hedging="NOT_RECORDED"', en); self.assertNotIn("data-hedging-short", en); self.assertNotIn("data-difference-pp", en)

    def test_saved_result_without_hedging_key_still_shows_it(self):
        a, b = ro(), ro("ZZB", "10.25"); s = EF.saved_result(EF.compare_returns(a, b))
        self.assertIn('data-difference-hedging="NOT_RECORDED"', EC.result_html("en", "P1", a, b, s))


def ws_with_docs():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xk_")); ws = tmp / "ws"; PRP.init(ws, label="R03-43 xk hedging (fictional)")
    sha = {}
    for tk, kw in (("FH", dict(name="Fund Hedged", hedge="The fund seeks to hedge its U.S. dollar exposure to the Canadian dollar.", n1="12.50", n3="5.00")),
                   ("FU", dict(name="Fund Unhedged", hedge="The fund does not hedge its foreign currency exposure.", n1="10.25", n3="6.00"))):
        p = tmp / f"{tk}.html"; p.write_text(PAGE.format(**kw), encoding="utf-8")
        sha[tk] = PRP.add_document(ws, p, ticker=tk, name=kw["name"] + " (FICTIONAL)", url=f"fictional:x/{tk}", published="2027-01-05", retrieved="2027-01-05T00:00:00Z", title=f"FICTIONAL {kw['name']}", form="FICTIONAL")["sha256"]
    d = K.Desk(ws / "desk"); rec = P.create(d, name="hedging", question="q")
    return d, rec, sha


def side(sha, fund, s):
    return {f"s{s}": sha, f"c{s}": "0:1:1", f"fund_{s}": fund, f"mic_{s}": "XTSE", f"cls_{s}": "units", f"ccy_{s}": "CAD", f"end_{s}": "2026-12-31", f"endq_{s}": "as at December 31, 2026",
            f"meas_{s}": "ANNUALIZED", f"measq_{s}": "Average annual total returns (%)", f"pn_{s}": "NAV", f"pnq_{s}": "Performance is based on net asset value (NAV).", f"ri_{s}": "REINVESTED", f"riq_{s}": "Distributions are reinvested.",
            f"ft_{s}": "NET_OF_FEES", f"ftq_{s}": "Returns are net of fees.", f"sp_{s}": "NO_CORPORATE_ACTION_KNOWN"}


class SavedReopenListPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.rec, cls.sha = ws_with_docs()
        qa, qb = side(cls.sha["FH"], "FH", "a"), side(cls.sha["FU"], "FU", "b"); q = {k: [v] for k, v in {**qa, **qb}.items()}
        a, b = EC.observation(cls.d, q, "a"), EC.observation(cls.d, q, "b"); cls.res = EF.compare_returns(a, b)
        cls.out = EC.post(cls.d, "/project/etfcmp/save", {**qa, **qb, "pid": cls.rec["id"], "token": EC._token(a, b, cls.res)}, {}, "en", "x")
        cls.saved = EC.saved(cls.d, cls.rec["id"])

    def test_saved_body_is_the_v1_result_and_reproduces(self):
        self.assertEqual(self.out[0], "redirect"); self.assertEqual(len(self.saved), 1); b = self.saved[0]["body"]
        self.assertEqual(self.res["state"], "SAME_BASIS"); self.assertNotIn("hedging", b["result"])                # no new saved field
        self.assertEqual(b["result"]["result_digest"], self.res["result_digest"]); self.assertEqual(EF.reproduce_returns(b)["state"], "REPRODUCED")
        self.assertIn("SAME_BASIS; HEDGING_NOT_RECORDED", self.saved[0]["name"])

    def test_reopened_page_and_saved_list_in_both_languages(self):
        for lang, short in (("en", "currency hedging not established"), ("fr", "couverture de change non établie")):
            page = EC.v_etfcmp(self.d, lang, {"pid": [self.rec["id"]], "id": [self.saved[0]["id"]]}, "x").decode()
            self.assertIn('data-reproduced="1"', page); self.assertIn('data-hedging="NOT_RECORDED"', page)
            self.assertIn('data-saved-hedging="NOT_RECORDED"', page); self.assertIn(short, text(page))                 # failed on 4cfc2a72
            self.assertTrue(outside_forms(page, 'data-hedging="NOT_RECORDED"'), "the hedging line must print")
            self.assertTrue(outside_forms(page, 'data-difference-hedging="NOT_RECORDED"'))

    def test_preview_before_save(self):
        q = {k: [v] for k, v in {**side(self.sha["FH"], "FH", "a"), **side(self.sha["FU"], "FU", "b"), "pid": self.rec["id"], "go": "1"}.items()}
        page = EC.v_etfcmp(self.d, "en", q, "x").decode()
        self.assertIn('data-preview="1"', page); self.assertIn('data-hedging-short="NOT_RECORDED"', page); self.assertTrue(outside_forms(page, 'data-hedging="NOT_RECORDED"'))

    def test_package_row_and_received_page(self):
        from v9.delta import financing_view as FIN, ppackage as PP
        data = PP.export3(self.d, P.get(self.d, self.rec["id"])); v = PP.verify3(data)
        row = next(x for x in v["drafts16"]["rows"] if x["kind"] == "ETF_RETURN_COMPARISON")
        self.assertEqual((row["state"], row["result"], row["hedging"]["state"]), ("REPRODUCED", "SAME_BASIS", "NOT_RECORDED"))    # failed on 4cfc2a72: KeyError
        carried = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
        self.assertIn("yuclaw.etf-return-comparison/1", carried["required_semantics"])                            # the format is still /1
        for lang, short in (("en", "currency hedging not established"), ("fr", "couverture de change non établie")):
            h = FIN.received_etf_html(lang, v["drafts16"], [row]); self.assertIn('data-d16-hedging="NOT_RECORDED"', h); self.assertIn(short, text(h))


class CatalogCompare(unittest.TestCase):
    F = {"period": "1 year to 2026-12-31", "currency": "CAD", "return_basis": "NAV", "distribution_treatment": "reinvested", "fee_basis": "net of fees"}

    def card(self, t, fx=None, **kw):
        c = {"ticker": t, "performance": {"as_of": "2026-12-31", "rows": [{"name": t, "values": {"1 yr": "5.00"}}], "basis_fields": dict(self.F, **kw)}}
        if fx is not None:
            c["fx_policy"] = fx
        return c

    def test_three_hedging_states(self):
        un, hd = "The fund does not hedge its foreign currency exposure.", "Seeks to hedge the U.S. dollar value of its portfolio to the Canadian dollar."
        cases = [((un, un), "SAME", "SAME_BASIS"), ((hd, un), "DIFFERENT", "INCOMPATIBLE"), ((un, None), "NOT_STATED", "NOT_ESTABLISHED"),
                 (("NOT_STATED_IN_ETF_FACTS", "NOT_STATED_ON_PRODUCT_PAGE (not inferred from the CAD trading line)"), "NOT_STATED", "NOT_ESTABLISHED"),
                 (("N/A (as published; the page does not say whether foreign-currency exposure is hedged)", un), "NOT_STATED", "NOT_ESTABLISHED"), (("", ""), "NOT_STATED", "NOT_ESTABLISHED")]
        for (fa, fb), hst, overall in cases:
            r = DE.comparison_basis([self.card("A", fa), self.card("B", fb)])
            self.assertEqual((r["state"], r["hedging"]["state"], r["overall"]), ("SAME_BASIS", hst, overall), (fa, fb))
        r = DE.comparison_basis([self.card("A", un), self.card("B", un, period="other"), self.card("C", un)])
        self.assertEqual((r["state"], r["overall"]), ("INCOMPATIBLE", "INCOMPATIBLE"))

    def test_headline_never_says_yes_without_hedging(self):
        un = "The fund does not hedge its foreign currency exposure."
        for lang, yes, notest, no in (("en", "Yes: the five elements", "Not established: the five elements are stated and equal, but at least one card does not state its currency-hedging policy", "No: the five elements are stated and equal, but the currency-hedging policies stated on the cards are not worded identically"),
                                      ("fr", f"Oui{NB}: les cinq éléments", f"Non établi{NB}: les cinq éléments sont indiqués et identiques, mais au moins une fiche n’indique pas", f"Non{NB}: les cinq éléments sont indiqués et identiques, mais les politiques")):
            h = html.unescape(EV.basis_html(lang, [self.card("A"), self.card("B")]))
            self.assertIn(notest, h); self.assertNotIn(yes, h); self.assertIn('data-comparison="NOT_ESTABLISHED" data-five-elements="SAME_BASIS" data-hedging="NOT_STATED"', h)   # failed on 4cfc2a72
            self.assertIn(yes, html.unescape(EV.basis_html(lang, [self.card("A", un), self.card("B", un)])))
            self.assertIn(no, html.unescape(EV.basis_html(lang, [self.card("A", un), self.card("B", "Hedged to CAD")])))


if __name__ == "__main__":
    unittest.main()
