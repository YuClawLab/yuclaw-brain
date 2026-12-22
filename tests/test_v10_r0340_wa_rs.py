"""R03-40 worker wa -- regression tests for the third internal review of the restart logic at d4e1cc23 (RS-01, RS-02, RS-03; one decision over
the whole history). Built from the reviewer's probes p01, p02, p04 and p06. FICTIONAL practice data in temp dirs only (worker check, not Codex,
not independent). Expected outcomes: run/v10/evidence_r0340_20261211T011000Z/wa/EXPECTED_RS.json (written before these tests). Each test
fails on d4e1cc23."""
import copy
import json
import os
import pathlib
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0336_units import case, inputs  # noqa: E402
from test_v10_r0340_wa_restart import RJ, Base, tree  # noqa: E402
from v9.delta import changes as CH, history_presence as HP, history_restart as HR, jsonl_tail as JT, research as R, rproject as P, thesis_view as TV, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402

SJ, TJ = "scenarios/scenarios*.jsonl", "theses/theses.jsonl"


class RS(Base):
    def acks(self, folder):
        return sorted(n for n in os.listdir(self.d.root / folder) if ".history-restart-" in n)

    def restart(self, label, scenarios=None):
        a = HR.assess(self.d.root, label, scenarios); self.assertEqual(a["state"], "LOST")
        return a, HR.restart(self.d.root, label, typed=label, digest=a["history"]["evidence_digest"], scenarios=scenarios)

    def two_kinds_scenarios(self):
        sc = self.d.store; c = case("USD units; shares"); v1 = sc.save(c, "s", inputs(), contract="legacy")
        with open(sc.path, "ab") as f:
            f.write(b'{"partial')
        sc.save(c, "other", inputs(op=3000000), contract="legacy"); sc.save(c, "s", inputs(op=2000000), scenario_id=v1["scenario_id"], contract="exact")
        sc.path.unlink(); return sc, c

    def test_s01_scenarios_two_kinds(self):
        sc, c = self.two_kinds_scenarios()
        e = self.refused("HISTORY_INCOMPLETE", w.ScenarioStore(self.d.root / "scenarios").records)
        self.assertEqual(e.history["journal"], SJ); self.assertEqual(sorted(x["kind"] for x in e.history["evidence"]), ["INTERRUPTED_COPY", "SELF"])
        self.refused("HISTORY_RESTART_UNKNOWN", HR.assess, self.d.root, "scenarios/scenarios.jsonl", sc)
        self.server()
        s, h = self.go("/history/restart?file=scenarios%2Fscenarios%2A.jsonl&lang=en"); self.assertEqual(s, 200, h[:300]); self.assertIn('data-restart-preview="LOST"', h)
        dg = re.search(r'name="digest" value="([0-9a-f]{64})"', h).group(1)
        s, h = self.go("/history/restart/confirm?lang=en", {"file": SJ, "typed": SJ, "digest": dg, "lang": "en"}); self.assertEqual(s, 200, h[:400]); self.assertIn("data-restart-done", h)
        self.assertEqual(self.acks("scenarios"), ["scenarios_all.jsonl.history-restart-1.json"])
        self.assertEqual(len(w.ScenarioStore(self.d.root / "scenarios").records()), 1); self.assertEqual(HR.assess(self.d.root, SJ, sc)["state"], "RESTARTED")   # only v2 (exact) survives

    def test_s02_legacy_save_after_restart(self):
        sc = self.d.store; c = case("USD units; shares"); v1 = sc.save(c, "s", inputs(), contract="legacy")
        sc.save(c, "s", inputs(op=2000000), scenario_id=v1["scenario_id"], contract="exact"); sc.path.unlink()
        _, rec = self.restart(SJ, sc); self.assertEqual([k[:2] for k in rec["evidence"]], [["SELF", SJ]])
        sc.save(c, "t", inputs()); sc.save(c, "u", inputs(op=5000000), contract="legacy")
        self.assertEqual(len(w.ScenarioStore(self.d.root / "scenarios").records()), 3); self.assertEqual(HR.assess(self.d.root, SJ, sc)["state"], "RESTARTED")

    # R03-52 xr (ENG-R0352-08): research histories are now saved as research-record/2, whose head (review/research.head.json) is one more
    # piece of evidence of the lost records ("HEAD") wherever an earlier copy is put back or the file is emptied; the rest is unchanged.
    def test_s03_research_two_stages(self):
        rs = R.ResearchStore(self.d.root); P.create(self.d, name="p", question="q"); first = rs.path.read_bytes(); r2 = P.create(self.d, name="p2", question="q2")
        with open(rs.path, "ab") as f:
            f.write(b'{"partial')
        P.create(self.d, name="p3", question="q3")
        (self.d.root / "review/content_decisions.jsonl").write_text(json.dumps({"item": r2["id"], "revision": 1, "fictional": True}) + "\n"); rs.path.write_bytes(first)
        a, _ = self.restart(RJ); self.assertEqual(sorted(e["kind"] for e in a["history"]["evidence"]), ["HEAD", "INTERRUPTED_COPY", "REFERENCE"])
        self.assertEqual(HR.assess(self.d.root, RJ)["state"], "RESTARTED"); self.assertEqual([r["name"] for r in R.ResearchStore(self.d.root).records("PROJECT")], ["p"])
        self.assertEqual(self.acks("review"), ["research.jsonl.history-restart-1.json"])

    def test_s04_thesis_two_stages(self):
        st = TV.store_for(self.d); v1 = st.get("ZZNR-T1"); c2 = copy.deepcopy(st.case(v1["spec"]["case"]["digest"])); c2["version"] = 2
        CH.intake(self.d.root, "ZZNR-T1", c2, note="fictional")
        with open(st.path, "ab") as f:
            f.write(b'{"partial')
        JT.seal(st.path); st.path.write_bytes(b"")
        a, _ = self.restart(TJ); self.assertEqual(sorted(e["kind"] for e in a["history"]["evidence"]), ["INTERRUPTED_COPY", "REFERENCE"])
        self.assertEqual(TV.store_for(self.d).records(), []); self.assertEqual(HR.assess(self.d.root, TJ)["state"], "RESTARTED")

    def test_s05_truncated_after_restart(self):
        rs = R.ResearchStore(self.d.root); P.create(self.d, name="p", question="q"); first = rs.path.read_bytes(); r2 = P.create(self.d, name="p2", question="q2")
        (self.d.root / "review/content_decisions.jsonl").write_text(json.dumps({"item": r2["id"], "revision": 1, "fictional": True}) + "\n"); rs.path.write_bytes(first)
        self.restart(RJ); P.create(self.d, name="after", question="q"); rs.path.write_bytes(b"")
        self.refused("HISTORY_INCOMPLETE", R.ResearchStore(self.d.root).records)
        a, _ = self.restart(RJ); self.assertEqual(sorted(e["kind"] for e in a["history"]["evidence"]), ["HEAD", "REFERENCE", "RESTART"])
        self.assertEqual(R.ResearchStore(self.d.root).records(), []); self.assertEqual(self.acks("review"), ["research.jsonl.history-restart-1.json", "research.jsonl.history-restart-2.json"])

    def test_s06_impossible_no_form(self):
        self.lose_research(); self.server(); dg = HR.assess(self.d.root, RJ)["history"]["evidence_digest"]; before = tree(self.ws)
        with mock.patch.object(HP, "continues", lambda pr, p: False):
            for lang, word in (("en", "cannot be restarted here"), ("fr", "ne peut pas être repris ici")):
                s, h = self.go(f"/history/restart?file=review%2Fresearch.jsonl&lang={lang}"); self.assertEqual(s, 409, h[:300])
                self.assertIn('data-refusal="HISTORY_RESTART_IMPOSSIBLE"', h); self.assertIn(word, h); self.assertNotIn('name="digest"', h); self.assertIn('data-next-action="HISTORY_RESTART_IMPOSSIBLE"', h)
            s, h = self.go("/history/restart/confirm?lang=en", {"file": RJ, "typed": RJ, "digest": dg, "lang": "en"}); self.assertEqual(s, 409); self.assertNotIn("data-restart-done", h)
        self.assertEqual(tree(self.ws), before)

    def test_s07_one_decision(self):
        rs = R.ResearchStore(self.d.root); P.create(self.d, name="p", question="q"); first = rs.path.read_bytes(); r2 = P.create(self.d, name="p2", question="q2")
        with open(rs.path, "ab") as f:
            f.write(b'{"partial')
        P.create(self.d, name="p3", question="q3")
        (self.d.root / "review/content_decisions.jsonl").write_text(json.dumps({"item": r2["id"], "revision": 1, "fictional": True}) + "\n"); rs.path.write_bytes(first)
        for fn in (R.ResearchStore(self.d.root).records, lambda: JT.lines(rs.path)):
            with self.assertRaises(DeltaRefusal) as cm:
                fn()
            self.assertEqual(cm.exception.history["evidence_keys"], HP.history_of(HP.evaluate(rs.path))["evidence_keys"])
            self.assertEqual(sorted(e["kind"] for e in cm.exception.history["evidence"]), ["HEAD", "INTERRUPTED_COPY", "REFERENCE"])


if __name__ == "__main__":
    unittest.main()
