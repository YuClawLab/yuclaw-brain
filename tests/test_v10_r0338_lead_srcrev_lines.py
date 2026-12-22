"""R03-38 lead (follows R0338-IR-02, handed off by the journal fixer): the source-revision scans of the research journal split on "\\n"
only, so a U+2028/U+2029/U+0085 stored raw inside a record's text is not read as a line break (it made lines NOT_SCANNABLE). FICTIONAL."""
import pathlib
import tempfile
import unittest

from v9.delta import desk as K, practice as PR, research as R, srcrev as SR


class SourceRevisionScansSplitOnNewlineOnly(unittest.TestCase):
    def test_raw_line_separators_inside_a_record(self):
        for ch in (" ", " ", "\u0085"):
            with self.subTest(ch=hex(ord(ch))), tempfile.TemporaryDirectory() as t:
                o = PR.init(pathlib.Path(t) / "p"); d = K.Desk(o["desk"]); PR.seed_f15(d, pathlib.Path(o["root"]))
                p = R.ResearchStore(d.root).path; base = (SR.store_records(d), SR.store_versions(d))
                self.assertEqual(base[0][1], []); self.assertEqual(base[1][1], [])
                # R03-52 xr (ENG-R0352-08): research-record/2 binds every saved byte (a line planted by rewriting the file is now refused as
                # JOURNAL_DAMAGED), so the record with the raw separator is SAVED by the store, which writes ensure_ascii=False: one more record
                R.ResearchStore(d.root).save("NOTE", {"note_r0338": f"a{ch}b"}); self.assertIn(ch, p.read_text())
                recs, bad = SR.store_records(d); vers, bad2 = SR.store_versions(d)
                self.assertEqual(bad, []); self.assertEqual(bad2, [])                                   # before the fix: two NOT_SCANNABLE half-lines
                self.assertEqual(len(recs), len(base[0][0]) + 1); self.assertEqual(len(vers), len(base[1][0]) + 1)


if __name__ == "__main__":
    unittest.main()
