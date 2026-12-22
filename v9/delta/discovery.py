"""Exhibit discovery that does not depend on file names.

The earlier search matched exhibit FILE NAMES (ex-4…) and missed CIFR's indentures, which are named like
'dp237330_0401.htm'. Exhibits are identified here by the filing index's TYPE column (EX-4.1, EX-10.2, …) and by the
links in an annual or quarterly report's exhibit index (documents incorporated by reference from other accessions).
Every attempt ends in one explicit status — never a silent "not filed":
  RETRIEVED                               document fetched (bytes + sha256 + retrieval time recorded)
  NOT_RETRIEVED                           known (listed or linked) but not fetched within the budget
  ACCESS_FAILED                           a request failed (HTTP / network); says nothing about existence
  REFERENCED_DOCUMENT_UNAVAILABLE         a report references a document but gives no retrievable link
  TERM_NOT_FOUND_IN_REVIEWED_DOCUMENTS    the term was searched in the documents actually reviewed (listed) and not found
Deduplication is by (accession, document) and by content sha256."""
from __future__ import annotations

import html as _html
import re

STATUSES = ("RETRIEVED", "NOT_RETRIEVED", "ACCESS_FAILED", "REFERENCED_DOCUMENT_UNAVAILABLE", "TERM_NOT_FOUND_IN_REVIEWED_DOCUMENTS")
ARCHIVE = re.compile(r"https?://www\.sec\.gov/Archives/edgar/data/(\d+)/(\d{18})/([^\"#?\s]+)")


def _cells(row: str) -> list[str]:
    return [_html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)]


def parse_filing_index(index_html: str) -> list[dict]:
    """Rows of an EDGAR '<accession>-index.htm' document table: seq, description, document, type, size."""
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", index_html, re.S | re.I):
        c = _cells(row)
        if len(c) >= 4 and c[2] and c[3]:
            doc = c[2].split()[0]
            out.append({"seq": c[0], "description": c[1], "document": doc, "type": c[3], "size": c[4] if len(c) > 4 else None})
    return out


def exhibits(index_html: str, want=r"^EX-(4|10)(\.|$)") -> list[dict]:
    return [r for r in parse_filing_index(index_html) if re.match(want, r["type"])]


def report_exhibit_links(report_html: str) -> list[dict]:
    """Links from a report's exhibit index to archived documents (incorporated by reference), with their link text."""
    out, seen = [], set()
    for href, text in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', report_html, re.S | re.I):
        m = ARCHIVE.match(href)
        if not m:
            continue
        key = (m.group(2), m.group(3))
        if key in seen:
            continue
        seen.add(key)
        out.append({"cik": m.group(1), "accession": f"{m.group(2)[:10]}-{m.group(2)[10:12]}-{m.group(2)[12:]}", "document": m.group(3), "url": href,
                    "text": re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", text))).strip()})
    return out


def index_url(cik: int | str, accession: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{accession}-index.htm"


def doc_url(cik: int | str, accession: str, document: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{document}"


def discover(cik, filings: list[dict], fetch, *, want=r"^EX-(4|10)(\.|$)", match=None, budget: int = 40, follow_reports=("10-K", "10-Q")) -> dict:
    """filings: rows from v9.delta.sec.filings(). fetch(url) -> {'body','sha256','retrieved_at'} or raises.
    `match`: optional regex on description/link text to fetch only relevant exhibits (e.g. 'Indenture'). Returns
    {'documents': [...one record per (accession, document) with a status...], 'requests': n}."""
    docs: dict = {}; by_sha: dict = {}; n = 0
    def note(acc, doc, **kw):
        k = (acc, doc); docs.setdefault(k, {"accession": acc, "document": doc, "status": "NOT_RETRIEVED"}).update(kw)
        return docs[k]
    def get(url):
        nonlocal n
        n += 1
        return fetch(url)
    for f in filings:
        if n >= budget:
            break
        try:
            idx = get(index_url(cik, f["accession"]))["body"].decode("utf-8", "replace")
        except Exception as exc:                                           # noqa: BLE001
            note(f["accession"], "(index)", status="ACCESS_FAILED", error=str(exc)[:200], form=f["form"]); continue
        for e in exhibits(idx, want):
            note(f["accession"], e["document"], type=e["type"], description=e["description"], form=f["form"], filing_date=f["filing_date"], url=doc_url(cik, f["accession"], e["document"]))
        if f["form"] in follow_reports:
            prim = f.get("primary_document")
            if prim and n < budget:
                try:
                    body = get(doc_url(cik, f["accession"], prim))["body"].decode("utf-8", "replace")
                    for l in report_exhibit_links(body):
                        note(l["accession"], l["document"], type="(incorporated by reference)", description=l["text"], referenced_by=f["accession"], url=l["url"])
                except Exception as exc:                                   # noqa: BLE001
                    note(f["accession"], prim, status="ACCESS_FAILED", error=str(exc)[:200])
    for (acc, doc), d in sorted(docs.items()):
        if d["status"] != "NOT_RETRIEVED" or not d.get("url") or n >= budget:
            continue
        if match and not re.search(match, d.get("description", ""), re.I):
            continue
        try:
            r = get(d["url"])
        except Exception as exc:                                           # noqa: BLE001
            d.update(status="ACCESS_FAILED", error=str(exc)[:200]); continue
        if r["sha256"] in by_sha:
            d.update(status="RETRIEVED", duplicate_of=by_sha[r["sha256"]], sha256=r["sha256"], retrieved_at=r["retrieved_at"]); continue
        by_sha[r["sha256"]] = f"{acc}/{doc}"; d.update(status="RETRIEVED", sha256=r["sha256"], retrieved_at=r["retrieved_at"], bytes=len(r["body"]), body=r["body"])
    return {"documents": list(docs.values()), "requests": n}


def term_search(documents: list[dict], pattern: str) -> dict:
    """Search retrieved documents only. A miss is TERM_NOT_FOUND_IN_REVIEWED_DOCUMENTS listing what was reviewed — not 'does not exist'."""
    reviewed = [d for d in documents if d.get("status") == "RETRIEVED" and d.get("body")]
    hits = []
    for d in reviewed:
        t = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", d["body"].decode("utf-8", "replace"))))
        for m in list(re.finditer(pattern, t, re.I))[:3]:
            hits.append({"accession": d["accession"], "document": d["document"], "context": t[max(0, m.start() - 150): m.end() + 250]})
    return {"status": "FOUND" if hits else "TERM_NOT_FOUND_IN_REVIEWED_DOCUMENTS", "hits": hits, "reviewed": [f"{d['accession']}/{d['document']}" for d in reviewed]}
