"""R03-43 xa (order §04 IR42-02/03/09, §07): evidence timing. Worker check (Claude), not independent. FICTIONAL data only.
IR42-09: the importer (watch_adapter) and its dry-run preview (bindings) decided 'new disclosure vs correction' by TEXT order of the
availability and the case cutoff: an availability inside a bare-date cutoff's day ('2026-10-29T12:00:00Z' vs '2026-10-29') read as a new
disclosure, and one after an instant cutoff written with an offset ('2026-10-29T08:00:01-04:00' = 12:00:01Z vs '2026-10-29T12:00:00Z') read
as a correction. Both now use source_chrono instants (the R0342-WC-CHRONO-01 rule); an overlap is named NOT_ESTABLISHED_BEFORE and treated
as new information (never a correction of the earlier set). A correction keeps the case cutoff (it was moved to the availability text)."""
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from v9.delta import binding_view as BV, changes as C, chronology as CH, notebook as N, source_chrono as SC, thesis as T, watch_adapter as WA, workspace as w  # noqa: E402

NB = " "


class ImporterRevisionKind(unittest.TestCase):
    CASES = [  # (availability, case cutoff, relation, revision kind) — expected written by hand before the run
        ("2026-10-29T12:00:00Z", "2026-10-29", "WITHIN_CUTOFF", "SOURCE_CORRECTION"),          # text order said NEW_DISCLOSURE
        ("2026-10-29T23:59:59Z", "2026-10-29", "WITHIN_CUTOFF", "SOURCE_CORRECTION"),
        ("2026-10-29T08:00:00+14:00", "2026-10-29", "WITHIN_CUTOFF", "SOURCE_CORRECTION"),     # 2026-10-28T18:00Z
        ("2026-10-29T20:00:00-05:00", "2026-10-29", "AFTER_CUTOFF", "NEW_DISCLOSURE"),         # 2026-10-30T01:00Z
        ("2026-10-30T00:00:00Z", "2026-10-29", "AFTER_CUTOFF", "NEW_DISCLOSURE"),
        ("2026-10-29T08:00:01-04:00", "2026-10-29T12:00:00Z", "AFTER_CUTOFF", "NEW_DISCLOSURE"),  # text order said SOURCE_CORRECTION
        ("2026-10-29T08:00:00-04:00", "2026-10-29T12:00:00Z", "WITHIN_CUTOFF", "SOURCE_CORRECTION"),
        ("2026-10-29", "2026-10-29T12:00:00Z", "NOT_ESTABLISHED_BEFORE", "NEW_DISCLOSURE"),     # bare date on an instant cutoff's day: overlap
        ("2026-10-29T12:00Z", "2026-10-29T12:00:30Z", "NOT_ESTABLISHED_BEFORE", "NEW_DISCLOSURE"),  # minute precision against seconds (IR42-02)
        ("2026-10-28", "2026-10-29T12:00:00Z", "WITHIN_CUTOFF", "SOURCE_CORRECTION"),
        ("2026-10-29", "2026-10-29", "WITHIN_CUTOFF", "SOURCE_CORRECTION"),
        ("not a time", "2026-10-29", "UNREADABLE", "NEW_DISCLOSURE"),                           # unreadable: text order kept ('n' > '2')
    ]

    def test_relation_and_kind(self):
        for av, cut, rel, kind in self.CASES:
            self.assertEqual(WA.cutoff_relation(av, cut), rel, (av, cut))
            self.assertEqual(WA.revision_kind(av, {"information_cutoff": cut}), kind, (av, cut))

    def test_agrees_with_eligibility_and_the_audit(self):
        """One rule: a correction only when eligibility() says ELIGIBLE and the cutoff audit is CLEAN for the same pair."""
        for av, cut, rel, kind in self.CASES[:-1]:
            e = SC.eligibility(cutoff=cut, published=av)["state"]; a = CH.case_cutoff_audit({"information_cutoff": cut, "x": {"available_at": av}})["status"]
            r_ = SC.eligibility(cutoff=cut, published=av)                    # R03-52 xr: for a bare date on a bare-date cutoff's day the audit
            e = "ELIGIBLE" if (r_.get("readings") or {}).get("UTC_CALENDAR_DAY") == "ELIGIBLE" else e   # (stored in digests) keeps the UTC-day reading that eligibility() names
            self.assertEqual(kind == "SOURCE_CORRECTION", e == "ELIGIBLE", (av, cut, e)); self.assertEqual(kind == "SOURCE_CORRECTION", a == "CLEAN", (av, cut, a))

    def test_cutoff_order_for_change_cards(self):
        self.assertTrue(SC.cutoff_later("2026-10-29T08:00:01-04:00", "2026-10-29T12:00:00Z"))        # text order: False
        self.assertFalse(SC.cutoff_later("2026-10-29T12:00:00Z", "2026-10-29"))                     # inside the bare-date day
        self.assertTrue(SC.cutoff_later("2026-10-30", "2026-10-29T23:59:59Z"))
        self.assertFalse(SC.cutoff_later("2026-10-29T23:59:59.5Z", "2026-10-29"))
        self.assertTrue(SC.cutoff_later("2026-10-29T23:59:59.5Z", "2026-10-29T23:59:59Z"))
        self.assertIsNone(SC.cutoff_later("x", "2026-10-29"))
        self.assertTrue(C._cutoff_later("2026-10-29T08:00:01-04:00", "2026-10-29T12:00:00Z")); self.assertTrue(C._cutoff_later("b", "a"))


class DryRunNote(unittest.TestCase):
    def note(self, av, cut, lang):
        rel = WA.cutoff_relation(av, cut)
        r = {"checks": [{"check": "chronology", "cutoff": cut, "available_at": av, "after_cutoff": WA.revision_kind(av, {"information_cutoff": cut}) == "NEW_DISCLOSURE", "relation": rel}]}
        return BV._chronology_note(r, lang)

    def test_three_relations_en_fr(self):
        self.assertIn('data-chronology="WITHIN_CUTOFF"', self.note("2026-10-29T12:00:00Z", "2026-10-29", "en"))
        self.assertIn('data-chronology="AFTER_CUTOFF"', self.note("2026-10-29T08:00:01-04:00", "2026-10-29T12:00:00Z", "en"))
        for lang, w in (("en", "overlaps that cutoff"), ("fr", "chevauche cette date limite")):
            h = self.note("2026-10-29", "2026-10-29T12:00:00Z", lang)
            self.assertIn('data-chronology="NOT_ESTABLISHED_BEFORE"', h); self.assertIn(w, h)
        fr = self.note("2026-10-29", "2026-10-29T12:00:00Z", "fr").replace("&#x27;", "'")
        self.assertNotIn(" :", fr); self.assertNotIn("'", fr.split(">", 1)[1])


class MinutePrecision(unittest.TestCase):                                                          # IR42-02 (C17)
    def test_known_late_and_insufficient_precision_stay_distinct(self):
        cut = "2026-10-29T12:00:30Z"
        rows = {av: (SC.eligibility(cutoff=cut, published=av)["state"], CH.case_cutoff_audit({"information_cutoff": cut, "x": {"available_at": av}})["status"],
                     CH.violation_relations({"information_cutoff": cut, "x": {"available_at": av}}).get("x"))
                for av in ("2026-10-29T12:00Z", "2026-10-29", "2026-10-29T12:01Z", "2026-10-29T11:59Z", "2026-10-29T12:00:30Z")}
        self.assertEqual(rows["2026-10-29T12:00Z"], ("AVAILABILITY_UNKNOWN", "CITES_AFTER_CUTOFF", "NOT_ESTABLISHED_BEFORE"))
        self.assertEqual(rows["2026-10-29"], ("AVAILABILITY_UNKNOWN", "CITES_AFTER_CUTOFF", "NOT_ESTABLISHED_BEFORE"))
        self.assertEqual(rows["2026-10-29T12:01Z"], ("NOT_YET_PUBLIC", "CITES_AFTER_CUTOFF", "AFTER_CUTOFF"))
        self.assertEqual(rows["2026-10-29T11:59Z"], ("ELIGIBLE", "CLEAN", None))
        self.assertEqual(rows["2026-10-29T12:00:30Z"], ("ELIGIBLE", "CLEAN", None))


URL = "https://fixture.invalid/I1/notice.htm"
LABEL = "FICTIONAL R03-43 xa fixture: not a real issuer or delivery"


def _case_spec(entity, cutoff):
    keys = ["P1", "P2", "P3"]
    case = {"schema": w.CASE_SCHEMA, "entity": entity, "label": LABEL, "as_of": "2026-07-31", "information_cutoff": cutoff, "unit": "USD millions; million shares", "version": 1,
            "periods": [{"key": k, "from": k} for k in keys], "window_years": keys, "window_choices": keys, "shares": {"observations": [], "baseline": {"value": "10", "what": "fictional"}},
            "obligations": [{"key": "debt", "kind": "scheduled", "label": {"en": "debt", "fr": "dette"}, "opening_principal": "100", "schedule": {"P1": "0", "P2": "100", "P3": "0"}, "basis": "fixture", "evidence": []}],
            "interest": {"by_period": {k: {"reference": "5"} for k in keys}, "basis": "fixture"}, "cash": {"reported": []},
            "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "cash", "fr": "trésorerie"}, "uses": {"en": "any", "fr": "tout"}, "opening": {"value": "0", "date": "fixture"}}],
            "long_obligations": [], "limitations": [{"en": LABEL, "fr": LABEL}], "sources": [{"title": "report", "url": "fixture://I1/a", "available_at": "2026-07-30", "retrieved_at": "2026-08-05T00:00:00Z"}]}
    base = {"opening_usable_cash": "100", "operating_cash": {"P1": "50", "P2": "60", "P3": "70"}, "capex": {"P1": "40", "P2": "80", "P3": "30"}, "distributions": {"P1": "10", "P2": "10", "P3": "10"}}
    spec = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": entity, "currency": "USD", "unit": "USD millions", "case": {"entity": entity, "version": 1, "digest": w.digest(case)},
            "from": "P1", "through": "P3", "operator": ">=", "threshold": "0", "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base, "version": 1, "status": "DRAFT",
            "origins": [{"path": p, "origin": "ASSUMPTION", "note": LABEL} for p in base], "domain": {"axes": [], "max_evaluations": 10}, "alternatives": []}
    spec["spec_digest"] = T.spec_digest(spec)
    return case, spec


class ImporterBehaviour(unittest.TestCase):
    """The documented local import action itself, on a synthetic desk (no real rule, case or report)."""
    def imp(self, cutoff, avail):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); desk = t / "desk"; st = T.ThesisStore(desk / "theses"); c, s = _case_spec("I1", cutoff); st.save_case(c); st.save(s, thesis_id="I1-T1", note="fixture")
            (desk / "changes").mkdir(parents=True); N.NotebookStore(desk / "notebooks")
            (desk / "changes/source_rules.json").write_text(json.dumps({"schema": WA.RULES_SCHEMA, "rules": [
                {"rule_id": "I1-notice", "entity": "I1", "thesis_ids": ["I1-T1"], "source_url": URL, "title": "I1 notice (fictional)", "case_as_of": "2026-07-31",
                 "fields": [{"path": "obligations.0.schedule.P2", "pattern": r"principal due in P2 is now \$([\d,]+) million", "unit": "USD millions", "period": "P2"}]}]}))
            body = "<p>The principal due in P2 is now $40 million.</p>"; d = t / "sources/pkt"; d.mkdir(parents=True); (d / "notice.htm").write_text(body)
            (d / "FETCH.json").write_text(json.dumps({"documents": [{"name": "notice.htm", "url": URL, "status": "RETRIEVED", "sha256": hashlib.sha256(body.encode()).hexdigest(), "retrieved_at": "2026-11-06T01:00:00Z", "available_at": avail}]}))
            (t / "inbox").mkdir(); b = json.dumps({"schema": "yuclaw.private-watch-report/1", "observed_at": "2026-11-06T02:00:00Z", "coverage": LABEL,
                                                    "findings": [{"id": "f1", "source": URL, "fact": "notice (fictional)", "decision": "TEST", "publication_date": avail[:10], "event_date": avail[:10]}]}).encode()
            (t / "inbox" / f"report-{hashlib.sha256(b).hexdigest()}.json").write_bytes(b)
            r = WA.import_reports(desk, inbox=t / "inbox", receipts=t / "receipts", roots=[str(t / "sources")])
            f = r["reports"][0]["findings"][0]; self.assertEqual(f["state"], "COMPUTED_DRAFT", f)
            new = T.ThesisStore(desk / "theses"); case2 = new.case(new.get("I1-T1")["spec"]["case"]["digest"])
            return case2["revision"]["kind"], case2["information_cutoff"]

    def test_inside_a_bare_date_cutoff_day_is_a_correction_and_keeps_the_cutoff(self):
        self.assertEqual(self.imp("2026-07-31", "2026-07-31T12:00:00Z"), ("SOURCE_CORRECTION", "2026-07-31"))      # 4cfc2a72: NEW_DISCLOSURE, cutoff ...T12:00:00Z

    def test_after_an_offset_instant_cutoff_is_new(self):
        self.assertEqual(self.imp("2026-07-31T12:00:00Z", "2026-07-31T08:00:01-04:00"), ("NEW_DISCLOSURE", "2026-07-31T08:00:01-04:00"))   # 4cfc2a72: SOURCE_CORRECTION

    def test_plain_later_day_unchanged(self):
        self.assertEqual(self.imp("2026-07-31", "2026-08-05T21:00:00Z"), ("NEW_DISCLOSURE", "2026-08-05T21:00:00Z"))


if __name__ == "__main__":
    unittest.main()
