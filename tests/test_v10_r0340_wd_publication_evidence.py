"""R03-40 worker wd (order item 6, R0339-LIM-05): publication evidence on source and revision pages. Every recorded publication time is
shown with its provenance (a conflict is stated, never collapsed), retrieval/event/correction dates are labelled as what they are, and the
date the historical-cutoff rule used — with its decision — is the engine's own output. Fictional data in temp dirs only.

Tests marked "fails on 3d5ea69a" were run against that commit's v9 tree (git archive into a temp dir) and failed on their assertions."""
from __future__ import annotations

import hashlib
import html as H
import json
import os
import pathlib
import re
import tempfile
import unittest

from v9.delta import citectx as CX, ctxbind as CB, desk as K, practice as PR, research as R, revision_view as RV, source_view as SV   # noqa: E402
from v9.delta import srcindex as SI, srcrev as SR, tables as TB                                                                      # noqa: E402
from v9.delta.contracts import DeltaRefusal                                                                                         # noqa: E402
from v9.delta.store import DeltaStore                                                                                               # noqa: E402

URL = "https://fictional.invalid/zzfx/obligations.htm"


def _cut(d):
    return {"date": d, "calendar": "UTC_END_OF_DAY"}


def _tree(root):
    out = {}
    for dp, dns, fns in os.walk(root):
        for n in dns + fns:
            p = pathlib.Path(dp) / n; s = p.stat(); out[str(p)] = (s.st_size, s.st_mtime_ns)
    return out


class _WS:
    def __init__(self, tc):
        tmp = tempfile.TemporaryDirectory(); tc.addCleanup(tmp.cleanup); o = PR.init(pathlib.Path(tmp.name) / "p")
        self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"]); self.st = R.ResearchStore(self.d.root); self.f = PR.seed_f15(self.d, self.root)
        self.pid = self.f["project"]; self.s0 = self.f["documents"]["s0"]

    def doc(self, tag, head=None):
        html = PR._doc(f"Fixture Co obligations ({tag}, synthetic R03-40 wd)", PR._t(PR.USD, [head or PR.F15_DUE], [["Interest received", "9"], ["Payment due", "28"], ["Service fee", "4"]]))
        b = html.encode(); sha = hashlib.sha256(b).hexdigest(); (self.root / PR.SRC / f"wd_{tag}.htm").write_bytes(b); return sha, b

    def add(self, tag, pubs, ret="2026-12-02T01:00:00Z", head=None, title=None, sid=None, entries=None):
        sha, b = self.doc(tag, head); ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text())
        pe = entries if entries is not None else [{"source_id": f"{sid or 'fictional:wd_' + tag}:{i}", "version": 1, "url": URL, "title": title or tag, "form": "FICTIONAL", "issuer": "fictional",
                                                   "accession": None, "published_at": p, "published_at_status": "OBSERVED", "rights": "FICTIONAL"} for i, p in enumerate(pubs)]
        idx["documents"][sha] = {"bytes": len(b), "derived_from": [], "events": [{"content_type": "text/html", "final_url": URL, "log": "v10/sources/practice_r0313/FETCH.json", "reconstructed": False,
                                                                                  "retrieved_at": ret, "url": URL}], "media_type": "text/html", "paths": [f"{PR.SRC}/wd_{tag}.htm"], "roles": ["FIXTURE"], "sha256": sha, "publication": pe}
        ip.write_text(json.dumps(idx, sort_keys=True)); return sha, b

    def append_pub(self, sha, pub):
        ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text()); d = idx["documents"][sha]
        d["publication"].append({"source_id": "fictional:wd_appended", "version": 1, "url": URL, "title": "appended", "form": "FICTIONAL", "issuer": "fictional", "accession": None,
                                 "published_at": pub, "published_at_status": "OBSERVED", "rights": "FICTIONAL"})
        ip.write_text(json.dumps(idx, sort_keys=True))

    def assoc(self, sha, raw, head=None, publication=None):
        t, r, c = SR._locate(TB.extract(raw), "Payment due", [head or PR.F15_DUE])[0]; pp = CB.propose(raw, t, r, c)
        prop = {"state": "PROPOSED", "question": {"tid": "ZZ-PRACTICE (fictional, no question)", "version": 1}, "citation": {"fact_id": "fact:ZZFX:payment-due (fictional)", "sha256": sha, "value": pp["value"]["value"],
                "unit": "USD_million", "quote": "Payment due"}, "proposal": pp, "dei_mapping": {}}
        body = CX.draft(prop, {"currency": "USD"}, use_source_mapping=False)
        if publication:
            body["publication"] = publication
        return CX.save(self.d, body, project=self.pid, name="Citation context: Payment due (wd)")

    def preview(self, mode, sha, cutoff, a=None):
        if mode == "DOC":
            return SR.preview_document(self.d, self.s0, sha, project=self.pid, cutoff=cutoff)
        return SR.preview(self.d, self.st.get(self.f["C1"]), a, cutoff=cutoff, project=self.pid)

    def form(self, mode, sha, c, token, a=None):
        f = {"pid": self.pid, "cutoff": c, "csrf": "tok"} | ({"token": token} if token is not None else {})
        if mode == "DOC":
            f.update(mode="doc", doc_old=self.s0, doc_new=sha)
        else:
            c1 = self.st.get(self.f["C1"]); f.update(old=f'{c1["id"]}@{c1["revision"]}', new=f'{a["id"]}@{a["revision"]}')
        return f

    def page(self, f, lang="en"):
        q = {k: [v] for k, v in f.items() if k not in ("token", "csrf")}; q["go"] = ["1"]
        b = RV.v_revisions(self.d, lang, q, "tok"); return b.decode() if isinstance(b, bytes) else b

    def source(self, sha, cutoff=None, lang="en", url=URL):
        q = {"url": [url], "lang": [lang]} | ({"sha": [sha]} if sha else {}) | ({"cutoff": [cutoff]} if cutoff else {})
        b = SV.v_source(self.d, lang, q); return getattr(b, "status", 200), b.decode()


def _g(chunk, a):
    return [H.unescape(x) for x in re.findall(r'%s="([^"]*)"' % a, chunk)]


def _new_side(page):
    m = re.search(r'<details[^>]*data-doc-side="new">(.*?)</details>', page, re.S)
    return m.group(1) if m else ""


def _facts(chunk):
    rt = _g(chunk, "data-rule-times")
    return {"times": (rt[0].split("|") if rt[0] else []) if rt else None, "state": (_g(chunk, "data-cutoff-state") or [None])[0], "basis": (_g(chunk, "data-rule-basis") or [None])[0],
            "each": dict(zip(_g(chunk, "data-rule-time"), _g(chunk, "data-rule-time-state"))), "pubs": _g(chunk, "data-pub-obs"), "rets": _g(chunk, "data-retrieval"), "conflict": 'data-pub-conflict="1"' in chunk}


CASES = [("single", ["2026-12-01T12:00:00Z"], ["2026-12-05", "2026-11-30"], {}), ("conflict_a", ["2026-11-21T09:00:00Z", "2026-12-03T09:00:00Z"], ["2026-11-25", "2026-12-05"], {}),
         ("conflict_b", ["2026-12-03T09:00:00Z", "2026-11-21T09:00:00Z"], ["2026-11-25", "2026-12-05"], {}), ("frac", ["2026-11-30T23:59:59.500Z"], ["2026-11-30", "2026-11-29"], {}),
         ("none", [], ["2026-11-25", "2026-12-05"], {"ret": "2026-11-21T02:00:00Z"}), ("ret_after", ["2026-11-21T09:00:00Z"], ["2026-11-25"], {"ret": "2026-12-09T01:00:00Z"}),
         ("ret_before", ["2026-12-02T09:00:00Z"], ["2026-11-25"], {"ret": "2026-11-21T01:00:00Z"}), ("event_before", ["2026-12-03T09:00:00Z"], ["2026-11-30"], {"head": "September 30, 2026"}),
         ("dateonly", ["2026-11-30"], ["2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01"], {})]


class PageAgreesWithEngine(unittest.TestCase):
    def test_page_basis_equals_engine_decision_for_every_case(self):
        """Item 2: the rule date, the per-time states and the decision a page shows are the engine's (document_identity/_decide and
        availability_block/association_block), on the revision page and the source page, in EN and FR, and the save outcome agrees."""
        n = 0
        for mode in ("DOC", "ASSOC"):
            for tag, pubs, cutoffs, kw in CASES:
                for c in cutoffs:
                    with self.subTest(mode=mode, case=tag, cutoff=c):
                        ws = _WS(self); sha, raw = ws.add(tag, pubs, **kw); a = ws.assoc(sha, raw, head=kw.get("head")) if mode == "ASSOC" else None
                        pv = ws.preview(mode, sha, _cut(c), a); nd = pv["documents"]["new"]; b = nd["cutoff_basis"]
                        self.assertEqual(b["state"], nd["availability"]["state"]); self.assertEqual(b["times"], sorted(set(pubs)))
                        f = ws.form(mode, sha, c, pv["logical_request"], a)
                        for lang in ("en", "fr"):
                            page = ws.page(f, lang); p = _facts(_new_side(page))
                            self.assertEqual((p["times"], p["state"], p["basis"]), (b["times"], nd["availability"]["state"], b["kind"]), lang)
                            self.assertEqual(p["each"], {t: x["state"] for t, x in b["each"].items()}, lang)
                            dec = (_g(page, "data-save-decision") or [None])[0]
                            self.assertEqual(dec, "REFUSED" if pv["save_blocked"] else "ALLOWED", lang)
                            self.assertEqual("/project/revisions/save" in page, dec == "ALLOWED", lang)
                            st, sp = ws.source(sha, c, lang); s = _facts(sp)
                            self.assertEqual((st, s["times"], s["state"], s["each"]), (200, p["times"], p["state"], p["each"]), lang)
                        before = _tree(ws.root)
                        try:
                            out = SR.save(ws.d, pv, project=ws.pid)["state"]
                        except DeltaRefusal as exc:
                            out = exc.code; self.assertEqual(_tree(ws.root), before)
                        self.assertEqual(out, "SRCREV_NOT_AVAILABLE_AT_CUTOFF" if pv["save_blocked"] else "COMMITTED")
                        n += 1
        self.assertEqual(n, 2 * sum(len(c) for _t, _p, c, _k in CASES))

    def test_availability_decision_and_saved_proposal_format_unchanged(self):
        """The basis is beside the decision, not in it: the availability a proposal saves keeps the R03-39 keys only."""
        ws = _WS(self); sha, raw = ws.add("fmt", ["2026-11-21T09:00:00Z", "2026-11-22T09:00:00Z"]); pv = ws.preview("DOC", sha, _cut("2026-12-05"))
        self.assertLessEqual(set(pv["availability"]["new"]), {"state", "interval", "cutoff", "why", "publications", "conflict"})
        self.assertEqual(pv["availability"]["new"], SR._availability_all(["2026-11-21T09:00:00Z", "2026-11-22T09:00:00Z"], SR.instant("2026-11-21T09:00:00Z"), _cut("2026-12-05")))
        SR.save(ws.d, pv, project=ws.pid); body = R.ResearchStore(ws.d.root).records("SOURCE_REVISION")[-1]["body"]
        self.assertNotIn("cutoff_basis", json.dumps(body)); self.assertNotIn("documents", body)

    def test_request_stated_publication_is_named_as_the_basis(self):
        ws = _WS(self); sha, _ = ws.add("req", ["2026-11-21T09:00:00Z"])
        pv = SR.preview_document(ws.d, ws.s0, sha, project=ws.pid, cutoff=_cut("2026-11-25"), new_publication=SR.instant("2026-12-03T09:00:00Z"))
        b = pv["documents"]["new"]["cutoff_basis"]
        self.assertEqual((b["kind"], b["times"], b["state"]), ("PUBLICATION_STATED_IN_REQUEST", ["2026-12-03T09:00:00Z"], "UNAVAILABLE"))
        self.assertEqual(pv["save_blocked"]["code"], "SRCREV_NOT_AVAILABLE_AT_CUTOFF")


class SourcePage(unittest.TestCase):
    def test_source_page_lists_every_recorded_publication_time_and_the_conflict(self):
        """R0339-LIM-05 (fails on 3d5ea69a): the page showed only the first recorded time (here 2026-12-03) while availability used both."""
        ws = _WS(self); sha, _ = ws.add("conflict", ["2026-12-03T09:00:00Z", "2026-11-21T09:00:00Z"])
        for lang in ("en", "fr"):
            st, p = ws.source(sha, "2026-11-25", lang); t = H.unescape(re.sub(r"<[^>]+>", " ", p))
            self.assertEqual(st, 200)
            self.assertIn("2026-11-21T09:00:00Z", t); self.assertIn("2026-12-03T09:00:00Z", t)
            self.assertIn('data-pub-conflict="1"', p); self.assertEqual(_facts(p)["state"], "UNKNOWN")
            self.assertEqual(_facts(p)["state"], SR.document_identity(ws.d, sha, _cut("2026-11-25"))["availability"]["state"])

    def test_fetch_log_availability_note_is_not_labelled_a_publication(self):
        """Fails on 3d5ea69a: a fetch log's available_at was shown as 'Published (recorded by the filing or ledger)' when no publication was
        recorded; it is labelled as the fetch log's note and the rule states that no publication is recorded."""
        ws = _WS(self); sha, b = ws.doc("fetchav"); log = ws.root / PR.SRC / "FETCH.json"; L = json.loads(log.read_text())
        L["documents"].append({"name": "wd_fetchav.htm", "url": "https://fictional.invalid/zzfx/fetchav.htm", "status": "RETRIEVED", "sha256": sha, "retrieved_at": "2026-11-20T01:00:00Z", "available_at": "2026-11-15T00:00:00Z"})
        log.write_text(json.dumps(L))
        _st, p = ws.source(None, url="https://fictional.invalid/zzfx/fetchav.htm"); t = H.unescape(re.sub(r"<[^>]+>", "", p))
        self.assertNotRegex(t, r"Published[^\n]{0,60}: 2026-11-15")
        self.assertIn('data-fetch-available-at="2026-11-15T00:00:00Z"', p); self.assertIn('data-rule-basis="NO_PUBLICATION_RECORDED"', p)

    def test_unknown_publication_fraction_and_retrieval_are_labelled(self):
        ws = _WS(self); sha, _ = ws.add("none", [], ret="2026-11-21T02:00:00Z")
        p = ws.source(sha, "2026-12-05")[1]; f = _facts(p)
        self.assertEqual((f["pubs"], f["times"], f["state"], f["rets"]), ([""], [], "UNKNOWN", ["2026-11-21T02:00:00Z"]))
        self.assertIn("the publication date is unknown", H.unescape(p))
        ws = _WS(self); sha, _ = ws.add("unk", [], entries=[{"source_id": "fictional:wd_unk", "version": 1, "url": URL, "title": "unk", "published_at": None, "published_at_status": "UNKNOWN", "rights": "FICTIONAL"}])
        p = ws.source(sha)[1]; self.assertEqual(_g(p, "data-pub-status"), ["UNKNOWN"]); self.assertEqual(_facts(p)["times"], [])
        ws = _WS(self); sha, _ = ws.add("frac", ["2026-11-30T23:59:59.500Z"])
        f = _facts(ws.source(sha, "2026-11-30")[1]); self.assertEqual((f["pubs"], f["times"], f["state"]), (["2026-11-30T23:59:59.500Z"], ["2026-11-30T23:59:59.500Z"], "AVAILABLE"))

    def test_invalid_cutoff_is_a_typed_refusal(self):
        ws = _WS(self); sha, _ = ws.add("bad", ["2026-11-21T09:00:00Z"])
        for bad in ("2026-13-40", "yesterday", "2026-11-25T00:00:00Z"):
            for lang in ("en", "fr"):
                st, p = ws.source(sha, bad, lang)
                self.assertEqual(st, 400, (bad, lang)); self.assertIn("SOURCE_CUTOFF", p); self.assertNotIn("Traceback", p); self.assertNotIn(str(ws.root), p)
        self.assertIn("La date limite de recherche n’est pas valide.", H.unescape(ws.source(sha, "2026-13-40", "fr")[1]))

    def test_recorded_text_is_escaped(self):
        ws = _WS(self); sha, _ = ws.add("esc", ["2026-12-01T12:00:00Z"], title='<script>alert("t")</script>&', sid="fictional:<b>wd</b>")
        for p in (ws.source(sha, "2026-12-05")[1], ws.page(ws.form("DOC", sha, "2026-12-05", "x"))):
            self.assertNotIn("<script>alert", p); self.assertNotIn("<b>wd</b>", p); self.assertIn("&lt;script&gt;alert(", p)


class Corrections(unittest.TestCase):
    def test_ledger_correction_is_shown_beside_the_original_with_who_and_when(self):
        """A later ledger version of the same source record (a correction) is listed beside v1 (never overwriting it) with the ledger's
        own entry time; a superseding record is listed and not used by the rule."""
        ws = _WS(self); sha, b = ws.doc("corr"); led = DeltaStore(ws.root / "research/ledger"); sid = "fictional-corr"
        for v, (pub, obs) in enumerate((("2026-11-21T09:00:00Z", "2026-11-22T00:00:00Z"), ("2026-12-03T09:00:00Z", "2026-12-04T00:00:00Z")), 1):
            led.put("Source", {"source_id": sid, "title": f"corr v{v}", "issuer": "FICTIONAL", "url": URL, "rights": "FICTIONAL", "fictional": True, "published_at": pub, "observed_at": obs, "available_as_of": obs,
                               "version": v, "sha256": sha, "bytes": len(b)}, op_id=f"wd:corr:v{v}")
        led.put("Source", {"source_id": sid + "-b", "title": "superseding", "issuer": "FICTIONAL", "url": URL, "rights": "FICTIONAL", "fictional": True, "published_at": "2026-12-06T00:00:00Z", "observed_at": "2026-12-06T00:00:00Z",
                           "available_as_of": "2026-12-06T00:00:00Z", "version": 1, "supersedes": sid, "sha256": ws.f["documents"]["s1"]}, op_id="wd:corr:sup")
        built = SI.build(ws.root, ledger_file=SI.ledger_file_for(ws.d.root)); ip = SI.index_path(ws.d.root); idx = json.loads(ip.read_text()); idx["documents"][sha] = built["documents"][sha]; ip.write_text(json.dumps(idx, sort_keys=True))
        pv = ws.preview("DOC", sha, _cut("2026-11-25")); page = ws.page(ws.form("DOC", sha, "2026-11-25", pv["logical_request"])); ch = _new_side(page)
        self.assertEqual(_g(ch, "data-pub-obs"), ["2026-11-21T09:00:00Z", "2026-12-03T09:00:00Z"]); self.assertEqual(_g(ch, "data-pub-role"), ["FIRST_VERSION", "LATER_VERSION"])
        self.assertEqual(len(re.findall(r"entered in this workspace’s research ledger by owner at \d{4}-\d{2}-\d{2}T", H.unescape(ch))), 2)
        self.assertEqual(_g(ch, "data-superseded-by"), [sid + "-b"]); self.assertNotIn("2026-12-06T00:00:00Z", _facts(ch)["times"])
        self.assertEqual(_facts(ch)["state"], "UNKNOWN"); self.assertTrue(pv["save_blocked"])
        self.assertIn("2026-11-22T00:00:00Z", _g(ch, "data-retrieval"))                    # the ledger's observation time is a retrieval, never a publication
        self.assertNotIn("2026-11-22T00:00:00Z", _g(ch, "data-pub-obs"))

    def test_stale_preview_after_an_appended_record_both_modes(self):
        for mode in ("DOC", "ASSOC"):
            ws = _WS(self); sha, raw = ws.add("stale", ["2026-12-01T09:00:00Z"]); a = ws.assoc(sha, raw) if mode == "ASSOC" else None
            pv = ws.preview(mode, sha, _cut("2026-12-05"), a); self.assertFalse(pv["save_blocked"]); ws.append_pub(sha, "2026-12-07T09:00:00Z"); before = _tree(ws.root)
            k, code, body = RV.post(ws.d, "/project/revisions/save", ws.form(mode, sha, "2026-12-05", pv["logical_request"], a), {}, "en", "tok"); body = body.decode() if isinstance(body, bytes) else body
            self.assertEqual((k, code), ("html", 409), mode); self.assertEqual(_tree(ws.root), before, mode)
            f = _facts(_new_side(body)); self.assertEqual((f["times"], f["state"], f["conflict"]), (["2026-12-01T09:00:00Z", "2026-12-07T09:00:00Z"], "UNKNOWN", True), mode)
            self.assertEqual(_g(body, "data-save-decision"), ["REFUSED"], mode)

    def test_direct_posts_and_the_saved_proposal_page(self):
        for mode in ("DOC", "ASSOC"):
            ws = _WS(self); sha, raw = ws.add("post", ["2026-12-01T12:00:00Z"]); a = ws.assoc(sha, raw) if mode == "ASSOC" else None
            before = _tree(ws.root); k, code, body = RV.post(ws.d, "/project/revisions/save", ws.form(mode, sha, "2026-12-05", None, a), {}, "en", "tok")    # no preview, no token
            self.assertEqual((k, code), ("html", 409)); self.assertEqual(_tree(ws.root), before)
            pv = ws.preview(mode, sha, _cut("2026-12-05"), a); r = RV.post(ws.d, "/project/revisions/save", ws.form(mode, sha, "2026-12-05", pv["logical_request"], a), {}, "en", "tok")
            self.assertEqual(r[0], "redirect", mode)
            prop = R.ResearchStore(ws.d.root).records("SOURCE_REVISION")[-1]["id"]
            for lang in ("en", "fr"):
                p = RV.v_revisions(ws.d, lang, {"pid": [ws.pid], "proposal": [prop]}, "tok"); p = p.decode() if isinstance(p, bytes) else p
                self.assertEqual((_g(p, "data-saved-avail-new"), _g(p, "data-saved-cutoff")), (["AVAILABLE"], ["2026-12-05"]), (mode, lang))

    def test_association_own_publication_is_part_of_the_shown_decision(self):
        ws = _WS(self); sha, raw = ws.add("assocpub", ["2026-12-01T09:00:00Z"]); a = ws.assoc(sha, raw, publication=SR.instant("2026-12-07T09:00:00Z"))
        pv = ws.preview("ASSOC", sha, _cut("2026-12-05"), a); page = ws.page(ws.form("ASSOC", sha, "2026-12-05", pv["logical_request"], a))
        self.assertEqual(_facts(_new_side(page))["state"], "AVAILABLE")
        self.assertEqual((_g(page, "data-assoc-publication"), _g(page, "data-assoc-state"), _g(page, "data-save-decision")), (["2026-12-07T09:00:00Z"], ["UNAVAILABLE"], ["REFUSED"]))
        self.assertEqual(pv["save_blocked"]["code"], "SRCREV_NOT_AVAILABLE_AT_CUTOFF")


class RevisionPageDates(unittest.TestCase):
    def test_arrivals_and_document_choices_list_every_recorded_time(self):
        """Fails on 3d5ea69a: the arrival line showed the first OBSERVED time only and the document choice the first entry only."""
        ws = _WS(self); sha, _ = ws.add("arrive", ["2026-12-03T09:00:00Z", "2026-11-21T09:00:00Z"])
        for lang in ("en", "fr"):
            p = RV.v_revisions(ws.d, lang, {"pid": [ws.pid]}, "tok"); p = p.decode() if isinstance(p, bytes) else p
            line = re.search(r'data-arrival="%s:%s"[^>]*>(.*?)</li>' % (ws.s0, sha), p, re.S).group(1)
            self.assertIn("2026-11-21T09:00:00Z", line, lang); self.assertIn("2026-12-03T09:00:00Z", line, lang)
            opt = H.unescape(re.search(r'<option value="%s"[^>]*>([^<]*)</option>' % sha, p).group(1))
            self.assertIn("2026-11-21T09:00:00Z", opt, lang); self.assertIn("2026-12-03T09:00:00Z", opt, lang)

    def test_event_period_is_shown_as_a_period_and_never_used_by_the_rule(self):
        for mode in ("DOC", "ASSOC"):
            ws = _WS(self); sha, raw = ws.add("ev", ["2026-12-03T09:00:00Z"], head="September 30, 2026"); a = ws.assoc(sha, raw, head="September 30, 2026") if mode == "ASSOC" else None
            pv = ws.preview(mode, sha, _cut("2026-11-30"), a); page = ws.page(ws.form(mode, sha, "2026-11-30", pv["logical_request"], a))
            self.assertIn("2026-09-30", _g(page, "data-period"), mode); self.assertIn("September 30, 2026", _g(page, "data-period-heading"), mode)
            f = _facts(_new_side(page)); self.assertEqual((f["times"], f["state"]), (["2026-12-03T09:00:00Z"], "UNAVAILABLE"), mode)
            if mode == "DOC":                                                          # the cited cell is not located in the new document: not matched
                self.assertIn('data-period-unmatched="1"', page)


class MobileLayout(unittest.TestCase):
    def test_revision_technical_details_wrap_at_375px(self):
        """Fails on 3d5ea69a: the preview's technical-details JSON (64-character digests) was a pre-wrap block without overflow-wrap, so opening
        it widened a 375 px page to about 600 px (Playwright worker check, screens/SCREENS_375.json)."""
        ws = _WS(self); sha, _ = ws.add("mob", ["2026-12-01T12:00:00Z"])
        page = ws.page(ws.form("DOC", sha, "2026-12-05", "x"))
        self.assertIn('<pre style="white-space:pre-wrap;overflow-wrap:anywhere">', page)


if __name__ == "__main__":
    unittest.main()


class SameInstantAndLedgerChain(unittest.TestCase):
    """R03-40 internal review (Claude, not Codex): IR40 conflict question and IR40-03. Both fail on 44eafc52."""

    def test_same_instant_written_differently_is_not_a_conflict(self):
        """'…T12:00:00Z' / '…T12:00:00+00:00' / '…T12:00:00.000Z' are one instant for the rule (srcrev._interval): the page, the revision
        table, the choice label and /source.json must not say the recorded times differ; the recorded texts stay shown as recorded."""
        for pubs in (["2026-12-01T12:00:00Z", "2026-12-01T12:00:00+00:00"], ["2026-12-01T12:00:00Z", "2026-12-01T12:00:00.000Z"]):
            with self.subTest(pubs=pubs):
                ws = _WS(self); sha, _ = ws.add("same", pubs)
                for c in ("2026-11-25", "2026-12-05"):
                    pv = ws.preview("DOC", sha, _cut(c)); self.assertFalse(pv["documents"]["new"]["cutoff_basis"]["conflict"])
                    page = ws.page(ws.form("DOC", sha, c, pv["logical_request"])); ch = _new_side(page)
                    self.assertNotIn('data-pub-conflict="1"', page); self.assertNotIn('data-doc-pub-conflict="1"', page)
                    self.assertEqual(sorted(_g(ch, "data-pub-obs")), sorted(pubs))                  # texts as recorded
                    self.assertIn('data-pub-same-instant="1"', ch)
                    st, sp = ws.source(sha, c); self.assertNotIn('data-pub-conflict="1"', sp)
                ref = SV.reference(ws.d, URL, None, sha); self.assertIs(ref["publication_evidence"]["conflict"], False)
                p = RV.v_revisions(ws.d, "en", {"pid": [ws.pid]}, "tok"); p = p.decode() if isinstance(p, bytes) else p
                self.assertNotIn("recorded times differ", H.unescape(p))
        ws = _WS(self); sha, _ = ws.add("diff", ["2026-12-01T12:00:00Z", "2026-12-01T12:00:01Z"])      # one second apart: a conflict
        self.assertIn('data-pub-conflict="1"', ws.source(sha)[1]); self.assertIs(SV.reference(ws.d, URL, None, sha)["publication_evidence"]["conflict"], True)

    def test_a_ledger_that_breaks_its_digest_chain_is_never_shown_as_provenance(self):
        """IR40-03: a Source event whose actor/recorded_at were altered without its hash was shown as 'entered … by <actor> at <time>'."""
        ws = _WS(self); sha, b = ws.doc("chain"); led = DeltaStore(ws.root / "research/ledger")
        led.put("Source", {"source_id": "fictional-chain", "title": "chain", "issuer": "FICTIONAL", "url": URL, "rights": "FICTIONAL", "fictional": True, "published_at": "2026-11-21T09:00:00Z",
                           "observed_at": "2026-11-22T00:00:00Z", "available_as_of": "2026-11-22T00:00:00Z", "version": 1, "sha256": sha, "bytes": len(b)}, op_id="wd:chain:v1")
        built = SI.build(ws.root, ledger_file=SI.ledger_file_for(ws.d.root)); ip = SI.index_path(ws.d.root); idx = json.loads(ip.read_text()); idx["documents"][sha] = built["documents"][sha]; ip.write_text(json.dumps(idx, sort_keys=True))
        lf = SI.ledger_file_for(ws.d.root); lines = lf.read_text().split("\n"); ev = json.loads(lines[0]); ev["actor"] = "FORGED-ACTOR"; ev["recorded_at"] = "1999-01-01T00:00:00Z"
        lines[0] = json.dumps(ev); lf.write_text("\n".join(lines))
        self.assertEqual(SI.ledger_source_events(lf)["state"], "UNREADABLE")
        for lang in ("en", "fr"):
            _st, p = ws.source(sha, None, lang)
            self.assertNotIn("FORGED-ACTOR", p); self.assertNotIn("1999-01-01", p)
        self.assertIn("research ledger cannot be read", H.unescape(ws.source(sha)[1]))
        lf.write_text("[1]\n")                                                                     # a line that is not a record object
        self.assertEqual(SI.ledger_source_events(lf)["state"], "UNREADABLE")
