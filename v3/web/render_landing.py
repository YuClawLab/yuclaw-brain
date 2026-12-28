"""
Render the YUCLAW v5.1.0 public landing page to docs/index.html.

Static, data-baked, NO JS hydration — the v2.3.0 silent-freeze lesson.

The landing page is the FACE of the project at https://yuclawlab.github.io/yuclaw-brain/.
v4.1 layout (friends' feedback: lead with the data, collapse the prose):
  - Minimal header: logo + version badge + nav
  - Minimal hero: one-line tagline + install line (no dense paragraph up top)
  - One-line disclaimer, ALWAYS visible (no click required)
  - "Current signals" table — the HERO, directly under the header
  - Public signal vocabulary legend (label compliance, kept visible)
  - "How it works" — four bullets, in a collapsed <details> accordion
  - "Full disclaimer & methodology" — the full DISCLAIMER (verbatim) plus the
    descriptive methodology paragraph, in a collapsed <details> accordion
  - Install card + footer
  - Links to validation page, GitHub, PyPI, ledger, REST API

All compliance text is preserved verbatim — only relocated, never deleted.
Accordions use native <details>/<summary> (no JS, GitHub-Pages-safe, accessible).
No performance numbers anywhere on the homepage. None.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.extras

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "docs" / "index.html"

DB_DSN = "dbname=yuclaw_events"

# Locked sentiment vocabulary — anything outside this set on the homepage is a
# bug. Single source: useful_blocks.PUBLIC_LABELS (shared by every renderer).
from v3.web.useful_blocks import footer_stamp_html, PUBLIC_LABELS  # noqa: E402

# Canonical compliance notice — MUST stay byte-identical to
# v4/api/schema.py::COMPLIANCE_NOTICE (single source of truth, v4 Day 9/Q5).
COMPLIANCE_NOTICE = (
    "YUCLAW research output. Not investment advice. "
    "Past performance does not guarantee future results. "
    "Signal labels are research classifications, not buy/sell recommendations."
)

# The rendered disclaimer is the canonical notice PLUS the dashboard's extra
# protective sentences (registered-adviser + forward-tracked caveats). It must
# never be weaker than the canonical notice — only additive.
DISCLAIMER = (
    COMPLIANCE_NOTICE + " "
    "YUCLAW is not a registered investment adviser. "
    "Past results — in-sample or forward-tracked — do not predict future performance."
)


def _label_color(label: str) -> str:
    if label in ("STRONG_BULLISH", "BULLISH"):
        return "#00E676"
    if label in ("WEAKENING", "NEGATIVE_EVENT", "BEARISH_WATCH"):
        return "#FF3366"
    if label == "RISK_ALERT":
        return "#FBA94B"
    return "#A0AEC0"


def _fetch_current_signals() -> tuple[list[dict[str, Any]], datetime | None]:
    """Latest OOS snapshot per ticker, sorted by absolute score desc."""
    with psycopg2.connect(DB_DSN) as conn, \
         conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("""
            SELECT DISTINCT ON (ticker)
                ticker, signal_label, total_score, signal_time
            FROM signal_snapshots
            WHERE is_backfill = false
            ORDER BY ticker, signal_time DESC
        """)
        rows = [dict(r) for r in cur.fetchall()]
    if not rows:
        return [], None
    rows.sort(key=lambda r: abs(float(r["total_score"])), reverse=True)
    as_of = max(r["signal_time"] for r in rows)
    return rows, as_of


def _load_ecs() -> dict:
    """Evidence Coverage v1 (protocol e3d51f5b0ca3) — read from the ONE shared public artifact
    docs/coverage.json (QA-01), never from the private artifact, so every surface shows the same
    values bound to the same as_of/source identity."""
    from v3.web.coverage_public import read as _read_cov
    return _read_cov()["scores"]


def _coverage_identity() -> dict | None:
    from v3.web.coverage_public import read as _read_cov
    return _read_cov()["identity"]


def _row_html(r: dict[str, Any], ecs: dict | None = None) -> str:
    label = r["signal_label"]
    if label not in PUBLIC_LABELS:
        # Defensive — never serve a non-public label.
        label = "(?)"
    color = _label_color(label)
    score = float(r["total_score"])
    score_color = "#00E676" if score > 0 else ("#FF3366" if score < 0 else "#A0AEC0")
    return (
        f"<tr>"
        f"<td style='padding:9px 14px;font-weight:600;color:#FFF;font-size:13px'>{escape(r['ticker'])}</td>"
        f"<td style='padding:9px 14px'>"
        f"<a href='methodology.html#thresholds' title='label definition (locked "
        f"score-to-label thresholds)' style='background:{color}26;color:{color};"
        f"border:1px solid {color}80;text-decoration:none;"
        f"padding:3px 10px;border-radius:4px;font-size:10px;font-weight:700;letter-spacing:0.5px'>"
        f"{escape(label)}</a></td>"
        f"<td style='padding:9px 14px;color:{score_color};font-weight:600;"
        f"font-family:JetBrains Mono,monospace;font-size:13px'>{score:+.3f}</td>"
        f"<td style='padding:9px 14px;color:#A0AEC0;"
        f"font-family:JetBrains Mono,monospace;font-size:12px'>"
        f"{(ecs or {}).get(r['ticker'], {}).get('ecs', '—')}</td>"
        f"</tr>"
    )


def render(rows: list[dict[str, Any]], as_of: datetime | None) -> str:
    from v3.web.useful_blocks import (VERSION, build_footer, freshness_strip,
                                      status_block_html,
                                      use_in_research_html, workbench_card_html, footer_guide_links_html)
    rebuilt = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    as_of_str = as_of.strftime("%Y-%m-%d %H:%M UTC") if as_of else "no signals yet"
    ecs = _load_ecs()
    from v3.web.coverage_public import identity_attrs as _ia
    _cov_attrs = _ia(_coverage_identity())
    table_body = "".join(_row_html(r, ecs) for r in rows) or (
        "<tr><td colspan='3' style='padding:14px;color:#718096;font-style:italic'>"
        "Forward Tracking Ledger Day 0 — first signals materialize at 17:00 MDT cron."
        "</td></tr>")
    use_research_block = use_in_research_html(None, guide_link=True)
    status_block = status_block_html()

    # MISSION & VISION canonical block (MICRO 2026-09-07A, redesigned 2026-09-07C):
    # the About card renders the canonical Markdown through the site's Markdown
    # renderer (one source, no second copy); the strip near the disclaimer shows
    # the HOW WE WORK / WHAT YOU GET table rows from the section parser.
    import sys as _sys
    _tools = str(Path(__file__).resolve().parents[2] / "tools")
    if _tools not in _sys.path:
        _sys.path.insert(0, _tools)
    import yuclaw_mission_vision as _mv
    _sec = _mv.sections()
    def _strip_block(heading: str) -> str:
        rows = _sec[heading]["rows"]
        items = "".join(f"<li><b>{escape(r[0])}</b> {escape(r[1])}</li>" for r in rows)
        return f'<div><div class="mv-k">{escape(heading)}</div><ul>{items}</ul></div>'
    mv_strip = f"""<div class="mv-strip">
      {_strip_block("How we work")}
      {_strip_block("What you get")}
    </div>"""
    mv_about = f"""<section class="mv-card" id="about" aria-labelledby="about-title">
      <div class="card-title" id="about-title">About YUCLAW — mission and vision</div>
      <!-- mv-html:begin -->
{_mv.render_html("site")}
      <!-- mv-html:end -->
    </section>"""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
  <title>YUCLAW {VERSION} — Evidence-First Financial AI</title>
  <meta name="description" content="Open-source evidence-first financial research platform. Accepted filing events link to SEC sources; composite classifications also use market inputs, time-machine replay, hash-anchored Verified Research Ledger. Agent Research API · MCP · LangChain/LlamaIndex. Research only — not investment advice.">
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;700&display=swap');
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{background:#0B0E14;font-family:'Inter',sans-serif;color:#E2E8F0;line-height:1.6}}
    .container{{max-width:1100px;margin:0 auto;padding:24px}}
    .header{{margin-bottom:18px;padding:18px 24px;background:#151A23;border:1px solid #1E232D;border-radius:12px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px}}
    .logo{{font-size:22px;font-weight:800;color:#FFF;letter-spacing:-0.3px}}
    .logo span{{color:#00E676}}
    .ver{{display:inline-block;background:#00E67620;color:#00E676;border:1px solid #00E67680;padding:3px 9px;border-radius:5px;font-size:10px;font-weight:700;margin-left:8px;letter-spacing:0.5px;font-family:JetBrains Mono,monospace}}
    .features{{margin-top:12px;font-family:JetBrains Mono,monospace;font-size:12px;color:#00E676;letter-spacing:0.3px}}
    .features span{{color:#718096}}
    .navlinks a{{color:#A0AEC0;text-decoration:none;font-size:13px;padding:5px 11px;border-radius:6px;background:#1E232D;margin-left:6px}}
    .navlinks a:hover{{color:#00E676}}
    .hero-min{{padding:26px 24px;background:linear-gradient(135deg,#151A23,#1A2334);border:1px solid #1E232D;border-radius:12px;margin-bottom:16px}}
    .hero-min h1{{font-size:30px;font-weight:800;color:#FFF;margin-bottom:6px;letter-spacing:-1px}}
    .hero-links{{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;margin-top:16px}}
    .hero-links a{{color:#E2E8F0;font-size:13px;text-underline-offset:4px}}
    .hero-links .download{{background:#00E676;color:#0B0E14;padding:10px 16px;font-weight:700;border-radius:7px;text-decoration:none}}
    .hero-links a:hover{{text-decoration:underline}}
    .tagline{{font-size:15px;color:#A0AEC0}}
    .disclaimer-line{{background:#1E232D;border-left:3px solid #FBA94B;border-radius:6px;padding:11px 16px;margin-bottom:22px;font-size:12px;line-height:1.55;color:#A0AEC0}}
    .disclaimer-line strong{{color:#FBA94B}}
    .mv-strip{{display:flex;gap:18px;flex-wrap:wrap;background:#151A23;border:1px solid #1E232D;border-radius:12px;padding:14px 18px;margin:-8px 0 22px}}
    .mv-strip>div{{flex:1;min-width:260px}}
    .mv-k{{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:1px;color:#00E676;margin-bottom:6px}}
    .mv-strip ul{{margin:0;padding-left:16px;font-size:12.5px;color:#A0AEC0;line-height:1.55}}
    .mv-strip li{{margin:3px 0}} .mv-strip li b{{color:#E2E8F0;font-weight:600}}
    /* About card — emerald editorial treatment, scoped (MICRO 2026-09-07C) */
    .mv-card{{background:#0b1110;color:#f3f6f4;border:1px solid #1e2a25;border-radius:12px;padding:44px 48px;margin-bottom:20px;font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,sans-serif;font-size:17px;line-height:1.65}}
    .mv-card .card-title{{color:#b7c5bd;margin-bottom:28px}}
    .mv-card p,.mv-card li,.mv-card blockquote{{max-width:70ch}}
    .mv-card .mv-wordmark{{font-size:64px;font-weight:800;letter-spacing:-2px;line-height:1;margin:0 0 14px;text-align:center}}
    .mv-card .mv-yu{{color:#fff}} .mv-card .mv-claw{{color:#4ade80}}
    .mv-card .mv-center{{text-align:center;color:#b7c5bd;font-size:15px;line-height:1.5;margin:0 auto 34px;max-width:none}}
    .mv-card .mv-center b{{color:#f3f6f4;font-weight:600}}
    .mv-card .mv-h2{{text-align:center;font-size:36px;font-weight:700;letter-spacing:-0.5px;line-height:1.15;margin:0 0 30px;color:#f3f6f4}}
    .mv-card blockquote{{margin:0 0 40px;padding:6px 0 6px 22px;border-left:3px solid #4ade80;color:#f3f6f4;font-size:18px}}
    .mv-card blockquote p{{margin:0 0 10px}} .mv-card blockquote p:last-child{{margin-bottom:0}}
    .mv-card h3{{font-size:20px;font-weight:700;color:#f3f6f4;margin:44px 0 16px;letter-spacing:-0.2px}}
    .mv-card h3::after{{content:"";display:block;width:36px;height:3px;background:#4ade80;margin-top:10px;border-radius:2px}}
    .mv-card p{{margin:0 0 14px}} .mv-card strong{{color:#f3f6f4;font-weight:700}}
    .mv-card ul{{margin:0 0 16px 0;padding-left:22px}} .mv-card li{{margin:6px 0}}
    .mv-card table{{border-collapse:collapse;width:100%;max-width:70ch;margin:8px 0 12px;font-size:16px}}
    .mv-card th{{text-align:left;font-size:12px;font-weight:600;letter-spacing:0.8px;text-transform:uppercase;color:#b7c5bd;padding:0 16px 10px 0;border:none;background:transparent}}
    .mv-card td{{font-size:16px;line-height:1.55;padding:11px 18px 11px 0;vertical-align:top;border:none;background:transparent;color:#f3f6f4}}
    .mv-card td:first-child{{font-weight:700;white-space:nowrap}}
    .mv-card tr:nth-child(even) td,.mv-card tr:hover td{{background:transparent}}
    .mv-card hr{{border:none;border-top:1px solid #1e2a25;margin:40px 0 28px}}
    .mv-card hr + blockquote{{border-left-color:#2f3d36;color:#b7c5bd;font-size:16px;font-style:italic;margin-bottom:34px}}
    .mv-card hr + blockquote em{{font-style:italic}}
    .mv-card > p:last-child,.mv-card .mv-center:last-child{{text-align:center;color:#f3f6f4;font-size:16px;margin:0}}
    @media (max-width:640px){{
      .mv-card{{padding:22px 20px;font-size:16px}}
      .mv-card .mv-wordmark{{font-size:40px;letter-spacing:-1px}}
      .mv-card .mv-h2{{font-size:28px}}
      .mv-card blockquote{{font-size:17px;padding-left:16px}}
      .mv-card td:first-child{{white-space:normal}}
      .mv-card th,.mv-card td{{display:block;padding:4px 0;font-size:16px}}
      .mv-card thead{{display:none}} .mv-card tr{{display:block;padding:8px 0}}
    }}
    .disclaimer{{background:#1E232D;border-left:3px solid #FBA94B;border-radius:6px;padding:14px 18px;font-size:12px;line-height:1.55;color:#A0AEC0}}
    .disclaimer strong{{color:#FBA94B}}
    .card{{background:#151A23;border:1px solid #1E232D;border-radius:12px;padding:22px;margin-bottom:20px}}
    .card-title{{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:1.2px;color:#A0AEC0;margin-bottom:14px}}
    .acc{{background:#151A23;border:1px solid #1E232D;border-radius:12px;margin-bottom:20px;overflow:hidden}}
    .acc>summary{{list-style:none;cursor:pointer;padding:18px 22px;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:1.2px;color:#A0AEC0;display:flex;align-items:center;gap:10px;user-select:none}}
    .acc>summary::-webkit-details-marker{{display:none}}
    .acc>summary::before{{content:"▸";color:#00E676;font-size:12px}}
    .acc[open]>summary::before{{content:"▾"}}
    .acc>summary:hover{{color:#00E676}}
    .acc-body{{padding:0 22px 22px}}
    .bullets{{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}}
    .bullet{{background:#1A2030;border-radius:8px;padding:14px 16px}}
    .bullet h3{{font-size:13px;font-weight:700;color:#00E676;margin-bottom:5px;font-family:JetBrains Mono,monospace}}
    .bullet p{{font-size:13px;color:#A0AEC0;line-height:1.55}}
    .method-para{{font-size:14px;color:#A0AEC0;max-width:760px;margin-bottom:16px}}
    table{{width:100%;border-collapse:collapse}}
    th{{font-size:10px;font-weight:600;text-transform:uppercase;color:#718096;padding:9px 14px;text-align:left;border-bottom:1px solid #2D3748;letter-spacing:0.8px}}
    td{{font-size:13px}}
    tr:hover td{{background:#1A202C}}
    .footer{{text-align:center;padding:18px;color:#718096;font-size:11px;margin-top:24px}}
    .footer a{{color:#00E676;text-decoration:none}}
    code{{background:#1E232D;padding:2px 6px;border-radius:4px;color:#00E676;font-family:JetBrains Mono,monospace;font-size:12px}}
    @media(max-width:640px){{.bullets{{grid-template-columns:1fr}}.hero-min h1{{font-size:24px}}}}
  .yc-top,.yc-top *{{box-sizing:border-box}}
.yc-top{{position:relative;z-index:10;background:#0b1017;color:#d2dbe5;border-bottom:1px solid #25313d;font:550 14px/1.4 Inter,system-ui,sans-serif;letter-spacing:-.015em}}
.yc-top .yc-inner{{width:min(90%,1180px);margin:auto;min-height:74px;display:flex;align-items:center;justify-content:space-between;gap:14px}}
.yc-top a{{color:inherit;text-decoration:none;display:inline-flex;justify-content:center;align-items:center;gap:8px;white-space:nowrap}}
.yc-top .yc-word{{color:white;font-size:22px;font-weight:880;letter-spacing:-.055em;gap:0}}
.yc-top .yc-word b{{font-weight:inherit;color:#18e78b}}
.yc-ver{{font:500 11px/1.45 ui-monospace,monospace;margin-left:13px;color:#a4b1c2;border:1px solid #34404e;border-radius:5px;padding:3px 7px;letter-spacing:.01em}}
.yc-switch{{display:flex;align-self:stretch;gap:clamp(19px,3vw,47px)}}
.yc-top .yc-switch a{{position:relative;color:#b0becf;font-weight:560;padding:0 2px}}
.yc-top svg{{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.65;stroke-linecap:round;stroke-linejoin:round}}
.yc-top .yc-switch a[aria-current],.yc-top a:hover{{color:#55edb1}}
.yc-top .yc-switch a[aria-current]:after{{content:"";position:absolute;bottom:-1px;left:0;right:0;height:2px;background:currentColor}}
.yc-top .yc-end{{display:flex;justify-content:flex-end;min-width:140px}}
.yc-end a{{padding:9px 0 9px 12px;font-size:13px}}
.yc-top a:focus-visible,.yc-menu summary:focus-visible,.yc-menu a:focus-visible{{outline:2px solid #ffe09b;outline-offset:3px}}
@media(max-width:890px){{.yc-top .yc-end{{min-width:auto}}.yc-switch{{gap:20px}}.yc-top .yc-inner{{width:93%}}.yc-top .yc-word{{font-size:20px}}.yc-top .yc-switch a{{font-size:13px}}}}
@media(max-width:745px){{.yc-top .yc-inner{{width:90%;flex-wrap:wrap;min-height:0;gap:0;padding-top:9px}}.yc-switch{{order:3;justify-content:space-between;width:100%;height:45px;gap:4px}}.yc-top .yc-switch a{{font-size:13px;padding:0}}.yc-top .yc-switch svg{{display:none}}.yc-top .yc-word{{font-size:19px}}.yc-ver{{font-size:10px;margin-left:8px}}.yc-end a{{font-size:12px}}}}
@media(max-width:365px){{.yc-top .yc-switch a{{font-size:11.5px}}}}
.yc-top .yc-switch a:last-child[aria-current]{{color:#abc3ff}}
.yc-top .yc-switch a[aria-current]{{font-weight:700}}
@media(max-width:745px){{.yc-top .yc-inner{{padding-top:4px}}.yc-end a{{min-height:44px}}.yc-top .yc-switch a{{min-height:44px}}}}
body{{background:#0b1017;color:#dfebf1;font-family:Inter,system-ui,sans-serif}}.container{{max-width:none;width:min(90%,1180px);margin:auto;padding:0 0 28px}}.container .yc-top{{width:100%;background:transparent}}.container .yc-inner{{width:100%}}
.yc-menu{{display:flex;align-items:center;gap:clamp(15px,2.5vw,36px);position:relative;margin:0 0 26px;padding:14px 0;border-bottom:1px solid #1e2935;font-size:13px;color:#b8c5d4;line-height:1.45;z-index:6}}
.yc-menu a,.yc-menu summary{{color:inherit;text-decoration:none;white-space:nowrap;cursor:pointer}}.yc-menu a:hover,.yc-menu summary:hover,.yc-menu details[open] summary{{color:#50edaf}}
.yc-menu summary{{list-style:none;display:flex;align-items:center;gap:8px}}.yc-menu summary::-webkit-details-marker{{display:none}}.yc-menu summary:after{{content:"";width:5px;height:5px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:translateY(-1px) rotate(45deg)}}
.yc-menu details:last-child{{margin-left:auto}}.yc-panel{{position:absolute;top:calc(100% - 6px);padding:8px;background:#17212e;border:1px solid #354153;border-radius:11px;box-shadow:0 12px 32px #0008;min-width:175px}}
.yc-menu details:last-child .yc-panel{{right:0}}.yc-panel a{{display:block;padding:10px;border-radius:6px}}.yc-panel a:hover{{background:#1f3041}}
.hero-min{{display:grid;grid-template-columns:1.36fr 1fr;gap:4%;align-items:center;background:radial-gradient(ellipse at 90% 57%,#103d36aa,transparent 59%),linear-gradient(125deg,#101b25,#101722);border:1px solid #283644;position:relative;isolation:isolate;padding:clamp(25px,3.4vw,48px);overflow:hidden;border-radius:18px}}
.hero-min:before{{content:"";position:absolute;inset:0;background-image:linear-gradient(#92ffdb08 1px,transparent 1px),linear-gradient(90deg,#92ffdb08 1px,transparent 1px);background-size:34px 34px;mask-image:linear-gradient(90deg,transparent 35%,black);z-index:-1}}
.hero-min .yc-lead{{font-size:clamp(38px,4.3vw,62px);font-weight:730;line-height:1.03;letter-spacing:-.057em;margin:0 0 18px}}.yc-lead span{{color:#50edaf}}
.yc-deck{{font-size:clamp(16px,1.35vw,18px);line-height:1.55;max-width:510px;color:#d4dfeb;letter-spacing:-.015em}}
.hero-min .tagline{{font-size:13px;line-height:1.55;color:#a9bacb;margin-top:12px;max-width:510px}}
.hero-links{{gap:12px 21px;margin:24px 0 19px}}.hero-links .download{{background:#44efab;padding:12px 17px;font-size:14px;border-radius:8px}}.hero-links a{{font-weight:600;text-decoration:none;color:#dfebf5}}.hero-min .features{{color:#9bb1c0;font-size:11px;letter-spacing:0;line-height:1.7}}
.yc-trace{{position:relative;display:block;background:linear-gradient(150deg,#142631fa,#0b171ff2);border:1px solid #3a625e;border-radius:14px;padding:clamp(18px,2vw,29px);color:white;text-decoration:none;box-shadow:0 18px 45px #03091050;transition:transform .2s,border-color .2s}}
.yc-trace:hover{{transform:translateY(-3px);border-color:#45dcab}}
.yc-trace small{{display:flex;align-items:center;justify-content:space-between;font:600 11px ui-monospace,monospace;letter-spacing:.1em;color:#71e4c5;text-transform:uppercase}}
.yc-trace h2{{font-size:22px;letter-spacing:-.035em;margin:17px 0 1px}}.yc-trace .period{{font-size:13px;color:#aebdd0}}
.yc-trace .fact{{padding:12px 0;display:flex;justify-content:space-between;gap:14px;border-top:1px solid #29404c;font-size:13px;color:#b5c7d4}}
.yc-trace .fact b{{font-weight:570;color:#f4f6f9;text-align:right}}.yc-trace .fact:last-of-type b{{color:#ffd08f}}.yc-trace .trace-go{{display:block;margin-top:12px;font-weight:620;font-size:14px;color:#55efb4}}
.yc-trace .note{{font-size:13px;line-height:1.5;color:#c5d1d8;margin:2px 0 15px}}.yc-trace .period{{padding-bottom:16px}}
.disclaimer-line{{background:transparent;border-left:0;padding:1px 0;margin-bottom:23px}}.mv-strip{{border-radius:14px;background:#111a25;padding:22px 26px;gap:30px}}.mv-strip ul{{font-size:13px}}.mv-strip li{{margin-top:5px}}.mv-k{{color:#55edb1}}
@media(max-width:940px){{.yc-menu{{font-size:12px;gap:16px}}.hero-min{{grid-template-columns:1.15fr 1fr;gap:24px}}.yc-trace .fact{{font-size:12px}}.yc-trace .fact b{{max-width:53%}}}}
@media(max-width:790px){{.hero-min{{display:block}}.yc-trace{{margin-top:24px}}.yc-trace h2{{font-size:20px}}.yc-menu{{flex-wrap:wrap;gap:12px 20px;margin-bottom:18px}}.yc-menu details:last-child{{margin-left:0}}.yc-menu .yc-panel{{left:0;right:auto;width:100%;max-height:55vh;overflow:auto}}.yc-menu .yc-panel a{{white-space:normal}}.mv-strip{{padding:18px;gap:14px}}.mv-strip>div,.bullets>div{{min-width:0;flex-basis:100%}}.hero-links{{gap:12px 16px}}.hero-links a{{font-size:12px}}.yc-deck{{font-size:16px}}.hero-min{{padding:23px 20px}}.yc-lead{{overflow-wrap:normal}}.yc-menu{{display:grid;grid-template-columns:repeat(3,auto);justify-content:space-between;gap:12px 6px}}.yc-menu details:last-child{{justify-self:start}}}}
@media(max-width:410px){{.yc-menu{{font-size:11.5px;grid-template-columns:repeat(2,auto);justify-content:start;gap:11px 23px}}.hero-min .yc-lead{{font-size:clamp(30px,9vw,38px)}}}}
@media(prefers-reduced-motion:reduce){{.yc-trace:hover{{transform:none}}}}
@media(max-width:470px){{.yc-menu{{grid-template-columns:1fr 1fr;justify-content:stretch;gap:0;margin:0 0 14px;padding:6px 0}}.yc-menu>*,.yc-menu summary{{display:flex;align-items:center;min-height:37px;font-size:12px}}.yc-menu details{{display:block}}.yc-menu summary:after{{margin-right:4px}}}}
.yc-trace .fact b{{font-size:12px}}.yc-trace .fact:last-of-type b{{color:#ffd08f}}
</style>
</head>
<body>
  <div class="container">
    <div class="yc-top"><div class="yc-inner">
<a class="yc-word" href="index.html" aria-label="YuClaw home">YU<b>CLAW</b><span class="yc-ver">{VERSION}</span></a>
<div role="navigation" aria-label="Products" class="yc-switch">
<a href="index.html" aria-current="page"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 3v18h18M6 15l5-6 4 3 6-8M16 4h5v5"/></svg>Financial AI</a>
<a href="security.html#guard"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M12 2q5 3 9 3v6q0 7-9 11-9-4-9-11V5q4 0 9-3Z"/><path d="m8 12 3 3 5-6"/></svg>Resident Guard</a>
<a href="security.html#pqc"><svg aria-hidden="true" viewBox="0 0 24 24"><ellipse cx="12" cy="12" rx="11" ry="4.8" transform="rotate(-45 12 12)"/><ellipse cx="12" cy="12" rx="11" ry="4.8" transform="rotate(45 12 12)"/><circle cx="12" cy="12" r="1"/></svg>YuClaw PQC</a>
</div>
<div class="yc-end"><a href="https://github.com/YuClawLab/yuclaw-brain" target="_blank" rel="noopener noreferrer"><svg aria-hidden="true" viewBox="0 0 24 24"><path fill="currentColor" stroke="none" d="M12 .3a12 12 0 0 0-3.8 23.4c.6.1.8-.3.8-.6v-2.2c-3.4.7-4.1-1.4-4.1-1.4-.55-1.39-1.34-1.76-1.34-1.76-1.1-.75.08-.74.08-.74 1.21.09 1.85 1.25 1.85 1.25 1.07 1.84 2.8 1.3 3.5 1 .1-.79.42-1.3.76-1.61-2.67-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.39 1.24-3.23-.13-.31-.54-1.53.12-3.19 0 0 1.01-.32 3.3 1.23a11.5 11.5 0 0 1 6 0c2.29-1.55 3.3-1.23 3.3-1.23.66 1.66.25 2.88.12 3.19a4.64 4.64 0 0 1 1.24 3.23c0 4.61-2.81 5.62-5.48 5.92.43.37.81 1.1.81 2.22v3.18c0 .32.22.7.82.58A12 12 0 0 0 12 .3Z"/></svg>GitHub <span aria-hidden="true">↗</span></a></div>
</div></div>
<div class="yc-menu" role="navigation" aria-label="Financial research">
<a href="validation_lab.html">Validation Lab</a>
<a href="explorer.html">Explorer</a>
<details name="research"><summary>Evidence</summary><div class="yc-panel"><a href="etf_evidence.html">SMH Evidence Lens</a><a href="xlk_evidence.html">XLK Evidence Lens</a><a href="canada_resources.html">Canada Resources Evidence</a><a href="evidence_scoreboard.html">Evidence Scoreboard</a><a href="sectors.html">Sectors</a></div></details>
<a href="validation.html">Forward Tracking</a>
<a href="signal_review.html">Signal Review</a>
<details name="research"><summary>Resources</summary><div class="yc-panel"><a href="methodology.html">Methodology</a><a href="https://github.com/YuClawLab/yuclaw-trust">Ledger</a><a href="https://pypi.org/project/yuclaw/">PyPI</a><a href="tour.html">5-minute tour</a><a href="#about">About YUCLAW</a></div></details>
</div>
<div class="hero-min">
  <div>
    <h1 class="yc-lead">Evidence-First<br><span>Financial AI</span></h1>
    <p class="yc-deck">Trace a research claim to the original filing. See what the source supports before you rely on it.</p>
    <p class="tagline">Accepted filing events link to SEC sources. Composite classifications also use market inputs. Some companies lack direct filing evidence in our collection.</p>
    <p class="hero-links">
      <a class="download" href="https://github.com/YuClawLab/yuclaw-brain/releases/tag/{VERSION}">Get {VERSION} on GitHub ↗</a>
      <a href="https://github.com/YuClawLab/yuclaw-brain/blob/{VERSION}/guides/v10/README.md">Installation guide</a>
      <a href="https://github.com/YuClawLab/yuclaw-brain/blob/{VERSION}/guides/v10/FR.md" lang="fr">Guide en français</a>
    </p>
    <div class="features">AI Protection · Agent Research API · MCP · LangChain/LlamaIndex</div>
  </div>
  <a class="yc-trace" href="trace_su.html">
    <small>Filing review <span>SU · 6-K</span></small>
    <h2>Suncor Energy</h2>
    <p class="period">Q1 2026 results · SEC Form 6-K</p>
    <div class="fact">Source<b>SEC · May 6, 2026</b></div>
    <div class="fact">Earnings beat?<b>Insufficient evidence</b></div>
    <p class="note">The filing reports profit, but the passage gives no estimate to compare it with. See why the claim is flagged.</p>
    <span class="trace-go">Review the evidence &nbsp;→</span>
  </a>
</div>

    <div class="disclaimer-line">
      <strong>Disclaimer —</strong> Research &amp; education only. Not investment advice. Signal labels are research classifications, not buy/sell recommendations.
    </div>
    <p class="provenance-line" style="font-size:11.5px;color:#718096;margin:-12px 0 22px;line-height:1.5">Built in Canada — from Lake Ontario to Lake Louise and Kananaskis Lake — with gratitude to the country whose land and light frame this work.</p>
    {mv_strip}

    <div class="card">
      <div class="card-title">Current signals — Forward Tracking Ledger</div>
      <table {_cov_attrs}>
        <caption style="caption-side:top;text-align:left;font-size:12px;color:#A0AEC0;padding:0 0 10px">
          Current research classifications — not recommendations</caption>
        <thead>
          <tr><th>Ticker</th><th>Signal label</th>
          <th title="Composite research score — not an expected return, a probability, a price target, or a recommendation.">Score
          <span aria-hidden="true" style="cursor:help;color:#718096">ⓘ</span></th>
          <th title="Evidence Coverage (protocol e3d51f5b0ca3): how much evidence stands under this classification — coverage, not prediction.">Evidence coverage
          <span aria-hidden="true" style="cursor:help;color:#718096">ⓘ</span></th></tr>
        </thead>
        <tbody>
          {table_body}
        </tbody>
      </table>
      <p style="font-size:11px;color:#718096;margin-top:8px">
        Evidence coverage = how much evidence stands under this classification — coverage,
        not prediction (Evidence Coverage v1, registered protocol).
        Score = composite research score. It is not an expected return, a probability,
        a price target, or a recommendation.</p>
    </div>

    <div class="card">
      <div class="card-title">Public signal vocabulary</div>
      <p style="font-size:13px;color:#A0AEC0;margin-bottom:8px">
        Labels are research classifications, not buy/sell recommendations:
      </p>
      <p style="font-family:JetBrains Mono,monospace;font-size:12px;color:#E2E8F0;line-height:1.9">
        <a href="methodology.html#thresholds" style="color:#00E676;text-decoration:none">STRONG_BULLISH</a> ·
        <a href="methodology.html#thresholds" style="color:#00E676;text-decoration:none">BULLISH</a> ·
        <a href="methodology.html#thresholds" style="color:#A0AEC0;text-decoration:none">NEUTRAL</a> ·
        <a href="methodology.html#thresholds" style="color:#A0AEC0;text-decoration:none">WATCH</a> ·
        <a href="methodology.html#thresholds" style="color:#FF3366;text-decoration:none">WEAKENING</a> ·
        <a href="methodology.html#thresholds" style="color:#FF3366;text-decoration:none">NEGATIVE_EVENT</a> ·
        <a href="methodology.html#thresholds" style="color:#FF3366;text-decoration:none">BEARISH_WATCH</a> ·
        <a href="methodology.html#thresholds" style="color:#FBA94B;text-decoration:none">RISK_ALERT</a>
        <span style="font-size:11px;color:#718096">(each label links to its locked threshold definition)</span>
      </p>
      <p style="font-size:12px;color:#718096;margin-top:10px">
        There is no <code>SELL</code> or <code>SHORT</code> label.
        The SDK's <code>_validate_label()</code> is invoked on every signal-bearing return.
      </p>
    </div>

    <details class="acc">
      <summary>How it works</summary>
      <div class="acc-body">
        <div class="bullets">
          <div class="bullet">
            <h3>1 · Evidence layer</h3>
            <p>SEC EDGAR filings (Form 4, 8-K, 10-Q, 10-K, 6-K, 40-F) are extracted with a local Llama 3.1 70B model. A deterministic SourceLock Guard validates every extraction against the source text before any signal sees it.</p>
          </div>
          <div class="bullet">
            <h3>2 · Composite scoring</h3>
            <p>Nine components combine into a confidence-weighted composite. C6 event impact carries the highest weight (0.18) — by design, the evidence layer leads.</p>
          </div>
          <div class="bullet">
            <h3>3 · Time-machine replay</h3>
            <p>Any signal can be recomputed as of a past date. Point-in-time filtering (<code>available_as_of &lt;= as_of</code>) is leak-audited; reproducible via the <code>yuclaw replay</code> CLI or REST API.</p>
          </div>
          <div class="bullet">
            <h3>4 · Verified Research Ledger</h3>
            <p>Each day's published signals have their content hashes committed to a public git repo (<a href="https://github.com/YuClawLab/yuclaw-trust" style="color:#00E676">yuclaw-trust</a>). Anyone can call <code>yuclaw verify</code> to confirm a signal hasn't been edited since publication.</p>
          </div>
        </div>
      </div>
    </details>

    <details class="acc">
      <summary>Full disclaimer &amp; methodology</summary>
      <div class="acc-body">
        <p class="method-para">Open-source equity research where every composite signal traces back to a verifiable SEC filing or deterministic supply-chain cascade. Replayable point-in-time. Tamper-evidenced via a public git-anchored Verified Research Ledger. Research and education only.</p>
        <div class="disclaimer">
          <strong>Disclaimer —</strong> {escape(DISCLAIMER)}
        </div>
      </div>
    </details>

    {mv_about}

    {use_research_block}

    {status_block}

    <div class="card">
      <div class="card-title">For AI agents &amp; researchers</div>
      <p style="font-size:13px;color:#A0AEC0;line-height:1.7">
        YUCLAW is the open evidence layer underneath AI research tools. Start with
        <a href="llms.txt" style="color:#00E676">llms.txt</a> and the machine-readable
        <a href="evidence_index.json" style="color:#00E676">evidence_index.json</a>
        (every page, packet, and protocol with stable URLs and data-through dates).
        Packets carry derived statistics, event CSVs, engine run JSONs, and citation
        snippets; <code>yuclaw replay-lab</code> re-computes the published statistics
        from the public bundle. Derived data only — preserve the disclaimers when
        quoting; nothing here is advice or a recommendation.
      </p>
    </div>

    {workbench_card_html()}

    <div class="card">
      <div class="card-title">Install + try it</div>
      <p style="font-size:14px;margin-bottom:12px">Install or upgrade YUCLAW from
        <a href="https://pypi.org/project/yuclaw/{VERSION.lstrip('v')}/" style="color:#00E676">PyPI</a> in a fresh Python 3.12 environment.
        For a verified wheel and checksums, see the <a href="https://github.com/YuClawLab/yuclaw-brain/releases/tag/{VERSION}" style="color:#00E676">GitHub release</a>
        and <a href="https://github.com/YuClawLab/yuclaw-brain/blob/{VERSION}/guides/v10/README.md" style="color:#00E676">installation guide</a>.</p>
      <pre style="background:#0B0E14;padding:14px;border-radius:8px;border:1px solid #1E232D;
                  font-family:JetBrains Mono,monospace;font-size:13px;color:#E2E8F0;overflow-x:auto">
python -m pip install --upgrade yuclaw
yuclaw demo                         # 3-minute guided "Why AMD?" journey
yuclaw why AMD --as-of 2026-05-20   # bundled offline signal
yuclaw verify AMD --date 2026-05-20 # check the ledger record
# all tickers/dates: connect the local backend — see README</pre>
      <p style="font-size:12px;color:#718096;margin-top:10px">
        SDK + REST API + MCP server documented at
        <a href="https://github.com/YuClawLab/yuclaw-brain" style="color:#00E676">github.com/YuClawLab/yuclaw-brain</a>.
        REST API terms at <a href="API_TERMS.md" style="color:#00E676">/API_TERMS.md</a>.
      </p>
    </div>

    <div class="footer">
      YUCLAW {VERSION} · <a href="https://github.com/YuClawLab">YuClawLab</a> ·
      <a href="https://github.com/YuClawLab/yuclaw-brain/blob/main/DISCLAIMER.md">Full Disclaimer</a> ·
      <a href="tour.html">🚀 5-minute tour</a> ·
      <a href="for_ai_builders.html">🤖 For AI builders</a> ·
      <a href="evidencebench.html">📐 EvidenceBench</a> ·
      {footer_guide_links_html()}
      <a href="methodology/backfill.md">Methodology</a> ·
      <a href="replication.html">Replication</a> ·
      <a href="todays_evidence.html">Today's Evidence Changes</a> ·
      <a href="lane.html">YUCLAW's Lane</a> ·
      <a href="weekly_note.html">Weekly Note</a> ·
      Apache-2.0 Licensed
    </div>
    {footer_stamp_html(freshness_strip())}
{build_footer()}
  </div>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Render the YUCLAW v4.0 public landing page")
    p.add_argument("--out", default=str(DEFAULT_OUT))
    args = p.parse_args(argv)
    rows, as_of = _fetch_current_signals()
    html = render(rows, as_of)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    print(f"[render_landing] wrote {out} ({len(html)} bytes, {len(rows)} signals)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
