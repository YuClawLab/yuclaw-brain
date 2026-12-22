#!/usr/bin/env python3
"""R03-21 W03 — install / start / reopen / offline replay / runtime-switch rehearsal on FICTIONAL data. Standard library only.

  python3 recovery_check.py --py NEW_VENV/bin/python --work DIR [--old-py OLD_VENV/bin/python --old-target R03-21F ...] --out RESULTS.json

R03-41 wa: opening the newer workspace with the older runtime (rollback operation B) is checked against the new runtime's rollback-check: the
calendars the old runtime refuses or reads differently must be exactly the predicted ones. Operation B is unsafe whenever anything is listed;
the supported rollback is A (the older runtime with the workspace snapshot taken before the upgrade).

Idempotent: DIR is created when absent and reused when present (a workspace that exists is never re-initialised or seeded over;
the fictional records are added only once, recorded in DIR/SEEDED.json). Nothing outside DIR is written. Every runtime is a separate
venv given by its python; the real recommendation pointer, any shared checkout and any customer store are never touched.
Network: the recipient replay runs inside the product's own seccomp wrapper (v9.delta.recalc_isolation: every IP socket refused)
where the platform supports it (Linux); elsewhere it is recorded as OBSERVATION_ONLY, never as enforced.
"""
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import zipfile


def seed_code():
    return r'''
import json, pathlib, sys
from v9.delta import citectx as CX, desk as K, fplan as F, funding_view as FV, project_view2 as PV, research as R, rproject as P
root = pathlib.Path(sys.argv[1]); qj = json.loads(sys.argv[2]); d = K.Desk(root / "desk")
st = R.ResearchStore(d.root); tid, pid = qj["question"].split()[0], qj["project"]
from v9.delta import thesis_view as TV
facts = {}
for k, fid in (("due", "fact:ZZFX:payment-due (fictional)"), ("fee", "fact:ZZFX:service-fee (fictional)")):
    facts[k] = fid
cc = {}
for k, fid in facts.items():
    p = CX.propose(d, tid, 1, fid); cc[k] = CX.save(d, CX.draft(p, {"currency": "USD"}, use_source_mapping=False), project=pid)
q = {"pid": [pid], "fp_label": ["Recovery plan (fictional)"], "fp_unit": ["USD"], "fp_entity": ["ZZ Fixture Co"], "fp_share_unit": ["shares"], "fp_opening_shares": ["1000"],
     "fp_asof": ["2027-01-01"], "fp_horizon": ["2027-02-28"], "fp_next_none": ["1"], "fp_pl_1_key": ["ops"], "fp_pl_1_amount": ["10"], "fp_pl_1_uses": ["ANY"],
     "fp_pl_2_key": ["escrow"], "fp_pl_2_amount": ["40"], "fp_pl_2_uses": ["capex"],
     "fp_tr_1_id": ["T1"], "fp_tr_1_date": ["2027-01-02"], "fp_tr_1_amount": ["30"], "fp_tr_1_from": ["escrow"], "fp_tr_1_fuses": ["capex"], "fp_tr_1_to": ["ops"],
     "fp_tr_1_rrule": ["RELEASE"], "fp_tr_1_rbasis": ["HYPOTHETICAL"], "fp_tr_1_nuses": ["debt"], "fp_tr_1_ctx": [cc["due"]["id"] + "@1"], "fp_tr_1_ctxsrc": ["1"]}
for n, (oid, amt, k) in enumerate((("DUE", "30", "due"), ("FEE", "4", "fee")), 1):
    q |= {f"fp_ob_{n}_id": [oid], f"fp_ob_{n}_date": ["2027-01-03"], f"fp_ob_{n}_amount": [amt], f"fp_ob_{n}_use": ["debt"], f"fp_ob_{n}_ctx": [cc[k]["id"] + "@1"], f"fp_ob_{n}_ctxsrc": ["1"]}
try:
    plan = FV.bind_contexts(d, FV.plan_from_form(q, "en")); kind = "SOURCE_TRANSFER"
except Exception:                                                          # an older runtime without the transfer box: the same plan, transfer amount as an assumption
    q.pop("fp_tr_1_ctxsrc"); plan = FV.bind_contexts(d, FV.plan_from_form(q, "en")); kind = "ASSUMED_TRANSFER"
pl = F.save(d, plan, F.preview(plan)["token"], project=pid)
PV.post(d, "/project/request/save", {"pid": pid, "entity": "ZZ Fixture Co", "metric": "Payment due", "period": "2027-01-03", "source_class": "ISSUER_FILING", "question_id": tid + ".v1", "thesis_id": tid}, {}, "en", "x")
act = {"state": "NOT_SUPPORTED_BY_THIS_RUNTIME"}
try:                                                                       # R03-22: a semantics/3 plan whose draw amount IS a cited value (fictional)
    from v9.delta import practice as PR
    a = PR.seed_action_sources(d, root); ca = CX.save(d, CX.draft(CX.propose(d, a["question"]["tid"], 1, a["facts"]["draw"]), {"currency": "USD"}, use_source_mapping=False), project=pid)
    qa = {k: v for k, v in q.items() if k.startswith(("pid", "fp_label", "fp_unit", "fp_entity", "fp_share_unit", "fp_opening_shares", "fp_asof", "fp_horizon", "fp_next_none", "fp_pl_1_"))}
    qa |= {"fp_label": ["Sourced draw (fictional)"], "fp_fa_1_id": ["FD"], "fp_fa_1_kind": ["NON_REVOLVING"], "fp_fa_1_capacity": ["40"], "fp_ac_1_id": ["D1"], "fp_ac_1_kind": ["DRAW"], "fp_ac_1_date": ["2027-01-02"],
           "fp_ac_1_amount": ["30"], "fp_ac_1_ref": ["FD"], "fp_ac_1_srcamt": [ca["id"] + "@1"]}
    pa = FV.bind_contexts(d, FV.plan_from_form(qa, "en")); ra = F.save(d, pa, F.preview(pa)["token"], project=pid)
    act = {"state": "SEEDED", "plan": ra["id"], "semantics": pa["semantics"], "association": ca["id"]}
except AttributeError:
    pass
fxc = {"state": "NOT_SUPPORTED_BY_THIS_RUNTIME"}
try:                                                                       # R03-41 wa: a calendar whose rate is stated from_per_to (library call; no form field)
    from v9.delta import paycal as PCAL
    c_ = {"schema": PCAL.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FX calendar (fictional)", "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
          "items": [{"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": "7", "account": "ops", "date": "2027-01-10", "label": "receipt", "currency": "CAD", "fx": {"rate": "1.6", "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": "from_per_to"}},
                    {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4.38", "use": "debt", "date": "2027-01-20", "label": "payment"}]}
    fr_ = PCAL.save(d, c_, name="FX calendar (fictional)", project=pid); P.add_member(d, st.get(pid), {"kind": "SCHEDULE", "id": fr_["id"], "rev": fr_["revision"], "label": "FX calendar"})
    fxc = {"state": "SEEDED", "id": fr_["id"], "schema": fr_["body"]["schema"]}
except AttributeError:
    pass
print(json.dumps({"associations": [cc["due"]["id"], cc["fee"]["id"]], "plan": pl["id"], "plan_rev": pl["revision"], "transfer": kind, "action_plan": act, "fx_calendar": fxc}))
'''


def inventory_code():
    return r'''
import json, pathlib, sys
from v9.delta import research as R
st = R.ResearchStore(pathlib.Path(sys.argv[1]) / "desk")
out = {}
for kind in ("CITATION_CONTEXT", "FUNDING_PLAN", "SOURCE_REQUEST", "PROJECT"):
    try:
        out[kind] = sorted((r["id"], r["revision"], (r["body"].get("review") or r["body"].get("status") or "")[:40]) for r in st.records(kind))
    except Exception as exc:
        out[kind] = "UNREADABLE: " + type(exc).__name__
print(json.dumps(out))
'''


def calendars_code():
    return r'''
import json, pathlib, sys
from v9.delta import paycal as PC, research as R
out = {}
for r in R.ResearchStore(pathlib.Path(sys.argv[1]) / "desk").records("SCHEDULE"):
    b = {k: v for k, v in r["body"].items() if k not in ("project", "derived_from")}
    try:
        x = PC.run(b); out[f"{r['id']}@{r['revision']}"] = [x["status"], x["worst"]["slack"], x["worst"]["end_total"]]
    except Exception as exc:
        out[f"{r['id']}@{r['revision']}"] = "REFUSED:" + str(getattr(exc, "code", type(exc).__name__))
print(json.dumps(out))
'''


MULTIPLYING_TARGETS = ("R03-21F", "R03-35C", "R03-37C")        # builds that ignore a stated quotation (R03-38 W02 made it honoured)


def seed_old_fx(opy, copy):
    """R03-41 (IR41-S2-04): the OLDER runtime saves, through its own library call (no product form has a rate field), a payment-calendar/1
    with a rate stated from_per_to (7 CAD at 1.6 CAD per USD; a 4.38 USD payment) into the disposable copy, as builds before R03-38 could.
    That older build multiplies the rate (11.2 USD, holds); this build divides it (4.375 USD, fails by 0.005). Nothing else is written."""
    code = r'''
import json, pathlib, sys
from v9.delta import desk as K, paycal as PC
d = K.Desk(pathlib.Path(sys.argv[1]) / "desk")
c = {"schema": PC.SCHEMA, "currency": "USD", "unit": "USD", "fictional": True, "label": "FX calendar written by the older build (fictional)",
     "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
     "items": [{"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": "7", "account": "ops", "date": "2027-01-10", "label": "receipt", "currency": "CAD",
                "fx": {"rate": "1.6", "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": "from_per_to"}},
               {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "4.38", "use": "debt", "date": "2027-01-20", "label": "payment"}]}
r = PC.save(d, c, name="FX calendar written by the older build (fictional)")
print(json.dumps({"key": f"{r['id']}@{r['revision']}", "schema": r["body"]["schema"]}))
'''
    rc, o, e = run(opy, ["-c", code, str(copy)])
    try:
        return dict(json.loads(o), state="WRITTEN_BY_OLDER_RUNTIME")
    except ValueError:
        return {"state": "NOT_WRITTEN", "rc": rc, "stderr": e[-300:]}


def rollback_b(py, opy, target, ws, copy):
    """R03-41 wa: rollback operation B (the newer workspace opened by the older runtime). The NEW runtime's rollback-check predicts which
    records the target refuses, ignores or reads differently; the OLD runtime then reads every calendar on a copy, and the calendars that are
    refused or read differently must be exactly the predicted ones. A non-empty list means B is unsafe: the supported rollback is A."""
    seed = seed_old_fx(opy, copy)                                            # R03-41 (IR41-S2-04): the copy carries a calendar the OLD runtime wrote itself
    rc, o, e = run(py, ["-m", "v9.delta", "rollback-check", "--workspace", str(copy), "--target", target, "--json"])
    try:
        pred = json.loads(o)
    except ValueError:
        return {"state": "CHECK_UNAVAILABLE", "rc": rc, "stderr": e[-300:]}
    before = tree_digest(copy)
    rc1, o1, e1 = run(py, ["-c", calendars_code(), str(copy)]); rc2, o2, e2 = run(opy, ["-c", calendars_code(), str(copy)])
    try:
        new, old = json.loads(o1), json.loads(o2)
    except ValueError:
        return {"state": "READ_FAILED", "stderr": (e1 + e2)[-300:], "prediction": pred.get("verdict")}
    observed = {k: ("REFUSED" if str(old.get(k, "")).startswith("REFUSED") else "DIFFERENT_RESULT") for k, v in new.items() if k not in old or old[k] != v}
    predicted = {f'{x["id"]}@{x["revision"]}': x["outcome"] for x in pred["records"] if x["kind"] == "SCHEDULE"}
    sk = seed.get("key")                                                     # the old runtime's own record must be predicted AND observed as read differently
    seeded_seen = bool(sk) and predicted.get(sk) == "DIFFERENT_RESULT" and observed.get(sk) == "DIFFERENT_RESULT"      # (it multiplies; this build divides)
    return {"target": target, "verdict": pred["verdict"], "exit": rc, "predicted_calendars": predicted, "observed_calendars": observed,
            "old_written_calendar": seed, "old_written_calendar_predicted_and_observed_different": seeded_seen,
            "prediction_equals_observation": predicted == observed and (seeded_seen if target in MULTIPLYING_TARGETS else True),
            "other_predicted": [{k: x[k] for k in ("kind", "id", "revision", "outcome", "why")} for x in pred["records"] if x["kind"] != "SCHEDULE"],
            "copy_unchanged": tree_digest(copy) == before, "supported_rollback": "A: restore the older runtime with the workspace snapshot taken before the upgrade"}


def tree_digest(p):
    h = hashlib.sha256(); n = 0
    for f in sorted(x for x in pathlib.Path(p).rglob("*") if x.is_file() and not x.is_symlink()):
        h.update(str(f.relative_to(p)).encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest()); n += 1
    return {"sha256": h.hexdigest(), "files": n}


def run(py, args, **kw):
    r = subprocess.run([py, "-I"] + args, capture_output=True, text=True, timeout=kw.pop("timeout", 600), **kw)
    return r.returncode, r.stdout, r.stderr


def start(py, ws, port=0):
    p = subprocess.Popen([py, "-I", "-m", "v9.delta", "start", str(ws), "--port", str(port)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = ""
    t0 = time.time()
    while time.time() - t0 < 60:
        line = p.stdout.readline()
        if "delta workbench on" in line or p.poll() is not None:
            break
    m = re.search(r"http://127\.0\.0\.1:(\d+)/", line)
    return p, (int(m.group(1)) if m else None), line.strip()


def stop(p):
    if p.poll() is None:
        p.send_signal(signal.SIGINT)
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait()


def get(port, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=60) as r:
        return r.status, r.read().decode("utf-8", "replace")


def served_view(port, pid, seeded):
    out = {}
    for lang in ("en", "fr"):
        st, b = get(port, f"/project?pid={pid}&lang={lang}")
        st2, b2 = get(port, f"/project/funding?pid={pid}&plan={seeded['plan']}&lang={lang}")
        out[lang] = {"project": st, "plan_page": st2, "ids_shown": all(i in b + b2 for i in seeded["associations"] + [seeded["plan"]]),
                     "pending_request_shown": "Payment due" in b, "plan_label_shown": "Recovery plan (fictional)" in b2, "draft_label_shown": ("DRAFT" in b2.upper() or "BROUILLON" in b2.upper())}
    return out


def isolated(py):
    """argv prefix running `py` under the product's IP-socket denial, or None where unsupported."""
    rc, o, e = run(py, ["-c", "import json\nfrom v9.delta import recalc_isolation as I\nprint(json.dumps({'supported': I.supported(), 'file': I.__file__}))"])
    try:
        info = json.loads(o)
    except ValueError:
        return None, {"state": "UNAVAILABLE", "why": e[-200:]}
    if not info["supported"]:
        return None, {"state": "OBSERVATION_ONLY", "why": "seccomp network denial unsupported on this platform"}
    rc, o, e = run(py, [info["file"], "--probe"])
    return [py, "-I", info["file"], "--"], {"state": "ENFORCED_IP_SOCKETS_REFUSED", "probe_rc": rc, "probe": o.strip()[-400:]}


def mutate(pkg: bytes, how: str) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(pkg)); bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for i in src.infolist():
            b = src.read(i.filename)
            if how == "drop_plans" and i.filename == "plans.json":
                continue
            if how == "edit_plans" and i.filename == "plans.json":
                b = b.replace(b'"30"', b'"31"', 1)
            if how == "unknown_semantic" and i.filename == "MANIFEST.json":
                m = json.loads(b); m["required_semantics"] = list(m.get("required_semantics") or []) + ["yuclaw.not-yet-defined-semantic/1"]; b = json.dumps(m).encode()
            z.writestr(i, b)
    return bio.getvalue()


def verify(py_prefix, py, pkg, cwd):
    argv = (py_prefix + [py, "-I"] if py_prefix else [py, "-I"]) + ["-m", "v9.delta", "project-verify3", str(pkg)]
    r = subprocess.run(argv, capture_output=True, text=True, timeout=600, cwd=cwd)
    try:
        j = json.loads(r.stdout)
    except ValueError:
        j = None
    summ = {k: (j.get(k) if not isinstance(j.get(k), dict) else j[k].get("state") or j[k].get("result")) for k in ("result", "integrity", "arithmetic", "plans", "associations", "source_status_at_export")} if isinstance(j, dict) else None
    code = ((j or {}).get("integrity") or {}).get("code") if isinstance(j, dict) and isinstance(j.get("integrity"), dict) else None
    return {"rc": r.returncode, "summary": summ, "integrity_code": code, "stderr_tail": r.stderr.strip()[-300:]}


def main(argv):
    py = argv[argv.index("--py") + 1]; work = pathlib.Path(argv[argv.index("--work") + 1]); out = argv[argv.index("--out") + 1]
    olds = [argv[i + 1] for i, a in enumerate(argv) if a == "--old-py"]
    targets = [argv[i + 1] for i, a in enumerate(argv) if a == "--old-target"]                 # R03-41 wa: the reference build of each --old-py, in the same order
    work.mkdir(parents=True, exist_ok=True); R = {"schema": "yuclaw.recovery-check/1", "platform": sys.platform, "work": str(work), "steps": {}}
    rc, o, e = run(py, ["-m", "v9.delta", "installed"]); R["steps"]["installed"] = json.loads(o) if rc == 0 else {"rc": rc, "stderr": e[-300:]}
    ws = work / "Practice é space"; seeded_f = work / "SEEDED.json"
    if not ws.exists():
        rc, o, e = run(py, ["-m", "v9.delta", "practice-init", str(ws), "--question-journey"]); qj = json.loads(o)["question_journey"]
        rc, o, e = run(py, ["-c", seed_code(), str(ws), json.dumps(qj)]); seeded = json.loads(o) | {"question_journey": qj}
        seeded_f.write_text(json.dumps(seeded)); R["steps"]["workspace"] = {"state": "CREATED", "seeded": seeded}
    else:
        seeded = json.loads(seeded_f.read_text()); R["steps"]["workspace"] = {"state": "REUSED_NOT_RESEEDED", "seeded": seeded}
    rc, o, e = run(py, ["-m", "v9.delta", "practice-init", str(ws), "--question-journey"]); R["steps"]["reinit_refused"] = {"rc": rc, "refusal": (json.loads(e) if e.strip().startswith("{") else e[-200:])}
    pid = seeded["question_journey"]["project"]
    rc, o, e = run(py, ["-c", inventory_code(), str(ws)]); inv0 = json.loads(o); t0 = tree_digest(ws)
    p, port, line = start(py, ws); R["steps"]["start_1"] = {"line": line, "port": port}
    try:
        R["steps"]["served_1"] = served_view(port, pid, seeded) if port else "NOT_STARTED"
        p2, port2, line2 = start(py, ws, port); stop(p2)
        R["steps"]["port_conflict"] = {"second_start_rc": p2.returncode, "stderr": p2.stderr.read().strip()[-300:], "first_still_serving": get(port, "/projects?lang=en")[0] == 200 if port else None}
    finally:
        stop(p)
    p, port, line = start(py, ws); R["steps"]["start_2_after_restart"] = {"line": line, "port": port}
    try:
        R["steps"]["served_2"] = served_view(port, pid, seeded) if port else "NOT_STARTED"
    finally:
        stop(p)
    rc, o, e = run(py, ["-c", inventory_code(), str(ws)]); inv1 = json.loads(o); t1 = tree_digest(ws)
    R["steps"]["reopen"] = {"records_identical": inv0 == inv1, "inventory": inv1, "workspace_bytes_identical_across_start_get_stop_restart": t0 == t1, "tree": t1}
    pkg = work / "package_PJ.zip"
    if pkg.exists():
        pkg.unlink()
    rc, o, e = run(py, ["-m", "v9.delta", "project-export3", "--desk", str(ws / "desk"), "--project", pid, "--out", str(pkg)]); R["steps"]["export"] = {"rc": rc, "sha256": hashlib.sha256(pkg.read_bytes()).hexdigest() if pkg.exists() else None, "stderr": e[-200:]}
    rec = work / "recipient"; shutil.rmtree(rec, ignore_errors=True); rec.mkdir(); shutil.copy(pkg, rec / "package.zip")
    pre, net = isolated(py); R["steps"]["network"] = net
    R["steps"]["replay_new_runtime"] = verify(pre, py, rec / "package.zip", rec)
    for how in ("edit_plans", "drop_plans", "unknown_semantic"):
        (rec / f"{how}.zip").write_bytes(mutate(pkg.read_bytes(), how)); R["steps"][f"replay_{how}"] = verify(pre, py, rec / f"{how}.zip", rec)
    R["steps"]["old_runtimes"] = []
    for opy in olds:
        x = {}
        rc, o, e = run(opy, ["-m", "v9.delta", "installed"]); x["installed"] = (json.loads(o) if rc == 0 else {"rc": rc, "note": "this runtime has no 'installed' command", "stderr": e[-160:]})
        copy = work / f"old_runtime_copy_{len(R['steps']['old_runtimes'])}"; shutil.rmtree(copy, ignore_errors=True); shutil.copytree(ws, copy)
        before = tree_digest(copy)
        cmd = [opy, "-I", "-m", "v9.delta", "serve", "--workspace", str(copy / "research/ledger"), "--desk", str(copy / "desk"), "--out", str(copy / "out"), "--port", "0"]
        sp = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); line = sp.stdout.readline(); m = re.search(r":(\d+)/", line)
        try:
            x["reopen_on_copy"] = served_view(int(m.group(1)), pid, seeded) if m else {"state": "NOT_STARTED", "line": line}
        except Exception as exc:                                               # noqa: BLE001 — a page error is a compatibility result
            x["reopen_on_copy"] = {"state": "PAGE_ERROR", "error": f"{type(exc).__name__}: {exc}"[:300]}
        finally:
            stop(sp)
        x["copy_unchanged_by_old_runtime"] = tree_digest(copy) == before
        k_ = len(R["steps"]["old_runtimes"])
        if k_ < len(targets):
            bcopy = work / f"old_runtime_b_copy_{k_}"; shutil.rmtree(bcopy, ignore_errors=True); shutil.copytree(ws, bcopy)
            x["rollback_b"] = rollback_b(py, opy, targets[k_], ws, bcopy)
        opre, _n = isolated(opy)
        x["replay_new_package"] = verify(opre, opy, rec / "package.zip", rec)
        if (seeded.get("action_plan") or {}).get("state") == "SEEDED":              # R03-22: an older reader must refuse the new required semantic, not drop it
            x["expected_for_semantics_3"] = "REFUSED (PACKAGE_SCHEMA_UNSUPPORTED) with the package and the copy unchanged; no backward replay"
        R["steps"]["old_runtimes"].append(x)
    R["steps"]["original_workspace_unchanged_by_old_runtimes"] = tree_digest(ws) == t1
    pathlib.Path(out).write_text(json.dumps(R, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"); print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
