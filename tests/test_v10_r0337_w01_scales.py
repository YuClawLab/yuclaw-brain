"""R03-37 W01: scenarios whose money and share scales differ are calculated under an explicit contract (scenario/3). The expected values were
written before the implementation with plain fractions (fixtures/r0337/w01_expected.json, sha256 41a7a673...). All data is FICTIONAL."""
import html as _html
import io
import json
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_v10_r0333_full_exact import FULL, ev_of, mkspec  # noqa: E402
from test_v10_r0336_units import CONV, UNKNOWN, case, inputs, old_build  # noqa: E402
from test_v9_delta_desk import BRIEF  # noqa: E402
from v9.delta import desk as K, finbook as FB, package as PK, scenario_package as SP, thesis as T, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402
from v9.delta.store import DeltaStore  # noqa: E402

EXP = json.loads((HERE / "fixtures/r0337/w01_expected.json").read_text())
U = lambda b: _html.unescape(b.decode())  # noqa: E731


def events(row):
    i = row["events"]["inputs"]; b = row["base"]["inputs"]
    ob = {"key": "N", "kind": "convertible", "label": {"en": "notes", "fr": "billets"}, "principal": i["principal"], "conversion_rate_per_1000": "10", "capped_call_cap": "150", "maturity": "2027-12-01", "basis": "fictional", "evidence": []}
    c = case(row["unit"], 1, 1, [ob]); c["shares"]["baseline"]["value"] = b["shares"]
    a = {"opening_usable_cash": "0", "operating_cash": {"2027": b["operating_cash"]}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}, "target_per_share": "0.5", "issues": {"N": {"convert_fraction": "1"}},
         "share_issuance": {"2027": i["issuance"]}, "distributions": {"2027": i["distribution"]}, "share_price": "120"}
    return c, a


def base(row):
    c = case(row["unit"]); c["shares"]["baseline"]["value"] = row["base"]["inputs"]["shares"]
    return c, dict(inputs(1), operating_cash={"2027": row["base"]["inputs"]["operating_cash"]})


class Engine(unittest.TestCase):
    def test_sixteen_combinations_base_and_every_dependent_figure(self):
        for row in EXP["rows"]:
            c, a = base(row); r = w.contract_run(c, a, True); y = r["waterfall"]["2027"]; e = row["base"]
            self.assertEqual((y["per_share"], y["hurdle_operating_cash"], y["hurdle_gap"]), (e["per_share"], e["hurdle_operating_cash"], e["hurdle_gap"]), row["unit"])
            self.assertEqual((w.exact_schema(c), "dimensions" in r), (f'yuclaw.delta.{row["contract"]}', row["contract"] == "scenario/3"))
            c, a = events(row); r = w.contract_run(c, a, True); y = r["waterfall"]["2027"]; sh = r["shares"]; e = row["events"]; st = r["settlement"][0]
            got = {"per_share": y["per_share"], "hurdle_operating_cash": y["hurdle_operating_cash"], "conversion_shares": sh["conversion_shares"], "capped_call_offset": sh["capped_call_offset"], "after_all_events": sh["after_all_events"],
                   "increase_over_old_count": sh["increase_over_old_count"], "ownership_given_up": sh["ownership_given_up_by_existing_holders"], "settlement_cash_value": st["cash"]["cash"], "settlement_combination_shares": st["combination"]["shares"]}
            self.assertEqual(got, {k: v for k, v in e.items() if k != "inputs"}, row["unit"])

    def test_workbook_formulas_give_the_recorded_values(self):
        import os
        import shutil
        import subprocess
        from openpyxl import load_workbook
        row = next(r for r in EXP["rows"] if r["unit"] == "USD thousands; million shares"); c, a = events(row)
        res = w.contract_run(c, a, True)
        with w.exact_full():
            data = FB.financing_workbook(c, res, lang="en")
        wb = load_workbook(io.BytesIO(data)); self.assertIn("money_scale", wb.defined_names)
        if not shutil.which("soffice"):
            self.skipTest("no spreadsheet program to recalculate the formulas")
        with tempfile.TemporaryDirectory() as t:
            p = pathlib.Path(t) / "a.xlsx"; p.write_bytes(data)
            subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{t}/lo", "--convert-to", "xlsx", "--outdir", t + "/o", str(p)], capture_output=True, timeout=180, env=dict(os.environ))
            calc = load_workbook(t + "/o/a.xlsx", data_only=True); n = 0
            for name in ("Obligations", "Shares", "Cash bridge"):
                for r in calc[name].iter_rows(min_row=2):
                    f, v = r[1].value, r[2].value
                    if isinstance(f, (int, float)) and v not in (None, "", "UNAVAILABLE"):
                        x = float(w.q(str(v))); n += 1; self.assertAlmostEqual(f, x, delta=1e-9 * max(1, abs(x)), msg=f"{name} {r[0].value}")
            self.assertGreater(n, 15)

    def test_boundaries(self):
        c = case("USD thousands; million shares", 1, 10 ** 6, [{"key": "D", "kind": "scheduled", "label": {"en": "d"}, "opening_principal": "1000", "schedule": {"2027": "60.00001"}}]); a = dict(inputs(1), opening_usable_cash="10", operating_cash={"2027": "50"})
        self.assertEqual(w.contract_run(c, a, True)["waterfall"]["2027"]["closing_usable_cash"], "-0.00001")
        z = case("USD thousands; million shares"); z["shares"]["baseline"]["value"] = "0"; y = w.contract_run(z, inputs(1000), True)["waterfall"]["2027"]; self.assertEqual((y["per_share"], y["closing_usable_cash"]), (None, "1000"))
        for bad in ("abc", "-3", None):
            z["shares"]["baseline"]["value"] = bad
            with self.assertRaises(DeltaRefusal) as e:
                w.contract_run(z, inputs(1000), True)
            self.assertEqual(e.exception.code, "CASE")
        for u in UNKNOWN:
            with self.assertRaises(DeltaRefusal) as e:
                w.contract_run(case(u), inputs(), True)
            self.assertEqual(e.exception.code, "SCENARIO_UNITS")


class Saved(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.store = w.ScenarioStore(pathlib.Path(self.t.name) / "s"); self.bad = case("USD thousands; million shares", 1000, 10 ** 6)
        self.addCleanup(self.t.cleanup)

    def files(self):
        return {p.name: p.read_bytes() for p in self.store.root.iterdir()}

    def test_new_record_states_its_contract_and_lives_where_older_builds_do_not_look(self):
        r = self.store.save(self.bad, "typed", inputs(1000)); self.assertEqual((r["schema"], r["dimensions"]), (w.SCENARIO_SCHEMA_TYPED, {"currency": "USD", "money_scale": 1000, "share_scale": 10 ** 6, "conversion": w.SCALE_CONVERSION}))
        self.assertFalse((self.store.root / "scenarios_exact.jsonl").exists()); self.assertEqual(self.store.reopen(self.bad, r["scenario_id"])["status"], "REPRODUCED")
        before = self.files(); self.assertEqual(self.store.save(self.bad, "typed", inputs(1000), scenario_id=r["scenario_id"])["version"], 1); self.assertEqual(self.files(), before)

    def test_wrong_record_of_an_earlier_build_migrates_once_after_a_preview(self):
        for k in ("exact", "legacy"):
            with old_build():
                r = self.store.save(self.bad, "old " + k, inputs(1000), contract=k)
            before = self.files(); p = self.store.migration(self.bad, r["scenario_id"]); self.assertEqual(self.files(), before)                       # a preview writes nothing
            self.assertEqual((p["unit_basis"], p["to"], w.q(p["before"]["waterfall"]["2027"]["per_share"]) > 300, p["after"]["waterfall"]["2027"]["per_share"]), ("RECORDED" if k == "exact" else "CASE_OF_THE_RECORD", w.SCENARIO_SCHEMA_TYPED, True, "1/3"))
            with self.assertRaises(DeltaRefusal):
                self.store.migrate(self.bad, r["scenario_id"], None, "0" * 64)
            self.assertEqual(self.files(), before); n = self.store.migrate(self.bad, r["scenario_id"], 1, p["token"]); self.assertEqual((n["version"], n["schema"], n["migration"]["unit_from"]), (2, w.SCENARIO_SCHEMA_TYPED, self.bad["unit"]))
            after = self.files(); self.assertEqual(self.store.migrate(self.bad, r["scenario_id"], 1, p["token"])["version"], 2); self.assertEqual(self.files(), after)
            self.assertEqual(self.store.get(r["scenario_id"], 1), r); self.assertEqual(self.store.reopen(self.bad, r["scenario_id"])["status"], "REPRODUCED")

    def test_amounts_follow_a_case_restated_in_another_unit(self):
        a = case("USD thousands; thousand shares", 1000, 1000); b = case("USD millions; million shares", 10 ** 6, 10 ** 6); r = self.store.save(a, "r", dict(inputs(1000), share_issuance={"2027": "600"}, transfers=[]))
        self.assertEqual(self.store.reopen(b, r["scenario_id"])["status"], "UNITS_CHANGED"); p = self.store.migration(b, r["scenario_id"]); rows = {x["path"]: (x["old"], x["new"]) for x in p["inputs"]}
        self.assertEqual((rows["operating_cash.2027"], rows["share_issuance.2027"], p["assumptions"]["target_per_share"]), (("1000", "1"), ("600", "0.6"), "0.5"))
        n = self.store.migrate(b, r["scenario_id"], 1, p["token"]); x1 = w.contract_run(a, r["assumptions"], True)["waterfall"]["2027"]["per_share"]; self.assertEqual(self.store.reopen(b, n["scenario_id"])["result"]["waterfall"]["2027"]["per_share"], x1)
        cad = case("CAD millions; million shares", 10 ** 6, 10 ** 6)
        with self.assertRaises(DeltaRefusal):
            self.store.migration(cad, r["scenario_id"])

    def test_a_record_without_a_unit_asks_for_it(self):
        a = case("USD thousands; thousand shares", 1000, 1000); b = dict(a, version=2); r = self.store.save(a, "old", inputs(1000), contract="legacy")
        with self.assertRaises(DeltaRefusal) as e:
            self.store.migration(b, r["scenario_id"])
        self.assertEqual(e.exception.code, "SCENARIO_UNIT_NEEDED")
        with self.assertRaises(DeltaRefusal):
            self.store.save(b, "old", inputs(1000), scenario_id=r["scenario_id"], contract="exact")
        p = self.store.migration(b, r["scenario_id"], unit="USD thousands; thousand shares"); self.assertEqual((p["unit_basis"], p["after"]["waterfall"]["2027"]["per_share"]), ("STATED_BY_USER", "1/3"))


class Packages(unittest.TestCase):
    def test_scenario_package_replays_and_refuses_what_it_does_not_implement(self):
        with tempfile.TemporaryDirectory() as t:
            store = w.ScenarioStore(pathlib.Path(t) / "s")
            for u, mf, sf in (("USD thousands; million shares", 1000, 10 ** 6), ("USD units; shares", 1, 1)):
                c = case(u, mf, sf); r = store.save(c, "p", inputs(mf)); data = SP.build(c, store, r["scenario_id"]); v = SP.verify(data)
                self.assertEqual((v["result"], v["figures"]["2027"]["per_share"], v["unit"]), ("REPRODUCED", "1/3", u)); self.assertEqual(SP.build(c, store, r["scenario_id"]), data)

                def change(name, fn):
                    z = zipfile.ZipFile(io.BytesIO(data)); out = io.BytesIO()
                    with zipfile.ZipFile(out, "w") as zz:
                        for n in z.namelist():
                            zz.writestr(n, json.dumps(fn(json.loads(z.read(n)))) if n == name else z.read(n))
                    return SP.verify(out.getvalue())
                self.assertEqual(change("MANIFEST.json", lambda m: dict(m, required_semantics=m["required_semantics"] + ["future/9"]))["code"], "SEMANTICS_UNSUPPORTED")
                self.assertEqual(change("case.json", lambda m: dict(m, unit="USD units; million shares"))["code"], "PACKAGE_ALTERED")
                self.assertEqual(SP.verify(b"not a zip")["code"], "PACKAGE_SCHEMA_UNSUPPORTED")

    def test_per_share_question_with_conversion_uses_the_converted_share_count(self):
        c = case("USD thousands; million shares", 1000, 10 ** 6, [dict(CONV, principal="100")]); b = {"opening_usable_cash": "1000", "operating_cash": {"2027": "0"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}, "issues": {"N": {"put_fraction": "0", "convert_fraction": "1", "share_settled_fraction": "1"}}}
        s3 = mkspec(c, b, template="cash_per_share", thr="0.3"); self.assertEqual(ev_of(s3, c)["status"], "UNRESOLVED"); self.assertEqual(s3["schema"], FULL)
        s4 = mkspec(c, b, schema=T.SPEC_SCHEMA_SHARES, template="cash_per_share", thr="0.3"); ev = ev_of(s4, c)                  # notes USD 100,000 at 10 per 1,000 = 1,000 shares; 1,000,000 / 3,001,000
        self.assertEqual((ev["status"], ev["periods"][0]["value"]), ("HOLDS", "1000/3001")); self.assertNotEqual(T.spec_digest(dict(s4, schema=FULL)), T.spec_digest(s4))
        from v9.delta import thesis_export as XP
        with tempfile.TemporaryDirectory():
            data = PK.build({"thesis_bundle.zip": XP.build_bundle(s4, c, T.run_thesis(s4, c))}, entity="FICT", thesis_id="X", thesis_version=1, spec_schema=s4["schema"])
        man = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json")); self.assertEqual(man["engines"]["thesis_spec"], T.SPEC_SCHEMA_SHARES); self.assertEqual(PK.verify(data)["result"], "REPRODUCED")


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); root = d / "desk"; cls.c = case("USD thousands; million shares", 1000, 10 ** 6, entity="MIXD")
        (root / "M/files").mkdir(parents=True); (root / "M/case.json").write_text(json.dumps(cls.c)); (root / "M/brief.json").write_text(json.dumps(BRIEF))
        meta = {"MIXD": {"name": "MIXD", "pool": "neocloud", "case": "M/case.json", "brief": "M/brief.json", "files_dir": "M/files", "files": [], "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "c", "fr": "c"}}, "latest_filing": None}}
        (root / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": ["MIXD"]}, "freshness_note": {"en": "f", "fr": "f"}, "companies": meta})); DeltaStore(d / "ws", create=True); (d / "out").mkdir()
        cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=root); cls.P = cls.srv.server_address[1]; cls.root = root
        with old_build():
            cls.old = cls.srv.desk.store.save(cls.c, "Earlier", inputs(1000))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, data=None, **q):
        class NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        u = f"http://127.0.0.1:{self.P}{path}?{urllib.parse.urlencode(q)}"
        try:
            with urllib.request.build_opener(NR).open(urllib.request.Request(u, data=urllib.parse.urlencode(data).encode() if data else None), timeout=60) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_entry_save_print_export_package_and_migration_en_fr(self):
        q = K.query_from_assumptions(self.c, inputs(1000))
        for lang, unit, prev in (("en", "USD thousands", "Converted version (preview"), ("fr", "milliers de USD", "Version convertie (aperçu")):
            s_, b, _ = self.req("/workspace", company="MIXD", lang=lang, **q); h = U(b); self.assertEqual(s_, 200); self.assertIn('data-contract="SCENARIO_TYPED"', h); self.assertIn("1/3", h); self.assertIn(unit, h); self.assertNotIn("$m", h)
            self.assertIn("1/3", U(self.req("/print", company="MIXD", lang=lang, **q)[1])); s_, x, _ = self.req("/workspace/export", company="MIXD", lang=lang, **q); self.assertEqual((s_, x[:2]), (200, b"PK"))
            s_, b, hd = self.req("/workspace/save", {"csrf": self.srv.csrf, "company": "MIXD", "a": json.dumps(inputs(1000)), "name": "N " + lang, "mode": "new"}, lang=lang); self.assertEqual(s_, 303)
            sid = re.search(r"sid=(scn-[0-9a-f]+)", hd["Location"]).group(1); h = U(self.req("/workspace", company="MIXD", sid=sid, lang=lang)[1]); self.assertIn("/workspace/package?", h)
            s_, pk, _ = self.req("/workspace/package", company="MIXD", sid=sid, lang=lang); self.assertEqual((s_, SP.verify(pk)["result"]), (200, "REPRODUCED"))
            inbox = self.root / "packages/inbox"; inbox.mkdir(parents=True, exist_ok=True); (inbox / f"{lang}.zip").write_bytes(pk)
            h = U(self.req("/project/received", f=f"{lang}.zip", lang=lang)[1]); self.assertIn('data-scenario-package="REPRODUCED"', h); self.assertIn("2027|per_share|1/3", h); self.assertIn(self.c["unit"], h)
            h = U(self.req("/workspace", company="MIXD", sid=self.old["scenario_id"], v="1", lang=lang)[1]); self.assertIn(prev, h); self.assertIn('data-mig-after="2027|per_share|1/3"', h)
            self.assertEqual(self.req("/workspace/package", company="MIXD", sid=self.old["scenario_id"], v="1", lang=lang)[0], 400)
            if lang == "en":
                tok = re.search(r'name="token" value="([0-9a-f]{64})"', h).group(1); form = {"csrf": self.srv.csrf, "company": "MIXD", "sid": self.old["scenario_id"], "v": "1", "mu": "", "token": tok, "mode": "migrate"}
            else:                                                       # R03-38 W03: v1 is no longer the latest version: no save control; it says v2 holds this conversion
                self.assertIn('data-migration-not-latest="2" data-converted-as="2"', h); self.assertNotIn('name="token"', h)
            self.assertEqual(self.req("/workspace/save", form, lang=lang)[0], 303)          # the same confirmation again (EN token) returns v2 and writes nothing
        self.assertEqual([r["version"] for r in self.srv.desk.store.history(self.old["scenario_id"])], [1, 2])


if __name__ == "__main__":
    unittest.main()
