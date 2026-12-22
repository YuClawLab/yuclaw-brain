"""R03-37 W07: the project page shows each step from source to package, its unit and contract, and the transitions that do not exist. FICTIONAL data."""
import html as _html
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0337_w02_inverse import plan  # noqa: E402
from v9.delta import desk as K, fplan as F, practice as PR, project_view as V, rproject as RP, wbfund as WB, workflow_view as WF  # noqa: E402


class Workflow(unittest.TestCase):
    def test_steps_read_the_records_and_name_what_is_not_connected(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "p"); d = K.Desk(o["desk"]); pj = RP.create(d, name="path (fictional)", question="q"); pid = pj["id"]
            s = {x["id"]: x for x in WF.steps(d, RP.get(d, pid))}; self.assertEqual([k for k in s], [f"s{i}" for i in range(1, 9)]); self.assertFalse(any(s[k]["facts"] for k in ("s2", "s3", "s5", "s6", "s7")))
            pj = RP.add_member(d, RP.get(d, pid), {"kind": "QUESTION", "id": "ZZNR-T1", "rev": 1}); r = F.save(d, plan(), F.preview(plan())["token"], project=pid); WB.export(d, r, project=pid, editable=["REC"], lang="en")
            before = {p.relative_to(d.root): p.read_bytes() for p in d.root.rglob("*") if p.is_file()}; s = {x["id"]: x for x in WF.steps(d, RP.get(d, pid))}
            self.assertEqual((s["s2"]["facts"][0][1]["id"], s["s6"]["facts"][0][1]), ("ZZNR-T1", {"n": 1, "c": 0})); self.assertIn("USD millions", s["s5"]["basis"][0]); self.assertIn("CAD millions; million shares", s["s2"]["basis"][0])
            for lang, words in (("en", ("From source to package", "does not show that a payment is met on its date")), ("fr", ("De la source au dossier transmis", "ne démontre pas qu’un paiement est effectué à sa date"))):
                h = _html.unescape(V.v_project(d, lang, {"pid": [pid]}, "c").decode()); self.assertTrue(all(x in h for x in words)); self.assertEqual(len(re.findall(r'data-gap="g\d"', h)), 4)
            self.assertEqual({p.relative_to(d.root): p.read_bytes() for p in d.root.rglob("*") if p.is_file()}, before)


if __name__ == "__main__":
    unittest.main()
