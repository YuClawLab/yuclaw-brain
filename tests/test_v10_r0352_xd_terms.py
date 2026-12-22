"""R03-52 xd (MASTER s7 "Debt and default": distinguish potential from effective acceleration and cross-default from cross-acceleration;
require stated notice / cure conditions before presenting a contractual outcome; never infer lender action from silence).

XD-ACC-05  The debt page called a link between two instruments a "cross-default link" while the engine reads it as cross-ACCELERATION (B is
           accelerated when A is accelerated; an event of default under A alone does nothing to B), and showed "L accelerated on D" with no word
           on whether the acceleration is automatic or needs the lender's notice. Now: the link is worded as cross-acceleration (form, reading,
           errors), and every reading with an acceleration states that it is a possible acceleration read as exercised on that date.
XD-NOTICE-06  A /2 trigger stating a notice requirement ("notice") was dropped without a word (R03-49..51): the acceleration dates did not wait
           for it and nothing said so. Now every stated trigger term the reading does not apply is named on the page and in the saved-terms risk
           scan (RESULT_NOT_DETERMINED, INCOMPLETE); the reading's digest is unchanged (a display annex).
Nearby: a cross-default stated as a trigger of B (B's trigger = A's payment missed) still accelerates B without A being accelerated.
FICTIONAL figures. Worker check (Claude), not independent."""
import html as _html
import pathlib
import re
import sys
import tempfile
import unittest

from v9.delta import debtterms as DT, fplan as FP, fterms as FTM, fterms_view as FV, riskscan as RS

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_v10_r0352_xd_debt import plan_of  # noqa: E402

U = lambda h: re.sub(r"[ \t\r\n]+", " ", re.sub("<[^>]+>", " ", _html.unescape(h)))  # noqa: E731


def two():
    """ops 10 (any use); A1 20 on 2027-03-01 (instrument A: short 10 under every allocation, one account); B1 5 on 2027-09-01 (instrument B)."""
    return plan_of([("ops", 10, "ANY")], [("A1", 20, "debt", "2027-03-01"), ("B1", 5, "debt", "2027-09-01")])


def terms(**kw):
    t = {"schema": DT.SCHEMA, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1"]}, "B": {"obligations": ["B1"]}}, "triggers": [], "cross_default": []}
    t.update(kw)
    return t


class CrossAccelerationVsCrossDefault(unittest.TestCase):
    def test_link_is_cross_acceleration_only(self):
        # A1 missed (no acceleration of A stated) + link A>B: B is NOT accelerated (the link needs A accelerated)
        r = DT.run(two(), terms(triggers=[{"id": "TA", "instrument": "A", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "accelerates": False}], cross_default=[{"from": "A", "to": "B"}]))
        c = r["counterfactuals"][0]
        self.assertEqual((c["triggers"]["TA"]["state"], c["accelerated"]), ("FIRED", {}))
        # A accelerates on its missed payment: B follows on the same date (2027-03-01), path TA -> A -> B
        r = DT.run(two(), terms(triggers=[{"id": "TA", "instrument": "A", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "accelerates": True}], cross_default=[{"from": "A", "to": "B"}]))
        self.assertEqual(r["counterfactuals"][0]["accelerated"]["B"], {"effective": "2027-03-01", "path": ["TA", "A", "B"]})

    def test_nearby_cross_default_stated_as_a_trigger_of_b(self):
        r = DT.run(two(), terms(triggers=[{"id": "TB", "instrument": "B", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "accelerates": True}]))
        c = r["counterfactuals"][0]
        self.assertEqual((sorted(c["accelerated"]), c["accelerated"]["B"]["effective"]), (["B"], "2027-03-01"))
        self.assertEqual([(m["id"], m["from"], m["to"]) for m in c["moved"]], [("B1", "2027-09-01", "2027-03-01")])

    def test_words_en_fr(self):
        r = DT.run(two(), terms(triggers=[{"id": "TA", "instrument": "A", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "accelerates": True}], cross_default=[{"from": "A", "to": "B"}]))
        for lang, ws, bad in (("en", ("A accelerated on 2027-03-01, read as taking effect that day", "read as cross-acceleration", "not a lender action that has happened"), "cross-default link"),
                              ("fr", ("A exigible par anticipation le 2027-03-01, lu comme prenant effet ce jour-là", "exigibilité anticipée croisée", "pas une action du prêteur qui a eu lieu"), "Lien de défaut croisé")):
            h = U(DT.html(r, lang, esc=_html.escape))
            for w in ws:
                self.assertIn(w, h)
            self.assertNotIn(bad, h)
        f = FV._debt_form("en", "p", "pl", two(), {})
        self.assertIn("Cross-acceleration links: when A is accelerated, B is too", U(f))
        self.assertIn("Liens d’exigibilité anticipée croisée", U(FV._debt_form("fr", "p", "pl", two(), {})))

    def test_nearby_no_acceleration_no_note(self):
        r = DT.run(two(), terms(triggers=[{"id": "TA", "instrument": "A", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "accelerates": False}]))
        self.assertNotIn("data-debt-acceleration-notes", DT.html(r, "en", esc=_html.escape))
        # found on the installed page (W/app): a stated link with nothing accelerated showed "Each acceleration above ..." -> only the link note
        r = DT.run(two(), terms(triggers=[{"id": "TA", "instrument": "A", "on": {"kind": "MISSED_PAYMENT", "obligation": "A1"}, "accelerates": False}], cross_default=[{"from": "A", "to": "B"}]))
        h = U(DT.html(r, "en", esc=_html.escape))
        self.assertNotIn("Each acceleration above", h)
        self.assertIn("A link between two instruments is read as cross-acceleration", h)


NOTICE = {"schema": FTM.SCHEMA2, "basis": "ASSUMPTION", "instruments": {"A": {"obligations": ["A1"]}, "B": {"obligations": ["B1"]}},
          "triggers": [{"id": "EV", "instrument": "B", "on": {"kind": "STATED_EVENT", "date": "2027-02-01", "state": "TRUE"}, "accelerates": True, "notice": {"days": 30}}]}


class NoticeNamed(unittest.TestCase):
    def test_reading_names_it_and_keeps_its_digest(self):
        r = FTM.run(two(), NOTICE)
        self.assertEqual(r["terms_not_applied"], [{"trigger": "EV", "term": "notice", "value": {"days": 30}}])
        plain = FTM.run(two(), dict(NOTICE, triggers=[{k: v for k, v in NOTICE["triggers"][0].items() if k != "notice"}]))
        self.assertEqual(r["reading_digest"], plain["reading_digest"])                     # the R03-49..51 reading is unchanged (a display annex)
        self.assertEqual(r["counterfactuals"][0]["accelerated"]["B"]["effective"], "2027-02-01")
        for lang, w in (("en", 'the stated term \'notice\' ({"days": 30}) is not applied by this reading'), ("fr", 'la modalité indiquée «\u00a0notice\u00a0» ({"days": 30}) n’est pas appliquée')):
            self.assertIn(w, U(FV.html2(r, lang)))

    def test_nearby_without_notice_nothing_named(self):
        r = FTM.run(two(), dict(NOTICE, triggers=[{k: v for k, v in NOTICE["triggers"][0].items() if k != "notice"}]))
        self.assertNotIn("terms_not_applied", r)

    def test_saved_terms_scan_names_it(self):
        from test_v10_r0349_wd_terms import desk_with_plan
        from v9.delta import rproject
        with tempfile.TemporaryDirectory() as t:
            d, pid, rec = desk_with_plan(t, two())
            FTM.save(d, rec, NOTICE, None, FTM.preview(d, rec, NOTICE, None)["token"])
            fs = [f for f in RS.scan_project(d, rproject.get(d, pid))["findings"] if (f.get("source") or {}).get("kind") == "SAVED_DEBT_TERMS" and f["code"] == "RESULT_NOT_DETERMINED"]
            self.assertEqual([(f["basis"]["terms"], f["class"]) for f in fs], [(["EV notice"], "INCOMPLETE")])


if __name__ == "__main__":
    unittest.main()
