"""R03-43 xf1 follow-up 1 — a payment calendar reads an opening ACCOUNT stated in another currency as calendar currency (every build: R03-21F
to this one; evidence_r0343_*/xf1/observed/oldreaders_account_currency.txt). That stays the arithmetic (no stored result, digest or calculation
changes), but it is no longer silent: a read-time disclosure (code ACCOUNT_CURRENCY_NOT_CONVERTED, EN/FR) on the calendar, project, funding and
export pages, export rows (token) and JSON, package/recipient replay, checkpoint page, the risk finder (finding) and a rollback-check row.
Expected values written first: evidence_r0343_*/xf1/expected_values_followup.json (USD calendar, ops CAD opening 10, PAY USD 7: HOLDS, slack 3).
FICTIONAL data in temp dirs only. Worker check (Claude), not independent. Fails on 05af206c (no disclosure anywhere)."""
import json
import pathlib
import tempfile
import unittest

from v9.delta import (desk as K, fxdisclose as FXD, paycal as PC, practice as PR, project_view as PV, project_view2 as PV2, research as R, riskscan as RS,
                      riskscan_view as RV, rollback as RB, rproject as P)

NB = "\u00a0"


def cal(acc_ccy="CAD", schema=None):
    a = {"key": "ops", "opening": "10", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}
    if acc_ccy:
        a["currency"] = acc_ccy
    return {"schema": schema or PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL account currency (R03-43 xf1)", "entity": "ZZ Example Co",
            "accounts": [a], "items": [{"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "7", "use": "debt", "date": "2027-01-20", "label": "pay"}]}


def page(r):
    return r.decode() if isinstance(r, bytes) else (r[1] if isinstance(r, tuple) else r)


class Library(unittest.TestCase):
    def test_arithmetic_and_digest_unchanged(self):
        r = PC.run(cal()); r_usd = PC.run(cal(None))
        self.assertEqual((r["status"], r["worst"]["slack"]), ("HOLDS", "3"))                   # unchanged reading (every build)
        self.assertEqual((r_usd["status"], r_usd["worst"]["slack"]), ("HOLDS", "3"))

    def test_disclosure(self):
        n = FXD.input_notes(cal())
        self.assertEqual(n["account_currency_not_converted"], [{"code": "ACCOUNT_CURRENCY_NOT_CONVERTED", "account": "ops", "account_currency": "CAD", "calendar_currency": "USD", "opening": "10"}])
        self.assertEqual(FXD.input_notes(cal(None))["account_currency_not_converted"], [])
        en = FXD.note_html(cal(), "en", name="C1"); fr = FXD.note_html(cal(), "fr", name="C1")
        self.assertIn('data-account-currency-not-converted="ops"', en); self.assertIn("counted as USD without conversion. The answer may be wrong.", en)
        self.assertIn("compté en USD sans conversion. La réponse peut être fausse.", fr); self.assertIn("C1" + NB + ":", fr); self.assertNotIn("'", fr.split(">", 1)[1])
        self.assertEqual(FXD.note_html(cal(None), "en", name="C1"), "")
        self.assertEqual(FXD.input_note_tokens(cal()), {"PAY": ["ACCOUNT_CURRENCY_NOT_CONVERTED"]})
        rep = FXD.input_notes_report([{"kind": "SCHEDULE", "id": "SC-1", "revision": 1, "body": cal()}])
        self.assertEqual([(x["record"], x["account_currency_not_converted"][0]["account"]) for x in rep], [("SC-1@1", "ops")])
        self.assertIn("ACCOUNT_CURRENCY_NOT_CONVERTED", FXD.input_notes_package_html(rep, None, "en"))

    def test_risk_finding_en_fr(self):
        fs = [f for f in RS.scan_calendar(cal()) if f["basis"].get("trigger") == "ACCOUNT_CURRENCY_NOT_CONVERTED"]
        self.assertEqual(len(fs), 1); f = fs[0]
        self.assertEqual((f["code"], f["severity"], f["basis"]["accounts"]), ("FX_QUOTATION_CONFLICT", "MEDIUM", [{"account": "ops", "currency": "CAD", "opening": "10"}]))
        self.assertIn("without conversion: the answer may be wrong", RV.describe(f, "en")["basis"])
        fr = RV.describe(f, "fr")["basis"]; self.assertIn("sans conversion" + NB + ": la réponse peut être fausse", fr); self.assertNotIn(" :", fr)
        self.assertFalse([f for f in RS.scan_calendar(cal(None)) if f["basis"].get("trigger")])


class Surfaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(cls.tmp.name)
        cls.d = K.Desk(PR.init(t / "ws")["desk"]); st = R.ResearchStore(cls.d.root)
        cls.pj = P.create(cls.d, name="account currency (fictional)", question="q", cutoff="2026-12-31")
        cls.c = PC.save(cls.d, cal(), name="cal-ccy", project=cls.pj["id"]); P.add_member(cls.d, st.get(cls.pj["id"]), {"kind": "SCHEDULE", "id": cls.c["id"], "rev": cls.c["revision"], "label": "cal-ccy"})
        cls.rec = st.get(cls.pj["id"]); cls.digest = st.get(cls.c["id"])["record_digest"]; cls.ws = t / "ws"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def q(self, lang, **kw):
        return {"pid": [self.pj["id"]], "lang": [lang]} | {k: [v] for k, v in kw.items()}

    def test_calendar_and_project_pages(self):
        for lang, w in (("en", "The answer may be wrong"), ("fr", "La réponse peut être fausse")):
            h = page(PV2.v_calendar(self.d, lang, self.q(lang, sc=self.c["id"]), "x"))
            self.assertIn('data-account-currency-not-converted="ops"', h); self.assertIn(w, h)
            h = page(PV.v_project(self.d, lang, self.q(lang), "x"))
            self.assertIn('data-account-currency-not-converted="ops"', h); self.assertIn(w, h)

    def test_checkpoint_page(self):
        from v9.delta import pcheck as CK
        ck = CK.save(self.d, R.ResearchStore(self.d.root).get(self.pj["id"]), note="fictional")
        self.assertNotIn("account_currency_not_converted", json.dumps(ck["body"]))                          # nothing new is stored
        for lang, w in (("en", "The answer may be wrong"), ("fr", "La réponse peut être fausse")):
            h = page(PV2.v_checkpoint(self.d, lang, self.q(lang, ck=ck["id"], ckr=str(ck["revision"])), "x"))
            self.assertIn('data-account-currency-not-converted="ops"', h); self.assertIn(w, h)

    def test_export_rows_page_and_json(self):
        rows = PV2.export_rows(self.d, R.ResearchStore(self.d.root).get(self.pj["id"]))
        self.assertTrue([r_ for r_ in rows if r_["item"] == "PAY" and "ACCOUNT_CURRENCY_NOT_CONVERTED" in r_["transformation"]])
        h = page(PV2.v_export(self.d, "en", self.q("en"), "x")); self.assertIn('data-account-currency-not-converted="ops"', h)
        js = json.loads(PV2.v_export(self.d, "en", self.q("en", fmt="json"), "x")[1])
        self.assertEqual(js["input_notes"][0]["account_currency_not_converted"][0]["code"], "ACCOUNT_CURRENCY_NOT_CONVERTED")

    def test_financing_comparison_page(self):
        from v9.delta import financing as FN, financing_view as FV
        alt = {"schema": "yuclaw.financing-alternative/1", "fictional": True, "money_unit": "USD", "share_unit": "shares", "price_unit": "USD per share", "kind": "DEBT", "label": "Debt draw (fictional)",
               "terms": {k: {"value": v, "origin": "ASSUMPTION"} for k, v in {"amount": "1", "fees": "0", "availability_date": "2027-01-15", "borrower": "ZZ Example Co", "receiving_account": "ops",
                                                                             "maturity": "2028-03-01", "coupon_basis": "STATED_CASH_EVENTS", "cash_interest_events": [], "paying_use": "debt"}.items()}}
        ar = FN.save(self.d, alt, project=self.pj["id"], name="Debt draw (fictional)")
        for lang, w in (("en", "The answer may be wrong"), ("fr", "La réponse peut être fausse")):
            t = page(FV.v_compare(self.d, lang, self.q(lang, sc=self.c["id"], alts=ar["id"]), "x"))
            self.assertIn('data-account-currency-not-converted="ops"', t); self.assertIn(w, t)

    def test_package_recipient_replay_and_page(self):
        from v9.delta import ppackage as PP
        v = PP.verify3(PP.export3(self.d, R.ResearchStore(self.d.root).get(self.pj["id"])))
        got = {n["record"].split("@")[0]: n for n in v["input_notes"]}
        self.assertEqual(got[self.c["id"]]["account_currency_not_converted"][0]["account_currency"], "CAD")
        for lang in ("en", "fr"):
            t = page(PV2.v_package(self.d, lang, self.q(lang), "x"))
            self.assertIn('data-account-currency-not-converted="ops"', t, lang)

    def test_project_risk_scan(self):
        s = RS.scan_project(self.d, R.ResearchStore(self.d.root).get(self.pj["id"]))
        self.assertTrue([f for f in s["findings"] if f["basis"].get("trigger") == "ACCOUNT_CURRENCY_NOT_CONVERTED"])

    def test_rollback_row_and_nothing_written(self):
        for tg in ("R03-42C", "R03-38C"):
            res = RB.check(self.ws, tg)
            rows = [r_ for r_ in res["records"] if r_["why"] == "CAL_ACCOUNT_CURRENCY_NOT_DISCLOSED"]
            self.assertEqual([(r_["id"], r_["outcome"], r_["detail"]["items"], r_["detail"]["current"]) for r_ in rows], [(self.c["id"], "SILENTLY_IGNORED", ["ops"], "HOLDS 3")])
            self.assertIn("shows no warning that the answer may be wrong", RB.text(res, "en")); self.assertIn("n’avertit pas que la réponse peut être fausse", RB.text(res, "fr"))
        self.assertEqual(R.ResearchStore(self.d.root).get(self.c["id"])["record_digest"], self.digest)            # nothing rewritten


if __name__ == "__main__":
    unittest.main()
