"""R03-43 xl: French typography for PRODUCT-AUTHORED display text (order §14; IR42-06/07/08).

The rule is the one contracts.py REFUSALS_FR already follows: a typographic apostrophe (’) inside a word, and a no-break space
(U+00A0) before ; : ! ? .  It is applied ONLY to the product's own French language tables and French template literals, never to a
rendered page: evidence quotations, company names, file names, formulas, URLs, digests, HTML attributes, dictionary keys, stored
records and anything a customer typed are not passed through it, so they keep their bytes.

Inside a string the helper leaves HTML tags (<...>), {placeholders}, character references (&...;), URLs and <style>/<script> blocks
untouched; it is idempotent (a second pass changes nothing).  Display text only: no stored record, digest or machine code changes."""
from __future__ import annotations

import re

NBSP = " "
APOS = "’"
_L = "A-Za-zÀ-ÖØ-öø-ÿŒœ"
_PROTECT = re.compile(r"<(style|script)\b.*?</\1\s*>|<[^<>]*>|\{[^{}]*\}|&#?\w+;|https?://[^\s<>\"']+", re.S | re.I)
_MASK = "\x01"                                                   # stands for a protected span: not a letter, not a space, not punctuation
_NBMASK = "\x02"                                                 # a {nb} / {NB} / {nbsp} placeholder: already the no-break space
_NB_PH = re.compile(r"^\{\s*(nb|nbsp|NB|NBSP)\s*\}$")
_APOS_RX = re.compile(rf"(?<=[{_L}])'(?=[{_L}{_MASK}])")
_SPACE_RX = re.compile(r"(?<=\S) (?=[;:!?](?:[\s<),»\x01]|$))")
_GLUED_RX = re.compile(rf"(?<=[{_L})»{_MASK}])(?=[;:!?](?:\s|$))")
# R03-52 xj (R0352-XJ-FRGUIL-01): a no-break space inside « » (the rule contracts.REFUSALS_FR already writes by hand). An ordinary space after «
# or before » becomes U+00A0; a guillemet glued to its text gets one. A no-break space (U+00A0, U+202F) already there is kept as it is.
_GUIL_SP_RX = re.compile(r"(?<=«) | (?=»)")
_GUIL_GLUED_RX = re.compile(r"(?<=«)(?=[^\s\u00a0\u202f\x02])|(?<=[^\s\u00a0\u202f\x02«])(?=»)")


def fr(s, keep=()):
    """French typography for one product-authored French string; anything that is not a str is returned unchanged.
    R03-43 xf2: every occurrence of a string in `keep` (text quoted verbatim from a source, see quoted_from) keeps its bytes."""
    if not isinstance(s, str) or not s or ("'" not in s and not any(p in s for p in ";:!?«»")):
        return s
    masked = _PROTECT.sub(lambda m: (_NBMASK if _NB_PH.match(m.group(0)) else _MASK) * len(m.group(0)), s)
    for k in keep:
        for a in (_starts(s, k) if k else ()):
            masked = masked[:a] + _MASK * len(k) + masked[a + len(k):]
    edits = []                                                   # (position, delete count, insert) on the original string
    edits += [(m.start(), 1, APOS) for m in _APOS_RX.finditer(masked)]
    edits += [(m.start(), 1, NBSP) for m in _SPACE_RX.finditer(masked)]
    edits += [(m.start(), 0, NBSP) for m in _GLUED_RX.finditer(masked)]
    edits += [(m.start(), 1, NBSP) for m in _GUIL_SP_RX.finditer(masked)]
    edits += [(m.start(), 0, NBSP) for m in _GUIL_GLUED_RX.finditer(masked)]
    if not edits:
        return s
    out, pos = [], 0
    for at, n, ins in sorted(set(edits)):                       # R03-52 xj: one edit per position (the space in « ; » matches two rules)
        out.append(s[pos:at]); out.append(ins); pos = at + n
    out.append(s[pos:])
    return "".join(out)


def _starts(s, k):
    out, i = [], s.find(k)
    while i >= 0:
        out.append(i); i = s.find(k, i + 1)
    return out


# R03-43 xf2 (IR43-S2-02): a translation of a stored note may quote its source verbatim (« Last Trade: November 4, 2026 »). A quoted passage of
# the French text that appears character for character in the original (English) text is the source's own text, not product prose: it keeps its
# bytes. A quotation that is itself translated (« capital d'exploitation » for 'operating capital') is product text and is set as usual.
_QUOTES = re.compile(r"«\s*(.+?)\s*»|“(.+?)”|\"([^\"]+)\"|(?<![" + _L + r"])'(.+?)'(?![" + _L + r"])", re.S)


def quoted_from(translation, original) -> tuple:
    """The quoted passages of `translation` that occur verbatim in `original` (to be kept byte for byte by fr(..., keep=))."""
    if not isinstance(translation, str) or not isinstance(original, str):
        return ()
    return tuple(q for m in _QUOTES.finditer(translation) for q in [next(g for g in m.groups() if g is not None)] if q and q in original)


def _deep(v):
    if isinstance(v, str):
        return fr(v)
    if isinstance(v, dict):
        for k in list(v):
            v[k] = _deep(v[k])
        return v
    if isinstance(v, list):
        v[:] = [_deep(x) for x in v]
        return v
    if isinstance(v, tuple):
        return tuple(_deep(x) for x in v)
    return v                                                     # numbers, callables (lambdas build their own text), None


def fr_values(*tables):
    """A French-only table (code -> French text, or [(English pattern or key, French text), ...]): every VALUE is set, keys and the
    first element of each pair (an English pattern or lookup key) are never touched.  In place; returns None."""
    for t in tables:
        if isinstance(t, dict):
            for k in list(t):
                t[k] = _deep(t[k])
        elif isinstance(t, list):
            t[:] = [((x[0],) + tuple(_deep(y) for y in x[1:])) if isinstance(x, tuple) and x else _deep(x) for x in t]


def fr_tables(*tables):
    """A bilingual table: {"en": {...}, "fr": {...}} or {key: {"en": ..., "fr": ...}} (any depth). Only what sits under a "fr" key is set."""
    def walk(t):
        if isinstance(t, dict):
            for k in list(t):
                if k == "fr":
                    t[k] = _deep(t[k])
                elif k != "en":
                    walk(t[k])
        elif isinstance(t, (list, tuple)):
            for x in t:
                walk(x)
    for t in tables:
        walk(t)


def colon(lang) -> str:
    """The separator after a label in a shared EN/FR template: ':' in English, ' :' in French."""
    return NBSP + ":" if lang == "fr" else ":"


def sep(lang) -> str:
    """The separator between items of a list joined in a shared EN/FR template: '; ' in English, ' ; ' in French."""
    return NBSP + "; " if lang == "fr" else "; "


# R03-44 yj (R0343-XL-ENGINE-FR): French text that an engine module GENERATES at each request, with values interpolated (research-brief
# claims, evidence next questions, question statements, form problems). Such text is not a stored record, but its bytes may be digested or
# downloaded (brief_digest, completeness_digest): the module keeps producing those bytes, and only the PAGE shows the typeset form.
# Values keep their bytes (allow-list rule, not per-string exceptions): every passage of the French text that is
#   * one of the `keep` strings (the stored record strings the sentence is built from: labels, notes, quotations, names), or
#   * quoted verbatim from its English twin (quoted_from), or
#   * shared with its English twin around the mark (a value inserted in both languages: an English note, a name with an apostrophe)
# is left as it is. Only the template words of the generated sentence are set.
_MARK_RX = re.compile(rf"(?<=[{_L}])'(?=[{_L}])|(?<=\S) (?=[;:!?](?:\s|$))|(?<=[{_L})»])(?=[;:!?](?:\s|$))")


def _has_mark(s) -> bool:
    return isinstance(s, str) and ("'" in s or any(p in s for p in ";:!?«»"))


def stored_strings(*records) -> tuple:
    """Every string leaf (values only, any depth) of stored records that holds a mark fr() would change: the values a generated sentence may embed."""
    out = set()

    def walk(v, depth=0):
        if depth > 12:
            return
        if isinstance(v, str):
            if len(v) >= 2 and _has_mark(v):
                out.add(v)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x, depth + 1)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x, depth + 1)
    for r in records:
        walk(r)
    return tuple(sorted(out, key=len, reverse=True))


def fr_generated(text, en=None, keep=()) -> str:
    """Page-time typography of one generated French sentence (see above); `en` is its English twin, `keep` the stored strings it may embed."""
    if not isinstance(text, str) or not _has_mark(text):
        return text
    ks = [k for k in keep if isinstance(k, str) and len(k) >= 2 and k in text and _has_mark(k)]
    if isinstance(en, str) and en:
        ks += list(quoted_from(text, en))
        for m in _MARK_RX.finditer(text):
            p = m.start(); w = text[max(0, p - 2):p + 3]
            if len(w) >= 4 and w in en:
                ks.append(w)
        for m in re.finditer("[«»]", text):                     # R03-52 xj (R0352-XJ-FRGUIL-01): a guillemet that the English twin has too, with
            p = m.start(); w = text[p:p + 3] if m.group(0) == "«" else text[max(0, p - 2):p + 1]      # the same neighbour, belongs to a value
            if len(w) == 3 and w in en:                          # inserted in both languages: it keeps its bytes
                ks.append(w)
    return fr(text, keep=tuple(ks))
