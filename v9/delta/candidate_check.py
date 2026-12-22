"""Candidate evidence integrity (V10 R03-13 W13). A candidate carries a defined payload list and a separate evidence manifest; neither lists itself, so nothing hashes its own bytes. The check confirms the files match, and that each result claimed for the final code really says it tested that commit.
Older results must be labelled as reused, with a reason and scope. Passing this check says the directory is internally consistent; it says nothing about financial correctness. Standard library only."""
import hashlib
import json
import pathlib

PAYLOAD = "PAYLOAD.json"
MANIFEST = "EVIDENCE_MANIFEST.json"
SELF_FILES = {PAYLOAD, MANIFEST}


def _sha(p) -> str:
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def tested_commit_of(path: pathlib.Path) -> str | None:
    """The commit an artifact itself declares, or None when it declares none."""
    if path.suffix == ".json":
        try:
            d = json.loads(path.read_text())
        except ValueError:
            return None
        if isinstance(d, dict):
            return d.get("commit") or d.get("tested_commit") or d.get("code_commit") or (d.get("meta") or {}).get("commit") if isinstance(d.get("meta"), dict) else (d.get("commit") or d.get("tested_commit") or d.get("code_commit"))
    return None


def check(root) -> dict:
    root = pathlib.Path(root); bad = []
    try:
        pay = json.loads((root / PAYLOAD).read_text()); man = json.loads((root / MANIFEST).read_text())
    except (OSError, ValueError) as exc:
        return {"result": "FAIL", "problems": [f"MANIFEST_UNREADABLE: {exc}"]}
    listed = {f["path"]: f["sha256"] for f in pay["files"]}
    for pth, h in listed.items():
        p = root / pth
        if not p.is_file():
            bad.append(f"PAYLOAD_MISSING:{pth}")
        elif _sha(p) != h:
            bad.append(f"PAYLOAD_CHANGED:{pth}")
    extras = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and str(p.relative_to(root)) not in listed and p.name not in SELF_FILES and p.name != "__init__.py" and not str(p.relative_to(root)).startswith(("verify_", "evidence/_")))
    bad += [f"NOT_IN_PAYLOAD:{x}" for x in extras]
    if man.get("payload_sha256") != _sha(root / PAYLOAD):
        bad.append("PAYLOAD_LIST_CHANGED_AFTER_MANIFEST")
    final = man.get("final_commit")
    for hd in man.get("documents", []):
        p = root / hd["path"]
        if not p.is_file() or _sha(p) != hd["sha256"]:
            bad.append(f'STALE_DOCUMENT_HASH:{hd["path"]}')
    claims = man.get("claims", [])
    for c in claims:
        a = root / c["artifact"]
        if not a.is_file():
            bad.append(f'ARTIFACT_MISSING:{c["id"]}'); continue
        if _sha(a) != c.get("sha256"):
            bad.append(f'ARTIFACT_CHANGED:{c["id"]}')
        if c.get("binding") == "TESTED_AT_FINAL":
            if c.get("tested_commit") != final:
                bad.append(f'STALE_REPORT:{c["id"]}: claimed {c.get("tested_commit")} but final is {final}')
            own = tested_commit_of(a)
            if own and own != final:
                bad.append(f'STALE_REPORT:{c["id"]}: artifact says {own} but final is {final}')
            meta = c.get("meta_artifact")
            if not own and not meta:
                bad.append(f'UNVERIFIABLE_REPORT:{c["id"]}: the artifact does not state its tested commit')
            if meta:
                mp = root / meta
                try:
                    mj = json.loads(mp.read_text())
                except (OSError, ValueError):
                    bad.append(f'META_UNREADABLE:{c["id"]}'); continue
                if mj.get("commit") != final:
                    bad.append(f'STALE_REPORT:{c["id"]}: meta says {mj.get("commit")} but final is {final}')
                if mj.get("artifact_sha256") and mj["artifact_sha256"] != _sha(a):
                    bad.append(f'ARTIFACT_META_MISMATCH:{c["id"]}')
                if mj.get("failed") and not c.get("failed_attempt"):
                    bad.append(f'FAILED_RUN_REPORTED_AS_PASS:{c["id"]}')
        elif c.get("binding") == "REUSED":
            if not c.get("reason") or not c.get("scope") or not c.get("tested_commit"):
                bad.append(f'REUSE_NOT_LABELLED:{c["id"]}')
        else:
            bad.append(f'UNKNOWN_BINDING:{c["id"]}')
    return {"result": "PASS" if not bad else "FAIL", "problems": bad, "claims": len(claims), "payload_files": len(listed), "final_commit": final, "note": "integrity and report-to-code binding only; not financial accuracy"}
