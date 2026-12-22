import json
import pathlib
import tempfile
import unittest

from v9.delta import evaluation
from v9.delta.contracts import DeltaRefusal

A = {"accession": "a", "form": "10-K", "filing_date": "2026-02-01", "report_date": "2025-12-31", "primary_document": "a.htm"}
Q = {"accession": "q", "form": "10-Q", "filing_date": "2026-05-01", "report_date": "2026-03-31", "primary_document": "q.htm"}


class Evaluation(unittest.TestCase):
    def test_split_never_puts_touched_issuers_in_holdout(self):
        with self.assertRaisesRegex(DeltaRefusal, "CONTAMINATED"):
            evaluation.split(["AAA", "XOM"], ["XOM"], n_dev=1, n_holdout=1, salt="s")
        s = evaluation.split(["AAA", "BBB", "CCC"], ["XOM", "NVDA"], n_dev=2, n_holdout=2, salt="s")
        self.assertFalse(set(s["dev"]) & set(s["holdout"])); self.assertEqual(s, evaluation.split(["CCC", "BBB", "AAA"], ["NVDA", "XOM"], n_dev=2, n_holdout=2, salt="s"))

    def test_freeze_write_once_and_no_issuer_leak_and_no_score(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "tasks.json"
            t1 = evaluation.make_task("AAA", "holdout", "P2", A, Q, "1"); t2 = evaluation.make_task("AAA", "dev", "P2", A, Q, "1")
            with self.assertRaisesRegex(DeltaRefusal, "ISSUER_LEAK"):
                evaluation.freeze(p, [t1, t2], {})
            doc = evaluation.freeze(p, [t1, evaluation.make_task("XOM", "dev", "P2", A, Q, "2")], {"salt": "s"})
            self.assertEqual(doc["counts"], {"dev": 1, "holdout": 1})
            with self.assertRaisesRegex(DeltaRefusal, "FROZEN_EXISTS"):
                evaluation.freeze(p, [t1], {})
            self.assertEqual(evaluation.score(json.loads(p.read_text()))["status"], "LABELS_PENDING")
        with self.assertRaisesRegex(DeltaRefusal, "PAIR_ORDER"):
            evaluation.make_task("AAA", "dev", "P1", Q, A, "1")


if __name__ == "__main__":
    unittest.main()
