#!/usr/bin/env python3
"""R03-21 W03 preflight (R03-22: cached bytecode and site-packages startup hooks are verified too) — run with the system python3 BEFORE or AFTER installing a candidate. Standard library only; no network.

  python3 -I preflight.py [--candidate DIR] [--venv PATH] [--json OUT.json]      (R03-22H: -I is required; other invocations are BLOCKED)
  (R03-24: with --venv, the environment's interpreter start-up is verified before anything from it is executed)

Reports: interpreter and platform; the wheel's identity (sha256 against CANDIDATE.json/PAYLOAD.json); the wheel's DECLARED
requirements (Requires-Dist) against the exact hash pins this candidate ships (pins/runtime.lock) and the cached wheelhouse;
and, with --venv, what is actually installed there. It never installs or downloads anything and never prints an install command.

Two scopes are kept apart:
  MINIMAL_WORKFLOW_RUNTIME  — what install.sh installs: the yuclaw wheel (--no-deps) plus the hash-pinned openpyxl/et_xmlfile.
                              This runs the v9.delta workbench (start/serve, practice-init, projects, funding plans, workbooks,
                              packages and their offline verification).
  DECLARED_FULL_DEPENDENCIES — the wheel's Requires-Dist (click, cryptography, pandas, ...). They are NOT installed by install.sh and
                              are NOT in this candidate's wheelhouse; parts of the wider package that import them (for example the
                              'yuclaw' console script, v4.cli) do not run in the minimal runtime. Each is listed with its declared
                              minimum, and exact pin / platform / sha256 = UNRESOLVED: a minimum version is not a reproducible pin.
Optional extras (agents, api, mcp) are out of scope by design and are never installed by this candidate.
"""
import hashlib
import json
import os
import pathlib
import platform
import re
import subprocess
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def norm(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def wheel_tags(fn):
    parts = fn[:-4].split("-")
    return {"python": parts[-3], "abi": parts[-2], "platform": parts[-1]} if len(parts) >= 5 else {}


def ownership(wheels):
    """R03-23: bidirectional destination ownership BEFORE anything is installed. For each wheel: top-level names and every install
    destination (site-packages, .data/scripts -> bin, console scripts). Any destination claimed by two wheels, exactly or after
    case-folding + NFC normalisation (case/normalisation-insensitive file systems such as default macOS APFS), is an overlap and the
    install is refused. Shared namespace roots without files are not overlaps. A wheel that cannot be read makes the assessment
    COLLISION_ASSESSMENT_INCOMPLETE, never 'no collisions'."""
    import unicodedata
    rows, owners = [], {}
    for w in wheels:
        try:
            with zipfile.ZipFile(w) as z:
                names = [n for n in z.namelist() if not n.endswith("/")]
                dist = next(n.split("/")[0] for n in names if n.split("/")[0].endswith(".dist-info"))
                dests = []
                for n in names:
                    parts = n.split("/")
                    if parts[0].endswith(".data") and len(parts) > 2:
                        dests.append({"purelib": "site-packages/", "platlib": "site-packages/", "scripts": "bin/"}.get(parts[1], "<" + parts[1] + ">/") + "/".join(parts[2:]))
                    elif not n.endswith(".dist-info/RECORD"):
                        dests.append("site-packages/" + n)
                ep = z.read(dist + "/entry_points.txt").decode() if dist + "/entry_points.txt" in names else ""
        except (OSError, zipfile.BadZipFile, StopIteration, KeyError, UnicodeDecodeError) as exc:
            return {"state": "COLLISION_ASSESSMENT_INCOMPLETE", "unreadable": str(w), "why": type(exc).__name__}
        sec = None
        for line in ep.splitlines():
            line = line.strip()
            if line.startswith("["):
                sec = line.strip("[]")
            elif "=" in line and sec in ("console_scripts", "gui_scripts"):
                dests.append("bin/" + line.split("=")[0].strip())
        tops = sorted({d.split("/")[1] for d in dests if d.startswith("site-packages/") and not d.split("/")[1].endswith(".dist-info")})
        rows.append({"wheel": pathlib.Path(w).name, "top_level": tops, "scripts": sorted(d for d in dests if d.startswith("bin/")), "destinations": len(dests)})
        for d in set(dests):
            owners.setdefault(unicodedata.normalize("NFC", d).casefold(), set()).add(pathlib.Path(w).name)
    overlaps = {d: sorted(o) for d, o in owners.items() if len(o) > 1}
    generic = sorted({t for r in rows for t in r["top_level"] if t.lower() in ("tools", "tests", "test", "utils", "common", "lib", "src", "scripts", "docs", "examples")})
    return {"state": "OVERLAP_REFUSED" if overlaps else "NO_OVERLAP_AMONG_THESE_WHEELS", "overlaps": dict(sorted(overlaps.items())[:50]), "wheels": rows,
            "generic_top_level_names": generic, "scope": "only the wheels listed here (the candidate wheel and its pinned runtime wheels); other packages in an environment are not covered"}


def venv_layout(venv):
    """R03-24: what starting this environment's interpreter would run, checked WITHOUT executing anything from the environment.
    The inspection below starts <venv>/bin/python (with -I -S), and recovery later starts it again; -I -S does not stop the
    interpreter's own path configuration, so a reused environment is refused first when
      - bin/python is not this checker's own interpreter (a replaced or wrapped binary, or a --copies environment);
      - pyvenv.cfg is unreadable, repeats a key, enables system site-packages, or names a `home` other than this interpreter's
        directory (an altered home with a standard-library landmark makes the interpreter load that library at start);
      - a path-configuration file (*._pth) or a second pyvenv.cfg sits next to the interpreter (honoured even under -I -S)."""
    v = pathlib.Path(venv); problems = []
    trusted = os.path.realpath(sys.executable)
    py = v / "bin" / "python"
    if not os.path.lexists(py):
        problems.append("INTERPRETER_MISSING")
    elif os.path.realpath(py) != trusted:
        problems.append("INTERPRETER_IS_NOT_THE_CHECKING_PYTHON")
    cfg = {}
    try:
        for line in (v / "pyvenv.cfg").read_text().splitlines():
            if "=" not in line:
                continue
            k, val = (x.strip() for x in line.split("=", 1)); k = k.lower()
            if k in cfg:
                problems.append("PYVENV_CFG_REPEATED_KEY:" + k)
            cfg[k] = val
    except (OSError, UnicodeDecodeError):
        problems.append("PYVENV_CFG_UNREADABLE")
    homes = {os.path.realpath(os.path.dirname(p)) for p in (getattr(sys, "_base_executable", sys.executable), sys.executable, trusted)}
    if not cfg.get("home") or os.path.realpath(cfg["home"]) not in homes:
        problems.append("PYVENV_HOME_IS_NOT_THE_CHECKING_PYTHON")
    if cfg.get("include-system-site-packages", "").lower() != "false":
        problems.append("SYSTEM_SITE_PACKAGES_ENABLED")
    for d in (v, v / "bin"):
        problems += sorted(p.name + ":PATH_CONFIGURATION_FILE" for p in d.glob("*._pth"))
    if (v / "bin" / "pyvenv.cfg").exists():
        problems.append("bin/pyvenv.cfg:SECOND_PYVENV_CFG")
    return {"state": "INTERPRETER_START_VERIFIED" if not problems else "INTERPRETER_START_NOT_TRUSTED", "problems": problems,
            "checking_interpreter": trusted, "pyvenv_home": cfg.get("home")}


def _unique_object(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate JSON key: " + k)
        out[k] = v
    return out


def wheel_binding(root, whl, got):
    """Both structured records must bind the exact relative wheel path and hash."""
    try:
        c = json.loads((root / "CANDIDATE.json").read_text(), object_pairs_hook=_unique_object)
        p = json.loads((root / "PAYLOAD.json").read_text(), object_pairs_hook=_unique_object)
        rel = whl.relative_to(root).as_posix()
        files = p["files"]
        paths = [f["path"] for f in files]
        if len(paths) != len(set(paths)):
            raise ValueError("duplicate payload path")
        matches = [f for f in files if f["path"] == rel]
        if len(matches) != 1 or c["wheel"]["file"] != rel:
            raise ValueError("missing or mismatched wheel path")
        if c["wheel"]["sha256"] != got or matches[0]["sha256"] != got:
            raise ValueError("wheel hashes disagree with bytes")
        return {"state": "MATCHES_CANDIDATE_RECORD", "recorded_in_candidate": got}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"state": "INVALID_WHEEL_BINDING", "reason": str(exc)[:200]}


# Executed with -I -S: the target's site initialization must never run while it
# is being inspected. Read distribution metadata from an explicit directory;
# do not put that directory on sys.path or call site.addsitedir().
INSTALLED_CHECK = r'''import hashlib, importlib.metadata as m, json, marshal, pathlib, sys, zipfile
env = pathlib.Path(sys.argv[2]).resolve()
cfg = dict(line.split("=", 1) for line in (env / "pyvenv.cfg").read_text().splitlines() if "=" in line)
cfg = {k.strip().lower(): v.strip().lower() for k, v in cfg.items()}
if cfg.get("include-system-site-packages") != "false":
    raise ValueError("only an isolated virtual environment can be verified")
site = env / "lib" / ("python%d.%d" % sys.version_info[:2]) / "site-packages"
if not site.is_dir() or site.resolve() != site:
    raise ValueError("missing or redirected virtual environment site-packages")
distributions = list(m.distributions(path=[str(site)]))
def normal(name):
    return name.lower().replace("_", "-").replace(".", "-")
by_name = {}
for d in distributions:
    key = normal(d.metadata["Name"])
    if key in by_name:
        raise ValueError("duplicate distribution metadata: " + key)
    by_name[key] = d
out = {"versions": {d.metadata["Name"]: d.version for d in distributions}, "artifacts": [], "inspection": "isolated-no-site"}
for item in json.loads(sys.argv[1]):
    r = {"package": item["package"], "checked": 0, "mismatches": []}
    try:
        d = by_name[normal(item["package"])]; root = pathlib.Path(d.locate_file("")).resolve()
        if root != site: raise ValueError("distribution root differs from the inspected site-packages")
        if d.version != item["version"]: r["mismatches"].append("VERSION")
        with zipfile.ZipFile(item["wheel"]) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            if len(names) != len(set(names)): raise ValueError("duplicate wheel entries")
            for n in names:
                rel = pathlib.PurePosixPath(n)
                if rel.is_absolute() or ".." in rel.parts or ".data" in rel.parts:
                    raise ValueError("unsupported wheel path")
                if n.endswith(".dist-info/RECORD"): continue  # pip regenerates it
                p = root.joinpath(*rel.parts)
                if p.is_symlink() or any(q.is_symlink() for q in p.parents if q != root and root in q.parents):
                    r["mismatches"].append(n + ":SYMLINK"); continue
                if not p.is_file() or hashlib.sha256(p.read_bytes()).digest() != hashlib.sha256(z.read(n)).digest():
                    r["mismatches"].append(n)
                r["checked"] += 1
            tops = {pathlib.PurePosixPath(n).parts[0] for n in names if "/" in n and not ".dist-info/" in n}
            expected = set(names)
            for top in tops:
                # R03-22H: every file under a verified package, not only *.py: the import system tries extension modules
                # (.so/.pyd) before source, so an extra file next to a verified module can replace it. Cached bytecode is
                # checked below against the verified source.
                for p in sorted((root / top).rglob("*")):
                    if p.is_dir() and not p.is_symlink(): continue
                    n = p.relative_to(root).as_posix()
                    if n in expected or (p.suffix == ".pyc" and p.parent.name == "__pycache__" and not p.is_symlink()): continue
                    r["mismatches"].append(n + (":UNEXPECTED_MODULE" if p.suffix == ".py" else ":UNEXPECTED_FILE"))
                # R03-22: Python executes a cached .pyc whose header matches the source's size and mtime without reading the source;
                # every cached bytecode file must be the compilation of the verified source (code objects compared), or it is a mismatch
                for p in (root / top).rglob("*.pyc"):
                    n = p.relative_to(root).as_posix(); parts = p.name.split(".")
                    src = p.parent.parent / (parts[0] + ".py") if p.parent.name == "__pycache__" else None
                    if src is None or src.relative_to(root).as_posix() not in expected or parts[1] != sys.implementation.cache_tag:
                        r["mismatches"].append(n + ":UNEXPECTED_BYTECODE"); continue
                    opt = int(parts[2][4:] or 0) if len(parts) == 4 and parts[2].startswith("opt-") else 0
                    try:
                        same = marshal.loads(p.read_bytes()[16:]) == compile(src.read_bytes(), str(src), "exec", dont_inherit=True, optimize=opt)
                    except Exception:
                        same = False
                    if not same: r["mismatches"].append(n + ":BYTECODE_DIFFERS_FROM_VERIFIED_SOURCE")
                    r["bytecode_checked"] = r.get("bytecode_checked", 0) + 1
    except Exception as exc:
        r["mismatches"].append(type(exc).__name__ + ":" + str(exc)[:150])
    r["state"] = "MATCH" if r["checked"] and not r["mismatches"] else "MISMATCH"
    out["artifacts"].append(r)
# These names include package directories, bytecode and extension modules as
# well as .py files. The shipped minimal wheels require no startup hooks.
# -S ensured that even a self-removing hook has not executed before this scan.
hooks = sorted({p.name for pattern in ("*.pth", "sitecustomize*", "usercustomize*") for p in site.glob(pattern)})
out["startup_hooks"] = hooks
if hooks:
    out["artifacts"].append({"package": "(site-packages startup hooks)", "checked": len(hooks), "mismatches": [h + ":UNEXPECTED_STARTUP_HOOK" for h in hooks], "state": "MISMATCH"})
# R03-22H: source-tree redirects and editable installs are refused as records, even when no path file activates them:
# *.egg-link files, and any distribution whose direct_url.json describes a directory (dir_info, editable or not) rather
# than an archive. A normal archive_info record for an installed wheel is accepted.
redirects = sorted(p.name + ":UNEXPECTED_REDIRECT" for p in site.glob("*.egg-link"))
for d in distributions:
    try:
        du = d.read_text("direct_url.json")
    except Exception as exc:
        redirects.append(normal(d.metadata["Name"]) + ":DIRECT_URL_UNREADABLE"); continue
    if du is None: continue
    try:
        du = json.loads(du)
    except ValueError:
        redirects.append(normal(d.metadata["Name"]) + ":DIRECT_URL_UNREADABLE"); continue
    if not isinstance(du, dict) or "dir_info" in du or "archive_info" not in du:
        redirects.append(normal(d.metadata["Name"]) + ":EDITABLE_OR_SOURCE_TREE_INSTALL")
out["redirects"] = redirects
if redirects:
    out["artifacts"].append({"package": "(site-packages redirects)", "checked": len(redirects), "mismatches": redirects, "state": "MISMATCH"})
print(json.dumps(out))
'''

def main(argv):
    global HERE
    # R03-22H: an inherited environment (PYTHONPATH, PYTHONHOME, PYTHONSTARTUP, user site) can run code in THIS interpreter
    # before any check and rewrite its result. Only an isolated invocation is accepted: python3 -I preflight.py ...
    if not sys.flags.isolated:
        r = {"schema": "yuclaw.preflight/1", "result": "BLOCKED", "invocation": {"state": "INVOCATION_NOT_ISOLATED",
             "required": "python3 -I mac_handoff/preflight.py [--candidate DIR] [--venv PATH] [--json OUT.json]",
             "why": "without -I, PYTHONPATH/PYTHONHOME/user-site startup files are loaded before this checker runs and could change what it reports"}}
        return finish(r, argv[argv.index("--json") + 1] if "--json" in argv else None, 2)
    if "--candidate" in argv:                                                     # check another candidate folder from here
        HERE = pathlib.Path(argv[argv.index("--candidate") + 1]).resolve()
    venv = argv[argv.index("--venv") + 1] if "--venv" in argv else None
    out_json = argv[argv.index("--json") + 1] if "--json" in argv else None
    r = {"schema": "yuclaw.preflight/1", "network": "none used (local files only)",
         "interpreter": {"version": platform.python_version(), "executable": sys.executable, "ok_for_requires_python": sys.version_info >= (3, 10)},
         "platform": {"system": platform.system(), "release": platform.release(), "machine": platform.machine(), "platform": platform.platform()}}
    try:
        import venv as _v  # noqa: F401
        r["interpreter"]["venv_module"] = True
    except ImportError:
        r["interpreter"]["venv_module"] = False
    if "--ownership-only" in argv:                                                # R03-23: used by install.sh before anything is written
        lock = HERE / "pins" / "runtime.lock"
        ws_ = sorted((HERE / "wheel").glob("yuclaw-*.whl")) + [HERE / m.group(1) for m in (re.match(r"(wheelhouse/\S+\.whl) ", l.strip() + " ") for l in (lock.read_text().splitlines() if lock.exists() else [])) if m]
        r["ownership"] = ownership(ws_); r["result"] = "BLOCKED" if r["ownership"]["state"] != "NO_OVERLAP_AMONG_THESE_WHEELS" else "NO_OVERLAP"
        return finish(r, out_json, 0 if r["result"] == "NO_OVERLAP" else 1)
    wheels = sorted((HERE / "wheel").glob("yuclaw-*.whl"))
    if len(wheels) != 1:
        r["wheel"] = {"state": "MISSING_OR_AMBIGUOUS", "found": [w.name for w in wheels]}
        return finish(r, out_json, 2)
    whl = wheels[0]; got = sha(whl)
    r["wheel"] = {"file": whl.name, "sha256": got, **wheel_binding(HERE, whl, got)}
    if r["wheel"]["state"] != "MATCHES_CANDIDATE_RECORD":
        r["result"] = "BLOCKED"
        return finish(r, out_json, 1)
    with zipfile.ZipFile(whl) as z:
        meta = z.read(next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))).decode()
    reqs = [l.split(":", 1)[1].strip() for l in meta.splitlines() if l.startswith("Requires-Dist:")]
    core = [q for q in reqs if "extra ==" not in q]; extras = sorted(set(re.findall(r"extra == '([^']+)'", meta)))
    r["wheel"]["version"] = re.search(r"^Version: (.+)$", meta, re.M).group(1); r["wheel"]["requires_python"] = (re.search(r"^Requires-Python: (.+)$", meta, re.M) or [None, None])[1]
    pins = {}
    lock = HERE / "pins" / "runtime.lock"
    for line in (lock.read_text().splitlines() if lock.exists() else []):
        m = re.match(r"wheelhouse/(\S+\.whl) --hash=sha256:([0-9a-f]{64})", line.strip())
        if m:
            fn = m.group(1); name = norm(fn.split("-")[0]); ver = fn.split("-")[1]; p = HERE / "wheelhouse" / fn
            pins[name] = {"package": name, "version": ver, "file": fn, "sha256_pinned": m.group(2), "tags": wheel_tags(fn), "cached": p.exists(),
                          "hash_verified": p.exists() and sha(p) == m.group(2)}
    r["ownership"] = ownership([whl] + [HERE / "wheelhouse" / v["file"] for v in pins.values() if v["cached"]])
    installed = {}
    if venv:
        py = pathlib.Path(venv) / "bin" / "python"
        artifacts = [{"package": "yuclaw", "version": r["wheel"]["version"], "wheel": str(whl)}]
        artifacts += [{"package": k, "version": v["version"], "wheel": str(HERE / "wheelhouse" / v["file"])} for k, v in pins.items()]
        layout = venv_layout(venv)
        try:
            if layout["state"] != "INTERPRETER_START_VERIFIED":                    # R03-24: nothing from the environment is started
                raise ValueError("interpreter start not trusted: " + ", ".join(layout["problems"])[:180])
            pr = subprocess.run([str(py), "-I", "-S", "-c", INSTALLED_CHECK, json.dumps(artifacts), str(pathlib.Path(venv).resolve())], capture_output=True, text=True, timeout=60)
            if pr.returncode: raise ValueError("venv inspection failed")
            check = json.loads(pr.stdout)
            installed = {norm(k): v for k, v in check["versions"].items()}
            valid = len(check["artifacts"]) == len(artifacts) and all(x["state"] == "MATCH" for x in check["artifacts"]) and not check.get("startup_hooks") and not check.get("redirects")
            r["venv"] = {"path": str(venv), "state": "MATCHES_WHEEL_BYTES" if valid else "INSTALLED_BYTES_DIFFER", "artifacts": check["artifacts"]}
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            r["venv"] = {"path": str(venv), "state": "INTERPRETER_START_NOT_TRUSTED" if layout["state"] != "INTERPRETER_START_VERIFIED" else "UNREADABLE", "why": str(exc)[:200]}
        r["venv"]["interpreter_start"] = layout
    r["minimal_workflow_runtime"] = {"scope": "yuclaw wheel (--no-deps) + exact hash pins below; runs the v9.delta workbench, projects, funding plans, workbooks, packages and offline verification",
                                     "pins": [dict(v, installed=installed.get(k)) for k, v in sorted(pins.items())],
                                     "state": "READY_OFFLINE" if pins and all(v["hash_verified"] for v in pins.values()) else "PIN_ARTIFACT_MISSING_OR_CHANGED",
                                     "yuclaw_installed": installed.get("yuclaw")}
    missing = []
    for q in core:
        m = re.match(r"([A-Za-z0-9_.\-]+)\s*(.*)", q); name = norm(m.group(1)); spec = m.group(2).strip() or None
        missing.append({"package": name, "declared": spec, "exact_pin": pins[name]["version"] if name in pins else "UNRESOLVED", "platform_artifact": "UNRESOLVED",
                        "sha256": pins[name]["sha256_pinned"] if name in pins else "UNRESOLVED", "availability": "CACHED" if name in pins else "NOT_IN_CANDIDATE_WHEELHOUSE",
                        "installed_in_venv": installed.get(name), "note": "a declared minimum is not a reproducible pin; no compatible approved artifact is present, so nothing is installed"})
    r["declared_full_dependencies"] = {"scope": "the wheel's Requires-Dist without extras; NOT installed by install.sh; code paths that import them do not run in the minimal runtime",
                                       "count": len(missing), "not_cached": sum(1 for x in missing if x["availability"] != "CACHED"), "manifest": missing}
    r["optional_extras"] = {"declared": extras, "state": "OUT_OF_SCOPE_NOT_INSTALLED"}
    ok = r["interpreter"]["ok_for_requires_python"] and r["interpreter"]["venv_module"] and r["wheel"]["state"] == "MATCHES_CANDIDATE_RECORD" and r["minimal_workflow_runtime"]["state"] == "READY_OFFLINE"
    ok = ok and (not venv or r.get("venv", {}).get("state") == "MATCHES_WHEEL_BYTES") and r["ownership"]["state"] == "NO_OVERLAP_AMONG_THESE_WHEELS"
    r["result"] = "MINIMAL_RUNTIME_INSTALLABLE_OFFLINE" if ok else "BLOCKED"
    return finish(r, out_json, 0 if ok else 1)


def finish(r, out_json, rc):
    txt = json.dumps(r, indent=1, ensure_ascii=False)
    if out_json:
        pathlib.Path(out_json).write_text(txt + "\n", encoding="utf-8")
    print(txt)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
