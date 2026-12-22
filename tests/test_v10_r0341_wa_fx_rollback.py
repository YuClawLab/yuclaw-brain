"""R03-41 worker wa — FX quotation history, package declaration, rollback check. FICTIONAL data in temp dirs only. Worker check, not independent.

Existing records here are written the way the sealed pre-R03-38 builds' library call paycal.save wrote them (the body as given plus project and
derived_from; R03-37C's validate() never read fx.convention). No product route of any sealed build can write such an item (the calendar form
has no rate field: FX_UNAVAILABLE), see evidence wa/FX_DIFFERENCES_R03_41.json. Expected values: wa/expected/EXPECTED_FX_R03_41.json (Fraction).

Q1  a /1 or /2 calendar with an undeclared 'from_per_to' rate: current reading (divided) and the pre-R03-38 reading (multiplied) as HISTORY,
    marked not a valid answer, on the calendar page EN/FR; showing it writes nothing.
Q2  the explicit migration saves a new revision under payment-calendar/3 (also from /2, which before wrote nothing); the label says /3.
Q3  a package carrying such a calendar is /3 and declares yuclaw.payment-calendar/3; the /1 and /2 formats refuse it (PACKAGE_QUOTATION_CONTRACT).
Q4  rollback-check lists what each target build refuses, ignores or reads differently; writes nothing; typed EN/FR refusals; exit codes."""
import hashlib
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from v9.delta import contracts as C, desk as K, paycal as PC, ppackage as PP, practice as PR, project_view2 as PV2, research as R, rollback as RB, rproject as P
from v9.delta.contracts import DeltaRefusal

ROOT = pathlib.Path(__file__).resolve().parents[1]


def files(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(d).rglob("*")) if p.is_file()}


def cal(items, schema):
    return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL fx", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}


def rc(amt, rate, conv="from_per_to"):
    return {"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": "2027-01-10", "label": "receipt", "currency": "CAD", "fx": {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}}


def pay(amt):
    return {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": amt, "use": "debt", "date": "2027-01-20", "label": "payment"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0341wa_")); o = PR.init(self.tmp / "ws"); self.dd = pathlib.Path(o["desk"]); self.d = K.Desk(self.dd)
        self.st = R.ResearchStore(self.dd); self.pj = P.create(self.d, name="R03-41 wa (fictional)", question="q", cutoff="2026-12-31")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def existing(self, c, name):                                    # as the R03-37C library call wrote it
        r = self.st.save("SCHEDULE", dict(c, project=self.pj["id"], derived_from=None), name=name)
        self.pj = P.add_member(self.d, self.st.get(self.pj["id"]), {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": name}); return r


class Q1History(Base):
    def test_values_match_the_fraction_expectations(self):
        for c, cur, old in ((cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), ("FAILS", "-0.005"), ("HOLDS", "6.82")), (cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), ("FAILS", "-0.005"), ("HOLDS", "6.82")),
                            (cal([rc("10", "3"), pay("1")], PC.SCHEMA), ("HOLDS", "2.333333"), ("HOLDS", "29"))):
            h = PC.quotation_history(c)
            self.assertEqual((h["current"]["status"], h["current"]["slack"]), cur); self.assertEqual((h["before_r03_38"]["status"], h["before_r03_38"]["slack"]), old)
            self.assertIs(h["history_is_current_answer"], False); self.assertTrue(h["changed"]); self.assertEqual(h["items"], ["RC"])

    def test_not_shown_for_declared_or_multiplied_rates(self):
        self.assertIsNone(PC.quotation_history(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_QUOTED)))
        self.assertIsNone(PC.quotation_history(cal([rc("7", "1.6", "to_per_from"), pay("4.38")], PC.SCHEMA_EXACT)))
        self.assertIsNone(PC.quotation_history(cal([pay("1")], PC.SCHEMA)))

    def test_calendar_page_en_fr_and_nothing_written(self):
        for schema in (PC.SCHEMA, PC.SCHEMA_EXACT):
            r = self.existing(cal([rc("7", "1.6"), pay("4.38")], schema), f"existing {schema}"); before = files(self.dd)
            for lang, words in (("en", ("History: versions before R03-38 (rate multiplied) — not a valid answer", "The saved calendar has not been changed.")),
                                ("fr", ("Historique : versions antérieures à R03-38 (taux multiplié) — pas une réponse valable", "Le calendrier enregistré n’a pas été modifié."))):
                h = PV2.v_calendar(self.d, lang, {"pid": [self.pj["id"]], "sc": [r["id"]]}, "x"); h = h.decode() if isinstance(h, bytes) else h
                self.assertIn('data-quotation-history="CHANGED"', h); self.assertIn('data-quotation-current="FAILS:-0.005"', h)
                self.assertIn('data-quotation-history-value="HOLDS:6.82" data-valid-answer="false"', h)
                for w_ in words:
                    self.assertIn(w_, h)
                self.assertEqual(("value=\"exact\"" in h.split('<section data-quotation-history=')[1].split("</section>")[0]), schema == PC.SCHEMA_EXACT)
            self.assertEqual(files(self.dd), before)


class Q2Migration(Base):
    def _migrate(self, r):
        pj = self.st.get(self.pj["id"])
        return PV2._save_calendar(self.d, pj, {"pid": pj["id"], "sc": r["id"], "rev": str(r["revision"]), "latest": str(r["revision"]), "mode": "exact"}, "en")

    def test_v2_migrates_to_v3_with_the_same_items(self):
        r = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), "e2"); self._migrate(r)
        h = self.st.history(r["id"]); self.assertEqual(len(h), 2)                  # on 6f74d0c3 the /2 calendar was already "exact": nothing was written
        new = h[-1]["body"]; self.assertEqual(new["schema"], PC.SCHEMA_QUOTED); self.assertEqual(new["migration"]["to"], PC.SCHEMA_QUOTED); self.assertEqual(new["items"], r["body"]["items"])
        self.assertEqual(h[0]["body"]["schema"], PC.SCHEMA_EXACT); self.assertIsNone(PC.quotation_history({k: v for k, v in new.items() if k not in ("project", "derived_from")}))
        x = PC.run({k: v for k, v in new.items() if k not in ("project", "derived_from")}); self.assertEqual((x["status"], x["worst"]["slack"]), ("FAILS", "-0.005"))

    def test_v1_migration_label_names_v3(self):
        r = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "e1"); self._migrate(r)
        new = self.st.history(r["id"])[-1]["body"]                                   # on 6f74d0c3 the body said migration.to = /2 while saved as /3
        self.assertEqual((new["schema"], new["migration"]["from"], new["migration"]["to"]), (PC.SCHEMA_QUOTED, PC.SCHEMA, PC.SCHEMA_QUOTED))

    def test_repeat_writes_nothing(self):
        r = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), "e2"); self._migrate(r); n = len(self.st.history(r["id"]))
        last = self.st.history(r["id"])[-1]; pj = self.st.get(self.pj["id"])
        PV2._save_calendar(self.d, pj, {"pid": pj["id"], "sc": r["id"], "rev": str(last["revision"]), "latest": str(last["revision"]), "mode": "exact"}, "en")
        self.assertEqual(len(self.st.history(r["id"])), n)


class Q3Packages(Base):
    def man(self, data):
        return json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))

    def test_v1_calendar_package_is_v3_and_declared(self):
        self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "e1"); data = PP.export3(self.d, self.st.get(self.pj["id"])); m = self.man(data)
        self.assertEqual(m["schema"], PP.SCHEMA3); self.assertIn("yuclaw.payment-calendar/3", m["required_semantics"])   # on 6f74d0c3: a /1 package, nothing declared
        v = PP.verify3(data); self.assertEqual((v["integrity"]["state"], v["arithmetic"]["state"]), ("SELF_CONSISTENT", "REPRODUCED"))

    def test_v2_calendar_package_declares_both(self):
        self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), "e2"); m = self.man(PP.export3(self.d, self.st.get(self.pj["id"])))
        self.assertTrue({"yuclaw.payment-calendar/2", "yuclaw.payment-calendar/3"} <= set(m["required_semantics"]))

    def test_old_formats_refuse_en_fr_and_write_nothing(self):
        self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "e1"); before = files(self.dd)
        for fn in (PP.export, PP.export2):
            with self.assertRaises(DeltaRefusal) as c:
                fn(self.d, self.st.get(self.pj["id"]))
            self.assertEqual(c.exception.code, "PACKAGE_QUOTATION_CONTRACT")
            fr = K.refusal_parts(c.exception, "fr"); self.assertIsNone(fr["technical"]); self.assertIn("dossier de projet actuel (/3)", fr["text"]); self.assertIn(" ;", fr["text"])
        self.assertEqual(files(self.dd), before)

    def test_checkpoint_package_page_travels_as_declared_v3(self):
        from v9.delta import pcheck as CK
        self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "e1"); ck, _ = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="fictional")
        out = PV2.v_package(self.d, "en", {"pid": [self.pj["id"]], "ck": [ck["id"]], "download": ["1"]}, "x")   # on 6f74d0c3: the /1 format, nothing declared
        self.assertEqual(out[0], "bytes"); m = self.man(out[1]); self.assertEqual(m["schema"], PP.SCHEMA3); self.assertIn("yuclaw.payment-calendar/3", m["required_semantics"])
        h = PV2.v_package(self.d, "fr", {"pid": [self.pj["id"]], "ck": [ck["id"]]}, "x"); h = h.decode() if isinstance(h, bytes) else h; self.assertIn('lang="fr"', h)

    def test_unaffected_projects_keep_their_package(self):
        self.existing(cal([rc("7", "1.6", "to_per_from"), pay("4.38")], PC.SCHEMA), "multiplied")
        data = PP.export3(self.d, self.st.get(self.pj["id"])); self.assertEqual(self.man(data)["schema"], "yuclaw.project.package/1")
        self.assertEqual(PP.export(self.d, self.st.get(self.pj["id"])), data)


class Q4RollbackCheck(Base):
    def setUp(self):
        super().setUp()
        self.e1 = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA), "e1"); self.e2 = self.existing(cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), "e2")
        self.n3 = PC.save(self.d, cal([rc("7", "1.6"), pay("4.38")], PC.SCHEMA_EXACT), project=self.pj["id"], name="new /3")

    def rows(self, t):
        return {(x["id"], x["outcome"]) for x in RB.check(self.tmp / "ws", t)["records"] if x["kind"] == "SCHEDULE"}

    def test_expected_rows_per_target(self):
        e1, e2, n3 = self.e1["id"], self.e2["id"], self.n3["id"]
        self.assertEqual(self.rows("R03-21F"), {(e1, "DIFFERENT_RESULT"), (e2, "REFUSED"), (n3, "REFUSED")})
        for t in ("R03-35C", "R03-37C"):
            self.assertEqual(self.rows(t), {(e1, "DIFFERENT_RESULT"), (e2, "DIFFERENT_RESULT"), (n3, "REFUSED")})
        for t in ("R03-38C", "R03-39C"):
            self.assertEqual(self.rows(t), {(n3, "REFUSED")})
        self.assertEqual(self.rows("R03-40C"), set())
        d = next(x for x in RB.check(self.tmp / "ws", "R03-37C")["records"] if x["id"] == e1)["detail"]; self.assertEqual((d["current"], d["target"]), ("FAILS -0.005", "HOLDS 6.82"))

    def test_writes_nothing_and_never_removes(self):
        before = files(self.tmp / "ws")
        for t in RB.TARGETS:
            RB.check(self.tmp / "ws", t); RB.check(self.dd, t)
        self.assertEqual(files(self.tmp / "ws"), before)

    def test_typed_refusals_en_fr(self):
        for args, code in (((self.tmp, "R03-21F"), "ROLLBACK_WORKSPACE"), ((self.tmp / "ws", "R03-99X"), "ROLLBACK_TARGET")):
            with self.assertRaises(DeltaRefusal) as c:
                RB.check(*args)
            self.assertEqual(c.exception.code, code); fr = K.refusal_parts(c.exception, "fr"); self.assertIsNone(fr["technical"]); self.assertIn("rien n’a été vérifié", fr["text"])
        self.assertTrue(set(C.ACTIONS) >= {"ROLLBACK_TARGET", "ROLLBACK_WORKSPACE", "PACKAGE_QUOTATION_CONTRACT"}); self.assertTrue(set(C.REFUSALS_FR) >= {"ROLLBACK_TARGET", "ROLLBACK_WORKSPACE", "PACKAGE_QUOTATION_CONTRACT"})

    def test_cli_exit_codes_and_languages(self):
        def run(*a):
            return subprocess.run([sys.executable, "-B", "-m", "v9.delta", "rollback-check", *a], capture_output=True, text=True, cwd=ROOT)
        r = run("--workspace", str(self.tmp / "ws"), "--target", "R03-21F"); self.assertEqual(r.returncode, 4); self.assertIn("is unsafe", r.stdout); self.assertIn("Nothing was written.", r.stdout)
        r = run("--workspace", str(self.tmp / "ws"), "--target", "R03-21F", "--lang", "fr"); self.assertEqual(r.returncode, 4); self.assertIn("n’est pas sûr", r.stdout); self.assertIn("Rien n’a été écrit.", r.stdout)
        # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
        # the R03-40C reading of this workspace's calendars (no row before) is unchanged: the only row is that one.
        r = run("--workspace", str(self.tmp / "ws"), "--target", "R03-40C", "--json"); d_ = json.loads(r.stdout)
        self.assertEqual((r.returncode, d_["verdict"], sorted({x["why"] for x in d_["records"]})), (4, "UNSAFE", ["RESEARCH_FORMAT_NOT_READ"]))
        r = run("--workspace", str(self.tmp), "--target", "R03-21F", "--lang", "fr"); self.assertEqual(r.returncode, 1); e = json.loads(r.stderr); self.assertEqual(e["refusal"], "ROLLBACK_WORKSPACE"); self.assertIn("aucun fichier desk/DESK.json", e["text"])


if __name__ == "__main__":
    unittest.main()
