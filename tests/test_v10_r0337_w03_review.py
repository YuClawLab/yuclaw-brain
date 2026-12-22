"""R03-37 W03: per-item content review with explicit decisions. Expected outcomes were written first in
evidence_r0337_*/w03/EXPECTED_BEFORE_IMPLEMENTATION.json. All data is FICTIONAL; nothing here accepts real content."""
import copy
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

from v9.delta import content_review as CR, desk as K, owner_auth as OA, pcheck as CK, pfork as PF, ppackage as PP, practice as PR, research as R, rproject as P, textsafe as TS
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore

U = lambda b: _html.unescape(b.decode())  # noqa: E731
pair = lambda en, fr: {"en": en, "fr": fr}  # noqa: E731


def item(key="BRIEF-ONE", **kw):
    b = {"key": key, "content_kind": "BRIEF", "entity": "ZZNR", "title": pair(f"Fictional text {key}", f"Texte fictif {key}"), "fictional": True,
         "texts": {"en": {"current": "Cash was 1,234.5 at 2026-09-30.", "proposed": "Cash was 1,234.5 at 2026-09-30. It is not enough for the 2,000 due on 4 May 2027."},
                   "fr": {"current": "La trésorerie était de 1 234,5 au 2026-09-30.", "proposed": "La trésorerie était de 1 234,5 au 2026-09-30. Elle ne suffit pas pour les 2 000 dus le 4 mai 2027."}},
         "sources": [{"document": "Fictional quarterly report", "sha256": None, "document_date": "2026-09-30", "available_at": "2026-11-04", "locator": "table 1", "supports": pair("the cash amount", "le montant de trésorerie")}],
         "scope": pair("One sentence about cash.", "Une phrase sur la trésorerie."), "assumptions": [pair("No new financing.", "Aucun nouveau financement.")], "unresolved": [pair("The currency is not stated.", "La monnaie n’est pas indiquée.")]}
    b.update(kw); return b


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name); self.o = PR.init(self.root / "ws"); self.d = K.Desk(self.o["desk"])
        self.pj = P.create(self.d, name="Content review (fictional)", question="Which texts are ready?")["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, rec, decision, note="because"):
        p = CR.payload(self.d, rec["id"], rec["revision"], decision, note); op = OA.ACTIONS.preview(self.d.root, CR.OPERATION, p)["op_id"]
        return CR.record(self.d, p, OA.ACTIONS.confirm(self.d.root, op, CR.payload(self.d, rec["id"], rec["revision"], decision, note)))

    def code(self, fn, *a, **k):
        with self.assertRaises(DeltaRefusal) as e:
            fn(*a, **k)
        return e.exception.code


class Decisions(Base):
    def test_four_decisions_each_on_its_own_item_and_identical_repeats_write_nothing(self):
        for n, dec in enumerate(CR.DECISIONS):
            r = CR.save(self.d, item(f"T{n}X"), project=self.pj); self.assertEqual(CR.state(self.d, r)["state"], "PENDING")
            self.decide(r, dec); self.assertEqual(CR.state(self.d, r)["state"], dec); before = CR._journal(self.d).read_bytes()
            self.assertTrue(self.decide(r, dec)["repeated"]); self.assertEqual(CR._journal(self.d).read_bytes(), before)
        self.assertEqual(len(CR.decisions(self.d)), 4)

    def test_a_different_decision_is_added_and_the_earlier_one_stays(self):
        r = CR.save(self.d, item(), project=self.pj); a = self.decide(r, "LEAVE_UNRESOLVED"); b = self.decide(r, "ACCEPT", "")
        h = CR.decisions(self.d, r["id"]); self.assertEqual([x["digest"] for x in h], [a["digest"], b["digest"]]); self.assertEqual((b["replaces"], CR.state(self.d, r)["state"]), (a["digest"], "ACCEPT"))

    def test_an_edit_needs_a_new_review_even_when_the_text_returns_to_the_accepted_one(self):
        r = CR.save(self.d, item(), project=self.pj); self.decide(r, "ACCEPT", ""); old = CR._journal(self.d).read_bytes(); t = {k: v["proposed"] for k, v in r["body"]["texts"].items()}
        r2 = CR.revise(self.d, r["id"], 1, {"en": t["en"] + " Draft.", "fr": t["fr"] + " Brouillon."}); s = CR.state(self.d, r2)
        self.assertEqual((s["state"], s["why"], len(s["history"])), ("NEEDS_REVIEW", "DRAFT_CHANGED", 1))
        r3 = CR.revise(self.d, r["id"], 2, t); self.assertEqual((r3["revision"], CR.state(self.d, r3)["state"]), (3, "NEEDS_REVIEW")); self.assertEqual(CR._journal(self.d).read_bytes(), old)
        self.assertEqual(CR.get(self.d, r["id"], 1)["body"], r["body"]); self.assertEqual(CR.revise(self.d, r["id"], 3, t)["revision"], 3)                  # unchanged: no new version
        self.assertEqual(self.code(CR.revise, self.d, r["id"], 1, t), "CONTENT_STALE")

    def test_confirmation_is_required_and_a_role_is_not_one(self):
        r = CR.save(self.d, item(), project=self.pj); p = CR.payload(self.d, r["id"], 1, "ACCEPT", "")
        for fake in (None, "owner", {"role": "owner"}):
            self.assertEqual(self.code(CR.record, self.d, p, fake), "OWNER_CONFIRMATION_REQUIRED")
        op = OA.ACTIONS.preview(self.d.root, CR.OPERATION, p)["op_id"]; CR.revise(self.d, r["id"], 1, {"en": "Changed.", "fr": "Modifié."})
        self.assertEqual(self.code(CR.payload, self.d, r["id"], 1, "ACCEPT", ""), "CONTENT_STALE"); self.assertEqual(self.code(OA.ACTIONS.confirm, self.d.root, op, CR.payload(self.d, r["id"], 2, "ACCEPT", "")), "OWNER_ACTION_STALE")
        self.assertEqual(CR.decisions(self.d), [])

    def test_choice_and_note_rules(self):
        r = CR.save(self.d, item(), project=self.pj)
        for dec, want in (("", "CONTENT_DECISION"), ("YES", "CONTENT_DECISION"), ("REJECT", "CONTENT_NOTE"), ("REQUEST_CORRECTION", "CONTENT_NOTE")):
            self.assertEqual(self.code(CR.payload, self.d, r["id"], 1, dec, "  "), want)

    def test_record_never_names_an_owner_and_says_fictional(self):
        d = self.decide(CR.save(self.d, item(), project=self.pj), "ACCEPT", ""); self.assertEqual((d["actor"]["identity"], d["actor"]["fictional"]), ("NOT_CHECKED", True))
        self.assertNotIn("owner", json.dumps(CR.receipt(d)).lower()); (pathlib.Path(self.d.root) / R.ISOLATION_MARKER).unlink()
        self.assertEqual(self.decide(CR.save(self.d, item("OTHER"), project=self.pj), "ACCEPT", "")["actor"], {"who": "person using this computer", "identity": "NOT_CHECKED", "basis": "local confirmation; no sign-in exists", "method": "LOCAL_CONFIRMED_WEB", "fictional": False})

    def test_a_preparation_workspace_is_not_called_fictional_and_its_status_travels(self):
        from v9.delta import prep as PRP
        o = PRP.init(self.root / "prep", label="W03"); self.d = K.Desk(o["desk"]); self.pj = P.create(self.d, name="p", question="q")["id"]; r = CR.save(self.d, item(), project=self.pj)
        self.assertFalse(self.decide(r, "LEAVE_UNRESOLVED")["actor"]["fictional"]); self.assertEqual(CR.packet(self.d, self.pj)["research_preparation"]["state"], "RESEARCH_PREPARATION")

    def test_a_changed_source_needs_a_new_review(self):
        src = pathlib.Path(self.o["root"]) / PR.SRC / "zznr_q3.htm"; sha = hashlib.sha256(src.read_bytes()).hexdigest(); b = item(); b["sources"][0]["sha256"] = sha
        r = CR.save(self.d, b, project=self.pj); self.assertEqual(CR.source_states(self.d, r)[0]["state"], "VERIFIED"); self.decide(r, "ACCEPT", "")
        raw = src.read_bytes(); src.write_bytes(raw + b" "); s = CR.state(self.d, r); self.assertEqual((s["state"], s["why"]), ("NEEDS_REVIEW", "SOURCE_CHANGED"))
        src.write_bytes(raw); self.assertEqual(CR.state(self.d, r)["state"], "ACCEPT")

    def test_edited_history_is_refused(self):
        self.decide(CR.save(self.d, item(), project=self.pj), "REJECT"); p = CR._journal(self.d); p.write_text(p.read_text().replace('"REJECT"', '"ACCEPT"'))
        self.assertEqual(self.code(CR.decisions, self.d), "CONTENT_DECISIONS_CHANGED")


class Languages(Base):
    def test_numbers_dates_and_negation(self):
        tx = item()["texts"]; self.assertEqual(CR.language_check(tx)["state"], "SAME")
        for lg, old, new, want in (("fr", "2 000", "2 100", "DIFFERENT"), ("fr", "4 mai", "4 juin", "DIFFERENT"), ("en", "2026-09-30", "2026-06-30", "DIFFERENT"), ("fr", "Elle ne suffit pas", "Elle suffit", "CHECK"), ("en", "1,234.5", "1234.5", "SAME")):
            t2 = copy.deepcopy(tx); t2[lg]["proposed"] = t2[lg]["proposed"].replace(old, new); self.assertEqual(CR.language_check(t2)["state"], want, (old, new))

    def test_different_numbers_cannot_be_accepted_but_can_be_returned(self):
        b = item(); b["texts"]["fr"]["proposed"] = b["texts"]["fr"]["proposed"].replace("2 000", "3 000"); r = CR.save(self.d, b, project=self.pj)
        self.assertEqual(self.code(CR.payload, self.d, r["id"], 1, "ACCEPT", ""), "CONTENT_LANGUAGES_DIFFER"); self.decide(r, "REQUEST_CORRECTION", "use 2,000"); self.assertEqual(CR.state(self.d, r)["state"], "REQUEST_CORRECTION")


class Packages(Base):
    def test_receipts_survive_replay_and_decide_nothing_for_the_recipient(self):
        r = CR.save(self.d, item(), project=self.pj); self.decide(r, "LEAVE_UNRESOLVED", "currency missing"); r = CR.revise(self.d, r["id"], 1, {"en": item()["texts"]["en"]["proposed"] + " Draft.", "fr": item()["texts"]["fr"]["proposed"] + " Brouillon."}); self.decide(r, "ACCEPT", "")
        data = PP.export3(self.d, P.get(self.d, self.pj)); v = PP.verify3(data); self.assertEqual((v["integrity"]["state"], v["drafts16"]["state"]), ("SELF_CONSISTENT", "REPRODUCED"), v["integrity"])
        self.assertTrue(set(PP.CONTENT_SEMANTICS) <= set(v["required_semantics"])); rows = v["drafts16"]["rows"]
        self.assertEqual([(x["kind"], x.get("decision"), x.get("applies_to"), x.get("recipient_decision")) for x in rows], [("CONTENT_ITEM", None, None, "PENDING"), ("CONTENT_RECEIPT", "LEAVE_UNRESOLVED", "AN_EARLIER_TEXT", None), ("CONTENT_RECEIPT", "ACCEPT", "THE_CARRIED_TEXT", None)])
        old = PP.SEMANTICS_IMPLEMENTED
        try:
            PP.SEMANTICS_IMPLEMENTED = tuple(x for x in old if x not in PP.CONTENT_SEMANTICS); self.assertEqual(PP.verify3(data)["integrity"]["code"], "PACKAGE_SCHEMA_UNSUPPORTED")
        finally:
            PP.SEMANTICS_IMPLEMENTED = old

    def test_an_edited_receipt_does_not_reproduce(self):
        r = CR.save(self.d, item(), project=self.pj); self.decide(r, "REJECT", "no"); recs = PP._drafts16(self.d, self.pj); x = next(q for q in recs if q["body"]["schema"] == CR.RECEIPT); x["body"]["decision"] = "ACCEPT"
        self.assertEqual(CR.verify_package(recs, x)["state"], "NOT_REPRODUCED")

    def test_a_fork_starts_undecided(self):
        r = CR.save(self.d, item(), project=self.pj); self.decide(r, "ACCEPT", ""); n = len(CR.decisions(self.d)); ck, _ = CK.checkpoint_and_attach(self.d, P.get(self.d, self.pj), note="c")
        pv = PF.preview(self.d, ck, name="Fork (fictional)"); res = PF.fork(self.d, ck, name="Fork (fictional)", token=pv["token"]); its = CR.items(self.d, res["project"])
        self.assertEqual([CR.state(self.d, x)["state"] for x in its], ["PENDING"]); self.assertEqual(len(CR.decisions(self.d)), n); self.assertEqual(PF.verify(self.d, res)["state"], "PASS")


class Routes(Base):
    def setUp(self):
        super().setUp(); from v9.delta.web import DeltaServer
        DeltaStore(self.root / "led", create=True); (self.root / "out").mkdir(); self.srv = DeltaServer(self.root / "led", self.root / "out", port=0, desk_dir=self.d.root); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); super().tearDown()

    def req(self, path, data=None, **q):
        u = f"http://127.0.0.1:{self.port}{path}?{urllib.parse.urlencode(q)}"
        try:
            with urllib.request.urlopen(urllib.request.Request(u, data=urllib.parse.urlencode(dict(data, csrf=self.srv.csrf)).encode() if data is not None else None), timeout=30) as r:
                return r.status, U(r.read())
        except urllib.error.HTTPError as e:
            return e.code, U(e.read())

    def tree(self):
        return {str(p): p.read_bytes() for p in pathlib.Path(self.d.root).rglob("*") if p.is_file() and "lock" not in p.name}

    def test_read_export_preview_and_confirm_in_both_languages(self):
        for lang, decision, shown, done in (("en", "ACCEPT", "Accepted", "Recorded."), ("fr", "REJECT", "Rejeté", "Enregistré.")):
            r = CR.save(self.d, item("R" + lang.upper()), project=self.pj); q = {"pid": self.pj, "item": r["id"], "lang": lang}; before = self.tree()
            s, h = self.req("/project/content", **q); self.assertEqual(s, 200); self.assertEqual(h.count('type="radio"'), 4); self.assertNotIn("checked>", h); self.assertNotRegex(h, r"<input[^>]*type=.radio.[^>]* checked")
            self.assertIn(f"item={r['id']}", re.search(r'<a href="([^"]+)" lang="(?:en|fr)"', h).group(1)); self.assertEqual(self.req("/project/content", pid=self.pj, lang=lang)[0], 200)
            s, j = self.req("/project/content.json", pid=self.pj, lang=lang); self.assertTrue(json.loads(j)["exported_decides_nothing"])
            s, h = self.req("/project/content/decide", {"item": r["id"], "rev": 1, "decision": "", "note": ""}, lang=lang); self.assertEqual(s, 409)
            s, h = self.req("/project/content/decide", {"item": r["id"], "rev": 1, "decision": decision, "note": "n", "role": "owner", "actor": "owner"}, lang=lang); self.assertEqual(s, 200); self.assertIn(shown, h); self.assertEqual(self.tree(), before)
            op = re.search(r'name="op" value="([^"]+)"', h).group(1); s, h = self.req("/project/content/confirm", {"op": op}, lang=lang); self.assertEqual(s, 200); self.assertIn(done, h); self.assertIn(f'data-review-state="{decision}"', h)
            n = len(CR.decisions(self.d)); s, h = self.req("/project/content/confirm", {"op": op}, lang=lang); self.assertEqual((s, len(CR.decisions(self.d))), (200, n)); self.assertNotIn('"owner"', json.dumps(CR.decisions(self.d, r["id"])))
            self.assertEqual(self.req("/project/content/confirm", {"op": "act-none"}, lang=lang)[0], 409)

    def test_received_package_page_shows_history_and_no_decision_here(self):
        from v9.delta import financing_view as FNV
        r = CR.save(self.d, item(), project=self.pj); self.decide(r, "ACCEPT", ""); inbox = FNV.received_dirs(self.d)[0]; inbox.mkdir(parents=True, exist_ok=True); (inbox / "content.zip").write_bytes(PP.export3(self.d, P.get(self.d, self.pj)))
        for lang, words in (("en", ("They decide nothing here", "Waiting for review", "Accepted on this text")), ("fr", ("Elles ne décident rien ici", "En attente de revue", "Accepté sur ce texte"))):
            s, h = self.req("/project/received", f="content.zip", lang=lang); self.assertEqual(s, 200)
            for x in words:
                self.assertIn(x, h)

    def test_hidden_characters_are_shown_and_the_stored_text_is_literal(self):
        b = item("HIDE"); b["texts"]["en"]["proposed"] += " ‮evil‬ <script>x</script>"; r = CR.save(self.d, b, project=self.pj); raw = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/project/content?item={r['id']}&lang=en").read().decode()
        self.assertNotIn("<script>x", raw); self.assertIn("U+202E", raw.split("<textarea", 1)[0]); self.assertIn("‮", CR.get(self.d, r["id"])["body"]["texts"]["en"]["proposed"]); self.assertTrue(TS.reveal("‮"))


if __name__ == "__main__":
    unittest.main()
