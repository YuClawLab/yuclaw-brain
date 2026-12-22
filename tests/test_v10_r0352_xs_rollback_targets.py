"""R03-52 xs (XS-OI-02 / R0352-XS-RBK-TARGETS-01): rollback-check targets R03-45C, R03-48C, R03-49C, R03-50C and R03-51C.

Before: every build after R03-44C was refused ROLLBACK_TARGET ("reading not established"), so operation B could not be answered for the most
likely rollback targets. Each is now established from its own frozen/sealed evidence (candidate folder: commit + wheel sha256 = wheel bytes,
listings consistent, named by its round's final report or the external seal; read-only: tools/r0352/establish_targets_r0352.py) and its
reading of every record family was observed on throwaway copies with its installed reader (evidence W/rollback_targets/). Candidates that
were superseded inside their round stay refused, by name, with the reason.
Expected values below are copied from the candidate folders' CANDIDATE.json (independent of the product)."""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

from v9.delta import cli, desk as K, fplan as FP, practice as PR, rollback as RB, rproject as P

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EVIDENCE = {   # build: (candidate, commit, wheel sha256) from <candidate folder>/CANDIDATE.json and sha256 of its wheel
    "R03-45C": ("R03-45C_3ef5bacb1093", "3ef5bacb10931a554d389f71d129b4713dad971c", "3cb9747be83a23f8e9b28cc653afc68a14167badce7730c1f5025ce87f11657f"),
    "R03-48C": ("R03-48C_52b950d912fb", "52b950d912fb141e63390fa7dc981f8f084b1897", "b2cf402045b0024c5e99cdf74384e44aed23dafac326a552bc22aed19eb91e5a"),
    "R03-49C": ("R03-49C_553a3088a151", "553a3088a151a3818007f3ca3fbd96a5fa3301f2", "06059764263e95becdc3d233ab0fbad1dcceba5dfabf8bb4dba796565bdafa65"),
    "R03-50C": ("R03-50C_ae3b93abc745", "ae3b93abc74551a8bd0f790ff149c1db8888ee72", "b34b8d64ad550b317d28d5f43a2dc0f4e610e19bc815000088d077a9bf62a05a"),
    "R03-51C": ("R03-51C_bc0b96a63732", "bc0b96a637322e59f3067121825b311f5cb6b9fe", "6e4d534789fa1909f575332215c683bcb550cb0ff5bf4d820f7c23f681b586f9"),
}
SUPERSEDED_R0348C = "R03-48C_195221cb2bca"


def rbk(ws, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli.main(["rollback-check", "--workspace", str(ws), "--json", *args])
        except SystemExit as exc:
            rc = exc.code
    return rc, out.getvalue(), err.getvalue()


class NewTargets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.fresh = pathlib.Path(cls.tmp.name) / "fresh é"; PR.init(cls.fresh)
        cls.ws = pathlib.Path(cls.tmp.name) / "with 4.1 plan"; PR.init(cls.ws); d = K.Desk(cls.ws / "desk")
        from tests.test_v10_r0343_xd_alloc import plan as mandatory
        from tests.test_v10_r0349_wf_alloc_saved import stated
        from v9.delta import fstated as FS
        pr = P.create(d, name="rollback targets (fictional)", question="q"); p = mandatory("110"); v1 = FP.save(d, p, FP.preview(p)["token"], project=pr["id"])
        dr = FS.draft(FP.plan_body(v1), stated("110")["allocation"], None)
        cls.v2 = FP.save(d, dr, FP.preview(dr, target=v1)["token"], parent=v1, project=pr["id"], name=v1["name"])
        cls.sem = FP.plan_body(cls.v2).get("semantics")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_identity_is_the_sealed_evidence(self):
        for b, (cand, commit, wheel) in EVIDENCE.items():
            self.assertIn(b, RB.TARGETS, f"{b} is still not an established rollback target")
            t = RB.TARGETS[b]
            self.assertEqual((t["candidate"], t["commit"], t["wheel_sha256"]), (cand, commit, wheel))

    def test_each_new_target_answers_on_a_fresh_workspace(self):
        for b, (cand, _c, _w) in EVIDENCE.items():
            rc, out, err = rbk(self.fresh, "--target", b)
            self.assertEqual(rc, 0, err or out); d = json.loads(out)
            self.assertEqual(d["verdict"], "NO_KNOWN_DIFFERENCE"); self.assertEqual(d["target"]["build"], b)
            rc2, out2, err2 = rbk(self.fresh, "--target", cand)                  # by candidate id
            self.assertEqual(rc2, 0, err2); self.assertEqual(json.loads(out2)["target"]["identity_checked"], "CANDIDATE_ID")

    def test_a_4_1_plan_is_refused_by_the_builds_before_r0349_and_read_by_the_later_ones(self):
        self.assertEqual(self.sem, FP.SEMANTICS_V4S)
        for b in ("R03-45C", "R03-48C"):
            rows = [x for x in RB.check(self.ws, b)["records"] if x["id"] == self.v2["id"]]
            self.assertEqual([(x["outcome"], x["why"]) for x in rows], [("REFUSED", "FUNDING_PLAN_SEMANTICS_NOT_READ")], b)
        for b in ("R03-49C", "R03-50C", "R03-51C"):
            res = RB.check(self.ws, b)
            # R03-52 lead (L-ROLLBACK-R0352-FORMATS-01): this build saves research-record/2, which every established target refuses (whole history);
            # the 4.1 plan itself gives no row in these targets: that row is the only one.
            self.assertEqual([x for x in res["records"] if x["id"] == self.v2["id"]], [], b)
            self.assertEqual((res["verdict"], [x["why"] for x in res["records"]]), ("UNSAFE", ["RESEARCH_FORMAT_NOT_READ"]), b)

    def test_a_superseded_candidate_stays_refused_by_name_with_the_reason(self):
        rc, out, err = rbk(self.fresh, "--target", SUPERSEDED_R0348C)
        self.assertEqual(rc, 1); self.assertEqual(out, ""); e = json.loads(err)
        self.assertEqual(e["refusal"], "ROLLBACK_TARGET_IDENTITY"); self.assertIn("superseded", e["detail"]); self.assertIn(SUPERSEDED_R0348C, e["detail"])

    def test_names_that_are_not_established_stay_refused(self):
        for raw in ("R03-47", "R03-46C", "R03-52C"):
            rc, out, err = rbk(self.fresh, "--target", raw)
            self.assertEqual(rc, 1, raw); self.assertEqual(json.loads(err)["refusal"], "ROLLBACK_TARGET"); self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
