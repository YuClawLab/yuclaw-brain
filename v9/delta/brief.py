"""Customer brief renderer. One brief document (dict) -> HTML (EN/FR), Markdown and a formula-free workbook.
Order: status banner, conclusion, financial implications, sections (tables), downloads, sources, limitations; internal
identifiers (fact ids, accessions, file paths) appear only in the collapsed 'evidence details' part. Every value keeps its
review state; a draft is never presented as approved."""
from __future__ import annotations

import html
import io
import re

from openpyxl import Workbook

SCHEMA = "yuclaw.delta.customer-brief/1"
LABELS = {"en": {"status": "Status", "conclusion": "Conclusion", "implications": "Financial implications", "downloads": "Downloads", "sources": "Sources", "limits": "Limitations",
                 "details": "Evidence details (for reviewers)", "pending": "pending owner review", "as_of": "As of", "lang": "Français"},
          "fr": {"status": "Statut", "conclusion": "Conclusion", "implications": "Incidences financières", "downloads": "Téléchargements", "sources": "Sources", "limits": "Limites",
                 "details": "Détail des preuves (pour les réviseurs)", "pending": "en attente de revue par le propriétaire", "as_of": "Au", "lang": "English"}}
_ID = re.compile(r"(fact:|sec:|obl:|prop:|rev:|/home/|/tmp/|\b\d{10}-\d{2}-\d{6}\b)")


_NUM = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?![\w-])")


def fr_numbers(text: str) -> str:
    """French number style for display: 1,391.7 -> 1 391,7 (narrow no-break space); dates and identifiers are untouched."""
    def rep(m):
        whole, frac = m.group(1).replace(",", "\u202f"), m.group(2) or ""
        return whole + ("," + frac[1:] if frac else "")
    return _NUM.sub(rep, text)


def L(v, lang):
    out = (v.get(lang) or v.get("en")) if isinstance(v, dict) else v
    if lang == "fr" and isinstance(out, str):
        return fr_numbers(out)
    if lang == "fr" and isinstance(out, list):
        return [fr_numbers(x) if isinstance(x, str) else x for x in out]
    return out


def safe_href(u):
    from v9.delta.textsafe import safe_href as _sh
    return _sh(u)


def esc(v) -> str:
    """Display escaping with suspicious characters made visible (textsafe.reveal)."""
    from v9.delta.textsafe import reveal
    return html.escape(reveal("" if v is None else str(v)), quote=True)


def esc_exact(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def check(doc: dict) -> list[str]:
    """Customer-facing parts must not carry internal identifiers or paths; every number row must carry a status."""
    problems = []
    for lang in ("en", "fr"):
        texts = [L(doc["title"], lang), *L(doc["conclusion"], lang), *(L(x, lang) for x in L(doc["limitations"], lang))]
        for row in doc["implications"]:
            texts += [L(row["item"], lang), str(row["value"]), L(row.get("note", ""), lang)]
        for s in doc["sections"]:
            texts += [L(s["title"], lang), L(s.get("intro", ""), lang)] + [str(L(c, lang)) for r in s["table"]["rows"] for c in r]
        for tx in texts:
            if tx and _ID.search(str(tx)):
                problems.append(f"internal identifier in customer view ({lang}): {str(tx)[:80]}")
    for row in doc["implications"]:
        if not row.get("basis"):
            problems.append(f"implication without basis/status: {L(row['item'], 'en')}")
    if "DRAFT" not in L(doc["status"], "en").upper():
        problems.append("status banner must say DRAFT until owner review is complete")
    return problems


def render_html(doc: dict, lang: str = "en", download_href=lambda name: name) -> str:
    t = LABELS[lang]; other = "fr" if lang == "en" else "en"
    out = [f"<article class='brief' lang='{lang}'><p class='banner'><b>{esc(t['status'])}:</b> {esc(L(doc['status'], lang))} · {esc(t['as_of'])} {esc(doc['as_of'])} · <a href='?lang={other}'>{esc(t['lang'])}</a></p>",
           f"<h1>{esc(L(doc['title'], lang))}</h1>", f"<h2>{esc(t['conclusion'])}</h2><ul class='conclusion'>" + "".join(f"<li>{esc(x)}</li>" for x in L(doc["conclusion"], lang)) + "</ul>",
           f"<h2>{esc(t['implications'])}</h2><table><tr><th></th><th></th><th></th></tr>" + "".join(
               f"<tr><td>{esc(L(r['item'], lang))}</td><td class='num'>{esc(L(r['value'], lang))}</td><td class='mut'>{esc(L(r.get('note', ''), lang))} <span class='tag'>{esc(L(r['basis'], lang))}</span></td></tr>" for r in doc["implications"]) + "</table>"]
    for s in doc["sections"]:
        cols = L(s["table"]["columns"], lang)
        out.append(f"<h2>{esc(L(s['title'], lang))}</h2>" + (f"<p>{esc(L(s.get('intro', ''), lang))}</p>" if s.get("intro") else "") +
                   "<table><tr>" + "".join(f"<th>{esc(c)}</th>" for c in cols) + "</tr>" + "".join("<tr>" + "".join(f"<td>{esc(L(c, lang))}</td>" for c in r) + "</tr>" for r in s["table"]["rows"]) + "</table>" +
                   (f"<p class='mut'>{esc(L(s.get('note', ''), lang))}</p>" if s.get("note") else ""))
    out.append(f"<h2>{esc(t['downloads'])}</h2><ul>" + "".join(f"<li><a href='{esc(download_href(d['name']))}'>{esc(L(d['label'], lang))}</a> <span class='mut'>({esc(d.get('kind', ''))})</span></li>" for d in doc["downloads"]) + "</ul>")
    out.append(f"<h2>{esc(t['sources'])}</h2><ul>" + "".join(f"<li><a href='{esc(safe_href(s['url']))}' rel='noreferrer'>{esc(L(s['label'], lang))}</a> <span class='mut'>{esc(s.get('date', ''))}</span></li>" for s in doc["sources"]) + "</ul>")
    out.append(f"<h2>{esc(t['limits'])}</h2><ul>" + "".join(f"<li>{esc(L(x, lang))}</li>" for x in L(doc["limitations"], lang)) + "</ul>")
    out.append(f"<details><summary>{esc(t['details'])}</summary><table>" + "".join(
        f"<tr><td>{esc(e['what'])}</td><td class='num'>{esc(e['value'])} {esc(e.get('unit', ''))}</td><td>{esc(e['status'])}</td><td class='mut'>{esc(e['id'])}</td><td class='w mut'>“{esc(e.get('passage', ''))}”</td></tr>" for e in doc["evidence"]) + "</table></details></article>")
    return "".join(out)


def render_markdown(doc: dict, lang: str = "en") -> str:
    t = LABELS[lang]; m = [f"# {L(doc['title'], lang)}", "", f"**{t['status']}:** {L(doc['status'], lang)} · {t['as_of']} {doc['as_of']}", "", f"## {t['conclusion']}"] + [f"- {x}" for x in L(doc["conclusion"], lang)]
    m += ["", f"## {t['implications']}", "", "| | | |", "|---|---:|---|"] + [f"| {L(r['item'], lang)} | {L(r['value'], lang)} | {L(r.get('note', ''), lang)} ({L(r['basis'], lang)}) |" for r in doc["implications"]]
    for s in doc["sections"]:
        cols = L(s["table"]["columns"], lang)
        m += ["", f"## {L(s['title'], lang)}", ""] + ([L(s["intro"], lang), ""] if s.get("intro") else []) + ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] + ["| " + " | ".join(str(L(c, lang)) for c in r) + " |" for r in s["table"]["rows"]]
        if s.get("note"):
            m += ["", f"_{L(s['note'], lang)}_"]
    m += ["", f"## {t['sources']}"] + [f"- [{L(s['label'], lang)}]({s['url']}) {s.get('date', '')}" for s in doc["sources"]]
    m += ["", f"## {t['limits']}"] + [f"- {L(x, lang)}" for x in L(doc["limitations"], lang)]
    m += ["", f"## {t['details']}", "", "| What | Value | Status | Reference | Passage |", "|---|---:|---|---|---|"] + [f"| {e['what']} | {e['value']} {e.get('unit', '')} | {e['status']} | `{e['id']}` | {str(e.get('passage', ''))[:160]} |" for e in doc["evidence"]]
    return "\n".join(m) + "\n"


def render_xlsx(doc: dict, lang: str = "en") -> bytes:
    from v9.delta.export import _put
    t = LABELS[lang]; wb = Workbook(); ws = wb.active; ws.title = "Summary"
    rows = [(t["status"], L(doc["status"], lang)), (t["as_of"], doc["as_of"]), ("", "")] + [(t["conclusion"], x) for x in L(doc["conclusion"], lang)] + [("", "")] + [(L(r["item"], lang), L(r["value"], lang), L(r.get("note", ""), lang), L(r["basis"], lang)) for r in doc["implications"]]
    for i, r in enumerate(rows, 1):
        for j, v in enumerate(r, 1):
            _put(ws, i, j, v)
    for s in doc["sections"]:
        sh = wb.create_sheet(str(s.get("sheet") or L(s["title"], lang))[:31])
        for j, c in enumerate(L(s["table"]["columns"], lang), 1):
            _put(sh, 1, j, c)
        for i, r in enumerate(s["table"]["rows"], 2):
            for j, v in enumerate(r, 1):
                _put(sh, i, j, L(v, lang) if isinstance(v, dict) else v)
        if s.get("note"):
            _put(sh, len(s["table"]["rows"]) + 3, 1, L(s["note"], lang))
    src = wb.create_sheet("Sources")
    for i, s in enumerate(doc["sources"], 1):
        _put(src, i, 1, L(s["label"], lang)); _put(src, i, 2, s["url"]); _put(src, i, 3, s.get("date", ""))
    ev = wb.create_sheet("Evidence")
    for j, c in enumerate(("what", "value", "unit", "status", "reference", "passage"), 1):
        _put(ev, 1, j, c)
    for i, e in enumerate(doc["evidence"], 2):
        for j, v in enumerate((e["what"], e["value"], e.get("unit", ""), e["status"], e["id"], e.get("passage", "")), 1):
            _put(ev, i, j, v)
    lim = wb.create_sheet("Limitations")
    for i, x in enumerate(L(doc["limitations"], lang), 1):
        _put(lim, i, 1, L(x, lang))
    _put(lim, len(L(doc["limitations"], lang)) + 2, 1, "Formula calculation support: NONE — every value is a literal.")
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()
