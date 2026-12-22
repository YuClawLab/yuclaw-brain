"""R03-43 xb (order §05 para 3): semantics/5 stays a PROPOSAL (owner sheet R03-42 item 6 unselected). This build reads /1-/4 only: a plan
under a later semantic version is refused before any calculation, its projection is REFUSED_UNSUPPORTED_SEMANTICS, and it no longer hides
the other plans of the project (R0343-XB-03: on 4cfc2a72 one such record made the whole funding page a 409 refusal). The /1-/4 result digests
of the DC06e family are pinned from the installed, unmodified R03-42C wheel (and equal on R03-41C). FICTIONAL data."""
import copy
import html as _html
import pathlib
import re
import tempfile
import unittest

from v9.delta import fplan as F, funding_view as FV, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

try:
    from tests.test_v10_r0343_xb_shares import CASES
except ImportError:                                                         # unittest run from inside tests/
    from test_v10_r0343_xb_shares import CASES

SEM5 = "yuclaw.fplan-semantics/5"
PINNED_SEM = {"BLOCKED_SHARE_POLICY": ("594e6c6155f1aa60", "e98056da4c4e7cc4", "7556564fe7e1fddd", "25318810a37c9d18"),
              "SUPPORTED_FLOOR_NO_CASH": ("fae19f18359bba61", "9fea61f4c6862472", "39153c135e6b52a8", "44a8bb650f63d00f"),
              "MIXED_BLOCKED": ("d8b3bda126f57b42", "b48e94037c943fb4", "5a154e54122ba622", "1a68c0f8f1addf31"),
              "EQUITY_TIMING_UNKNOWN": ("4d1b296b8cf3ef3a", "520a51ae5b2d0287", "b47f78677febae27", "c1634a2ef01ec1fe")}


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


class Sem5Boundary(unittest.TestCase):
    def test_semantics_1_to_4_replay_with_their_recorded_digests(self):
        for name, digs in PINNED_SEM.items():
            for sem, want in zip(F.SEMANTICS_ALL, digs):
                p = dict(copy.deepcopy(CASES[name]), semantics=sem)
                self.assertEqual(F.run(p)["result_digest"][:16], want, (name, sem))

    def test_a_later_semantic_version_is_refused_not_misread(self):
        p = dict(copy.deepcopy(CASES["BLOCKED_SHARE_POLICY"]), semantics=SEM5)
        for fn in (F.validate, F.run):
            with self.assertRaises(DeltaRefusal) as cm:
                fn(copy.deepcopy(p))
            self.assertEqual(cm.exception.code, "FPLAN_SEMANTICS")
        self.assertEqual(F.projection(p)["outcome"], {"state": "REFUSED_UNSUPPORTED_SEMANTICS"})

    def test_one_later_semantics_record_does_not_hide_the_other_plans(self):
        with tempfile.TemporaryDirectory() as td:
            dk = Desk(td); R.mark_isolated(dk.root, "test"); pj = P.create(dk, name="XB", question="q")
            ok = F.save(dk, CASES["SUPPORTED_FLOOR_NO_CASH"], F.preview(CASES["SUPPORTED_FLOOR_NO_CASH"])["token"], project=pj["id"])
            later = R.ResearchStore(dk.root).save("FUNDING_PLAN", dict(copy.deepcopy(CASES["BLOCKED_SHARE_POLICY"]), semantics=SEM5, project=pj["id"]), name="written by a later build")
            for lang, words in (("en", "a later version than this build reads"), ("fr", "une version plus récente que celle que cette version lit")):
                h = FV.v_funding(dk, lang, {"pid": [pj["id"]]}, "x"); h = h.decode() if isinstance(h, bytes) else h
                self.assertIn(f'data-plan-state="UNSUPPORTED_VERSION" data-plan="{later["id"]}"', h)
                self.assertIn(words, _html.unescape(h)); self.assertIn(SEM5, h); self.assertIn(ok["id"], h)
                self.assertNotRegex(re.sub(r"<[^>]+>", " ", h), r"100[ ,  ]000[ ,  ]000")
            with self.assertRaises(DeltaRefusal) as cm:                                     # opening that plan itself is still refused (typed)
                FV.v_funding(dk, "en", {"pid": [pj["id"]], "plan": [later["id"]]}, "x")
            self.assertEqual(cm.exception.code, "FPLAN_SEMANTICS")


if __name__ == "__main__":
    unittest.main()
