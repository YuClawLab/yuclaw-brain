"""R03-37 W04: dated events, listing lines, the ETF comparison basis and the fixed coverage numerator. Expected outcomes were written before the
implementation (evidence_r0337_*/w04/EXPECTED_BEFORE_IMPLEMENTATION.json). All documents are FICTIONAL."""
import copy
import html as _html
import io
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from v9.delta import canada_view as CV, dated_evidence as DE, desk as K, events_view as EV, ppackage as PP, prep as PRP, research as R, rproject as P, srcindex as SI
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore

CUT = "2026-10-29"
DOCS = {  # name: (published, sentences)
    "ANN": ("2026-07-24", ["FICTIONAL. Northern Fund announces a 10-for-1 unit split.", "The split is expected to take effect on August 7, 2026."]),
    "DONE": ("2026-11-15", ["FICTIONAL. The unit split was completed on August 7, 2026."]),
    "DONE_EARLY": ("2026-08-10", ["FICTIONAL. The unit split was completed on August 7, 2026.", "The unit split will be completed on December 1, 2026."]),
    "OTHER": ("2026-09-01", ["FICTIONAL. The unit split was completed on August 9, 2026.", "The unit split was withdrawn."]),
    "REPL": ("2026-09-20", ["FICTIONAL. This notice withdraws the notice dated August 10, 2026."]),
    "NODATE": (None, ["FICTIONAL. The unit split was completed on August 7, 2026."]),
    # R03-52 xr: LIST carries a recorded instant; a bare date on the cutoff's day now depends on owner rule G6.SAME-DAY-SOURCE (time unknown)
    "LIST": ("2026-10-29T15:00:00Z", ["FICTIONAL. Units of Northern Fund Inc. (Class A units) trade on the Toronto Stock Exchange under the symbol NFD.", "Trading is in CAD.", "Trading is in USD.", "As of October 29, 2026 the units remain listed."]),
    "OLDLIST": ("2026-08-12", ["FICTIONAL. As of August 12, 2026 the units remain listed."])}
Q = {k: v[1] for k, v in DOCS.items()}
U = lambda b: _html.unescape(b.decode())  # noqa: E731
EVENT = [("ANNOUNCED", "ANN", 0, "", ""), ("PROPOSED_DATE", "ANN", 1, "2026-08-07", "")]
LIST = [("issuer_identity", "LIST", 0, "", "Northern Fund Inc."), ("class", "LIST", 0, "", "Class A units"), ("exchange", "LIST", 0, "", "Toronto Stock Exchange"), ("symbol", "LIST", 0, "", "NFD"), ("effective_interval", "LIST", 3, "2026-10-29", "")]
CAD = ("trading_currency", "LIST", 1, "", "CAD")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name); cls.ws = t / "ws"; PRP.init(cls.ws, label="W04 (fictional)"); cls.sha = {}
        for k, (pub, ps) in DOCS.items():
            f = t / f"{k}.html"; f.write_text("<html><body>" + "".join(f"<p>{x}</p>" for x in ps) + f"<p>{k}</p></body></html>", encoding="utf-8")
            cls.sha[k] = PRP.add_document(cls.ws, f, ticker="NFD", name="Northern Fund (FICTIONAL)", url=f"fictional:w04/{k}", published=pub or "2026-08-10", retrieved="2026-12-01T00:00:00Z", title=f"FICTIONAL {k}", form="FICTIONAL")["sha256"]
        ip = SI.index_path(cls.ws / "desk"); idx = json.loads(ip.read_text())
        for d in idx["documents"][cls.sha["NODATE"]]["publication"]:
            d["published_at"] = None                                               # a document whose publication date is not recorded
        ip.write_text(json.dumps(idx, sort_keys=True))
        cls.d = K.Desk(cls.ws / "desk"); cls.pj = P.create(cls.d, name="W04 (fictional)", question="Did the split happen?", cutoff=CUT); cls.pid = cls.pj["id"]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def q(self, rows, kind="EVENT", title="Unit split", **kw):
        o = {"pid": self.pid, "kind": kind, "subject": "Northern Fund (FICTIONAL)", "title": title, **kw}
        for i, (role, doc, n, date, val, *rep) in enumerate(rows, 1):
            o.update({f"role_{i}": role, f"doc_{i}": self.sha[doc], f"quote_{i}": Q[doc][n], f"date_{i}": date, f"value_{i}": val, f"rep_{i}": self.sha[rep[0]] if rep else ""})
        return o

    def res(self, rows, kind="EVENT", cutoff=CUT):
        b = EV.build(self.d, {k: [v] for k, v in self.q(rows, kind).items()}, cutoff); return b, DE.evaluate(b)


class Events(Base):
    def test_announcement_without_close(self):
        _b, r = self.res(EVENT); a = r["at_cutoff"]
        self.assertEqual((a["outcome"], a["event_date"], a["proposed_dates"], a["proposed_date_passed"], a["announced"]), ("NOT_EVIDENCED", None, ["2026-08-07"], True, ["2026-07-24"]))
        self.assertEqual(r["all_documents"]["outcome"], "NOT_EVIDENCED")

    def test_late_published_completion_does_not_settle_the_cutoff(self):
        _b, r = self.res(EVENT + [("COMPLETED", "DONE", 0, "2026-08-07", "")])
        self.assertEqual((r["at_cutoff"]["outcome"], r["at_cutoff"]["event_date"]), ("PUBLISHED_AFTER_CUTOFF", None))
        self.assertEqual((r["all_documents"]["outcome"], r["all_documents"]["event_date"]), ("OBSERVED", "2026-08-07"))
        self.assertEqual(r["at_cutoff"]["statements"][2]["document_date"], "2026-11-15")

    def test_contradictory_sources(self):
        for rows in ([("COMPLETED", "DONE_EARLY", 0, "2026-08-07", ""), ("COMPLETED", "OTHER", 0, "2026-08-09", "")], [("COMPLETED", "DONE_EARLY", 0, "2026-08-07", ""), ("TERMINATED", "OTHER", 1, "", "")]):
            _b, r = self.res(EVENT + rows); self.assertEqual((r["at_cutoff"]["outcome"], r["at_cutoff"]["event_date"]), ("CONFLICTING", None))

    def test_replaced_and_missing_source(self):
        rows = EVENT + [("COMPLETED", "DONE_EARLY", 0, "2026-08-07", ""), ("DOCUMENT_REPLACED", "REPL", 0, "", "", "DONE_EARLY")]
        b, r = self.res(rows); self.assertEqual((r["at_cutoff"]["outcome"], r["at_cutoff"]["why"]), ("SOURCE_NO_LONGER_SUPPORTS", "SOURCE_REPLACED"))
        self.assertEqual(self.res(rows, cutoff="2026-09-01")[1]["at_cutoff"]["outcome"], "OBSERVED")                       # before the withdrawal was public
        b2, _r = self.res(EVENT + [("COMPLETED", "DONE_EARLY", 0, "2026-08-07", "")])
        self.assertEqual(DE.evaluate(b2, {2: "NO_DOCUMENT"})["at_cutoff"]["why"], "SOURCE_UNAVAILABLE"); self.assertEqual(DE.evaluate(b2)["at_cutoff"]["outcome"], "OBSERVED")

    def test_future_tense_and_unknown_publication_date_establish_nothing(self):
        _b, r = self.res(EVENT + [("COMPLETED", "DONE_EARLY", 1, "2026-12-01", "")]); self.assertEqual((r["at_cutoff"]["outcome"], r["at_cutoff"]["why"]), ("NOT_EVIDENCED", "DATE_AFTER_THE_DOCUMENT"))
        _b, r = self.res(EVENT + [("COMPLETED", "NODATE", 0, "2026-08-07", "")]); self.assertEqual(r["at_cutoff"]["outcome"], "AVAILABILITY_UNKNOWN"); self.assertNotEqual(r["all_documents"]["outcome"], "OBSERVED")

    def test_untrue_fields_are_refused(self):
        bad = {"QUOTE_NOT_IN_SOURCE": dict(quote_1="The split closed."), "DATE_NOT_IN_QUOTE": dict(date_2="2026-08-08"), "NO_DOCUMENT": dict(doc_1="0" * 64)}
        for code, ch in bad.items():
            with self.assertRaises(DeltaRefusal) as c:
                EV.build(self.d, {k: [v] for k, v in dict(self.q(EVENT), **ch).items()}, CUT)
            self.assertEqual(c.exception.code, code)


class Listing(Base):
    def test_missing_currency_then_compatible_control(self):
        _b, r = self.res(LIST, "LISTING"); a = r["at_cutoff"]; self.assertEqual((a["state"], a["open"], a["dimensions"]["trading_currency"]["state"]), ("PARTIAL", ["trading_currency"], "UNKNOWN"))
        _b, r = self.res(LIST + [CAD], "LISTING"); self.assertEqual((r["at_cutoff"]["state"], len(r["at_cutoff"]["supported"])), ("LISTING_ESTABLISHED", 6))

    def test_issuer_only_disagreement_and_interval(self):
        self.assertEqual(self.res(LIST[:1], "LISTING")[1]["at_cutoff"]["state"], "ISSUER_ONLY")
        d = self.res(LIST + [CAD, ("trading_currency", "LIST", 2, "", "USD")], "LISTING")[1]["at_cutoff"]["dimensions"]["trading_currency"]; self.assertEqual((d["state"], d["why"]), ("NOT_ESTABLISHED", "DOCUMENTS_DISAGREE"))
        d = self.res(LIST[:4] + [("effective_interval", "OLDLIST", 0, "2026-08-12", "")], "LISTING")[1]["at_cutoff"]["dimensions"]["effective_interval"]; self.assertEqual((d["state"], d["why"]), ("NOT_ESTABLISHED", "DOES_NOT_REACH_THE_CUTOFF"))
        with self.assertRaises(DeltaRefusal) as c:
            self.res([("trading_currency", "LIST", 1, "", "EUR")], "LISTING")
        self.assertEqual(c.exception.code, "VALUE_NOT_IN_QUOTE")

    def test_card_listing_reads_only_what_the_evidence_says(self):
        r = DE.card_listing({"ticker": "NFD", "name": "Northern Fund", "issuer_key": "cik:1", "listing": {"evidence": [{"fund": "XX", "as_of": "2026-11-02", "exchange": "Toronto Stock Exchange", "trading_currency": "CAD"}]}})
        self.assertEqual({k: v["state"] for k, v in r["dimensions"].items()}, {"issuer_identity": "NOT_ESTABLISHED", "class": "UNKNOWN", "exchange": "SUPPORTED", "symbol": "SUPPORTED", "trading_currency": "SUPPORTED", "effective_interval": "NOT_ESTABLISHED"})
        r = DE.card_listing({"ticker": "NFD", "name": "Northern Fund", "listing": {"evidence": [{"quote": "Northern common shares are listed on the TSX under the symbol NFD"}, {"quote": "Amounts are expressed in Canadian dollars"}]}})
        self.assertEqual((r["dimensions"]["trading_currency"]["state"], r["dimensions"]["class"]["state"]), ("UNKNOWN", "SUPPORTED"))


class ComparisonAndCoverage(unittest.TestCase):
    F = {"period": "1 year to 2026-12-31", "currency": "CAD", "return_basis": "NAV", "distribution_treatment": "reinvested", "fee_basis": "net of fees"}

    def card(self, t, **kw):
        return {"ticker": t, "performance": {"as_of": "2026-12-31", "rows": [{"name": t, "values": {"1 yr": "5.00"}}], "basis_fields": dict(self.F, **kw)}}

    def test_incompatible_period_and_compatible_control(self):
        r = DE.comparison_basis([self.card("A"), self.card("B", period="1 year to 2026-09-30")]); self.assertEqual((r["state"], r["dimensions"]["period"]["state"]), ("INCOMPATIBLE", "DIFFERENT"))
        self.assertEqual(DE.comparison_basis([self.card("A"), self.card("B")])["state"], "SAME_BASIS")
        r = DE.comparison_basis([self.card("A"), self.card("B", fee_basis=None)]); self.assertEqual((r["state"], r["dimensions"]["fee_basis"]["state"]), ("NOT_ESTABLISHED", "NOT_STATED"))
        self.assertEqual(DE.comparison_basis([self.card("A"), {"ticker": "B"}])["state"], "NO_FIGURES")
        # R03-40: French house style (no-break space before ":"); the words are unchanged
        for lang, no, yes in (("en", "No: at least one element differs", "Yes: the five elements"), ("fr", "Non\u00a0: au moins un élément diffère", "Oui\u00a0: les cinq éléments")):
            h = _html.unescape(EV.basis_html(lang, [self.card("A"), self.card("B", period="other")])); self.assertIn(no, h); self.assertIn("1 yr 5.00 %", h); self.assertIn(yes, _html.unescape(EV.basis_html(lang, [dict(self.card("A"), fx_policy="Unhedged"), dict(self.card("B"), fx_policy="Unhedged")])))   # R03-43 xk (WF-06): "Yes" now also needs the same stated hedging policy

    def test_numerator_needs_a_reason_and_the_denominator_is_fixed(self):
        s = {"denominator": 26, "prior_totals": {"MATCHED": 24, "UNRESOLVED": 2}, "checker_now_totals": {"MATCHED": 24, "UNRESOLVED": 2}, "checker_changed": [], "rows": [{"claim_id": "X-2", "checker_now": {"outcome": "UNRESOLVED", "quantity_state": "SIGN_OPPOSITE"}}]}
        n = DE.numerator(s); self.assertEqual((n["matched"], n["denominator"], n["reason"], n["unresolved"][0]["claim"]), (24, 26, "UNCHANGED", "X-2"))
        up = dict(s, checker_now_totals={"MATCHED": 25, "UNRESOLVED": 1})
        with self.assertRaises(DeltaRefusal):
            DE.numerator(up)
        self.assertEqual(DE.numerator(dict(up, checker_changed=["X-2"]))["reason"], "CHANGED_CLAIMS")
        with self.assertRaises(DeltaRefusal):
            DE.numerator(dict(s, checker_now_totals={"MATCHED": 24}))


class RoutesAndReplay(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from v9.delta.web import DeltaServer
        t = pathlib.Path(cls.tmp.name); DeltaStore(t / "srv", create=True); (t / "out").mkdir(); cls.srv = DeltaServer(t / "srv", t / "out", port=0, desk_dir=cls.ws / "desk"); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); super().tearDownClass()

    def req(self, path, data=None, **q):
        class NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        u = f"http://127.0.0.1:{self.srv.server_address[1]}{path}?{urllib.parse.urlencode(q)}"
        try:
            with urllib.request.build_opener(NR).open(urllib.request.Request(u, data=urllib.parse.urlencode(data).encode() if data else None), timeout=30) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_preview_save_repeat_reopen_revise_package_en_fr(self):
        store = R.ResearchStore(self.d.root); n = lambda: len(store.records())  # noqa: E731
        q = self.q(EVENT); before = n()
        for lang, words in (("en", ("Not evidenced", "passed; this is not completion", "Ask for the missing source")), ("fr", ("Non établi", "passée\u00a0; ce n’est pas une réalisation", "Demander la source manquante"))):
            st, b, _h = self.req("/project/events", lang=lang, go="1", **q); h = U(b); self.assertEqual(st, 200); self.assertIn(words[0], h); self.assertIn(words[1], h)
        self.assertEqual(n(), before)                                                  # a preview writes nothing
        tok = re.search(r'name="token" value="([0-9a-f]{64})"', h).group(1); form = dict(q, csrf=self.srv.csrf, token=tok)
        self.assertEqual(self.req("/project/events/save", dict(form, token="0" * 64), lang="en")[0], 409); self.assertEqual(n(), before)
        st, _b, hd = self.req("/project/events/save", form, lang="en"); self.assertEqual(st, 303); self.assertEqual(n(), before + 1)
        self.assertEqual(self.req("/project/events/save", form, lang="en")[0], 303); self.assertEqual(n(), before + 1)                       # the same save twice: one record
        rid = urllib.parse.parse_qs(urllib.parse.urlparse(hd["Location"]).query)["id"][0]
        for lang, w_ in (("en", "Ask for the missing source"), ("fr", "Demander la source manquante")):
            h = U(self.req("/project/events", lang=lang, pid=self.pid, id=rid)[1]); self.assertIn('data-reproduced="1"', h); self.assertIn(w_, h); self.assertIn('data-outcome="NOT_EVIDENCED"', h)
        q2 = dict(self.q(EVENT + [("COMPLETED", "DONE", 0, "2026-08-07", "")]), rid=rid); h = U(self.req("/project/events", lang="en", go="1", **q2)[1]); tok = re.search(r'name="token" value="([0-9a-f]{64})"', h).group(1)
        self.assertEqual(self.req("/project/events/save", dict(q2, csrf=self.srv.csrf, token=tok), lang="en")[0], 303)
        self.assertEqual([(r["revision"], len(r["body"]["statements"])) for r in store.history(rid)], [(1, 2), (2, 3)])                          # the earlier version is kept
        st, _b, _h = self.req("/project/request/save", {"csrf": self.srv.csrf, "pid": self.pid, "entity": "Northern Fund", "metric": "completion notice: Unit split", "period": CUT, "source_class": "EXCHANGE_NOTICE"}, lang="en"); self.assertEqual(st, 303)

        data = PP.export3(self.d, P.get(self.d, self.pid)); man = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json")); self.assertIn(DE.SCHEMA, man["required_semantics"])
        row = next(x for x in PP.verify3(data)["drafts16"]["rows"] if x["kind"] == "DATED_EVIDENCE")
        self.assertEqual((row["state"], row["result"], row["cutoff"], row["event_date"], row["proposed_dates"], row["document_dates"]), ("REPRODUCED", "PUBLISHED_AFTER_CUTOFF", CUT, None, ["2026-08-07"], ["2026-07-24", "2026-07-24", "2026-11-15"]))
        self.assertEqual(set(row["quotations"]), {"AUTHOR_ASSERTED"})
        rec = next(r for r in PP._drafts16(self.d, self.pid) if r["body"].get("schema") == DE.SCHEMA); bad = copy.deepcopy(rec); bad["body"]["result"]["at_cutoff"]["outcome"] = "OBSERVED"
        self.assertEqual(PP.verify_drafts16({"records": [bad]}, [])["rows"][0]["state"], "NOT_REPRODUCED")                                        # an author's label cannot replace the recomputation
        files = {self.sha["ANN"]: {"raw": b"<html><p>something else</p></html>"}}; self.assertEqual(PP.verify_drafts16({"records": [rec]}, [], files)["rows"][0]["state"], "NOT_REPRODUCED")
        for lang, w_ in (("en", "published after the cutoff"), ("fr", "document est postérieur")):
            self.assertIn(w_ if lang == "fr" else "the document came later", _html.unescape(EV.received_html(lang, [row])))

    def test_reopen_after_the_source_disappears_keeps_the_saved_result(self):
        b, res = self.res(EVENT + [("COMPLETED", "DONE_EARLY", 0, "2026-08-07", "")]); r = R.ResearchStore(self.d.root).save("NOTE", dict(b, project=self.pid, result=res), name="gone")
        p = next(x for x in self.ws.rglob("*.html") if x.read_bytes().find(b"DONE_EARLY") >= 0); raw = p.read_bytes()
        try:
            p.write_bytes(b"gone"); h = U(self.req("/project/events", lang="en", pid=self.pid, id=r["id"])[1]); self.assertIn('data-reproduced="0"', h); self.assertIn("Saved result (kept as recorded)", h); self.assertIn('data-outcome="SOURCE_NO_LONGER_SUPPORTS"', h)
        finally:
            p.write_bytes(raw)
        self.assertIn('data-reproduced="1"', U(self.req("/project/events", lang="en", pid=self.pid, id=r["id"])[1]))

    def test_project_page_links_here_in_both_languages(self):
        for lang, w_ in (("en", "Dated events and listings"), ("fr", "Événements datés et inscriptions")):
            self.assertIn(w_, U(self.req("/project", lang=lang, pid=self.pid)[1])); self.assertEqual(self.req("/project/events", lang=lang, pid=self.pid, kind="LISTING")[0], 200)


if __name__ == "__main__":
    unittest.main()
