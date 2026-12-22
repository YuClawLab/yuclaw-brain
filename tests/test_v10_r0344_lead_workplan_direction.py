"""R03-44 lead: IR44-S1-07 — each work-plan interaction states its direction (declared in contracts.ADDITIVE_FIELDS_R0344_LEAD). Synthetic rows."""
import unittest

from v9.delta import workplan as WP


def _rows(statuses):
    out = []
    for (a, b), st in statuses.items():
        out.append({"assignment": {"T1": a, "T2": b}, "status": st, "margin": "0"})
    return out


class InteractionDirection(unittest.TestCase):
    def test_both_directions_are_labelled(self):
        brk = {"rows": _rows({("asis", "asis"): "HOLDS", ("x", "asis"): "HOLDS", ("asis", "y"): "HOLDS", ("x", "y"): "FAILS"}), "base": {"status": "HOLDS"}}
        res = {"rows": _rows({("asis", "asis"): "FAILS", ("x", "asis"): "FAILS", ("asis", "y"): "FAILS", ("x", "y"): "HOLDS"}), "base": {"status": "FAILS"}}
        self.assertEqual([i["direction"] for i in WP.interactions(brk)], ["BREAKS_ONLY_TOGETHER"])
        self.assertEqual([i["direction"] for i in WP.interactions(res)], ["RESCUES_ONLY_TOGETHER"])
        from v9.delta import contracts as C
        self.assertEqual(C.ADDITIVE_FIELDS_R0344_LEAD["work-plan.evaluation.interactions[]"], ("direction",))


if __name__ == "__main__":
    unittest.main()
