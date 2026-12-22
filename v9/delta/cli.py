"""python3 -m v9.delta  — demo | verify | thesis-verify | xl-template | xl-propose | xl-approve-fixture | xl-apply | status | show | queue | review-fact | serve | selftest.  Exit: 0 ok · 1 negative result · 2 usage · 3 environment."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import tempfile

from v9.delta.contracts import DeltaRefusal


def _term_json(obj, indent=2) -> str:
    """JSON for a terminal: readable non-ASCII text (accents, NBSP) as is, but bidi/zero-width/tag/C1-control characters written as
    \\uXXXX escapes (R03-17a). The decoded JSON value is unchanged; C0 controls are escaped by json itself."""
    from v9.delta.textsafe import SUSPICIOUS
    s = json.dumps(obj, indent=indent, ensure_ascii=False, default=str)
    return SUSPICIOUS.sub(lambda m: json.dumps(m.group(0))[1:-1], s)


def _p(obj):
    print(_term_json(obj))


def cmd_demo(a) -> int:
    from v9.delta import fixtures
    out = pathlib.Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    s = fixtures.run(a.workspace, str(out), lang=a.lang)
    _p(s)
    return 0 if s["verification"]["integrity"] == "PASS" and s["verification"]["arithmetic"] == "PASS" else 1


def cmd_verify(a) -> int:
    from v9.delta import export
    r = export.verify_packet(a.packet); _p(r)
    return 0 if r["integrity"] == "PASS" and r["arithmetic"] == "PASS" else 1


def cmd_status(a) -> int:
    from v9.delta.store import DeltaStore
    _p(DeltaStore(a.workspace, create=False).status()); return 0


def cmd_show(a) -> int:
    from v9.delta import export
    from v9.delta.store import DeltaStore
    _p(export.proposal_view(DeltaStore(a.workspace, create=False), a.proposal, a.lang)); return 0


def cmd_queue(a) -> int:
    from v9.delta import review
    from v9.delta.store import DeltaStore
    q = review.queue(DeltaStore(a.workspace, create=False), entity=a.entity, limit=a.limit)
    if a.out:
        out = pathlib.Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
        (out / f"{a.entity or 'all'}_review_queue.json").write_text(json.dumps(q, indent=2, ensure_ascii=False) + "\n")
        (out / f"{a.entity or 'all'}_review_queue.xlsx").write_bytes(review.queue_xlsx(q))
    _p({k: q[k] for k in ("count", "already_reviewed_skipped", "owner_labels_recorded", "instructions")}); return 0


def cmd_review_fact(a) -> int:
    """An owner fact decision from the terminal, in two runs: without --confirm it prints the exact payload and a
    confirmation code and writes nothing; with --confirm CODE (that code, for exactly this payload) it writes once."""
    from v9.delta import owner_auth as OA, review
    from v9.delta.store import DeltaStore
    st = DeltaStore(a.workspace, create=False)
    payload = review.decision_payload(st, fact_id=a.fact, decision=a.decision, reason=a.reason, corrected_value=a.corrected, error_codes=a.error_class or [])
    if not a.confirm:
        _p({"you_are_deciding": payload, "written": False, "confirmation_code": OA.confirmation_code("FACT_DECISION", payload, st.root),
            "next": "re-run the same command with --confirm <confirmation_code> to record exactly this decision"}); return 0
    auth = OA.terminal_authority(st.root, "FACT_DECISION", payload, a.confirm)
    _p(review.record(st, fact_id=a.fact, decision=a.decision, reviewer_label=a.reviewer, reason=a.reason, corrected_value=a.corrected, error_codes=a.error_class or [],
                     review_minutes=a.minutes, authority=auth)); return 0


def cmd_owner_status(a) -> int:
    from v9.delta import owner_auth as OA
    _p(OA.status(a.workspace)); return 0


def _serve_checked(workspace, out, port, host, **kw) -> int:
    """R03-21 W03: loopback only, an explicit existing workspace/desk (never created or seeded here), and a clear message when
    the port is taken (nothing is stopped; --port 0 picks any free loopback port)."""
    import errno as _errno
    from v9.delta import web
    if host not in web.LOOPBACK:
        raise DeltaRefusal("LOOPBACK_ONLY", f"the workbench listens on loopback only (127.0.0.1 or ::1), not {host!r}; nothing was started")
    if kw.get("desk_dir") and not (pathlib.Path(kw["desk_dir"]) / "DESK.json").is_file():
        raise DeltaRefusal("DESK_MISSING", f"{kw['desk_dir']} holds no DESK.json; give an existing desk (practice-init creates a new practice one); nothing was created")
    try:
        web.serve(workspace, out, port, host, _linlock=True, **kw)      # R03-52 xp: a locked start from the command line uses the Linux launcher
    except OSError as exc:
        if exc.errno == _errno.EADDRINUSE:
            raise DeltaRefusal("PORT_IN_USE", f"port {port} on {host} is already in use by another program; nothing was stopped. Choose another --port, or --port 0 for any free loopback port") from None
        raise
    return 0


def cmd_serve(a) -> int:
    return _serve_checked(a.workspace, a.out, a.port, a.host, batch_file=a.batch, brief_dir=a.brief, desk_dir=a.desk, egress_lock=getattr(a, "egress_lock", False) or None,
                          profile=getattr(a, "profile", None))


def cmd_start(a) -> int:
    """One local start command for an existing workspace folder (a practice-init folder or a customer folder laid out the same way):
    <dir>/research/ledger, <dir>/desk, <dir>/out. Loopback only; port 0 (default) = any free port, printed on start."""
    root = pathlib.Path(a.dir).expanduser()
    ledger, desk, out = root / "research" / "ledger", root / "desk", root / "out"
    for p_, what in ((ledger, "research/ledger"), (desk / "DESK.json", "desk/DESK.json")):
        if not p_.exists():
            raise DeltaRefusal("WORKSPACE_MISSING", f"{root} has no {what}; give an existing workspace folder (practice-init creates a practice one); nothing was created")
    if not out.is_dir():
        raise DeltaRefusal("WORKSPACE_MISSING", f"{root} has no out/ folder; nothing was created")
    return _serve_checked(str(ledger), str(out), a.port, a.host, desk_dir=str(desk), egress_lock=getattr(a, "egress_lock", False) or None, profile=getattr(a, "profile", None))


def cmd_protection_record(a) -> int:
    """Record one route-test receipt for the Protection page (R03-37 W05). Who checked is what the receipt says; nothing is authenticated."""
    from v9.delta import receipts as RC
    _p(RC.record(pathlib.Path(a.desk).resolve(), json.loads(pathlib.Path(a.receipt).read_text(encoding="utf-8")))); return 0


def cmd_installed(a) -> int:
    """What is installed: the yuclaw distribution, where v9.delta is imported from, the digest of its RECORD file, the interpreter and
    platform. Offline; reads only local metadata. R03-52 xs: the RECORD digest differs between two installs of the SAME wheel (the
    installer writes the folder into direct_url.json and the script's interpreter line), and the version 9.1.0 is shared by many
    builds; so the build is identified by `identity` (build_identity: the wheel digest the installer recorded, a folder-independent
    content digest, whether the files still match the record, the source commit, the private candidate it is). --expect-wheel
    SHA256|WHEEL_FILE exits 5 when the installed build is not that wheel (e.g. after pip kept an older 9.1.0 as "already installed")."""
    import hashlib as _h, importlib.metadata as _md, platform as _pl
    import v9.delta as _vd
    try:
        dist = _md.distribution("yuclaw"); rec = dist.read_text("RECORD") or ""; version = dist.version
        loc = str(pathlib.Path(dist.locate_file("")).resolve())
    except _md.PackageNotFoundError:
        rec, version, loc = "", None, None
    mod = str(pathlib.Path(_vd.__file__).resolve())
    out = {"yuclaw": version, "installed_at": loc, "v9_delta_imported_from": mod, "imports_from_installed_wheel": bool(loc) and mod.startswith(loc),
           "record_sha256": _h.sha256(rec.encode()).hexdigest() if rec else None, "record_files": len([l for l in rec.splitlines() if l.strip()]),
           "python": sys.version.split()[0], "executable": sys.executable, "platform": _pl.platform(), "machine": _pl.machine()}
    from v9.delta import build_identity as BI                                   # R03-52 xs: what tells 9.1.0 builds apart
    out["identity"] = BI.of_distribution(dist) if version else {"version": None, "version_note": BI.VERSION_NOTE["en"]}
    out["identity"]["source"] = BI.source()
    want = getattr(a, "expect_wheel", None)
    if want:
        probs = BI.expect(out["identity"], want) if version else ["NOT_INSTALLED: no installed yuclaw distribution"]
        out["expect_wheel"] = {"result": "SAME_WHEEL" if not probs else "NOT_THAT_WHEEL", "problems": probs}
    if getattr(a, "reader_check", False):                                     # R03-49 wm: start-up check of the protected reader on this platform
        out["reader"] = reader_check()
        _p(out)
        return 1 if not version else 5 if out.get("expect_wheel", {}).get("problems") else (0 if out["reader"]["available"] else 3)
    _p(out)
    return 1 if not version else 5 if out.get("expect_wheel", {}).get("problems") else 0


def reader_check() -> dict:
    """The protected reader's live check on this computer (Linux: Landlock + seccomp; macOS: the system sandbox), as a start-up
    report: backend, available, reason, failed requirements, policy identity. Runs harmless local canaries; reads no user file."""
    from v9.delta import isolation as ISO
    cap = ISO.capability(refresh=True); b = ISO.backend()
    r = {"backend": b, "available": bool(cap.get("available")), "reason": cap.get("reason"), "failed_requirements": cap.get("failed_requirements"),
         "policy_identity": cap.get("policy_identity"), "checked_at": cap.get("checked_at"), "platform": cap.get("platform"), "build": cap.get("build")}
    if b == "linux-landlock":
        r["landlock_abi"] = cap.get("landlock_abi")
    elif b == "macos-seatbelt":
        from v9.delta import iso_mac
        r["macos"] = iso_mac.state_summary(cap)
        r["observed"] = cap.get("observed"); r["parent_observed"] = cap.get("parent_observed")
    return r


def cmd_guide(a) -> int:
    p = pathlib.Path(__file__).resolve().parent / "resources" / f"QUICKSTART_{a.lang.upper()}.md"
    print(p.read_text(encoding="utf-8")); return 0


def cmd_thesis_verify(a) -> int:
    from v9.delta import thesis_export
    r = thesis_export.verify_bundle(pathlib.Path(a.bundle).read_bytes()); _p(r)
    return 0 if r["integrity"] == "PASS" and r["arithmetic"] == "PASS" and r["chronology"] == "PASS" else 1


def cmd_package_verify(a) -> int:
    from v9.delta import package
    try:
        r = package.verify(pathlib.Path(a.package).read_bytes())
    except Exception as exc:                                                  # explicit refusal, never a silent partial read
        _p({"result": "REFUSED", "reason": str(exc)}); return 2
    _p(r)
    return 0 if r["result"] == "REPRODUCED" else 1


def cmd_scenario_verify(a) -> int:
    from v9.delta import scenario_package
    r = scenario_package.verify(pathlib.Path(a.package).read_bytes()); _p(r)
    return {"REPRODUCED": 0, "NOT_REPRODUCED": 1}.get(r["result"], 2)


def cmd_watch_import(a) -> int:
    from v9.delta import watch_adapter as WA
    r = WA.import_reports(pathlib.Path(a.desk), inbox=a.inbox, limit=a.limit, offline=a.offline or None)
    _p({k: r[k] for k in ("inbox", "inbox_present", "counts")} | {"reports": [{"file": x["file"], "state": x["state"], "findings": [(f["finding_id"], f["state"]) for f in x.get("findings", [])]} for x in r["reports"]]})
    return 0 if not r["counts"].get("reports_failed") else 1


def cmd_selftest(a) -> int:
    from v9.delta import fixtures
    with tempfile.TemporaryDirectory(prefix="yuclaw-delta-selftest-") as d:
        s = fixtures.run(f"{d}/ws", d)
        checks = {"y1_base_cash_4": s["y1_base"]["cash_after_committed_uses"]["value"] == "4",
                  "y1_base_per_share_0.4": s["y1_base"]["cash_per_diluted_share"]["value"] == "0.4",
                  "y1_expansion_cash_1": s["y1_expansion"]["cash_after_committed_uses"]["value"] == "1",
                  "y1_expansion_per_share_0.0833": s["y1_expansion"]["cash_per_diluted_share"]["value"].startswith("0.0833333333"),
                  "relative_-79.1667": s["effects_y1"]["cash_per_diluted_share"]["relative"]["value_percent"] == "-79.1667",
                  "hurdle_35.8_gap_3.8": s["hurdle_y1_0_40"]["required_operating_cash_usd_million"] == "35.8" and s["hurdle_y1_0_40"]["gap_usd_million"] == "3.8",
                  "packet_integrity": s["verification"]["integrity"] == "PASS", "packet_arithmetic": s["verification"]["arithmetic"] == "PASS",
                  "approval_bound": s["verification"]["approval"] == "BOUND_APPROVE", "replay_idempotent": s["replay_idempotent"],
                  "second_apply_refused": s["refusals"].get("second_apply") == "ALREADY_APPLIED", "stale_unrelated_refused": s["refusals"].get("approve_stale_unrelated_proposal") == "STALE_PROPOSAL",
                  "unrelated_assumptions_survive": s["unrelated_assumption_survived"]}
        _p({"selftest": checks, "all_pass": all(checks.values()), "fictional": True})
        return 0 if all(checks.values()) else 1


def _xl_ctx(a):
    from v9.delta import desk as K, workbook_view as WV
    return K.Desk(a.desk), WV


def cmd_xl_template(a):
    """Write a template-1 workbook from a thesis's EARLIER case version (what a customer workbook looked like before the change)."""
    from v9.delta import xlupdate as X
    d, WV = _xl_ctx(a); (so, co), _new, _cur = WV.pair(d, a.company.upper(), a.thesis)
    f = X.flows(so, co); data = X.make_template(so, co, f["values"], f["periods"], title=a.title, lang=a.lang)
    out = pathlib.Path(a.out)
    if out.exists():
        raise DeltaRefusal("OUTPUT_EXISTS", str(out))
    out.write_bytes(data); _p({"written": str(out), "sha256": X._sha(data), "periods": f["periods"]}); return 0


def cmd_xl_propose(a):
    d, WV = _xl_ctx(a); data, wbv, p, st, out_dir, *_ = WV.build(d, a.company.upper(), a.thesis, a.workbook)
    from v9.delta import xlupdate as X
    if a.out:
        out = pathlib.Path(a.out)
        if out.exists():
            raise DeltaRefusal("OUTPUT_EXISTS", str(out))
        out.write_bytes(X.draft_zip(p, a.lang))
    _p({"proposal_digest": p["proposal_digest"], "status": p["status"], "changes": [(c["cell"], c["name"], c["old"], c["new"]) for c in p["changes"]],
        "consequence": p["consequence"]["before"]["status"] + " -> " + p["consequence"]["after"]["status"], "approval": (st.current(p) or {}).get("approval_id"), "draft": a.out}); return 0


def cmd_xl_approve_fixture(a):
    """Record a FICTIONAL approval in a fixture approval store (FIXTURE.txt present). Real owner approvals are not made here."""
    d, WV = _xl_ctx(a); data, wbv, p, st, *_ = WV.build(d, a.company.upper(), a.thesis, a.workbook)
    if not st.fixture:
        raise DeltaRefusal("FIXTURE_STORE", "this desk's approval store is not a fixture store: real approvals are the owner's action")
    _p(st.record(p, approval_id=a.approval_id, approver_label=a.label, fictional=True)); return 0


def cmd_xl_approve(a):
    """The owner's workbook-copy decision from the terminal, in two runs (no password): without --confirm it prints exactly
    what the copy will contain and a confirmation code and writes nothing; with --confirm CODE it records the approval for
    that exact proposal, writes the new copy (the original is never written) and recalculates it."""
    from v9.delta import owner_auth as OA
    d, WV = _xl_ctx(a); tkr = a.company.upper()
    cp = WV.copy_preview(d, tkr, a.thesis, a.workbook)
    if cp["fixture"]:
        raise DeltaRefusal("FIXTURE_STORE", "this desk's approval store is a FICTIONAL fixture store: use xl-approve-fixture")
    code = OA.confirmation_code("WORKBOOK_APPROVAL", cp["payload"], cp["store"].root)
    if not a.confirm:
        p = cp["proposal"]
        _p({"you_are_approving": {"original": cp["original"], "original_sha256": cp["wbv"]["sha256"], "new_copy": cp["output"], "thesis": p["thesis"]["id"], "case_versions": list(cp["case_versions"]),
                                  "proposal_digest": p["proposal_digest"], "changes": [(c["cell"], c["name"], c["old"], c["new"]) for c in p["changes"]],
                                  "periods": [(r_["key"], r_.get("start"), r_.get("end"), r_.get("measure")) for r_ in (p.get("period_identity") or {}).get("periods", [])],
                                  "entity_currency_unit": [p["thesis"]["entity"], p["thesis"]["currency"], p["thesis"]["unit"]],
                                  "consequence": p["consequence"]["before"]["status"] + " -> " + p["consequence"]["after"]["status"],
                                  "sources": [(x["source_id"], x["kind"], x["review_status"], x["available_at"]) for x in cp["sources"]], "scope": cp["payload"]["scope"]},
            "already_created": (cp["existing"] or {}).get("copy"), "written": False, "confirmation_code": code, **_existing_recalc(WV, cp),
            "next": "re-run the same command with --confirm <confirmation_code> to approve and write exactly this copy"}); return 0
    r = WV.confirm_and_write(d, lambda root, payload: OA.terminal_authority(root, "WORKBOOK_APPROVAL", payload, a.confirm), tkr, a.thesis, a.workbook)
    _p({k: r.get(k) for k in ("approval_id", "copy", "copy_sha256", "idempotent", "resolved_interrupted", "written", "check", "proposal_digest", "original", "original_sha256", "original_after", "original_sha256_after", "original_after_reason", "fictional_approval")} | {"recalc_state": (r.get("recalc") or {}).get("recalc_state")} | _recalc_out(r))
    return 0 if r["check"]["status"] in ("PASS", "SKIPPED") else 1


def _recalc_out(r) -> dict:
    """R03-50 wb: the copy's recalculation state in the JSON (values_verified is true only after a recorded matching recalculation)."""
    return {"values_verified": bool(r.get("values_verified")), "recalc_record": r.get("recalc_record"), "recalc_notice": r.get("recalc_notice")}


def _existing_recalc(WV, cp) -> dict:
    if not cp["existing"]:
        return {}
    from v9.delta import xlupdate as X
    stt = X.copy_recalc_status(cp["store"], cp["existing"])
    return {"already_created_values_verified": stt["values_verified"], "already_created_recalc_notice": {lg: WV.status_text(stt, lg) for lg in ("en", "fr")}}


def cmd_xl_apply(a):
    d, WV = _xl_ctx(a); r = WV.apply_and_check(d, a.company.upper(), a.thesis, a.workbook, approval_id=a.approval_id)
    _p({k: r.get(k) for k in ("copy", "copy_sha256", "idempotent", "resolved_interrupted", "written", "check", "proposal_digest", "fictional_approval", "original_sha256", "original_after", "original_sha256_after")} | {"recalc_state": (r.get("recalc") or {}).get("recalc_state")} | _recalc_out(r)); return 0 if r["check"]["status"] in ("PASS", "SKIPPED") else 1


def cmd_package_check(a):
    import json as _json, pathlib as _p
    from v9.delta import package as _pk
    r = _pk.compatibility_check(_p.Path(a.package).read_bytes()); print(_term_json(r, indent=1)); return 0 if r.get("verdict", "").startswith("READABLE") else 1


def cmd_financing_preview(a):
    from v9.delta import financing as FN
    pv = FN.preview(json.loads(pathlib.Path(a.file).read_text())); _p(pv); return 0 if pv["answer_state"] == "TERMS_COMPLETE" else 1


def cmd_financing_compare(a):
    from v9.delta import financing as FN
    cal = json.loads(pathlib.Path(a.calendar).read_text()); alts = [json.loads(pathlib.Path(f).read_text()) for f in a.alternatives]
    r = FN.compare(cal, alts, question=a.question)
    from v9.delta import fxdisclose as FXD
    q_ = FXD.summary(cal)                                                       # R03-42 wa (R0341-FX-01): printed only; the comparison itself is unchanged
    n_ = FXD.input_notes(cal)                                                   # R03-42 lead (WA-D4/WA-D5): printed only, when present
    from v9.delta import cashkind as CKD                                        # R03-44 yc (order §08): the kind of the calendar's own answer, printed only
    try:
        k_ = CKD.calendar_kind({k: v for k, v in cal.items() if k not in ("project", "derived_from")})
    except DeltaRefusal as exc:
        k_ = {"refused": exc.code}
    _p(r | ({"quotation_not_declared": q_} if q_ else {}) | ({"input_notes": n_} if any(n_.values()) else {}) | {"calendar_answer_kind": k_}); return 0


def cmd_financing_save(a):
    from v9.delta import desk as K, financing as FN, research as R
    d = K.Desk(a.desk); R.require_isolated(d.root, "saving a financing draft from the terminal")
    alt = json.loads(pathlib.Path(a.file).read_text()); r = FN.save(d, {k: v for k, v in alt.items() if k != "id"}, project=a.project, name=alt.get("label") or "")
    _p({"id": r["id"], "revision": r["revision"]}); return 0


def cmd_content_load(a):
    from v9.delta import content_review as CR, desk as K
    rs = CR.load_file(K.Desk(a.desk), a.project, json.loads(pathlib.Path(a.file).read_text(encoding="utf-8")))
    _p({"loaded": [{"id": r["id"], "revision": r["revision"], "key": r["body"]["key"]} for r in rs], "decisions_written": 0}); return 0


def cmd_project_verify2(a):
    from v9.delta import ppackage as PP
    r = PP.verify2(pathlib.Path(a.package).read_bytes(), a.evidence); _p(r)
    return 0 if r["integrity"]["state"] == "SELF_CONSISTENT" and r["arithmetic"]["state"] == "REPRODUCED" else 1


def cmd_project_verify3(a):
    from v9.delta import ppackage as PP
    r = PP.verify3(pathlib.Path(a.package).read_bytes(), a.evidence); _p(r)
    return 0 if r["integrity"]["state"] != "REFUSED" else 3


def cmd_project_export3(a):
    from v9.delta import desk as K, ppackage as PP, rproject as P
    d = K.Desk(a.desk); rec = P.get(d, a.project); data = PP.export3(d, rec); pathlib.Path(a.out).write_bytes(data); _p({"out": a.out, "bytes": len(data)}); return 0


def cmd_project_export2(a):
    from v9.delta import desk as K, ppackage as PP, rproject as P
    d = K.Desk(a.desk); rec = P.get(d, a.project); data = PP.export2(d, rec); pathlib.Path(a.out).write_bytes(data); _p({"out": a.out, "bytes": len(data)}); return 0


def cmd_practice_init(a):
    """A new, isolated practice workspace with fictional data only."""
    from v9.delta import practice as PR
    qj = getattr(a, "question_journey", False)
    if getattr(a, "action_sources", False) and not qj:
        raise DeltaRefusal("PRACTICE_ORDER", "--action-sources needs --question-journey. Nothing was written.")
    r = PR.init(pathlib.Path(a.dir), f15_whole_units=qj); out = {k: r[k] for k in ("root", "desk", "workspace", "out")}
    if qj:                                                                   # R03-19: the same-issuer journey workspace (fictional ZZFX question, whole US dollars)
        from v9.delta import desk as K
        f = PR.seed_f15(K.Desk(r["desk"]), r["root"], with_question=True, whole_units=True); q = f["Q"]
        out["question_journey"] = {"project": f["project"], "ticker": q["ticker"], "question": f'{q["question"]["tid"]} v{q["question"]["version"]}',
                                   "start": f'/thesis/context?company={q["ticker"]}&tid={q["question"]["tid"]}&v={q["question"]["version"]}&lang=en'}
    if getattr(a, "legacy_workbook", False):                                 # R03-22 W05: portable fictional legacy (template-1) workbook copy fixture
        from v9.delta import desk as K
        out["legacy_workbook"] = PR.seed_legacy_workbook(K.Desk(r["desk"]))
    if getattr(a, "action_sources", False):                                  # R03-22: fictional documents/question for sourced financing-action amounts
        from v9.delta import desk as K
        out["action_sources"] = PR.seed_action_sources(K.Desk(r["desk"]), r["root"])
    if getattr(a, "financing", False):
        out["financing_projects"] = PR.seed_financing(r["root"])
    if getattr(a, "funding", False):
        out["funding_projects"] = PR.seed_funding(r["root"], existing_f15=f if qj else None)
    if getattr(a, "private_by_default", False):                             # R03-52 xp (G3): a NEW installation that starts private unless told otherwise
        from v9.delta import startrec as SR
        out["start_default"] = SR.write_default(r["desk"], "private", "practice-init --private-by-default")
    _p(out); return 0


def cmd_prep_init(a):
    """R03-23: a new, empty research-preparation workspace (real-issuer drafts; AI-drafted, unreviewed, contains assumed inputs)."""
    from v9.delta import prep as PRP
    _p(PRP.init(pathlib.Path(a.dir), label=a.label)); return 0


def cmd_prep_add_source(a):
    """R03-23: copy one archived primary document into a research-preparation workspace (local file only; nothing is fetched)."""
    from v9.delta import prep as PRP
    _p(PRP.add_document(pathlib.Path(a.dir), a.file, ticker=a.ticker, name=a.name, url=a.url, published=a.published, retrieved=a.retrieved, title=a.title, form=a.form)); return 0


def cmd_practice_add_funding(a):
    """R03-15: add the fictional funding-plan projects to an EXISTING practice workspace (for example one created by an older release)."""
    from v9.delta import practice as PR
    _p({"funding_projects": PR.seed_funding(pathlib.Path(a.dir))}); return 0


def cmd_project_verify(a):
    from v9.delta import ppackage as PP
    r = PP.verify(pathlib.Path(a.package).read_bytes()); _p(r); return 0 if r["status"] == "REPRODUCED" else 1


def cmd_project_sources(a):
    from v9.delta import ppackage as PP
    r = PP.sources(pathlib.Path(a.package).read_bytes(), a.evidence); _p(r); return 0 if r.get("status") == "CHECKED" and r.get("state") != "MISMATCH" else 1


def cmd_project_export(a):
    from v9.delta import desk as K, ppackage as PP, research as R, rproject as P
    d = K.Desk(a.desk); rec = P.get(d, a.project); ck = R.ResearchStore(d.root).get(a.checkpoint) if a.checkpoint else None
    data = PP.export_checkpoint(d, rec, ck) if ck is not None else PP.export(d, rec, ck)        # R03-42 wb (IR41-S2-07): the page's rule for a checkpoint
    pathlib.Path(a.out).write_bytes(data); _p({"out": a.out, "bytes": len(data), "package": PP.open_package3(data)[2]}); return 0


def cmd_workbook_return(a):
    """Inspect a returned template workbook against a desk's exports. Reads only: nothing is written to the file."""
    from v9.delta import desk as K, wb_return as WR
    p = pathlib.Path(a.file); r = WR.inspect(K.Desk(a.desk), p.read_bytes(), p.name); _p({k: r.get(k) for k in ("state", "changes", "findings", "blocking", "blocking_codes", "unsupported_additions", "recalculation", "reason", "next")}); return 0 if not r.get("blocking") else 2


def cmd_package_sources(a):
    """Source availability of a package against locally supplied files, reported apart from arithmetic. Fetches nothing, imports nothing."""
    from v9.delta import package_sources as PSRC
    data = pathlib.Path(a.package).read_bytes()
    r = PSRC.check(data, evidence_dir=a.evidence, attachments_zip=pathlib.Path(a.attachments).read_bytes() if a.attachments else None)
    _p(r); return 0 if (r.get("source_availability") or {}).get("state") not in ("MISMATCH",) and r["arithmetic_replay"] == "REPRODUCED" else 1


def cmd_source_index(a):
    from v9.delta import srcindex as SI
    run = pathlib.Path(a.run).resolve(); doc = SI.build(run, ledger_file=run / "research/ledger/delta.jsonl")
    out = run.joinpath(*SI.INDEX_REL); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(__import__("json").dumps(doc, indent=0, sort_keys=True) + "\n"); _p(doc["counts"]); return 0


def cmd_package_import(a):
    """Recreate a package's DRAFT scenarios in a desk (inert research data; no confirmation, approval or owner decision)."""
    from v9.delta import package as PK
    _p(PK.import_research(pathlib.Path(a.package).read_bytes(), a.desk)); return 0


def cmd_rollback_check(a):
    """R03-41 wa: rollback operation B (this workspace opened by an older build): the records the target would refuse, ignore or read
    differently. Reads only. Exit 0: no known difference; 4: unsafe (records listed) or, R03-45 za, cannot determine (kinds the target was never observed reading); 1: refused (typed: unknown target, wrong target identity, unreadable workspace).
    R03-43 xc: with --snapshot it answers operation A instead: is this snapshot one of THIS workspace's history (exit 0 BOUND, 4 NOT_BOUND or CANNOT_PROVE;
    R03-43 xf2: 4 also for BOUND_WITH_LOSS, every snapshot history file also here, one a beginning, the others shortened here: read the text before restoring;
    R03-43 xf3: a history file in the snapshot but not here is NOT_BOUND)."""
    from v9.delta import desk as K, rollback as RB
    if getattr(a, "snapshot", None):                                             # R03-43 xc (R0342-WB-04): operation A, which snapshot is being restored
        try:
            try:
                res = RB.bind_snapshot(a.snapshot, a.workspace, a.snapshot_sha256)
            except DeltaRefusal:
                raise                                                            # a typed refusal keeps its own code
            except (ValueError, TypeError, AttributeError, KeyError, RecursionError, UnicodeError) as exc:     # R03-43 xf2 (IR43-S2-05): never a traceback
                raise DeltaRefusal("ROLLBACK_SNAPSHOT", f"the snapshot holds a record this check cannot read ({type(exc).__name__}); nothing was checked") from None
        except DeltaRefusal as exc:
            pr = K.refusal_parts(exc, a.lang); print(json.dumps({"refusal": exc.code, "detail": str(exc), "text": pr["text"], "lang": a.lang}, ensure_ascii=False), file=sys.stderr); return 1
        if a.json:
            _p(dict(res, text=RB.snapshot_text(res, a.lang), lang=a.lang))
        else:
            sys.stdout.write(RB.snapshot_text(res, a.lang))
        return 0 if res["verdict"] == "BOUND" else 4
    if not a.target and not getattr(a, "target_venv", None):
        exc = DeltaRefusal("ROLLBACK_TARGET", "name the older build (--target), or give --snapshot to check a pre-upgrade snapshot; nothing was checked")
        pr = K.refusal_parts(exc, a.lang); print(json.dumps({"refusal": exc.code, "detail": str(exc), "text": pr["text"], "lang": a.lang}, ensure_ascii=False), file=sys.stderr); return 1
    try:
        res = RB.check(a.workspace, a.target, getattr(a, "target_wheel", None), getattr(a, "target_venv", None))
    except DeltaRefusal as exc:
        pr = K.refusal_parts(exc, a.lang); print(json.dumps({"refusal": exc.code, "detail": str(exc), "text": pr["text"], "lang": a.lang}, ensure_ascii=False), file=sys.stderr); return 1
    if a.json:
        _p(dict(res, text=RB.text(res, a.lang), lang=a.lang))
    else:
        sys.stdout.write(RB.text(res, a.lang))
    return 0 if res["verdict"] == "NO_KNOWN_DIFFERENCE" else 4                 # R03-45 za: CANNOT_DETERMINE (unassessed kinds) is 4, never 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m v9.delta", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="run the fictional end-to-end example into a private workspace"); d.add_argument("--workspace", required=True); d.add_argument("--out", required=True); d.add_argument("--lang", default="en", choices=("en", "fr")); d.set_defaults(fn=cmd_demo)
    v = sub.add_parser("verify", help="independently verify a delta packet"); v.add_argument("packet"); v.set_defaults(fn=cmd_verify)
    s = sub.add_parser("status"); s.add_argument("--workspace", required=True); s.set_defaults(fn=cmd_status)
    sh = sub.add_parser("show"); sh.add_argument("--workspace", required=True); sh.add_argument("--proposal", required=True); sh.add_argument("--lang", default="en"); sh.set_defaults(fn=cmd_show)
    qu = sub.add_parser("queue", help="owner fact-review queue (JSON + xlsx worklist); approves nothing"); qu.add_argument("--workspace", required=True); qu.add_argument("--entity"); qu.add_argument("--limit", type=int, default=500); qu.add_argument("--out"); qu.set_defaults(fn=cmd_queue)
    rf = sub.add_parser("review-fact", help="record one fact review (CONFIRMED/CORRECTED/REJECTED/UNRESOLVABLE)"); rf.add_argument("--workspace", required=True); rf.add_argument("--fact", required=True)
    rf.add_argument("--decision", required=True, choices=("CONFIRMED", "CORRECTED", "REJECTED", "UNRESOLVABLE")); rf.add_argument("--reviewer", required=True); rf.add_argument("--role", choices=("OWNER", "DELEGATE"), help="ignored: the role follows the confirmation")
    rf.add_argument("--reason", required=True); rf.add_argument("--corrected"); rf.add_argument("--error-class", action="append"); rf.add_argument("--minutes"); rf.add_argument("--confirm", help="the confirmation code printed by a run without --confirm (binds exactly this decision)"); rf.set_defaults(fn=cmd_review_fact)
    os_ = sub.add_parser("owner-status", help="owner decision mode of a workspace (single-user, no password; explicit confirmation)"); os_.add_argument("--workspace", required=True); os_.set_defaults(fn=cmd_owner_status)
    pi_ = sub.add_parser("prep-init", help="create a new empty research-preparation workspace (its status travels with every export)"); pi_.add_argument("dir"); pi_.add_argument("--label", required=True); pi_.set_defaults(fn=cmd_prep_init)
    pa_ = sub.add_parser("prep-add-source", help="copy one archived primary document into a research-preparation workspace (no network)")
    for k in ("dir",):
        pa_.add_argument(k)
    for k in ("--file", "--ticker", "--name", "--url", "--published", "--retrieved", "--title"):
        pa_.add_argument(k, required=True)
    pa_.add_argument("--form", default="PRIMARY"); pa_.set_defaults(fn=cmd_prep_add_source)
    stt = sub.add_parser("start", help="start the local workbench on an existing workspace folder (loopback; --port 0 = any free port)"); stt.add_argument("dir"); stt.add_argument("--port", type=int, default=0); stt.add_argument("--host", default="127.0.0.1"); stt.add_argument("--egress-lock", action="store_true", help="R03-48: lock this server process against outbound connections (opt-in)"); stt.add_argument("--profile", choices=("default", "private"), default=None, help="R03-49: private = offline, loopback UI only, outbound lock required (default: unchanged, or YUCLAW_PROFILE)"); stt.set_defaults(fn=cmd_start)
    prc = sub.add_parser("protection-record", help="record a route-test receipt for the Protection page (append-only; earlier receipts stay)"); prc.add_argument("--desk", required=True); prc.add_argument("--receipt", required=True); prc.set_defaults(fn=cmd_protection_record)
    ins = sub.add_parser("installed", help="show what is installed (version, import location, RECORD digest, interpreter, platform); offline"); ins.set_defaults(fn=cmd_installed)
    ins.add_argument("--reader-check", action="store_true", help="also run the protected reader's live check on this computer (Linux or macOS); exit 3 when it is unavailable")
    ins.add_argument("--expect-wheel", help="R03-52: the wheel you meant to install (its sha256, or the wheel file); exit 5 when the installed build is another one")
    sv = sub.add_parser("serve", help="three-view local workbench (loopback only)"); sv.add_argument("--workspace", required=True); sv.add_argument("--out", required=True); sv.add_argument("--port", type=int, default=8766); sv.add_argument("--host", default="127.0.0.1"); sv.add_argument("--batch", help="read-only review batch JSON to show first"); sv.add_argument("--brief", help="directory holding a *_brief.json and its downloads (customer view)"); sv.add_argument("--desk", help="customer desk directory (DESK.json, cases, briefs, scenarios)"); sv.add_argument("--egress-lock", action="store_true", help="R03-48: lock this server process against outbound connections (Linux Landlock + seccomp; opt-in)"); sv.add_argument("--profile", choices=("default", "private"), default=None, help="R03-49: private = offline, loopback UI only, outbound lock required (default: unchanged, or YUCLAW_PROFILE)"); sv.set_defaults(fn=cmd_serve)
    gd = sub.add_parser("guide", help="print the EN/FR quickstart"); gd.add_argument("--lang", default="en", choices=("en", "fr")); gd.set_defaults(fn=cmd_guide)
    tv = sub.add_parser("thesis-verify", help="offline replay of a thesis bundle (integrity / arithmetic / chronology; semantic stays NOT_VERIFIED)"); tv.add_argument("bundle"); tv.set_defaults(fn=cmd_thesis_verify)
    xt = sub.add_parser("xl-template", help="write a template-1 workbook from a thesis's earlier case version"); [xt.add_argument(f"--{k}", required=True) for k in ("desk", "company", "thesis", "out")]; xt.add_argument("--title", default="YUCLAW template 1"); xt.add_argument("--lang", default="en"); xt.set_defaults(fn=cmd_xl_template)
    xp = sub.add_parser("xl-propose", help="validate a template-1 workbook and draft the cell-level proposal (approves nothing)"); [xp.add_argument(f"--{k}", required=True) for k in ("desk", "company", "thesis", "workbook")]; xp.add_argument("--out"); xp.add_argument("--lang", default="en"); xp.set_defaults(fn=cmd_xl_propose)
    xf = sub.add_parser("xl-approve-fixture", help="FICTIONAL approval in a fixture store only"); [xf.add_argument(f"--{k}", required=True) for k in ("desk", "company", "thesis", "workbook", "approval-id", "label")]; xf.set_defaults(fn=cmd_xl_approve_fixture)
    xv = sub.add_parser("xl-approve", help="owner approval of ONE workbook copy: preview (writes nothing), then --confirm CODE records it and writes the new copy"); [xv.add_argument(f"--{k}", required=True) for k in ("desk", "company", "thesis", "workbook")]; xv.add_argument("--confirm", help="the confirmation code printed by the preview run"); xv.set_defaults(fn=cmd_xl_approve)
    xa = sub.add_parser("xl-apply", help="write the approved copy (needs a bound, current approval) and recalculate it"); [xa.add_argument(f"--{k}", required=True) for k in ("desk", "company", "thesis", "workbook")]; xa.add_argument("--approval-id"); xa.set_defaults(fn=cmd_xl_apply)
    wi = sub.add_parser("watch-import", help="process delivered watch reports into the change inbox (bounded batch; no network, no model)"); wi.add_argument("--desk", required=True); wi.add_argument("--inbox"); wi.add_argument("--limit", type=int, default=20); wi.add_argument("--offline", action="store_true"); wi.set_defaults(fn=cmd_watch_import)
    pv = sub.add_parser("package-verify", help="offline reopen + recompute of a case package (no network, no hosted provider)"); pv.add_argument("package"); pv.set_defaults(fn=cmd_package_verify)
    scv = sub.add_parser("scenario-verify", help="offline recomputation of a saved-scenario package (no network; refuses a contract it does not implement)"); scv.add_argument("package"); scv.set_defaults(fn=cmd_scenario_verify)
    pc = sub.add_parser("package-check", help="what this reader can and cannot do with a package before importing it (schema, sources omitted, arithmetic replay)"); pc.add_argument("package"); pc.set_defaults(fn=cmd_package_check)
    psc = sub.add_parser("package-sources", help="check locally supplied source files against a package's evidence requirements (no network; separate from arithmetic; imports nothing)"); psc.add_argument("package"); psc.add_argument("--evidence"); psc.add_argument("--attachments"); psc.set_defaults(fn=cmd_package_sources)
    sx = sub.add_parser("source-index", help="rebuild the derived, bounded source index under a run directory (changes no source byte)"); sx.add_argument("--run", required=True); sx.set_defaults(fn=cmd_source_index)
    rbk = sub.add_parser("rollback-check", help="which records of a workspace an older build would refuse, ignore or read differently (writes nothing)"); rbk.add_argument("--workspace", required=True); rbk.add_argument("--target", help="R03-21F, R03-35C, R03-37C, R03-38C, R03-39C, R03-40C or R03-41C (operation B), R03-42C (R03-43), R03-43C or R03-44C (R03-45); the build name or its sealed candidate id")
    rbk.add_argument("--target-wheel", help="the target's wheel file: its sha256 must be the sealed wheel whose reading was observed (R03-45)")
    rbk.add_argument("--target-venv", help="R03-52: the environment folder the older build is installed in; the build is identified from its recorded wheel digest and files (the version 9.1.0 does not tell builds apart)")
    rbk.add_argument("--snapshot", help="operation A: the pre-upgrade snapshot folder to check against this workspace's history (R03-43)"); rbk.add_argument("--snapshot-sha256", help="the digest recorded beside the snapshot (hex, or the .sha256 file)")
    rbk.add_argument("--lang", default="en", choices=("en", "fr")); rbk.add_argument("--json", action="store_true"); rbk.set_defaults(fn=cmd_rollback_check)
    pi = sub.add_parser("package-import", help="recreate a case package's draft scenarios in a desk (only if the package reproduces and the pinned versions exist; idempotent)"); pi.add_argument("--desk", required=True); pi.add_argument("package"); pi.set_defaults(fn=cmd_package_import)
    ppi = sub.add_parser("practice-init", help="create an isolated practice workspace with fictional data (a new or empty directory)"); ppi.add_argument("dir"); ppi.add_argument("--question-journey", action="store_true", help="also add the fictional same-issuer question journey (ZZFX, whole US dollars)"); ppi.add_argument("--legacy-workbook", action="store_true", help="also add the fictional ZZNR-T1 correction and its template-1 workbook in the inbox (legacy copy workflow, R03-22)"); ppi.add_argument("--action-sources", action="store_true", help="with --question-journey: also add fictional financing documents and question ZZFX-T2 for sourced financing-action amounts (R03-22)"); ppi.add_argument("--financing", action="store_true", help="also add the R03-14 fictional financing projects (calendars F1-F5)"); ppi.add_argument("--funding", action="store_true", help="also add the R03-15 fictional funding-plan projects (K fixtures)"); ppi.add_argument("--private-by-default", action="store_true", help="R03-52: this new workspace starts with the private profile unless a start asks otherwise (--profile default); existing workspaces are unchanged"); ppi.set_defaults(fn=cmd_practice_init)
    fpv = sub.add_parser("financing-preview", help="preview a financing alternative JSON file (writes nothing)"); fpv.add_argument("file"); fpv.set_defaults(fn=cmd_financing_preview)
    fcm = sub.add_parser("financing-compare", help="compare a calendar JSON with up to four alternative JSON files (writes nothing)"); fcm.add_argument("calendar"); fcm.add_argument("alternatives", nargs="+"); fcm.add_argument("--question", default="financing comparison"); fcm.set_defaults(fn=cmd_financing_compare)
    fsv = sub.add_parser("financing-save", help="save an alternative JSON file as a draft in a project (a practice desk)"); fsv.add_argument("--desk", required=True); fsv.add_argument("--project", required=True); fsv.add_argument("file"); fsv.set_defaults(fn=cmd_financing_save)
    ctl = sub.add_parser("content-load", help="load content proposals (JSON) into a project of an isolated workspace for review; decides nothing"); [ctl.add_argument(x) for x in ("--desk", "--project")]; ctl.add_argument("file"); ctl.set_defaults(fn=cmd_content_load)
    pv2 = sub.add_parser("project-verify2", help="offline five-part verification of a reference-only project package (/1 or /2): integrity, arithmetic, source bytes, locators, typed context"); pv2.add_argument("package"); pv2.add_argument("--evidence"); pv2.set_defaults(fn=cmd_project_verify2)
    paf = sub.add_parser("practice-add-funding", help="add the R03-15 fictional funding-plan projects to an existing practice workspace"); paf.add_argument("dir"); paf.set_defaults(fn=cmd_practice_add_funding)
    pv3 = sub.add_parser("project-verify3", help="offline verification of a reference-only package (/1, /2 or /3): integrity, arithmetic, source bytes, locators, typed context, plan replay, citation contexts rechecked on supplied bytes"); pv3.add_argument("package"); pv3.add_argument("--evidence"); pv3.set_defaults(fn=cmd_project_verify3)
    pe3 = sub.add_parser("project-export3", help="write a project's reference-only package (/3 when it holds funding plans, citation contexts or a fork lineage)"); pe3.add_argument("--desk", required=True); pe3.add_argument("--project", required=True); pe3.add_argument("--out", required=True); pe3.set_defaults(fn=cmd_project_export3)
    pe2 = sub.add_parser("project-export2", help="write a project's reference-only package (/2 when it holds financing or context records)"); pe2.add_argument("--desk", required=True); pe2.add_argument("--project", required=True); pe2.add_argument("--out", required=True); pe2.set_defaults(fn=cmd_project_export2)
    pjv = sub.add_parser("project-verify", help="offline recomputation of a reference-only project package (arithmetic only)"); pjv.add_argument("package"); pjv.set_defaults(fn=cmd_project_verify)
    pjs = sub.add_parser("project-sources", help="check local files against a project package's source requirements (no network; separate from arithmetic)"); pjs.add_argument("package"); pjs.add_argument("--evidence"); pjs.set_defaults(fn=cmd_project_sources)
    pje = sub.add_parser("project-export", help="write a project's reference-only package to a file"); pje.add_argument("--desk", required=True); pje.add_argument("--project", required=True); pje.add_argument("--checkpoint"); pje.add_argument("--out", required=True); pje.set_defaults(fn=cmd_project_export)
    wrt = sub.add_parser("workbook-return", help="inspect a returned template workbook against its export (reads only; never recalculates or writes)"); wrt.add_argument("file"); wrt.add_argument("--desk", required=True); wrt.set_defaults(fn=cmd_workbook_return)
    st = sub.add_parser("selftest", help="run the fixture in a temp dir and check the mandatory arithmetic"); st.set_defaults(fn=cmd_selftest)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except DeltaRefusal as exc:
        print(json.dumps({"refusal": exc.code, "detail": str(exc)}), file=sys.stderr); return 1
    except (OSError, ImportError) as exc:
        print(json.dumps({"environment_error": str(exc)}), file=sys.stderr); return 3


if __name__ == "__main__":
    sys.exit(main())
