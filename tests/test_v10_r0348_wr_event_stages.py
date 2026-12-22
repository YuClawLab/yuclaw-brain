"""R03-48 wr (R0348-WR-CHRONO-STAGE-01, order s26 'represent missing evidence at the correct stage'): the dated-event summary named the
outcome, proposed dates and announcement but never the pricing, so an event announced AND priced (not closed) read exactly like an event
only announced ('Not evidenced'), and the page never said at which stage the evidence stops. Now a read-time 'Stages' row lists each stage
with its dates and names the first stage without evidence; the stored result and its digest are unchanged. worker check (Claude);
FICTIONAL records only; expected values written by hand."""
import re
import unittest

from v9.delta import dated_evidence as DE, events_view as EV


def stmt(role, pub, quote, date=None, sha="a"):
    return {"role": role, "value": None, "event_date": date, "quote": quote, "replaces": None,
            "source": {"doc_sha256": sha * 64, "url": None, "title": f"FICTIONAL {role}", "form": "FICTIONAL", "published": pub, "fictional": True}}


def rec(*ss, cutoff="2026-12-01"):
    return {"schema": DE.SCHEMA, "type": "EVENT", "subject": "ZZQ", "title": "FICTIONAL offering", "cutoff": cutoff, "statements": list(ss)}


ANN = stmt("ANNOUNCED", "2026-11-16", "FICTIONAL ZZQ announces a proposed offering", sha="a")
PRC = stmt("PRICED", "2026-11-18", "FICTIONAL ZZQ priced the offering on 2026-11-18", "2026-11-18", sha="b")
CLS = stmt("COMPLETED", "2026-11-25", "FICTIONAL ZZQ closed the offering on 2026-11-25", "2026-11-25", sha="c")
LATE = stmt("COMPLETED", "2026-12-05", "FICTIONAL ZZQ closed the offering on 2026-12-04", "2026-12-04", sha="d")


def txt(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


class Stages(unittest.TestCase):
    def test_announced_and_priced_stops_at_completion(self):
        at = DE.evaluate(rec(ANN, PRC))["at_cutoff"]
        st = DE.stages(at)
        self.assertEqual([(s["stage"], s["state"], s["dates"]) for s in st["stages"]],
                         [("ANNOUNCED", "EVIDENCED", ["2026-11-16"]), ("PRICED", "EVIDENCED", ["2026-11-18"]), ("OUTCOME", "NOT_EVIDENCED", [])])
        self.assertEqual(st["first_missing"], "OUTCOME")

    def test_announced_only_differs_from_priced(self):
        a, b = DE.stages(DE.evaluate(rec(ANN))["at_cutoff"]), DE.stages(DE.evaluate(rec(ANN, PRC))["at_cutoff"])
        self.assertEqual([s["state"] for s in a["stages"]], ["EVIDENCED", "NOT_EVIDENCED", "NOT_EVIDENCED"])
        self.assertNotEqual(a["stages"], b["stages"])

    def test_completed_has_no_missing_stage_and_later_closing_stays_out(self):
        self.assertIsNone(DE.stages(DE.evaluate(rec(ANN, PRC, CLS))["at_cutoff"])["first_missing"])
        at = DE.evaluate(rec(ANN, PRC, LATE))["at_cutoff"]                     # the closing document is published after the cutoff
        self.assertEqual((at["outcome"], DE.stages(at)["first_missing"]), ("PUBLISHED_AFTER_CUTOFF", "OUTCOME"))

    def test_page_shows_pricing_and_missing_stage_en_fr(self):
        r = rec(ANN, PRC); res = DE.evaluate(r)
        en, fr = txt(EV.result_html("en", r, res)), txt(EV.result_html("fr", r, res))
        self.assertIn("Stages announced 2026-11-16 · priced 2026-11-18 · completed, exercised or expired: no document — the evidence stops here", en)   # absent on 30f57341
        self.assertIn("Étapes annoncé 2026-11-16 · prix fixé 2026-11-18 · réalisé, exercé ou expiré : aucun document — la preuve s’arrête ici", fr.replace(" ", " "))

    def test_stored_result_and_digest_unchanged(self):
        r = rec(ANN, PRC); res = DE.evaluate(r)
        self.assertNotIn("stages", res["at_cutoff"]); self.assertEqual(res["result_digest"], DE.evaluate(r)["result_digest"])


if __name__ == "__main__":
    unittest.main()
