"""R03-42 wa (R0341-FX-01): a returned workbook that changes a calendar whose rate is stated from_per_to in a format that does not declare it
shows the shared disclosure next to its old/new preview. Fictional data in a practice desk."""
import io, pathlib, re, tempfile, unittest

from v9.delta import desk as K, practice as PR, project_view2 as PV2, research as R, rproject as P, wb_return as WR, workbook_view as WV


def _practice(tmp):
    o = PR.init(pathlib.Path(tmp) / "w x"); return K.Desk(o["desk"])


def _setup(d, undeclared):
    st = R.ResearchStore(d.root); r = P.create(d, name="Period and payment", question="q"); r = P.add_member(d, r, {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1})
    cal = PR.calendar_period_payment()
    cal["items"].append({"id": "usd_in", "kind": "receipt", "date": "2027-02-05", "amount": "8", "account": "unrestricted", "label": "USD receipt (fictional)", "status": "ASSUMED", "currency": "USD",
                         "fx": {"rate": "0.8" if undeclared else "1.25", "rate_date": "2027-02-04", "rate_source": "FICTIONAL", "convention": "from_per_to" if undeclared else "to_per_from"}})
    sc = st.save("SCHEDULE", dict(cal, project=r["id"]), name="calendar (fictional)")      # the library write of builds before R03-40 (raw store: no product route writes it)
    r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"]}); ex = WR.export(d, r, "ZZNR-T1", 1, sc, {"IN_OC_2027": {"item": "receipt", "field": "amount"}})
    from openpyxl import load_workbook
    data = (pathlib.Path(d.root) / "workbooks/exports" / ex["body"]["file"]).read_bytes(); wb = load_workbook(io.BytesIO(data)); sh, ref = ex["body"]["baseline"]["cells"]["IN_OC_2027"].split("!")
    wb[sh][ref] = 60; b = io.BytesIO(); wb.save(b); inbox = WV.folders(d)[0]; inbox.mkdir(parents=True, exist_ok=True); (inbox / "returned.xlsx").write_bytes(b.getvalue())
    return r


class FxWorkbookReturn(unittest.TestCase):                                     # R03-42: unittest form (the Python 3.10 floor run has no pytest)
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.addCleanup(self._t.cleanup); self.pr = _practice(self._t.name)

    def test_preview_discloses_undeclared_quotation(self):
        for lang in ("en", "fr"):
            with self.subTest(lang=lang):
                t_ = tempfile.TemporaryDirectory(); self.addCleanup(t_.cleanup); pr = _practice(t_.name)
                r = _setup(pr, True)
                t = PV2.v_workbook(pr, lang, {"pid": [r["id"]], "wf": ["returned.xlsx"], "names": ["IN_OC_2027"]}, "x"); t = t.decode() if isinstance(t, bytes) else t
                self.assertTrue(re.search(r'<h3>[^<]+</h3><p>', t), "the old/new preview is shown")
                self.assertTrue('data-quotation-not-declared="usd_in"' in t and 'data-valid-answer="false"' in t and 'data-writer="NOT_RECORDED"' in t)

    def test_preview_of_a_declared_calendar_is_unchanged(self):
        r = _setup(self.pr, False)
        t = PV2.v_workbook(self.pr, "en", {"pid": [r["id"]], "wf": ["returned.xlsx"], "names": ["IN_OC_2027"]}, "x"); t = t.decode() if isinstance(t, bytes) else t
        self.assertTrue("data-quotation-not-declared" not in t and "<h3>" in t)


if __name__ == "__main__":
    unittest.main()
