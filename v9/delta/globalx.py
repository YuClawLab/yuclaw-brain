"""Inert parsing of SAVED Global X Canada product pages (R03-5 source packet). Bytes in, typed fields out.

Nothing is fetched and nothing embedded is executed: script/style/template/noscript contents are dropped by the HTML
tokenizer, images and links are never followed, and the parser treats page text as data, never as instructions.
Every returned value carries the verbatim page lines it came from (`quote`) and its own "As at" date when the page
gives one. Fee components (management fee, MER, TER, swap fee) are returned separately and never summed; the caller
decides what may be compared. Top-holdings tables are partial (top 10) and are returned with their own date and title,
so a fund's direct holdings and the sponsor's 'underlying' table stay distinct."""
from __future__ import annotations

import datetime
import html.parser
import re

from v9.delta.contracts import DeltaRefusal

_DROP = ("script", "style", "noscript", "template", "svg")
_BLOCK = ("br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4", "h5", "td", "th", "section", "span", "a", "dt", "dd")
_MON = {m: i for i, m in enumerate(("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"), 1)}
_DEFS = ("Management expense ratio (", "The trading expense ratio", "The value of all assets", "The ETF’s aggregate", "The ETF's aggregate", "Counterparty Exposure represents",
         "The LEI is", "The yield an investor", "The average percentage", "The portfolio’s weighted", "The annualized portfolio", "Sum of the 3-month", "*")
_SECT_DATED = ("last_distribution", "trailing_yield_12m", "record_date", "nav", "closing_price", "premium_discount_percent", "outstanding_shares", "distribution_frequency")
_DATE = re.compile(r"^(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (\d{4})$")


class _P(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.skip = 0; self.out = []

    def handle_starttag(self, t, a):
        if t in _DROP:
            self.skip += 1
        elif t in _BLOCK:
            self.out.append("\n")

    def handle_endtag(self, t):
        if t in _DROP and self.skip:
            self.skip -= 1
        elif t in _BLOCK:
            self.out.append("\n")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)


def lines(raw: bytes) -> list[str]:
    p = _P(); p.feed(raw.decode("utf-8", "replace")); p.close()
    return [re.sub(r"[ \t\xa0​]+", " ", l).strip() for l in "".join(p.out).split("\n") if l.strip()]


def iso(s: str) -> str:
    m = _DATE.match(s.strip())
    if not m:
        raise DeltaRefusal("GLOBALX", f"not a page date: {s!r}")
    return datetime.date(int(m.group(3)), _MON[m.group(1)], int(m.group(2))).isoformat()


def _as_at(L, i, span=4):
    for j in range(i, min(i + span, len(L))):
        if L[j].startswith("As at "):
            return iso(L[j][6:]), L[j]
    return None, None


def _pct(s):
    m = re.fullmatch(r"(Up to )?(-?\d+(?:\.\d+)?)%", s)
    return (m.group(2), bool(m.group(1))) if m else (None, False)


def _section(L, start_label, end_label):
    try:
        i = L.index(start_label)
    except ValueError:
        raise DeltaRefusal("GLOBALX", f"section {start_label!r} not found")
    j = L.index(end_label, i) if end_label in L[i:] else len(L)
    return i, j


def product(raw: bytes) -> dict:
    """Name, ticker and the Fund Details / Distribution Metrics / Price and NAV fields, each with its verbatim quote."""
    L = lines(raw); title = L[0]
    i, j = _section(L, "Fund Details", "Annualized Performance (%)")
    F = L[i:j]; out = {"title": title, "fields": {}}
    labels = {"Ticker": "ticker", "CUSIP": "cusip", "Inception Date": "inception", "Net Assets": "net_assets", "Exchange": "exchange", "Investment Manager": "manager",
              "Benchmark": "benchmark", "Management Fee": "management_fee", "Management Expense Ratio": "mer", "Trading Expense Ratio": "ter", "Swap Fee": "swap_fee",
              "Counterparty Exposure": "counterparty_exposure", "Currency": "currency", "Currency Hedging": "currency_hedging", "LEI": "lei",
              "Distribution Frequency": "distribution_frequency", "Most Recent Distributions per Unit": "last_distribution", "12-Month Trailing Yield": "trailing_yield_12m",
              "Record Date": "record_date", "NAV / Unit": "nav", "Closing Price": "closing_price", "Premium Discount Percentage": "premium_discount_percent",
              "Outstanding Shares": "outstanding_shares"}
    sect = None; sect_date = {}
    for k, l in enumerate(F):
        if l in ("Distribution Metrics", "Price and NAV", "Portfolio Investment Metrics"):
            sect = l; sect_date[l] = _as_at(F, k + 1, 2)
            continue
        key = labels.get(l)
        if not key or key in out["fields"]:
            continue
        rest = F[k + 1:k + 5]
        # skip a definition sentence printed between the label and its value (known sponsor glossary openings)
        vals = [r for r in rest if not r.startswith(_DEFS)]
        v = vals[0] if vals else None
        note = vals[1] if len(vals) > 1 and vals[1].startswith("(") else None
        nxt = vals[2 if note else 1] if len(vals) > (2 if note else 1) else ""
        d, dq = (iso(nxt[6:]), nxt) if nxt.startswith("As at ") else (None, None)          # the value's own date sits directly after it
        if d is None and sect in sect_date and sect_date[sect][0] and key in _SECT_DATED:
            d, dq = sect_date[sect]
        q = " ".join(x for x in (l, v, note, dq) if x)
        f = {"value": v, "quote": q}
        if d:
            f["as_at"] = d
        if note:
            f["note"] = note
        p, cap = _pct(v or "")
        if p is not None:
            f["percent"] = p
            if cap:
                f["maximum_only"] = True
        if key in ("net_assets",):
            f["scope_note"] = next((r for r in F[k + 1:k + 3] if "Includes all classes" in r), None)
        out["fields"][key] = f
    for need in ("ticker", "cusip", "exchange", "currency", "management_fee", "mer", "ter"):
        if need not in out["fields"]:
            raise DeltaRefusal("GLOBALX", f"{title[:40]}: field {need} missing")
    return out


def top_table(raw: bytes, heading: str) -> dict | None:
    """A dated 'Top Holdings'-style table (name, weight %). Partial by construction; never rescaled."""
    L = lines(raw)
    if heading not in L:
        return None
    i = L.index(heading); d, dq = _as_at(L, i + 1, 2); rows = []; k = i + 2
    while k + 1 < len(L):
        a = L[k]
        if a in ("Security Name", "Weight"):
            k += 1; continue
        if a.startswith("Holdings are subject to change") or a.startswith("Top ") or a.startswith("The ETF holds") or a in ("Education", "Distributions"):
            break
        p, _ = _pct(L[k + 1])
        if p is None:
            raise DeltaRefusal("GLOBALX", f"{heading}: row {a!r} has no weight")
        rows.append({"name": a, "weight": p}); k += 2
    tail = L[k] if k < len(L) else ""
    return {"heading": heading, "as_of": d, "quote_date": dq, "rows": rows, "end_note": tail if tail.startswith("The ETF holds") else None}


def allocation(raw: bytes, heading: str) -> dict | None:
    L = lines(raw)
    if heading not in L:
        return None
    i = L.index(heading); d, _ = _as_at(L, i + 1, 2); rows = []; k = i + 2
    while k + 1 < len(L) and not L[k].startswith("Holdings are subject"):
        if L[k] in ("Category", "Weight"):
            k += 1; continue
        p, _ = _pct(L[k + 1]); rows.append({"category": L[k], "weight": p}); k += 2
    return {"heading": heading, "as_of": d, "rows": rows}


def distributions(raw: bytes) -> list[dict]:
    """Rows of the sponsor's distribution history table, as published (amount per unit, type, period)."""
    L = lines(raw); hdr = ["Ex-Dividend Date", "Record Date", "Payment Date", "Payment Amount", "Type", "Distribution Period"]; out = []; k = 0
    while k < len(L):
        if L[k:k + 6] == hdr:
            k += 6
            while k + 5 < len(L) and _DATE.match(L[k]):
                r = L[k:k + 6]
                out.append({"ex_date": iso(r[0]), "record_date": iso(r[1]), "payment_date": iso(r[2]), "amount_per_unit": r[3], "type": r[4], "period": r[5], "quote": " ".join(r)})
                k += 6
            continue
        k += 1
    seen = set(); uniq = []
    for r in out:
        if r["ex_date"] not in seen:
            seen.add(r["ex_date"]); uniq.append(r)
    return uniq


def performance(raw: bytes) -> dict:
    """The sponsor's 'Annualized Performance (%)' table: periods, fund row and (if shown) index row, with its date."""
    L = lines(raw); i = L.index("Annualized Performance (%)"); d, dq = _as_at(L, i + 1, 2)
    k = L.index("dates", i) + 1; per = []
    while L[k] not in ("Since Inception*",):
        per.append(L[k]); k += 1
    per.append("Since Inception"); k += 1
    rows = []
    while not L[k].startswith("*Fund performance"):
        name = L[k]; vals = L[k + 1:k + 1 + len(per)]; rows.append({"name": name, "values": dict(zip(per, vals))}); k += 1 + len(per)
    return {"as_of": d, "quote_date": dq, "periods": per, "rows": rows, "note": L[k]}
