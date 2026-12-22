"""R03-42 wc (A01.04, R0342-WC-EVENTS-02): dated evidence read only the FIRST recorded publication time of a document, so the same facts gave
OBSERVED or PUBLISHED_AFTER_CUTOFF depending on list order (the defect R0339-WB-PUBCONFLICT already fixed on the revision pages). Every recorded
time is now checked: one answer when they agree, otherwise AVAILABILITY_UNKNOWN. Expected: evidence_r0342_*/wc/EXPECTED/EVENTS_PUBCONFLICT_EXPECTED.json. FICTIONAL."""
import html as _html
import json
import pathlib
import tempfile
import unittest

from v9.delta import dated_evidence as DE, desk as K, events_view as EV, ppackage as PP, prep as PRP, research as R, rproject as P, srcindex as SI

QUOTE = "The sale of the mine was completed on October 20, 2026."


class PublicationConflict(unittest.TestCase):
    def run_case(self, times, cutoff="2026-10-29"):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); ws = t / "ws"; PRP.init(ws, label="wc (fictional)"); f = t / "done.html"; f.write_text(f"<html><body><p>FICTIONAL. {QUOTE}</p></body></html>")
            sha = PRP.add_document(ws, f, ticker="ZED", name="Zed (FICTIONAL)", url="fictional:wc/done", published=times[0], retrieved="2026-12-01T00:00:00Z", title="FICTIONAL done", form="FICTIONAL")["sha256"]
            ip = SI.index_path(ws / "desk"); idx = json.loads(ip.read_text()); p0 = idx["documents"][sha]["publication"][0]
            for i, x in enumerate(times[1:], 2):
                idx["documents"][sha]["publication"].append(dict(p0, source_id=f'{p0["source_id"]}:{i}', published_at=x))
            ip.write_text(json.dumps(idx, sort_keys=True))
            d = K.Desk(ws / "desk"); pid = P.create(d, name="wc (fictional)", question="?", cutoff=cutoff)["id"]
            q = {"pid": pid, "kind": "EVENT", "subject": "Zed (FICTIONAL)", "title": "Mine sale", "role_1": "COMPLETED", "doc_1": sha, "quote_1": QUOTE, "date_1": "2026-10-20"}
            b = EV.build(d, {k: [v] for k, v in q.items()}, cutoff); r = DE.evaluate(b)
            R.ResearchStore(d.root).save("NOTE", dict(b, project=pid, result=r), name="Mine sale")
            row = next(x for x in PP.verify3(PP.export3(d, P.get(d, pid)))["drafts16"]["rows"] if x["kind"] == "DATED_EVIDENCE")
            page = _html.unescape(EV.v_events(d, "en", {"pid": [pid], "id": [R.ResearchStore(d.root).current("NOTE")[-1]["id"]]}, "c").decode())
            return b, r, row, page

    def test_order_never_decides(self):
        b1, r1, row1, page = self.run_case(["2026-10-25", "2026-11-02"]); _b2, r2, _row2, _p = self.run_case(["2026-11-02", "2026-10-25"])
        for r in (r1, r2):
            self.assertEqual((r["at_cutoff"]["outcome"], r["at_cutoff"]["statements"][0]["use"]), ("AVAILABILITY_UNKNOWN", "AVAILABILITY_UNKNOWN"))
            self.assertEqual(r["all_documents"]["outcome"], "OBSERVED")
        self.assertEqual((b1["statements"][0]["source"]["published"], b1["statements"][0]["source"]["publications_recorded"]), (None, ["2026-10-25", "2026-11-02"]))
        self.assertEqual((row1["state"], row1["result"], row1["document_dates"]), ("REPRODUCED", "AVAILABILITY_UNKNOWN", ["2026-10-25, 2026-11-02"]))
        self.assertIn("Published 2026-10-25, 2026-11-02", page)

    def test_agreeing_times_give_one_answer(self):
        self.assertEqual(self.run_case(["2026-10-25", "2026-10-26"])[1]["at_cutoff"]["outcome"], "OBSERVED")
        self.assertEqual(self.run_case(["2026-11-02", "2026-11-03"])[1]["at_cutoff"]["outcome"], "PUBLISHED_AFTER_CUTOFF")
        b, r, _row, _p = self.run_case(["2026-10-25"]); self.assertEqual((b["statements"][0]["source"]["published"], "publications_recorded" in b["statements"][0]["source"]), ("2026-10-25", False))


if __name__ == "__main__":
    unittest.main()
