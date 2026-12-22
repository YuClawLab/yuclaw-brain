"""R03-40 lead (order item 6): the /source.json download lists every recorded publication observation of the exact bytes, the conflict, the
times the cutoff rule reads and the retrievals (never as publication times). Additive key; the earlier "publication" key keeps its meaning.
Fails on 3d5ea69a (no "publication_evidence" key). Fictional data only."""
from __future__ import annotations

import json
import unittest

from test_v10_r0340_wd_publication_evidence import URL, _WS          # noqa: E402  (same fictional fixture as the wd tests)
from v9.delta import source_view as SV                               # noqa: E402


class SourceExportListsEveryObservation(unittest.TestCase):
    def test_conflicting_times_all_exported_in_recorded_order(self):
        w = _WS(self); sha, _ = w.add("lead_conflict", ["2026-11-20T10:00:00.250Z", "2026-11-21T09:00:00Z"], ret="2026-12-02T01:00:00Z")
        doc = json.loads(SV.export(SV.reference(w.d, URL, sha=sha)))
        pe = doc["publication_evidence"]
        self.assertEqual([o["text"] for o in pe["observations"]], ["2026-11-20T10:00:00.250Z", "2026-11-21T09:00:00Z"])   # fractional seconds as recorded
        self.assertTrue(pe["conflict"]); self.assertEqual(len(pe["rule_times"]), 2)
        self.assertEqual([r["retrieved_at"] for r in pe["retrievals"]], ["2026-12-02T01:00:00Z"])
        self.assertNotIn("2026-12-02T01:00:00Z", [o["text"] for o in pe["observations"]])                               # a retrieval is not a publication
        self.assertEqual(doc["publication"]["published_at"], "2026-11-20T10:00:00.250Z")                                # earlier key unchanged

    def test_unknown_publication_is_exported_as_unknown(self):
        w = _WS(self); sha, _ = w.add("lead_unknown", [None])
        pe = json.loads(SV.export(SV.reference(w.d, URL, sha=sha)))["publication_evidence"]
        self.assertEqual(pe["observations"][0]["text"], None); self.assertEqual(pe["rule_times"], [])


if __name__ == "__main__":
    unittest.main()
