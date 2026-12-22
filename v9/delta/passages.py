"""Exact passage locators over a deterministic text view of a filing (parsers first). The text view is html-stripped,
entity-unescaped, whitespace-collapsed UTF-8 (method htmltext/1); its sha256 is recorded with every locator so a reviewer
can rebuild the same view from the retained document bytes and land on the same byte range. A passage that is not found
exactly is an error, never a fuzzy match."""
from __future__ import annotations

import hashlib
import html
import re

from v9.delta.contracts import DeltaRefusal

METHOD = "htmltext/1"


def text_view(raw: bytes) -> dict:
    """The text view, computed in the protected (operating-system confined) reader (R03-48 wp, A15.06); the digests are recomputed here
    from the returned text. No in-process fallback: IsolationRefusal when the protected reader is unavailable."""
    from v9.delta import isolation
    t = isolation.html_text(raw)
    b = t.encode("utf-8")
    return {"text": t, "bytes": b, "sha256": hashlib.sha256(b).hexdigest(), "method": METHOD, "source_sha256": hashlib.sha256(raw).hexdigest()}


def _text_view_local(raw: bytes) -> dict:
    """The text-view operations themselves (unchanged from R03-47 text_view()); run ONLY inside the confined worker and by the tests."""
    t = raw.decode("utf-8", "replace")
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", t, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"\s+", " ", t).strip()
    b = t.encode("utf-8")
    return {"text": t, "bytes": b, "sha256": hashlib.sha256(b).hexdigest(), "method": METHOD, "source_sha256": hashlib.sha256(raw).hexdigest()}


def locate(view: dict, quote: str, *, occurrence: int = 1, after: str | None = None) -> dict:
    """Byte range of the `occurrence`-th exact match of `quote` in the text view, optionally searching only after the
    first exact match of an `after` anchor (e.g. a table heading), so a short cell quote lands in the right table."""
    qb = quote.encode("utf-8"); start = -1
    if after is not None:
        a = view["bytes"].find(after.encode("utf-8"))
        if a < 0:
            raise DeltaRefusal("PASSAGE_NOT_FOUND", f"anchor {after[:80]!r} not in text view {view['sha256'][:12]}")
        start = a
    for _ in range(occurrence):
        start = view["bytes"].find(qb, start + 1)
        if start < 0:
            raise DeltaRefusal("PASSAGE_NOT_FOUND", f"{quote[:80]!r} (occurrence {occurrence}) not in text view {view['sha256'][:12]}")
    return {"quote": quote, "byte_start": start, "byte_end": start + len(qb), "table_cell": f"text view {METHOD} sha256={view['sha256']}" + (f" | after anchor {after[:60]!r}" if after else "")}


def window(view: dict, pattern: str, *, width: int = 400, flags=re.I, limit: int = 20) -> list[dict]:
    """Candidate passages around a regex (for discovery and the review queue — never accepted as facts by themselves)."""
    out = []
    for m in re.finditer(pattern, view["text"], flags):
        a, b = max(0, m.start() - width), min(len(view["text"]), m.end() + width)
        out.append({"match": m.group(0), "context": view["text"][a:b]})
        if len(out) >= limit:
            break
    return out


def verify_locator(raw: bytes, locator: dict) -> bool:
    v = text_view(raw)
    if v["sha256"] not in locator.get("table_cell", ""):
        return False
    return v["bytes"][locator["byte_start"]:locator["byte_end"]] == locator["quote"].encode("utf-8")
