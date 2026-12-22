"""R03-37 W03: one content item at a time (a brief, card, correction or page text), reviewed by an explicit decision.

An item is a draft (research NOTE, schema ITEM): the text in use, the proposed text, its dated sources, what the claim covers, the assumptions
and open points, in English and French. Saving, opening or exporting an item decides nothing.

A decision is written only through owner_auth (preview of the exact payload, then a separate confirmation) into its own append-only journal. It
is bound to the item's revision and text digest, its source list and the state of the pinned sources. A later edit, or a pinned source that can
no longer be verified, needs a new review; the earlier decision stays in the history. The local confirmation does not check who pressed the
button, so no record ever says "owner": it says that the identity was not checked, and that a practice workspace is fictional.

Receipts travel with the item in a project package as history. They never grant anything to the recipient, whose copy starts undecided."""
from __future__ import annotations

import fcntl
import json
import pathlib
import re
from collections import Counter

from v9.delta import owner_auth as OA, research as R, workspace as w
from v9.delta.contracts import DeltaRefusal
from v9.delta.store import now_ts

ITEM = "yuclaw.content-review-item/1"
RECEIPT = "yuclaw.content-decision-receipt/1"
PACKET = "yuclaw.content-review-packet/1"
OPERATION = "CONTENT_DECISION"
DECISIONS = ("ACCEPT", "REQUEST_CORRECTION", "REJECT", "LEAVE_UNRESOLVED")
NEEDS_NOTE = ("REQUEST_CORRECTION", "REJECT")
KINDS = ("BRIEF", "CARD", "CORRECTION", "PAGE_TEXT", "EXPORT")
PENDING, REVIEW_AGAIN = "PENDING", "NEEDS_REVIEW"
LANGS = ("en", "fr")
MAX_TEXT, MAX_LIST = 20_000, 40
_KEY = re.compile(r"^[A-Z0-9][A-Z0-9_.-]{1,60}$"); _SHA = re.compile(r"^[0-9a-f]{64}$"); _DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FIELDS = ("schema", "key", "content_kind", "entity", "title", "texts", "sources", "scope", "assumptions", "unresolved", "origin", "rows", "fictional")


# ---------------------------------------------------------------- items
def _pair(v, what, *, required=True):
    if isinstance(v, dict) and set(v) == set(LANGS):                          # IR42-208: too long is not "missing"
        for k in LANGS:
            if isinstance(v[k], str) and len(v[k]) > MAX_TEXT:
                raise DeltaRefusal("CONTENT_FIELD_TOO_LONG", f"{what}.{k}: this entry is {len(v[k]):,} characters; the limit for one entry is {MAX_TEXT:,}; shorten it")   # IR42-309
    if not isinstance(v, dict) or set(v) != set(LANGS) or any(not isinstance(v[k], str) or len(v[k]) > MAX_TEXT or (required and not v[k].strip()) for k in LANGS):
        raise DeltaRefusal("CONTENT_ITEM", f"{what}: give English and French text")
    return {k: v[k] for k in LANGS}


def check_item(b: dict) -> dict:
    """The stored item body. Unknown fields are refused; texts are kept exactly as written (display makes hidden characters visible)."""
    extra = set(b) - set(_FIELDS)
    if extra or b.get("schema", ITEM) != ITEM:
        raise DeltaRefusal("CONTENT_ITEM", f"not a content review item{': unknown ' + ', '.join(sorted(extra)) if extra else ''}")
    if not _KEY.match(str(b.get("key") or "")) or b.get("content_kind") not in KINDS:
        raise DeltaRefusal("CONTENT_ITEM", f"an item needs a key (A-Z, 0-9, . _ -) and a kind ({', '.join(KINDS)})")
    texts = b.get("texts")
    if not isinstance(texts, dict) or set(texts) != set(LANGS):
        raise DeltaRefusal("CONTENT_ITEM", "texts: give the English and the French version")
    out = {"schema": ITEM, "key": b["key"], "content_kind": b["content_kind"], "entity": str(b.get("entity") or "")[:80], "title": _pair(b.get("title"), "title"), "texts": {}, "sources": [],
           "scope": _pair(b.get("scope"), "scope"), "assumptions": [_pair(x, f"assumptions[{i_}]") for i_, x in enumerate((b.get("assumptions") or [])[:MAX_LIST])], "unresolved": [_pair(x, f"unresolved[{i_}]") for i_, x in enumerate((b.get("unresolved") or [])[:MAX_LIST])],
           "origin": {str(k)[:40]: str(v)[:300] for k, v in (b.get("origin") or {}).items()}, "rows": [str(x)[:40] for x in (b.get("rows") or [])[:MAX_LIST]], "fictional": bool(b.get("fictional"))}
    for lg in LANGS:
        t = texts[lg]
        if not isinstance(t, dict) or set(t) - {"current", "proposed"} or not isinstance(t.get("proposed"), str) or not t["proposed"].strip() or not isinstance(t.get("current") or "", str):
            raise DeltaRefusal("CONTENT_ITEM", f"texts.{lg}: proposed text is required; current text may be empty when nothing exists yet")
        if (n := len(t["proposed"]) + len(t.get("current") or "")) > MAX_TEXT:            # R0342-WH-LEN-01: too long is not "missing"
            raise DeltaRefusal("CONTENT_TEXT_TOO_LONG", f"texts.{lg}: the text is {n:,} characters (proposed and current together); the limit is {MAX_TEXT:,}; split it into several items")
        out["texts"][lg] = {"current": t.get("current") or None, "proposed": t["proposed"]}
    for s in (b.get("sources") or [])[:MAX_LIST]:
        if not isinstance(s, dict) or not str(s.get("document") or "").strip() or (s.get("sha256") is not None and not _SHA.match(str(s["sha256"]))) or any(s.get(k) is not None and not _DAY.match(str(s[k])) for k in ("document_date", "available_at")):
            raise DeltaRefusal("CONTENT_ITEM", "sources: each needs a document, dates as YYYY-MM-DD and a sha256 when the bytes are archived")
        out["sources"].append({"document": str(s["document"])[:300], "sha256": s.get("sha256"), "document_date": s.get("document_date"), "available_at": s.get("available_at"), "locator": str(s.get("locator") or "")[:300], "supports": _pair(s.get("supports"), "sources.supports")})
    return out


def content(rec: dict) -> dict:
    return {k: v for k, v in rec["body"].items() if k in _FIELDS}


def draft_digest(rec: dict) -> str:
    return w.digest(content(rec))


def source_digest(rec: dict) -> str:
    return w.digest(rec["body"]["sources"])


def is_item(rec: dict) -> bool:
    return rec["kind"] == "NOTE" and (rec["body"] or {}).get("schema") == ITEM


def _later(r: dict) -> bool:
    from v9.delta.contracts import later_version
    return r["kind"] == "NOTE" and later_version("content-review-item", (r["body"] or {}).get("schema"))


def _refuse_later(r: dict):
    from v9.delta.contracts import require_supported
    require_supported("content-review-item", r["body"]["schema"], f"text {r['id']} revision {r['revision']}")


def items(desk, project: str) -> list:
    """R03-39 W06: an item saved by a later build is refused by name, never left out of the list as if it were not a review item."""
    cur = [r for r in R.ResearchStore(desk.root).current("NOTE") if (r["body"] or {}).get("project") == project]
    for r in cur:
        if _later(r):
            _refuse_later(r)
    return sorted((r for r in cur if is_item(r)), key=lambda r: r["body"]["key"])


def get(desk, rid: str, revision=None) -> dict:
    r = R.ResearchStore(desk.root).get(rid, revision)
    if _later(r):
        _refuse_later(r)
    if not is_item(r):
        raise DeltaRefusal("CONTENT_ITEM", f"{rid} is not a content review item")
    return r


def save(desk, body: dict, *, project: str, parent: dict | None = None) -> dict:
    """A new item or a new revision of one. Unchanged content writes nothing."""
    from v9.delta import rproject as P
    P.get(desk, project); b = check_item({k: v for k, v in body.items() if k in _FIELDS or k != "project"})
    if parent is None:
        same = next((r for r in items(desk, project) if r["body"]["key"] == b["key"]), None)
        if same is not None:
            if draft_digest(same) == w.digest(b):
                return same
            raise DeltaRefusal("CONTENT_ITEM_EXISTS", f"{b['key']} already exists in this project: open it and edit its draft")
    elif draft_digest(parent) == w.digest(b):
        return parent
    return R.ResearchStore(desk.root).save("NOTE", dict(b, project=project), parent=parent, name=f'{b["key"]}: {b["title"]["en"]}'[:160])


def revise(desk, rid: str, revision: int, proposed: dict) -> dict:
    """Edit the proposed text of the latest revision. The earlier revision and any decision on it stay as they were."""
    cur = get(desk, rid)
    if cur["revision"] != int(revision):
        raise DeltaRefusal("CONTENT_STALE", "this draft was edited after you opened it; open the latest version")
    b = json.loads(json.dumps(content(cur)))
    for lg in LANGS:
        b["texts"][lg]["proposed"] = str(proposed.get(lg) if proposed.get(lg) is not None else b["texts"][lg]["proposed"]).replace("\r\n", "\n")
    return save(desk, b, project=cur["body"]["project"], parent=cur)


# ---------------------------------------------------------------- do the two language versions say the same numbers, dates and negations?
_MONTHS = {"en": "january february march april may june july august september october november december".split(), "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()}
_NEG = {"en": re.compile(r"\b(?:not|no|never|none|nothing|neither|nor|without|cannot)\b|n['’]t\b", re.I), "fr": re.compile(r"\b(?:ne|aucune?|jamais|rien|ni|sans)\b|\bn['’]", re.I)}


_EXHIBIT = {"en": re.compile(r"\b(?:Exhibits?|Ex\.)\s*(\d+(?:\.\d+)+)", re.I), "fr": re.compile(r"\b(?:pièces?)\s*(\d+(?:\.\d+)+)", re.I)}


def _facts(t: str, lg: str) -> dict:
    s = str(t or ""); iso = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", s); s = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", s)
    ex = [f"exhibit {x}" for x in _EXHIBIT[lg].findall(s)]; s = _EXHIBIT[lg].sub(" ", s)       # R0342-WH-LANG-01: "Exhibit 99.1" / "pièce 99.1" is an identifier, compared as one
    s = re.sub(r"\b[A-Za-z]+\d+(?:\.\d+)*\b|\b\d+-[A-Z]\b", " ", s)                                   # labels such as Q3, T3, 10-Q, 8-K
    months = [i for word in re.findall(r"[^\W\d_]+", s.lower()) for i, m in enumerate(_MONTHS[lg]) if word == m and (word != "may" or re.search(r"\d\s+may\b|\bmay\s+\d", s.lower()))]
    if lg == "fr":
        nums = [re.sub(r"[\s  ]", "", n).replace(",", ".") for n in re.findall(r"\d{1,3}(?:[   ]\d{3})+(?:,\d+)?|\d+(?:,\d+)?", s)]
    else:
        nums = [n.replace(",", "") for n in re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", s)]
    neg = sum(1 for x in re.split(r"(?<=[.;:!?])\s+", s) if _NEG[lg].search(x))
    return {"numbers": Counter(nums) + Counter(ex), "dates": Counter(iso) + Counter(f"month-{m + 1}" for m in months), "negative_sentences": neg}


def language_check(texts: dict) -> dict:
    """Mechanical only: numbers and dates must be the same in both versions; a different count of negative sentences is a warning. Meaning is for a reader."""
    a, b = _facts(texts["en"]["proposed"], "en"), _facts(texts["fr"]["proposed"], "fr"); out = {"differences": [], "warnings": []}
    for k in ("numbers", "dates"):
        only = {"en": sorted((a[k] - b[k]).elements()), "fr": sorted((b[k] - a[k]).elements())}
        if only["en"] or only["fr"]:
            out["differences"].append({"what": k, "only_in_en": only["en"], "only_in_fr": only["fr"]})
    if a["negative_sentences"] != b["negative_sentences"]:
        out["warnings"].append({"what": "negative_sentences", "en": a["negative_sentences"], "fr": b["negative_sentences"]})
    return out | {"state": "DIFFERENT" if out["differences"] else ("CHECK" if out["warnings"] else "SAME")}


# ---------------------------------------------------------------- decisions (append-only, own journal)
def source_states(desk, rec: dict) -> list:
    """Each pinned source re-read now: VERIFIED, another typed state, or NOT_ARCHIVED (no bytes pinned)."""
    from v9.delta import citectx as CX
    return [{"sha256": s["sha256"], "state": CX._open(desk, s["sha256"])[1] if s["sha256"] else "NOT_ARCHIVED"} for s in rec["body"]["sources"]]


def _unsupported(states: list) -> bool:
    """A source pinned by its digest that is not VERIFIED now (changed, missing, unreadable). An unpinned source (NOT_ARCHIVED) is shown as such."""
    return any(s["sha256"] and s["state"] != "VERIFIED" for s in states)


def _journal(desk) -> pathlib.Path:
    return pathlib.Path(desk.root) / "review" / "content_decisions.jsonl"


def decisions(desk, rid: str | None = None) -> list:
    p = _journal(desk); out = []; prev = "0" * 64
    from v9.delta import jsonl_tail as JT
    for r in JT.records(p):                                                    # R0338-TORN-01: a torn last line is not a decision; R0339-WB-JOURNAL: typed damage
        if r["prev"] != prev or r["digest"] != w.digest({k: v for k, v in r.items() if k != "digest"}):
            raise DeltaRefusal("CONTENT_DECISIONS_CHANGED", "the decision history does not match its own digests; nothing is read from it")
        from v9.delta.contracts import require_supported
        require_supported("content-decision-receipt", r.get("schema"), "the decision history")        # R03-39 W06: a later receipt is never counted as this build's decision
        prev = r["digest"]; out.append(r)
    return [r for r in out if rid is None or r["item"] == rid]


def payload(desk, rid: str, revision, decision: str, note: str) -> dict:
    """The exact decision, computed from current records. The same function runs at preview and at confirmation."""
    rec = get(desk, rid); note = R.clean_text(note, 1000)
    if not str(revision).isdecimal() or rec["revision"] != int(revision):
        raise DeltaRefusal("CONTENT_STALE", "this draft was edited after you opened it; open the latest version and decide again")
    if decision not in DECISIONS:
        raise DeltaRefusal("CONTENT_DECISION", "choose one of the four decisions; nothing is chosen for you")
    if decision in NEEDS_NOTE and not note:
        raise DeltaRefusal("CONTENT_NOTE", "say what must be corrected, or why the text is rejected")
    if decision == "ACCEPT" and language_check(rec["body"]["texts"])["state"] == "DIFFERENT":
        raise DeltaRefusal("CONTENT_LANGUAGES_DIFFER", "the English and French versions do not state the same numbers or dates; correct the draft before accepting it")
    states = source_states(desk, rec)
    if decision == "ACCEPT" and _unsupported(states):                                # R03-38 W08: a pinned source that no longer verifies cannot carry an acceptance
        raise DeltaRefusal("CONTENT_SOURCE_UNVERIFIED", "a pinned source of this text is changed, missing or unreadable here; it cannot be accepted until the source is restored or the draft re-cites it")
    return {"item": rid, "key": rec["body"]["key"], "revision": rec["revision"], "draft_digest": draft_digest(rec), "source_digest": source_digest(rec), "source_states": states, "decision": decision, "note": note,
            "scope": {"en": f'This text only: {rec["body"]["title"]["en"]}. {rec["body"]["scope"]["en"]}', "fr": f'Ce texte seulement : {rec["body"]["title"]["fr"]}. {rec["body"]["scope"]["fr"]}'}}


def record(desk, p: dict, authority) -> dict:
    """Write one confirmed decision. An identical decision on the same draft and sources writes nothing."""
    conf = OA.require(authority, OPERATION, p, desk.root); path = _journal(desk); path.parent.mkdir(parents=True, exist_ok=True)
    from v9.delta import prep as PRP
    fict = OA.is_fixture(desk.root) or (R.is_isolated(desk.root) and not PRP.status(desk.root, purpose="save"))      # a preparation workspace holds real-issuer drafts
    with open(path.parent / ".content_decisions.lock", "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        allr = decisions(desk); mine = [r for r in allr if r["item"] == p["item"]]
        if mine and all(mine[-1][k] == p[k] for k in p):
            return dict(mine[-1], repeated=True)
        rec = dict(p, schema=RECEIPT, at=now_ts(), actor={"who": "fictional user of a practice workspace" if fict else "person using this computer", "identity": "NOT_CHECKED", "basis": "local confirmation; no sign-in exists", "method": conf["method"], "fictional": fict},
                   confirmation=conf["payload_digest"], replaces=mine[-1]["digest"] if mine else None, prev=allr[-1]["digest"] if allr else "0" * 64)
        rec["digest"] = w.digest(rec)
        from v9.delta import jsonl_tail as JT
        JT.seal(path)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n"); f.flush()
    return rec


def state(desk, rec: dict) -> dict:
    """Where the latest draft stands. A decision counts only for the exact revision, text and sources it was made on."""
    hist = decisions(desk, rec["id"])
    if not hist:
        return {"state": PENDING, "history": []}
    d = hist[-1]
    if (d["revision"], d["draft_digest"]) != (rec["revision"], draft_digest(rec)):
        return {"state": REVIEW_AGAIN, "why": "DRAFT_CHANGED", "last": d, "history": hist}
    cur = source_states(desk, rec); now = {s["sha256"]: s["state"] for s in cur}
    if any(s["state"] == "VERIFIED" and now.get(s["sha256"]) != "VERIFIED" for s in d["source_states"]) or (d["decision"] == "ACCEPT" and _unsupported(cur)):
        return {"state": REVIEW_AGAIN, "why": "SOURCE_CHANGED", "last": d, "history": hist}       # R03-38: an acceptance recorded on a source that did not verify never counts
    return {"state": d["decision"], "last": d, "history": hist}


# ---------------------------------------------------------------- receipts and the review packet (history only)
def receipt(d: dict) -> dict:
    """What travels: no confirmation id and no authority. It shows what was decided on which text; it decides nothing elsewhere."""
    keep = {k: d[k] for k in ("schema", "item", "key", "revision", "draft_digest", "source_digest", "source_states", "decision", "note", "scope", "at", "replaces")}
    keep["actor"] = {k: d["actor"][k] for k in ("who", "identity", "basis", "fictional")}; keep["decision_digest"] = d["digest"]
    keep["authority"] = "NONE: history only"; keep["receipt_digest"] = w.digest(keep)
    return keep


def packet(desk, project: str) -> dict:
    rows = []
    for r in items(desk, project):
        s = state(desk, r); rows.append({"id": r["id"], "revision": r["revision"], "draft_digest": draft_digest(r), "item": content(r), "state": s["state"], "why": s.get("why"), "language_check": language_check(r["body"]["texts"]), "receipts": [receipt(d) for d in s["history"]]})
    from v9.delta import prep as PRP
    return {"schema": PACKET, "project": project, "exported_decides_nothing": True, "research_preparation": PRP.record(desk.root), "items": rows, "counts": dict(Counter(x["state"] for x in rows))}


def package_records(desk, project: str) -> list:
    """Receipts of this project's items as package records beside the items themselves."""
    out = []
    for r in items(desk, project):
        for n, d in enumerate(decisions(desk, r["id"]), 1):
            out.append({"kind": "NOTE", "id": f'{r["id"]}-R{n}', "revision": 1, "name": f'Decision receipt {r["body"]["key"]}', "body": receipt(d)})
    return out


def verify_package(recs: list, r: dict, files: dict | None = None) -> dict:
    """A recipient's own check of one carried item or receipt. The exporter's decision is shown as history, never as this recipient's decision.
    R03-43 xh: for an item, each attached source and each file the text names is matched by hash against the copies the recipient supplied
    (`files`, from package_sources.scan_dir): where the package or the copies were moved does not matter."""
    b = r["body"]; key = f'{r["id"]}@{r["revision"]}'
    if b["schema"] == ITEM:
        ok = w.digest(check_item(content(r))) == draft_digest(r); lc = language_check(b["texts"])
        sup = lambda sha: "NOT_ARCHIVED" if not sha else ("SUPPLIED" if sha in (files or {}) else "NOT_SUPPLIED")
        return {"record": key, "kind": "CONTENT_ITEM", "state": "REPRODUCED" if ok else "NOT_REPRODUCED", "key": b["key"], "title": b["title"], "draft_digest": draft_digest(r), "language_check": lc["state"], "recipient_decision": PENDING,
                "sources": [{"document": s["document"], "sha256": s.get("sha256"), "bytes": sup(s.get("sha256"))} for s in b.get("sources") or []],
                "references": [dict(x, bytes=sup(x["sha256"]) if x["state"] == "ATTACHED" else None) for x in resolve_references(b)]}
    sound = b.get("receipt_digest") == w.digest({k: v for k, v in b.items() if k != "receipt_digest"}) and b.get("decision") in DECISIONS
    it = next((x for x in recs if x["id"] == b.get("item") and (x["body"] or {}).get("schema") == ITEM), None)
    same = it is not None and (it["revision"], draft_digest(it), source_digest(it)) == (b.get("revision"), b.get("draft_digest"), b.get("source_digest"))
    return {"record": key, "kind": "CONTENT_RECEIPT", "state": "REPRODUCED" if sound else "NOT_REPRODUCED", "key": b.get("key"), "decision": b.get("decision"), "note": b.get("note"), "at": b.get("at"), "actor": b.get("actor"),
            "applies_to": ("THE_CARRIED_TEXT" if same else "AN_EARLIER_TEXT") if sound and it is not None else "NOT_IN_THIS_PACKAGE", "authority": "NONE"}


def load_file(desk, project: str, data: dict) -> list:
    """Load proposal drafts into an isolated workspace (practice or preparation). It never loads into the real desk."""
    R.require_isolated(desk.root, "loading content proposals")
    if data.get("schema") != "yuclaw.content-proposals/1" or not isinstance(data.get("items"), list):
        raise DeltaRefusal("CONTENT_ITEM", "not a content proposal file")
    checked = [check_item(x) for x in data["items"]]                              # every item is checked before any is written
    return [save(desk, x, project=project) for x in checked]


# ---------------------------------------------------------------- R03-43 xh: file references in a text, the cited material they name, and wording decided against
# A draft may name a file by a path relative to the folder it was written in (e.g. `../CLAIM_AUDIT_R0323.json`). That path means nothing in
# another folder, a workspace or a received package. The text is never rewritten: a reference is resolved here, at display time, to the
# item's own attached source with the same file name, and that source is identified by the hash of its bytes, never by where it lies.
# R03-43 xf3 (IR43-S3-04): '\\' is a folder separator like '/' (a path written on Windows is captured whole, folder by folder).
_EXT = r"\.(?:json|md|txt|csv|htm|html|pdf|xlsx|xml|zip)"
REF_STATES = ("ATTACHED", "ATTACHED_NOT_ARCHIVED", "AMBIGUOUS", "NOT_ATTACHED", "OTHER_FOLDER")
# R03-43 xf4 (IR43-S4-04): ALLOW-LIST. A candidate is a token (split at whitespace and at the wrappers below, none of which looks like a folder
# separator) that ends in a known file extension. After NFC and '\\' -> '/', it is a reference that can open only when every character is
# [A-Za-z0-9._-] or '/', with no empty folder (optional leading ./ and ../). Any other character (a look-alike slash such as U+2215, U+FF0F or
# U+29F5, a fullwidth letter, a drive colon, '~', '%', a doubled separator) makes it a named reference that is never opened. A token with a URL
# scheme (x://) is a URL, not a file reference (it opens through /source).
_WRAP = "\"'`<>()[]{}\u201c\u201d\u00ab\u00bb,;*|"
_TOK = re.compile(r"(?<![^\s" + re.escape(_WRAP) + r"])([^\s" + re.escape(_WRAP) + r"]*?" + _EXT + r")(?![\w/\\])", re.I)    # starts at a token: linear
# R03-43 xf5 (IR43-S5-02): the allow-list is per CHARACTER, not ASCII only: '.', '_', '-', or a letter/digit that compatibility normalisation
# (NFKC) leaves unchanged. Accented, German and CJK file names open again when cited by their exact name; look-alike slashes, fullwidth
# letters, superscripts and ligatures (changed by NFKC) and every symbol are still refused. A '.' or '..' folder is accepted only leading.
_EXT_END = re.compile(_EXT + r"$", re.I)
_URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")


def _norm_ref(x: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFC", x).replace("\\", "/")


def _ref_char(c: str) -> bool:
    import unicodedata
    return c in "._-" or (c.isalnum() and unicodedata.normalize("NFKC", c) == c)


def accepted(x: str) -> bool:
    """R03-43 xf5 (IR43-S5-02): True when the reference (after NFC and '\\' -> '/') may open a source: optional leading ./ and ../ folders,
    then non-empty folders that are not '.' or '..', every character allow-listed by _ref_char, a file name not starting with '.'."""
    n = _norm_ref(x)
    if not _EXT_END.search(n):
        return False
    parts = n.split("/")
    while len(parts) > 1 and parts[0] in (".", ".."):
        parts = parts[1:]
    return (all(p_ and p_ not in (".", "..") and all(_ref_char(c) for c in p_) for p_ in parts) and not parts[-1].startswith(".")
            and bool(_EXT_END.sub("", parts[-1])))


def _candidates(text: str) -> list:
    return [m.group(1) for m in _TOK.finditer(str(text or "")) if not _URL.match(m.group(1))]


def references(text: str) -> list:
    """File references in a text that may open (allow-listed characters only), in order of first appearance (URLs are not file references:
    they open through /source)."""
    out = []
    for x in _candidates(text):
        if accepted(x) and x not in out:
            out.append(x)
    return out[:MAX_LIST]


def unsure_references(text: str) -> list:
    """R03-43 xf3 (IR43-S3-04) / xf4 (IR43-S4-04): file names written with any character outside the allow-list (named, never opened)."""
    out = []
    for x in _candidates(text):
        if not accepted(x) and x not in out:
            out.append(x)
    return out[:MAX_LIST]


def _unsure_other(x: str, document) -> bool:
    """An attached source's file name is the last folder-free part of the unsure reference `x`, or ends it after a part holding a character
    outside the allow-list (e.g. 'FY2025\u2215CLAIM_AUDIT.json', 'FY2025%2FCLAIM_AUDIT.json' and CLAIM_AUDIT.json): named as OTHER_FOLDER, never opened."""
    seg = _norm_ref(x).lower().rsplit("/", 1)[-1]; b = _base(document)
    if not b:
        return False
    return seg == b or (seg.endswith(b) and any(not _ref_char(c) for c in seg[:len(seg) - len(b)]))          # R03-43 xf5: same character rule


def _base(name: str) -> str:
    return re.split(r"[/\\]", str(name or "").split("?", 1)[0].rstrip("/"))[-1].lower()


def _parts(name: str) -> list:
    out = [p for p in re.split(r"[/\\]", str(name or "").split("?", 1)[0].strip().rstrip("/").lower()) if p]
    while out and out[0] == ".":
        out = out[1:]
    return out


def _same_path(ref: str, document: str) -> bool:
    """R03-43 xf2 (IR43-S2-04): the path written in the draft, without its leading ./ and ../ (they only say where the draft's folder was),
    must be the end of the attached document's recorded path, folder by folder (letter case ignored, as before). A '.' or '..' anywhere
    else is never resolved, so FY2025/CLAIM_AUDIT.json never opens FY2026/CLAIM_AUDIT.json."""
    r_ = _parts(ref)
    while r_ and r_[0] == "..":
        r_ = r_[1:]
        while r_ and r_[0] == ".":
            r_ = r_[1:]
    d_ = _parts(document)
    if not r_ or any(p in (".", "..") for p in r_ + d_):
        return False
    return len(r_) <= len(d_) and d_[len(d_) - len(r_):] == r_


def resolve_references(body: dict) -> list:
    """[{ref, name, state, sha256, document}] for every file named in either language of the proposed text. A reference is ATTACHED only
    when exactly one archived version (one hash) of a source with that path is attached to this item; two different hashes are
    AMBIGUOUS (nothing is chosen); a source without a hash is ATTACHED_NOT_ARCHIVED; a source with the same file name in another folder is
    OTHER_FOLDER (named, never opened: R03-43 xf2); otherwise NOT_ATTACHED. A path written with '\\' is matched folder by folder like '/';
    a backslash path whose folders cannot be read with certainty (R03-43 xf3) is OTHER_FOLDER or NOT_ATTACHED, never opened. Reads only the item."""
    refs = []
    for lg in LANGS:
        for x in references(body["texts"][lg]["proposed"]):
            if x not in refs:
                refs.append(x)
    unsure = []
    for lg in LANGS:
        for x in unsure_references(body["texts"][lg]["proposed"]):
            if x not in refs and x not in unsure:
                unsure.append(x)
    out = []
    for x in unsure:                                                              # R03-43 xf3 (IR43-S3-04): named, never opened
        other = [s for s in body.get("sources") or [] if _unsure_other(x, s.get("document"))]                # R03-43 xf4: allow-list
        out.append({"ref": x, "name": _base(_norm_ref(x)), "state": "OTHER_FOLDER" if other else "NOT_ATTACHED", "sha256": None, "document": other[0]["document"] if other else None})
    for x in refs:                                                                # R03-43 xf5 (IR43-S5-02): compared in NFC on both sides
        xn = _norm_ref(x)
        hits = [s for s in body.get("sources") or [] if _same_path(xn, _norm_ref(str(s.get("document") or "")))]
        if not hits:
            other = [s for s in body.get("sources") or [] if _base(_norm_ref(str(s.get("document") or ""))) == _base(xn)]
            if other:
                out.append({"ref": x, "name": _base(x), "state": "OTHER_FOLDER", "sha256": None, "document": other[0]["document"]}); continue
        shas = sorted({s["sha256"] for s in hits if s.get("sha256")})
        st_ = "AMBIGUOUS" if len(shas) > 1 else "ATTACHED" if shas else "ATTACHED_NOT_ARCHIVED" if hits else "NOT_ATTACHED"
        out.append({"ref": x, "name": _base(x), "state": st_, "sha256": shas[0] if len(shas) == 1 else None, "document": hits[0]["document"] if hits else None})
    return out


def cited_bytes(desk, rec: dict, sha: str) -> tuple:
    """(raw or None, typed state) of one source attached to this item, re-read and re-hashed now. A hash the item does not cite is refused:
    this never opens an arbitrary file of the workspace."""
    if not _SHA.match(str(sha or "")) or sha not in {s.get("sha256") for s in rec["body"]["sources"]}:
        raise DeltaRefusal("CONTENT_SOURCE_NOT_CITED", "this text does not cite a source with that hash; open the text and follow one of its own references")
    from v9.delta import citectx as CX
    return CX._open(desk, sha)


def _sentences(t: str) -> list:
    s = re.sub(r"\*\*|__|`", "", str(t or ""))
    return [re.sub(r"\s+", " ", x).strip() for x in re.split(r"(?<=[.!?;])\s+|\n+", s) if len(re.sub(r"\s+", " ", x).strip()) >= 25]


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\*\*|__|`", "", str(t or ""))).strip()


def decided_against(desk, project: str) -> list:
    """Wording that a recorded decision in this project set aside, per language: the proposed sentences of a text that was rejected or
    returned for correction (those not also in its text in use), and the sentences of the text in use that an accepted text replaced.
    Only decisions that still count (on the exact current revision and sources, see state()) are used. Reads only."""
    out = []
    for r in items(desk, project):
        s = state(desk, r)
        if s["state"] not in ("REJECT", "REQUEST_CORRECTION", "ACCEPT"):
            continue
        for lg in LANGS:
            cur, prop = r["body"]["texts"][lg]["current"] or "", r["body"]["texts"][lg]["proposed"]
            a, b = (prop, cur) if s["state"] != "ACCEPT" else (cur, prop)
            for x in _sentences(a):
                if _norm(x) not in _norm(b):
                    out.append({"item": r["id"], "key": r["body"]["key"], "revision": r["revision"], "decision": s["state"], "at": s["last"]["at"], "lang": lg, "sentence": x,
                                "basis": "REPLACED_BY_ACCEPTED_TEXT" if s["state"] == "ACCEPT" else "PROPOSED_TEXT_NOT_ACCEPTED"})
    return out


def repeats_decided_wording(desk, rec: dict) -> list:
    """The sentences set aside by a decision on ANOTHER text of the same project that this text's proposed version still contains
    (same language). A warning for the reader: it changes no state and blocks nothing."""
    texts = {lg: _norm(rec["body"]["texts"][lg]["proposed"]) for lg in LANGS}
    return [x for x in decided_against(desk, rec["body"]["project"]) if x["item"] != rec["id"] and _norm(x["sentence"]) in texts[x["lang"]]]
