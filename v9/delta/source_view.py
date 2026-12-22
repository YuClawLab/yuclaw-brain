"""Source inspection (V10 R03-10 T5): open an archived permitted source at the stored passage.

The archived bytes are never changed. A document is shown as the existing canonical text view (passages.text_view: tags,
scripts and styles removed, entities decoded) — nothing in it is executed, fetched or followed. A stored quotation is located
by EXACT match only; when it is not found, or no quotation is stored, the page says the location is unavailable instead of
guessing a page, row or quotation. The document's stated unit convention (e.g. "in millions of Canadian dollars") is shown
with its own location, separately from the passage. Identity: URL, archived sha256, retrieval time and — when the fetch log
records it — availability time; the observation period belongs to the fact that cites the passage, not to the document.
Exports carry references and short quotations only (no redistribution of full documents).

R03-12: a citation opens the version it refers to. A pin (a sha256 in the link, or a ledger fact whose Source records one) selects
those bytes or reports that they are missing or differ; it never falls back to another copy. A reference with no pin is UNPINNED:
one archived copy is shown and labelled as not bound by the citing record, several copies are listed and none is chosen. A
quotation that occurs several times needs a selected occurrence. A fuzzy suggestion stays a suggestion."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re

from v9.delta import desk as K, passages as P, srcindex as SI, watch_adapter as WA
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.source-reference/1"
WINDOW = 600
QUOTE_LINK_MAX = 1500                                                   # longer quotations are not put in a link; see href()
MAX_OCCURRENCES_LISTED = 12
LOCAL_RETURN = re.compile(r"^/(thesis|question|review|company|canada|desk|workbook)[/\w.-]*(\?[^#\s]*)?$")
UNIT_RE = re.compile(r"\((?:in |expressed in |all amounts in )?(?:millions|thousands|billions) of [A-Z][A-Za-z.\s]{1,30}?dollars[^)]{0,60}\)|"
                     r"(?:in |expressed in )(?:millions|thousands|billions) of (?:Canadian|U\.S\.|US|United States) dollars", re.I)
X = {"en": {"title": "Source", "orig": "Original text, as archived (English)", "id": "Document", "sha": "Archived sha256", "ret": "Retrieved", "avail": "Availability time noted in the fetch log (not a publication record)",
            "notrec": "not recorded in the fetch log", "filer": "SEC filer id", "passage": "Stored passage", "found": "Exact match", "occ": "occurrences in the document",
            "unavail": "Location unavailable: the stored quotation is not found verbatim in the archived text. Nothing is guessed — see the quotation as stored.",
            "noquote": "No quotation is stored for this reference: the document is shown, but no passage location is claimed.", "unit": "Document unit convention",
            "nounit": "no general unit statement found; read the unit at the row", "near": "Words just before the passage", "dl": "Download this reference (JSON, no full document)",
            "missing": "This document is not in the local archive (source pending). Nothing is fetched from here.", "rights": "Reference only: the archived document is not redistributed.",
            "conf": "Competing readings of the same question", "cand": "Candidate", "value": "Value", "status": "Status", "why": "Why", "open": "inspect source",
            "nourl": "no archived source location stored (quotation only)", "avcite": "Available (per the citing record)",
            "SELECTED": "selected", "EXCLUDED": "excluded", "TIED": "tied (no choice made)", "ABSTAINED": "abstained", "resolve": "What would resolve it"},
     "fr": {"title": "Source", "orig": "Texte original, tel qu'archivé (anglais)", "id": "Document", "sha": "sha256 archivé", "ret": "Récupéré", "avail": "Date de disponibilité notée dans le journal de récupération (ce n’est pas un enregistrement de publication)",
            "notrec": "non enregistré dans le journal de récupération", "filer": "Identifiant SEC du déclarant", "passage": "Passage enregistré", "found": "Correspondance exacte", "occ": "occurrences dans le document",
            "unavail": "Emplacement indisponible : la citation enregistrée ne figure pas mot pour mot dans le texte archivé. Rien n'est deviné — voir la citation telle qu'enregistrée.",
            "noquote": "Aucune citation n'est enregistrée pour cette référence : le document est affiché, sans prétendre à un emplacement.", "unit": "Convention d'unité du document",
            "nounit": "aucune mention générale d'unité trouvée ; lire l'unité à la ligne", "near": "Mots juste avant le passage", "dl": "Télécharger cette référence (JSON, sans le document)",
            "missing": "Ce document n'est pas dans l'archive locale (source en attente). Rien n'est récupéré d'ici.", "rights": "Référence seulement : le document archivé n'est pas redistribué.",
            "conf": "Lectures concurrentes de la même question", "cand": "Candidat", "value": "Valeur", "status": "Statut", "why": "Pourquoi", "open": "inspecter la source",
            "nourl": "aucun emplacement de source archivé (citation seulement)", "avcite": "Disponible (selon l'enregistrement qui le cite)",
            "SELECTED": "retenu", "EXCLUDED": "exclu", "TIED": "à égalité (aucun choix)", "ABSTAINED": "abstention", "resolve": "Ce qui permettrait de trancher"}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def roots(desk) -> list:
    cfg = WA.config(desk.root)["evidence_roots"]
    default = str((desk.root.parent / "v10" / "sources").resolve())
    return list(dict.fromkeys(cfg + [default]))


def snapshots(desk, url: str, problems: list | None = None) -> list:
    """Every verified version of `url` the fetch logs know, plus the versions the derived source index knows (one per content hash)."""
    out = {}
    for s_ in WA.all_snapshots(url, roots(desk), problems=problems):            # R03-22 A01.02: the same bytes delivered again are ONE version that keeps
        o = out.get(s_["sha256"])                                                # its EARLIEST retrieval; an availability date recorded by any delivery is
        if o is None:                                                            # kept (earliest), never dropped by a later delivery that recorded none;
            out[s_["sha256"]] = dict(s_, deliveries=1); continue               # the result no longer depends on folder-name order
        early, late = (o, s_) if (o.get("retrieved_at") or "9999") <= (s_.get("retrieved_at") or "9999") else (s_, o)
        avail = sorted(x for x in (o.get("available_at"), s_.get("available_at")) if x)
        out[s_["sha256"]] = dict(early, available_at=avail[0] if avail else None, deliveries=o["deliveries"] + 1, later_delivery={"retrieved_at": late.get("retrieved_at"), "log": late.get("log")})
    for s_ in SI.snapshots(desk.root, url):
        out.setdefault(s_["sha256"], s_)
    return [out[k] for k in sorted(out)]


def _read(desk, snap) -> tuple:
    """(bytes, problem). Indexed copies are re-hashed here: a copy whose bytes changed is not served."""
    if snap.get("path"):
        try:
            return pathlib.Path(snap["path"]).read_bytes(), None
        except OSError:                                                     # R03-19 W04: unreadable bytes are a typed problem, never a crash
            return None, "BYTES_UNREADABLE"
    o = SI.open_verified(desk.root, snap["sha256"])
    if not o or not o.get("raw"):
        return None, "BYTES_DIFFER" if o and o.get("bytes_differ") else "BYTES_ABSENT"
    return o["raw"], None


def fact_binding(desk, fact_id: str) -> dict | None:
    """What the ledger itself binds a fact to: Source hash, exact quotation, text-view hash and byte range. Read-only."""
    led = SI.ledger_records(SI.ledger_file_for(desk.root)); f = led["facts"].get(fact_id)
    if not f:
        return None
    vs = led["sources"].get(f.get("source_id")) or {}; s_ = vs.get(int(f.get("source_version") or 1)) or (vs[max(vs)] if vs else {})
    loc = f.get("locator") or {}; m = re.search(r"sha256=([0-9a-f]{64})", loc.get("table_cell") or "")
    return {"fact_id": fact_id, "source_id": f.get("source_id"), "sha256": s_.get("sha256"), "url": s_.get("url"), "quote": loc.get("quote"), "byte_start": loc.get("byte_start"), "byte_end": loc.get("byte_end"), "text_view_sha256": m.group(1) if m else None,
            "locator_kind": (loc.get("table_cell") or "").split(" ")[0] or None, "published_at": s_.get("published_at"), "published_at_status": s_.get("published_at_status")}


def source_hash(desk, source_id: str | None) -> str | None:
    """The content hash the ledger records for one source id, or None. Used to keep the pin on links that start from a source id."""
    led = SI.ledger_records(SI.ledger_file_for(desk.root)); f = led["facts"].get(source_id or "")
    if f is not None:
        vs = led["sources"].get(f.get("source_id")) or {}
        s_ = vs.get(int(f.get("source_version") or 1)) or (vs[max(vs)] if vs else {})
        return s_.get("sha256")
    vs = led["sources"].get(source_id or "") or {}
    return vs[max(vs)].get("sha256") if vs else None


def _publication(desk, sha: str) -> dict | None:
    d = (SI.load(desk.root) or {}).get("documents", {}).get(sha)
    pubs = (d or {}).get("publication") or []
    p_ = next((x for x in pubs if x.get("published_at_status") == "OBSERVED"), pubs[0] if pubs else None)
    return {k: p_.get(k) for k in ("published_at", "published_at_status", "title", "form", "accession", "issuer", "rights")} if p_ else None


def _occurrences(t: str, quote: str) -> list:
    out, i = [], t.find(quote)
    while i >= 0:
        out.append(i); i = t.find(quote, i + max(1, len(quote)))
    return out


def _locate(view: dict, quote: str | None, occ: int | None, binding: dict | None, quote_sha: str | None, quote_len: int | None) -> dict:
    t = view["text"]
    if not quote:
        return {"status": "NO_QUOTE_STORED"}
    if quote_sha and (hashlib.sha256(quote.encode("utf-8")).hexdigest() != quote_sha or (quote_len is not None and quote_len != len(quote))):
        return {"status": "QUOTE_INCOMPLETE", "quote_sha256": quote_sha, "quote_chars": quote_len}
    if binding and binding.get("text_view_sha256"):
        if binding["text_view_sha256"] != view["sha256"]:
            return {"status": "DERIVATIVE_CHANGED", "recorded_text_view_sha256": binding["text_view_sha256"], "current_text_view_sha256": view["sha256"]}
        if binding.get("byte_start") is not None and view["bytes"][binding["byte_start"]:binding["byte_end"]] != quote.encode("utf-8"):
            return {"status": "LOCATOR_MISMATCH", "byte_start": binding["byte_start"], "byte_end": binding["byte_end"]}
        if binding.get("byte_start") is not None:
            i = len(view["bytes"][:binding["byte_start"]].decode("utf-8")); pos = _occurrences(t, quote)
            return {"status": "EXACT" if len(pos) == 1 else "EXACT_SELECTED", "basis": "STORED_LOCATOR", "char_start": i, "char_end": i + len(quote), "occurrences": len(pos), "occurrence": pos.index(i) + 1 if i in pos else None, "occurrence_id": f'{view["sha256"][:16]}:{binding["byte_start"]}', "locator": {"quote": quote, "byte_start": binding["byte_start"], "byte_end": binding["byte_end"], "table_cell": f'text view {P.METHOD} sha256={view["sha256"]}'}}
    pos = _occurrences(t, quote)
    if not pos:
        return {"status": "LOCATION_UNAVAILABLE"}
    if len(pos) > 1 and occ is None:
        return {"status": "AMBIGUOUS_OCCURRENCES", "occurrences": len(pos), "candidates": [{"occurrence": n + 1, "char_start": i, "before": t[max(0, i - 120):i], "after": t[i + len(quote):i + len(quote) + 120]} for n, i in enumerate(pos[:MAX_OCCURRENCES_LISTED])], "listed": min(len(pos), MAX_OCCURRENCES_LISTED)}
    n = occ or 1
    if n < 1 or n > len(pos):
        return {"status": "OCCURRENCE_OUT_OF_RANGE", "requested": n, "occurrences": len(pos)}
    i = pos[n - 1]; bs = len(t[:i].encode("utf-8"))
    return {"status": "EXACT" if len(pos) == 1 else "EXACT_SELECTED", "basis": "TEXT_MATCH", "char_start": i, "char_end": i + len(quote), "occurrences": len(pos), "occurrence": n, "occurrence_id": f'{view["sha256"][:16]}:{bs}', "locator": P.locate(view, quote, occurrence=n)}


def reference(desk, url: str, quote: str | None = None, sha: str | None = None, *, occ: int | None = None, fact_id: str | None = None, quote_sha: str | None = None, quote_len: int | None = None) -> dict:
    """Open one archived source by its pin, or say exactly why not. Writes nothing."""
    binding = fact_binding(desk, fact_id) if fact_id else None
    quote_note = None
    if binding:
        url = url or binding["url"]; sha = sha or binding["sha256"]
        if quote and binding.get("quote") and quote != binding["quote"]:                # a citing record may hold a shortened copy; the ledger's locator is for its own text
            quote_note = "SHORTENED_COPY_OF_THE_RECORD" if quote in binding["quote"] else "DIFFERS_FROM_THE_RECORD"
        quote = binding["quote"] if quote_note == "SHORTENED_COPY_OF_THE_RECORD" or not quote else quote
    if not url or not url.startswith(("https://", "http://", "fixture://")):
        raise DeltaRefusal("SOURCE", "a source URL is required")
    if sha is not None and not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise DeltaRefusal("SOURCE", "a source hash must be 64 lowercase hexadecimal characters")
    base = {"schema": SCHEMA, "url": url, "quote": quote, "quote_sha256": hashlib.sha256(quote.encode("utf-8")).hexdigest() if quote else None, "redistribution": "REFERENCE_ONLY", "fact_id": fact_id if binding else None}
    if fact_id and not binding:
        base["fact_not_found"] = fact_id
    if quote_note:
        base["quote_note"] = quote_note
    problems: list = []; snaps = snapshots(desk, url, problems)
    if sha:
        snap = next((s_ for s_ in snaps if s_["sha256"] == sha), None)
        raw, why = _read(desk, snap) if snap else (None, "BYTES_ABSENT")
        if raw is None and binding:                                            # the ledger names these bytes; the URL may differ between its record and the citing record
            o = SI.open_verified(desk.root, sha)
            raw, why = (o["raw"], None) if o and o.get("raw") else (None, "BYTES_DIFFER" if o and o.get("bytes_differ") else "BYTES_ABSENT")
            snap = {"sha256": sha, "retrieved_at": None, "available_at": None} if raw is not None else snap
        others = sorted(s_["sha256"] for s_ in snaps if s_["sha256"] != sha)
        if raw is None:
            differs = why == "BYTES_DIFFER" or any(p_["sha256"] == sha for p_ in problems)
            return base | {"status": "PIN_BYTES_MISMATCH" if differs else "SOURCE_MISSING_FOR_PIN", "sha256": sha, "pin": {"state": "PIN_BYTES_MISMATCH" if differs else "SOURCE_MISSING_FOR_PIN", "sha256": sha, "basis": "LEDGER_FACT" if binding else "CITING_LINK"}, "other_versions": others, "snapshots": len(snaps)}
        pin = {"state": "PINNED", "sha256": sha, "basis": "LEDGER_FACT" if binding else "CITING_LINK"}
    elif not snaps:
        return base | ({"status": "PIN_BYTES_MISMATCH", "pin": {"state": "PIN_BYTES_MISMATCH", "sha256": problems[0]["sha256"], "basis": "FETCH_LOG"}, "snapshots": 0} if problems else {"status": "SOURCE_PENDING", "pin": {"state": "SOURCE_PENDING"}, "snapshots": 0})
    elif len(snaps) > 1:
        cand = []
        for s_ in snaps:
            r_, _why = _read(desk, s_); t_ = text_view_for(r_, desk)["text"] if r_ is not None else ""
            cand.append({"sha256": s_["sha256"], "retrieved_at": s_.get("retrieved_at"), "available_at": s_.get("available_at"), "quote_occurrences": len(_occurrences(t_, quote)) if quote and r_ is not None else None, "readable": r_ is not None})
        return base | {"status": "UNPINNED", "pin": {"state": "UNPINNED_AMBIGUOUS", "basis": None, "missing": "the citing record stores no document hash"}, "snapshots": len(snaps), "candidates": cand, "location": {"status": "NOT_ATTEMPTED_UNPINNED"}}
    else:
        snap = snaps[0]; raw, why = _read(desk, snap)
        if raw is None:
            return base | {"status": "PIN_BYTES_MISMATCH" if why == "BYTES_DIFFER" else "SOURCE_PENDING", "pin": {"state": "PIN_BYTES_MISMATCH" if why == "BYTES_DIFFER" else "SOURCE_PENDING", "sha256": snap["sha256"]}, "snapshots": 1}
        pin = {"state": "UNPINNED_ONE_COPY", "sha256": snap["sha256"], "basis": None, "missing": "the citing record stores no document hash; this is the only archived copy"}
        others = []
    view = text_view_for(raw, desk); t = view["text"]
    out = base | {"status": "ARCHIVED", "pin": pin, "sha256": snap["sha256"], "retrieved_at": snap.get("retrieved_at"), "available_at": snap.get("available_at"), "publication": _publication(desk, snap["sha256"]), "other_versions": others, "text_view_sha256": view["sha256"], "text_view_method": view["method"], "chars": len(t),
                  "filer_id": (re.search(r"/edgar/data/(\d+)/", url) or [None, None])[1]}
    um = UNIT_RE.search(t)
    out["unit_convention"] = {"text": um.group(0), "char_start": um.start(), "scope": "FIRST_PHRASE_IN_DOCUMENT_NOT_VERIFIED_FOR_THIS_PASSAGE"} if um else None
    if view.get("method", "").startswith("pdftotext"):
        from v9.delta import pdfsource as PS
        out["derivative"] = view.get("derivative")
        out["location"] = PS.locate(view, quote, occ) if quote else {"status": "NO_QUOTE_STORED"}
    else:
        out["location"] = _locate(view, quote, occ, binding, quote_sha, quote_len)
    from v9.delta import pubevidence as PE                                                 # R03-40 lead: the download lists every recorded date observation too
    ev = PE.evidence(desk, snap["sha256"])                                                 # (additive key; "publication" keeps its earlier meaning: the first OBSERVED one)
    out["publication_evidence"] = {"note": "every recorded observation of these exact bytes, in recorded order; 'used_by_rule' marks those the historical-cutoff rule reads; retrievals are never publication times",
                                   "observations": [{k: o_.get(k) for k in ("n", "text", "status", "used_by_rule", "source_id", "version", "later_version", "available_as_of", "ledger")} for o_ in ev["observations"]],
                                   "rule_times": ev["rule_times"], "conflict": ev["conflict"], "superseded_by": ev["superseded_by"],
                                   "retrievals": [{"retrieved_at": r_["retrieved_at"], "by": r_["by"]["kind"], "reconstructed": r_["reconstructed"]} for r_ in ev["retrievals"]],
                                   "retrieval_before_publication": ev["retrieval_before_publication"]}
    out["_text"] = t
    out["_available_at_from"] = ("FETCH_LOG" if snap.get("log") else "SOURCE_INDEX_FIRST_OBSERVED") if snap.get("available_at") else None   # R03-40 wd (not exported)
    return out


def text_view_for(raw: bytes, desk=None) -> dict:
    """The canonical text view for HTML and text, or the recorded PDF derivative for a PDF. A PDF is never read as if its bytes were text."""
    if raw.startswith(b"%PDF"):
        from v9.delta import pdfsource as PS
        return PS.view(raw, SI.index_path(desk.root).parent / "derivatives" if desk is not None else None)
    return P.text_view(raw)


def export(ref: dict) -> bytes:
    keep = {k: v for k, v in ref.items() if not k.startswith("_")}
    if ref.get("location", {}).get("status") in ("EXACT", "EXACT_SELECTED"):
        a, b = ref["location"]["char_start"], ref["location"]["char_end"]
        keep["context"] = ref["_text"][max(0, a - 200): b + 200]
    keep["export_note"] = "a reference with a short quotation; the archived document itself is not included"
    return (json.dumps(keep, indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def href(lang, url, quote=None, available_at=None, *, sha=None, occ=None, fact_id=None, ret=None) -> str:
    """A link that keeps the whole identity. The full quotation travels up to QUOTE_LINK_MAX characters; beyond that only its first
    400 characters and the hash and length of the whole are sent, and the page reports QUOTE_INCOMPLETE instead of a false match."""
    p: dict = {"url": url}
    if quote:
        if len(quote) <= QUOTE_LINK_MAX:
            p["q"] = quote
        else:
            p |= {"q": quote[:400], "qh": hashlib.sha256(quote.encode("utf-8")).hexdigest(), "qn": str(len(quote))}
    return K.href("/source", lang, p | ({"av": available_at[:25]} if available_at else {}) | ({"sha": sha} if sha else {}) | ({"occ": str(occ)} if occ else {}) | ({"fid": fact_id} if fact_id else {}) | ({"ret": ret} if ret else {}))


LOCATABLE = ("https://", "http://", "fixture://")


def has_location(url) -> bool:
    """R03-50 wf (C): /source opens a document only by its address (or a ledger fact that names one). A record holding a quotation and a
    document digest but no address cannot be opened there; a link built from it would be refused (HTTP 400)."""
    return isinstance(url, str) and url.startswith(LOCATABLE)


QUOTE_ONLY = {"en": "Stored quotation, no link: this record keeps the quotation{sha}, but no address for the source document, so there is no document to open from here.",
              "fr": "Citation enregistrée, sans lien\u00a0: cet enregistrement conserve la citation{sha}, mais aucune adresse pour le document source\u00a0; aucun document ne peut donc être ouvert d’ici."}
QUOTE_ONLY_SHA = {"en": " and the fingerprint (sha256) of its document ({d}…)", "fr": " et l’empreinte (sha256) de son document ({d}…)"}


def quote_only_html(lang, sha=None) -> str:
    """R03-50 wf (C): the label shown in place of a link for a quotation stored without a source address. Never an empty or broken link."""
    L = "fr" if lang == "fr" else "en"
    d = (QUOTE_ONLY_SHA[L].format(d=sha[:12]) if isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha) else "")
    return f'<span class="tag long" data-quote-only="1">{K.esc(QUOTE_ONLY[L].format(sha=d))}</span>'


def open_html(lang, text, url, quote=None, available_at=None, *, sha=None, occ=None, fact_id=None, ret=None, attrs="") -> str:
    """R03-50 wf (C): a link to /source when the record can be opened there (an address, or a ledger fact id that names one); otherwise the
    quote-only label. `attrs` is trusted markup written by the caller (data-* attributes), never record text."""
    if has_location(url) or fact_id:
        return f'<a href="{K.esc(href(lang, url if has_location(url) else "", quote, available_at, sha=sha, occ=occ, fact_id=fact_id, ret=ret))}"{attrs}>{K.esc(text)}</a>'
    return quote_only_html(lang, sha)


def link_for(lang, c: dict, *, ret=None) -> str:
    """href() for a stored citation dict; whatever identity the record holds is carried."""
    return href(lang, c.get("url"), c.get("quote"), c.get("available_at"), sha=c.get("sha256"), occ=c.get("occurrence"), fact_id=c.get("fact_id"), ret=ret)


def params(q) -> dict:
    """The typed lookup contract of /source and /source.json. Query values never become paths."""
    g = lambda k: (q.get(k, [""])[0] or None)
    occ = g("occ"); qn = g("qn")
    return {"url": q.get("url", [""])[0], "quote": g("q"), "sha": g("sha"), "occ": int(occ) if occ and occ.isdecimal() else (-1 if occ else None), "fact_id": g("fid"), "quote_sha": g("qh"), "quote_len": int(qn) if qn and qn.isdecimal() else None}


def from_query(desk, q) -> dict:
    p_ = params(q)
    return reference(desk, p_["url"], p_["quote"], p_["sha"], occ=p_["occ"], fact_id=p_["fact_id"], quote_sha=p_["quote_sha"], quote_len=p_["quote_len"])


XS = {"en": {"doc": "Original document", "date": "Date", "pub": "Published (every time recorded by the filing or ledger)", "cited": "Date stated by the citing record", "nopub": "publication date not recorded", "why": "Why this passage is or is not located", "next": "What to do next", "tech": "Technical details", "back": "Back to where you were", "ver": "Version",
             "PINNED": "This is the exact version the citation refers to.", "UNPINNED_ONE_COPY": "The citation does not say which version it used. This is the only archived copy, so it is shown, but nothing confirms it is the version cited.", "UNPINNED_AMBIGUOUS": "The citation does not say which version it used, and {n} different versions are archived. None is chosen for you.",
             "SOURCE_MISSING_FOR_PIN": "Source file missing: the exact version this citation refers to is not in the archive. Other versions of this address are not shown in its place.", "PIN_BYTES_MISMATCH": "A stored file claims to be this version, but its contents do not match. It is not shown.",
             "SOURCE_MISSING_NEXT": "Add the original file through a permitted route, then reopen this link.", "UNPIN_NEXT": "Open a version below to read it. Choosing one does not change the citation.", "CAND": "Archived versions", "QCOUNT": "times the quotation appears", "OPEN": "open this version", "RET": "Retrieved",
             "EXACT": "Located: this exact text appears once in the document.", "EXACT_SELECTED": "Located: occurrence {k} of {n} of this exact text.", "AMBIGUOUS_OCCURRENCES": "This text appears {n} times. It cannot be told from the words alone which one is meant.", "AMBIG_NEXT": "Choose the occurrence the surrounding words identify. Choosing does not change the citation.", "OCCURRENCE_OUT_OF_RANGE": "That occurrence does not exist: the text appears {n} times.",
             "QUOTE_INCOMPLETE": "The link does not carry the whole quotation, so it cannot be checked here. Open it from the record that stores the full text.", "DERIVATIVE_CHANGED": "The way this document is read into text has changed since the location was recorded, so the recorded position is not used.", "LOCATOR_MISMATCH": "The recorded position does not hold this quotation. Nothing is guessed.", "NOT_ATTEMPTED_UNPINNED": "No location is claimed until a version is chosen.", "OCC": "occurrence",
             "unitnote": "A unit phrase appears in this document (position {c}). It may not apply to this passage: read the heading of the table or sentence it belongs to.", "binding": "Citation record", "fact": "Ledger fact", "ptxt": "Text view sha256", "NORMALIZED_MATCH": "Located only after ignoring line breaks and spacing. It is not an exact match of the original layout.", "OCR_DERIVED_MATCH": "Located in text produced by machine reading of an image (OCR), not in the document's own text.", "page": "Page in the file", "footer": "Number printed at the foot of that page", "PAGE_HAS_NO_TEXT_LAYER": "This page holds no text that can be read. Nothing is guessed.", "TOOL_UNAVAILABLE": "The tool that reads PDF files is not installed here. The original file is intact.", "intable": "Located in this table", "row": "Row", "col": "Column heading", "per": "Period", "unit_scope": "Unit, and where it is stated", "cell": "Figure", "foot": "Footnote marker", "tagged": "Machine-readable tag in the same filing", "AGREE": "agrees (same filing: not a second source)", "DISCREPANCY": "differs", "UNAVAILABLE": "not available", "SCOPE": {"TABLE": "stated on this table", "ROW": "stated on this row", "DOCUMENT": "stated once for the document", "None": "not stated for this table"}, "ABST": "the table does not state its unit", "CONFL": "the table states conflicting units", "used": "Drafts that use this document", "nouse": "No saved question cites this document.", "open_ev": "evidence"},
      "fr": {"doc": "Document original", "date": "Date", "pub": "Publication (toutes les dates selon le dépôt ou le registre)", "cited": "Date indiquée par l'enregistrement citant", "nopub": "date de publication non enregistrée", "why": "Pourquoi ce passage est ou n'est pas localisé", "next": "Que faire ensuite", "tech": "Détails techniques", "back": "Revenir à la page précédente", "ver": "Version",
             "PINNED": "Il s'agit de la version exacte à laquelle renvoie la citation.", "UNPINNED_ONE_COPY": "La citation ne précise pas quelle version a été utilisée. C'est la seule copie archivée, elle est donc affichée, mais rien ne confirme qu'il s'agit de la version citée.", "UNPINNED_AMBIGUOUS": "La citation ne précise pas quelle version a été utilisée, et {n} versions différentes sont archivées. Aucune n'est choisie à votre place.",
             "SOURCE_MISSING_FOR_PIN": "Fichier source manquant : la version exacte visée par cette citation n'est pas dans l'archive. Les autres versions de cette adresse ne sont pas affichées à sa place.", "PIN_BYTES_MISMATCH": "Un fichier stocké prétend être cette version, mais son contenu ne correspond pas. Il n'est pas affiché.",
             "SOURCE_MISSING_NEXT": "Ajoutez le fichier original par une voie autorisée, puis rouvrez ce lien.", "UNPIN_NEXT": "Ouvrez une version ci-dessous pour la lire. En choisir une ne modifie pas la citation.", "CAND": "Versions archivées", "QCOUNT": "occurrences de la citation", "OPEN": "ouvrir cette version", "RET": "Récupéré",
             "EXACT": "Localisé : ce texte exact apparaît une seule fois dans le document.", "EXACT_SELECTED": "Localisé : occurrence {k} sur {n} de ce texte exact.", "AMBIGUOUS_OCCURRENCES": "Ce texte apparaît {n} fois. Les mots seuls ne permettent pas de savoir laquelle est visée.", "AMBIG_NEXT": "Choisissez l'occurrence que le contexte identifie. Ce choix ne modifie pas la citation.", "OCCURRENCE_OUT_OF_RANGE": "Cette occurrence n'existe pas : le texte apparaît {n} fois.",
             "QUOTE_INCOMPLETE": "Le lien ne contient pas toute la citation ; elle ne peut pas être vérifiée ici. Ouvrez-la depuis l'enregistrement qui stocke le texte complet.", "DERIVATIVE_CHANGED": "La lecture de ce document en texte a changé depuis l'enregistrement de l'emplacement ; la position enregistrée n'est donc pas utilisée.", "LOCATOR_MISMATCH": "La position enregistrée ne contient pas cette citation. Rien n'est deviné.", "NOT_ATTEMPTED_UNPINNED": "Aucun emplacement n'est revendiqué tant qu'une version n'est pas choisie.", "OCC": "occurrence",
             "unitnote": "Une mention d'unité figure dans ce document (position {c}). Elle peut ne pas s'appliquer à ce passage : lisez l'intitulé du tableau ou de la phrase concernée.", "binding": "Enregistrement de la citation", "fact": "Fait du registre", "ptxt": "sha256 de la vue texte", "NORMALIZED_MATCH": "Localisé seulement en ignorant les sauts de ligne et les espaces. Ce n'est pas une correspondance exacte de la mise en page d'origine.", "OCR_DERIVED_MATCH": "Localisé dans un texte produit par lecture automatique d'une image (OCR), pas dans le texte du document.", "page": "Page dans le fichier", "footer": "Numéro imprimé au bas de cette page", "PAGE_HAS_NO_TEXT_LAYER": "Cette page ne contient aucun texte lisible. Rien n'est deviné.", "TOOL_UNAVAILABLE": "L'outil de lecture des PDF n'est pas installé ici. Le fichier original est intact.", "intable": "Localisé dans ce tableau", "row": "Ligne", "col": "Titre de colonne", "per": "Période", "unit_scope": "Unité, et où elle est indiquée", "cell": "Chiffre", "foot": "Renvoi de note", "tagged": "Balise lisible par machine dans le même dépôt", "AGREE": "concorde (même dépôt : pas une seconde source)", "DISCREPANCY": "diffère", "UNAVAILABLE": "non disponible", "SCOPE": {"TABLE": "indiquée sur ce tableau", "ROW": "indiquée sur cette ligne", "DOCUMENT": "indiquée une fois pour le document", "None": "non indiquée pour ce tableau"}, "ABST": "le tableau n'indique pas son unité", "CONFL": "le tableau indique des unités contradictoires", "used": "Brouillons qui utilisent ce document", "nouse": "Aucune question enregistrée ne cite ce document.", "open_ev": "éléments de preuve"}}


def xs(key, lang, **kw):
    v = XS["fr" if lang == "fr" else "en"][key]
    return v.format(**kw) if kw and isinstance(v, str) else v


def _table_context(desk, lang, ref, quote) -> list:
    """The table a quotation sits in, read from stated structure. Shown only when the quotation is a table row; every value stays escaped data."""
    if not quote or ref.get("location", {}).get("status") not in ("EXACT", "EXACT_SELECTED"):
        return []
    raw = None
    snaps = [s_ for s_ in snapshots(desk, ref["url"]) if s_["sha256"] == ref["sha256"]]
    raw = _read(desk, snaps[0])[0] if snaps else (SI.open_verified(desk.root, ref["sha256"]) or {}).get("raw")
    if raw is None or raw.startswith(b"%PDF"):
        return []
    from v9.delta import ixbrl as IX, tables as TB
    doc = TB.extract(raw); rows = TB.match_quote(doc, quote)
    if len(rows) != 1:
        return []
    e = K.esc; t, row = rows[0]; facts = {f["seq"]: f for f in IX.resolve(doc)["facts"]} if doc.get("facts") else {}; body = []
    for v in row["values"]:
        if v["role"] != "VALUE" or v["parsed"]["state"] != "VALUE":
            continue
        u = v.get("unit") or {}; scope = xs("SCOPE", lang).get(str(u.get("scope"))) if u.get("state") == "SCOPED" else (xs("CONFL", lang) if u.get("state") == "UNIT_CONFLICT" else xs("ABST", lang))
        tag = next((facts[s_] for s_ in v.get("ix") or [] if s_ in facts), None); cmp_ = IX.compare(v, tag)["state"] if tag else "UNAVAILABLE"
        body.append([e(v["parsed"]["raw"]), e(" · ".join(v["headers"]) or "—"), e(v["period"].get("end") or "—"), e(f'{u.get("currency") or ""} {u.get("scale") or ""} — {scope}'), e(v.get("footnote") or "—"), e(xs(cmp_, lang))])
    return [f'<h3>{e(xs("intable", lang))}</h3><p><strong>{e(xs("row", lang))}</strong>{_frtypo.colon(lang)} <span lang="en">{e(row["label"])}</span></p>' + K.table(xs("intable", lang), [xs("cell", lang), xs("col", lang), xs("per", lang), xs("unit_scope", lang), xs("foot", lang), xs("tagged", lang)], body, numeric_from=9)] if body else []


def _state_link(lang, q, **over) -> str:
    p_ = {k: v[0] for k, v in q.items() if k in ("url", "q", "sha", "occ", "fid", "av", "qh", "qn", "ret", "cutoff") and v and v[0]}
    return K.href("/source", lang, {k: v for k, v in (p_ | over).items() if v})


def cutoff_param(q) -> dict | None:
    """R03-40 wd: the optional research cutoff of /source (a calendar date, UTC end of day — the revision pages' convention). Anything else is
    a typed refusal, never silently ignored."""
    c = (q.get("cutoff", [""])[0] or "").strip()
    if not c:
        return None
    import datetime
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", c):
            raise ValueError
        datetime.date.fromisoformat(c)
    except ValueError:
        raise DeltaRefusal("SOURCE_CUTOFF", "a research cutoff must be a calendar date written YYYY-MM-DD; nothing was checked") from None
    return {"date": c, "calendar": "UTC_END_OF_DAY"}


def dates_html(desk, lang, ref, q, av) -> str:
    """R03-40 wd (R0339-LIM-05): every recorded date of the document shown, each labelled as what it is — publication times with their
    provenance (a conflict stated, never the first one only), retrievals, the fetch log's availability note, the citing record's date and the
    cited fact's period — and the date the historical-cutoff rule uses with, at a cutoff, its decision from srcrev.document_identity (the
    function the revision engine uses), not a second implementation."""
    from v9.delta import pubevidence as PE, srcrev as SR
    e = K.esc; sha = ref.get("sha256") or (ref.get("pin") or {}).get("sha256"); out = []
    cut = cutoff_param(q)
    if av:
        out.append(f'<p data-cited-date="{e(av)}"><strong>{e(xs("cited", lang))}</strong>{PE.colon(lang)}{e(av)}</p>')
    if ref.get("available_at") and ref.get("_available_at_from") == "FETCH_LOG":       # the index's value is one of the recorded publications listed below
        out.append(f'<p data-fetch-available-at="{e(ref["available_at"])}"><strong>{e(PE.w("fetch_av", lang))}</strong>{PE.colon(lang)}{e(ref["available_at"])}</p>')
    if ref.get("fact_id"):
        f_ = SI.ledger_records(SI.ledger_file_for(desk.root))["facts"].get(ref["fact_id"]) or {}; p_ = f_.get("period") or {}
        if isinstance(p_, dict) and (p_.get("end") or p_.get("start")):
            out.append(f'<p data-period="{e(p_.get("end") or "")}"><strong>{e(PE.w("period", lang))}</strong>{PE.colon(lang)}{e((p_.get("start") or "…") + " – " + (p_.get("end") or "…"))} {e(p_.get("type") or "")}</p>')
    if sha:
        ev = PE.evidence(desk, sha); basis = SR.document_identity(desk, sha, cut)["cutoff_basis"] if cut else None
        out.append(PE.document_html(lang, ev, basis))
        hid = "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(v[0])}">' for k, v in q.items() if k in ("url", "q", "sha", "occ", "fid", "av", "qh", "qn", "ret", "lang") and v and v[0])
        out.append(f'<form method="get" action="/source" data-cutoff-form="1">{hid}<label>{e(PE.w("cutoff", lang))} <input type="date" name="cutoff" value="{K.esc_exact((cut or {}).get("date") or "")}"></label> <button>{e(PE.w("go", lang))}</button></form>')
    return f'<section data-source-dates="1"><h2>{e(xs("date", lang))}</h2>{"".join(out)}</section>'


# R03-52 xj (R0352-XJ-SRCERR-01, NF-R0351-03): a /source link that cannot be opened. The first sentence says why in plain words (English pages
# began with the stored code 'SOURCE: …'); then what to do, that nothing was read, fetched or saved, and the way back; the stable code stays
# as a reference after the message (and in data-refusal); the stored detail stays available. The wording is a proposal for the owner (G7).
SRC_ERR = {"en": {"url": "This source cannot be opened: the link does not say which document to open.",
                  "sha": "This source cannot be opened: the link names the document version in a form YUCLAW does not recognise (its fingerprint is incomplete or altered).",
                  "cutoff": "This source cannot be compared with your research date: the date in the link is not a real calendar date (YYYY-MM-DD).",
                  "other": "This source cannot be opened from this link.",
                  "next": "Open the source again from the page that cited it (the question’s evidence page or the project’s sources). Nothing was read, fetched or saved.",
                  "ref": "Reference", "detail": "Detail", "projects": "Projects", "desk": "Research desk"},
           "fr": {"url": "Cette source ne peut pas s’ouvrir\u00a0: le lien n’indique pas quel document ouvrir.",
                  "sha": "Cette source ne peut pas s’ouvrir\u00a0: le lien désigne la version du document sous une forme que YUCLAW ne reconnaît pas (son empreinte est incomplète ou modifiée).",
                  "cutoff": "Cette source ne peut pas être comparée à votre date de recherche\u00a0: la date du lien n’est pas une date réelle (AAAA-MM-JJ).",
                  "other": "Cette source ne peut pas s’ouvrir à partir de ce lien.",
                  "next": "Rouvrez la source depuis la page qui la cite (page des éléments probants de la question ou sources du projet). Rien n’a été lu, téléchargé ni enregistré.",
                  "ref": "Référence", "detail": "Détail", "projects": "Projets", "desk": "Bureau de recherche"}}


def refusal_section(exc, lang) -> str:
    e = K.esc; L = "fr" if lang == "fr" else "en"; W = SRC_ERR[L]; code = getattr(exc, "code", None) or "SOURCE"; msg = str(exc)
    why = "cutoff" if code == "SOURCE_CUTOFF" else "url" if "source URL is required" in msg else "sha" if "source hash" in msg else "other"
    p = K.refusal_parts(exc, lang); detail = p["text"] if L == "fr" else (msg[len(code) + 2:] if msg.startswith(code + ": ") else msg)
    return (f'<section role="alert" data-refusal="{e(code)}" aria-labelledby="h-src-err"><h2 id="h-src-err">{e(W[why])}</h2>'
            f'<p data-next-action="{e(code)}">{e(W["next"])}</p>'
            f'<p><a href="{e(K.href("/projects", L, {}))}">{e(W["projects"])}</a> · <a href="{e(K.href("/desk", L, {}))}">{e(W["desk"])}</a></p>'
            f'<p class="mut">{e(W["ref"])}{_frtypo.colon(L)} <code>{e(code)}</code> · {e(W["detail"])}{_frtypo.colon(L)} {e(detail)}</p></section>')


def v_source(desk, lang, q) -> bytes:
    e = K.esc; url = q.get("url", [""])[0]; av = q.get("av", [""])[0]; ret = q.get("ret", [""])[0]; ret = ret if LOCAL_RETURN.match(ret or "") else ""
    keep = {k: v[0] for k, v in q.items() if k in ("url", "q", "sha", "occ", "fid", "av", "qh", "qn", "cutoff") and v and v[0]} | ({"ret": ret} if ret else {})
    try:
        cutoff_param(q)                                                                # R03-40 wd: a malformed cutoff is refused before anything is shown
        ref = from_query(desk, q)
    except (DeltaRefusal, ValueError) as exc:
        return K.refused(K.shell(lang, x("title", lang), "desk", refusal_section(exc, lang), {}, None), exc)
    quote = ref.get("quote"); url = ref.get("url") or url; pin = ref.get("pin") or {}
    o = [f'<p class="banner">{e(x("rights", lang))}</p>']
    if ret:
        o.append(f'<p><a href="{e(ret)}">{e(xs("back", lang))}</a></p>')
    o.append(f'<p><strong>{e(xs("doc", lang))}</strong>{_frtypo.colon(lang)} {e((ref.get("publication") or {}).get("title") or url.rsplit("/", 1)[-1])}<br><a href="{e(K.safe_href(url))}" rel="noreferrer noopener">{e(url)}</a></p>')
    o.append(dates_html(desk, lang, ref, q, av))                                       # R03-40 wd: every recorded date, labelled; the cutoff rule's basis
    o.append(f'<p role="status"><strong>{e(xs("ver", lang))}</strong>{_frtypo.colon(lang)} {e(xs(pin["state"], lang, n=ref.get("snapshots", 0)) if pin.get("state") in ("PINNED", "UNPINNED_ONE_COPY", "UNPINNED_AMBIGUOUS", "SOURCE_MISSING_FOR_PIN", "PIN_BYTES_MISMATCH") else x("missing", lang))}</p>')
    if ref["status"] in ("SOURCE_PENDING", "SOURCE_MISSING_FOR_PIN", "PIN_BYTES_MISMATCH"):
        if ref["status"] != "SOURCE_PENDING":
            o.append(f'<p><strong>{e(xs("next", lang))}</strong>{_frtypo.colon(lang)} {e(xs("SOURCE_MISSING_NEXT", lang))}</p>')
        if quote:
            o.append(f'<h2>{e(x("passage", lang))}</h2><p lang="en">“{e(quote)}”</p>')
        if ref["status"] != "SOURCE_PENDING":                                         # R03-45 zf (ZF-D06): the research that depends on the missing/altered bytes
            o.append(cited_by_html(desk, lang, ref.get("sha256") or pin.get("sha256"), state=ref["status"]))
        o.append(f'<details><summary>{e(xs("tech", lang))}</summary><p class="mut">{e(x("sha", lang))}{_frtypo.colon(lang)} {e(ref.get("sha256") or pin.get("sha256") or "—")}</p></details>')
        return K.shell(lang, x("title", lang), "desk", "".join(o), keep, None)
    if ref["status"] == "UNPINNED":
        o.append(f'<p><strong>{e(xs("next", lang))}</strong>{_frtypo.colon(lang)} {e(xs("UNPIN_NEXT", lang))}</p>')
        from v9.delta import pubevidence as PE                                         # R03-40 wd: every recorded publication time of each version, never a fetch-log note
        rows = [[e(c_["sha256"][:12]), e(c_.get("retrieved_at") or "—"), f'<span data-cand-pub="{e(c_["sha256"])}">{e(PE.times_label(desk, c_["sha256"], lang))}</span>', e("—" if c_.get("quote_occurrences") is None else c_["quote_occurrences"]), f'<a href="{e(_state_link(lang, q, sha=c_["sha256"]))}">{e(xs("OPEN", lang))}</a>'] for c_ in ref["candidates"]]
        o.append(K.table(xs("CAND", lang), ["sha256", xs("RET", lang), xs("pub", lang), xs("QCOUNT", lang), ""], rows, numeric_from=9))
        if quote:
            o.append(f'<h2>{e(x("passage", lang))}</h2><p lang="en">“{e(quote)}”</p><p class="mut">{e(xs("NOT_ATTEMPTED_UNPINNED", lang))}</p>')
        return K.shell(lang, x("title", lang), "desk", "".join(o), keep, None)
    t = ref["_text"]; loc = ref["location"]; st = loc["status"]
    o.append(f'<h2>{e(x("passage", lang))}</h2>')
    if quote:
        o.append(f'<p lang="en">“{e(quote)}”</p>')
    o.append(f'<h3>{e(xs("why", lang))}</h3>')
    if st in ("EXACT", "EXACT_SELECTED"):
        a, b = loc["char_start"], loc["char_end"]
        o.append(f'<p>{e(x("found", lang))} — {e(xs(st, lang, k=loc.get("occurrence"), n=loc.get("occurrences")))}</p>')
        o.append(f'<h3>{e(x("orig", lang))}</h3><blockquote lang="en" style="white-space:pre-wrap">…{e(t[max(0, a - WINDOW):a])}<mark>{e(t[a:b])}</mark>{e(t[b:b + WINDOW])}…</blockquote>')
    elif st == "AMBIGUOUS_OCCURRENCES":
        o.append(f'<p role="status">{e(xs(st, lang, n=loc["occurrences"]))}</p><p><strong>{e(xs("next", lang))}</strong>{_frtypo.colon(lang)} {e(xs("AMBIG_NEXT", lang))}</p><ol>' + "".join(f'<li lang="en">…{e(c_["before"])}<strong>{e(quote)}</strong>{e(c_["after"])}… <a href="{e(_state_link(lang, q, occ=str(c_["occurrence"])))}" lang="{e(lang)}">{e(xs("OCC", lang))} {c_["occurrence"]}</a></li>' for c_ in loc["candidates"]) + "</ol>")
    elif st == "OCCURRENCE_OUT_OF_RANGE":
        o.append(f'<p class="flash" role="status">{e(xs(st, lang, n=loc["occurrences"]))}</p>')
    elif st in ("QUOTE_INCOMPLETE", "DERIVATIVE_CHANGED", "LOCATOR_MISMATCH"):
        o.append(f'<p class="flash" role="status">{e(xs(st, lang))}</p>')
    elif st == "LOCATION_UNAVAILABLE":
        o.append(f'<p class="flash" role="status">{e(x("unavail", lang))}</p>')
        from v9.delta import requests_view as _R4
        cand = _R4.location_candidates(desk, url, quote, sha=ref["sha256"])
        if cand["candidates"]:
            lab = "Emplacements possibles (suggestions non vérifiées\u00a0; rien n’est modifié)" if lang == "fr" else "Possible locations (unverified suggestions; nothing is changed)"
            o.append(f'<details><summary>{e(lab)}</summary><ul>' + "".join(f'<li><small class="mut">{e(c_["similarity"])}</small> …{e(c_["context_before"])}<em>{e(c_["span"])}</em>{e(c_["context_after"])}…</li>' for c_ in cand["candidates"]) + "</ul></details>")
    else:
        o.append(f'<p class="mut">{e(x("noquote", lang))}</p><h3>{e(x("orig", lang))}</h3><blockquote lang="en" style="white-space:pre-wrap">{e(t[:1500])}…</blockquote>')
    if st in ("NORMALIZED_MATCH", "OCR_DERIVED_MATCH"):
        o.append(f'<p role="status">{e(xs(st, lang))}</p>')
    if loc.get("physical_index"):
        o.append(f'<p>{e(xs("page", lang))}{_frtypo.colon(lang)} {e(loc["physical_index"])}' + (f' · {e(xs("footer", lang))}{_frtypo.colon(lang)} {e(loc.get("printed_footer_candidate"))}' if loc.get("printed_footer_candidate") else "") + "</p>")
    if st in ("PAGE_HAS_NO_TEXT_LAYER", "TOOL_UNAVAILABLE"):
        o.append(f'<p class="flash" role="status">{e(xs(st, lang))}</p>')
    o += _table_context(desk, lang, ref, quote)
    o.append(cited_by_html(desk, lang, ref.get("sha256")))                            # R03-44 yf (XA-INT-TR-R): the way back to the research citing these bytes
    uc = ref.get("unit_convention")
    o.append(f'<p class="mut"><strong>{e(x("unit", lang))}</strong>{_frtypo.colon(lang)} ' + (f'{e(uc["text"])} — {e(xs("unitnote", lang, c=uc["char_start"]))}' if uc else e(x("nounit", lang))) + "</p>")
    rows = [[e(x("sha", lang)), e(ref["sha256"])], [e(xs("ptxt", lang)), e(ref["text_view_sha256"])], [e(x("ret", lang)), e(ref.get("retrieved_at") or "—")], ] + ([[e(x("avail", lang)), e(ref["available_at"] if ref.get("_available_at_from") == "FETCH_LOG" else x("notrec", lang))]]) + ([[e(x("avcite", lang)), e(av)]] if av and not ref.get("available_at") else []) + [[e(x("filer", lang)), e(ref.get("filer_id") or "—")]] + ([[e(xs("fact", lang)), e(ref["fact_id"])]] if ref.get("fact_id") else []) + ([[e(xs("binding", lang)), e(loc.get("occurrence_id"))]] if loc.get("occurrence_id") else [])
    o.append(f'<details><summary>{e(xs("tech", lang))}</summary>' + K.table(xs("tech", lang), ["", ""], rows, numeric_from=9) + "</details>")
    o.append(f'<p><a href="{e(K.href("/source.json", lang, {k: v[0] for k, v in q.items() if k in ("url", "q", "sha", "occ", "fid", "qh", "qn") and v and v[0]}))}">{e(x("dl", lang))}</a></p>')
    return K.shell(lang, f'{x("title", lang)} — {url.rsplit("/", 1)[-1]}', "desk", "".join(o), keep, None)


CITED_T = {"en": {"h": "Saved research that cites this document version", "none": "No saved question version or citation association cites these exact bytes.",
                  "q": "Question versions", "latest": "latest", "cx": "Citation associations", "input": "input", "limited": "Only the most recent {n} question versions were read; older ones may also cite it.",
                  "more": "{n} more not listed.", "rule": "Matched by these exact bytes (sha256); another version at the same address is another document.",
                  "SOURCE_MISSING_FOR_PIN": "The archived copy of this version is missing, so the passages these saved items cite cannot be re-read here. Their saved answers are kept as they were; on each question’s evidence page the input shows ‘Source file missing’.",
                  "PIN_BYTES_MISMATCH": "The file on disk no longer matches this version’s sha256, so it is not used. These saved items keep their saved answers; their cited passages cannot be re-read until the original file is restored."},
            "fr": {"h": "Recherche enregistrée qui cite cette version du document", "none": "Aucune version de question ni association de citation enregistrée ne cite exactement ces octets.",
                   "q": "Versions de question", "latest": "la plus récente", "cx": "Associations de citation", "input": "donnée", "limited": "Seules les {n} versions de question les plus récentes ont été lues\u00a0; des versions plus anciennes peuvent aussi la citer.",
                   "more": "{n} autres non listées.", "rule": "Rapprochement par ces octets exacts (sha256)\u00a0; une autre version à la même adresse est un autre document.",
                   "SOURCE_MISSING_FOR_PIN": "La copie archivée de cette version est absente\u00a0: les passages cités par ces éléments enregistrés ne peuvent pas être relus ici. Leurs réponses enregistrées sont conservées telles quelles\u00a0; sur la page des éléments probants de chaque question, la donnée indique «\u00a0Fichier source manquant\u00a0».",
                   "PIN_BYTES_MISMATCH": "Le fichier sur le disque ne correspond plus au sha256 de cette version\u00a0: il n’est pas utilisé. Ces éléments enregistrés gardent leurs réponses enregistrées\u00a0; leurs passages cités ne peuvent pas être relus tant que le fichier original n’est pas rétabli."}}


def cited_by_html(desk, lang, sha, state=None) -> str:
    """R03-44 yf (XA-INT-TR-R): question versions and saved citation associations that cite these exact bytes, linked (read-only, bounded).
    R03-45 zf (ZF-D06): also when the archived copy is missing or altered (`state`), with what that means for each dependent item."""
    if not sha:
        return ""
    from v9.delta import citedby as CB
    e = K.esc; X_ = CITED_T["fr" if lang == "fr" else "en"]; r = CB.for_document(desk, sha)
    o = [f'<section data-cited-by="{len(r["questions"]) + len(r["contexts"])}"><h2>{e(X_["h"])}</h2><p class="mut">{e(X_["rule"])}</p>']
    if state in ("SOURCE_MISSING_FOR_PIN", "PIN_BYTES_MISMATCH") and (r["questions"] or r["contexts"]):
        o.append(f'<p class="una" role="status" data-cited-by-effect="{e(state)}">{e(X_[state])}</p>')
    if not r["questions"] and not r["contexts"]:
        o.append(f'<p>{e(X_["none"])}</p>')
    if r["questions"]:
        li = []
        for q_ in r["questions"]:
            ins = ", ".join(sorted({h["fact_id"] or h["path"] for h in q_["inputs"]}))
            li.append(f'<li data-cited-by-question="{e(q_["tid"])}" data-cited-by-version="{q_["version"]}"><a href="{e(K.href("/thesis", lang, {"company": q_["entity"] or "", "tid": q_["tid"], "v": q_["version"]}))}">{e(q_["tid"])} v{q_["version"]}</a>'
                      + (f' ({e(X_["latest"])})' if q_["latest"] else "") + f' — {e(X_["input"])}{_frtypo.colon(lang)} <code>{e(ins)}</code></li>')
        o.append(f'<h3>{e(X_["q"])}</h3><ul class=c>{"".join(li)}</ul>' + (f'<p class="mut">{e(X_["more"].format(n=r["more"]))}</p>' if r["more"] else ""))
    if r["contexts"]:
        def _cx(c_):                                                   # R03-51 xj (R0351-XJ-DEADLINK-01): link only to a context page that opens
            if c_.get("question_saved", True):
                return (f'<li data-cited-by-context="{e(c_["id"])}"><a href="{e(K.href("/thesis/context", lang, {"company": c_.get("entity") or "", "tid": c_["tid"] or "", "v": c_["version"] or "", "cc": c_["id"]}))}">{e(c_["id"])} v{c_["rev"]}</a>'
                        f' — {e(c_["tid"] or "")} v{e(c_["version"])} · <code>{e(c_["fact_id"] or "")}</code></li>')
            return (f'<li data-cited-by-context="{e(c_["id"])}" data-question-saved="0">{e(c_["id"])} v{c_["rev"]} — {e(NOQ["fr" if lang == "fr" else "en"])}'
                    f' · <code>{e(c_["fact_id"] or "")}</code></li>')
        o.append(f'<h3>{e(X_["cx"])}</h3><ul class=c>' + "".join(_cx(c_) for c_ in r["contexts"]) + "</ul>")
    if r["limited"]:
        o.append(f'<p class="mut" data-cited-by-limited="1">{e(X_["limited"].format(n=r["scanned"]))}</p>')
    return "".join(o) + "</section>"


# R03-51 xj (R0351-XJ-DEADLINK-01): a saved association whose question is not a saved question (the practice associations) has no context page
NOQ = {"en": "not attached to a saved question: there is no question page to open for it; open its cell from the project's sources",
       "fr": "rattachée à aucune question enregistrée\u00a0: aucune page de question ne peut s’ouvrir pour elle\u00a0; ouvrez sa cellule depuis les sources du projet"}


def conflict_table(item: dict, lang: str) -> str:
    """Competing candidates of a review item's deterministic routing: each with its value, why it was selected, excluded or
    tied, and its own source location. Nothing here chooses between tied candidates."""
    e = K.esc; out = []
    pas = {p_.get("measure"): p_ for p_ in item.get("passages") or []}
    for rt in item.get("routing") or []:
        opts = rt.get("options") or []
        if len(opts) < 2:
            continue
        why = {}
        for w_ in rt.get("why", []):
            m = re.match(r"^([\w:.-]+): (.*)$", w_)
            if m:
                why[m.group(1)] = m.group(2)
        rows = []
        for op in opts:
            st = "SELECTED" if rt.get("decision") == op["id"] else ("EXCLUDED" if op["id"] in why else ("TIED" if rt.get("status") == "ABSTAINED" else "EXCLUDED"))
            p_ = pas.get(op.get("label"))
            link = f'<a href="{e(link_for(lang, p_))}">{e(x("open", lang))}</a>' if p_ and p_.get("url") else e(x("nourl", lang) if p_ else "—")
            rows.append([e(op.get("label") or op["id"]), e(op.get("value")), e(x(st, lang)), e(why.get(op["id"], "; ".join(w_ for w_ in rt.get("why", []) if ":" not in w_.split(" ")[0])[:200])), link])
        out.append(K.table(f'{x("conf", lang)} — {rt.get("task")} ({x(rt.get("status", "SELECTED"), lang) if rt.get("status") in X["en"] else rt.get("status")})',
                           [x("cand", lang), x("value", lang), x("status", lang), x("why", lang), x("open", lang)], rows, numeric_from=9))
    if out and item.get("resolves_when"):
        out.append(f'<p class="mut"><strong>{e(x("resolve", lang))}</strong>{_frtypo.colon(lang)} {e(item["resolves_when"] if isinstance(item["resolves_when"], str) else K.L(item["resolves_when"], lang))}</p>')
    return "".join(out)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, XS)
