"""R03-42 wc (A01.04): one exact reading of recorded times for every cutoff comparison. Expected values were written before the fix
(evidence_r0342_*/wc/EXPECTED/CHRONOLOGY_EXPECTED.json, SRCREV_INSTANT_EXPECTED.json) by a script that does not import the product.
R0342-WC-CHRONO-01: text comparison put '23:59:59.5Z' before '23:59:59Z' and compared offsets by local wall-clock text.
R0342-WC-CHRONO-02: Python 3.10 raised ValueError on a 1- or 2-digit fraction in the revision rule.
R0342-WC-INTAKE-01: prep add-document stored any text starting with a date as an OBSERVED publication time. All data FICTIONAL."""
import json
import pathlib
import tempfile
import unittest

from v9.delta import chronology as CH, dated_evidence as DE, desk as K, events_view as EV, prep as PRP, rproject as P, source_chrono as SC, srcindex as SI, srcrev as SR
from v9.delta.contracts import DeltaRefusal

# R03-52 xr (L-CHRONO-CONSISTENCY): a bare date on a bare-date cutoff's day was ELIGIBLE (UTC calendar day) while srcrev said UNKNOWN; owner
# rule G6.SAME-DAY-SOURCE is open, so the read-time answer is now AVAILABILITY_UNKNOWN with both readings (tests/test_v10_r0352_xr_chrono.py).
CASES = [("2026-10-29T23:59:59Z", "2026-10-29T23:59:59.5Z", "NOT_YET_PUBLIC"), ("2026-10-29T23:59:59Z", "2026-10-29T23:59:58.999Z", "ELIGIBLE"),
         ("2026-10-29T23:59:59Z", "2026-10-29T23:59:59.000Z", "ELIGIBLE"), ("2026-10-29T23:00:00Z", "2026-10-29T20:00:00-05:00", "NOT_YET_PUBLIC"),
         ("2026-10-29", "2026-10-29T20:00:00-05:00", "NOT_YET_PUBLIC"), ("2026-10-30T00:30:00Z", "2026-10-29T20:00:00-05:00", "NOT_YET_PUBLIC"),
         ("2026-10-29T12:00:00Z", "2026-10-30T01:00:00+14:00", "ELIGIBLE"), ("2026-10-29T12:00:00Z", "2026-10-29", "AVAILABILITY_UNKNOWN"),
         ("2026-10-29", "2026-10-29", "AVAILABILITY_UNKNOWN"), ("2026-10-29", "2026-10-30", "NOT_YET_PUBLIC"), ("2026-10-29", "2026-10-30T00:00:00Z", "NOT_YET_PUBLIC"),
         ("2026-10-29", "2026-10-29T23:59:59Z", "ELIGIBLE"), ("2026-10-29", "2026-10-29T23:59:59.999Z", "ELIGIBLE"), ("2026-10-29", None, "AVAILABILITY_UNKNOWN"),
         ("2026-10-29T19:00:00-05:00", "2026-10-29T23:30:00Z", "ELIGIBLE"), ("2026-10-29", "2026-10-28junk", "AVAILABILITY_UNKNOWN"),
         ("2026-10-29T12:00:00Z", "2026-10-29T12:00Z", "AVAILABILITY_UNKNOWN"),     # a minute-precision time is the whole minute (srcrev's rule)
         ("2026-10-29T12:00:00Z", "2026-10-29T11:59Z", "ELIGIBLE"), ("2026-10-29T23:59:59Z", "2026-10-29T23:59:59.0000001Z", "NOT_YET_PUBLIC")]


class Eligibility(unittest.TestCase):
    def test_exact_instants(self):
        for cut, pub, exp in CASES:
            with self.subTest(cutoff=cut, published=pub):
                self.assertEqual(SC.eligibility(cutoff=cut, published=pub)["state"], exp)

    def test_unreadable_is_never_a_date(self):
        r = SC.eligibility(cutoff="2026-10-29", published="2026-10-28junk"); self.assertEqual((r["state"], r["reason"]), ("AVAILABILITY_UNKNOWN", "UNREADABLE_PUBLICATION_TIME"))
        self.assertEqual(SC.eligibility(cutoff="2026-10-29", published="2026-02-30")["state"], "AVAILABILITY_UNKNOWN")

    def test_stated_date_precision_keeps_the_date_reading(self):
        self.assertEqual(SC.eligibility(cutoff="2026-10-29T12:00:00Z", published="2026-10-29T00:00:00Z", precision="DATE")["state"], "AVAILABILITY_UNKNOWN")

    def test_case_cutoff_audit(self):
        a = lambda c, ts: CH.case_cutoff_audit(dict(c, cites=[{"available_at": ts, "fact_id": "f"}]))["status"]   # noqa: E731
        self.assertEqual(a({"information_cutoff": "2026-10-29T23:59:59Z"}, "2026-10-29T23:59:59.5Z"), "CITES_AFTER_CUTOFF")
        self.assertEqual(a({"information_cutoff": "2026-10-29T23:59:59Z"}, "2026-10-29T23:59:59Z"), "CLEAN")
        self.assertEqual(a({"as_of": "2026-10-29"}, "2026-10-29T23:59:59.25Z"), "CLEAN")
        self.assertEqual(a({"as_of": "2026-10-29"}, "2026-10-30T00:00:00Z"), "CITES_AFTER_CUTOFF")

    def test_revision_rule_reads_fractions_on_every_python(self):
        for pub, cut, exp in (("2026-10-29T23:59:59.5Z", {"utc": "2026-10-29T23:59:59Z"}, "UNAVAILABLE"), ("2026-10-29T23:59:59.5Z", {"date": "2026-10-29", "calendar": "UTC_END_OF_DAY"}, "AVAILABLE"),
                              ("2026-10-29T20:00:00.25-05:00", {"date": "2026-10-29", "calendar": "UTC_END_OF_DAY"}, "UNAVAILABLE")):
            with self.subTest(pub=pub):
                self.assertEqual(SR.availability(SR._publication_of(pub), cut)["state"], exp)
        self.assertEqual(SR.instant("2026-10-29T20:00:00.5-05:00")["utc"], "2026-10-30T01:00:00Z")
        with self.assertRaises(DeltaRefusal):
            SR.instant("2026-02-30T12:00:00Z")


class EventAndIntake(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.t = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _doc(self, ws, name, text, published):
        f = self.t / f"{name}.html"; f.write_text(f"<html><body><p>{text}</p></body></html>", encoding="utf-8")
        return PRP.add_document(ws, f, ticker="ZED", name="Zed Co (FICTIONAL)", url=f"fictional:wc/{name}", published=published, retrieved="2026-12-01T00:00:00Z", title=f"FICTIONAL {name}", form="FICTIONAL")["sha256"]

    def test_completion_published_next_utc_day_does_not_settle_the_cutoff(self):
        ws = self.t / "ws"; PRP.init(ws, label="wc (fictional)")
        a = self._doc(ws, "ann", "FICTIONAL. Zed Co announces the sale of its mine.", "2026-10-01")
        b = self._doc(ws, "done", "FICTIONAL. The sale of the mine was completed on October 20, 2026.", "2026-10-29T20:00:00-05:00")
        d = K.Desk(ws / "desk"); pj = P.create(d, name="wc (fictional)", question="Did the sale close?", cutoff="2026-10-29")
        q = {"pid": pj["id"], "kind": "EVENT", "subject": "Zed Co (FICTIONAL)", "title": "Mine sale", "role_1": "ANNOUNCED", "doc_1": a, "quote_1": "FICTIONAL. Zed Co announces the sale of its mine.",
             "role_2": "COMPLETED", "doc_2": b, "quote_2": "The sale of the mine was completed on October 20, 2026.", "date_2": "2026-10-20"}
        r = DE.evaluate(EV.build(d, {k: [v] for k, v in q.items()}, "2026-10-29"))
        self.assertEqual((r["at_cutoff"]["outcome"], r["at_cutoff"]["event_date"]), ("PUBLISHED_AFTER_CUTOFF", None))
        self.assertEqual((r["all_documents"]["outcome"], r["all_documents"]["event_date"]), ("OBSERVED", "2026-10-20"))
        self.assertEqual(r["at_cutoff"]["statements"][1]["document_date"], "2026-10-30T01:00:00Z")

    def test_intake_publication_text(self):
        ws = self.t / "in"; PRP.init(ws, label="wc (fictional)"); before = sorted(p.name for p in (ws / PRP.SRC).iterdir())
        for bad in ("2026-10-29junk", "2026-02-30", "2026-10-29T20:00:00", "2026-10-29T25:00:00Z"):
            with self.subTest(bad=bad), self.assertRaises(DeltaRefusal) as c:
                self._doc(ws, "bad", f"FICTIONAL {bad}", bad)
            self.assertEqual(c.exception.code, "PREPARATION_INPUT")
        self.assertEqual(sorted(p.name for p in (ws / PRP.SRC).iterdir()), before)                       # nothing was written
        sha = self._doc(ws, "off", "FICTIONAL offset", "2026-10-29T20:00:00.25-05:00")
        pub = SI.load(ws / "desk")["documents"][sha]["publication"][0]
        self.assertEqual((pub["published_at"], pub["published_at_original"]), ("2026-10-30T01:00:00.25Z", "2026-10-29T20:00:00.25-05:00"))
        sha = self._doc(ws, "day", "FICTIONAL day", "2026-10-29"); pub = SI.load(ws / "desk")["documents"][sha]["publication"][0]
        self.assertEqual((pub["published_at"], "published_at_original" in pub), ("2026-10-29", False))
        sha = self._doc(ws, "z", "FICTIONAL z", "2026-10-29T20:00Z"); pub = SI.load(ws / "desk")["documents"][sha]["publication"][0]
        self.assertEqual(pub["published_at"], "2026-10-29T20:00Z")


if __name__ == "__main__":
    unittest.main()
