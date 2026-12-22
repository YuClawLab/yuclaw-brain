"""R03-39 wc (W05/F): HOLDINGS_RELOAD_REQUIRED and stale company links lead to a working next step.

T9   a saved holdings snapshot is reloaded from a newer document (sponsor-CSV parser only), the difference is previewed (nothing written), and
     an explicit save adds ONE new revision bound to the previewed document and to the revision shown; the old revision is kept; links that
     used it are marked stale (HOLDINGS_CHANGED) and offer a recheck; unrelated projects are untouched.
T10  a stale link (NEWER_COMPANY_DOCUMENT, changed holdings) is rechecked: the quotation is located in the chosen bytes (or reported not
     found), its date and context are shown beside the saved ones, and only with a date read again and an explicit confirmation is a NEW
     version saved; the saved version is never changed and the old quotation is never treated as checked in the new bytes.
F    changed bytes at the same address, unchanged bytes retrieved later, changed quote location, changed period, withdrawn source, missing
     archived bytes, incompatible replacement, contradictory evidence; package replay after the save.
Fictional isolated workspaces only; every document is written by this test. Expected values were predetermined (evidence wc/EXPECTED_WC.json)."""
import io
import json
import os
import pathlib
import re
import shutil
import tempfile
import unittest
import zipfile
from fractions import Fraction as Fr

from v9.delta import desk as K, etf_view as EV, fplan as F, holdings_view as HV, ppackage as PP, prep as PRP, research as R, revision_view as RV, rproject as P, srcindex as SI
from v9.delta.contracts import DeltaRefusal

HEAD = '﻿Fund Holdings as of,"{d}"\n \nTicker,Name,Sector,Asset Class,Market Value,Weight (%),Notional Value,Shares,Price,Location,Exchange,Currency,FX Rate,Market Currency\n'
ROW = lambda tk, nm, w: f'"{tk}","{nm}","Energy","Equity","{w}","{w}","{w}","10.00","1.00","Canada","Toronto Stock Exchange","CAD","1.00","CAD"\n'
CASH = '"CAD","CAD CASH","Cash and/or Derivatives","Cash","199.00","19.90","199.00","199.00","1.00","Canada","-","CAD","1.00","CAD"\n'
INTRO = "FICTIONAL CONTROL DOCUMENT issued by Northern Resources (a fictional issuer) for software tests only; nothing here describes a real company."
QUOTE = "Northern Resources deferred its January payment to March."
NOTE = "<html><body><p>{a}</p><p>{b}</p></body></html>"
H1 = HEAD.format(d="Dec 31, 2026") + ROW("QQ", "NORTHERN", "50.00") + ROW("RR", "R CORP", "30.00") + CASH
H2 = HEAD.format(d="Jan 29, 2027") + ROW("QQ", "NORTHERN", "35.00") + ROW("SS", "S CORP", "45.00") + CASH
# predetermined (EXPECTED_WC.json, T9): weights as fractions of the document's denominator
EXP = {"ZZNR": ("CHANGED", Fr(1, 2), Fr(7, 20), Fr(-3, 20)), "line:XTSE:RR": ("REMOVED", Fr(3, 10), None, None), "line:XTSE:SS": ("ADDED", None, Fr(9, 20), None), "cash:CAD CASH": ("UNCHANGED", Fr(199, 1000), Fr(199, 1000), Fr(0))}


def tree(root):
    out = {}
    for dp, dns, fns in os.walk(root):
        for n in dns + fns:
            p = pathlib.Path(dp) / n; s = p.stat(); out[str(p)] = (s.st_size, s.st_mtime_ns)
    return out


def page(b):
    return b.decode() if isinstance(b, bytes) else b


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp()); self.ws = self.tmp / "ws"; PRP.init(self.ws, label="R03-39 wc test (FICTIONAL)")
        self.d = K.Desk(self.ws / "desk"); self.st = R.ResearchStore(self.d.root)
        self.pid = P.create(self.d, name="A", question="q")["id"]; self.pidb = P.create(self.d, name="B (unrelated)", question="q")["id"]
        self.h1 = self.add("h1.csv", H1, "ZZEF", "fictional:t/zzef.csv", "2027-01-05")
        self.n1 = self.add("n1.html", NOTE.format(a=INTRO, b=QUOTE), "ZZNR", "fictional:t/notice", "2027-01-06")
        self.hb = self.add("hb.csv", HEAD.format(d="Dec 31, 2026") + ROW("QQ", "NORTHERN", "20.00") + CASH, "ZZPT", "fictional:t/zzpt.csv", "2027-01-05")
        self.snap(self.h1, "ZZEF", self.pid); self.snap(self.hb, "ZZPT", self.pidb)
        self.assertEqual(EV.post(self.d, "/project/etf/save", {"pid": self.pid, "fund": "ZZEF", "company": "ZZNR", "cond": "STATEMENT", "csha": self.n1, "cq": QUOTE, "cdate": "2027-01-06"}, {}, "en", "x")[0], "redirect")
        self.eh = self.st.current("ETF_HOLDINGS")[0]["id"]; self.cl = self.st.current("COMPANY_LINK")[0]["id"]

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def add(self, name, body, tk, url, pub):
        p = self.tmp / name; p.write_text(body, encoding="utf-8")
        return PRP.add_document(self.ws, p, ticker=tk, name=tk, url=url, published=pub, retrieved=pub + "T00:00:00Z", title=f"FICTIONAL {name}", form="FICTIONAL")["sha256"]

    def drop_bytes(self, sha):
        for rel in SI.load(self.d.root)["documents"][sha]["paths"]:
            (self.ws / rel).unlink()

    def snap(self, sha, fund, pid):
        q = {"sha": sha, "mode": "CSV", "fund": fund, "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "MARKET_VALUE", "cov": "COMPLETE", "map": "QQ=ZZNR", "pid": pid}
        q["token"] = HV._token(HV.snapshot(self.d, {k: [v] for k, v in q.items()})); self.assertEqual(HV.post(self.d, "/project/holdings/save", q, {}, "en", "x")[0], "redirect")

    def reload_page(self, lang, **q):
        return page(HV.v_holdings(self.d, lang, {k: [v] for k, v in dict(pid=self.pid, act="reload", rec=self.eh, **q).items()}, "x"))

    def reload_save(self, sha, rev="1", **extra):
        pv = HV.reload_preview(self.d, self.pid, self.eh, sha, {})
        return HV.post(self.d, "/project/holdings/reload", {"pid": self.pid, "rec": self.eh, "rev": rev, "sha": sha, "map": "QQ=ZZNR", "cov": "COMPLETE", "token": pv["token"]} | extra, {}, "en", "x")

    def recheck_page(self, lang, **q):
        return page(EV.v_etf(self.d, lang, {k: [v] for k, v in dict(pid=self.pid, act="recheck", rec=self.cl, **q).items()}, "x"))

    def recheck_save(self, ack="1", **q):
        x = EV.recheck(self.d, self.pid, self.cl, {k: [v] for k, v in q.items()})
        form = {"pid": self.pid, "rec": self.cl, "rev": str(self.st.history(self.cl)[-1]["revision"]), "token": x.get("token") or "", **q} | ({"ack": ack} if ack else {})
        return x, EV.post(self.d, "/project/etf/recheck", form, {}, "en", "x")

    def states(self, company="ZZNR"):
        return {(x["project"], x["fund"]): (x["state"]["state"], [r_["code"] for r_ in x["state"]["reasons"]]) for x in EV.links_for(self.d, company=company)}


class HoldingsReload(Base):
    def test_preview_shows_the_predetermined_difference_and_writes_nothing(self):
        h2 = self.add("h2.csv", H2, "ZZEF", "fictional:t/zzef.csv", "2027-01-29"); before = tree(self.ws)
        pv = HV.reload_preview(self.d, self.pid, self.eh, h2, {})
        got = {r_["key"]: (r_["state"], *(Fr(r_[k]) if r_[k] is not None else None for k in ("old", "new", "delta"))) for r_ in pv["diff"]["rows"]}
        self.assertEqual(got, EXP)
        self.assertEqual(pv["diff"]["as_of"], ["2026-12-31", "2027-01-29"]); self.assertEqual(pv["diff"]["counts"], {"ADDED": 1, "REMOVED": 1, "CHANGED": 1, "UNCHANGED": 1})
        self.assertEqual(Fr(pv["diff"]["remainder"]["old"]), Fr(1, 1000)); self.assertEqual(Fr(pv["diff"]["remainder"]["new"]), Fr(1, 1000))
        self.assertEqual([(x["id"], Fr(x["weight_saved"]), Fr(x["weight_new"])) for x in pv["links"]], [(self.cl, Fr(1, 2), Fr(7, 20))])
        self.assertTrue(pv["same_address"])
        for lang, word in (("en", "Reload holdings from a new document"), ("fr", "Recharger les avoirs depuis un nouveau document")):
            html = self.reload_page(lang)                                                         # the only newer copy is chosen for you
            self.assertIn(word, html); self.assertIn('data-diff-counts="1/1/1/1"', html); self.assertIn(f'data-affected-link="{self.cl}"', html); self.assertIn('data-save-offered="1"', html)
            self.assertIn('data-diff-delta="-0.15"', html)
        self.assertIn("pondération de ZZNR", self.reload_page("fr"))
        self.assertEqual(tree(self.ws), before)                                                    # preview writes nothing

    def test_save_adds_one_revision_keeps_the_old_one_marks_links_and_leaves_other_projects(self):
        h2 = self.add("h2.csv", H2, "ZZEF", "fictional:t/zzef.csv", "2027-01-29"); v1 = json.dumps(self.st.get(self.eh, 1), sort_keys=True)
        b_before = {k: v for k, v in self.states().items() if k[0] == self.pidb}
        self.assertEqual(self.reload_save(h2)[0], "redirect")
        h = self.st.history(self.eh); self.assertEqual([(x["revision"], x["body"]["as_of"]) for x in h], [(1, "2026-12-31"), (2, "2027-01-29")])
        self.assertEqual(json.dumps(self.st.get(self.eh, 1), sort_keys=True), v1)                                    # the old snapshot is unchanged
        self.assertEqual(h[1]["body"]["source"]["doc_sha256"], h2); self.assertEqual(h[1]["parent_revision"], 1)
        self.assertEqual(self.states()[(self.pid, "ZZEF")], ("STALE", ["HOLDINGS_CHANGED"]))
        self.assertEqual({k: v for k, v in self.states().items() if k[0] == self.pidb}, b_before)                  # unrelated project untouched
        for lang in ("en", "fr"):
            html = page(EV.v_etf(self.d, lang, {"pid": [self.pid]}, "x")); self.assertIn(f'data-recheck-link="{self.cl}"', html)
        again = HV.post(self.d, "/project/holdings/reload", {"pid": self.pid, "rec": self.eh, "rev": "2", "sha": h2, "map": "QQ=ZZNR", "cov": "COMPLETE", "token": "x"}, {}, "en", "x")   # the same file again: nothing to reload
        self.assertEqual(again[1], 409); self.assertIn("RELOAD_NO_CHANGE", page(again[2])); self.assertEqual(len(self.st.history(self.eh)), 2)

    def test_stale_preview_and_a_changed_token_are_refused_and_nothing_is_written(self):
        h2 = self.add("h2.csv", H2, "ZZEF", "fictional:t/zzef.csv", "2027-01-29"); h3 = self.add("h3.csv", H2.replace("35.00", "36.00").replace("45.00", "44.00"), "ZZEF", "fictional:t/zzef.csv", "2027-02-02")
        pv = HV.reload_preview(self.d, self.pid, self.eh, h2, {})
        self.assertEqual(self.reload_save(h3)[0], "redirect")                                                         # another version is saved meanwhile
        before = tree(self.ws)
        r = HV.post(self.d, "/project/holdings/reload", {"pid": self.pid, "rec": self.eh, "rev": "1", "sha": h2, "map": "QQ=ZZNR", "cov": "COMPLETE", "token": pv["token"]}, {}, "fr", "x")
        self.assertEqual(r[1], 409); self.assertIn("Le relevé enregistré a changé", page(r[2])); self.assertEqual(tree(self.ws), before)
        pv3 = HV.reload_preview(self.d, self.pid, self.eh, h2, {})
        r = HV.post(self.d, "/project/holdings/reload", {"pid": self.pid, "rec": self.eh, "rev": "2", "sha": h2, "map": "QQ=ZZNR", "cov": "COMPLETE", "token": pv3["token"][::-1]}, {}, "en", "x")
        self.assertEqual(r[1], 409); self.assertEqual(tree(self.ws), before)

    def test_unchanged_bytes_retrieved_later_offer_no_reload(self):
        p = self.tmp / "h1_again.csv"; p.write_text(H1, encoding="utf-8")
        PRP.add_document(self.ws, p, ticker="ZZEF", name="ZZEF", url="fictional:t/zzef.csv", published="2027-01-05", retrieved="2027-02-01T00:00:00Z", title="again", form="FICTIONAL")
        self.assertEqual(HV.newer_for(self.d, self.st.get(self.eh)["body"]), [])
        html = page(HV.v_holdings(self.d, "en", {"pid": [self.pid]}, "x")); self.assertNotIn("data-reload-offered", html)
        self.assertIn('data-newer-copies="0"', self.reload_page("en"))
        with self.assertRaises(DeltaRefusal) as cm:
            HV.reload_preview(self.d, self.pid, self.eh, self.h1, {})
        self.assertEqual(cm.exception.code, "RELOAD_NO_CHANGE")

    def test_incompatible_layout_and_missing_bytes_are_typed_refusals(self):
        bad = self.add("bad.csv", 'Fund Holdings as of,"Jan 29, 2027"\nSymbol,Holding,Pct\nQQ,N,35\n', "ZZEF", "fictional:t/zzef.csv", "2027-01-29")
        gone = self.add("gone.csv", H2.replace("35.00", "34.00"), "ZZEF", "fictional:t/zzef.csv", "2027-01-30"); self.drop_bytes(gone)
        before = tree(self.ws)
        for sha, code in ((bad, "ETF_HOLDINGS"), (gone, "NO_DOCUMENT")):
            for lang in ("en", "fr"):
                html = self.reload_page(lang, sha=sha, go="1"); self.assertIn(f'data-refused="{code}"', html); self.assertNotIn('data-save-offered="1"', html)
            r = HV.post(self.d, "/project/holdings/reload", {"pid": self.pid, "rec": self.eh, "rev": "1", "sha": sha, "map": "", "cov": "COMPLETE", "token": "x"}, {}, "en", "x"); self.assertEqual(r[1], 409)
        self.assertEqual(tree(self.ws), before)

    def test_regression_unsupported_csv_layout_on_the_snapshot_page_is_a_typed_refusal(self):
        """Fails on 26671a49: StopIteration / KeyError / InvalidOperation escaped the holdings page."""
        for i, body in enumerate(('Fund Holdings as of,"Jan 29, 2027"\nSymbol,Holding,Pct\nQQ,N,35\n', 'Fund Holdings as of,"Jan 29, 2027"\n \nTicker,Name,Weight (%)\n"QQ","N","35"\n',
                                  'Fund Holdings as of,"Jan 29, 2027"\n \nTicker,Name,Asset Class,Weight (%),Exchange,Currency\n"QQ","N","Equity","abc","Toronto Stock Exchange","CAD"\n')):
            sha = self.add(f"bad{i}.csv", body, "ZZEF", f"fictional:t/bad{i}.csv", "2027-01-29")
            q = {k: [v] for k, v in {"sha": sha, "mode": "CSV", "fund": "ZZEF", "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "MARKET_VALUE", "cov": "COMPLETE", "pid": self.pid, "go": "1"}.items()}
            with self.assertRaises(DeltaRefusal) as cm:
                HV.snapshot(self.d, q)
            self.assertEqual(cm.exception.code, "ETF_HOLDINGS")
            self.assertIn('data-refused="ETF_HOLDINGS"', page(HV.v_holdings(self.d, "fr", q, "x")))

    def test_a_statement_line_snapshot_is_never_re_read_automatically(self):
        doc = self.add("stmt.html", "<html><body><p>Schedule of investments as at 2027-01-31</p><p>ZZNR common 40.0%</p></body></html>", "ZZLN", "fictional:t/stmt", "2027-02-01")
        q = {"sha": doc, "mode": "LINES", "fund": "ZZLN", "mic": "XTSE", "cls": "units", "ccy": "CAD", "asof": "2027-01-31", "asofq": "Schedule of investments as at 2027-01-31", "basis": "NET_ASSETS", "cov": "PARTIAL", "lines": "DIRECT_EQUITY | 40 | ZZNR | ZZNR common 40.0%", "pid": self.pid}
        q["token"] = HV._token(HV.snapshot(self.d, {k: [v] for k, v in q.items()})); self.assertEqual(HV.post(self.d, "/project/holdings/save", q, {}, "en", "x")[0], "redirect")
        lid = next(r_["id"] for r_ in self.st.current("ETF_HOLDINGS") if r_["body"]["fund"] == "ZZLN")
        html = page(HV.v_holdings(self.d, "fr", {"pid": [self.pid], "act": ["reload"], "rec": [lid], "sha": [self.n1]}, "x"))
        self.assertIn('data-refused="RELOAD_LINES"', html); self.assertNotIn('data-save-offered="1"', html); self.assertIn("mode=LINES", html)

    def test_reload_refused_outside_an_isolated_workspace(self):
        h2 = self.add("h2.csv", H2, "ZZEF", "fictional:t/zzef.csv", "2027-01-29"); (self.d.root / R.ISOLATION_MARKER).unlink(); before = tree(self.ws)
        r = self.reload_save(h2); self.assertEqual(r[1], 409); self.assertEqual(tree(self.ws), before)


class RevisionHandoff(Base):
    def test_regression_revision_of_a_holdings_file_reaches_the_reload_and_recheck_previews(self):
        """Fails on 26671a49: a project whose documents are holdings files and quoted notices had no document revision on its revisions
        page, so HOLDINGS_RELOAD_REQUIRED could not be reached; and the warning had no next step."""
        h2 = self.add("h2.csv", H2, "ZZEF", "fictional:t/zzef.csv", "2027-01-29")
        for lang in ("en", "fr"):
            html = page(RV.v_revisions(self.d, lang, {"pid": [self.pid], "go": ["1"], "mode": ["doc"], "doc_old": [self.h1], "doc_new": [h2]}, "x"))
            self.assertIn('data-reason="HOLDINGS_RELOAD_REQUIRED"', html); self.assertIn(f'data-handoff="HOLDINGS_RELOAD:{self.eh}"', html); self.assertIn(f'data-handoff="LINK_RECHECK:{self.cl}"', html)
            self.assertIn(f"act=reload&amp;rec={self.eh}&amp;sha={h2}", html)
            self.assertNotIn(f"act=recheck&amp;rec={self.cl}&amp;sha=", html)                         # the link's quotation is not in the revised holdings file
            self.assertIn(f'data-arrival="{self.h1}:{h2}"', page(RV.v_revisions(self.d, lang, {"pid": [self.pid]}, "x")))
        n2 = self.add("n2.html", NOTE.format(a=INTRO, b=QUOTE + " Paid on 2027-03-01."), "ZZNR", "fictional:t/notice", "2027-03-02")
        html = page(RV.v_revisions(self.d, "fr", {"pid": [self.pid], "go": ["1"], "mode": ["doc"], "doc_old": [self.n1], "doc_new": [n2]}, "x"))
        self.assertIn(f"act=recheck&amp;rec={self.cl}&amp;sha={n2}", html); self.assertIn("revérifier le lien d’entreprise", html)


class LinkRecheck(Base):
    def test_changed_bytes_same_address_recheck_needs_date_and_confirmation_then_saves_a_new_version(self):
        n2 = self.add("n2.html", NOTE.format(a=INTRO, b=QUOTE) + "<p>Update: the March payment was made.</p>", "ZZNR", "fictional:t/notice", "2027-03-02")
        self.assertEqual(self.states()[(self.pid, "ZZEF")], ("STALE", ["NEWER_COMPANY_DOCUMENT"])); v1 = json.dumps(self.st.get(self.cl, 1), sort_keys=True); before = tree(self.ws)
        for lang in ("en", "fr"):
            html = self.recheck_page(lang)
            self.assertIn('data-locate="FOUND"', html); self.assertIn('data-blocked="RECHECK_DATE"', html); self.assertNotIn('data-save-offered="1"', html)
            self.assertIn('data-date-saved="2027-01-06"', html); self.assertIn('data-date-doc="2027-03-02"', html); self.assertIn(f"sha={n2}", html)        # opens the new document at the quotation
            html = self.recheck_page(lang, cdate="2027-03-02"); self.assertIn('data-save-offered="1"', html); self.assertIn('data-context-state="CONTEXT_CHANGED"', html); self.assertIn("Update: the March payment was made.", html)
        x, r = self.recheck_save(ack="", cdate="2027-03-02"); self.assertEqual(r[1], 409); self.assertIn("Confirm that you read", page(r[2]))
        x, r = self.recheck_save(ack="1"); self.assertEqual(r[1], 409)                                   # no date: refused
        self.assertEqual(tree(self.ws), before)                                                         # previews and refusals wrote nothing
        x, r = self.recheck_save(cdate="2027-03-02"); self.assertEqual(r[0], "redirect")
        h = self.st.history(self.cl); self.assertEqual([x_["revision"] for x_ in h], [1, 2]); self.assertEqual(json.dumps(self.st.get(self.cl, 1), sort_keys=True), v1)
        b2 = h[1]["body"]; self.assertEqual(b2["condition"]["statement"]["doc_sha256"], n2); self.assertEqual(b2["condition"]["event_date"], "2027-03-02")
        self.assertEqual(b2["recheck"]["document"], {"saved": self.n1, "now": n2}); self.assertEqual(b2["recheck"]["quotation"]["state"], "FOUND"); self.assertEqual(b2["recheck"]["of"], {"id": self.cl, "revision": 1})
        self.assertEqual(self.states()[(self.pid, "ZZEF")], ("CURRENT", []))
        self.assertEqual(h[0]["body"]["condition"]["statement"]["doc_sha256"], self.n1)                 # the historical link still cites the old bytes

    def test_changed_quote_location_and_contradictory_context_are_shown_not_resolved(self):
        moved = self.add("n_moved.html", "<html><body><p>Section 1. Unrelated fictional preamble that pushes the paragraph further down the page.</p>" + NOTE.format(a=INTRO, b=QUOTE)[12:], "ZZNR", "fictional:t/notice", "2027-03-02")
        x = EV.recheck(self.d, self.pid, self.cl, {"sha": [moved], "cdate": ["2027-03-02"]})
        self.assertEqual((x["loc"]["state"], x["context_state"]), ("FOUND", "MOVED")); self.assertNotEqual(x["chosen"]["offset"], x["old_loc"]["occurrences"][0]["offset"])
        contra = self.add("n_contra.html", NOTE.format(a="Correction issued by the fictional issuer.", b=QUOTE + " That statement is withdrawn: the payment was made in January."), "ZZNR", "fictional:t/notice", "2027-03-03")
        x = EV.recheck(self.d, self.pid, self.cl, {"sha": [contra], "cdate": ["2027-03-03"]}); self.assertEqual(x["context_state"], "CONTEXT_CHANGED")
        html = self.recheck_page("fr", sha=contra, cdate="2027-03-03"); self.assertIn("le texte autour a changé", html); self.assertIn("payment was made in January", html)

    def test_two_newer_copies_that_differ_are_listed_and_none_is_chosen(self):
        a = self.add("na.html", NOTE.format(a=INTRO, b=QUOTE + " Version A."), "ZZNR", "fictional:t/notice", "2027-03-02")
        b = self.add("nb.html", NOTE.format(a=INTRO, b="Northern Resources paid in full."), "ZZNR", "fictional:t/notice", "2027-03-02")
        for lang in ("en", "fr"):
            html = self.recheck_page(lang, cdate="2027-03-02")
            self.assertIn('data-conflicting-copies="2"', html); self.assertIn('data-locate="NOT_CHOSEN"', html); self.assertIn('data-blocked="RECHECK_NOT_LOCATED"', html)
            self.assertIn(f'data-newer="{a}"', html); self.assertIn(f'data-newer="{b}"', html)
        self.assertEqual(EV.recheck(self.d, self.pid, self.cl, {"sha": [b], "cdate": ["2027-03-02"]})["loc"]["state"], "NOT_FOUND")

    def test_changed_period_in_the_quotation(self):
        old_q = "Northern Resources will pay on January 5, 2027."; new_q = "Northern Resources will pay on February 5, 2027."
        n_old = self.add("p_old.html", NOTE.format(a=INTRO, b=old_q), "ZZNR", "fictional:t/pay", "2027-01-02")
        self.assertEqual(EV.post(self.d, "/project/etf/save", {"pid": self.pid, "fund": "ZZEF", "company": "ZZNR", "cond": "STATEMENT", "csha": n_old, "cq": old_q, "cdate": "2027-01-05"}, {}, "en", "x")[0], "redirect")
        self.cl = self.st.current("COMPANY_LINK")[-1]["id"]
        n_new = self.add("p_new.html", NOTE.format(a=INTRO, b=new_q), "ZZNR", "fictional:t/pay", "2027-01-20")
        self.assertEqual(EV.recheck(self.d, self.pid, self.cl, {"cdate": ["2027-01-05"]})["loc"]["state"], "NOT_FOUND")       # the old quotation is not carried into the new bytes
        x = EV.recheck(self.d, self.pid, self.cl, {"cq": [new_q], "cdate": ["2027-01-05"]}); self.assertEqual((x["quote_date"], x["blocked"]), ("2027-02-05", "RECHECK_DATE_DIFFERS"))
        x, r = self.recheck_save(cq=new_q, cdate="2027-02-05"); self.assertEqual(r[0], "redirect")
        b2 = self.st.get(self.cl)["body"]; self.assertEqual((b2["condition"]["statement"]["quote"], b2["condition"]["event_date"], b2["recheck"]["quotation"]["changed_from_saved"]), (new_q, "2027-02-05", True))

    def test_withdrawn_source_and_missing_archived_bytes_offer_no_save(self):
        w = self.add("n_wd.html", NOTE.format(a=INTRO, b="This notice has been withdrawn."), "ZZNR", "fictional:t/notice", "2027-03-02")
        before = tree(self.ws)
        for lang in ("en", "fr"):
            html = self.recheck_page(lang, cdate="2027-03-02"); self.assertIn('data-locate="NOT_FOUND"', html); self.assertIn('data-save-offered="0"', html)
        x, r = self.recheck_save(cdate="2027-03-02"); self.assertEqual(r[1], 409); self.assertIn("not located", page(r[2]))
        self.assertEqual(tree(self.ws), before)
        g = self.add("n_gone.html", NOTE.format(a=INTRO, b=QUOTE + " New."), "ZZNR", "fictional:t/notice", "2027-03-05"); self.drop_bytes(g)
        x = EV.recheck(self.d, self.pid, self.cl, {"sha": [g], "cdate": ["2027-03-05"]}); self.assertEqual((x["loc"]["state"], x["new_bytes"], x["blocked"]), ("DOCUMENT_NOT_ON_FILE", "SOURCE_MISSING", "RECHECK_NOT_LOCATED"))
        self.assertEqual(len(self.st.history(self.cl)), 1)

    def test_unchanged_bytes_and_unrelated_projects_stay_current(self):
        st = self.st
        plan = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "label": "FICTIONAL ZZNR condition", "money_unit": "CAD", "currency": "CAD", "share_unit": "shares", "share_class": "common", "entity": "ZZNR (fictional)",
                "opening_shares": "1000", "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
                "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": "15", "entity": "ZZNR (fictional)", "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
                "obligations": [{"id": "P20", "date": "2027-01-05", "amount": "20", "use": "debt", "entity": "ZZNR (fictional)", "label": "Payment 20", "origin": "ASSUMPTION"}], "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
        rp = F.save(self.d, plan, F.preview(plan)["token"], project=self.pidb)
        self.assertEqual(EV.post(self.d, "/project/etf/save", {"pid": self.pidb, "fund": "ZZPT", "company": "ZZNR", "plan": rp["id"], "cond": "PLAN"}, {}, "en", "x")[0], "redirect")
        p = self.tmp / "n1_again.html"; p.write_text(NOTE.format(a=INTRO, b=QUOTE), encoding="utf-8")
        PRP.add_document(self.ws, p, ticker="ZZNR", name="ZZNR", url="fictional:t/notice", published="2027-01-06", retrieved="2027-02-01T00:00:00Z", title="again", form="FICTIONAL")
        self.assertEqual(self.states(), {(self.pid, "ZZEF"): ("CURRENT", []), (self.pidb, "ZZPT"): ("CURRENT", [])})
        self.assertIn('data-link-state="CURRENT"', self.recheck_page("en"))
        self.add("n2.html", NOTE.format(a=INTRO, b=QUOTE + " Later."), "ZZNR", "fictional:t/notice", "2027-03-02")
        self.assertEqual(self.states(), {(self.pid, "ZZEF"): ("STALE", ["NEWER_COMPANY_DOCUMENT"]), (self.pidb, "ZZPT"): ("CURRENT", [])})    # an issuer's new document does not touch project B

    def test_a_concurrent_new_version_makes_the_preview_stale(self):
        self.add("n2.html", NOTE.format(a=INTRO, b=QUOTE), "ZZNR", "fictional:t/notice", "2027-03-02")
        x = EV.recheck(self.d, self.pid, self.cl, {"cdate": ["2027-03-02"]})
        _, r = self.recheck_save(cdate="2027-03-02"); self.assertEqual(r[0], "redirect")
        r = EV.post(self.d, "/project/etf/recheck", {"pid": self.pid, "rec": self.cl, "rev": "1", "cdate": "2027-03-02", "token": x["token"], "ack": "1"}, {}, "en", "x")
        self.assertEqual(r[1], 409); self.assertEqual(len(self.st.history(self.cl)), 2)


class PackageReplay(Base):
    def rows(self):
        v = PP.verify3(PP.export3(self.d, P.get(self.d, self.pid)))
        return {x["record"]: x for x in v["drafts16"]["rows"]}

    def test_regression_a_link_saved_on_an_earlier_holdings_version_says_so_then_reproduces_after_recheck(self):
        """Fails on 26671a49: the stale link was reported NOT_REPRODUCED (as if its numbers disagreed) instead of the precise limitation."""
        h2 = self.add("h2.csv", H2, "ZZEF", "fictional:t/zzef.csv", "2027-01-29")
        self.assertEqual(self.rows()[f"{self.cl}@1"]["state"], "REPRODUCED")
        self.snap(h2, "ZZEF", self.pid)                                                       # a new revision of the fund's snapshot (the ordinary save; reload does the same)
        row = self.rows()[f"{self.cl}@1"]
        self.assertEqual(row["state"], "NOT_REPRODUCIBLE_HOLDINGS_VERSION_NOT_CARRIED"); self.assertEqual((row["pinned"], row["carried"]), ({"ZZEF": f"{self.eh}@1"}, {"ZZEF": f"{self.eh}@2"}))
        _, r = self.recheck_save(cdate="2027-01-06"); self.assertEqual(r[0], "redirect")
        rows = self.rows(); self.assertEqual(rows[f"{self.cl}@2"]["state"], "REPRODUCED"); self.assertEqual([l_["weight"] for l_ in rows[f"{self.cl}@2"]["lines"]], ["0.35"])
        self.assertNotIn(f"{self.cl}@1", rows)


if __name__ == "__main__":
    unittest.main()
