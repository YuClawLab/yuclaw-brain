"""PDF text derivatives with recorded provenance (V10 R03-12 W4). The original PDF is never changed. The installed poppler pdftotext is used
if present, started by the protected reader (R03-48 wp, isolation.py: operating-system confined, no shell, a private staged copy, a time
limit and an output limit); this process only checks the tool's version and splits the returned text into pages. Filenames from
the archive never reach a command line: the tool only ever sees a fixed name in the private directory.

Pages keep physical_index (1-based position in the file) apart from any printed label. pdftotext does not report PDF page labels, so
printed_label stays None; a number found on the last line of a page is recorded only as printed_footer_candidate.
Location states: EXACT (raw page text), NORMALIZED_MATCH (only after collapsing whitespace; the policy is recorded and it is not an exact
match), AMBIGUOUS_OCCURRENCES, OCR_DERIVED_MATCH (only if the derivative says it came from OCR), PAGE_HAS_NO_TEXT_LAYER, LOCATION_UNAVAILABLE.
Words on one line have line-box evidence from -bbox-layout. Which column a number belongs to is NOT established: LAYOUT_NOT_ESTABLISHED."""
from __future__ import annotations

import copy
import hashlib
import html
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

METHOD = "pdftotext-layout/1"
NORMALIZATION = "whitespace-collapse/1: runs of spaces, tabs and line breaks become one space; no other change, no spelling or hyphen repair"
TIMEOUT_S = 60
MAX_OUTPUT = 32_000_000
MAX_INPUT = 64_000_000
_mem: dict = {}


def _parser_environment(directory):
    # Deliberately omit user credentials, proxy settings and user configuration.
    return {"HOME": str(directory), "TMPDIR": str(directory), "LC_ALL": "C", "PATH": os.defpath}


def tool(name: str = "pdftotext") -> dict:
    from v9.delta import macpriv as _mp
    if _mp.in_child() and name == "pdftotext":                                     # R03-50 wa: the sandboxed macOS server may not start it; its launcher asked
        return _mp.pdf_tool()
    p = shutil.which(name)
    if not p:
        return {"state": "TOOL_UNAVAILABLE", "name": name}
    try:
        p = os.path.abspath(p)
        with tempfile.TemporaryDirectory(prefix="yuclaw_probe_") as d:
            r = subprocess.run([p, "-v"], capture_output=True, timeout=10, check=False,
                               env=_parser_environment(d), cwd=d, stdin=subprocess.DEVNULL)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {"state": "TOOL_UNAVAILABLE", "name": name, "reason": type(exc).__name__}
    v = re.search(r"version ([\d.]+)", (r.stderr or r.stdout).decode("utf-8", "replace"))
    return {"state": "AVAILABLE", "name": name, "path": p, "version": v[1] if v else "UNKNOWN"}


def _bounded(raw: bytes, args: list):
    """(state, stdout) of pdftotext with `args` ("<input>" names the staged file) run by the protected reader (R03-48 wp, A15.06):
    started confined (Landlock: read only its libraries, its data and the one staged input, write nothing, no TCP; seccomp: no socket
    of any family, no new process), with the same time and output limits. A partial output is never returned as a success.
    No in-process or unconfined fallback: IsolationRefusal when the protected reader is unavailable."""
    from v9.delta import isolation
    return isolation.pdf_command(raw, list(args))


def _footer(text: str):
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    m = re.fullmatch(r"(?:page\s*)?-?\s*(\d{1,4})\s*-?", lines[-1], re.I) if lines else None
    return m[1] if m else None


def derive(raw: bytes) -> dict:
    """Text derivative with provenance, or a state explaining why there is none. Never raises for a bad PDF."""
    sha = hashlib.sha256(raw).hexdigest(); base = {"schema": "yuclaw.pdf-derivative/1", "method": METHOD, "input_sha256": sha, "normalization_for_matching": NORMALIZATION}
    if len(raw) > MAX_INPUT:
        return base | {"state": "INPUT_TOO_LARGE"}
    if not raw.startswith(b"%PDF"):
        return base | {"state": "NOT_A_PDF"}
    t = tool()
    if t["state"] != "AVAILABLE":
        return base | {"state": "TOOL_UNAVAILABLE", "tool": t}
    st, out = _bounded(raw, ["-layout", "-enc", "UTF-8", "<input>", "-"])
    if st != "OK":
        return base | {"state": st, "tool": t}
    txt = out.decode("utf-8", "replace"); pages_raw = txt.split("\f")
    if pages_raw and not pages_raw[-1].strip():
        pages_raw = pages_raw[:-1]
    pages = [{"physical_index": i + 1, "printed_label": None, "printed_label_state": "NOT_REPORTED_BY_TOOL", "printed_footer_candidate": _footer(p), "text": p, "text_sha256": hashlib.sha256(p.encode("utf-8")).hexdigest(), "chars": len(p), "has_text_layer": bool(p.strip())} for i, p in enumerate(pages_raw)]
    return base | {"state": "DERIVED", "tool": {k: t[k] for k in ("name", "version")}, "invocation": ["pdftotext", "-layout", "-enc", "UTF-8", "<input>", "-"], "output_sha256": hashlib.sha256(out).hexdigest(), "pages": pages, "n_pages": len(pages), "pages_without_text_layer": [p["physical_index"] for p in pages if not p["has_text_layer"]]}


def store(index_dir, d: dict):
    """Keep a successful derivative under its input hash and tool version. A failed attempt writes nothing, so an earlier result stays usable."""
    if d.get("state") != "DERIVED":
        return None
    root = pathlib.Path(index_dir); root.mkdir(parents=True, exist_ok=True)
    p = root / f'{d["input_sha256"]}.{d["tool"]["name"]}-{d["tool"]["version"]}.json'
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(d, ensure_ascii=False, sort_keys=True)); os.replace(tmp, p)
    return p


def stored(index_dir, sha: str) -> dict | None:
    root = pathlib.Path(index_dir)
    if not re.fullmatch(r"[0-9a-f]{64}", sha or "") or not root.is_dir():
        return None
    for p in sorted(root.glob(f"{sha}.*.json")):
        try:
            if p.is_symlink() or p.stat().st_size > MAX_OUTPUT * 6:
                continue
            d = json.loads(p.read_text())
            if not isinstance(d, dict) or d.get("input_sha256") != sha or d.get("state") != "DERIVED":
                continue
            pages = d["pages"]
            if not isinstance(pages, list) or len(pages) != d["n_pages"]:
                continue
            if all(isinstance(page, dict) and page.get("physical_index") == n
                   and isinstance(page.get("text"), str)
                   and hashlib.sha256(page["text"].encode()).hexdigest() == page.get("text_sha256")
                   for n, page in enumerate(pages, 1)):
                return d
        except (KeyError, ValueError, OSError, RecursionError):
            continue
    return None


def view(raw: bytes, index_dir=None) -> dict:
    """A text view compatible with passages.text_view, carrying the page structure. Prefers a stored derivative with the same input hash."""
    sha = hashlib.sha256(raw).hexdigest()
    from v9.delta import isolation as _iso                               # R03-52 xp (XP-TWO-WS-01): one cache per scope (server + workspace);
    key = (_iso.current_scope(), str(index_dir or ""), sha)               # a derivative read from one workspace's stored folder stays there
    if key in _mem:
        return copy.deepcopy(_mem[key])
    d = stored(index_dir, sha) if index_dir else None
    d = d or derive(raw)
    if d["state"] != "DERIVED":
        return {"text": "", "bytes": b"", "sha256": None, "method": METHOD, "source_sha256": sha, "derivative": {k: v for k, v in d.items() if k != "pages"}, "state": d["state"]}
    t = "\f".join(p["text"] for p in d["pages"]); b = t.encode("utf-8")
    v = {"text": t, "bytes": b, "sha256": hashlib.sha256(b).hexdigest(), "method": METHOD, "source_sha256": sha, "derivative": {k: x for k, x in d.items() if k != "pages"}, "pages": d["pages"], "state": "DERIVED"}
    if len(_mem) > 32:
        _mem.clear()
    _mem[key] = copy.deepcopy(v)
    return v


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def locate(v: dict, quote: str, occ: int | None = None) -> dict:
    """Find a quotation across pages. Raw matches are EXACT; whitespace-only matches are NORMALIZED_MATCH and carry the policy."""
    if v.get("state") != "DERIVED":
        return {"status": v.get("state") or "DERIVATION_FAILED"}
    raw_hits, norm_hits = [], []
    for p in v["pages"]:
        if not p["has_text_layer"]:
            continue
        i = p["text"].find(quote)
        while i >= 0:
            raw_hits.append((p, i)); i = p["text"].find(quote, i + max(1, len(quote)))
        n = _norm(p["text"]); q = _norm(quote); i = n.find(q)
        while q and i >= 0:
            norm_hits.append((p, i)); i = n.find(q, i + max(1, len(q)))
    hits, kind = (raw_hits, "EXACT") if raw_hits else (norm_hits, "NORMALIZED_MATCH")
    if not hits:
        nl = v.get("derivative", {}).get("pages_without_text_layer") or []
        return {"status": "PAGE_HAS_NO_TEXT_LAYER" if nl and len(nl) == v.get("derivative", {}).get("n_pages") else "LOCATION_UNAVAILABLE", "pages_without_text_layer": nl}
    if len(hits) > 1 and occ is None:
        return {"status": "AMBIGUOUS_OCCURRENCES", "occurrences": len(hits), "match_kind": kind, "candidates": [{"occurrence": n + 1, "physical_index": h[0]["physical_index"], "printed_footer_candidate": h[0]["printed_footer_candidate"], "before": "", "after": "", "char_start": h[1]} for n, h in enumerate(hits[:12])], "listed": min(12, len(hits))}
    k = occ or 1
    if k < 1 or k > len(hits):
        return {"status": "OCCURRENCE_OUT_OF_RANGE", "requested": k, "occurrences": len(hits)}
    p, i = hits[k - 1]
    st = kind if len(hits) == 1 else ("EXACT_SELECTED" if kind == "EXACT" else "NORMALIZED_MATCH")
    if (v.get("derivative") or {}).get("derivation") == "OCR":             # machine reading of an image: never reported as an exact text match
        st = "OCR_DERIVED_MATCH"
    out = {"status": st, "match_kind": kind, "occurrences": len(hits), "occurrence": k, "physical_index": p["physical_index"], "printed_label": None, "printed_footer_candidate": p["printed_footer_candidate"], "page_text_sha256": p["text_sha256"]}
    if kind == "NORMALIZED_MATCH":
        out |= {"normalization": NORMALIZATION, "exact_raw_match": False}
    else:
        offset = sum(len(x["text"]) + 1 for x in v["pages"][:p["physical_index"] - 1]) + i
        out |= {"char_start": offset, "char_end": offset + len(quote)}
    return out


def layout_lines(raw: bytes, page: int) -> dict:
    """One page's text lines with bounding boxes from pdftotext -bbox-layout. A line box is navigation evidence: words share a line. It does not
    establish which column a number belongs to."""
    t = tool()
    if t["state"] != "AVAILABLE":
        return {"state": "TOOL_UNAVAILABLE", "tool": t}
    st, out = _bounded(raw, ["-bbox-layout", "-f", str(int(page)), "-l", str(int(page)), "<input>", "-"])
    if st != "OK":
        return {"state": st}
    lines = []
    for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', out.decode("utf-8", "replace"), re.S):
        words = [w for w in re.findall(r"<word [^>]*>(.*?)</word>", m[5], re.S)]
        lines.append({"bbox": [float(m[1]), float(m[2]), float(m[3]), float(m[4])], "text": html.unescape(" ".join(words))})
    return {"state": "LINES_ONLY", "physical_index": page, "lines": lines, "column_association": "LAYOUT_NOT_ESTABLISHED", "note": "line boxes are a navigation aid; no number is assigned to a column from them"}
