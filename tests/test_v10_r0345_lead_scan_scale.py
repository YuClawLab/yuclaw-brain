"""R03-45 lead (order s36: repeated risk scanning of large research projects). The R03-45 zb conflict comparison looked up whether a
pair of plans had already been listed as not compared by scanning the whole growing list for every pair: one project with a few hundred
saved plans took tens of seconds per scan (measured: lead/PERFORMANCE_R03_45.json). The per-pair flag gives the same findings and the same
not-compared list. FICTIONAL plans in a practice workspace."""
import copy
import pathlib
import tempfile
import time
import unittest

NAMES = ("X07_RESTRICTED_GT_DEBT", "X11_FINANCING_DEPENDENCE", "X09_UNDATED_RECEIPT", "X10_FX_CONFLICT", "X08_FULLY_FUNDED")


def _recs(n):
    from v9.delta import riskscan_fixtures as RF
    out = []
    for i in range(n):
        body = copy.deepcopy(RF.fixture(NAMES[i % len(NAMES)])[1])
        out.append({"id": f"R{i:04d}", "revision": 1, "name": f"plan {i}", "body": body})
    return out


def _reference(recs):
    """The pre-fix rule written plainly: a pair gets NO_SHARED_ITEM when nothing was compared and nothing was listed for that pair."""
    from v9.delta import riskscan as RS
    out, skipped = [], []
    for i, ra in enumerate(recs):
        for rb in recs[i + 1:]:
            f, s = RS.conflicts_plans([ra, rb])
            out += f; skipped += s
    return out, skipped


class ConflictScanScales(unittest.TestCase):
    def test_same_findings_and_not_compared_list_as_pairwise_reference(self):
        from v9.delta import riskscan as RS
        recs = _recs(23)
        self.assertEqual(RS.conflicts_plans(recs), _reference(recs))

    def test_three_hundred_plans_scan_in_seconds(self):
        from v9.delta import riskscan as RS
        recs = _recs(300)
        t0 = time.monotonic(); f, s = RS.conflicts_plans(recs); dt = time.monotonic() - t0
        self.assertTrue(s)                                  # the not-compared list is still produced
        self.assertLess(dt, 5.0, f"{dt:.1f}s for 300 plans")


if __name__ == "__main__":
    unittest.main()
