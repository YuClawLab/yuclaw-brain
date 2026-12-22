"""R03-44 yg (WH-CONTENT-PROPAGATION, broken-reference part): the R0331 full briefs name `../CLAIM_AUDIT_R0323.json` and `../cards/<T>.json`.

Demonstrates the EXISTING product rule (R03-43 xf2/xh, content_review.resolve_references) on the exact reference strings of the R0331
briefs and on the run-relative strings used in the R03-44 corrected drafts. Bodies are FICTIONAL (synthetic digests); only the reference
strings are copied. Expected values: evidence_r0344_*/yg/EXPECTED/EXPECTED_ARITHMETIC_R03_44_YG.md (R1-R9). Worker check (Claude)."""
import unittest

from v9.delta import content_review as CR

A, B, C, D, F = "a" * 64, "b" * 64, "c" * 64, "d" * 64, "f" * 64
R22_CARD, R23_CARD = "content_r0322_20261124T090239Z/cards/CNQ.json", "content_r0323_20261125T060602Z/cards/CNQ.json"
R23_AUDIT = "content_r0323_20261125T060602Z/CLAIM_AUDIT_R0323.json"
R22_CIFR_AUDIT, R22_CIFR_CLAIMS = "content_r0322_20261124T090239Z/cifr/AUDIT_R0322.json", "content_r0322_20261124T090239Z/cifr/CLAIMS_R0322.json"


def body(text, *sources):
    return {"texts": {"en": {"current": None, "proposed": text}, "fr": {"current": None, "proposed": text.replace("Claims are in", "Les affirmations sont dans")}},
            "sources": [{"document": d, "sha256": h, "supports": {"en": "x", "fr": "x"}} for d, h in sources]}


def states(text, *sources):
    return [(r["ref"], r["state"], r["sha256"]) for r in CR.resolve_references(body(text, *sources))]


class R0331BriefReferences(unittest.TestCase):
    def test_r1_claim_audit_parent_reference_resolves(self):
        t = "- **Order and claims:** R03-23, 2026-11-25. Claims are in `../CLAIM_AUDIT_R0323.json`; support judgements are WORKER_ASSESSMENTs."
        self.assertEqual(states(t, (R23_AUDIT, A)), [("../CLAIM_AUDIT_R0323.json", "ATTACHED", A)])

    def test_r2_card_with_two_versions_is_ambiguous_not_guessed(self):
        self.assertEqual(states("Card `../cards/CNQ.json`.", (R22_CARD, B), (R23_CARD, C)), [("../cards/CNQ.json", "AMBIGUOUS", None)])

    def test_r3_r4_corrected_run_relative_paths_pick_one_version(self):
        t = ("Claims are in `content_r0323_20261125T060602Z/CLAIM_AUDIT_R0323.json` (sha256 a4731cc2fe65…). "
             "Card `content_r0323_20261125T060602Z/cards/CNQ.json` (sha256 daeddfcfa2c7…).")
        got = states(t, (R22_CARD, B), (R23_CARD, C), (R23_AUDIT, A))
        self.assertEqual(got, [("content_r0323_20261125T060602Z/CLAIM_AUDIT_R0323.json", "ATTACHED", A), ("content_r0323_20261125T060602Z/cards/CNQ.json", "ATTACHED", C)])

    def test_r5_missing_card_is_not_attached(self):
        self.assertEqual(states("Card `../cards/AEM.json`.", (R22_CARD, B)), [("../cards/AEM.json", "NOT_ATTACHED", None)])

    def test_r6_r7_cifr_audit_fragment_and_bare_claims_name(self):
        t = ("Bracketed IDs point to `CLAIMS_R0322.json`. Counts in `content_r0322_20261124T090239Z/cifr/AUDIT_R0322.json#counts_by_revision`.")
        got = states(t, (R22_CIFR_AUDIT, D), (R22_CIFR_CLAIMS, F))
        self.assertEqual(got, [("CLAIMS_R0322.json", "ATTACHED", F), ("content_r0322_20261124T090239Z/cifr/AUDIT_R0322.json", "ATTACHED", D)])

    def test_r8_sha_prefix_is_not_a_reference(self):
        refs = CR.references("Claims are in `content_r0323_20261125T060602Z/CLAIM_AUDIT_R0323.json` (sha256 a4731cc2fe65…).")
        self.assertEqual(refs, ["content_r0323_20261125T060602Z/CLAIM_AUDIT_R0323.json"])

    def test_r9_corrected_path_against_other_folder_is_named_not_linked(self):
        self.assertEqual(states("Card `content_r0323_20261125T060602Z/cards/CNQ.json`.", (R22_CARD, B)),
                         [("content_r0323_20261125T060602Z/cards/CNQ.json", "OTHER_FOLDER", None)])


if __name__ == "__main__":
    unittest.main()
