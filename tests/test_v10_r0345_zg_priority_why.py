"""R03-45 zg (ZG-D01, lead request after zf ZF-D01): a saved research-priority draft whose replay now reads NOT_REPRODUCED said only
"Recomputed: differs from when saved." and still showed the old reading as if current — no reason, no next action. It now says why
(the same saved inputs read differently by this version; the saved draft is unchanged), names each question whose reading changed
with its reading when saved and now, and links to the current analysis. EN/FR. Worker check (Claude), not independent.
The saved record is the byte-exact body written by the installed R03-44C build (tests/fixtures/r0345_zg; FICTIONAL thesis_fixtures
case FICT-P1: candidate available 2027-01-01T01:00:00+05:00 = 2026-12-31T20:00Z, inside the 2026-12-31 cutoff, recorded by R03-44C as
'after the cutoff' because the times were compared as text). Expected reading: evidence zg/EXPECTED/EXPECTED_ZG_PRIORITY_WHY.json."""
import copy
import html
import json
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, practice as PR, priority as P, priority_view as PV, research as R, thesis as T, thesis_fixtures as TF, thesis_view as TV

FIX = json.loads((pathlib.Path(__file__).parent / "fixtures/r0345_zg/priority_saved_by_r0344c.json").read_text(encoding="utf-8"))


def text(b):
    h = b.decode("utf-8") if isinstance(b, bytes) else b
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


class PriorityNotReproducedSaysWhy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.desk = K.Desk(o["desk"])
        c = TF.fixture_case(); c["as_of"] = "2026-12-31"; c["information_cutoff"] = "2026-12-31"
        s = copy.deepcopy(TF.fixture_spec(c)); s["unknowns"][0]["candidates"][1]["available_at"] = "2027-01-01T01:00:00+05:00"
        s.pop("spec_digest"); s["spec_digest"] = T.spec_digest(s)
        st = TV.store_for(self.desk); st.save_case(c); st.save(s, thesis_id="FICT-P1", note="FICTIONAL R03-45 zg")
        self.assertEqual(FIX["body"]["thesis"]["spec_digest"], s["spec_digest"])          # the same question the older build analysed
        self.rid = R.ResearchStore(self.desk.root).save("PRIORITY", FIX["body"], name="FICT-P1 v1 evidence priority")["id"]
        self.spec, self.case = s, c

    def tearDown(self):
        self.tmp.cleanup()

    def page(self, lang):
        return text(PV.v_priority(self.desk, lang, "FICT", {"id": [self.rid], "company": ["FICT"]}))

    def test_replay_is_not_reproduced_and_names_the_changed_question(self):
        rp = P.replay(self.spec, self.case, FIX["body"])
        self.assertEqual(rp["status"], "NOT_REPRODUCED")
        self.assertEqual([d["id"] for d in rp["differences"]], ["U-release"])
        d = rp["differences"][0]
        self.assertEqual(d["saved"]["category"], "STRUCTURAL_BLOCKER"); self.assertNotEqual(d["now"]["category"], "STRUCTURAL_BLOCKER")
        self.assertIn("is after the cutoff", d["saved"]["blockers"][0]["detail"]); self.assertEqual(d["now"]["blockers"], [])

    def test_page_says_why_en(self):
        t = self.page("en")
        self.assertIn("Recomputed: differs from when saved.", t)
        self.assertIn("Why it differs: the same saved inputs, recalculated by this version, give a different reading", t)
        self.assertIn("Nothing was changed: this saved draft is kept exactly as recorded", t)
        self.assertRegex(t, r"What project release is contractually eligible at the payment date\? — when saved: Blocks a valid computation \(available 2027-01-01T01:00:00\+05:00 is after the cutoff 2026-12-31T23:59:59Z\); now: Can change the answer")
        self.assertNotIn("Is the extra fee zero or five? — when saved", t)
        self.assertIn("Open the current analysis", t)
        h = PV.v_priority(self.desk, "en", "FICT", {"id": [self.rid], "company": ["FICT"]}).decode()
        self.assertIn('href="/thesis/priority?company=FICT&amp;tid=FICT-P1&amp;v=1&amp;lang=en"', h)

    def test_page_says_why_fr(self):
        t = self.page("fr")
        self.assertIn("Recalculé : diffère de l’enregistrement.", t.replace(" :", " :")) if "Recalculé :" in t else self.assertIn("Recalculé : diffère", t)
        self.assertIn("Pourquoi cela diffère : les mêmes données enregistrées, recalculées par cette version, donnent une lecture différente", t)
        self.assertIn("Rien n’a été modifié : ce brouillon enregistré est conservé tel quel", t)
        self.assertRegex(t, "— à l’enregistrement : Empêche un calcul valide .* ; maintenant : Peut changer la réponse")
        self.assertIn("Ouvrir l’analyse actuelle", t)

    def test_a_reproduced_draft_shows_no_why_block(self):
        r = PV.save_post(self.desk, {"company": "FICT", "tid": "FICT-P1", "v": "1"})
        t = text(PV.v_priority(self.desk, "en", "FICT", {"id": [r["id"]], "company": ["FICT"]}))
        self.assertIn("Recomputed: the same as when saved.", t); self.assertNotIn("Why it differs", t)


if __name__ == "__main__":
    unittest.main()
