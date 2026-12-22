"""R03-52 xs: which build is installed, when many private candidates share the version string 9.1.0.

The version alone does not identify a build: every private v10 candidate since R03-10 and the tagged 9.1.0 release (v9.1.0) carry
"9.1.0". pip therefore treats a different 9.1.0 wheel as "already installed" and keeps the old one (observed with pip 24.0:
"yuclaw is already installed with the same version as the provided wheel", exit 0). This module states the identity that does tell
builds apart, from local metadata only (no network, no file outside the installed distribution, nothing written):

- wheel_sha256: the digest of the wheel file the installer recorded (PEP 610 direct_url.json, archive_info). pip records it for every
  install from a local wheel file; it is absent for an install from a source tree or an index without hashes (then None, never guessed);
- content_sha256: a digest of the payload entries of the installed RECORD (path + hash of every packaged file), leaving out what the
  installer writes per location (byte code, scripts under ../, INSTALLER, REQUESTED, direct_url.json, RECORD). It is the same for two
  installs of one wheel in different folders and equals content_sha256_of_wheel() of that wheel file. (The digest of the RECORD file
  itself, record_sha256, is NOT: direct_url.json and the script's interpreter line differ per folder.)
- files: whether every packaged file still has the hash the RECORD lists (protection_answers.code_match, all product roots);
- source: the commit and tree `git archive` wrote into resources/BUILD_SOURCE.txt (export-subst); a build from a working tree keeps the
  placeholder and is reported NOT_RECORDED;
- known_build: the private candidate whose wheel digest this is, from KNOWN_WHEELS (identification only: it does not say that the
  candidate's reading of saved records is known; rollback.TARGETS says that). A wheel not listed is reported as not listed, never as
  the newest build.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import pathlib

VERSION_NOTE = {
    "en": "The version number 9.1.0 is shared by the tagged 9.1.0 release and by every private v10 candidate; it does not identify a build. "
          "Compare wheel_sha256 (or content_sha256) with the digest listed beside the wheel you meant to install.",
    "fr": "Le numéro de version 9.1.0 est partagé par la version 9.1.0 étiquetée et par chaque candidat privé v10 ; il n’identifie pas une version précise. "
          "Comparez wheel_sha256 (ou content_sha256) avec l’empreinte indiquée à côté du fichier wheel que vous vouliez installer.",
}

# Private 9.1.0 candidates whose wheel digest is recorded in their CANDIDATE.json (identification only). Older sealed readers with an
# established reading of saved records are in rollback.TARGETS and are merged in below.
KNOWN_WHEELS = {
    "3cb9747be83a23f8e9b28cc653afc68a14167badce7730c1f5025ce87f11657f": ("R03-45C_3ef5bacb1093", "3ef5bacb10931a554d389f71d129b4713dad971c"),
    "c07c5efd498437b7c3fd0e22a1351c10edb79a9dfc8cf2bfcf81a45e1683a5c7": ("R03-47 reference wheel", None),
    "5d68a82cd61a5ec1a0de505aeb3c5f16f3c725d625989a53de2d012be6fcd703": ("R03-48C_195221cb2bca", "195221cb2bcaf56faebeef4366869f4db8c7a7e0"),
    "b2cf402045b0024c5e99cdf74384e44aed23dafac326a552bc22aed19eb91e5a": ("R03-48C_52b950d912fb", "52b950d912fb141e63390fa7dc981f8f084b1897"),
    "8507efb83da4a18b2722ef75665e7274d7c38056228d8e6e62772681f06d7678": ("R03-48C_81b076f67faf", "81b076f67fafea9e496210ecd05ff163375b8a43"),
    "a11a0d516ee04b75e8175a2dce20542590c7feab235cab1e6ff028414143dbb6": ("R03-49C_7c9c1a84219e", "7c9c1a84219ec02530c0492698837f0be407a0e2"),
    "06059764263e95becdc3d233ab0fbad1dcceba5dfabf8bb4dba796565bdafa65": ("R03-49C_553a3088a151", "553a3088a151a3818007f3ca3fbd96a5fa3301f2"),
    "249bc4d3a3482a571b5ca0a1988ff8f957ac5170f0711d2d6bbb935b497d628b": ("R03-49C_abaf632caa61", "abaf632caa61c0f145d91539178f3488a22571ce"),
    "b34b8d64ad550b317d28d5f43a2dc0f4e610e19bc815000088d077a9bf62a05a": ("R03-50C_ae3b93abc745", "ae3b93abc74551a8bd0f790ff149c1db8888ee72"),
    "6e4d534789fa1909f575332215c683bcb550cb0ff5bf4d820f7c23f681b586f9": ("R03-51C_bc0b96a63732", "bc0b96a637322e59f3067121825b311f5cb6b9fe"),
}

_INSTALLER_FILES = ("RECORD", "INSTALLER", "REQUESTED", "direct_url.json")
_PLACEHOLDER = "$" + "Format:"                                                  # split so that export-subst never rewrites this constant


def known_wheels() -> dict:
    from v9.delta import rollback as RB
    out = {t["wheel_sha256"]: (t["candidate"], t["commit"]) for t in RB.TARGETS.values()}
    out.update(KNOWN_WHEELS)
    return out


def _payload(rows) -> list:
    """(path, 'sha256=…') of every packaged file; rows are RECORD rows (path, hash, size)."""
    keep = []
    for row in rows:
        if not row or not row[0] or len(row) < 2 or not row[1]:
            continue
        p = row[0].replace("\\", "/"); parts = p.split("/")
        if p.startswith("../") or ".." in parts or p.endswith(".pyc") or "__pycache__" in parts:
            continue
        if parts[0].endswith(".dist-info") and parts[-1] in _INSTALLER_FILES:
            continue
        keep.append((p, row[1]))
    return sorted(keep)


def content_digest(record_text: str) -> tuple:
    """(content_sha256, number of payload entries) of a RECORD text."""
    keep = _payload(csv.reader(io.StringIO(record_text)))
    return hashlib.sha256("".join(f"{p}\t{h}\n" for p, h in keep).encode()).hexdigest(), len(keep)


def content_sha256_of_wheel(path) -> str:
    """content_sha256 of a wheel file given by the operator: the archive is opened by the confined reader (isolation.open_zip, EP08), never
    in this process (R0352-XS-OLDPIP-01). Raises IsolationRefusal when the reader is unavailable, StopIteration without a top-level RECORD."""
    from v9.delta import isolation as ISO
    data = pathlib.Path(path).read_bytes()
    with ISO.open_zip(data) as z:
        rec = next(n for n in z.namelist() if n.endswith(".dist-info/RECORD") and n.count("/") == 1)
        return content_digest(z.read(rec).decode("utf-8"))[0]


def files_match(site, record_text: str, limit=20000) -> dict:
    """Read-only: does every packaged file under `site` still have the sha256 its RECORD lists? MATCHES_RECORD | MODIFIED | UNAVAILABLE."""
    import base64
    n = d = missing = 0
    for p, h in _payload(csv.reader(io.StringIO(record_text))):
        if p.split("/")[0].endswith(".dist-info"):
            continue
        n += 1
        if n > limit:
            return {"match": "UNAVAILABLE", "reason": "too many files", "files": n}
        mode, _, val = h.partition("=")
        try:
            got = base64.urlsafe_b64encode(hashlib.sha256((pathlib.Path(site) / p).read_bytes()).digest()).rstrip(b"=").decode()
        except FileNotFoundError:
            d += 1; missing += 1; continue
        except OSError:
            d += 1; continue
        if mode != "sha256" or got != val:
            d += 1
    if n == 0:
        return {"match": "UNAVAILABLE", "reason": "the record lists no packaged file", "files": 0}
    return {"match": "MODIFIED" if d else "MATCHES_RECORD", "files": n, "differing": d, "missing": missing}


def recorded_wheel_sha256(direct_url_text) -> str | None:
    """The wheel digest the installer recorded in direct_url.json, or None (absent, unreadable, not a sha256)."""
    try:
        d = json.loads(direct_url_text) if direct_url_text else None
    except ValueError:
        return None
    ai = d.get("archive_info") if isinstance(d, dict) else None
    if not isinstance(ai, dict):
        return None
    h = (ai.get("hashes") or {}).get("sha256") if isinstance(ai.get("hashes"), dict) else None
    if not h and isinstance(ai.get("hash"), str) and ai["hash"].startswith("sha256="):
        h = ai["hash"][7:]
    h = str(h or "").lower()
    return h if len(h) == 64 and all(c in "0123456789abcdef" for c in h) else None


def source() -> dict:
    """The commit/tree `git archive` substituted into resources/BUILD_SOURCE.txt; NOT_RECORDED for a build from a working tree."""
    p = pathlib.Path(__file__).resolve().parent / "resources" / "BUILD_SOURCE.txt"
    try:
        t = p.read_text(encoding="utf-8").strip()
    except OSError:
        return {"state": "NOT_RECORDED", "reason": "no build-source file"}
    parts = t.split()
    if _PLACEHOLDER in t or len(parts) != 2 or not all(len(x) == 40 and all(c in "0123456789abcdef" for c in x) for x in parts):
        return {"state": "NOT_RECORDED", "reason": "not built from a git archive (the placeholder was not substituted)"}
    return {"state": "RECORDED", "commit": parts[0], "tree": parts[1]}


def of_distribution(dist, lang="en", check_files=True) -> dict:
    """The identity of an installed distribution (importlib.metadata Distribution). Never raises."""
    out = {"version": None, "wheel_sha256": None, "wheel_sha256_basis": None, "content_sha256": None, "content_files": 0,
           "known_build": None, "version_note": VERSION_NOTE["fr" if lang == "fr" else "en"]}
    try:
        out["version"] = dist.version
        if dist.version == "10.0.0":
            out["version_note"] = (
                "Comparez l’empreinte SHA-256 du fichier wheel avec celle publiée pour YUCLAW 10.0.0."
                if lang == "fr" else
                "Compare the wheel SHA-256 with the published digest for YUCLAW 10.0.0."
            )
        rec = dist.read_text("RECORD")
        if rec:
            out["content_sha256"], out["content_files"] = content_digest(rec)
        w = recorded_wheel_sha256(dist.read_text("direct_url.json"))
        if w:
            out["wheel_sha256"] = w; out["wheel_sha256_basis"] = "recorded by the installer (direct_url.json) when this wheel file was installed"
            kb = known_wheels().get(w)
            out["known_build"] = {"candidate": kb[0], "commit": kb[1]} if kb else None
        else:
            out["wheel_sha256_basis"] = "not recorded (installed from a source tree or without a file digest)"
        if check_files and rec:
            out["files"] = files_match(pathlib.Path(dist.locate_file("")), rec)
    except Exception as exc:                                                     # noqa: BLE001 -- an identity that cannot be read is stated as such
        out["error"] = type(exc).__name__
    return out


def expect(identity: dict, want: str) -> list:
    """Problems when the installed build is not the wheel `want` (a sha256, or a wheel file path). [] = it is that wheel."""
    want = str(want or "").strip(); probs = []
    w = want.lower() if len(want) == 64 and all(c in "0123456789abcdefABCDEF" for c in want) else None
    cw = None
    if w is None:
        p = pathlib.Path(want).expanduser()
        try:
            w = hashlib.sha256(p.read_bytes()).hexdigest(); cw = content_sha256_of_wheel(p)
        except Exception as exc:                                                 # noqa: BLE001 -- unreadable, not a wheel, refused by the confined reader
            return [f"EXPECTED_WHEEL_UNREADABLE: {p.name} ({getattr(exc, 'code', None) or type(exc).__name__})"]
    if identity.get("wheel_sha256") is None:
        if cw is None:
            probs.append("WHEEL_DIGEST_NOT_RECORDED: the installer recorded no wheel digest; give the wheel file to compare its content instead")
        elif identity.get("content_sha256") != cw:
            probs.append("CONTENT_DIFFERS: the installed files are not the content of that wheel")
    elif identity["wheel_sha256"] != w:
        kb = identity.get("known_build") or {}
        probs.append(f"OTHER_WHEEL_INSTALLED: the installed wheel is {identity['wheel_sha256'][:12]}…" + (f" ({kb['candidate']})" if kb.get("candidate") else "") + f", not {w[:12]}…")
    elif cw is not None and identity.get("content_sha256") != cw:
        probs.append("CONTENT_DIFFERS: the installed files are not the content of that wheel")
    f = identity.get("files") or {}
    if f and f.get("match") != "MATCHES_RECORD":
        probs.append(f"FILES_CHANGED: {f.get('differing')} installed product file(s) differ from the package record ({f.get('match')})")
    return probs


def of_venv(venv) -> dict:
    """The identity of the yuclaw distribution inside another environment folder, read from its files only (nothing there is run)."""
    v = pathlib.Path(venv).expanduser()
    cands = sorted(v.glob("lib/python*/site-packages/yuclaw-*.dist-info")) + sorted(v.glob("Lib/site-packages/yuclaw-*.dist-info"))
    if len(cands) != 1:
        return {"state": "NOT_FOUND" if not cands else "AMBIGUOUS", "dist_info": len(cands)}
    di = cands[0]

    def rd(n):
        try:
            return (di / n).read_text(encoding="utf-8")
        except OSError:
            return None
    rec = rd("RECORD"); meta = rd("METADATA") or ""
    ver = next((ln.split(":", 1)[1].strip() for ln in meta.splitlines() if ln.lower().startswith("version:")), None)
    cs, n = content_digest(rec) if rec else (None, 0)
    w = recorded_wheel_sha256(rd("direct_url.json"))
    kb = known_wheels().get(w) if w else None
    files = files_match(di.parent, rec) if rec else {"match": "UNAVAILABLE", "reason": "no RECORD"}
    return {"state": "FOUND", "version": ver, "wheel_sha256": w, "content_sha256": cs, "content_files": n,
            "known_build": {"candidate": kb[0], "commit": kb[1]} if kb else None, "files": files}
