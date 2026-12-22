"""R03-43 worker xc — WA-D4 / WA-D5 / WA-D6 follow-through (order §06). FICTIONAL data in temp dirs only. Worker check (Claude), not independent.

Expected values (evidence_r0343_*/xc/ARITHMETIC_REFERENCE/EXPECTED_D4_D5_D6_R03_43.json, written before any product run):
* WA-D4: CAD 7 at 1.6 CAD per USD with an item unit 'CAD thousands' in a USD calendar: the unit is not used, the answer is FAILS short 0.005
  (as without the unit); the note names item RC and follows the value into the export (CSV/JSON/page), the package and the recipient replay,
  the checkpoint page and the checkpoint comparison.
* WA-D5: RC1 CAD 7 at 1.6 from_per_to (0.625 USD per CAD, 4.375) and RC2 CAD 7 at 1.6 to_per_from (1.6 USD per CAD, 11.2), same rate date:
  HOLDS slack 11.195 (each item at its own rate); the calendar page shows per item the quotation and the rate actually used.
* WA-D6: a quotation word this build does not declare: the project export names the calendar as refused and still exports the rest.
On 4cfc2a72 the export/package/checkpoint/compare surfaces carried no note, the calendar page had no per-item conversion table and the export
page failed as a whole (behavioural failures recorded in evidence_r0343_*/xc/observed/NEW_TESTS_ON_4cfc2a72_notes.txt)."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import desk as K, fxdisclose as FXD, paycal as PC, pcheck as CK, ppackage as PP, practice as PR, project_view2 as PV2, research as R, rproject as P

NB = "\u00a0"


def cal(items, schema=PC.SCHEMA_EXACT):
    return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL notes (R03-43 xc)",
            "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}], "items": items}


def rc(i, amt, rate, conv="from_per_to", date="2027-01-10", **k):
    return {"id": i, "kind": "receipt", "status": "ASSUMED", "amount": amt, "account": "ops", "date": date, "label": i.lower(), "currency": "CAD",
            "fx": {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}, **k}


PAY = {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4.38", "use": "debt", "date": "2027-01-20", "label": "pay"}


def h(x):
    if isinstance(x, tuple):
        x = x[1]
    return x.decode() if isinstance(x, (bytes, bytearray)) else x


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xcn_")); o = PR.init(self.tmp / "ws"); self.dd = pathlib.Path(o["desk"]); self.d = K.Desk(self.dd)
        self.st = R.ResearchStore(self.dd); self.pj = P.create(self.d, name="R03-43 xc notes (fictional)", question="q", cutoff="2026-12-31")
        self.cu = self.add(PC.save(self.d, cal([rc("RC", "7", "1.6", unit="CAD thousands"), PAY]), name="unit contradicts", project=self.pj["id"]))
        self.cr = self.add(PC.save(self.d, cal([rc("RC1", "7", "1.6"), rc("RC2", "7", "1.6", "to_per_from", date="2027-01-11"), PAY]), name="conflicting rates", project=self.pj["id"]))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add(self, r):
        self.pj = P.add_member(self.d, self.st.get(self.pj["id"]), {"kind": "SCHEDULE", "id": r["id"], "rev": r["revision"], "label": r["name"]}); return r

    def q(self, **k):
        return {a: [str(b)] for a, b in k.items()}


class AnswersUnchanged(Base):
    def test_the_notes_change_no_answer(self):
        a = PC.run({k: v for k, v in self.cu["body"].items() if k not in ("project", "derived_from")})
        self.assertEqual((a["status"], a["worst"]["slack"], a["worst"]["first_failure"]["shortfall"]), ("FAILS", "-0.005", "0.005"))
        b = PC.run({k: v for k, v in self.cr["body"].items() if k not in ("project", "derived_from")})
        self.assertEqual((b["status"], b["worst"]["slack"]), ("HOLDS", "11.195"))


class Export(Base):
    def test_csv_json_and_page_carry_the_item_note(self):
        rows = {(r_["record"].split("@")[0], r_["item"]): r_["transformation"] for r_ in PV2.export_rows(self.d, self.st.get(self.pj["id"]))}
        self.assertIn("ITEM_UNIT_NOT_USED", rows[(self.cu["id"], "RC")]); self.assertNotIn("ITEM_UNIT_NOT_USED", rows[(self.cu["id"], "PAY")])
        self.assertIn("FX_RATE_CONFLICT_SAME_DATE", rows[(self.cr["id"], "RC1")]); self.assertIn("FX_RATE_CONFLICT_SAME_DATE", rows[(self.cr["id"], "RC2")])
        self.assertIn("ITEM_UNIT_NOT_USED", h(PV2.v_export(self.d, "en", self.q(pid=self.pj["id"], fmt="csv"), "x")))
        j = json.loads(h(PV2.v_export(self.d, "en", self.q(pid=self.pj["id"], fmt="json"), "x")))
        self.assertEqual(sorted(n["record"].split("@")[0] for n in j["input_notes"]), sorted([self.cu["id"], self.cr["id"]]))
        for lang in ("en", "fr"):
            t = h(PV2.v_export(self.d, lang, self.q(pid=self.pj["id"]), "x"))
            self.assertIn('data-item-unit-ignored="RC"', t, lang); self.assertIn('data-conflicting-rates="RC1,RC2"', t, lang)
        self.assertIn(f"l’élément RC indique sa propre unité (CAD thousands){NB};", h(PV2.v_export(self.d, "fr", self.q(pid=self.pj["id"]), "x")))

    def test_an_unknown_quotation_word_is_named_and_the_rest_is_exported(self):
        raw = self.st.save("SCHEDULE", dict(cal([rc("RC", "7", "1.6", "CAD_per_USD"), PAY]), project=self.pj["id"], derived_from=None), name="unknown word (writer not recorded)")
        self.add(raw)
        rows = PV2.export_rows(self.d, self.st.get(self.pj["id"]))
        ref = [r_ for r_ in rows if r_["record"].startswith(raw["id"] + "@")]
        self.assertEqual([(r_["transformation"], r_["draft_state"], r_["value"]) for r_ in ref], [("CALENDAR_INPUT_REFUSED", "REFUSED", "")])
        self.assertTrue(any(r_["record"].startswith(self.cu["id"] + "@") and r_["value"] for r_ in rows))
        for lang in ("en", "fr"):
            t = h(PV2.v_export(self.d, lang, self.q(pid=self.pj["id"]), "x"))
            self.assertIn('data-export-refused="CALENDAR_INPUT"', t, lang); self.assertIn(raw["id"], t)


class PackageAndReplay(Base):
    def test_package_page_and_recipient_replay_carry_the_notes(self):
        data = PP.export3(self.d, self.st.get(self.pj["id"])); v = PP.verify3(data)
        self.assertEqual(v["arithmetic"]["state"], "REPRODUCED")
        got = {n["record"].split("@")[0]: n for n in v["input_notes"]}
        self.assertEqual(got[self.cu["id"]]["unit_ignored"], [{"item": "RC", "item_unit": "CAD thousands", "calendar_unit": "USD"}])
        self.assertEqual(got[self.cr["id"]]["conflicting_rates"][0]["items"], ["RC1", "RC2"])
        for lang in ("en", "fr"):
            t = h(PV2.v_package(self.d, lang, self.q(pid=self.pj["id"]), "x"))
            self.assertIn('data-package-input-notes="2"', t, lang); self.assertIn('data-item-unit-ignored="RC"', t, lang)


class CheckpointAndComparison(Base):
    def test_checkpoint_page_and_comparison_show_the_notes(self):
        ck1, _ = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="one (fictional)")
        c = self.st.get(self.cr["id"]); nb = {k: v for k, v in json.loads(json.dumps(c["body"])).items() if k not in ("project", "derived_from")}; nb["items"][2]["amount"] = "4.5"
        cr2 = PC.save(self.d, nb, parent=c, name=c["name"], project=self.pj["id"]); b = json.loads(json.dumps(self.st.get(self.pj["id"])["body"]))
        for m in b["members"]:
            if m["id"] == self.cr["id"]:
                m["rev"] = cr2["revision"]
        P.revise(self.d, self.st.get(self.pj["id"]), b); ck2, _ = CK.checkpoint_and_attach(self.d, self.st.get(self.pj["id"]), note="two (fictional)")
        for lang in ("en", "fr"):
            t = h(PV2.v_checkpoint(self.d, lang, self.q(pid=self.pj["id"], ck=ck1["id"]), "x"))
            self.assertIn(f'data-input-notes="{self.cu["id"]}"', t, lang); self.assertIn('data-conflicting-rates="RC1,RC2"', t, lang)
            t = h(PV2.v_compare(self.d, lang, self.q(pid=self.pj["id"], a=ck1["id"], b=ck2["id"]), "x"))
            self.assertEqual(t.count('data-conflicting-rates="RC1,RC2"'), 2, lang)          # both versions compared
            self.assertIn('data-item-unit-ignored="RC"', t, lang)


class CalendarPageConversions(Base):
    def test_quoted_direction_and_rate_used_per_item(self):
        rows = {r_["item"]: r_ for r_ in FXD.conversions(self.cr["body"])}
        self.assertEqual((rows["RC1"]["quoted"], rows["RC1"]["effective_calendar_per_item"], rows["RC1"]["converted"]), ("from_per_to", "0.625", "4.375"))
        self.assertEqual((rows["RC2"]["quoted"], rows["RC2"]["effective_calendar_per_item"], rows["RC2"]["converted"]), ("to_per_from", "1.6", "11.2"))
        for lang, words in (("en", ("CAD per USD (divided)", "USD per CAD (multiplied)")), ("fr", ("CAD par USD (divisé)", "USD par CAD (multiplié)"))):
            t = h(PV2.v_calendar(self.d, lang, self.q(pid=self.pj["id"], sc=self.cr["id"]), "x"))
            self.assertIn('data-fx-conversions="2"', t); self.assertIn('data-fx-item="RC1" data-fx-quoted="from_per_to" data-fx-effective="0.625"', t)
            for w in words:
                self.assertIn(w, t, lang)
        self.assertIn("4,375", h(PV2.v_calendar(self.d, "fr", self.q(pid=self.pj["id"], sc=self.cr["id"]), "x")))


class PolicyOptions(Base):
    """Options for the owner (never applied by a save or open path): their effect on old files is shown, nothing is refused by default."""

    def test_strict_unit_option_flags_only_a_contradicting_unit(self):
        self.assertEqual([f["item"] for f in FXD.strict_findings(self.cu["body"])], ["RC"])
        self.assertEqual(FXD.strict_findings(cal([rc("RC", "7", "1.6", unit="USD"), PAY])), [])          # consistent with the parent
        self.assertEqual(FXD.strict_findings(cal([rc("RC", "7", "1.6"), PAY])), [])                      # absent
        old = dict(cal([rc("RC", "7", "1.6", unit="CAD thousands"), PAY], PC.SCHEMA))                   # an old /1 file: flagged, still read
        self.assertEqual([f["item"] for f in FXD.strict_findings(old)], ["RC"]); self.assertEqual(PC.run(old)["status"], "FAILS")

    def test_consistency_option(self):
        self.assertEqual([f["items"] for f in FXD.consistency_findings(self.cr["body"])], [["RC1", "RC2"]])
        self.assertEqual(FXD.consistency_findings(cal([rc("RC1", "7", "1.6"), rc("RC2", "7", "0.625", "to_per_from", date="2027-01-11"), PAY])), [])   # reciprocal, equal
        dd = cal([rc("RC1", "7", "1.6"), dict(rc("RC2", "7", "1.25", date="2027-01-11"), fx={"rate": "1.25", "rate_date": "2027-01-10", "rate_source": "FICTIONAL", "convention": "from_per_to"}), PAY])
        self.assertEqual(FXD.consistency_findings(dd), [])                                                # distinct legitimate rate dates
        # a sensitivity point changes an amount, never a rate: the conflict stays
        self.assertEqual(len(FXD.consistency_findings(PC.set_field(self.cr["body"], "PAY", "amount", "20"))), 1)


if __name__ == "__main__":
    unittest.main()
