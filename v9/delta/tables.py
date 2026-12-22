"""Bounded reader for explicit HTML tables and for the Inline XBRL facts inside them (V10 R03-12 W3). Not a general parser, not a
conformant XBRL processor, and not an accounting engine.

Supported HTML subset: <table> with <tr>, <td>/<th>, colspan and rowspan within the limits below, <caption>, and <sup> footnote
markers. Anything else abstains with a reason instead of guessing: a nested table, a table still open at end of file, a span over the
limit, or a table with no numbers. Only stated structure is used: a cell is read under the header cells above its own columns.

Units are scoped. A table caption, a header cell or the block immediately before a table is TABLE scope; a row label such as
"(number of shares)" is ROW scope; a statement elsewhere is DOCUMENT scope only when the document holds exactly one distinct such
statement. Conflicting table-level statements give UNIT_CONFLICT, and when nothing covers a cell the unit is UNIT_ABSTAINED.

html.parser is used on purpose: it does not resolve entities from a DTD, fetch anything, run scripts or follow links, and needs no
dependency beyond the standard library. The archived file stays data; nothing from it reaches a page unescaped."""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from v9.delta import textsafe as TS

METHOD = "htmltable/1"
MAX_DOC_BYTES = 32_000_000
MAX_TABLES = 2000
MAX_CELLS = 400_000
MAX_SPAN = 60
MAX_COLS = 300
MAX_NUMERIC_CHARS = 40
ABSTAINED = "TABLE_ABSTAINED"
BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "center"}
MONTHS = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}
_WORD = {"three": 3, "six": 6, "nine": 9, "twelve": 12}
_NUM = re.compile(r"^(?P<pre>[(\[]?\s*(?:US\$|C\$|\$|€|£)?\s*[(\[]?)\s*(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)\s*(?P<post>[)\]]?\s*%?)\s*(?:\((?P<fn>\w{1,3})\))?$")
_FRAG = re.compile(r"^(?:[$(\[)\]%€£]|US\$|C\$|\s)*$")
_DASH = ("—", "–", "-", "--", "– –", "— —")
_NA = ("n/a", "n.a.", "na", "not applicable", "nm", "n.m.")
_YEAR = re.compile(r"^(?:19|20)\d\d$")
_YEAR_MARKED = re.compile(r"^(?:19|20)\d\d\s*(?:\(\d{1,2}\)|\*{1,3})$")      # a year row label carrying a footnote marker, as in "2030 (1)"
UNIT_PHRASE = re.compile(r"(?:(?:expressed |stated |presented |reported |all amounts |amounts )?in )?\b(?P<mag>thousands|millions|billions)\b(?: of)?\s+(?P<cur>Canadian dollars|U\.\s?S\.\s?dollars|US dollars|United States dollars|U\.S\. dollars|US\$|C\$|CAD|USD|euros?|EUR|pounds sterling|British pounds|GBP)|"
                         r"(?P<cur2>CAD|USD|US\$|C\$|EUR|GBP|€|£)\s*(?:in\s+)?(?P<mag2>thousands|millions|billions)\b|"
                         r"\b(?:\$\s*)?in\s+(?P<mag3>thousands|millions|billions)\b", re.I)
# Whole units must be explicit and currency-qualified. Scan separately so an
# overlapping statement ("whole USD millions") remains a conflict, never scale 1.
WHOLE_UNIT_PHRASE = re.compile(r"\bwhole\s+(?P<cur>Canadian dollars|U\.\s?S\.\s?dollars|US dollars|United States dollars|USD|CAD|euros?|EUR|pounds sterling|British pounds|GBP)\b", re.I)
_ROW_SHARES = re.compile(r"\(\s*(?:number of\s+)?shares\s*\)|\bnumber of (?:common )?shares\b|\bshares outstanding\b", re.I)
_ROW_PER_SHARE = re.compile(r"\bper (?:common )?share\b", re.I)
_ROW_PCT = re.compile(r"\(\s*%\s*\)|\bpercent\b|\bmargin %", re.I)


class _Cell:
    __slots__ = ("text", "sup", "colspan", "rowspan", "header", "ix", "bad")

    def __init__(self, colspan, rowspan, header):
        self.text = []; self.sup = []; self.colspan = colspan; self.rowspan = rowspan; self.header = header; self.ix = []; self.bad = None


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []; self.blocks = []; self.buf = []; self.skip = 0; self.t = None; self.depth = 0; self.cell = None; self.row = None; self.sup = 0; self.cap = 0
        self.ix_stack = []; self.facts = []; self.contexts = {}; self.units = {}; self.in_header = 0; self.ctx = None; self.unit = None; self.xtag = None; self.overflow = None; self.cells = 0; self.fact_seq = 0

    def _flush(self):
        s = re.sub(r"\s+", " ", "".join(self.buf)).strip(); self.buf = []
        if s and self.t is None:
            self.blocks.append({"text": s, "tables_before": len(self.tables)})

    def _end_cell(self):
        if self.cell is not None:
            self.cell = None; self.sup = 0

    def _end_row(self):
        self._end_cell(); self.row = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "template"):
            self.skip += 1; return
        if self.skip or self.overflow:
            return
        if tag == "ix:header":
            self.in_header += 1; return
        if tag == "xbrli:context":
            self.ctx = {"id": a.get("id"), "entity": None, "start": None, "end": None, "instant": None, "dims": [], "has_segment": False}; return
        if tag == "xbrli:unit":
            self.unit = {"id": a.get("id"), "measures": [], "num": [], "den": [], "part": None}; return
        if tag in ("xbrli:identifier", "xbrli:startdate", "xbrli:enddate", "xbrli:instant", "xbrli:measure", "xbrldi:explicitmember", "xbrldi:typedmember"):
            self.xtag = {"tag": tag, "attrs": a, "text": []}; return
        if tag in ("xbrli:unitnumerator", "xbrli:unitdenominator") and self.unit is not None:
            self.unit["part"] = "num" if tag.endswith("numerator") and "denominator" not in tag else "den"; return
        if tag == "xbrli:segment" and self.ctx is not None:
            self.ctx["has_segment"] = True; return
        if tag in ("ix:nonfraction", "ix:nonnumeric", "ix:fraction", "ix:tuple"):
            self.fact_seq += 1
            f = {"seq": self.fact_seq, "tag": tag, "attrs": a, "text": [], "table": len(self.tables) if self.t is not None else None, "has_numeric_child": False}
            if tag == "ix:nonfraction" and self.ix_stack and self.ix_stack[-1]["tag"] == "ix:nonfraction":
                self.ix_stack[-1]["has_numeric_child"] = True                # the outer fact's value depends on the inner one
            self.ix_stack.append(f); self.facts.append(f)
            if self.cell is not None:
                self.cell.ix.append(f)
            return
        if tag == "table":
            if self.t is not None:
                self.t["bad"] = "NESTED_TABLE"; self.depth += 1; return
            self._flush()
            if len(self.tables) >= MAX_TABLES:
                self.overflow = "TOO_MANY_TABLES"; return
            self.t = {"rows": [], "caption": [], "bad": None, "before": [b["text"] for b in self.blocks[-2:]], "lead": [b["text"] for b in self.blocks if b["tables_before"] == len(self.tables)][-1:]}; self.depth = 1; return
        if self.t is None:
            if tag in BLOCK:
                self._flush()
            return
        if self.depth > 1:
            return
        if tag == "caption":
            self.cap += 1; return
        if tag == "tr":
            self._end_row(); self.row = []; self.t["rows"].append(self.row); return
        if tag in ("td", "th"):
            self._end_cell()
            if self.row is None:
                self.t["bad"] = self.t["bad"] or "CELL_OUTSIDE_ROW"; self.row = []; self.t["rows"].append(self.row)
            cs, rs = self._span(a.get("colspan")), self._span(a.get("rowspan"))
            self.cells += 1
            if self.cells > MAX_CELLS:
                self.overflow = "TOO_MANY_CELLS"; return
            c = _Cell(cs, rs, tag == "th")
            if cs > MAX_SPAN or rs > MAX_SPAN:
                self.t["bad"] = "SPAN_OVER_LIMIT"
            self.cell = c; self.row.append(c); return
        if tag == "sup":
            self.sup += 1; return
        if tag in BLOCK and self.cell is not None:
            self.cell.text.append(" ")

    @staticmethod
    def _span(v):
        try:
            return max(1, int(v))
        except (TypeError, ValueError):
            return 1

    def handle_startendtag(self, tag, attrs):
        if tag == "xbrli:unitnumerator":
            return
        self.handle_starttag(tag, attrs)
        if tag in ("ix:nonfraction", "ix:nonnumeric"):
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "template"):
            self.skip = max(0, self.skip - 1); return
        if self.skip or self.overflow:
            return
        if tag == "ix:header":
            self.in_header = max(0, self.in_header - 1); return
        if tag == "xbrli:context" and self.ctx is not None:
            self.contexts[self.ctx["id"]] = self.ctx; self.ctx = None; return
        if tag == "xbrli:unit" and self.unit is not None:
            self.units[self.unit["id"]] = self.unit; self.unit = None; return
        if self.xtag and tag == self.xtag["tag"]:
            v = "".join(self.xtag["text"]).strip(); x = self.xtag; self.xtag = None
            if self.ctx is not None:
                if tag == "xbrli:identifier":
                    self.ctx["entity"] = {"scheme": x["attrs"].get("scheme"), "id": v}
                elif tag == "xbrli:startdate":
                    self.ctx["start"] = v
                elif tag == "xbrli:enddate":
                    self.ctx["end"] = v
                elif tag == "xbrli:instant":
                    self.ctx["instant"] = v
                elif tag in ("xbrldi:explicitmember", "xbrldi:typedmember"):
                    self.ctx["dims"].append({"dimension": x["attrs"].get("dimension"), "member": v})
            elif self.unit is not None and tag == "xbrli:measure":
                (self.unit[self.unit["part"]] if self.unit["part"] else self.unit["measures"]).append(v)
            return
        if tag in ("xbrli:unitnumerator", "xbrli:unitdenominator") and self.unit is not None:
            self.unit["part"] = None; return
        if tag in ("ix:nonfraction", "ix:nonnumeric", "ix:fraction", "ix:tuple"):
            for i in range(len(self.ix_stack) - 1, -1, -1):
                if self.ix_stack[i]["tag"] == tag:
                    del self.ix_stack[i:]; break
            return
        if tag == "table":
            if self.t is None:
                return
            self.depth -= 1
            if self.depth <= 0:
                self._end_row(); self.tables.append(self.t); self.t = None; self.cap = 0
            return
        if self.t is None:
            if tag in BLOCK:
                self._flush()
            return
        if self.depth > 1:
            return
        if tag == "caption":
            self.cap = max(0, self.cap - 1); return
        if tag == "tr":
            self._end_row(); return
        if tag in ("td", "th"):
            self._end_cell(); return
        if tag == "sup":
            self.sup = max(0, self.sup - 1)

    def handle_data(self, data):
        if self.skip or self.overflow:
            return
        if self.xtag is not None:
            self.xtag["text"].append(data); return
        if self.ctx is not None or self.unit is not None or self.in_header:
            return
        for f in self.ix_stack:
            f["text"].append(data)
        if self.t is not None:
            if self.depth > 1:
                return
            if self.cap:
                self.t["caption"].append(data)
            elif self.cell is not None:
                (self.cell.sup if self.sup else self.cell.text).append(data)
        else:
            self.buf.append(data)


def _clean(parts) -> str:
    return re.sub(r"\s+", " ", "".join(parts).replace("​", " ").replace("\xa0", " ")).strip()


def parse_number(text: str) -> dict:
    """{state, raw, value?, negative?, percent?, currency_symbol?, footnote?}. Only stated digits become a value: a dash, n/a or empty cell never does."""
    raw = text; t = (text or "").strip()
    if not t:
        return {"state": "EMPTY", "raw": raw}
    if TS.non_ascii_digit(t) and _NUM.match(t):                         # R03-17a: full-width/other-script digits matched \d; such a token is
        return {"state": "REFUSED_CHARACTERS", "raw": raw, "detail": [{"non_ascii_digits": True}]}    # refused, never an accepted ASCII amount
    if t in _DASH:
        return {"state": "DASH_NO_VALUE", "raw": raw}
    if t.lower() in _NA:
        return {"state": "NOT_APPLICABLE", "raw": raw}
    if len(t) > MAX_NUMERIC_CHARS and re.fullmatch(r"[\d,.\s$()%-]+", t):
        return {"state": "NUMERIC_TOO_LONG", "raw": raw[:MAX_NUMERIC_CHARS]}
    m = _NUM.match(t)
    if not m:
        return {"state": "NOT_NUMERIC", "raw": raw}
    pre, post = m["pre"], m["post"]
    if ("(" in pre) != (")" in post) or ("[" in pre) != ("]" in post):
        return {"state": "NOT_NUMERIC", "raw": raw}
    num = m["num"].replace(",", "")
    try:
        v = Decimal(num)
    except InvalidOperation:
        return {"state": "NOT_NUMERIC", "raw": raw}
    neg = "(" in pre
    cur = next((c for c in ("US$", "C$", "$", "€", "£") if c in pre), None)
    return {"state": "VALUE", "raw": raw, "value": str(-v if neg else v), "negative": neg, "percent": "%" in post, "currency_symbol": cur, "footnote": m["fn"]}


def unit_statements(text: str) -> list:
    return [{k: v for k, v in s_.items() if k not in ("start", "end")} for s_ in unit_statements_at(text)]


def unit_statements_at(text: str) -> list:
    """unit_statements with the character span of each statement in `text` (R03-44 ye: which statement is in force at a position)."""
    out = []
    for m in UNIT_PHRASE.finditer(text or ""):
        mag = (m["mag"] or m["mag2"] or m["mag3"] or "").lower(); c = (m["cur"] or m["cur2"] or "").lower().replace(" ", "")
        cur = "CAD" if c.startswith(("canadian", "cad", "c$")) else ("USD" if c.startswith(("u.s", "us", "unitedstates")) else ("EUR" if c.startswith(("euro", "eur", "€")) else ("GBP" if c.startswith(("pound", "british", "gbp", "£")) else None)))
        out.append({"text": m.group(0), "scale": {"thousands": 1000, "millions": 1000000, "billions": 1000000000}[mag], "currency": cur, "start": m.start(), "end": m.end()})
    for m in WHOLE_UNIT_PHRASE.finditer(text or ""):
        c = m["cur"].lower().replace(" ", "")
        cur = "CAD" if c.startswith(("canadian", "cad")) else ("USD" if c.startswith(("u.s", "us", "unitedstates")) else ("EUR" if c.startswith(("euro", "eur")) else "GBP"))
        out.append({"text": m.group(0), "scale": 1, "currency": cur, "start": m.start(), "end": m.end()})
    return out


def unit_in_force(stmts: list, pos: int) -> dict | None:
    """R03-44 ye (XA-INT-UNITREPEAT): the unit statement nearest before `pos` (statements from unit_statements_at on the same text).
    None when no statement precedes it. Two different statements that overlap (e.g. 'whole USD millions') are a conflict:
    {"conflict": True, ...}, never one of them."""
    before = [s_ for s_ in stmts if s_["end"] <= pos]
    if not before:
        return None
    top = max(before, key=lambda s_: (s_["end"], -s_["start"])); at = [s_ for s_ in before if s_["end"] > top["start"]]     # overlapping statements are one place
    kinds = {(s_["currency"], s_["scale"]) for s_ in at}
    if len(kinds) > 1:
        return {"text": " / ".join(sorted({s_["text"] for s_ in at})), "currency": None, "scale": None, "conflict": True}
    s_ = at[0]
    return {"text": s_["text"], "currency": s_["currency"], "scale": s_["scale"], "conflict": False}


def parse_period(header: str) -> dict:
    h = re.sub(r"\s+", " ", header or "").strip(); low = h.lower(); months = None
    m = re.search(r"\b(three|six|nine|twelve)\s+months\b", low)
    if m:
        months = _WORD[m[1]]
    elif re.search(r"\bquarter\b", low):
        months = 3
    elif re.search(r"\b(year ended|fiscal year|twelve months)\b", low):
        months = 12
    d = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})\s*,?\s*((?:19|20)\d\d)\b", low)
    end = f"{d[3]}-{MONTHS[d[1]]:02d}-{int(d[2]):02d}" if d else None
    if months and end:
        return {"type": "DURATION", "months": months, "end": end, "text": h}
    if end:
        return {"type": "DATE_ONLY", "months": None, "end": end, "text": h, "note": "a bare date does not say whether this is a balance or a flow"}
    if months:
        return {"type": "DURATION_NO_END_DATE", "months": months, "end": None, "text": h}
    return {"type": "UNKNOWN", "months": None, "end": None, "text": h}


def _grid(rows) -> tuple:
    """Expand spans into (r, c) -> cell. Returns (grid, positions of each source cell, n_cols)."""
    occ = {}; placed = []
    for r, row in enumerate(rows):
        c = 0
        for cell in row:
            while (r, c) in occ:
                c += 1
            for rr in range(r, r + cell.rowspan):
                for cc in range(c, c + cell.colspan):
                    occ[(rr, cc)] = cell
            placed.append((cell, r, c)); c += cell.colspan
    n = 1 + max((k[1] for k in occ), default=-1)
    return occ, placed, n


def _is_data_row(row_cells) -> bool:
    txt = [(_clean(c.text), c) for c in row_cells]; nonempty = [t for t, _ in txt if t]
    if len(nonempty) < 2:
        return False
    nums = [t for t in nonempty[1:] if parse_number(t)["state"] == "VALUE" and not _YEAR.match(t)]
    return bool(nums) and parse_number(nonempty[0])["state"] != "VALUE" or bool(nums) and bool(_YEAR.match(nonempty[0]))


def _dash_only(row_cells) -> tuple:
    """(label, dash columns) when the row is a text label followed only by dashes; otherwise (None, [])."""
    ne = [(_clean(cell.text), c) for cell, c in sorted(row_cells, key=lambda x: x[1]) if _clean(cell.text)]
    if len(ne) < 2 or parse_number(ne[0][0])["state"] != "NOT_NUMERIC" or _YEAR.match(ne[0][0]):
        return None, []
    rest = [(t_, c) for t_, c in ne[1:] if not _FRAG.match(t_) or t_ in _DASH]
    if not rest or any(parse_number(t_)["state"] != "DASH_NO_VALUE" for t_, _c in rest):
        return None, []
    return ne[0][0], [c for _t, c in rest]


def _leading_dash_rows(by_row: dict, header_end: int) -> tuple:
    """R03-14 W1: a labelled all-dash row just above the first numeric row is a data row when the rows above it give every dash a column header
    (structure shows it is data). A labelled all-dash row with nothing above it is reported as uncertain structure. Neither gives a dash a value."""
    notes = []; r = header_end - 1; promoted = header_end
    while r >= 0:
        label, cols = _dash_only(by_row[r])
        if label is None:
            break
        above = [(_clean(cell.text), c, cell.colspan) for rr in range(r) for cell, c in by_row[rr] if _clean(cell.text)]
        headed = all(any(c0 <= col < c0 + span for _t, c0, span in above) for col in cols)
        if above and headed:
            promoted = r; notes.append({"row": r, "label": label, "state": "LEADING_DASH_ROW_READ_AS_DATA", "why": "a text label, only dashes, and a column header above every dash"})
        else:
            notes.append({"row": r, "label": label, "state": "UNCERTAIN_LEADING_DASH_ROW", "why": "no header row above it establishes its columns; it is not read as data"}); break
        r -= 1
    return promoted, notes


_AS_OF = re.compile(r"\bas (?:of|at)\s+(?P<d>(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4})", re.I)


def lead_in(blocks: list) -> dict | None:
    """The one text block directly above a table, after any earlier table (never across a table boundary), with its stated as-of dates
    and unit statements. More than one date or unit is kept as alternatives, never resolved silently."""
    if not blocks:
        return None
    t_ = blocks[-1]
    if len(t_) > 600:
        return {"text": t_[:600], "truncated": True, "as_of": [], "units": [], "state": "TOO_LONG_TO_USE"}
    dates = []
    for m in _AS_OF.finditer(t_):
        p = parse_period(m["d"])
        if p.get("end") and p["end"] not in [d["end"] for d in dates]:
            dates.append({"end": p["end"], "text": m.group(0)})
    units = unit_statements(t_)
    st = "NO_CONTEXT_STATED" if not dates and not units else ("AMBIGUOUS" if len(dates) > 1 or len({(u_["currency"], u_["scale"]) for u_ in units}) > 1 else "ONE_CONTEXT_STATED")
    return {"text": t_, "as_of": dates, "units": units, "state": st}


def _build_table(i: int, t: dict, doc_stmts: list) -> dict:
    out = {"index": i, "caption": _clean(t["caption"]) or None, "status": "OK", "reason": None, "rows": []}
    rows = t["rows"]
    if t["bad"]:
        return out | {"status": ABSTAINED, "reason": t["bad"], "rows": []}
    if not rows:
        return out | {"status": ABSTAINED, "reason": "NO_ROWS"}
    occ, placed, n = _grid(rows)
    if n > MAX_COLS:
        return out | {"status": ABSTAINED, "reason": "TOO_MANY_COLUMNS"}
    by_row = {r: [] for r in range(len(rows))}
    for cell, r, c in placed:
        by_row[r].append((cell, c))
    header_end = next((r for r in range(len(rows)) if _is_data_row([x for x, _ in by_row[r]])), None)
    if header_end is None:
        return out | {"status": ABSTAINED, "reason": "NO_NUMERIC_DATA_ROW"}
    header_end, out["structure_notes"] = _leading_dash_rows(by_row, header_end)
    out["lead_in"] = lead_in(t.get("lead") or [])
    head_text = lambda col: [_clean(occ[(r, col)].text) for r in range(header_end) if (r, col) in occ and _clean(occ[(r, col)].text) and occ[(r, col)] is not None]
    # table-level unit statements, in stated structure only
    stmts = unit_statements(out["caption"] or "")
    for r in range(header_end):
        for cell, _c in by_row[r]:
            stmts += unit_statements(_clean(cell.text))
    for b in (t.get("lead") or [])[-1:]:                                  # only the block directly above the table, after any earlier table (R03-14: never borrowed across a table), and only a short one
        if len(b) <= 240:
            stmts += unit_statements(b)
    keys = {(s_["currency"], s_["scale"]) for s_ in stmts}
    if len(keys) > 1:
        tunit = {"state": "UNIT_CONFLICT", "scope": "TABLE", "statements": stmts}
    elif keys:
        cur, sc = next(iter(keys)); tunit = {"state": "SCOPED", "scope": "TABLE", "currency": cur, "scale": sc, "statement": stmts[0]["text"]}
    else:
        dk = {(s_["currency"], s_["scale"]) for s_ in doc_stmts}
        if len(dk) == 1:
            cur, sc = next(iter(dk)); tunit = {"state": "SCOPED", "scope": "DOCUMENT", "currency": cur, "scale": sc, "statement": doc_stmts[0]["text"]}
        else:
            tunit = {"state": "UNIT_ABSTAINED", "scope": None, "reason": "SEVERAL_DOCUMENT_STATEMENTS" if len(dk) > 1 else "NO_STATEMENT_COVERS_THIS_TABLE"}
    out["unit"] = tunit; out["header_rows"] = header_end; out["n_cols"] = n
    for r in range(header_end, len(rows)):
        cells = by_row[r]; texts = [(_clean(cell.text), cell, c) for cell, c in cells]
        ne = [x for x in texts if x[0]]
        if not ne:
            continue
        label = ne[0][0]; rest = ne[1:]; label_col = ne[0][2]
        if parse_number(label)["state"] == "VALUE" and not _YEAR.match(label) and not _YEAR_MARKED.match(label):
            label, rest, label_col = "", ne, -1
        values = []
        for idx, (tx, cell, c) in enumerate(rest):
            pn = parse_number(tx)
            if pn["state"] == "VALUE" and TS.has_suspicious("".join(cell.text)):   # an invisible character removed by cleaning: not the same token
                pn = {"state": "REFUSED_CHARACTERS", "raw": "".join(cell.text), "detail": TS.disclose("".join(cell.text))["positions"][:8]}
            if pn["state"] in ("NOT_NUMERIC", "EMPTY") or _FRAG.match(tx):
                continue
            if pn["state"] == "VALUE":                                     # a sign or currency in the cells right beside the number belongs to it
                lhs = rest[idx - 1][0] if idx else ""; rhs = rest[idx + 1][0] if idx + 1 < len(rest) else ""
                if not (pn["negative"]) and "(" in lhs and _FRAG.match(lhs) and ")" in rhs and _FRAG.match(rhs):
                    pn = pn | {"negative": True, "value": str(-Decimal(pn["value"])), "raw": f"{lhs} {tx} {rhs}"}
                if pn.get("currency_symbol") is None and lhs and _FRAG.match(lhs):
                    left = lhs + (rest[idx - 2][0] if idx >= 2 and _FRAG.match(rest[idx - 2][0]) else "")
                    sym = next((s_ for s_ in ("US$", "C$", "$", "€", "£") if s_ in left), None)
                    if sym:
                        pn = pn | {"currency_symbol": sym}
                if rhs and _FRAG.match(rhs) and "%" in rhs:
                    pn = pn | {"percent": True}
            hp = head_text(c); hdr = " ".join(hp); per = parse_period(hdr); fn = _clean(cell.sup) or None
            role = "NOTE_REFERENCE" if re.fullmatch(r"(?i)notes?", hp[-1] if hp else "") else "VALUE"
            unit = dict(tunit)
            row_state = None
            if _ROW_SHARES.search(label):
                unit = {"state": "SCOPED", "scope": "ROW", "currency": None, "scale": 1, "unit": "shares", "statement": label}
            elif _ROW_PER_SHARE.search(label):
                unit = {"state": "SCOPED", "scope": "ROW", "currency": tunit.get("currency"), "scale": 1, "unit": "per_share", "statement": label}
            elif pn.get("percent") or _ROW_PCT.search(label):
                unit = {"state": "SCOPED", "scope": "ROW", "currency": None, "scale": 1, "unit": "percent", "statement": label}
            else:
                rs_ = unit_statements(label)
                if rs_:
                    unit = {"state": "SCOPED", "scope": "ROW", "currency": rs_[0]["currency"] if rs_[0]["currency"] else tunit.get("currency"), "scale": rs_[0]["scale"], "statement": rs_[0]["text"]}
            values.append({"row": r, "col": c, "parsed": pn, "role": role, "headers": hp, "header_status": "HEADERS_ABOVE_COLUMN" if hp else "NO_HEADER_ABOVE_COLUMN", "period": per, "unit": unit, "footnote": fn, "ix": [f["seq"] for f in cell.ix]})
        row_text = " ".join(x[0] for x in ne)
        full_text = " ".join((_clean(c_.text) + " " + _clean(c_.sup)).strip() for c_, _x in cells if _clean(c_.text) or _clean(c_.sup))
        out["rows"].append({"row": r, "label": label, "text": row_text, "text_with_markers": full_text, "values": values, "footnotes": [_clean(cell.sup) for cell, _c in cells if _clean(cell.sup)]})
    return out


def extract(raw: bytes) -> dict:
    """Parse one archived HTML document in the protected (operating-system confined) reader (R03-48 wp, A15.06). The confined worker
    runs _extract_local() below; this process only receives its validated result. Raises IsolationRefusal (nothing parsed here)
    when the protected reader is unavailable: there is no in-process fallback."""
    from v9.delta import isolation
    return isolation.html_tables(raw)


def _extract_local(raw: bytes) -> dict:
    """The parser itself (unchanged from R03-47 extract()). Called ONLY inside the confined worker (iso_worker.py) and by the tests
    that compare it with the isolated result. Never raises on malformed markup: a bad table abstains with a reason."""
    sha = hashlib.sha256(raw).hexdigest()
    if len(raw) > MAX_DOC_BYTES:
        return {"parser": METHOD, "doc_sha256": sha, "status": "DOCUMENT_TOO_LARGE", "tables": [], "contexts": {}, "units": {}, "facts": []}
    p = _Parser()
    try:
        p.feed(raw.decode("utf-8", "replace")); p.close()
    except (AssertionError, ValueError, RecursionError) as exc:
        return {"parser": METHOD, "doc_sha256": sha, "status": "PARSE_ERROR", "reason": type(exc).__name__, "tables": [], "contexts": {}, "units": {}, "facts": []}
    p._flush()
    if p.overflow:
        return {"parser": METHOD, "doc_sha256": sha, "status": p.overflow, "tables": [], "contexts": {}, "units": {}, "facts": []}
    if p.t is not None:
        p.t["bad"] = "UNCLOSED_TABLE"; p.tables.append(p.t); p.t = None
    doc_stmts = [s_ for b in p.blocks for s_ in unit_statements(b["text"]) if len(b["text"]) <= 400]
    tables = [_build_table(i, t, doc_stmts) for i, t in enumerate(p.tables)]
    for f in p.facts:
        f["text"] = _clean(f["text"])
    return {"parser": METHOD, "doc_sha256": sha, "status": "PARSED", "tables": tables, "contexts": p.contexts, "units": p.units, "facts": p.facts, "doc_unit_statements": doc_stmts, "text": " ".join(b["text"] for b in p.blocks)[:400000]}


def cell_locator(doc: dict, tbl: dict, v: dict) -> dict:
    return {"kind": "TABLE_CELL", "parser": METHOD, "doc_sha256": doc["doc_sha256"], "table": tbl["index"], "row": v["row"], "col": v["col"]}


def find_rows(doc: dict, label: str, *, exact: bool = False) -> list:
    """Rows whose label contains (or equals) `label`, across tables that did not abstain. Several matches are returned, never one chosen."""
    low = label.lower(); out = []
    for t in doc["tables"]:
        if t["status"] != "OK":
            continue
        for row in t["rows"]:
            ll = row["label"].lower()
            if (ll == low) if exact else (low in ll):
                out.append((t, row))
    return out


def _squeeze(s: str) -> str:
    return re.sub(r"[\s\u200b]+", "", s)


def match_quote(doc: dict, quote: str) -> list:
    """Table rows holding a quotation, comparing the row's own cells in order with all whitespace removed. A locator-only comparison: the
    stored quotation itself is not altered. A quotation spanning several rows returns each of them."""
    q = _squeeze(quote); out = []
    if not q:
        return out
    for t in doc["tables"]:
        if t["status"] != "OK":
            continue
        for row in t["rows"]:
            hit = False
            for candidate in (row["text"], row.get("text_with_markers") or ""):
                rt = _squeeze(candidate)
                hit = hit or bool(rt) and (rt == q or q in rt or (len(rt) >= 6 and bool(row["values"]) and rt in q))
            if hit:
                out.append((t, row))
    return out
