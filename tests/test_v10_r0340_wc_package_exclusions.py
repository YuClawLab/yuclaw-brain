"""R03-40 worker wc — order item 5 (calendar/package obstruction). FICTIONAL calendars in temp workspaces only. Worker check, not independent.

Before (3d5ea69a): a project with one calendar refused for precision (CALC_PRECISION, e.g. 10 CAD at 3 CAD per USD = 10/3) could not be
packaged at all: the page answered 400 CALC_PRECISION without naming the calendar or saying what to do (R0339-LIM-04), and a member record
that could not be read was skipped without a word at export (the recipient then found it missing). There was no partial package.
After: the export is refused BY NAME (PACKAGE_BLOCKED, 409, EN/FR) with the two next actions; a PARTIAL package exists only by explicit
selection of each blocking record, lists every exclusion with its reason in the manifest, declares yuclaw.project-package-exclusions/1 (older
readers refuse it) and the recipient sees the same exclusions. A complete package is byte-identical to before. Nothing is rounded."""
import hashlib
import io
import json
import pathlib
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v9.delta import desk as K, paycal as PC, ppackage as PP, practice as PR, research as R, rproject as P  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def cal(items):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL wc", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}


def rc(amt, ccy=None, rate=None):
    i = {"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": "2027-01-10", "label": "receipt"}
    if ccy:
        i["currency"] = ccy; i["fx"] = {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": "from_per_to"}
    return i


def pay(amt):
    return {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": amt, "use": "debt", "date": "2027-01-20", "label": "payment"}


CALS = {"C_TERM": cal([rc("7", "CAD", "1.6"), pay("4.38")]), "C_ORD": cal([rc("100"), pay("100.01")]), "C_NONTERM": cal([rc("10", "CAD", "3"), pay("1")]), "C_SEVENTH": cal([rc("1", "CAD", "7"), pay("0.1")])}


def tree(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(root).rglob("*")) if p.is_file() and not p.name.startswith(".")}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0340wc5_")); o = PR.init(self.tmp / "a"); self.deskdir = pathlib.Path(o["desk"]); self.d = K.Desk(self.deskdir); self.ids = {}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def project(self, keys):
        self.n = getattr(self, "n", 0) + 1; r = P.create(self.d, name=f"wc {self.n} (fictional)", question="q", cutoff="")     # distinct names: an identical save is one record
        for k in keys:
            if k not in self.ids:
                sc = PC.save(self.d, CALS[k], project=r["id"], name=k); self.ids[k] = f'{sc["id"]}@{sc["revision"]}'
            i, rev = self.ids[k].split("@"); r = P.add_member(self.d, r, {"kind": "SCHEDULE", "id": i, "rev": int(rev), "label": k})
        return r

    def code(self, fn):
        try:
            fn()
        except DeltaRefusal as e:
            return e.code, str(e)
        return None, None

    def serve(self, ws, desk):
        from v9.delta.web import DeltaServer
        srv = DeltaServer(ws / "research/ledger", ws / "out", port=0, desk_dir=desk); threading.Thread(target=srv.serve_forever, daemon=True).start(); self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        return srv

    def get(self, srv, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{path}", timeout=120) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()


class Exclusions(Base):
    def test_terminating_fractions_and_ordinary_calendars_package_complete_and_unchanged(self):
        self.assertEqual(PC.run(CALS["C_TERM"])["worst"]["first_failure"]["shortfall"], "0.005")          # 7 / 1.6 = 35/8 = 4.375; 4.38 - 4.375
        self.assertEqual(PC.run(CALS["C_ORD"])["worst"]["first_failure"]["shortfall"], "0.01")
        r = self.project(["C_TERM", "C_ORD"]); data = PP.export3(self.d, r); m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
        self.assertNotIn("exclusions", m); self.assertNotIn("completeness", m); self.assertNotIn(PP.EXCLUSIONS_SEMANTICS, m["required_semantics"])
        self.assertEqual(PP.blockers(self.d, r), [])
        v = PP.verify3(data); self.assertEqual((v["integrity"]["state"], v["arithmetic"]["state"]), ("SELF_CONSISTENT", "REPRODUCED")); self.assertNotIn("completeness", v)
        self.assertEqual(data, PP.export3(self.d, r))                                                        # the same request: the same bytes

    def test_a_refused_calendar_blocks_by_name_and_nothing_is_written(self):
        self.assertEqual(self.code(lambda: PC.run(CALS["C_NONTERM"]))[0], "CALC_PRECISION")
        r = self.project(["C_TERM", "C_NONTERM", "C_ORD"]); before = tree(self.deskdir)
        c, msg = self.code(lambda: PP.export3(self.d, r))
        self.assertEqual(c, "PACKAGE_BLOCKED"); self.assertIn(f'{self.ids["C_NONTERM"]} REFUSED CALC_PRECISION', msg); self.assertNotIn(self.ids["C_TERM"], msg)
        self.assertEqual(tree(self.deskdir), before)
        bl = PP.blockers(self.d, r); self.assertEqual([(f'{b["id"]}@{b["revision"]}', b["state"], b["code"]) for b in bl], [(self.ids["C_NONTERM"], "REFUSED", "CALC_PRECISION")])

    def test_partial_package_only_by_explicit_selection_listed_and_declared(self):
        r = self.project(["C_TERM", "C_NONTERM", "C_ORD"]); nt = self.ids["C_NONTERM"]
        data = PP.export3(self.d, r, exclude=[nt]); z = zipfile.ZipFile(io.BytesIO(data)); m = json.loads(z.read("MANIFEST.json"))
        self.assertEqual(m["completeness"], "PARTIAL"); self.assertIn(PP.EXCLUSIONS_SEMANTICS, m["required_semantics"])
        self.assertEqual([(f'{x["id"]}@{x["revision"]}', x["state"], x["code"], x["selected_by"]) for x in m["exclusions"]], [(nt, "REFUSED", "CALC_PRECISION", "SENDER_EXPLICIT_SELECTION")])
        recs = sorted(f'{x["id"]}@{x["revision"]}' for x in json.loads(z.read("records.json"))["records"]); self.assertEqual(recs, sorted([self.ids["C_TERM"], self.ids["C_ORD"]]))
        blob = b"".join(z.read(n) for n in z.namelist()); self.assertNotIn(b"3.333", blob)                    # nothing rounded, nothing of the excluded record
        v = PP.verify3(data); self.assertEqual((v["integrity"]["state"], v["arithmetic"]["state"]), ("SELF_CONSISTENT", "REPRODUCED"))
        self.assertEqual(v["completeness"]["state"], "PARTIAL"); self.assertEqual(v["completeness"]["arithmetic_scope"], "CARRIED_RECORDS_ONLY")
        self.assertEqual(data, PP.export3(self.d, r, exclude=[nt, nt])); self.assertEqual(data, PP.export3(self.d, r, exclude=[nt]))     # duplicate attempts: one package

    def test_exclusions_must_be_needed_and_complete(self):
        r = self.project(["C_TERM", "C_NONTERM", "C_ORD"])
        self.assertEqual(self.code(lambda: PP.export3(self.d, r, exclude=[self.ids["C_NONTERM"], self.ids["C_ORD"]]))[0], "PACKAGE_EXCLUSION_NOT_NEEDED")
        self.assertEqual(self.code(lambda: PP.export3(self.d, r, exclude=["../etc"]))[0], "PACKAGE_EXCLUSION_INPUT")
        r3 = self.project(["C_NONTERM", "C_SEVENTH"]); c, msg = self.code(lambda: PP.export3(self.d, r3, exclude=[self.ids["C_NONTERM"]]))
        self.assertEqual(c, "PACKAGE_BLOCKED"); self.assertIn(self.ids["C_SEVENTH"], msg); self.assertNotIn(self.ids["C_NONTERM"] + " ", msg)
        ok = self.project(["C_TERM"]); self.assertEqual(self.code(lambda: PP.export3(self.d, ok, exclude=[self.ids["C_TERM"]]))[0], "PACKAGE_EXCLUSION_NOT_NEEDED")

    def test_absent_member_is_named_not_skipped(self):
        r = self.project(["C_TERM"]); r = P.add_member(self.d, r, {"kind": "SCHEDULE", "id": "SD-99", "rev": 1, "label": "gone"})
        c, msg = self.code(lambda: PP.export3(self.d, r)); self.assertEqual(c, "PACKAGE_BLOCKED"); self.assertIn("SD-99@1 ABSENT", msg)
        data = PP.export3(self.d, r, exclude=["SD-99@1"]); m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json")); self.assertEqual(m["exclusions"][0]["state"], "ABSENT")

    def test_recipient_rejects_inconsistent_exclusion_declarations(self):
        r = self.project(["C_TERM", "C_NONTERM"]); data = PP.export3(self.d, r, exclude=[self.ids["C_NONTERM"]])
        def edit(fn):
            zin = zipfile.ZipFile(io.BytesIO(data)); files = {n: zin.read(n) for n in zin.namelist()}; m = json.loads(files["MANIFEST.json"]); fn(m); files["MANIFEST.json"] = json.dumps(m).encode()
            bio = io.BytesIO()
            with zipfile.ZipFile(bio, "w") as z:
                for n in sorted(files):
                    z.writestr(n, files[n])
            return PP.verify3(bio.getvalue())
        v = edit(lambda m: m["required_semantics"].remove(PP.EXCLUSIONS_SEMANTICS)); self.assertEqual((v["integrity"]["state"], v["integrity"]["code"]), ("REFUSED", "PACKAGE_SCHEMA_UNSUPPORTED"))
        v = edit(lambda m: m.update(exclusions=[])); self.assertEqual(v["integrity"]["state"], "REFUSED")
        v = edit(lambda m: m["exclusions"][0].update(id=self.ids["C_TERM"].split("@")[0])); self.assertEqual(v["integrity"]["state"], "REFUSED")     # an excluded record that is also carried
        v = edit(lambda m: (m.pop("exclusions"), m.pop("completeness"))); self.assertEqual(v["integrity"]["state"], "REFUSED")                      # semantic declared, list removed
        v = edit(lambda m: (m.pop("exclusions"), m.pop("completeness"), m["required_semantics"].remove(PP.EXCLUSIONS_SEMANTICS)))                 # everything removed: the member is MISSING
        self.assertEqual(v["arithmetic"]["state"], "NOT_REPRODUCED"); self.assertNotIn("completeness", v)

    def test_pages_sender_blocked_partial_and_fresh_recipient_en_fr(self):
        r = self.project(["C_TERM", "C_NONTERM", "C_ORD"]); nt = self.ids["C_NONTERM"]; srv = self.serve(self.tmp / "a", self.deskdir); before = tree(self.deskdir)
        for lang, words in (("en", "cannot be packaged complete"), ("fr", "ne peut pas être mis en dossier complet")):
            s, h = self.get(srv, f'/project/package?pid={r["id"]}&lang={lang}'); h = h.decode()
            self.assertEqual(s, 409); self.assertIn('data-refusal="PACKAGE_BLOCKED"', h); self.assertIn(words, h); self.assertIn(f'value="{nt}"', h); self.assertIn('data-saved="NOTHING"', h)
            self.assertIn(f'<html lang="{lang}"', h); self.assertNotIn(str(self.tmp), h); self.assertNotIn("3.333", h); self.assertNotIn("3,333", h); self.assertNotIn("Traceback", h)
            s, h = self.get(srv, f'/project/package?pid={r["id"]}&exclude={nt}&lang={lang}'); h = h.decode()
            self.assertEqual(s, 200); self.assertIn('data-package-completeness="PARTIAL"', h); self.assertIn(nt.split("@")[0], h)
            s, z = self.get(srv, f'/project/package?pid={r["id"]}&exclude={nt}&download=1&lang={lang}'); self.assertEqual(s, 200); self.assertEqual(z, PP.export3(self.d, r, exclude=[nt]))
        self.assertEqual(tree(self.deskdir), before)
        o2 = PR.init(self.tmp / "fresh"); inbox = pathlib.Path(o2["desk"]) / "packages/inbox"; inbox.mkdir(parents=True, exist_ok=True); (inbox / "p.zip").write_bytes(z)
        srv2 = self.serve(self.tmp / "fresh", pathlib.Path(o2["desk"]))
        for lang, words in (("en", "This package is PARTIAL"), ("fr", "Ce dossier est PARTIEL")):
            s, h = self.get(srv2, f"/project/received?f=p.zip&lang={lang}"); h = h.decode()
            self.assertEqual(s, 200); self.assertIn('data-package-completeness="PARTIAL"', h); self.assertIn(words, h); self.assertIn(nt, h); self.assertIn('data-exclusion-state="REFUSED"', h)
            self.assertNotIn("3.333", h); self.assertNotIn("3,333", h)


if __name__ == "__main__":
    unittest.main()
