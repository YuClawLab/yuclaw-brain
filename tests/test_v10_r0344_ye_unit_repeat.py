"""R03-44 ye (XA-INT-UNITREPEAT, order §11 'repeated and conflicting units'). Worker check (Claude), not independent. FICTIONAL practice data.

The practice report zznr_q3.htm states 'Capital commitments 25' in a table '(in millions of Canadian dollars)' and again in a table
'(in millions of U.S. dollars)'. On cb0937ea a binding whose pattern matched both took the value once (the two equal values were merged) as
one CAD figure: preview COMPUTED_DRAFT 100 -> 25, nothing on the page mentioned U.S. dollars. Now every occurrence is read with the unit
stated where it occurs; different stated units give NEEDS_INTERPRETATION (UNIT_REPEAT_CONFLICT) and the first match is never taken. A
narrowed pattern is the explicit choice. Preview and apply use the same importer, so they agree. Expected values:
evidence ye/EXPECTED/EXPECTED_UNIT_REPEAT.json (written before the implementation ran)."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import binding_view as BV, bindings as B, desk as K, practice as PR, tables as TB, thesis as T, watch_adapter as WA

URL = "https://fictional.invalid/zznr/q3.htm"


def proposal(pattern):
    return {"schema": B.SCHEMA, "entity": "ZZNR", "source_url": URL, "document_class": "FICTIONAL quarterly report", "metric": "FICTIONAL mapping of a reported figure", "unit": "CAD millions", "scale": "1",
            "currency": "CAD", "observation": "2026-09-30", "measure": "DURATION", "available_at": "2026-11-05T12:00:00Z", "target_thesis": "ZZNR-T1",
            "target_path": "obligations.0.schedule.2027", "case_as_of": "2026-12-31", "pattern": pattern}


BOTH = r"Capital commitments\s+(\d+)"
CAD_ONLY = r"Decommissioning payments — Capital commitments\s+(\d+)"
THOUSANDS_ONLY = r"Deferred charges\s+(\d,\d{3})"


class UnitRepeat(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = pathlib.Path(self.tmp.name)
        o = PR.init(t / "w"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"])
        src = self.root / PR.SRC; f = json.loads((src / "FETCH.json").read_text())           # only the first report (with both tables) is delivered
        f["documents"] = [x for x in f["documents"] if x["name"] != "zznr_q3_rev.htm"]; (src / "FETCH.json").write_text(json.dumps(f))
        shutil.move(str(src / "zznr_q3_rev.htm"), t / "zznr_q3_rev.htm")

    def tearDown(self):
        self.tmp.cleanup()

    def test_two_stated_units_are_never_one_cad_value(self):
        r = B.dry_run(self.d, proposal(BOTH)); p = r["predicted"]
        self.assertEqual(p["state"], "NEEDS_INTERPRETATION")                               # cb0937ea: COMPUTED_DRAFT, changed 100 -> 25
        self.assertEqual(p["reason_code"], "UNIT_REPEAT_CONFLICT"); self.assertIsNone(p["changed"])
        self.assertEqual([c["statement"] for c in p["unit_contexts"]], ["in millions of Canadian dollars", "in millions of U.S. dollars"])   # the statement phrase inside the caption
        self.assertEqual([(c["currency"], c["scale"]) for c in p["unit_contexts"]], [("CAD", 1000000), ("USD", 1000000)])
        self.assertIn("the first match is not taken", p["reason"])

    def test_page_names_both_units_in_english_and_french(self):
        form = dict(proposal(BOTH)); form.pop("schema")
        st_en, en = BV.post(self.d, "/review/binding/preview", form, "en", "x"); st_fr, fr = BV.post(self.d, "/review/binding/preview", form, "fr", "x")
        en, fr = en.decode() if isinstance(en, bytes) else en, fr.decode() if isinstance(fr, bytes) else fr
        self.assertEqual((st_en, st_fr), (200, 200))
        for page in (en, fr):
            self.assertIn('data-unit-repeat="UNIT_REPEAT_CONFLICT"', page); self.assertIn("in millions of U.S. dollars", page); self.assertIn("in millions of Canadian dollars", page)
            self.assertNotIn("data-changed-new", page)
        self.assertIn("La première correspondance n’est pas retenue", fr); self.assertNotIn("the first match is not taken", fr)
        self.assertIn("Unité déclarée :", fr)

    def test_narrowed_pattern_is_the_explicit_choice(self):
        p = B.dry_run(self.d, proposal(CAD_ONLY))["predicted"]
        self.assertEqual(p["state"], "COMPUTED_DRAFT"); self.assertNotIn("reason_code", p)
        self.assertEqual([(c["old"], c["new"]) for c in p["changed"]], [("100", "25")])

    def test_single_occurrence_under_another_scale(self):
        p = B.dry_run(self.d, proposal(THOUSANDS_ONLY))["predicted"]
        self.assertEqual((p["state"], p["reason_code"]), ("NEEDS_INTERPRETATION", "UNIT_STATED_DIFFERS")); self.assertIsNone(p["changed"])
        self.assertEqual(p["unit_contexts"][0]["statement"], "in thousands of Canadian dollars")

    def test_unchanged_single_unit_binding(self):
        p = B.dry_run(self.d, proposal(r"Cash flows from operating activities\s+(\d+)"))["predicted"]
        self.assertEqual(p["state"], "COMPUTED_DRAFT"); self.assertNotIn("reason_code", p)
        self.assertEqual([(c["old"], c["new"]) for c in p["changed"]], [("100", "115")])

    def test_apply_agrees_with_preview_and_writes_no_draft(self):
        r = B.dry_run(self.d, proposal(BOTH)); st = T.ThesisStore(self.d.root / "theses"); v0 = st.get("ZZNR-T1")["version"]
        a = B.apply_isolated(self.d, proposal(BOTH), r["preview_digest"])
        self.assertTrue(a["matches_preview"]); self.assertEqual(a["changed_theses"], [])
        self.assertEqual((a["outcome"]["state"], a["outcome"]["reason_code"]), ("NEEDS_INTERPRETATION", "UNIT_REPEAT_CONFLICT"))
        self.assertEqual(st.get("ZZNR-T1")["version"], v0)


class UnitInForce(unittest.TestCase):
    def test_nearest_statement_and_conflicting_statement(self):
        txt = "(in millions of Canadian dollars) A 1 (in thousands of U.S. dollars) B 2"
        s = TB.unit_statements_at(txt)
        self.assertEqual(TB.unit_in_force(s, txt.index("1"))["currency"], "CAD"); self.assertEqual(TB.unit_in_force(s, txt.index("2"))["scale"], 1000)
        self.assertIsNone(TB.unit_in_force(s, 0))
        w = "whole USD millions X 1"; self.assertTrue(TB.unit_in_force(TB.unit_statements_at(w), w.index("1"))["conflict"])       # two overlapping statements: a conflict, never one of them
        self.assertEqual(TB.unit_statements(txt), [{k: v for k, v in x.items() if k not in ("start", "end")} for x in s])

    def test_per_share_and_count_paths_are_not_checked(self):
        fd = {"path": "shares.baseline", "pattern": r"X\s+(\d+)", "unit": "CAD millions"}
        self.assertIsNone(WA.unit_context_problem(fd, "(in millions of Canadian dollars) X 1 (in millions of U.S. dollars) X 1"))

    def test_occurrence_without_statement_is_not_a_conflict(self):
        fd = {"path": "obligations.0.schedule.2027", "pattern": r"X\s+(\d+)", "unit": "CAD millions"}
        self.assertIsNone(WA.unit_context_problem(fd, "X 1 (in millions of Canadian dollars) X 1"))
        self.assertEqual(WA.unit_context_problem(fd, "X 1 (in millions of U.S. dollars) X 1")["reason_code"], "UNIT_STATED_DIFFERS")


if __name__ == "__main__":
    unittest.main()
