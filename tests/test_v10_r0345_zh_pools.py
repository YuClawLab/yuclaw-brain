"""R03-45 zh (order s30): point-in-time research-pool membership on FICTIONAL pools. worker check (Claude).
Before (16104411): universe.freeze() accepted a new version that silently dropped a member of the version it follows (the denominator shrank
with no stated exclusion) and did not check that previous_version_digest names that version. After: freeze(..., previous=<earlier record>)
refuses both; a member can leave only through a stated exclusion with a reason. Records, digests and file names are unchanged."""
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import universe as U

M = lambda t, cik=None: {"ticker": t, "cik": cik, "name": f"{t} FICTIONAL"}       # noqa: E731
RULES = {"rule": "fictional pool definition"}


def v1():
    return U.freeze([M("ZZA", "001"), M("ZZB", "002"), M("ZZC", "003")], version=1, effective_date="2026-10-29", selection_rules=RULES, exclusions=[], sources=[{"doc": "fictional"}], previous_version_digest=None, notes=[])


class Membership(unittest.TestCase):
    def test_silent_drop_is_refused(self):
        a = v1()
        with self.assertRaises(ValueError) as cm:                            # 16104411: TypeError (no succession check exists; the drop was accepted)
            U.freeze([M("ZZA", "001"), M("ZZB", "002")], version=2, effective_date="2026-11-30", selection_rules=RULES, exclusions=[], sources=[], previous_version_digest=a["digest"], notes=[], previous=a)
        self.assertIn("missing without a stated exclusion: ZZC", str(cm.exception))

    def test_stated_exclusion_keeps_the_record_and_digest_rule(self):
        a = v1()
        b = U.freeze([M("ZZA", "001"), M("ZZB", "002"), M("ZZD", "004")], version=2, effective_date="2026-11-30", selection_rules=RULES, exclusions=[{"ticker": "ZZC", "reason": "fictional delisting on 2026-11-15"}],
                     sources=[], previous_version_digest=a["digest"], notes=[], previous=a)
        self.assertEqual(U.succession(a, b["issuers"], b["exclusions"], b["previous_version_digest"]), {"kept": ["ZZA", "ZZB"], "excluded": ["ZZC"], "added": ["ZZD"]})
        same = U.freeze(b["issuers"], version=2, effective_date="2026-11-30", selection_rules=RULES, exclusions=b["exclusions"], sources=[], previous_version_digest=a["digest"], notes=[])
        self.assertEqual(same["digest"], b["digest"])                                    # the check adds nothing to the record
        self.assertEqual((a["issuer_count"], b["issuer_count"]), (3, 3))

    def test_exclusion_without_reason_and_wrong_chain_are_refused(self):
        a = v1()
        with self.assertRaises(ValueError):
            U.freeze([M("ZZA", "001")], version=2, effective_date="2026-11-30", selection_rules=RULES, exclusions=[{"ticker": "ZZB"}, {"ticker": "ZZC", "reason": " "}], sources=[], previous_version_digest=a["digest"], notes=[], previous=a)
        with self.assertRaises(ValueError):
            U.freeze(a["issuers"], version=2, effective_date="2026-11-30", selection_rules=RULES, exclusions=[], sources=[], previous_version_digest="0" * 64, notes=[], previous=a)

    def test_existing_guards_and_versions_never_overwritten(self):
        with self.assertRaises(ValueError):
            U.freeze([M("ZZA", "001"), M("ZZA", "009")], version=1, effective_date="2026-10-29", selection_rules=RULES, exclusions=[], sources=[], previous_version_digest=None, notes=[])
        with self.assertRaises(ValueError):                                              # one issuer once (dual class / ADR)
            U.freeze([M("ZZA", "001"), M("ZZB", "001")], version=1, effective_date="2026-10-29", selection_rules=RULES, exclusions=[], sources=[], previous_version_digest=None, notes=[])
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0345zhpool_"))
        try:
            a = v1(); p = U.write_version(tmp, a)
            self.assertEqual(json.loads(p.read_text())["digest"], a["digest"])
            with self.assertRaises(FileExistsError):
                U.write_version(tmp, v1())
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
