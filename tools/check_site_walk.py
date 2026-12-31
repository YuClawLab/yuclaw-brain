#!/usr/bin/env python3
"""
Stranger-walk integrity gate (2026-07-23) — the site as a first-time visitor.

Crawls from docs/index.html through every internal link and asserts, for every
top-level docs/*.html page:

  1. REACHABLE  — from index.html within 3 clicks (BFS over internal links).
  2. HEADER     — carries the shared site header: the logo→home link
                  (<a href="index.html"> wrapping the wordmark) + nav chips.
  3. FRESHNESS  — a machine-readable freshness stamp (built/generated/as of/
                  data through + date) OR an explicit <!-- static-page -->
                  marker.
  4. LINKS      — every internal href resolves to a real file, and every
                  #anchor (same-page or cross-page) resolves to a real id.
  5. DISCLAIMER — the research-only disclaimer appears on the page.
  6. NO PLACEHOLDERS — no "[COUNSEL" / "[TODO" / "[DRAFT" / "[PLACEHOLDER"
                  string anywhere in rendered public HTML (top-level pages
                  AND all why/ pages). Draft/pending copy must stay in
                  source or preview, never in a served page
                  (MICRO 2026-08-31A).
  7. VALIDATION-LAB N — the forward-OOS n in the header status card and
                  the "Not proven" list's forward-alpha n are the same
                  number (both must render from the one computed value).

Scope: docs/*.html top level only. docs/preview/ is EXCLUDED BY DESIGN —
previews are unlinked staged pages; linking one from a public page will fail
gate 4's inverse check below (no public page may link into preview/).

SOURCE_DOCS: print sources for shipped documents (not site pages) — exempt
from REACHABLE and HEADER, still checked for FRESHNESS/LINKS/DISCLAIMER.

Exit 0 = green; exit 1 = findings (printed one per line). Runs in the daily
chain as a hard gate.
"""
from __future__ import annotations

import re
import sys
from collections import deque
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
MAX_CLICKS = 3

SOURCE_DOCS = {"YUCLAW_User_Guide_v5.1_source.html",     # print source (EN PDF)
               "YUCLAW_Guide_Utilisateur_v5.1_FR_source.html"}  # print source (FR PDF)

RE_SCRIPT = re.compile(r"<script\b.*?</script>", re.S | re.I)
RE_PLACEHOLDER = re.compile(r"\[[A-Z][A-Z0-9 /—-]{2,}PLACEHOLDER[^\]]*\]|\bLOREM IPSUM\b|\bTBD\b|\bTODO:", re.I)
RE_HREF = re.compile(r'href=[\'"]([^\'"]+)[\'"]')
RE_ID = re.compile(r'id=[\'"]([^\'"]+)[\'"]')
RE_LOGO = re.compile(r'<a href="index\.html"[^>]*>\s*<span[^>]*>YU', re.S)
# The v11 wordmark links the symbol, name and version back to the home page.
RE_SYMBOL_HOME = re.compile(
    r'<a class="yc-word" href="index\.html"[^>]*>\s*<img class="yc-symbol"[^>]*'
    r'src="yuclaw-human-trace-symbol-transparent\.png"[^>]*>YU<b>CLAW</b>')
PRODUCT_PAGES = {"security.html", "yuclaw-pqc-aj4.html"}


def product_findings(name, text):
    errors = []
    header = re.search(r'<header\b[^>]*>(.*?)</header>', text, re.S)
    nav = header.group(1) if header else ""
    for url, label in (("index.html", "Financial AI"), ("security.html#guard", "Resident Guard"),
                       ("security.html#pqc", "YuClaw PQC")):
        if not re.search(r'<a href="' + re.escape(url) + r'"[^>]*>(?:<svg\b.*?</svg>)?' + re.escape(label) + r'</a>', nav, re.S):
            errors.append(f"{name}: missing product navigation to {label}")
    if STATIC_MARK not in text:
        errors.append(f"{name}: missing static product page marker")
    body = RE_SCRIPT.sub("", text)
    if not all(term in body.lower() for term in ("evaluation", "independent", "audit", "fips 140-3")):
        errors.append(f"{name}: missing evaluation, audit or validation disclosure")
    return errors


RE_STAMP = re.compile(r'(built|generated|as of|data through)\s*:?\s*20\d\d-',
                      re.I)
# Standard freshness stamp (clean-header order, 2026-08-07): the header
# carries ZERO stamps. Every page carries EXACTLY ONE stamp anywhere on
# the page — either its own in-content freshness box (<div class="fresh">,
# which counts once whatever its wording) or the shared footer stamp line
# (footer_stamp_html: 'Data through …' / 'Updated YYYY-MM-DD'); raw build
# timestamps live ONLY inside <footer class="buildinfo"> (the auditors'
# ledger cross-ref). Counting is whitespace-normalized so multi-line box
# wording counts like single-line wording. Duplicated stamps and stray
# built/generated timestamps are failures.
RE_DATA_THROUGH = re.compile(r'data through\s*:?\s*20\d\d-\d\d-\d\d', re.I)
RE_FRESH_BOX = re.compile(r'<div class="fresh"[^>]*>.*?</div>', re.S)
RE_STRIP_PHRASE = re.compile(
    r"(?:Data through \d{4}-\d{2}-\d{2}(?: \((?:last completed U\.S\. trading day|trading-day status unavailable)\))?; generated at \d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC\.)"
    r"|(?:\(last completed U\.S\. trading day[^)]*\) · regenerated (?:daily|weekly))",
    re.I)
RE_UPDATED = re.compile(r"Updated 20\d\d-\d\d-\d\d")


def _stamp_count(body: str) -> int:
    """Stamps on a page (scripts + buildinfo already stripped): each
    in-content freshness box counts once; stamp phrasing outside the
    boxes counts per match. Same definition as check_header_layout."""
    boxes = RE_FRESH_BOX.findall(body)
    rest = re.sub(r"\s+", " ", RE_FRESH_BOX.sub("", body))
    return (len(boxes) + len(RE_STRIP_PHRASE.findall(rest)) +
            len(RE_UPDATED.findall(rest)))
RE_RAW_TS = re.compile(r"\b(built|generated)\s*:?\s*20\d\d-\d\d-\d\d[ T]"
                       r"\d\d:\d\d(:\d\d)?\s*(UTC)?", re.I)
RE_BUILDINFO = re.compile(r'<footer class="buildinfo".*?</footer>', re.S)
STATIC_MARK = "<!-- static-page -->"
# English pages + the FR guide's equivalent ("Ni conseil en investissement")
DISCLAIMER_RE = re.compile(
    r'not (investment|financial) advice|ni conseil en investissement', re.I)
# Placeholder markers banned from every served page (MICRO 2026-08-31A) —
# matched case-sensitively as the literal bracket-marker convention.
PLACEHOLDER_MARKS = ("[COUNSEL", "[TODO", "[DRAFT", "[PLACEHOLDER")
RE_HDR_FWD_N = re.compile(r"EARLY · n=(\d+) periods")
RE_NOTPROVEN_FWD_N = re.compile(r"Forward alpha — n=(\d+) periods")
MIN_CHIPS = 8   # nav chips in the shared header (site_header_html)
CHIP_LABELS = ("Validation Lab", "SMH Evidence Lens", "XLK Evidence Lens", "Canada Resources",
               "Forward Tracking", "Signal Review", "Explorer", "Sectors", "GitHub", "PyPI", "Ledger",
               "Methodology", "Home")


def _internal_targets(page: Path, html: str):
    """(target_path|None, fragment|None, raw) for every internal href."""
    out = []
    for raw in RE_HREF.findall(RE_SCRIPT.sub(" ", html)):
        if raw.startswith(("http://", "https://", "mailto:", "data:")):
            continue
        path_part, _, frag = raw.partition("#")
        path_part = path_part.partition("?")[0]   # query strings resolve
        target = (page.parent / path_part).resolve() if path_part else page
        out.append((target, frag or None, raw))
    return out


def main(argv: list[str] | None = None) -> int:
    pages = sorted(p for p in DOCS.glob("*.html"))
    html = {p: p.read_text(errors="replace") for p in pages}
    ids = {p: set(RE_ID.findall(t)) for p, t in html.items()}
    findings: list[str] = []

    # ---- 1. reachability (BFS from index, ≤ MAX_CLICKS)
    index = DOCS / "index.html"
    depth = {index: 0}
    q = deque([index])
    while q:
        cur = q.popleft()
        if depth[cur] >= MAX_CLICKS:
            continue
        for target, _f, _raw in _internal_targets(cur, html.get(cur, "")):
            if target in html and target not in depth:
                depth[target] = depth[cur] + 1
                q.append(target)
    for p in pages:
        if p.name in SOURCE_DOCS:
            continue
        if p not in depth:
            findings.append(f"{p.name}: UNREACHABLE from index.html within "
                            f"{MAX_CLICKS} clicks")

    for p in pages:
        t = html[p]
        name = p.name
        # ---- 2. shared header
        if name not in SOURCE_DOCS:
            if not (RE_LOGO.search(t) or RE_SYMBOL_HOME.search(t)):
                findings.append(f"{name}: missing logo→home link in header")
            n_chips = sum(1 for c in CHIP_LABELS if c in t)
            if name in PRODUCT_PAGES:
                findings.extend(product_findings(name, t))
            elif n_chips < MIN_CHIPS:
                findings.append(f"{name}: nav chips incomplete "
                                f"({n_chips}/{len(CHIP_LABELS)} labels found)")
        # ---- 3. freshness (final form): exactly one stamp per page
        if STATIC_MARK not in t and name not in SOURCE_DOCS:
            body = RE_BUILDINFO.sub("", RE_SCRIPT.sub("", t))
            n_stamp = _stamp_count(body)
            if n_stamp == 0:
                findings.append(f"{name}: no freshness stamp (footer line "
                                f"or in-content freshness box)")
            elif n_stamp > 1:
                findings.append(f"{name}: {n_stamp} freshness "
                                f"stamps — exactly one allowed")
            for m in RE_RAW_TS.finditer(RE_STRIP_PHRASE.sub(" ", body)):
                findings.append(f"{name}: raw '{m.group(0)[:40]}' outside "
                                f"the buildinfo footer — demote it")
                break
        # ---- 4b. placeholders (QA-G2): unfinished copy never ships
        for m in RE_PLACEHOLDER.finditer(RE_SCRIPT.sub("", t)):
            findings.append(f"{name}: placeholder text '{m.group(0)[:40]}' on a public page")
            break
        # ---- 5. disclaimer
        if name not in PRODUCT_PAGES and not DISCLAIMER_RE.search(t):
            findings.append(f"{name}: disclaimer block not found")
        # ---- 6. no placeholder markers in served HTML
        for mark in PLACEHOLDER_MARKS:
            if mark in t:
                findings.append(f"{name}: placeholder marker '{mark}' in "
                                f"rendered public HTML — draft copy must "
                                f"never ship")
        # ---- 4. every internal href resolves (files + anchors)
        for target, frag, raw in _internal_targets(p, t):
            if "preview/" in raw:
                findings.append(f"{name}: links into docs/preview/ ({raw}) — "
                                f"previews are unlinked by design")
                continue
            if not target.exists():
                findings.append(f"{name}: dead link {raw}")
                continue
            if frag:
                tgt_ids = ids.get(target)
                if tgt_ids is None and target.suffix == ".html":
                    tgt_ids = set(RE_ID.findall(
                        target.read_text(errors="replace")))
                if tgt_ids is not None and frag not in tgt_ids:
                    findings.append(f"{name}: dead anchor {raw} "
                                    f"(no id='{frag}' in {target.name})")

    # ---- 6. generated Why pages (docs/why/, 79 files): pattern check.
    # Walking all 79 nightly is redundant — they share one template. We
    # pin the template hash (drift = a reviewed gate edit) and spot-walk
    # 5 random pages for the invariants every page must carry.
    WHY_TEMPLATE_PIN = "9141944e2393c20d"  # 2026-10-13: confidence-weighted anatomy, provenance and missing-input status
    why_dir = DOCS / "why"
    if why_dir.exists():
        import random
        sys.path.insert(0, str(DOCS.parent))
        from v3.web.render_why_pages import template_hash
        got = template_hash()
        if got != WHY_TEMPLATE_PIN:
            findings.append(f"why/: template hash {got} != pinned "
                            f"{WHY_TEMPLATE_PIN} — review the template "
                            f"change and update the pin in the same commit")
        why_pages = sorted(why_dir.glob("*.html"))
        if len(why_pages) < 79:
            findings.append(f"why/: only {len(why_pages)} pages (<79)")
        for p in random.sample(why_pages, min(5, len(why_pages))):
            t = p.read_text(errors="replace")
            if "not investment advice" not in t.lower():
                findings.append(f"why/{p.name}: disclaimer missing")
            if "Investment implication: none established" not in t:
                findings.append(f"why/{p.name}: implication line missing")
            if '<base href="../">' not in t:
                findings.append(f"why/{p.name}: base href missing")
            if not RE_STAMP.search(t):
                findings.append(f"why/{p.name}: freshness stamp missing")
            for target, _f, raw in _internal_targets(p, t):
                # <base href="../"> — resolve against docs/ root
                eff = (DOCS / raw.partition("#")[0]).resolve()
                if raw.partition("#")[0] and not eff.exists():
                    findings.append(f"why/{p.name}: dead link {raw}")

    # ---- 6b. placeholder markers in why/ pages (all 79, cheap scan)
    if why_dir.exists():
        for p in sorted(why_dir.glob("*.html")):
            t = p.read_text(errors="replace")
            for mark in PLACEHOLDER_MARKS:
                if mark in t:
                    findings.append(f"why/{p.name}: placeholder marker "
                                    f"'{mark}' in rendered public HTML")

    # ---- 7. validation_lab: header forward-n == not-proven forward-n
    vlab = html.get(DOCS / "validation_lab.html")
    if vlab is not None:
        m_hdr = RE_HDR_FWD_N.search(vlab)
        m_np = RE_NOTPROVEN_FWD_N.search(vlab)
        if not m_hdr:
            findings.append("validation_lab.html: header forward-OOS "
                            "'EARLY · n=X periods' card not found")
        if not m_np:
            findings.append("validation_lab.html: 'Forward alpha — n=X "
                            "periods' not-proven line not found")
        if m_hdr and m_np and m_hdr.group(1) != m_np.group(1):
            findings.append(f"validation_lab.html: header forward n="
                            f"{m_hdr.group(1)} != not-proven forward n="
                            f"{m_np.group(1)} — both must render from the "
                            f"one computed value")

    if findings:
        print(f"[site-walk] {len(findings)} finding(s):")
        for f in findings:
            print(f"  FAIL {f}")
        return 1
    print(f"[site-walk] OK — {len(pages)} pages: reachable≤{MAX_CLICKS} clicks, "
          f"shared header, freshness/static marker, all links+anchors resolve, "
          f"disclaimer present, zero placeholder markers, vlab forward-n "
          f"consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
