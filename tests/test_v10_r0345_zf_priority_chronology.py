"""R03-45 zf — order s22/s23: a research-priority candidate's availability is read as an instant against the case cutoff
(ZF-D01). Worker check (Claude), not independent. FICTIONAL s14 case (thesis_fixtures; USD millions).
Expected values: evidence zf/EXPECTED/EXPECTED_PRIORITY_CHRONO.json, written by expected_priority_chrono.py (hand UTC arithmetic, no
product import) before this test ran; copied here as literals.
On d0a28e7c the candidate time was compared with the cutoff as TEXT: '2026-12-31T20:00:00-05:00' (01:00Z on 1 Jan) was used at a
31 Dec cutoff, '2027-01-01T01:00:00+05:00' (20:00Z on 31 Dec) was blocked as 'after the cutoff', and 12:00 (minute precision) or a bare
date on an instant cutoff's day (12:00:30) was used as available — an unjustified clean status (order s22)."""
import copy
import unittest

from v9.delta import priority as P, thesis as T, thesis_fixtures as TF, workspace as w

EXPECTED = {  # id: (case cutoff, candidate available_at, AVAILABLE | AFTER | UNKNOWN)
    "neg-offset-after": ("2026-12-31", "2026-12-31T20:00:00-05:00", "AFTER"),
    "pos-offset-within": ("2026-12-31", "2027-01-01T01:00:00+05:00", "AVAILABLE"),
    "last-second": ("2026-12-31", "2026-12-31T23:59:59Z", "AVAILABLE"),
    "first-second-after": ("2026-12-31", "2027-01-01T00:00:00Z", "AFTER"),
    "bare-date-same-day-CHRONO03-unchanged": ("2026-12-31", "2026-12-31", "UNKNOWN"),     # R03-52 xr (L-CHRONO-CONSISTENCY): time unknown, owner rule G6 open
    "bare-date-next-day": ("2026-12-31", "2027-01-01", "AFTER"),
    "C17-minute-vs-12:00:30": ("2026-10-29T12:00:30Z", "2026-10-29T12:00Z", "UNKNOWN"),
    "date-vs-instant-same-day": ("2026-10-29T12:00:30Z", "2026-10-29", "UNKNOWN"),
    "one-second-before": ("2026-10-29T12:00:30Z", "2026-10-29T12:00:29Z", "AVAILABLE"),
    "one-second-after": ("2026-10-29T12:00:30Z", "2026-10-29T12:00:31Z", "AFTER"),
    "offset-one-second-after": ("2026-10-29T12:00:30Z", "2026-10-29T08:00:31-04:00", "AFTER"),
    "equivalent-offset-equal": ("2026-10-29T12:00:30Z", "2026-10-29T17:30:30+05:30", "AVAILABLE"),
}


def thesis_with(cutoff, available_at):
    c = TF.fixture_case(); c["as_of"] = cutoff[:10]; c["information_cutoff"] = cutoff
    s = TF.fixture_spec(c); s = copy.deepcopy(s)
    s["unknowns"][0]["candidates"][1]["available_at"] = available_at          # 'release 180' is documented by a later notice
    s.pop("spec_digest"); s["spec_digest"] = T.spec_digest(s)
    return s, c


def reading(a):
    q = next(q for q in a["questions"] if q["id"] == "U-release")
    if q["category"] != "STRUCTURAL_BLOCKER":
        return "AVAILABLE", q
    b = q["blockers"][0]
    assert b["kind"] == "CHRONOLOGY" and b["candidate"] == "r1", b
    return ("AFTER" if "is after the cutoff" in b["detail"] else "UNKNOWN" if "not established at or before" in b["detail"] else "?"), q


class PriorityChronology(unittest.TestCase):
    def test_each_case_reads_as_the_independent_expectation(self):
        got = {}
        for k, (cut, av, _exp) in EXPECTED.items():
            s, c = thesis_with(cut, av)
            got[k] = reading(P.analyse_thesis(s, c, thesis_id="FICT-T1", version=1))[0]
        self.assertEqual(got, {k: v[2] for k, v in EXPECTED.items()})

    def test_unknown_names_the_overlap_and_never_says_after(self):
        s, c = thesis_with("2026-10-29T12:00:30Z", "2026-10-29T12:00Z")
        _r, q = reading(P.analyse_thesis(s, c, thesis_id="FICT-T1", version=1))
        self.assertIn("2026-10-29T12:00:30Z", q["reason"]); self.assertNotIn("is after the cutoff", q["reason"])

    def test_a_correct_after_reading_keeps_its_stored_text(self):
        # the case that was right before keeps the same blocker text, so saved analyses of it still reproduce
        s, c = thesis_with("2026-12-31", "2027-01-01T00:00:00Z")
        _r, q = reading(P.analyse_thesis(s, c, thesis_id="FICT-T1", version=1))
        self.assertEqual(q["blockers"][0]["detail"], "available 2027-01-01T00:00:00Z is after the cutoff 2026-12-31T23:59:59Z")


if __name__ == "__main__":
    unittest.main()
