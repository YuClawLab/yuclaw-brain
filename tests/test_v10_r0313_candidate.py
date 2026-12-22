"""R03-13 W13-A: report-to-code bindings detect a stale suite report and a stale handoff hash. Built from a small fictional directory."""
import hashlib
import json
import pathlib

import pytest

from v9.delta import candidate_check as CC

FINAL = "a" * 40


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def build(root, *, report_commit=FINAL, meta_commit=FINAL, binding="TESTED_AT_FINAL", tested=FINAL, reason=None, scope=None, failed=False):
    root.mkdir(); (root / "evidence").mkdir(); (root / "HANDOFF.md").write_text("handoff")
    (root / "evidence/journey.json").write_text(json.dumps({"commit": report_commit, "ok": True})); (root / "evidence/suite.xml").write_text("<testsuite/>")
    (root / "evidence/suite.meta.json").write_text(json.dumps({"commit": meta_commit, "artifact_sha256": sha(root / "evidence/suite.xml"), "failed": failed}))
    files = [p for p in root.rglob("*") if p.is_file()]; (root / CC.PAYLOAD).write_text(json.dumps({"files": [{"path": str(p.relative_to(root)), "sha256": sha(p)} for p in files]}))
    man = {"final_commit": FINAL, "payload_sha256": sha(root / CC.PAYLOAD), "documents": [{"path": "HANDOFF.md", "sha256": sha(root / "HANDOFF.md")}], "claims": [{"id": "journeys", "artifact": "evidence/journey.json", "sha256": sha(root / "evidence/journey.json"), "binding": binding, "tested_commit": tested, "reason": reason, "scope": scope}, {"id": "suite", "artifact": "evidence/suite.xml", "sha256": sha(root / "evidence/suite.xml"), "binding": "TESTED_AT_FINAL", "tested_commit": FINAL, "meta_artifact": "evidence/suite.meta.json"}]}
    (root / CC.MANIFEST).write_text(json.dumps(man))


def test_consistent_candidate_passes(tmp_path):
    build(tmp_path / "c"); r = CC.check(tmp_path / "c"); assert r["result"] == "PASS" and r["claims"] == 2


def test_a_report_for_an_older_commit_is_detected_even_when_hashes_match(tmp_path):
    build(tmp_path / "c", report_commit="b" * 40); r = CC.check(tmp_path / "c"); assert r["result"] == "FAIL" and any(x.startswith("STALE_REPORT:journeys") for x in r["problems"])


def test_a_suite_report_from_an_older_commit_is_detected_through_its_meta(tmp_path):
    build(tmp_path / "c", meta_commit="b" * 40); r = CC.check(tmp_path / "c"); assert any(x.startswith("STALE_REPORT:suite") for x in r["problems"])


def test_a_changed_handoff_is_a_stale_document_hash(tmp_path):
    build(tmp_path / "c"); (tmp_path / "c/HANDOFF.md").write_text("edited after sealing"); r = CC.check(tmp_path / "c")
    assert any(x.startswith("STALE_DOCUMENT_HASH:HANDOFF.md") for x in r["problems"]) and any(x.startswith("PAYLOAD_CHANGED:HANDOFF.md") for x in r["problems"])


def test_reused_evidence_must_name_its_reason_and_scope(tmp_path):
    build(tmp_path / "c", binding="REUSED", tested="b" * 40, report_commit="b" * 40); r = CC.check(tmp_path / "c"); assert any(x.startswith("REUSE_NOT_LABELLED") for x in r["problems"])
    build(tmp_path / "d", binding="REUSED", tested="b" * 40, report_commit="b" * 40, reason="not rerun", scope="link crawl"); assert CC.check(tmp_path / "d")["result"] == "PASS"


def test_a_report_with_no_stated_commit_is_not_treated_as_final(tmp_path):
    build(tmp_path / "c"); m = json.loads((tmp_path / "c" / CC.MANIFEST).read_text()); m["claims"][1].pop("meta_artifact"); (tmp_path / "c" / CC.MANIFEST).write_text(json.dumps(m))
    assert any(x.startswith("UNVERIFIABLE_REPORT:suite") for x in CC.check(tmp_path / "c")["problems"])


def test_a_failed_run_cannot_be_reported_as_a_pass(tmp_path):
    build(tmp_path / "c", failed=True); assert any(x.startswith("FAILED_RUN_REPORTED_AS_PASS") for x in CC.check(tmp_path / "c")["problems"])


def test_an_extra_unlisted_file_is_reported(tmp_path):
    build(tmp_path / "c"); (tmp_path / "c/evidence/added.txt").write_text("x"); assert "NOT_IN_PAYLOAD:evidence/added.txt" in CC.check(tmp_path / "c")["problems"]
