"""Shared rules for untrusted text (V10 R03-17a). Standard library only; nothing here rewrites stored data.

  reveal(s)          display form: bidi controls, zero-width characters, soft hyphen, BOM, the Unicode tag block, and C0/C1
                     control characters (ESC, so ANSI/OSC sequences, included) become visible code points such as [U+202E].
                     Tab and line feed stay (ordinary layout). Accents, NBSP (U+00A0) and narrow NBSP (U+202F) are NOT suspicious
                     and stay as they are, so French text and French number grouping are unchanged.
  disclose(s)        {suspicious_count, positions: [{index, code_point}]} for an exact text (e.g. what was sent to a model), without
                     changing it.
  ascii_decimal(s)   the token is written with ASCII digits only (optional sign, one decimal point, optional exponent when allowed);
                     a full-width or other-script digit, or an invisible character inside or around the token, is never an amount.
  ext_href(url)      an external link target only when its parsed scheme is http or https with a host and no control/whitespace or
                     suspicious character; otherwise None (the caller renders plain text). Internal app links are built separately.
The exact original text is what is stored, hashed, quoted and sent; reveal() is applied only where text is displayed."""
from __future__ import annotations

import re
import urllib.parse

# bidi embeddings/overrides/isolates and marks, zero-width space/joiners, word joiner and invisible operators, soft hyphen, BOM,
# the tag block, and every C0/C1 control except TAB and LF.
_SUSPICIOUS_CLASS = "؜​-‏‪-‮⁠-⁤⁦-⁯­﻿\U000e0000-\U000e007f\x00-\x08\x0b-\x1f\x7f-\x9f"
SUSPICIOUS = re.compile(f"[{_SUSPICIOUS_CLASS}]")
_ASCII_DEC = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", re.ASCII)
_ASCII_EXP = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", re.ASCII)


def _cp(m) -> str:
    return f"[U+{ord(m.group(0)):04X}]"


def reveal(s) -> str:
    if s is None:
        return ""
    s = str(s)
    return SUSPICIOUS.sub(_cp, s) if SUSPICIOUS.search(s) else s


def has_suspicious(s) -> bool:
    return bool(SUSPICIOUS.search(str(s or "")))


def disclose(s: str, *, limit: int = 50) -> dict:
    pos = [{"index": m.start(), "code_point": f"U+{ord(m.group(0)):04X}"} for m in SUSPICIOUS.finditer(s or "")]
    return {"suspicious_count": len(pos), "positions": pos[:limit], "positions_truncated": len(pos) > limit,
            "note": "positions are character indexes in the exact text; the text itself is unchanged"}


def non_ascii_digit(s) -> bool:
    """True when the text holds a decimal digit that is not 0-9 (full-width, Arabic-Indic, …)."""
    return any(ch.isdigit() and not ("0" <= ch <= "9") for ch in str(s or ""))


def ascii_decimal(s, *, exponent: bool = False) -> bool:
    if not isinstance(s, str):
        return False
    return bool((_ASCII_EXP if exponent else _ASCII_DEC).fullmatch(s))


def ext_href(url) -> str | None:
    if not isinstance(url, str) or not url or len(url) > 4096:
        return None
    if SUSPICIOUS.search(url) or re.search(r"[\x00-\x20\x7f]", url):
        return None
    try:
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if u.scheme.lower() not in ("http", "https") or not u.netloc or not u.hostname:
        return None
    return url


NO_LINK = "#link-not-http"


def safe_href(url) -> str:
    """ext_href() or an inert in-page anchor: a non-http(s) target is never an href (the label stays visible as text)."""
    return ext_href(url) or NO_LINK
