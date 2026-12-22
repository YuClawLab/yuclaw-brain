"""R03-52 lead (Claude; developer evidence, not independent): L-ROLLBACK-R0352-FORMATS-01.

Found by the final rollback rehearsal (evidence_r0352_*/c/ROLLBACK_REHEARSAL_R03_52.json, operation B observation): a workspace in which
this build saved work holds research-record/2 lines (ENG-R0352-08). The sealed predecessor R03-51C refuses that research history
(RESEARCH_SCHEMA "unsupported research record schema 'yuclaw.research-record/2' (refused, not skipped)", observed on a disposable copy),
yet `rollback-check --target R03-51C` answered NO_KNOWN_DIFFERENCE for the same workspace. The established targets (R03-21F .. R03-51C) were
set before research-record/2 and the workspace start setting (desk/START_DEFAULTS.json, yuclaw.start-defaults/1, XP-PRIVATE-DEFAULT-01)
existed, and the check never looked at either.

Expected (independent of product output): every established target is older than R03-52, so
  - each research-record/2 line is a record that target does not read -> one REFUSED row for the research journal, naming the format and
    the number of /2 lines (counted here from the file bytes), and the verdict is UNSAFE;
  - a start setting is a file that target has no reader for -> one SILENTLY_IGNORED row naming the profile the workspace asks for;
  - a journal of research-record/1 lines only, and a fresh practice workspace, add no row (NO_KNOWN_DIFFERENCE stays where it was);
  - the check writes nothing.
"""
import contextlib
import io
import json
import pathlib
import shutil
import tempfile
import unittest

from v9.delta import cli, practice as PR, research as R, rollback as RB, workspace as w

BODY = lambda n: {"text": f"fictional note {n}", "about": "ZZFIX (fictional)"}                     # noqa: E731
V2 = "yuclaw.research-record/2"


def tree(p):
    p = pathlib.Path(p)
    return {str(q.relative_to(p)): q.read_bytes() for q in sorted(p.rglob("*")) if q.is_file()}


def v1_line(n):
    rec = {"schema": "yuclaw.research-record/1", "kind": "NOTE", "id": f"NT-{n}", "revision": 1, "parent_revision": None, "name": "", "supersedes": None,
           "is_owner_decision": False, "body": BODY(n)}
    rec["record_digest"] = w.digest({k: v for k, v in rec.items() if k != "id"}); rec["created_at"] = "2026-12-01T00:00:00Z"
    return json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n"


def rbk(ws, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli.main(["rollback-check", "--workspace", str(ws), *args])
        except SystemExit as exc:
            rc = exc.code
    return rc, out.getvalue(), err.getvalue()


class NewFormats(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0352lead_rb_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ws(self, name):
        p = self.tmp / name; PR.init(p); return p, p / "desk"

    def test_research_record_2_is_refused_by_every_established_target(self):
        p, desk = self.ws("newer é")
        st = R.ResearchStore(desk)
        for i in range(3):
            st.save("NOTE", BODY(i))
        jl = desk / "review" / "research.jsonl"
        n2 = sum(1 for ln in jl.read_bytes().splitlines() if ln.strip() and json.loads(ln).get("schema") == V2)
        self.assertGreaterEqual(n2, 3)
        before = tree(p)
        for t in RB.TARGETS:
            res = RB.check(p, t)
            rows = [x for x in res["records"] if x["kind"] == "RESEARCH"]
            self.assertEqual([(x["outcome"], x["why"], x["format"], x["detail"].get("lines")) for x in rows],
                             [("REFUSED", "RESEARCH_FORMAT_NOT_READ", V2, n2)], t)
            self.assertEqual(res["verdict"], "UNSAFE", t)
        self.assertEqual(tree(p), before, "the check wrote into the workspace")
        for lang in ("en", "fr"):
            txt = RB.text(RB.check(p, "R03-51C"), lang)
            self.assertIn("research-record/2", txt); self.assertIn(str(n2), txt)
            if lang == "fr":
                self.assertIn("RESEARCH review/research.jsonl :", txt)
        rc, out, err = rbk(p, "--target", "R03-51C", "--json")
        self.assertEqual(json.loads(out)["verdict"], "UNSAFE", err)

    def test_research_record_1_only_adds_no_row(self):
        p, desk = self.ws("older")
        (desk / "review").mkdir(exist_ok=True); (desk / "review" / "research.jsonl").write_text(v1_line(1) + v1_line(2))
        self.assertEqual([r["schema"] for r in R.ResearchStore(desk).records()], ["yuclaw.research-record/1"] * 2)
        res = RB.check(p, "R03-51C")
        self.assertEqual([x for x in res["records"] if x["kind"] in ("RESEARCH", "START_SETTING")], [])
        self.assertEqual(res["verdict"], "NO_KNOWN_DIFFERENCE")

    def test_a_fresh_workspace_stays_no_known_difference(self):
        p, _ = self.ws("fresh")
        for t in RB.TARGETS:
            self.assertEqual(RB.check(p, t)["verdict"], "NO_KNOWN_DIFFERENCE", t)

    def test_start_setting_is_silently_ignored_by_every_established_target(self):
        p = self.tmp / "private é"
        rc, out, err = rbk_init(p)
        self.assertEqual(rc, 0, err); self.assertTrue((p / "desk" / "START_DEFAULTS.json").is_file())
        before = tree(p)
        for t in RB.TARGETS:
            res = RB.check(p, t)
            rows = [x for x in res["records"] if x["kind"] == "START_SETTING"]
            self.assertEqual([(x["outcome"], x["why"], x["detail"].get("current")) for x in rows], [("SILENTLY_IGNORED", "START_SETTING_NOT_READ", "private")], t)
            self.assertEqual(res["verdict"], "UNSAFE", t)
        self.assertEqual(tree(p), before)
        for lang in ("en", "fr"):
            self.assertIn("START_DEFAULTS.json", RB.text(RB.check(p, "R03-51C"), lang))

    def test_an_unreadable_start_setting_is_listed_not_read_as_absent(self):
        p, desk = self.ws("bad setting")
        (desk / "START_DEFAULTS.json").write_text("{not json")
        rows = [x for x in RB.check(p, "R03-51C")["records"] if x["kind"] == "START_SETTING"]
        self.assertEqual([(x["outcome"], x["why"]) for x in rows], [("NOT_ASSESSED", "RECORD_NOT_READABLE")])


def rbk_init(p):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = cli.main(["practice-init", str(p), "--private-by-default"])
        except SystemExit as exc:
            rc = exc.code
    return rc, out.getvalue(), err.getvalue()


if __name__ == "__main__":
    unittest.main()
