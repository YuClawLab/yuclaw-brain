"""R03-40 worker wc — addendum after merge 417e1128 (lead messages). FICTIONAL data in temp dirs only. Worker check, not independent.

A1  the holdings-reload preview read a company link saved by a later build as /1 (weights, relationship): it is now named UNSUPPORTED_VERSION
    (id, version), nothing read, no recheck offered from it; the other links on the same preview keep working.
A2  one funding plan saved by a later build made the whole /project/funding page answer 409: it is now named on the list (id, revision,
    version, nothing calculated) and the supported plans stay usable; 409 only when that plan itself is opened.
P1  (R0340-WC-P1, lead decision) a NEW calendar save that needs a rate quoted 'from_per_to' is written as yuclaw.payment-calendar/3, so that
    builds which ignore the quotation (R03-37C and earlier multiply) refuse it; calendars without it stay /2 unchanged; a legacy /1 save with
    such a rate is refused with the next action; /2 and /3 readings are identical; a package with a /3 calendar declares it."""
import copy
import hashlib
import io
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0339_wc_transitions as TW  # noqa: E402
from v9.delta import desk as K, funding_view as FV, holdings_view as HV, paycal as PC, ppackage as PP, practice as PR, project_view2 as PV2, research as R, rproject as P  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def files(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(d).rglob("*")) if p.is_file() and not p.name.startswith(".")}


def page(b):
    return b.decode() if isinstance(b, bytes) else b


class A1HoldingsPreview(TW.Base):
    def setUp(self):
        super().setUp()
        r = self.st.current("COMPANY_LINK")[0]; b = copy.deepcopy(r["body"]); b["schema"] = "yuclaw.company-etf-link/9"; b["relationship"] = "LATER_MEANING"
        self.later = self.st.save("COMPANY_LINK", b, name="Later build link (fictional)")
        self.h2 = self.add("h2.csv", TW.H2, "ZZEF", "fictional:t/zzef.csv", "2027-01-29")

    def test_preview_names_the_later_link_and_keeps_the_supported_one(self):
        before = files(self.ws); pv = HV.reload_preview(self.d, self.pid, self.eh, self.h2, {})
        sup = [(x["id"], TW.Fr(x["weight_saved"]), TW.Fr(x["weight_new"])) for x in pv["links"] if not x.get("later")]
        self.assertEqual(sup, [(self.cl, TW.Fr(1, 2), TW.Fr(7, 20))])
        lat = [x for x in pv["links"] if x.get("later")]
        self.assertEqual(lat, [{"id": self.later["id"], "revision": self.later["revision"], "later": "yuclaw.company-etf-link/9", "state": "UNSUPPORTED_VERSION"}])
        for lang, words in (("en", "Whether it uses this snapshot was therefore not read"), ("fr", "On ne sait donc pas s’il utilise ce relevé")):
            h = self.reload_page(lang)
            self.assertIn(f'data-affected-link="{self.cl}"', h); self.assertIn(f'data-later-link="{self.later["id"]}"', h); self.assertIn('data-link-state="UNSUPPORTED_VERSION"', h)
            self.assertIn("yuclaw.company-etf-link/9", h); self.assertIn(words, h); self.assertNotIn("LATER_MEANING", h); self.assertIn('data-save-offered="1"', h)
            self.assertNotIn(f'rec={self.later["id"]}', h)                                      # no recheck offered from it
        self.assertEqual(files(self.ws), before)

    def test_reload_save_still_works_and_leaves_the_later_link_unchanged(self):
        lk = json.dumps(self.st.get(self.later["id"]), sort_keys=True)
        self.assertEqual(self.reload_save(self.h2)[0], "redirect")
        self.assertEqual([x["revision"] for x in self.st.history(self.eh)], [1, 2]); self.assertEqual(json.dumps(self.st.get(self.later["id"]), sort_keys=True), lk)


class A2FundingPage(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0340wcA2_")); ws = self.tmp / "ws"; PR.init(ws); PR.seed_funding(ws); self.dd = ws / "desk"; self.d = K.Desk(self.dd)
        st = R.ResearchStore(self.dd); r = st.current("FUNDING_PLAN")[0]; self.pid = r["body"]["project"]
        self.others = [p["id"] for p in st.current("FUNDING_PLAN") if p["body"]["project"] == self.pid and p["id"] != r["id"]]
        b = copy.deepcopy(r["body"]); b["schema"] = "yuclaw.funding-plan/2"; self.later = st.save("FUNDING_PLAN", b, parent=r, name=r["name"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_list_names_the_later_plan_and_keeps_the_others(self):
        self.assertTrue(self.others); before = files(self.dd)
        for lang, words in (("en", "a later version than this build reads (yuclaw.funding-plan/1)"), ("fr", "une version plus récente que celle que cette version lit (yuclaw.funding-plan/1)")):
            h = page(FV.v_funding(self.d, lang, {"pid": [self.pid]}, "x"))
            self.assertIn(f'data-plan-state="UNSUPPORTED_VERSION" data-plan="{self.later["id"]}"', h); self.assertIn(words, h); self.assertIn("yuclaw.funding-plan/2", h)
            for o in self.others:
                self.assertIn(f"plan={o}", h)
            self.assertNotIn(f'plan={self.later["id"]}&', h.replace("&amp;", "&"))               # not offered as an openable, calculated row
            h = page(FV.v_funding(self.d, lang, {"pid": [self.pid], "plan": [self.others[0]]}, "x")); self.assertIn(self.others[0], h)
            with self.assertRaises(DeltaRefusal) as c:
                FV.v_funding(self.d, lang, {"pid": [self.pid], "plan": [self.later["id"]]}, "x")
            self.assertEqual(c.exception.code, "UNSUPPORTED_VERSION")
        self.assertEqual(files(self.dd), before)


def cal(items, schema=PC.SCHEMA_EXACT):
    return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL wc P1", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}


def rc(amt, conv=None, ccy="CAD", rate="1.6"):
    i = {"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": "2027-01-10", "label": "receipt"}
    if conv:
        i["currency"] = ccy; i["fx"] = {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}
    return i


PAY = {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4.38", "use": "debt", "date": "2027-01-20", "label": "payment"}


def reading(c):
    x = PC.run(c); wo = x["worst"]
    return {"status": x["status"], "slack": wo["slack"], "end_total": wo["end_total"], "first_failure": wo["first_failure"], "by_order": x["by_order"],
            "received": [e_["amount"] for e_ in x["expansion"]["events"] if e_["id"] == "RC"]}


class P1CalendarQuotation(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0340wcP1_")); o = PR.init(self.tmp / "a"); self.dd = pathlib.Path(o["desk"]); self.d = K.Desk(self.dd)
        self.pj = P.create(self.d, name="P1 (fictional)", question="q")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def body(self, r):
        return {k: v for k, v in r["body"].items() if k not in ("project", "derived_from")}

    def test_from_per_to_is_saved_as_v3_and_reads_like_v2(self):
        c2 = cal([rc("7", "from_per_to"), PAY]); r = PC.save(self.d, c2, project=self.pj["id"], name="q")
        self.assertEqual(r["body"]["schema"], "yuclaw.payment-calendar/3")
        a, b = reading(self.body(r)), reading(c2)
        self.assertEqual(a, b); self.assertEqual((a["status"], a["received"], a["first_failure"]["shortfall"]), ("FAILS", ["4.375"], "0.005"))
        self.assertEqual(PC.run(self.body(r))["schema"], "yuclaw.payment-calendar/3#run")

    def test_calendars_without_it_stay_v2_unchanged(self):
        for c in (cal([rc("7", "to_per_from"), PAY]), cal([rc("100"), PAY])):
            r = PC.save(self.d, c, project=self.pj["id"], name="u"); self.assertEqual(r["body"]["schema"], "yuclaw.payment-calendar/2")
            self.assertEqual(self.body(r), c); self.assertEqual(PC.run(c)["schema"], "yuclaw.payment-calendar/2#run")

    def test_revising_away_the_quotation_returns_to_v2(self):
        r = PC.save(self.d, cal([rc("7", "from_per_to"), PAY]), project=self.pj["id"], name="q")
        r2 = PC.save(self.d, cal([rc("7", "to_per_from"), PAY], schema=PC.SCHEMA_QUOTED), parent=r, project=self.pj["id"], name="q")
        self.assertEqual(r2["body"]["schema"], "yuclaw.payment-calendar/2"); self.assertEqual(r2["revision"], 2)

    def test_legacy_save_with_it_is_refused_with_the_next_action_en_fr(self):
        before = files(self.dd)
        with self.assertRaises(DeltaRefusal) as c:
            PC.save(self.d, cal([rc("7", "from_per_to"), PAY], schema=PC.SCHEMA), project=self.pj["id"], name="l")
        self.assertEqual(c.exception.code, "CALENDAR_QUOTATION_CONTRACT"); self.assertIn("Convert this calendar to the exact contract first", str(c.exception))
        fr = K.refusal_parts(c.exception, "fr"); self.assertIsNone(fr["technical"]); self.assertIn("Convertissez d’abord ce calendrier au contrat exact", fr["text"]); self.assertIn(" :", fr["text"])
        self.assertEqual(files(self.dd), before)
        r = PC.save(self.d, cal([rc("7", "to_per_from"), PAY], schema=PC.SCHEMA), project=self.pj["id"], name="l"); self.assertEqual(r["body"]["schema"], "yuclaw.payment-calendar/1")

    def test_converting_a_legacy_calendar_with_it_saves_v3(self):
        legacy = cal([rc("7", "from_per_to"), PAY], schema=PC.SCHEMA)
        st = R.ResearchStore(self.dd); old = st.save("SCHEDULE", dict(legacy, project=self.pj["id"]), name="existing /1 (as an earlier build saved it)")
        new = PC.migrate_preview(legacy)["calendar"]; r = PC.save(self.d, new, parent=old, project=self.pj["id"], name=old["name"])
        self.assertEqual(r["body"]["schema"], "yuclaw.payment-calendar/3"); self.assertEqual(st.get(old["id"], 1)["body"]["schema"], "yuclaw.payment-calendar/1")

    def test_package_declares_v3_and_replays(self):
        r = PC.save(self.d, cal([rc("7", "from_per_to"), PAY]), project=self.pj["id"], name="q"); pj = P.add_member(self.d, self.pj, {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": "q"})
        data = PP.export3(self.d, pj); m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
        self.assertIn("yuclaw.payment-calendar/3", m["required_semantics"]); self.assertNotIn("yuclaw.payment-calendar/2", m["required_semantics"])
        v = PP.verify3(data); self.assertEqual((v["integrity"]["state"], v["arithmetic"]["state"]), ("SELF_CONSISTENT", "REPRODUCED"))

    def test_calendar_page_states_the_version_en_fr(self):
        r = PC.save(self.d, cal([rc("7", "from_per_to"), PAY]), project=self.pj["id"], name="q"); P.add_member(self.d, self.pj, {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": "q"})
        for lang, words in (("en", "earlier versions of YUCLAW refuse it instead of multiplying"), ("fr", "les versions antérieures de YUCLAW le refusent au lieu de le multiplier")):
            h = page(PV2.v_calendar(self.d, lang, {"pid": [self.pj["id"]], "sc": [r["id"]]}, "x"))
            self.assertIn('data-calendar-contract="yuclaw.payment-calendar/3"', h); self.assertIn(words, h)


if __name__ == "__main__":
    unittest.main()
