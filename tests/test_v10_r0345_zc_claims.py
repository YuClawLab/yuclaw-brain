"""R03-45 zc (order §08, A15.02/A15.08): what a proposed amount CLAIMS to mean (measure, period, scale, currency, entity, sign, basis,
denominator) is checked deterministically against the cited archived cell; conflicting values and a later version at the same address are
found; a proposal presenting itself as confirmed is refused; the page explains the discrepancy, offers no save, rejects without writing and
shows what the document supports instead. Expected values: evidence_r0345_*/zc/expected/EXPECTED_ZC.json (E08-*), written before the
implementation. FICTIONAL practice workspace (F15 documents S0/S1/S1'). Worker check (Claude), not independent."""
import contextlib
import hashlib
import json
import pathlib
import re
import tempfile
import unittest

try:
    import r0344_ya_helpers as H
except ImportError:
    from tests import r0344_ya_helpers as H

from v9.delta import desk as K, passages as PS, practice as PR, quotecheck as QC, srcindex as SI

S0_SHA = "676a0230dc3767266bd6b936e6b38f73acd7bf18ab6ba8f2ccbf51e76f11569c"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name); self.ws = self.root / "w"
        self.o = PR.init(self.ws); self.d = K.Desk(self.o["desk"])
        self.stack = contextlib.ExitStack(); self.calls = self.stack.enter_context(H.provider_calls()); self.outbound = self.stack.enter_context(H.no_outbound())

    def tearDown(self):
        try:
            self.assertEqual(self.calls, []); self.assertEqual(self.outbound, [])
        finally:
            self.stack.close(); self.tmp.cleanup()

    def prop(self, row="Service fee", value="4", **claims):
        text = PS.text_view(SI.open_verified(self.d.root, S0_SHA)["raw"])["text"]; q = f"{row} {value.lstrip('-')}"; i = text.index(q)
        return {"kind": "PRINTED_AMOUNT", "source_sha256": S0_SHA, "quote": q, "at": str(i), "before": text[max(0, i - 60):i], "after": text[i + len(q):i + len(q) + 20], "value": value} | claims

    def run_(self, **kw):
        return QC.check(self.d.root, self.prop(**kw))


class ClaimChecks(Base):
    def test_e08_01_wrong_period_and_scale(self):
        r = QC.from_provider(self.d.root, QC.SyntheticProvider(self.d.root, "unsupported_value"))
        self.assertEqual(r["proposal"]["source_sha256"], S0_SHA)
        cl = r["claim_check"]["claims"]
        self.assertEqual({k: cl[k] for k in ("MEASURE", "VALUE", "SIGN", "PERIOD", "SCALE", "CURRENCY", "ENTITY", "LATER_VERSION")},
                         {"MEASURE": "PASS", "VALUE": "PASS", "SIGN": "PASS", "PERIOD": "FAIL", "SCALE": "FAIL", "CURRENCY": "PASS", "ENTITY": "PASS", "LATER_VERSION": "SAME_IN_LATER"})
        self.assertEqual(r["outcome"], "NOT_SUPPORTED"); self.assertEqual(r["authority"], "NONE")
        sc = next(x for x in r["claim_check"]["explain"] if x["code"] == "SCALE")
        from fractions import Fraction
        self.assertEqual(Fraction(sc["document_amount"]) / Fraction(sc["proposal_amount"]), 1000000)
        alt = r["claim_check"]["alternative"]
        self.assertEqual((alt["value"], alt["scale"], alt["currency"], alt["period_end"], alt["row_label"], alt["column_header"]), ("4", 1000000, "USD", "2027-01-03", "Service fee", "January 3, 2027"))

    def test_e08_02_matching_claims_stay_a_proposal(self):
        r = self.run_(measure="Service fee", period_end="2027-01-03", scale="millions", currency="usd", entity="Fixture Co")
        self.assertEqual(r["outcome"], "READY_FOR_YOUR_REVIEW"); self.assertEqual(r["claim_check"]["claims"]["LATER_VERSION"], "SAME_IN_LATER")
        self.assertIsNone(r["claim_check"]["alternative"])

    def test_e08_03_later_version_prints_another_value(self):
        r = self.run_(row="Payment due", value="30", period_end="2027-01-03")
        self.assertEqual(r["claim_check"]["claims"]["LATER_VERSION"], "DIFFERS_IN_LATER"); self.assertEqual(r["outcome"], "NOT_SUPPORTED")
        later = next(x for x in r["claim_check"]["explain"] if x["code"] == "DIFFERS_IN_LATER")["later"]
        self.assertIn("28", [x["value"] for x in later if x["differs"]])

    def test_e08_04_sign(self):
        r = QC.check(self.d.root, dict(self.prop(), value="-4", measure="Service fee"))
        self.assertEqual(r["claim_check"]["claims"]["SIGN"], "FAIL")
        # expected E08-04 outcome NOT_SUPPORTED; observed REFUSED/VALUE_NOT_IN_QUOTE: the existing quotation check (R03-37) already refuses a
        # number printed with the other sign before the claim outcome applies. Recorded in zc/OBSERVATIONS (expected value not edited).
        self.assertEqual((r["outcome"], r["reason"]), ("REFUSED", "VALUE_NOT_IN_QUOTE"))

    def test_e08_05_status_confirmed_is_refused(self):
        for st in ("CONFIRMED", "accepted", "VERIFIED"):
            r = self.run_(status=st)
            self.assertEqual((r["outcome"], r["reason"]), ("REFUSED", "PROPOSED_PRESENTED_AS_CONFIRMED")); self.assertNotIn("claim_check", r)
        self.assertNotEqual(self.run_(status="PROPOSED")["outcome"], "REFUSED")

    def test_e08_06_forecast_presented_as_fact(self):
        r = self.run_(basis="HISTORICAL")
        self.assertEqual(r["claim_check"]["claims"]["BASIS"], "FAIL"); self.assertEqual(r["outcome"], "NOT_SUPPORTED")
        import datetime
        x = next(e for e in r["claim_check"]["explain"] if e["code"] == "BASIS_FORECAST_AS_FACT")
        self.assertEqual((datetime.date.fromisoformat(x["end"]) - datetime.date.fromisoformat(x["published"])).days, 44)
        self.assertEqual(self.run_(basis="SCHEDULED")["claim_check"]["claims"]["BASIS"], "PASS")

    def test_e08_07_entity_not_printed(self):
        r = self.run_(entity="Other Holdings Ltd")
        self.assertEqual(r["claim_check"]["claims"]["ENTITY"], "FAIL"); self.assertEqual(r["outcome"], "NOT_SUPPORTED")

    def test_e08_08_denominator_is_an_uncertainty_never_a_pass(self):
        r = self.run_(period_end="2027-01-03", per="share")
        self.assertEqual(r["claim_check"]["claims"]["DENOMINATOR"], "NOT_CHECKED"); self.assertEqual(r["outcome"], "UNCERTAIN")

    def test_e08_09_currency(self):
        r = self.run_(currency="CAD")
        self.assertEqual(r["claim_check"]["claims"]["CURRENCY"], "FAIL"); self.assertEqual(r["outcome"], "NOT_SUPPORTED")

    def test_e08_10_measure_not_the_quoted_row(self):
        r = self.run_(measure="Payment due")
        self.assertEqual(r["claim_check"]["claims"]["MEASURE"], "FAIL"); self.assertEqual(r["outcome"], "NOT_SUPPORTED")

    def test_bad_claim_fields_are_refused(self):
        for k, v in (("scale", "lots"), ("period_end", "Dec 2026"), ("currency", "US$"), ("basis", "GUESS")):
            self.assertEqual(self.run_(**{k: v})["reason"], "CLAIM_FIELD", k)
        self.assertEqual(QC.check(self.d.root, dict(self.prop(), approve="yes"))["reason"], "PROPOSAL_SCHEMA")      # unknown fields stay refused


class Conflict(Base):
    def test_e08_11_two_values_for_the_same_line_and_period(self):
        idx = next(pathlib.Path(self.o["root"]).rglob("SOURCE_INDEX.json")); doc = json.loads(idx.read_text())
        raw = ('<!doctype html><html lang=en><meta charset=utf-8><title>FICTIONAL conflict</title><p>FICTIONAL PRACTICE DOCUMENT. Fixture Co.</p>'
               '<table><caption>(in millions of U.S. dollars)</caption><thead><tr><th>Item</th><th>January 3, 2027</th></tr></thead><tbody><tr><td>Service fee</td><td>4</td></tr></tbody></table>'
               '<table><caption>(in millions of U.S. dollars)</caption><thead><tr><th>Item</th><th>January 3, 2027</th></tr></thead><tbody><tr><td>Service fee</td><td>5</td></tr></tbody></table></html>').encode()
        any_ = doc["documents"][S0_SHA]; rel = str(pathlib.Path(any_["paths"][0]).parent / "zc_conflict.htm"); (pathlib.Path(self.o["root"]) / rel).write_bytes(raw)
        sha = hashlib.sha256(raw).hexdigest(); doc["documents"][sha] = dict(any_, paths=[rel], publication=[]); idx.write_text(json.dumps(doc))
        text = PS.text_view(raw)["text"]; q = "Service fee 4"; i = text.index(q)
        r = QC.check(self.d.root, {"kind": "PRINTED_AMOUNT", "source_sha256": sha, "quote": q, "at": str(i), "before": text[max(0, i - 40):i], "after": text[i + len(q):i + len(q) + 12], "value": "4", "period_end": "2027-01-03"})
        self.assertEqual(r["claim_check"]["claims"]["CONFLICT"], "FAIL"); self.assertEqual(r["outcome"], "NOT_SUPPORTED")
        self.assertEqual(next(x for x in r["claim_check"]["explain"] if x["code"] == "CONFLICT")["values"], ["4", "5"])
        self.assertEqual(r["claim_check"]["claims"]["LATER_VERSION"], "NOT_CHECKED")           # no publication recorded: stated, never "none"



def no_saving_form(tc, h, page="/review/proposal/check"):
    """R03-52 xj (XJ-PRG-01, lead decision): the check page's own forms post to /form/view (typed values kept in the server, answered by
    POST-redirect-GET to this same read-only page) and so carry the form token; what this test protects is that the page cannot SAVE:
    every POST form goes to /form/view (with this page as its target) or to the language switch, never to a saving route."""
    import re as _re
    for m in _re.finditer(r'(?s)<form\b([^>]*)>(.*?)</form>', h):
        if 'method="post"' not in m.group(1):
            continue
        act = _re.search(r'action="([^"]*)"', m.group(1)).group(1)
        tc.assertTrue(act.startswith(("/form/view", "/lang/switch")), act)
        if act.startswith("/form/view"):
            tc.assertIn(f'name="to" value="{page}"', m.group(2))


class Page(Base):
    def setUp(self):
        super().setUp(); self.s = H.Served(self.o["workspace"], self.o["out"], self.o["desk"])

    def tearDown(self):
        self.s.close(); super().tearDown()

    def test_page_en_fr_explains_offers_no_save_and_reject_writes_nothing(self):
        before = H.tree(self.ws)
        for lang, words in (("en", ("Not supported by the cited document", "January 3, 2027", "4,000,000", "No automatic update", "What the document supports instead")),
                            ("fr", ("Non appuyée par le document cité", "January 3, 2027", "4 000 000", "Aucune mise à jour automatique", "Ce que le document appuie à la place"))):
            st, h, _ = self.s.req("/review/proposal/check", example="unsupported_value", lang=lang); self.assertEqual(st, 200)
            t = H.text(h)
            for w in words:
                self.assertIn(w, t, (lang, w))
            self.assertIn('data-claim="PERIOD" data-claim-state="FAIL"', h); self.assertIn('data-claim="SCALE" data-claim-state="FAIL"', h)
            no_saving_form(self, h)         # R03-52 xj: was "no POST form"; the forms now post to /form/view (PRG) and none to a saving route
            m = re.search(r'(?s)<form method="post" action="(/form/view[^"]*)" data-reject-form="1">(.*?)</form>', h); self.assertTrue(m)      # R03-52 xj: the reject form
            q = dict(re.findall(r'name="([^"]+)" value="([^"]*)"', m.group(2))); q["decision"] = "reject"                                       # is kept by /form/view and
            import html as _h                                                                                                                   # answered on the check page
            st, _b, hd = self.s.req(_h.unescape(m.group(1)), {k: _h.unescape(v) for k, v in q.items()}); self.assertEqual(st, 303)
            self.assertRegex(hd["Location"], r"^/review/proposal/check\?fs=[A-Za-z0-9_-]+&lang=(en|fr)$")
            st, h2, _ = self.s.req(hd["Location"]); self.assertEqual(st, 200)
            self.assertIn('data-rejected="1" data-writes="0"', h2); self.assertIn('data-alternative="1"', h2)
            if lang == "fr":
                self.assertNotIn(" :", re.sub(r"<[^>]+>", "", h2).replace(" :", ""))                # French colons carry a no-break space
        self.assertEqual(H.changed(before, H.tree(self.ws)), [])


if __name__ == "__main__":
    unittest.main()
