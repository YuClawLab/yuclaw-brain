"""R03-23 section 12: research-preparation status travels with the data. ONE fictional preparation fixture (a prep-init workspace
holding a fictional plan; no real issuer) is taken through every relevant consumer. The exported-document label check and the
recipient display check are separate tests.

Consumers: served pages (EN/FR), the plan brief, the funding workbook (visible protected cells + export record), the /3 project
package (manifest field + required semantic), the recipient verifier and its page, JSON downloads, old /1 and /2 package formats
(refused, not stripped), an older reader (refuses), a fictional practice workspace (unchanged: no banner, never relabelled)."""
import html, http.client, io, json, pathlib, tempfile, threading, unittest, urllib.parse, zipfile

from v9.delta import desk as K, fbrief as FB, fplan as F, ppackage as PP, prep as PRP, practice as PR, research as R, rproject as P, wbfund as WB
from v9.delta.contracts import DeltaRefusal

EN, FR = PRP.BANNER["en"], PRP.BANNER["fr"]


def plan_body(entity="Fixture Prep Co (fictional)"):
    return {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": True, "label": "R03-23 preparation fixture plan (fictional)", "money_unit": "USD", "currency": "USD", "share_unit": "shares",
            "share_class": "common", "entity": entity, "opening_shares": "1000", "horizon_end": "2027-02-28", "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True},
            "operating_uses": {"included": [], "omitted": []}, "opening": {"as_of": "2027-01-01", "pools": [{"key": "ops", "label": "ops", "amount": "40", "entity": entity, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "DUE", "date": "2027-01-03", "amount": "30", "use": "debt", "entity": entity, "label": "DUE", "origin": "ASSUMPTION"}],
            "receipts": [], "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PRP.init(pathlib.Path(self.tmp.name) / "prep é", label="R03-23 fictional preparation fixture"); self.o = o
        self.d = K.Desk(o["desk"]); self.pid = P.create(self.d, name="Prep fixture (fictional)", question="Does DUE get paid?")["id"]
        b = plan_body(); self.plan = F.save(self.d, b, F.preview(b)["token"], project=self.pid)

    def tearDown(self):
        self.tmp.cleanup()

    def serve(self, d, root):
        from v9.delta import web
        s = web.DeltaServer(str(pathlib.Path(root) / "research/ledger"), str(pathlib.Path(root) / "out"), port=0, desk_dir=str(d.root)); threading.Thread(target=s.serve_forever, daemon=True).start()
        return s

    def get(self, s, path, **q):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); c.request("GET", path + "?" + urllib.parse.urlencode(q), headers={"Host": "127.0.0.1"})
        r = c.getresponse(); return r.status, r.getheader("Content-Type"), r.read()


class ExportedDocumentLabels(Base):
    def test_marker_and_cli_constructor(self):
        st = PRP.status(self.d.root); self.assertEqual(st["state"], "RESEARCH_PREPARATION"); self.assertEqual(st["review"], "AI_DRAFTED_UNREVIEWED")
        m = json.loads((pathlib.Path(self.o["desk"]) / R.ISOLATION_MARKER).read_text()); self.assertIs(m["fictional"], False)
        with self.assertRaises(DeltaRefusal):
            PRP.init(pathlib.Path(self.o["root"]), label="x")                         # never over an existing folder

    def test_brief_states_the_status_and_keeps_per_input_labels(self):
        b = FB.compose(self.d, self.plan)
        self.assertEqual(b["research_preparation"]["state"], "RESEARCH_PREPARATION"); self.assertEqual(b["claims"][0]["id"], "preparation")
        self.assertIn(EN, b["claims"][0]["en"]); self.assertIn(FR, b["claims"][0]["fr"])
        self.assertEqual(F.plan_body(self.plan)["obligations"][0]["origin"], "ASSUMPTION")    # the banner relabels nothing
        b2 = dict(b); b2.pop("research_preparation"); b2["claims"] = b["claims"][1:]
        self.assertEqual(FB.brief_digest(b), FB.brief_digest(b2))                       # status is shown, not part of the content digest

    def test_funding_workbook_carries_a_visible_protected_banner(self):
        from openpyxl import load_workbook
        for lang, word in (("en", EN), ("fr", FR)):
            ex = WB.export(self.d, self.plan, project=self.pid, editable=["ops"], lang=lang); data = (WB._folder(self.d) / ex["body"]["file"]).read_bytes()
            wb = load_workbook(io.BytesIO(data)); self.assertEqual(wb["Result"]["A4"].value, word)
            self.assertIn(word, [c.value for c in wb["Inputs"]["A"]]); self.assertEqual(ex["body"]["research_preparation"]["state"], "RESEARCH_PREPARATION")
            self.assertEqual(WB.inspect(self.d, data, "noedit.xlsx", project=self.pid)["state"], "NO_EDIT")       # the banner is part of the trusted projection
            wb["Result"]["A4"] = "edited"; o = io.BytesIO(); wb.save(o)
            self.assertEqual(WB.inspect(self.d, o.getvalue(), "edited.xlsx", project=self.pid)["state"], "REFUSED")   # and it cannot be removed silently

    def test_package_declares_status_and_semantic(self):
        data = PP.export3(self.d, P.get(self.d, self.pid)); m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
        self.assertEqual(m["research_preparation"]["state"], "RESEARCH_PREPARATION"); self.assertIn(PP.PREPARATION_SEMANTICS, m["required_semantics"])
        self.assertEqual(m["research_preparation"]["provenance"]["source"], R.ISOLATION_MARKER)

    def test_old_package_formats_refuse_instead_of_stripping(self):
        rec = P.get(self.d, self.pid)
        for fn in (PP.export, PP.export2):
            with self.assertRaises(DeltaRefusal) as cm:
                fn(self.d, rec)
            self.assertEqual(cm.exception.code, "PREPARATION_EXPORT_UNSUPPORTED")

    def test_served_pages_and_downloads_show_the_banner(self):
        s = self.serve(self.d, self.o["root"])
        try:
            for lang, word in (("en", EN), ("fr", FR)):
                for path, q in (("/projects", {}), ("/project", {"pid": self.pid}), ("/project/funding", {"pid": self.pid, "plan": self.plan["id"]})):
                    st, ct, b = self.get(s, path, lang=lang, **q); t = html.unescape(b.decode())
                    self.assertEqual(st, 200, path); self.assertIn(word, t, path); self.assertEqual(t.count('data-preparation="RESEARCH_PREPARATION"'), 1, path)
                    self.assertNotIn("fictional data only", t); self.assertNotIn("données fictives uniquement", t)
            ex = WB.export(self.d, self.plan, project=self.pid, editable=["ops"], lang="en")
            st, ct, b = self.get(s, "/project/wbfund/file", pid=self.pid, ex=ex["body"]["export_id"]); self.assertEqual(st, 200)
            self.assertEqual(b, (WB._folder(self.d) / ex["body"]["file"]).read_bytes())    # binary downloads are never rewritten
            st, ct, b = self.get(s, "/project/funding.json", pid=self.pid, plan=self.plan["id"])
            self.assertEqual((st, ct.split(";")[0]), (200, "application/json")); self.assertEqual(json.loads(b)["research_preparation"]["state"], "RESEARCH_PREPARATION")
        finally:
            s.shutdown()


class RecipientDisplay(Base):
    def test_recipient_verifier_and_page_show_the_exporter_status(self):
        data = PP.export3(self.d, P.get(self.d, self.pid))
        v = PP.verify3(data); self.assertNotEqual(v["integrity"]["state"], "REFUSED"); self.assertEqual(v["research_preparation"]["state"], "RESEARCH_PREPARATION")
        self.assertEqual(v["plans"]["state"], "REPRODUCED")
        with tempfile.TemporaryDirectory() as t:                                        # a recipient: an ordinary fictional practice workspace
            o = PR.init(pathlib.Path(t) / "recipient"); d2 = K.Desk(o["desk"])
            from v9.delta import financing_view as FV
            inbox, _ev = FV.received_dirs(d2); inbox.mkdir(parents=True, exist_ok=True); (inbox / "prep.zip").write_bytes(data)
            s = self.serve(d2, o["root"])
            try:
                for lang, word in (("en", EN), ("fr", FR)):
                    st, ct, b = self.get(s, "/project/received", lang=lang, f="prep.zip"); t_ = html.unescape(b.decode())
                    self.assertEqual(st, 200); self.assertIn(word, t_); self.assertIn("R03-23 fictional preparation fixture", t_)
                st, ct, b = self.get(s, "/projects", lang="en"); self.assertNotIn(EN, html.unescape(b.decode()))   # the recipient's own workspace is not relabelled
            finally:
                s.shutdown()

    def test_stripped_or_inconsistent_status_is_refused(self):
        data = PP.export3(self.d, P.get(self.d, self.pid)); z = zipfile.ZipFile(io.BytesIO(data)); parts = {n: z.read(n) for n in z.namelist()}
        for mut in ("drop_field", "drop_semantic", "bad_state"):
            m = json.loads(parts["MANIFEST.json"])
            if mut == "drop_field":
                m.pop("research_preparation")
            elif mut == "drop_semantic":
                m["required_semantics"].remove(PP.PREPARATION_SEMANTICS)
            else:
                m["research_preparation"]["state"] = "ACCEPTED"
            bio = io.BytesIO()
            with zipfile.ZipFile(bio, "w") as o:
                for n, b in parts.items():
                    o.writestr(n, json.dumps(m).encode() if n == "MANIFEST.json" else b)
            self.assertEqual(PP.verify3(bio.getvalue())["integrity"]["state"], "REFUSED", mut)

    def test_older_reader_refuses_rather_than_dropping(self):
        data = PP.export3(self.d, P.get(self.d, self.pid))
        saved = PP.SEMANTICS_IMPLEMENTED
        try:
            PP.SEMANTICS_IMPLEMENTED = tuple(x for x in saved if x != PP.PREPARATION_SEMANTICS)        # the R03-22H reader's set
            v = PP.verify3(data); self.assertEqual(v["integrity"]["state"], "REFUSED"); self.assertEqual(v["integrity"]["code"], "PACKAGE_SCHEMA_UNSUPPORTED")
        finally:
            PP.SEMANTICS_IMPLEMENTED = saved


class PracticeUnchanged(unittest.TestCase):
    def test_fictional_practice_workspace_has_no_preparation_status(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); self.assertIsNone(PRP.status(d.root))
            pid = P.create(d, name="p", question="q")["id"]; b = plan_body("ZZ Fixture Co"); r = F.save(d, b, F.preview(b)["token"], project=pid)
            self.assertNotIn("research_preparation", FB.compose(d, r))
            m = json.loads(zipfile.ZipFile(io.BytesIO(PP.export3(d, P.get(d, pid)))).read("MANIFEST.json")); self.assertNotIn("research_preparation", m)


if __name__ == "__main__":
    unittest.main()


class AddDocument(unittest.TestCase):
    def test_add_document_indexes_and_registers_issuer_without_network(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); o = PRP.init(t / "prep", label="fixture"); doc = t / "doc.htm"
            doc.write_text("<html><p>FICTIONAL preparation document. Cash 10</p></html>")
            r = PRP.add_document(o["root"], doc, ticker="ZZPR", name="Prep Fixture Co (fictional)", url="https://fictional.invalid/d.htm", published="2026-11-01", retrieved="2026-11-02T00:00:00Z", title="fictional doc")
            from v9.delta import srcindex as SI
            idx = json.loads(SI.index_path(pathlib.Path(o["desk"])).read_text()); x = idx["documents"][r["sha256"]]
            self.assertEqual(x["publication"][0]["published_at"], "2026-11-01"); self.assertIs(x["publication"][0]["fictional"], False)
            self.assertEqual(K.Desk(o["desk"]).company("ZZPR")["name"], "Prep Fixture Co (fictional)")
            self.assertEqual(PRP.add_document(o["root"], doc, ticker="ZZPR", name="Prep Fixture Co (fictional)", url="u", published="2026-11-01", retrieved="2026-11-02", title="t")["sha256"], r["sha256"])
            lk = t / "link.htm"; lk.symlink_to(doc)
            with self.assertRaises(DeltaRefusal):
                PRP.add_document(o["root"], lk, ticker="ZZPR", name="n", url="u", published="2026-11-01", retrieved="2026-11-02", title="t")
            p = PR.init(t / "practice")
            with self.assertRaises(DeltaRefusal) as cm:
                PRP.add_document(p["root"], doc, ticker="ZZPR", name="n", url="u", published="2026-11-01", retrieved="2026-11-02", title="t")
            self.assertEqual(cm.exception.code, "NOT_A_PREPARATION_WORKSPACE")

    def test_added_document_is_served_as_an_archived_source(self):
        """D23-12: a document added to a research-preparation workspace must be readable as an archived source (and so citable)."""
        from v9.delta import source_view as SV
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); o = PRP.init(t / "prep", label="fixture"); doc = t / "doc.htm"
            doc.write_text("<html><table><tr><td>Cash</td><td>10</td></tr></table><p>FICTIONAL</p></html>")
            r = PRP.add_document(o["root"], doc, ticker="ZZPR", name="Prep Fixture Co (fictional)", url="https://fictional.invalid/d.htm", published="2026-11-01", retrieved="2026-11-02T00:00:00Z", title="t")
            d = K.Desk(o["desk"]); snaps = SV.snapshots(d, "https://fictional.invalid/d.htm")
            self.assertEqual([s["sha256"] for s in snaps], [r["sha256"]])
            self.assertEqual(SV.reference(d, "https://fictional.invalid/d.htm", "Cash", r["sha256"])["status"], "ARCHIVED")



class PackageWithContextBinding(unittest.TestCase):
    def test_preparation_project_with_a_context_binding_exports_as_3(self):
        """D23-13: a research-preparation project holding a context binding (a /2 'financing' record kind) must still export /3 with
        its status; the internal /2 -> /1 step must not hit the old-format refusal."""
        from v9.delta import ctxbind as CB, tables as TB
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); o = PRP.init(t / "prep", label="fixture"); d = K.Desk(o["desk"])
            raw = b"<html><table><tr><th>Item</th><th>Amount (USD millions)</th></tr><tr><td>Cash</td><td>10</td></tr></table><p>FICTIONAL</p></html>"
            tb = TB.extract(raw); tbl = tb["tables"][0] if isinstance(tb, dict) and "tables" in tb else tb[0]
            pid = P.create(d, name="prep with binding (fictional)", question="q")["id"]
            ti = tbl.get("index", 0) if isinstance(tbl, dict) else 0
            cb = CB.save(d, CB.draft(CB.propose(raw, ti, 1, 1)), project=pid)
            self.assertEqual(cb["kind"], "CONTEXT_BINDING")
            data = PP.export3(d, P.get(d, pid)); m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
            self.assertEqual(m["schema"], PP.SCHEMA3); self.assertEqual(m["research_preparation"]["state"], "RESEARCH_PREPARATION")
            self.assertNotEqual(PP.verify3(data)["integrity"]["state"], "REFUSED")
