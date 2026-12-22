"""R03-45 zf — order s22 on dated events. Worker check (Claude). FICTIONAL statements; no real issuer.
Expected values: evidence zf/EXPECTED/EXPECTED_EVENT_CHRONOLOGY.json (expected_event_chronology.py, by hand, written first).
The engine outcomes already matched on d0a28e7c (recorded here as the order's exact cases). ZF-D07: the page then read
'Publication date unknown: nothing established' beside the document's own recorded publication time (12:00 to the minute against a
12:00:30 cutoff; a bare date on the cutoff's day; several recorded times on both sides of a date cutoff), contradicting itself and
hiding the 12:00 vs 12:00:30 uncertainty. Now each such document says why; the stored result is unchanged."""
import unittest

from v9.delta import dated_evidence as DE, events_view as EV

CUT = "2026-10-29T12:00:30Z"
EXPECTED = {"E1": "AVAILABILITY_UNKNOWN", "E2": "OBSERVED", "E3": "PUBLISHED_AFTER_CUTOFF", "E4": "AVAILABILITY_UNKNOWN", "E9": "OBSERVED", "E10": "AVAILABILITY_UNKNOWN",
            "E5": "NOT_EVIDENCED", "E6": "NOT_EVIDENCED", "E7": "TERMINATED", "E8": "CONFLICTING", "E11": "PUBLISHED_AFTER_CUTOFF"}


def st(role, pub, ev=None, sha="a" * 64, many=None):
    s = {"role": role, "quote": f"FICTIONAL {role}", "source": {"doc_sha256": sha, "published": pub}, "event_date": ev}
    if many:
        s["source"]["publications_recorded"] = many
    return s


def rec(cut, *ss):
    return {"schema": DE.SCHEMA, "type": "EVENT", "cutoff": cut, "statements": list(ss)}


CASES = {"E1": rec(CUT, st("COMPLETED", "2026-10-29T12:00Z", "2026-10-28")), "E2": rec(CUT, st("COMPLETED", "2026-10-29T12:00:29Z", "2026-10-28")),
         "E3": rec(CUT, st("COMPLETED", "2026-10-29T12:00:31Z", "2026-10-28")), "E4": rec(CUT, st("COMPLETED", "2026-10-29", "2026-10-28")),
         "E9": rec(CUT, st("COMPLETED", "2026-10-29T08:00:29-04:00", "2026-10-28")),
         "E10": rec(CUT, st("COMPLETED", None, "2026-10-28", many=["2026-10-29T12:00:00Z", "2026-10-29T12:01:00Z"])),
         "E5": rec("2026-12-31", st("ANNOUNCED", "2026-06-01", None, "b" * 64), st("PROPOSED_DATE", "2026-06-01", "2026-09-30", "b" * 64)),
         "E6": rec("2026-12-31", st("COMPLETED", "2026-06-01", "2026-09-30")), "E7": rec("2026-12-31", st("TERMINATED", "2026-11-01", "2026-11-01")),
         "E8": rec("2026-12-31", st("COMPLETED", "2026-10-01", "2026-09-30"), st("TERMINATED", "2026-11-01", "2026-11-01", "c" * 64)),
         "E11": rec("2026-10-29", st("ANNOUNCED", "2026-06-01", None, "b" * 64), st("COMPLETED", "2026-11-15", "2026-11-10"))}


class EventChronology(unittest.TestCase):
    def test_engine_outcomes_match_the_hand_table(self):
        self.assertEqual({k: DE.evaluate(r)["at_cutoff"]["outcome"] for k, r in CASES.items()}, EXPECTED)
        e5 = DE.evaluate(CASES["E5"])["at_cutoff"]; self.assertTrue(e5["proposed_date_passed"]); self.assertIsNone(e5["event_date"])   # a passed date is not completion
        e11 = DE.evaluate(CASES["E11"]); self.assertEqual(e11["all_documents"]["outcome"], "OBSERVED")                               # later evidence: a separate view
        self.assertEqual(e11["at_cutoff"]["outcome"], "PUBLISHED_AFTER_CUTOFF")                                                      # the original cutoff is kept

    def test_page_says_why_a_recorded_publication_is_not_established(self):
        date_cut = rec("2026-10-29", st("COMPLETED", None, "2026-10-28", many=["2026-10-29T20:00:00Z", "2026-10-30T01:00:00Z"]))   # reachable: project cutoffs are dates
        for key, r, code, en, fr in (("E1", CASES["E1"], "OVERLAP", "to the minute: 2026-10-29T12:00:00 to 2026-10-29T12:00:59 UTC) overlaps the cutoff 2026-10-29T12:00:30Z", "à la minute"),
                                     ("E4", CASES["E4"], "DATE_ONLY", "recorded as a date only (2026-10-29)", "n’est enregistrée que comme une date"),
                                     ("E10", CASES["E10"], "DISAGREE", "recorded publication times disagree", "divergent"),
                                     ("DATE-CUTOFF", date_cut, "DISAGREE", "some are before the cutoff 2026-10-29 and some are not", "certaines précèdent la date limite 2026-10-29")):
            at = DE.event_at(r, r["cutoff"]); self.assertEqual(at["outcome"], "AVAILABILITY_UNKNOWN", key)
            for lang, words in (("en", en), ("fr", fr)):
                h = EV.view_html(lang, r, at, "x")
                self.assertIn(f'data-use-why="{code}"', h, key); self.assertIn(words, h, (key, lang)); self.assertIn('data-why-read="RECORDED_NOT_ESTABLISHED"', h)
        h = EV.view_html("en", CASES["E2"], DE.event_at(CASES["E2"], CUT), "x"); self.assertNotIn("data-use-why", h)

    def test_stored_result_is_unchanged_by_the_reading(self):
        self.assertEqual(DE.evaluate(CASES["E1"])["at_cutoff"]["why"], "NO_PUBLICATION_DATE")                                      # stored code kept (digests unchanged)


if __name__ == "__main__":
    unittest.main()
