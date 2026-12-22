"""Regression for the missed CIFR indentures: exhibits are found by the filing index TYPE column and by the annual
report's exhibit links, not by file names; statuses are explicit; duplicates collapse."""
import hashlib
import pathlib
import re
import unittest

from v9.delta import discovery as dv

FX = pathlib.Path(__file__).parent / "fixtures" / "edgar"


class Discovery(unittest.TestCase):
    def test_exhibit_found_by_type_although_its_name_lacks_ex(self):
        idx = (FX / "0000950103-25-014692-index.htm").read_text()
        ex = dv.exhibits(idx)
        self.assertEqual([(e["document"], e["type"]) for e in ex], [("dp237330_0401.htm", "EX-4.1")])
        self.assertIsNone(re.search(r"ex-?4[\-_.]?\d", "dp237330_0401.htm", re.I))          # the old file-name rule missed it

    def test_annual_report_links_recover_all_three_contracts(self):
        links = dv.report_exhibit_links((FX / "cifr-10k-2025-exhibit-links.html").read_text())
        docs = {(l["accession"], l["document"]) for l in links}
        self.assertTrue({("0000950103-25-014692", "dp237330_0401.htm"), ("0000950103-25-015181", "dp237816_ex0401.htm"), ("0000950103-26-001966", "dp241421_ex0401.htm")} <= docs)

    def test_statuses_dedup_and_term_search(self):
        idx = (FX / "0000950103-25-014692-index.htm").read_text().encode()
        body = b"<html>Section 4.22 Debt Service Reserve Account ...</html>"
        calls = []
        def fetch(url):
            calls.append(url)
            if "broken" in url:
                raise RuntimeError("HTTP 503")
            if url.endswith("-index.htm"):
                return {"body": idx, "sha256": "x", "retrieved_at": "t"}
            return {"body": body, "sha256": hashlib.sha256(body).hexdigest(), "retrieved_at": "t"}
        r = dv.discover(1819989, [{"accession": "0000950103-25-014692", "form": "8-K", "filing_date": "2025-11-13"}, {"accession": "0000950103-99-broken0", "form": "8-K", "filing_date": "x"}], fetch)
        st = {(d["accession"], d["document"]): d["status"] for d in r["documents"]}
        self.assertEqual(st[("0000950103-25-014692", "dp237330_0401.htm")], "RETRIEVED")
        self.assertEqual(st[("0000950103-99-broken0", "(index)")], "ACCESS_FAILED")       # a failed request is not 'no filing'
        self.assertEqual(dv.term_search(r["documents"], r"Debt Service Reserve Account")["status"], "FOUND")
        miss = dv.term_search(r["documents"], r"Completion Certificate")
        self.assertEqual(miss["status"], "TERM_NOT_FOUND_IN_REVIEWED_DOCUMENTS"); self.assertEqual(miss["reviewed"], ["0000950103-25-014692/dp237330_0401.htm"])


if __name__ == "__main__":
    unittest.main()
