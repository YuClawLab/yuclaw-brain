"""R03-44 yi (R0343-XW-06, row A10.04): a second, DIFFERENT edit of one workbook export, through the served pages.

Calendar route (/project/workbook). Before (cb0937ea): edit B of an export whose edit A had already been saved as a calendar was previewed
without naming that calendar, and Save created a separate alternative silently. Now the preview lists the calendars already saved from the
export (identity, name, edit, link) and says that saving creates a separate alternative and replaces none of them; saving still creates it
(nothing replaced, calendar A unchanged). The same edit again says Save opens the saved calendar (R0343-XW-02 behaviour kept).
Funding route (/project/wbfund). Before: the preview of a different edit of a CONSUMED export offered 'Save as a new draft', and the save
answered EXPORT_ALREADY_CONSUMED. Now no save button is offered; the page names the existing draft and this file's edit, says nothing was
created and gives the next action (export a fresh workbook). The same edit keeps its button (save opens the existing draft).
FICTIONAL practice data (practice.init / seed_f15, a scratch calendar); local server on 127.0.0.1, random port. worker check (Claude)."""
import html
import io
import pathlib
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from openpyxl import load_workbook

from v9.delta import desk as K, paycal as PC, practice as PR, research as R, rproject as P, wb_return as WR, wbfund as WB, workbook_view as WV
from v9.delta.web import DeltaServer


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _req(url, data=None):
    try:
        with urllib.request.build_opener(_NoRedirect).open(urllib.request.Request(url, data=data), timeout=60) as r:
            return r.status, r.headers.get("Location"), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), e.read().decode()


def _edit(data, sheet, ref, v):
    wb = load_workbook(io.BytesIO(data)); wb[sheet][ref] = v; b = io.BytesIO(); wb.save(b); return b.getvalue()


def _post_form(base, page, action):
    m = re.search(r'<form method="post" action="([^"]*' + re.escape(action) + r'[^"]*)">(.*?)</form>', page, re.S)
    if not m:
        return None
    f = [(n, html.unescape(v)) for n, v in re.findall(r'<input type="hidden" name="([^"]*)" value="([^"]*)"', m.group(2))]
    return _req(base + html.unescape(m.group(1)), urllib.parse.urlencode(f).encode())


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"]); PR.seed_f15(self.d, o["root"])
        self.st = R.ResearchStore(self.d.root)
        self.srv = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"; self.inbox = WV.folders(self.d)[0]; self.inbox.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()


class CalendarRoute(Base):
    def test_second_different_edit_names_existing_calendar_and_creates_a_separate_one(self):
        pj = P.create(self.d, name="yi return (fictional)", question="q"); pj = P.add_member(self.d, pj, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})
        sc = PC.save(self.d, dict(PR.calendar_period_payment("CAD"), schema=PC.SCHEMA_EXACT), project=pj["id"], name="calendar (fictional)")
        pj = P.add_member(self.d, pj, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]})
        ex = WR.export(self.d, pj, "ZZNR-T1", 1, sc, {"IN_OC_2027": {"item": "receipt", "field": "amount"}}, lang="en")
        x0 = (pathlib.Path(self.d.root) / "workbooks/exports" / ex["body"]["file"]).read_bytes(); sh, ref = ex["body"]["baseline"]["cells"]["IN_OC_2027"].split("!")
        (self.inbox / "a.xlsx").write_bytes(_edit(x0, sh, ref, 70)); (self.inbox / "b.xlsx").write_bytes(_edit(x0, sh, ref, 75))
        n0 = len(self.st.records("SCHEDULE"))
        for lang, words in (("en", "creates a separate alternative calendar"), ("fr", "crée un calendrier de remplacement distinct")):
            with self.subTest(lang=lang):
                if lang == "en":
                    s, _, pa = _req(f"{self.base}/project/workbook?pid={pj['id']}&wf=a.xlsx&names=IN_OC_2027&lang=en")
                    self.assertIn('data-wb-return-proposed="NEW_DRAFT"', pa)
                    s, loc, _ = _post_form(self.base, pa, "/project/workbook/save"); self.assertEqual(s, 303)
                    self.assertEqual(len(self.st.records("SCHEDULE")), n0 + 1)
                cal_a = [r_ for r_ in self.st.records("SCHEDULE") if (r_["body"].get("derived_from") or {}).get("workbook_return")][0]
                a_bytes = repr(self.st.get(cal_a["id"], cal_a["revision"])["body"])
                s, _, pb = _req(f"{self.base}/project/workbook?pid={pj['id']}&wf=b.xlsx&names=IN_OC_2027&lang={lang}")
                self.assertEqual(s, 200); t = html.unescape(pb)
                self.assertIn(f'data-wb-return-calendar="{cal_a["id"]}@{cal_a["revision"]}"', pb)        # cb0937ea: absent
                self.assertIn('data-wb-return-proposed="SEPARATE_ALTERNATIVE"', pb); self.assertIn(words, t)
                self.assertIn("IN_OC_2027 = 70", t); self.assertIn("IN_OC_2027 = 75", t)
                self.assertIn(f'{sc["id"]} v{sc["revision"]}', t)
                # same edit again: says Save opens the saved calendar
                s, _, pa2 = _req(f"{self.base}/project/workbook?pid={pj['id']}&wf=a.xlsx&names=IN_OC_2027&lang={lang}")
                self.assertIn('data-wb-return-proposed="SAME_EDIT_OPENS_SAVED"', pa2)
                self.assertEqual(repr(self.st.get(cal_a["id"], cal_a["revision"])["body"]), a_bytes)
        s, _, pb = _req(f"{self.base}/project/workbook?pid={pj['id']}&wf=b.xlsx&names=IN_OC_2027&lang=en")
        s, loc, _ = _post_form(self.base, pb, "/project/workbook/save"); self.assertEqual(s, 303)
        froms = [r_ for r_ in self.st.records("SCHEDULE") if (r_["body"].get("derived_from") or {}).get("workbook_return")]
        self.assertEqual(len(froms), 2); self.assertNotEqual(froms[0]["id"], froms[1]["id"])             # a separate alternative, nothing replaced
        b_ = PC.run(froms[1]["body"]); self.assertEqual(b_["status"], "FAILS")
        ff = b_["worst"]["first_failure"]; self.assertEqual((ff["date"], str(ff["amount"]), str(ff["shortfall"])), ("2027-02-10", "100", "50"))


class FundingRoute(Base):
    def test_consumed_export_offers_no_save_for_a_different_edit(self):
        p3 = self.st.history("FP-3")[-1]; ex = WB.export(self.d, p3, project="PJ-1", editable=["OUT5"], lang="en")
        x0 = (WB._folder(self.d) / ex["body"]["file"]).read_bytes()
        (self.inbox / "e6.xlsx").write_bytes(_edit(x0, "Inputs", "E3", "6")); (self.inbox / "e7.xlsx").write_bytes(_edit(x0, "Inputs", "E3", "7"))
        s, _, p6 = _req(f"{self.base}/project/wbfund?pid=PJ-1&wf=e6.xlsx&lang=en"); self.assertIn('data-wb-state="PREVIEW"', p6)
        s, loc, _ = _post_form(self.base, p6, "/project/wbfund/save"); self.assertEqual(s, 303)
        child = [r_ for r_ in self.st.records("FUNDING_PLAN") if (r_["body"].get("derived_from") or {}).get("workbook_return")]
        self.assertEqual(len(child), 1); n_files = sorted(p.name for p in pathlib.Path(self.d.root).rglob("*") if p.is_file())
        for lang, nxt in (("en", "export a fresh workbook for this plan"), ("fr", "exportez un nouveau classeur pour ce plan")):
            with self.subTest(lang=lang):
                s, _, p7 = _req(f"{self.base}/project/wbfund?pid=PJ-1&wf=e7.xlsx&lang={lang}")
                self.assertEqual(s, 200); t = html.unescape(p7)
                self.assertNotIn('action="/project/wbfund/save?', p7)                                       # cb0937ea: the save button was offered
                self.assertIn('data-wb-code="EXPORT_ALREADY_CONSUMED"', p7); self.assertIn(f'data-wb-child="{child[0]["id"]}@{child[0]["revision"]}"', p7)
                self.assertIn("OUT5.amount = 6", t); self.assertIn("(OUT5.amount) = 7", t); self.assertIn(nxt, t); self.assertIn("data-next-action", p7)
                s, _, p6b = _req(f"{self.base}/project/wbfund?pid=PJ-1&wf=e6.xlsx&lang={lang}")              # R03-52 xw (XW-WB-SAVED-01): the same edit is shown as saved, no button
                self.assertIn(f'data-wb-consumed="ALREADY_SAVED" data-wb-child="{child[0]["id"]}@{child[0]["revision"]}"', p6b); self.assertNotIn('action="/project/wbfund/save?', p6b)
        self.assertEqual(sorted(p.name for p in pathlib.Path(self.d.root).rglob("*") if p.is_file()), n_files)   # previews write nothing


if __name__ == "__main__":
    unittest.main()
