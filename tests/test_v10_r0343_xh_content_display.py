"""R03-43 xh (order §10): how a draft text is shown and what it can open. Expected outcomes were written first in
evidence_r0343_*/xh/EXPECTED/EXPECTED_PRODUCT_R03_43_XH.json. All data is FICTIONAL (practice workspace); nothing here accepts real content.

- the display contract: a draft written with light markup is shown formatted for reading (display only), its exact characters stay available,
  nothing from the draft is ever interpreted as markup, and a quotation keeps every character (R0342 wh limit "markdown shown literally");
- file references written as relative paths (e.g. `../CLAIM_AUDIT_R0323.json`) are resolved through the text's attached sources by hash,
  in the workspace and from a MOVED received package with the reader's own copies (WH-CONTENT-PROPAGATION broken references);
- wording that a recorded decision set aside on one text is flagged where it still appears in another text of the project;
- accept / reject / return for revision / leave unresolved / pending / stale on synthetic markup drafts."""
import hashlib
import html as _html
import json
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import content_review as CR, content_review_view as CRV, desk as K, owner_auth as OA, ppackage as PP, practice as PR, rproject as P, srcindex as SI
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore

U = lambda b: _html.unescape(b.decode())  # noqa: E731
pair = lambda en, fr: {"en": en, "fr": fr}  # noqa: E731

MD_EN = ("# ZZNR fictional brief\n\n- **Order and claims:** claims are in `../CLAIM_AUDIT_ZZ.json`; the facts card is `../cards/ZZNR.json`.\n"
         "- Cash: **1,234.5** at 2026-09-30.\n\n| Item | Amount |\n|---|---:|\n| Cash | 1,234.5 |\n| Due | 2,000 |\n\n"
         "The filing says “**not bold** and `not code`” and \"a **b** c\".")
MD_FR = ("# Note fictive ZZNR\n\n- **Ordre et affirmations :** les affirmations sont dans `../CLAIM_AUDIT_ZZ.json` ; la fiche est `../cards/ZZNR.json`.\n"
         "- Trésorerie : **1 234,5** au 2026-09-30.\n\n| Élément | Montant |\n|---|---:|\n| Trésorerie | 1 234,5 |\n| Dû | 2 000 |\n\n"
         "Le dépôt dit « **pas gras** et `pas du code` » et \"a **b** c\".")
AUDIT = b'{"claims": [{"id": "ZZ-C01", "value": "1,234.5", "note": "fictional claim audit"}]}\n'


def item(key="BRIEF-MD", en=MD_EN, fr=MD_FR, current=None, sources=None, **kw):
    b = {"key": key, "content_kind": "BRIEF", "entity": "ZZNR", "title": pair(f"Fictional text {key}", f"Texte fictif {key}"), "fictional": True,
         "texts": {"en": {"current": (current or {}).get("en"), "proposed": en}, "fr": {"current": (current or {}).get("fr"), "proposed": fr}},
         "sources": sources if sources is not None else [], "scope": pair("A fictional brief.", "Une note fictive."), "assumptions": [], "unresolved": []}
    b.update(kw); return b


def src(document, sha, what="claims"):
    return {"document": document, "sha256": sha, "document_date": "2026-11-25", "available_at": "2026-11-25", "locator": "", "supports": pair(what, what)}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name); self.o = PR.init(self.root / "ws"); self.d = K.Desk(self.o["desk"])
        self.pj = P.create(self.d, name="Content display (fictional)", question="Can the reader open what a text cites?")["id"]
        sdir = pathlib.Path(self.o["root"]) / PR.SRC; (sdir / "CLAIM_AUDIT_ZZ.json").write_bytes(AUDIT); self.audit_sha = hashlib.sha256(AUDIT).hexdigest()
        ip = SI.index_path(self.d.root); ip.write_text(json.dumps(SI.build(pathlib.Path(self.o["root"]), ledger_file=None), sort_keys=True))
        self.q3_sha = hashlib.sha256((sdir / "zznr_q3.htm").read_bytes()).hexdigest()

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, rec, decision, note="because"):
        p = CR.payload(self.d, rec["id"], rec["revision"], decision, note); op = OA.ACTIONS.preview(self.d.root, CR.OPERATION, p)["op_id"]
        return CR.record(self.d, p, OA.ACTIONS.confirm(self.d.root, op, CR.payload(self.d, rec["id"], rec["revision"], decision, note)))

    def page(self, rec, lang="en", **extra):
        return U(CRV.v_item(self.d, lang, {k: [v] for k, v in dict({"pid": self.pj, "item": rec["id"]}, **extra).items()}, "csrf"))


class Display(Base):
    def test_markup_is_formatted_for_reading_and_the_exact_text_stays_available(self):
        r = CR.save(self.d, item(), project=self.pj); stored = json.dumps(r["body"]["texts"], sort_keys=True)
        for lang in ("en", "fr"):
            h = self.page(r, lang); fmt = h.split('data-view="formatted"', 1)[1].split('<details data-view="exact">', 1)[0]
            self.assertIn("<strong>Order and claims:</strong>" if lang == "en" else "<strong>Ordre et affirmations :</strong>", fmt)
            self.assertIn("<th>Item</th>" if lang == "en" else "<th>Élément</th>", fmt); self.assertIn("<td>Cash</td>" if lang == "en" else "<td>Trésorerie</td>", fmt)
            self.assertNotIn("|---|", fmt); self.assertNotRegex(fmt.split("The filing says")[0].split("Le dépôt dit")[0], r"\*\*")
            self.assertIn('<details data-view="exact">', h); exact = h.split('<details data-view="exact">', 1)[1]
            self.assertIn("**Order and claims:**" if lang == "en" else "**Ordre et affirmations", exact)
        self.assertEqual(json.dumps(CR.get(self.d, r["id"])["body"]["texts"], sort_keys=True), stored)

    def test_a_quotation_keeps_every_character(self):
        h = self.page(CR.save(self.d, item(), project=self.pj)); fmt = h.split('data-view="formatted"', 1)[1].split('<details data-view="exact">', 1)[0]
        self.assertIn("“**not bold** and `not code`”", fmt); self.assertIn('"a **b** c"', fmt)
        h = self.page(CR.get(self.d, CR.items(self.d, self.pj)[0]["id"]), "fr"); fmt = h.split('data-view="formatted"', 1)[1].split('<details data-view="exact">', 1)[0]
        self.assertIn("« **pas gras** et `pas du code` »", fmt)

    def test_nothing_from_the_draft_is_interpreted_as_markup(self):
        bad = "# T\n- <script>alert(1)</script> [x](javascript:alert(2)) <img src=x onerror=alert(3)> **<b>b</b>** `<i>`\n| <a href=x>y</a> | z |"
        r = CR.save(self.d, item("BAD", en=bad, fr=bad.replace("T", "Tf")), project=self.pj)
        raw = CRV.v_item(self.d, "en", {"pid": [self.pj], "item": [r["id"]]}, "csrf").decode()
        for x in ("<script", "<img", "javascript:alert(2)\"", "<a href=x", "<b>b</b>", "<i>"):
            self.assertNotIn(x, raw)
        self.assertIn("&lt;script&gt;", raw)

    def test_a_text_without_markup_is_shown_exactly_as_before(self):
        r = CR.save(self.d, item("PLAIN", en="Cash was 1,234.5 at 2026-09-30.", fr="La trésorerie était de 1 234,5 au 2026-09-30."), project=self.pj); h = self.page(r)
        self.assertNotIn('data-view="formatted"', h); self.assertNotIn('data-view="exact"', h); self.assertIn("white-space:pre-wrap", h)
        self.assertNotIn("data-references", h); self.assertNotIn("data-repeats-decided-wording", h)


class References(Base):
    def test_a_relative_path_opens_the_attached_source_by_hash(self):
        r = CR.save(self.d, item(sources=[src("content_r0323/CLAIM_AUDIT_ZZ.json", self.audit_sha)]), project=self.pj)
        self.assertEqual([(x["ref"], x["state"]) for x in CR.resolve_references(r["body"])], [("../CLAIM_AUDIT_ZZ.json", "ATTACHED"), ("../cards/ZZNR.json", "NOT_ATTACHED")])
        for lang, opener in (("en", "open the cited material"), ("fr", "ouvrir le document cité")):
            h = self.page(r, lang); self.assertIn(f'data-open-cited="{self.audit_sha}"', h); self.assertIn(opener, h)
            self.assertEqual(h.count("data-open-cited="), 1)                                                     # the card is not attached: no link, a plain statement
            self.assertIn('data-ref-state="NOT_ATTACHED"', h)
            link = re.search(r'<a href="([^"]+)" data-open-cited', h).group(1); q = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
            c = U(CRV.v_item(self.d, lang, q, "csrf")); self.assertIn("fictional claim audit", c); self.assertIn(self.audit_sha, c)
            self.assertIn('data-cited-sha', c)

    def test_a_hash_the_text_does_not_cite_is_refused(self):
        r = CR.save(self.d, item(sources=[src("CLAIM_AUDIT_ZZ.json", self.audit_sha)]), project=self.pj)
        with self.assertRaises(DeltaRefusal) as e:
            CRV.v_item(self.d, "en", {"pid": [self.pj], "item": [r["id"]], "src": [self.q3_sha]}, "csrf")
        self.assertEqual(e.exception.code, "CONTENT_SOURCE_NOT_CITED")

    def test_two_versions_under_one_name_are_ambiguous_and_an_unhashed_source_is_not_opened(self):
        r = CR.save(self.d, item(sources=[src("a/CLAIM_AUDIT_ZZ.json", self.audit_sha), src("b/CLAIM_AUDIT_ZZ.json", self.q3_sha), src("cards/ZZNR.json", None)]), project=self.pj)
        self.assertEqual([x["state"] for x in CR.resolve_references(r["body"])], ["AMBIGUOUS", "ATTACHED_NOT_ARCHIVED"]); self.assertNotIn("data-open-cited", self.page(r))

    def test_urls_and_labels_are_not_file_references(self):
        self.assertEqual(CR.references("See https://www.sec.gov/Archives/x/cifr-20260930.htm, Form 10-Q, Exhibit 99.1, v1.2 and `cards/AEM.json`."), ["cards/AEM.json"])


class MovedPackage(Base):
    """A package exported here, put in ANOTHER desk at another path, with the reader's own copy of the cited file under another name and folder."""
    def setUp(self):
        super().setUp(); from v9.delta.web import DeltaServer
        r = CR.save(self.d, item(sources=[src("content_r0323/CLAIM_AUDIT_ZZ.json", self.audit_sha)]), project=self.pj); self.decide(r, "LEAVE_UNRESOLVED", "")
        self.o2 = PR.init(self.root / "elsewhere" / "reader"); self.d2 = K.Desk(self.o2["desk"]); inbox = self.d2.root / "packages" / "inbox"; inbox.mkdir(parents=True)
        (inbox / "moved.zip").write_bytes(PP.export3(self.d, P.get(self.d, self.pj))); mine = self.d2.root / "packages" / "evidence" / "mine" / "deeper"; mine.mkdir(parents=True)
        (mine / "renamed_copy.json").write_bytes(AUDIT); (self.d2.root / "packages" / "evidence" / "empty").mkdir()
        DeltaStore(self.root / "led", create=True); (self.root / "out").mkdir(); self.srv = DeltaServer(self.root / "led", self.root / "out", port=0, desk_dir=self.d2.root); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def req(self, path, **q):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}?{urllib.parse.urlencode(q)}", timeout=30) as r:
                return r.status, U(r.read())
        except urllib.error.HTTPError as e:
            return e.code, U(e.read())

    def test_the_reader_opens_the_cited_file_from_their_own_copy(self):
        for lang, opener in (("en", "open the cited material"), ("fr", "ouvrir le document cité")):
            s, h = self.req("/project/received", f="moved.zip", ev="mine", lang=lang); self.assertEqual(s, 200)
            self.assertIn('data-src-bytes="SUPPLIED"', h); self.assertIn('data-ref-state="NOT_ATTACHED"', h); self.assertIn(opener, h)
            link = _html.unescape(re.search(r'<a href="([^"]+)" data-open-cited', h).group(1)); s, c = self.req(link.split("?")[0], **{k: v[0] for k, v in urllib.parse.parse_qs(link.split("?", 1)[1]).items()})
            self.assertEqual(s, 200); self.assertIn("fictional claim audit", c); self.assertIn(self.audit_sha, c)

    def test_without_a_copy_nothing_opens_and_the_page_says_so(self):
        for ev in ("", "empty"):
            s, h = self.req("/project/received", f="moved.zip", ev=ev, lang="en"); self.assertEqual(s, 200); self.assertNotIn("data-open-cited", h)
            if ev:
                self.assertIn('data-src-bytes="NOT_SUPPLIED"', h)
        s, h = self.req("/project/received", f="moved.zip", ev="mine", src=self.q3_sha, lang="en"); self.assertEqual(s, 409); self.assertNotIn("Traceback", h)


class DecidedWording(Base):
    OLD = "Customer prepayments funded most of the fictional 2026 operating cash."
    NEW = "The issuer attributes the fictional rise primarily to customer advances; nothing shows they repeat."

    def test_wording_replaced_by_an_accepted_text_is_flagged_where_it_remains(self):
        b = CR.save(self.d, item("B4-ZZ", en=self.NEW, fr="L’émetteur l’attribue surtout aux avances fictives des clients ; rien ne montre qu’elles se répètent.",
                                 current=pair(self.OLD, "Les paiements anticipés ont financé l’essentiel des flux fictifs de 2026.")), project=self.pj)
        full = CR.save(self.d, item("FULL-ZZ", en="# Brief\n\n**EN:** " + self.OLD + " Next source: the 20-F.", fr="# Note\n\nLes paiements anticipés ont financé l’essentiel des flux fictifs de 2026. Prochaine source."), project=self.pj)
        self.assertNotIn("data-repeats-decided-wording", self.page(full)); self.decide(b, "ACCEPT", "")
        before = CR._journal(self.d).read_bytes(); reps = CR.repeats_decided_wording(self.d, full)
        self.assertEqual(sorted((x["key"], x["lang"], x["basis"]) for x in reps), [("B4-ZZ", "en", "REPLACED_BY_ACCEPTED_TEXT"), ("B4-ZZ", "fr", "REPLACED_BY_ACCEPTED_TEXT")])
        for lang, words in (("en", "Wording set aside by a decision on another text"), ("fr", "Formulation écartée par une décision sur un autre texte")):
            h = self.page(full, lang); self.assertIn('data-repeats-decided-wording="2"', h); self.assertIn(words, h); self.assertIn(self.OLD, h)
        self.assertEqual(CR.state(self.d, full)["state"], "PENDING"); self.assertEqual(CR._journal(self.d).read_bytes(), before)
        self.assertEqual(CR.repeats_decided_wording(self.d, b), [])                                                  # never against itself

    def test_a_rejected_sentence_is_flagged_until_the_rejection_no_longer_counts(self):
        bad = "A rejected fictional sentence that must not come back anywhere."
        c = CR.save(self.d, item("C-ZZ", en=bad, fr="Une phrase fictive rejetée qui ne doit revenir nulle part."), project=self.pj)
        other = CR.save(self.d, item("OTHER-ZZ", en="Intro. " + bad, fr="Intro. Une phrase fictive rejetée qui ne doit revenir nulle part."), project=self.pj)
        self.decide(c, "REJECT", "unsupported"); self.assertEqual({x["basis"] for x in CR.repeats_decided_wording(self.d, other)}, {"PROPOSED_TEXT_NOT_ACCEPTED"})
        CR.revise(self.d, c["id"], 1, {"en": "A corrected fictional sentence.", "fr": "Une phrase fictive corrigée."})
        self.assertEqual(CR.repeats_decided_wording(self.d, other), [])                                              # the decision no longer applies to the current revision


class DecisionsOnMarkupDrafts(Base):
    def test_accept_reject_return_pending_unresolved_and_stale(self):
        recs = {k: CR.save(self.d, item(f"WF-{k}", en=MD_EN + f" {k}.", fr=MD_FR + f" {k}."), project=self.pj) for k in ("A", "R", "C", "U", "P")}
        self.decide(recs["A"], "ACCEPT", ""); self.decide(recs["R"], "REJECT", "unsupported claim"); self.decide(recs["C"], "REQUEST_CORRECTION", "cite the card"); self.decide(recs["U"], "LEAVE_UNRESOLVED", "")
        self.assertEqual({k: CR.state(self.d, r)["state"] for k, r in recs.items()}, {"A": "ACCEPT", "R": "REJECT", "C": "REQUEST_CORRECTION", "U": "LEAVE_UNRESOLVED", "P": "PENDING"})
        n = len(CR.decisions(self.d)); p = CR.payload(self.d, recs["P"]["id"], 1, "ACCEPT", ""); op = OA.ACTIONS.preview(self.d.root, CR.OPERATION, p)["op_id"]
        CR.revise(self.d, recs["P"]["id"], 1, {"en": MD_EN + " P2.", "fr": MD_FR + " P2."})
        for fn in (lambda: CR.payload(self.d, recs["P"]["id"], 1, "ACCEPT", ""), lambda: OA.ACTIONS.confirm(self.d.root, op, CR.payload(self.d, recs["P"]["id"], 2, "ACCEPT", ""))):
            with self.assertRaises(DeltaRefusal) as e:
                fn()
            self.assertIn(e.exception.code, ("CONTENT_STALE", "OWNER_ACTION_STALE"))
        self.assertEqual(len(CR.decisions(self.d)), n); self.assertEqual(CR.get(self.d, recs["A"]["id"])["body"]["texts"]["en"]["proposed"], MD_EN + " A.")


if __name__ == "__main__":
    unittest.main()
