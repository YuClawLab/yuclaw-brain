"""R03-52 xr (L-CHRONO-CONSISTENCY, MASTER §6 / §9 G6.SAME-DAY-SOURCE): for one publication recorded as a DATE with no time, on the
cutoff's own day, the read-time surfaces used to disagree without saying so: source_chrono.eligibility and chronology.eligible answered
ELIGIBLE (a bare date read as its whole UTC day), srcrev.availability answered UNKNOWN (no zone stated: every zone). The owner rule
G6.SAME-DAY-SOURCE is NOT decided, so every read-time surface now takes the conservative time-unknown state (not shown as known at the
cutoff) and carries both readings with the owner rule named and decision null. Stored records are not rewritten.

Expected values are written by hand from the rule text (cutoff 2026-10-29; the iShares 'as of Oct 29, 2026' case), not from product output.
All data FICTIONAL."""
import unittest

from v9.delta import chronology as CH, events_view as EV, source_chrono as SC, srcrev as SR

CUT = "2026-10-29"


def known_sc(pub):
    return SC.eligibility(cutoff=CUT, published=pub)["state"] == "ELIGIBLE"


def known_sr(pub):
    p = {"utc": pub.replace("Z", "") + "Z", "precision": "SECOND"} if "T" in pub else {"date": pub}
    return SR.availability(p, {"date": CUT, "calendar": "UTC_END_OF_DAY"})["state"] == "AVAILABLE"


def fact(fid, day, observed=False):
    return {"fact_id": fid, "available_at": day + "T00:00:00Z", "source_id": "S-" + fid, "version": 1}


def known_ch(pub):
    srcs = [{"source_id": "S-F", "published_at_status": "OBSERVED" if "T" in pub and not pub.endswith("T00:00:00Z") else "UNKNOWN"}]
    f = {"fact_id": "F", "available_at": pub if "T" in pub else pub + "T00:00:00Z", "source_id": "S-F", "version": 1}
    return [x["fact_id"] for x in CH.eligible([f], CUT + "T23:59:59Z", srcs)] == ["F"]


class SameDayDateOnly(unittest.TestCase):
    def test_source_chrono_is_conservative_and_names_both_readings(self):
        r = SC.eligibility(cutoff=CUT, published=CUT)
        self.assertEqual(r["state"], "AVAILABILITY_UNKNOWN")
        self.assertEqual(r["reason"], "SAME_DAY_WITHOUT_TIME_PRECISION")
        self.assertEqual(r["owner_rule"], {"id": "G6.SAME-DAY-SOURCE", "decision": None, "applied": "TIME_UNKNOWN"})
        self.assertEqual(r["readings"], {"UTC_CALENDAR_DAY": "ELIGIBLE", "TIME_UNKNOWN": "AVAILABILITY_UNKNOWN"})

    def test_controls_unchanged(self):
        self.assertEqual(SC.eligibility(cutoff=CUT, published="2026-10-28")["state"], "ELIGIBLE")                  # day before
        self.assertEqual(SC.eligibility(cutoff=CUT, published="2026-10-30")["state"], "NOT_YET_PUBLIC")            # day after
        self.assertEqual(SC.eligibility(cutoff=CUT, published="2026-10-29T18:56:22Z")["state"], "ELIGIBLE")        # EDGAR acceptance instant
        r = SC.eligibility(cutoff=CUT, published="2026-10-28")
        self.assertNotIn("readings", r); self.assertNotIn("owner_rule", r)                                        # only where the answer depends on it
        self.assertEqual(SC.eligibility(cutoff="2026-10-29T12:00:00Z", published=CUT)["state"], "AVAILABILITY_UNKNOWN")   # unchanged rule

    def test_chronology_information_set_is_conservative(self):
        facts = [fact("A", "2026-10-28"), fact("B", "2026-10-29"), {"fact_id": "C", "available_at": "2026-10-29T18:56:22Z", "source_id": "S-C", "version": 1}]
        srcs = [{"source_id": "S-A"}, {"source_id": "S-B"}, {"source_id": "S-C", "published_at_status": "OBSERVED"}]
        self.assertEqual(sorted(f["fact_id"] for f in CH.eligible(facts, CUT + "T23:59:59Z", srcs)), ["A", "C"])
        d = CH.same_day_unknown(facts, CUT + "T23:59:59Z", srcs)
        self.assertEqual([x["fact_id"] for x in d], ["B"])
        self.assertEqual(d[0]["readings"], {"UTC_CALENDAR_DAY": "ELIGIBLE", "TIME_UNKNOWN": "NOT_ELIGIBLE"})
        self.assertEqual(d[0]["owner_rule"]["decision"], None)

    def test_three_surfaces_agree_on_known_at_cutoff(self):
        for pub, want in (("2026-10-28", True), ("2026-10-29", False), ("2026-10-30", False), ("2026-10-29T18:56:22Z", True), ("2026-10-30T00:00:01Z", False)):
            self.assertEqual((known_sc(pub), known_sr(pub), known_ch(pub)), (want, want, want), pub)

    def test_page_text_shows_both_readings_en_fr(self):
        r = {"use": "AVAILABILITY_UNKNOWN", "document_date": CUT}
        code, en = EV._unknown_why(r, CUT, "en"); code_fr, fr = EV._unknown_why(r, CUT, "fr")
        self.assertEqual((code, code_fr), ("DATE_ONLY_CUTOFF_DAY", "DATE_ONLY_CUTOFF_DAY"))
        for s in ("2026-10-29", "UTC calendar day", "G6.SAME-DAY-SOURCE", "not decided"):
            self.assertIn(s, en)
        for s in ("2026-10-29", "jour civil UTC", "G6.SAME-DAY-SOURCE", "non tranchée"):
            self.assertIn(s, fr)
        self.assertNotIn(" :", fr); self.assertNotIn("'", fr)
        # an instant cutoff on the same day keeps its earlier wording (it never depended on the owner rule)
        self.assertEqual(EV._unknown_why(r, "2026-10-29T12:00:00Z", "en")[0], "DATE_ONLY")


class AuditStatesItsReading(unittest.TestCase):
    """The case cutoff audit is stored inside comparison and package digests, so its result is unchanged; it now names the citations whose
    answer depends on owner rule G6 and states its reading in EN and FR."""
    def test_same_day_citations_and_note(self):
        case = {"information_cutoff": CUT, "a": {"available_at": CUT}, "b": {"available_at": "2026-10-28"}, "c": {"available_at": "2026-10-29T18:56:22Z"}}
        self.assertEqual(CH.case_cutoff_audit(case)["status"], "CLEAN")                                     # stored audit unchanged
        sd = CH.same_day_citations(case)
        self.assertEqual([(x["path"], x["readings"]["TIME_UNKNOWN"]) for x in sd], [("a", "NOT_ESTABLISHED_BEFORE")])
        en, fr = CH.same_day_note(sd, CUT, "en"), CH.same_day_note(sd, CUT, "fr")
        self.assertIn("1 citation(s)", en); self.assertIn("G6.SAME-DAY-SOURCE, not decided", en)
        self.assertIn("jour civil UTC", fr); self.assertIn("non tranchée", fr); self.assertNotIn(" ;", fr)
        self.assertEqual(CH.same_day_citations({"information_cutoff": "2026-10-29T12:00:00Z", "a": {"available_at": CUT}}), [])   # instant cutoff: audit already flags it
        self.assertEqual(CH.same_day_note([], CUT, "en"), "")


if __name__ == "__main__":
    unittest.main()
