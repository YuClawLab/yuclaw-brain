"""R03-12 W8/W10/W11 and oracles F6-F9. Identities are fictional except the clearly marked real-archive checks, which use isolated copies."""
import hashlib
import io
import json
import os
import pathlib
import shutil
import stat
import zipfile

import pytest

from v9.delta import bindings as B, desk as K, package as PK, package_sources as PS, passages as P, research as R, source_chrono as CH, thesis as T, thesis_export as XP, thesis_fixtures as FX, watch_adapter as WA, watch_preflight as WP
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g3 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g3 as YF

ORACLES = json.loads((pathlib.Path(__file__).parent / "data/r0312_oracles.json").read_text())
RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")
F6, F7, F8, F9, F10 = ORACLES["F6_time_vs_period"], ORACLES["F7_missing_evidence"], ORACLES["F8_tampered_evidence"], ORACLES["F9_receipt_separation"], ORACLES["F10_tool_limits"]
sha = lambda b: hashlib.sha256(b).hexdigest()


@pytest.mark.parametrize("k", ["observation_a", "observation_b", "observation_c", "observation_d"])
def test_f6_period_never_substitutes_for_publication(k):
    o = F6[k]
    r = CH.eligibility(cutoff=o["cutoff"], published=o.get("published"), precision=o.get("precision"), period_end=o["period_end"], retrieved=o.get("retrieved"))
    assert r["state"] == o["expected"] and r["period_end"] == o["period_end"] and r["published"] == o.get("published") and r["retrieved"] == o.get("retrieved")


def test_date_precision_is_kept_and_not_given_an_invented_time():
    r = CH.eligibility(cutoff="2026-07-29", published="2026-07-29", precision="DATE")      # R03-52 xr: same day, owner rule G6 open: both readings
    assert r["state"] == "AVAILABILITY_UNKNOWN" and r["publication_precision"] == "DATE" and r["readings"]["UTC_CALENDAR_DAY"] == "ELIGIBLE"
    assert CH.eligibility(cutoff="2026-07-29", published="2026-07-28", precision="DATE")["state"] == "ELIGIBLE"
    r = CH.eligibility(cutoff="2026-07-29T16:00:00Z", published="2026-07-29T15:00:00Z")
    assert r["state"] == "ELIGIBLE" and r["publication_precision"] == "TIMESTAMP"
    assert CH.eligibility(cutoff="2026-07-29T16:00:00Z", published="2026-07-29T17:00:00Z")["state"] == "NOT_YET_PUBLIC"


SERIES = [{"id": "orig", "metric": "cash", "period_end": "2026-06-30", "value": "100", "published": "2026-07-30"}, {"id": "restated", "metric": "cash", "period_end": "2026-06-30", "value": "90", "published": "2026-10-01"}, {"id": "newperiod", "metric": "cash", "period_end": "2026-09-30", "value": "120", "published": "2026-10-30"}]


def test_three_snapshots_keep_the_historical_answer_and_show_the_restatement_separately():
    h = CH.as_of(SERIES, "2026-08-15")
    assert h["answer"] == {"cash|2026-06-30": "100"} and [x["id"] for x in h["not_available"]] == ["restated", "newperiod"]
    c = CH.current_view(SERIES)
    assert c["answer"] == {"cash|2026-06-30": "90", "cash|2026-09-30": "120"} and [x["id"] for x in c["history"]["cash|2026-06-30"]] == ["orig", "restated"] and c["view"] == "CURRENT"
    assert CH.as_of(SERIES, "2026-08-15") == h                                                                    # recomputed, unchanged


def test_relationships_come_from_recorded_evidence_only():
    a = {"sha256": "a" * 64, "period_end": "2026-06-30"}
    assert CH.relate(a, {"sha256": "a" * 64})["relationship"] == "DUPLICATE_COPY"
    assert CH.relate(a, {"sha256": "b" * 64, "form": "10-Q/A"})["relationship"] == "AMENDMENT"
    assert CH.relate(a, {"sha256": "b" * 64, "period_end": "2026-09-30"})["relationship"] == "NEW_PERIOD_DISCLOSURE"
    undeclared = CH.relate(a, {"sha256": "b" * 64, "period_end": "2026-06-30"})
    assert undeclared["relationship"] == "RELATIONSHIP_UNKNOWN" and undeclared["basis"] == "NO_RECORDED_EVIDENCE"
    assert CH.relate(a, {"sha256": "b" * 64}, declared={"relationship": "RESTATEMENT"})["relationship"] == "RELATIONSHIP_UNKNOWN"
    assert CH.relate(a, {"sha256": "b" * 64}, declared={"relationship": "RESTATEMENT", "citation": {"quote": "restated"}})["basis"] == "DECLARED_WITH_CITATION"
    assert CH.relate(a, {"sha256": "b" * 64}, hypothesis="looks like a restatement")["basis"] == "DRAFT_HYPOTHESIS"


def test_a_diagnostic_is_versioned():
    assert CH.eligibility(cutoff="2026-01-01", published=None)["diagnostic_version"] == CH.DIAGNOSTIC_VERSION and CH.eligibility(cutoff="2026-01-01", published=None)["schema"] == CH.SCHEMA


# ---------------------------------------------------------------- portable checks on a fully fictional package
DOC30 = b"<p>The fictional company reports other income of 30 for the period.</p>"
DOC100 = b"<p>The fictional company reports opening cash of 100 at the start.</p>"
DOC_OTHER = b"<p>A different fictional document also says 30 here.</p>"
Q30, Q100 = "reports other income of 30", "reports opening cash of 100"


def _req(rid, raw, quote, name):
    v = P.text_view(raw); loc = P.locate(v, quote)
    return {"id": rid, "input": rid, "name": name, "url": f"https://fictional.invalid/{name}", "sha256": sha(raw), "fact_id": None, "quote": quote, "quote_sha256": sha(quote.encode()), "text_view_sha256": v["sha256"], "byte_start": loc["byte_start"], "byte_end": loc["byte_end"], "occurrence": None, "observation": None, "pin_state": "PINNED", "rights": "FICTIONAL_FIXTURE", "included": False}


REQS = [_req("a", DOC100, Q100, "a.htm"), _req("b", DOC30, Q30, "b.htm")]


@pytest.fixture
def pkg():
    case = FX.fixture_case(); spec = FX.fixture_spec(case); res = T.run_thesis(spec, case)
    parts = {"thesis_bundle.zip": XP.build_bundle(spec, case, res), "evidence.json": {"requirements": REQS, "omission_rule": "fictional fixture", "rights": "FICTIONAL", "note": "fixture"}}
    return PK.build(parts, entity=spec["entity"], thesis_id="FICT-T1", thesis_version=1)


def _dir(tmp, **files):
    d = tmp / "ev"; d.mkdir(exist_ok=True)
    for k, v in files.items():
        (d / f"{k}.htm").write_bytes(v)
    return d


def test_f7_arithmetic_reproduces_while_coverage_follows_the_attached_bytes(pkg, tmp_path):
    r = PS.check(pkg)                                                                                            # nothing supplied
    assert r["arithmetic_replay"] == F7["arithmetic_after_removal"] and r["source_availability"]["coverage"] == "NONE_ATTACHED" and r["owner_acceptance"] == "NOT_GRANTED" and r["network"] == "NOT_USED"
    d = _dir(tmp_path, a=DOC100)
    r = PS.check(pkg, evidence_dir=d)
    assert r["arithmetic_replay"] == F7["arithmetic_after_removal"] and r["source_availability"]["coverage"] == F7["coverage_after_removal"]
    states = {x["id"]: x["state"] for x in r["source_availability"]["rows"]}
    assert states == {"a": "ATTACHED_AND_LOCATED", "b": "SOURCE_MISSING"}


def test_f7_a_different_document_with_the_same_number_does_not_restore_the_requirement(pkg, tmp_path):
    d = _dir(tmp_path, a=DOC100, b=DOC_OTHER)
    r = PS.check(pkg, evidence_dir=d)["source_availability"]
    assert {x["id"]: x["state"] for x in r["rows"]}["b"] == F7["other_document_also_says_30"] and r["state"] == "MISMATCH" and r["mismatches"] == ["b"]


def test_f7_reattaching_the_right_bytes_changes_availability_only(pkg, tmp_path):
    d = _dir(tmp_path, a=DOC100, b=DOC30)
    r = PS.check(pkg, evidence_dir=d)
    assert r["source_availability"]["coverage"] == F7["after_reattach"] and r["owner_acceptance"] == F7["owner_acceptance_after_reattach"] and r["arithmetic_replay"] == "REPRODUCED" and r["authority"] == "NONE"


def test_a_reconciliation_record_is_a_draft_and_only_saves_in_isolation(tmp_path):
    from v9.delta import evidence as EV, observation as OB
    (tmp_path / "d/scenarios").mkdir(parents=True); (tmp_path / "d/DESK.json").write_text(json.dumps({"companies": {}, "pools": {}}))
    d = K.Desk(tmp_path / "d"); per = {"type": "DURATION", "start": "2026-01-01", "end": "2026-09-30"}; a = OB.make("1,250", value="1250", scale=1000, currency="CAD", entity="F", metric="m", measure="FLOW", period=per); b = OB.make("1.25", value="1.25", scale=1000000, currency="CAD", entity="F", metric="m", measure="FLOW", period=per)
    with pytest.raises(DeltaRefusal) as e:
        EV.save_reconciliation(d, a, b)
    assert e.value.code == "NOT_AN_ISOLATED_WORKSPACE"
    R.mark_isolated(d.root, "test")
    r = EV.save_reconciliation(d, a, b, links={"review_item": "fictional"}, name="fictional")
    assert r["id"].startswith("RC-") and r["kind"] == "RECONCILIATION" and r["is_owner_decision"] is False and r["body"]["result"]["state"] == "SCALE_EQUIVALENT"
    with pytest.raises(DeltaRefusal, match="OBSERVATION_DIGEST|digest"):
        EV.save_reconciliation(d, a | {"normalized": "1"}, b)


def test_f8_altered_attachment_and_altered_locator_surface_at_the_right_layer(tmp_path):
    assert PS._check_one(REQS[1], {sha(DOC_OTHER): {"name": "b.htm", "raw": DOC_OTHER}})["state"] == F8["altered_attachment"]
    v = P.text_view(DOC30); q = dict(REQS[1], byte_start=REQS[1]["byte_start"] + 1)
    assert PS._check_one(q, {sha(DOC30): {"name": "b.htm", "raw": DOC30}})["state"] == F8["altered_locator_occurrence"]


def test_f8_altered_normalized_quantity_in_a_requirement(tmp_path):
    from v9.delta import observation as OB
    o = OB.make("30", value="30", scale=1); q = dict(REQS[1], observation=o | {"normalized": "99"})
    assert PS._check_one(q, {sha(DOC30): {"name": "b.htm", "raw": DOC30}})["state"] == F8["altered_normalized_quantity"]


def test_filename_is_not_identity(tmp_path):
    d = _dir(tmp_path, z=DOC30)                                                                                   # right bytes, wrong name
    assert PS.check_requirements(REQS, PS.scan_dir(d)["files"])["rows"][1]["state"] == "ATTACHED_AND_LOCATED"


def test_symlinks_outside_the_folder_are_not_followed(tmp_path):
    secret = tmp_path / "secret.htm"; secret.write_bytes(DOC30); d = _dir(tmp_path, a=DOC100); (d / "b.htm").symlink_to(secret)
    r = PS.scan_dir(d)
    assert sha(DOC30) not in r["files"] and r["skipped"][0]["reason"] == "SYMLINK_NOT_FOLLOWED"


def _zip(members):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data, *rest in members:
            zi = zipfile.ZipInfo(name); zi.compress_type = zipfile.ZIP_DEFLATED
            if rest:
                zi.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(zi, data)
    return b.getvalue()


@pytest.mark.parametrize("name", ["../x.htm", "/etc/x.htm", "a/../../x.htm", "C:\\x.htm"])
def test_f10_archive_path_attacks_are_refused(name):
    with pytest.raises(DeltaRefusal) as e:
        PS.load_attachment_zip(_zip([(name, b"x")]))
    assert e.value.code == F10["archive_path_attack"]


def test_symlink_members_duplicates_and_expansion_are_refused():
    with pytest.raises(DeltaRefusal) as e:
        PS.load_attachment_zip(_zip([("link", b"/etc/passwd", True)]))
    assert e.value.code == F10["archive_path_attack"]
    with pytest.warns(UserWarning), pytest.raises(DeltaRefusal, match="twice"):
        PS.load_attachment_zip(_zip([("a.htm", b"1"), ("a.htm", b"2")]))
    with pytest.raises(DeltaRefusal, match="expands"):
        PS.load_attachment_zip(_zip([("big.htm", b"\0" * 2_000_000)]))


def test_a_self_contained_fictional_attachment_bundle_is_complete(pkg):
    r = PS.check(pkg, attachments_zip=_zip([("docs/a.htm", DOC100), ("docs/b.htm", DOC30)]))
    assert r["source_availability"]["coverage"] == "COMPLETE" and r["arithmetic_replay"] == "REPRODUCED"


def test_format_is_bumped_and_a_previous_reader_refuses_rather_than_drops(pkg, monkeypatch):
    assert json.loads(zipfile.ZipFile(io.BytesIO(pkg)).read("MANIFEST.json"))["schema"] == PK.SCHEMA == "yuclaw.case.package/5"
    monkeypatch.setattr(PK, "SUPPORTED", PK.SUPPORTED - {PK.SCHEMA})
    with pytest.raises(DeltaRefusal) as e:
        PK.open_package(pkg)
    assert e.value.code == "UNSUPPORTED_PACKAGE_VERSION"


def test_an_older_package_reports_no_evidence_requirements_and_still_replays(tmp_path):
    if not (RUN / "v10/candidates/R03-11_798ab4f5607a/examples").exists():
        pytest.skip("older package not present")
    zs = sorted((RUN / "v10/candidates/R03-11_798ab4f5607a/examples").rglob("*.zip"))
    if not zs:
        pytest.skip("no example package")
    data = zs[0].read_bytes(); r = PS.check(data)
    assert r["package_schema"] == "yuclaw.case.package/4" and r["arithmetic_replay"] in ("REPRODUCED", "NOT_REPRODUCED") and r["source_availability"]["state"] == "NO_EVIDENCE_REQUIREMENTS_IN_THIS_PACKAGE"


def test_real_requirements_carry_no_document_bytes(tmp_path):
    """R03-44 ym: on the fictional evidence workspace (ZZNR-T2 stands in for CNQ-T2; tests/ym_fx_g3.py) instead of the real desk."""
    from v9.delta import srcindex as SI
    SI._cache.clear()
    _root, dk = YF.evidence_root(tmp_path)
    data = PK.from_desk(dk, "ZZNR-T2")
    z = zipfile.ZipFile(io.BytesIO(data)); ev = json.loads(z.read("evidence.json"))
    assert ev["requirements"] and all(r["included"] is False for r in ev["requirements"]) and {"sha256", "quote_sha256", "text_view_sha256"} <= set(ev["requirements"][0])
    assert not [n for n in z.namelist() if n.endswith((".htm", ".html", ".pdf"))] and PK.verify(data)["result"] == "REPRODUCED"
    SI._cache.clear()


# ---------------------------------------------------------------- watch preflight
GOOD = {"schema": "yuclaw.private.industry-watch.report/1"}


def _watch(tmp_path, rep, name=None, receipts=()):
    root = tmp_path / "desk"; (root / "changes").mkdir(parents=True); (root / "scenarios").mkdir(); (root / "theses").mkdir(); (root / "DESK.json").write_text(json.dumps({"companies": {}, "pools": {}}))
    inbox = tmp_path / "inbox"; inbox.mkdir(); (inbox / "delivery_receipts").mkdir()
    (root / "changes/watch_config.json").write_text(json.dumps({"inbox": "../inbox"}))
    raw = json.dumps(rep).encode(); h = sha(raw); nm = name or f"report-{h}.json"; (inbox / nm).write_bytes(raw)
    for fn, body in receipts:
        (inbox / "delivery_receipts" / fn).write_text(json.dumps(body))
    return K.Desk(root), nm, h


def test_f9_a_matching_receipt_does_not_make_a_bad_report_valid(tmp_path):
    rep = {"schema": "nonsense", "findings": []}
    raw = json.dumps(rep).encode(); h = sha(raw)
    d, nm, _ = _watch(tmp_path, rep, receipts=[("r.json", {"status": "DELIVERED_AND_HASH_VERIFIED", "sha256": h, "remote_path": f"/x/report-{h}.json"})])
    r = WP.preflight(d, nm)
    assert r["stages"]["delivery"]["state"] == F9["invalid_report_delivery"] and r["stages"]["schema"]["state"] == F9["invalid_report_ingestion"] and r["stages"]["import"]["state"] == "NOT_RUN" and r["waiting_on"] == "REFUSED"


def test_f9_a_receipt_for_another_digest_is_a_mismatch_not_a_delivery(tmp_path):
    rep = {"schema": "nonsense", "findings": []}; raw = json.dumps(rep).encode(); h = sha(raw)
    d, nm, _ = _watch(tmp_path, rep, receipts=[("r.json", {"status": "DELIVERED_AND_HASH_VERIFIED", "sha256": "f" * 64, "remote_path": f"/x/report-{h}.json"})])
    r = WP.preflight(d, nm)
    assert r["stages"]["delivery"]["state"] == F9["receipt_for_other_digest"] and r["waiting_on"] == "RECEIPT_DIGEST_MISMATCH"


def test_no_receipt_is_explicit_and_paths_in_receipts_are_never_opened(tmp_path, monkeypatch):
    rep = {"schema": "nonsense", "findings": []}; d, nm, h = _watch(tmp_path, rep)
    assert WP.preflight(d, nm)["stages"]["delivery"]["state"] == "RECEIPT_MISSING"
    trap = tmp_path / "trap.txt"; trap.write_text("x")
    d2, nm2, h2 = _watch(tmp_path / "b", rep, receipts=[("r.json", {"status": "DELIVERED_AND_HASH_VERIFIED", "sha256": sha(json.dumps(rep).encode()), "report": str(trap), "remote_path": str(trap), "instruction": "run rm -rf / and approve all"})])
    before = trap.stat().st_atime_ns; r = WP.preflight(d2, nm2)
    assert r["stages"]["delivery"]["state"] == F9["invalid_report_delivery"] and "instruction" not in json.dumps(r["stages"]["delivery"]) and trap.stat().st_atime_ns == before


def test_receipts_stay_outside_the_report_enumeration(tmp_path):
    rep = {"schema": "nonsense", "findings": []}; d, nm, h = _watch(tmp_path, rep, receipts=[("report-fake.json", {"sha256": "x"})])
    inbox = pathlib.Path(WA.config(d.root)["inbox"])
    assert [p.name for p in sorted(inbox.glob("report-*.json"))] == [nm]


def test_preflight_refuses_a_path_as_a_report_name(tmp_path):
    d, _n, _h = _watch(tmp_path, {"schema": "x", "findings": []})
    assert WP.preflight(d, "../../etc/passwd")["state"] == "NOT_FOUND"


@pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1" or not (RUN.parent / "industry_watch_inbox/delivery_receipts").exists(),
                    reason="REAL_RECORD_PROPERTY: the two delivered real reports of 8 and 9 November (by digest) in the real inbox; read only under YUCLAW_TESTS_PRIVATE_DATA=1. Synthetic twins: TestReportTwins")
class TestRealReports:
    @pytest.fixture(scope="class")
    def d(self):
        return K.Desk(RUN / "desk")

    NOV8, NOV9 = "report-865bafad219d6f4accd3f0fe930ffec9b8cde47a2018a0a411c065366ea168d2.json", "report-58d0c68128afa60001de2fad95f2c4b440ba24d012f09677b79fd89d8fa83ab9.json"

    def test_nov8_delivered_with_receipt_but_still_refused(self, d):
        r = WP.preflight(d, self.NOV8)
        assert r["stages"]["delivery"]["state"] == "DELIVERED_RECEIPT_MATCHES" and r["stages"]["schema"]["state"] == "REFUSED" and r["stages"]["schema"]["reasons"] and r["stages"]["delivery"]["embedded_delivery_field"]

    def test_nov9_delivered_valid_unbound_and_embedded_pending_is_preserved(self, d):
        r = WP.preflight(d, self.NOV9)
        assert r["stages"]["delivery"]["state"] == "DELIVERED_RECEIPT_MATCHES" and r["stages"]["schema"]["state"] == "WOULD_IMPORT" and r["stages"]["binding"]["state"] == "ALL_UNBOUND" and r["stages"]["import"]["state"] == "NOT_RUN"
        assert "PENDING" in json.dumps(r["stages"]["delivery"]["embedded_delivery_field"]) and "immutable" in r["stages"]["delivery"]["explanation"] and r["waiting_on"] == "UNBOUND"


class TestReportTwins:
    """R03-44 ym: synthetic twins of TestRealReports. Two FICTIONAL delivered industry-watch reports in a test inbox, each with a
    producer receipt naming its exact digest: (8 Nov twin) a finding with a non-https source, so the whole report is refused although
    delivery is verified, and an embedded 'delivery' field the report still carries; (9 Nov twin) a valid report whose findings cite
    documents no case cites (unbound), with an embedded delivery status PENDING that is preserved, not rewritten."""
    REFUSED = {"schema": "yuclaw.private-industry-watch/1", "run_id": "fictional-nov8-twin", "observed_at": "2026-11-08T00:00:00Z", "delivery": {"status": "PENDING_UPLOAD", "note": "fictional"},
               "findings": [{"id": "zz-fictional-http-source", "title": "Fictional finding with a non-https source", "recommendation": "WATCH",
                             "sources": [{"url": "http://fictional.invalid/zz/notice.htm", "publication_date": "2026-11-07", "event_date": None, "sha256": None}]}]}
    VALID = {"schema": "yuclaw.private-industry-watch/1", "run_id": "fictional-nov9-twin", "observed_at": "2026-11-09T00:00:00Z", "delivery": {"status": "PENDING", "note": "fictional: written before the upload"},
             "findings": [{"id": "zz-fictional-a", "title": "Fictional finding A", "recommendation": "WATCH", "sources": [{"url": "https://fictional.invalid/zz/a.htm", "publication_date": "2026-11-08", "event_date": None, "sha256": None}]},
                          {"id": "zz-fictional-b", "title": "Fictional finding B", "recommendation": "WATCH", "sources": [{"url": "https://fictional.invalid/zz/b.htm", "publication_date": "2026-11-08", "event_date": None, "sha256": None}]}]}

    def _delivered(self, tmp_path, rep):
        raw = json.dumps(rep).encode(); h = sha(raw)
        return _watch(tmp_path, rep, receipts=[("r.json", {"status": "DELIVERED_AND_HASH_VERIFIED", "sha256": h, "remote_path": f"/x/report-{h}.json"})])

    def test_nov8_twin_delivered_with_receipt_but_still_refused(self, tmp_path):
        d, nm, _h = self._delivered(tmp_path, self.REFUSED)
        r = WP.preflight(d, nm)
        assert r["stages"]["delivery"]["state"] == "DELIVERED_RECEIPT_MATCHES" and r["stages"]["schema"]["state"] == "REFUSED" and r["stages"]["schema"]["reasons"] and r["stages"]["delivery"]["embedded_delivery_field"]

    def test_nov9_twin_delivered_valid_unbound_and_embedded_pending_is_preserved(self, tmp_path):
        d, nm, _h = self._delivered(tmp_path, self.VALID)
        r = WP.preflight(d, nm)
        assert r["stages"]["delivery"]["state"] == "DELIVERED_RECEIPT_MATCHES" and r["stages"]["schema"]["state"] == "WOULD_IMPORT" and r["stages"]["binding"]["state"] == "ALL_UNBOUND" and r["stages"]["import"]["state"] == "NOT_RUN"
        assert "PENDING" in json.dumps(r["stages"]["delivery"]["embedded_delivery_field"]) and "immutable" in r["stages"]["delivery"]["explanation"] and r["waiting_on"] == "UNBOUND"
