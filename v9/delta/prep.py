"""R03-23 (order section 12): research-preparation status that travels with the data.

A research-preparation workspace is an isolated workspace (ISOLATED_WORKSPACE.json) for AI-drafted research on real issuers. It is
NOT a fictional practice workspace and nothing in it is owner-accepted. Its status is recorded once, in the isolation marker, and
every output that leaves the workspace carries it visibly (HTML pages, plan briefs, funding workbooks) and structurally (project
packages: a manifest field plus a required semantic, so a reader that does not know the status refuses the package instead of
silently dropping it). Per-input source/assumption labels are unchanged: the banner never turns a sourced amount into an assumption.
Export, import and replay never infer owner acceptance."""
from __future__ import annotations

import datetime
import hashlib
import html
import json
import pathlib

from v9.delta import research as R
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.research-preparation/1"
SRC = "v10/sources/preparation"                     # inside the source-index default roots
SEMANTIC = "yuclaw.research-preparation/1"          # required semantic of a package exported from such a workspace
BANNER = {"en": "Research preparation — AI-drafted, unreviewed, contains assumed inputs",
          "fr": "Préparation de recherche — rédigé par IA, non relu, contient des données supposées"}
DETAIL = {"en": "Nothing here is owner-accepted. Each input keeps its own label (sourced or assumed); this banner does not change them.",
          "fr": "Rien ici n'est accepté par le propriétaire. Chaque donnée garde sa propre étiquette (sourcée ou supposée) ; ce bandeau ne la change pas."}


UNREADABLE_DETAIL = {"read": "{n} (this workspace's research-preparation marker) cannot be read; the marker was not changed",
                     "status": "{n} (this workspace's research-preparation marker) carries an unknown preparation status; the marker was not changed"}


def status(desk_root, purpose: str = "export") -> dict | None:
    """The workspace's preparation status, or None. A malformed marker is refused, never ignored.
    R0340-ERR-01: the refusal says what failed and that the marker was not changed; an export adds that nothing was exported, a page view
    (purpose="page") does not claim an export (whether anything was saved is said by the page that shows it)."""
    p = pathlib.Path(desk_root) / R.ISOLATION_MARKER
    if not p.is_file():
        return None
    tail = {"export": "; nothing was exported", "save": "; nothing was saved"}.get(purpose, "")       # read before anything is written
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise DeltaRefusal("PREPARATION_MARKER_UNREADABLE", UNREADABLE_DETAIL["read"].format(n=p.name) + tail) from None
    s = m.get("preparation") if isinstance(m, dict) else m
    if s is None:
        return None
    if not isinstance(s, dict) or s.get("schema") != SCHEMA or s.get("state") != "RESEARCH_PREPARATION":
        raise DeltaRefusal("PREPARATION_MARKER_UNREADABLE", UNREADABLE_DETAIL["status"].format(n=p.name) + tail)
    return dict(s, marker_sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def record(desk_root, purpose: str = "export") -> dict | None:
    """The structured status that travels in packages/briefs/workbook export records (provenance: the marker's digest)."""
    s = status(desk_root, purpose)
    if not s:
        return None
    return {"schema": SCHEMA, "state": "RESEARCH_PREPARATION", "review": s.get("review", "AI_DRAFTED_UNREVIEWED"), "assumed_inputs": bool(s.get("assumed_inputs", True)),
            "owner_acceptance": "NONE", "label": s.get("label"), "set_at": s.get("set_at"), "banner": dict(BANNER),
            "provenance": {"source": R.ISOLATION_MARKER, "sha256": s["marker_sha256"]}}


def banner_text(lang: str) -> str:
    return BANNER["fr" if lang == "fr" else "en"]


def banner_html(lang: str) -> str:
    L = "fr" if lang == "fr" else "en"
    return (f'<p class="banner" role="note" data-preparation="RESEARCH_PREPARATION"><strong>{html.escape(BANNER[L])}</strong>'
            f' <span class="mut">{html.escape(_page_fr(DETAIL[L]) if L == "fr" else DETAIL[L])}</span></p>')


def _page_fr(s_):
    """R03-43 xl (R0343 F1-03): the French banner detail on a PAGE uses French typography; DETAIL itself stays as stored, because it
    also travels inside funding briefs (fbrief claims), whose bytes are compared on replay."""
    from v9.delta.frtypo import fr
    return fr(s_)


def init(root, *, label: str) -> dict:
    """A new, empty research-preparation workspace (same layout as a practice folder, no fictional seed). Refuses a non-empty folder."""
    from v9.delta.store import DeltaStore
    from v9.delta import srcindex as SI
    root = pathlib.Path(root).resolve(); label = R.clean_text(label or "", 160)
    if not label:
        raise DeltaRefusal("PREPARATION_INPUT", "a research-preparation workspace needs a label; nothing was written")
    if root.exists() and any(root.iterdir()):
        raise DeltaRefusal("PREPARATION_NOT_EMPTY", f"{root} must be a new or empty directory; nothing was written")
    desk = root / "desk"
    for p in (desk / "scenarios", desk / "theses", desk / "review", desk / "changes", desk / "workbooks/inbox", desk / "canada", root / SRC, root / "research", root / "out", root / "evidence"):
        p.mkdir(parents=True, exist_ok=True)
    DeltaStore(root / "research/ledger", create=True)
    (desk / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "kind": "RESEARCH_PREPARATION", "label": label, "pools": {}, "freshness_note": dict(BANNER), "companies": {}}, ensure_ascii=False))
    marker = R.mark_isolated(desk, "research preparation (real-issuer drafts; AI-drafted, unreviewed, contains assumed inputs)")
    m = json.loads(marker.read_text())
    m["preparation"] = {"schema": SCHEMA, "state": "RESEARCH_PREPARATION", "review": "AI_DRAFTED_UNREVIEWED", "assumed_inputs": True, "label": label,
                        "set_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    m["real_desk"] = False; m["fictional"] = False
    marker.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n")
    (root / SRC / "FETCH.json").write_text(json.dumps({"documents": []}, indent=1))
    ip = SI.index_path(desk); ip.parent.mkdir(parents=True, exist_ok=True); ip.write_text(json.dumps(SI.build(root, ledger_file=None), sort_keys=True))
    return {"root": str(root), "desk": str(desk), "workspace": str(root / "research/ledger"), "out": str(root / "out"), "preparation": record(desk)}


TICKER_RE = r"^[A-Z][A-Z0-9.]{0,9}$"


def _publication_text(text: str) -> tuple:
    """R03-42 wc (R0342-WC-INTAKE-01): a publication time is a real calendar date (YYYY-MM-DD) or a real instant with Z or an explicit offset.
    An offset is stored as the same instant in UTC (every cutoff reader compares UTC) and the text as given is returned to be kept beside it.
    Anything else ('2026-10-29junk', '2026-02-30', a time without a zone) is refused: a publication time is never guessed."""
    from v9.delta import source_chrono as SC
    if SC.real_date(text):
        return text, None
    t = SC.utc_instant(text)
    if t is None:
        raise DeltaRefusal("PREPARATION_INPUT", f"published must be a date YYYY-MM-DD or a date and time with Z or an offset (e.g. 2026-10-29T20:00:00-05:00), not {text!r}; nothing was written")
    if text.endswith("Z"):
        return text, None
    body = text[:-6]; frac = body.partition(".")[2]; minute = body.count(":") == 1
    t0 = SC.utc_instant(body.partition(".")[0] + text[-6:])                 # the whole-second (or minute) instant; the fraction is the same in every zone
    return t0.strftime("%Y-%m-%dT%H:%M" if minute else "%Y-%m-%dT%H:%M:%S") + (f".{frac}" if frac else "") + "Z", text


def add_document(root, data_path, *, ticker: str, name: str, url: str, published: str, retrieved: str, title: str, form: str = "PRIMARY") -> dict:
    """Copy ONE already-archived primary document (local file; nothing is fetched) into a research-preparation workspace, index it
    with its stated publication/retrieval dates, and register its issuer so questions and cited values can name it. The bytes are
    kept exactly; their sha256 is the document identity. Refused outside a research-preparation workspace."""
    import re
    from v9.delta import srcindex as SI
    root = pathlib.Path(root).resolve(); desk = root / "desk"
    if not status(desk):
        raise DeltaRefusal("NOT_A_PREPARATION_WORKSPACE", "documents are added only to a research-preparation workspace (prep-init); nothing was written")
    if not re.match(TICKER_RE, ticker or "") or not R.clean_text(name or "", 160):
        raise DeltaRefusal("PREPARATION_INPUT", "give a ticker (A-Z, digits, dot) and an issuer name; nothing was written")
    for k, v in (("published", published), ("retrieved", retrieved)):
        if not re.match(r"^\d{4}-\d{2}-\d{2}", v or ""):
            raise DeltaRefusal("PREPARATION_INPUT", f"{k} must start with a YYYY-MM-DD date; nothing was written")
    published, published_original = _publication_text(published)
    src_file = pathlib.Path(data_path)
    if src_file.is_symlink() or not src_file.is_file():
        raise DeltaRefusal("PREPARATION_INPUT", "the document must be a regular local file (not a link); nothing was written")
    b = src_file.read_bytes()
    if len(b) > SI.MAX_FILE_BYTES:
        raise DeltaRefusal("PREPARATION_INPUT", "the document is larger than the source-index limit; nothing was written")
    sha = hashlib.sha256(b).hexdigest(); suffix = src_file.suffix.lower() if src_file.suffix.lower() in (".htm", ".html", ".txt", ".pdf", ".json", ".xml") else ".bin"
    dst = root / SRC / f"{ticker.replace('.', '_')}_{sha[:12]}{suffix}"
    ip0 = SI.index_path(desk); idx0 = json.loads(ip0.read_text()) if ip0.exists() else {"documents": {}}
    rec_ = ((idx0.get("documents") or {}).get(sha) or {}).get("publication") or []
    if rec_:                                                                    # IR42-05: the same bytes are already indexed — nothing at all is written
        rec0 = rec_[0]; tk0 = str(rec0.get("source_id") or "").split(":")[1] if str(rec0.get("source_id") or "").startswith("prep:") else None
        fetch0 = json.loads((root / SRC / "FETCH.json").read_text()); nm = next((x.get("name") for x in fetch0["documents"] if x.get("sha256") == sha), None)
        given = (("url", url, rec0.get("url")), ("published_at", published, rec0.get("published_at")), ("ticker", ticker, tk0), ("issuer", name, rec0.get("issuer")))
        return {"sha256": sha, "path": str((root / SRC / nm).relative_to(root)) if nm else None, "ticker": tk0, "issuer": rec0.get("issuer"), "duplicate": True,
                "published_at": rec0.get("published_at"), "url": rec0.get("url"), "written": False,
                "not_recorded": {k: v for k, v, was in given if v != was} or None,
                "note": "these exact bytes were already in the workspace: nothing was written (no copy, no index, issuer or ticker change); the document keeps its first recorded address, publication time and issuer"}
    if not dst.exists():
        dst.write_bytes(b)
    fetch = json.loads((root / SRC / "FETCH.json").read_text())
    if not any(x.get("sha256") == sha for x in fetch["documents"]):
        # R03-23 (D23-12): the status is the original retrieval's (RETRIEVED, at its own time); the copy is recorded separately.
        # Source readers only serve RETRIEVED deliveries, so any other status made every added document uncitable.
        fetch["documents"].append({"name": dst.name, "url": url, "status": "RETRIEVED", "sha256": sha, "retrieved_at": retrieved, "final_url": url, "content_type": None, "title": title,
                                   "delivery": "COPIED_FROM_LOCAL_ARCHIVE (bytes verified by sha256; nothing fetched by this command)"})
        (root / SRC / "FETCH.json").write_text(json.dumps(fetch, indent=1))
    ip = SI.index_path(desk); old = json.loads(ip.read_text()) if ip.exists() else {"documents": {}}; idx = SI.build(root, ledger_file=None)
    for h, doc in idx["documents"].items():
        if h in old.get("documents", {}):
            idx["documents"][h] = old["documents"][h]
    x = idx["documents"][sha]
    already = list(x.get("publication") or [])
    if not x.get("publication"):
        x["roles"] = ["PREPARATION_SOURCE"]
        x["publication"] = [{"source_id": f"prep:{ticker}:{sha[:12]}", "version": 1, "url": url, "title": title, "form": form, "issuer": name, "accession": None, "published_at": published,
                             "published_at_status": "OBSERVED", "rights": "PUBLIC_PRIMARY_DOCUMENT", "fictional": False}]
        if published_original:
            x["publication"][0]["published_at_original"] = published_original    # R03-42 wc: the text as given; published_at is the same instant in UTC
    ip.write_text(json.dumps(idx, sort_keys=True))
    meta = json.loads((desk / "DESK.json").read_text())
    meta.setdefault("companies", {})[ticker] = {"name": name, "pool": "preparation", "files_dir": f"c/{ticker}", "coverage": {"state": "IDENTITY_ONLY", "detail": dict(BANNER)},
                                                "freshness": {"label": {"en": "research preparation", "fr": "préparation de recherche"}}, "latest_filing": None}
    meta.setdefault("pools", {}).setdefault("preparation", [])
    if ticker not in meta["pools"]["preparation"]:
        meta["pools"]["preparation"].append(ticker)
    (desk / "c" / ticker).mkdir(parents=True, exist_ok=True); (desk / "DESK.json").write_text(json.dumps(meta, ensure_ascii=False))
    return {"sha256": sha, "path": str(dst.relative_to(root)), "ticker": ticker, "issuer": name, "published_at": published, "retrieved_at": retrieved}
