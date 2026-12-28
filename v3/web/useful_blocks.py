"""
Shared page blocks for the usefulness build (order of 2026-07-16).

ONE source file for content that renders on multiple pages, so the copies can
never drift:

  - site_header_html()       — site-standard header: logo + version badge +
                               full nav chips (every public page)
  - status_block_html()      — "What is proven / not proven / accruing"
                               (Dashboard + Lab + Canada + Open Index)
  - use_in_research_html()   — "Use YUCLAW in your research" 3-path entry block
  - packet_block_html()      — "Download evidence packet" + citation snippet
                               (Lab / Open Index / Canada)
  - C6_APPROVED_SENTENCE     — the approved C6 status sentence, VERBATIM,
                               required wherever C6 status appears

Compliance: locked vocabulary only — counts, statuses, measured numbers.
No banned adjectives (see tools/check_language.py). All strings here are
research classifications, not recommendations.
"""
from __future__ import annotations

import re

import json
from html import escape
from pathlib import Path

def _pkg_version() -> str:
    """The package version, from the repo's pyproject.toml at render time —
    the same source capabilities.json uses. Header badge, citation
    snippets, and packet manifests all derive from here; no template may
    carry a hardcoded version string (display-defect order, 2026-08-06:
    the badge sat at a hand-typed v5.3.0 while PyPI served 5.3.3)."""
    pp = Path(__file__).resolve().parents[2] / "pyproject.toml"
    if not pp.is_file():                                # R03-52 xv (XV-PKG-VERSION-01): an installed copy has no pyproject.toml
        return _installed_version()
    try:
        import tomllib                                  # Python ≥ 3.11
    except ImportError:                                 # Python 3.10 (declared minimum): the version line is a plain TOML string
        import re
        return re.search(r'^version = "([^"]+)"', pp.read_text(encoding="utf-8"), re.M).group(1)
    with open(pp, "rb") as f:
        return tomllib.load(f)["project"]["version"]


def _installed_version() -> str:
    """The version of the installed distribution that owns THIS file (its RECORD lists it); never another copy found on the path.
    Without one the text says the version is unknown instead of raising at import (every page renderer, the evidence packet and the
    memo import this module)."""
    try:
        import importlib.metadata as md
        here = Path(__file__).resolve()
        for d in md.distributions():
            if str(d.metadata.get("Name") or "").lower() != "yuclaw":
                continue
            if any(Path(str(d.locate_file(f))).resolve() == here for f in (d.files or []) if str(f).endswith("useful_blocks.py")):
                return d.version
    except Exception:                                   # noqa: BLE001 - metadata unreadable: same honest answer as no metadata
        pass
    return "unknown (not installed as a distribution)"


VERSION = f"v{_pkg_version()}"

# ---------------------------------------------------------------------------
# Canonical copy blocks (ORDER 2026-09-05B PART A / G1). ONE named source
# file per block; every surface embeds the bytes verbatim between fixed
# BEGIN/END markers and tools/check_copy_consistency.py asserts
# sha256(target block) == sha256(canonical block). Blocks are plain text:
# UTF-8, LF, no HTML tags, no characters that would need HTML escaping.
_CANONICAL_DIR = Path(__file__).resolve().parents[2] / "docs"
CANONICAL_BLOCKS = {
    "LOOKAHEAD": _CANONICAL_DIR / "methodology" / "lookahead_statement.txt",
    "REPLICATION-SENTENCE": _CANONICAL_DIR / "replication" / "replication_sentence.txt",
}


def canonical_marker(name: str, which: str) -> str:
    """The fixed marker line: <!-- NAME-CANONICAL BEGIN|END -->."""
    assert which in ("BEGIN", "END")
    return f"<!-- {name}-CANONICAL {which} -->"


def canonical_block(name: str) -> str:
    """The canonical text of `name` (trailing newline stripped), refusing
    anything that is not plain LF text free of HTML-significant bytes."""
    import re as _re
    text = CANONICAL_BLOCKS[name].read_text(encoding="utf-8")
    if "\r" in text or _re.search(r"[&<>]", text):
        raise ValueError(f"canonical block {name}: CR or HTML-significant byte present")
    return text.rstrip("\n")


def canonical_html(name: str, open_tag: str, close_tag: str) -> str:
    """The block embedded verbatim between its markers, wrapped in the
    caller's open/close tags (the markers are HTML comments; the text
    between them is byte-identical to the canonical file)."""
    return (f"{open_tag}{canonical_marker(name, 'BEGIN')}\n{canonical_block(name)}\n"
            f"{canonical_marker(name, 'END')}{close_tag}")

# Locked public signal vocabulary — the ONLY signal labels any public page may
# render (mirrors the homepage "Public signal vocabulary" legend). Pages render
# these verbatim; display-layer remaps that invent labels outside this set
# (e.g. "RISK_FLAG (weakening)") are a bug — label-audit order of 2026-07-26.
PUBLIC_LABELS = {
    "STRONG_BULLISH", "BULLISH", "NEUTRAL", "WATCH",
    "WEAKENING", "NEGATIVE_EVENT", "BEARISH_WATCH", "RISK_ALERT",
}


def public_label(raw: str) -> str:
    """Render a signal label from the locked vocabulary, verbatim.
    Anything outside the set renders as "(?)" — never an invented label."""
    lbl = (raw or "").upper()
    return lbl if lbl in PUBLIC_LABELS else "(?)"

_PACKETS_DIR = Path(__file__).resolve().parents[2] / "docs" / "packets"


def load_packet_manifest(kind: str) -> dict | None:
    """Read docs/packets/manifest.json entry for `kind` (lab | open_index | canada).
    Returns None when packets have not been built yet — callers skip the block."""
    m = _PACKETS_DIR / "manifest.json"
    if not m.exists():
        return None
    try:
        return json.loads(m.read_text()).get(kind)
    except Exception:
        return None

# ---------------------------------------------------------------------------
# Site-standard header (one source, every page) — YUCLAW + version badge +
# full nav chips + optional page subtitle + optional right-side stamp.
# Fully inline-styled so it renders identically regardless of page CSS.
# ---------------------------------------------------------------------------
_NAV_CHIPS = (
    ("Validation Lab", "validation_lab.html"),
    ("SMH Evidence Lens", "etf_evidence.html"),
    ("XLK Evidence Lens", "xlk_evidence.html"),
    ("Canada Resources Evidence", "canada_resources.html"),
    ("Forward Tracking", "validation.html"),
    ("Signal Review", "signal_review.html"),
    ("Explorer", "explorer.html"),
    ("Sectors", "sectors.html"),
    ("Evidence Scoreboard", "evidence_scoreboard.html"),
    ("GitHub", "https://github.com/YuClawLab/yuclaw-brain"),
    ("PyPI", "https://pypi.org/project/yuclaw/"),
    ("Ledger", "https://github.com/YuClawLab/yuclaw-trust"),
    ("Methodology", "methodology.html"),
    ("Home", "index.html"),
)


def _data_through_date() -> str:
    try:
        import psycopg2
        with psycopg2.connect("dbname=yuclaw_events") as cn:
            with cn.cursor() as cur:
                cur.execute("SELECT max(signal_time)::date FROM "
                            "signal_snapshots WHERE is_backfill = false")
                dt = cur.fetchone()[0]
        return dt.isoformat() if dt else "unavailable"
    except Exception:                                 # noqa: BLE001
        return "unavailable"


def _session_status(data_through: str, generated_at) -> str:
    """LAST_COMPLETED when the artifact's data date IS the last completed U.S. session at generation time (NYSE calendar incl.
    registered holidays/early closes); NOT_LAST when it is not (an old artifact rendered today never earns the tag); NOT_APPLICABLE when
    the data date itself is unknown; UNAVAILABLE when the calendar cannot answer for an expected reason (cannot be imported, time-zone
    data missing, date outside the registered calendar). R03-52 xv (XV-OBS-SWALLOW-01): this used to be `except Exception: return
    False`, which printed a silently different stamp; any other error now propagates."""
    from datetime import date as _date
    try:
        d = _date.fromisoformat(str(data_through)[:10])
    except ValueError:
        return "NOT_APPLICABLE"
    import zoneinfo
    try:
        from v3.u350.market_calendar import latest_completed_session
        last = latest_completed_session(generated_at)
    except (ImportError, zoneinfo.ZoneInfoNotFoundError, ValueError):
        return "UNAVAILABLE"
    return "LAST_COMPLETED" if d == last else "NOT_LAST"


_STRIP_TEXT = {
    "en": {"LAST_COMPLETED": " (last completed U.S. trading day)", "UNAVAILABLE": " (trading-day status unavailable)",
           "form": "Data through {x}{tag}; generated at {d} {t} UTC."},
    "fr": {"LAST_COMPLETED": " (dernière séance boursière américaine terminée)", "UNAVAILABLE": " (statut de la séance boursière indisponible)",
           "form": "Données jusqu’au {x}{tag}\u00a0; générées le {d} à {t} UTC."},
}


def freshness_strip(data_through: str | None = None, generated_at=None, lang: str = "en") -> str:
    """The standard stamp for DATA-BEARING pages (2026-09-15 form, QA-G3): per-ARTIFACT inputs —
    'Data through X; generated at Y UTC.' The phrase '(last completed U.S. trading day)' is added ONLY
    when X is the last completed session at generation time under the NYSE calendar; an artifact whose
    data lags is never described as current. When the calendar cannot answer, the stamp says
    '(trading-day status unavailable)' instead of silently dropping the tag. data_through defaults to the
    signal-snapshot date (the artifact of the signal pages); pages built from another artifact pass that
    artifact's own date. generated_at is the render time (UTC) of THIS page. lang: 'en' (default) or 'fr'."""
    from datetime import datetime as _dt, timezone as _tz
    T = _STRIP_TEXT[lang]
    gen = generated_at or _dt.now(_tz.utc)
    if gen.tzinfo is None:
        gen = gen.replace(tzinfo=_tz.utc)
    x = data_through or _data_through_date()
    tag = T.get(_session_status(x, gen), "")
    g = gen.astimezone(_tz.utc)
    return T["form"].format(x=x, tag=tag, d=g.strftime("%Y-%m-%d"), t=g.strftime("%H:%M"))


def wrap_tables(html: str, label: str = "data table") -> str:
    """Wrap every <table> in an accessible horizontal-scroll region (QA-06): keyboard-focusable
    (tabindex=0), labelled, overflow-x:auto — columns stay reachable at narrow viewports without
    hiding or clipping content. Idempotent: already-wrapped tables are left alone."""
    out, i, n = [], 0, 0
    for m in re.finditer(r"<table\b[^>]*>.*?</table>", html, re.S | re.I):
        before = html[i:m.start()]
        already = before.rstrip().endswith('tabindex="0">')
        out.append(before)
        if already:
            out.append(m.group(0))
        else:
            n += 1
            out.append(f'<div class="table-wrap" role="region" aria-label="{label} {n}" tabindex="0">{m.group(0)}</div>')
        i = m.end()
    out.append(html[i:])
    return "".join(out)


TABLE_WRAP_CSS = ".table-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%;margin:0 0 6px}.table-wrap:focus{outline:2px solid #00E676;outline-offset:2px}.table-wrap table{min-width:560px}pre{overflow-x:auto;max-width:100%}body{overflow-wrap:anywhere}"


def responsive_research_page(html: str) -> str:
    """Apply the shared table treatment without altering canonical mission text."""
    protected = []

    def keep(match):
        protected.append(match.group(0))
        return f'<!-- preserved-mission-{len(protected)-1} -->'

    html = re.sub(r'<!-- mv-html:begin -->.*?<!-- mv-html:end -->', keep, html, flags=re.S)
    html = wrap_tables(html, 'Research data table')
    for i, content in enumerate(protected):
        html = html.replace(f'<!-- preserved-mission-{i} -->', content)
    html = re.sub(r'<style id="research-responsive">.*?</style>\n?', '', html, flags=re.S)
    css = TABLE_WRAP_CSS + 'pre,.table-wrap{box-sizing:border-box}img,svg{max-width:100%}.card,.panel,section{min-width:0}'
    return html.replace('</head>', f'<style id="research-responsive">{css}</style>\n</head>', 1)


def updated_strip() -> str:
    """Strip for PROSE pages (methodology, tour, signal review): they
    carry copy, not snapshots — 'Updated YYYY-MM-DD'."""
    from datetime import datetime, timezone
    return f"Updated {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"


def footer_stamp_html(stamp: str) -> str:
    """The page's ONE freshness stamp as a small subdued footer line
    (2026-08-07 order: the stamp never renders in the header — pages
    without their own in-content freshness box carry exactly this line,
    directly above build_footer(), wording passed through verbatim).
    Deliberately OUTSIDE <footer class="buildinfo"> — the stamp guards
    strip buildinfo before counting."""
    return (f'<div class="ftr-stamp" style="font-family:\'JetBrains '
            f'Mono\',monospace;font-size:11px;color:#718096;'
            f'margin:18px 0 0;line-height:1.6">{escape(stamp)}</div>')


def update_due_warning(generated_at=None) -> str:
    """A saved page warns on its own if a later scheduled publication is missed."""
    from datetime import datetime, timedelta, timezone
    from v3.lab.replay_check import ANALYSIS_ZONE
    now = (generated_at or datetime.now(timezone.utc)).astimezone(ANALYSIS_ZONE)
    # Match check_public_freshness.expected_after. A build at or after 17:00
    # covers that slot, even during the two-hour completion allowance.
    slot = now.replace(hour=17, minute=0, second=0, microsecond=0)
    while slot <= now or slot.weekday() >= 5:
        slot += timedelta(days=1)
    deadline = int((slot + timedelta(hours=2)).timestamp() * 1000)
    return ('<script data-public-freshness-deadline="' + str(deadline) + '">'
            '(function(){function check(){if(Date.now()<=' + str(deadline) +
            '||document.getElementById("public-update-overdue"))return;'
            'var n=document.createElement("div");n.id="public-update-overdue";'
            'n.setAttribute("role","status");'
            'n.style.cssText="padding:14px 20px;background:#fff3cd;color:#493600;border-bottom:2px solid #b8860b;font:16px/1.5 sans-serif";'
            'n.textContent="Scheduled website update overdue. This page is a saved snapshot. Check its displayed data dates before using it.";'
            'document.body.prepend(n);}check();setInterval(check,60000);})();</script>')


def build_footer() -> str:
    """The demoted raw build timestamp + daily evidence block root, small
    mono, for auditors' ledger cross-reference. The ONLY place a raw build
    UTC timestamp may appear (site-walk enforces this). Label names the
    exact cryptographic object (ORDER 2026-09-02A B3-ii, relabeled under
    the 2026-09-05B C2 identity guard): field root_sha256 of the latest
    docs/ledger/{DATE}.json daily evidence block = sha256 over the
    sorted-keys JSON dump of that day's entries (producer
    v3/web/render_why_json.build_endpoints). It is a DIFFERENT object from
    the Verified Research Ledger daily_root (yuclaw-trust; sha256 of the
    sorted content hashes joined by '|'), which pages label
    "evidence-ledger root", and from the registry chain head. Two distinct
    cryptographic objects never share a visible label (consumer-posture
    gate P5 enforces all three separations)."""
    from datetime import datetime, timezone
    root, block_date = "n/a", ""
    try:
        led = sorted((Path(__file__).resolve().parents[2] / "docs" /
                      "ledger").glob("*.json"))
        if led:
            blk = json.loads(led[-1].read_text())
            root = blk["root_sha256"][:12]
            block_date = blk.get("date") or led[-1].stem
    except Exception:                                 # noqa: BLE001
        pass
    generated_at = datetime.now(timezone.utc)
    return (f'<footer class="buildinfo" style="font-family:\'JetBrains '
            f'Mono\',monospace;font-size:10px;color:#4A5568;'
            f'margin:18px 0 6px">build '
            f'{generated_at.strftime("%Y-%m-%d %H:%M")} UTC · '
            f'daily evidence block root {root} (block {block_date})</footer>' + update_due_warning(generated_at))


def site_header_html(subtitle: str = "", active: str = "") -> str:
    """Use the Financial AI product switcher, including for pages with a parent base URL."""
    styles = """.yc-top,.yc-top *{box-sizing:border-box}
.yc-top{position:relative;z-index:10;background:#0b1017;color:#d2dbe5;border-bottom:1px solid #25313d;font:550 14px/1.4 Inter,system-ui,sans-serif;letter-spacing:-.015em}
.yc-top .yc-inner{width:min(90%,1180px);margin:auto;min-height:74px;display:flex;align-items:center;justify-content:space-between;gap:14px}
.yc-top a{color:inherit;text-decoration:none;display:inline-flex;justify-content:center;align-items:center;gap:8px;white-space:nowrap}
.yc-top .yc-word{color:white;font-size:22px;font-weight:880;letter-spacing:-.055em;gap:0}
@media(max-width:480px){
 .container .crow{grid-template-columns:minmax(0,1fr) auto;gap:5px 10px;margin:14px 0}
 .container .crow .cname{grid-column:1;overflow-wrap:anywhere}
 .container .crow .cval{grid-column:2;grid-row:1}
 .container .crow .cbarwrap,.container .crow .cnote{grid-column:1/-1}
 .container .grid,.container .tiers,.container .fornot,.container .recv{grid-template-columns:minmax(0,1fr)}
 .container div[style*="flex:1;min-width:2"]{min-width:min(100%,240px)!important;overflow-wrap:anywhere}
}
.yc-top .yc-symbol{display:block;background:#f5faf8;border-radius:10px;width:36px;height:36px;margin-right:10px;flex-shrink:0}
@media(max-width:745px){.yc-top .yc-symbol{width:30px;height:30px;border-radius:8px;margin-right:7px}}
@media(max-width:380px){.yc-top .yc-brand .yc-ver,.yc-top .yc-word .yc-ver{font-size:9px;margin-left:5px;padding:2px 4px}.yc-top .yc-inner .yc-word{font-size:16px}.yc-top .yc-end a{padding-left:2px;font-size:11px}}
.yc-top .yc-word b{font-weight:inherit;color:#18e78b}
.yc-ver{font:500 11px/1.45 ui-monospace,monospace;margin-left:13px;color:#a4b1c2;border:1px solid #34404e;border-radius:5px;padding:3px 7px;letter-spacing:.01em}
.yc-switch{display:flex;align-self:stretch;gap:clamp(19px,3vw,47px)}
.yc-top .yc-switch a{position:relative;color:#b0becf;font-weight:560;padding:0 2px}
.yc-top svg{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.65;stroke-linecap:round;stroke-linejoin:round}
.yc-top .yc-switch a[aria-current],.yc-top a:hover{color:#55edb1}
.yc-top .yc-switch a[aria-current]:after{content:"";position:absolute;bottom:-1px;left:0;right:0;height:2px;background:currentColor}
.yc-top .yc-end{display:flex;justify-content:flex-end;min-width:140px}
.yc-end a{padding:9px 0 9px 12px;font-size:13px}
.yc-top a:focus-visible,.yc-menu summary:focus-visible,.yc-menu a:focus-visible{outline:2px solid #ffe09b;outline-offset:3px}
@media(max-width:890px){.yc-top .yc-end{min-width:auto}.yc-switch{gap:20px}.yc-top .yc-inner{width:93%}.yc-top .yc-word{font-size:20px}.yc-top .yc-switch a{font-size:13px}}
@media(max-width:745px){.yc-top .yc-inner{width:90%;flex-wrap:wrap;min-height:0;gap:0;padding-top:9px}.yc-switch{order:3;justify-content:space-between;width:100%;height:45px;gap:4px}.yc-top .yc-switch a{font-size:13px;padding:0}.yc-top .yc-switch svg{display:none}.yc-top .yc-word{font-size:19px}.yc-ver{font-size:10px;margin-left:8px}.yc-end a{font-size:12px}}
@media(max-width:365px){.yc-top .yc-switch a{font-size:11.5px}}
.yc-top .yc-switch a:last-child[aria-current]{color:#abc3ff}
.yc-top .yc-switch a[aria-current]{font-weight:700}
@media(max-width:745px){.yc-top .yc-inner{padding-top:4px}.yc-end a{min-height:44px}.yc-top .yc-switch a{min-height:44px}}
.yc-menu{display:flex;align-items:center;gap:clamp(15px,2.5vw,36px);position:relative;margin:0 0 26px;padding:14px 0;border-bottom:1px solid #1e2935;font-size:13px;color:#b8c5d4;line-height:1.45;z-index:6}
.yc-menu a,.yc-menu summary{color:inherit;text-decoration:none;white-space:nowrap;cursor:pointer}.yc-menu a:hover,.yc-menu summary:hover,.yc-menu details[open] summary{color:#50edaf}
.yc-menu summary{list-style:none;display:flex;align-items:center;gap:8px}.yc-menu summary::-webkit-details-marker{display:none}.yc-menu summary:after{content:"";width:5px;height:5px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:translateY(-1px) rotate(45deg)}
.yc-menu details:last-child{margin-left:auto}.yc-panel{position:absolute;top:calc(100% - 6px);padding:8px;background:#17212e;border:1px solid #354153;border-radius:11px;box-shadow:0 12px 32px #0008;min-width:175px}
.yc-menu details:last-child .yc-panel{right:0}.yc-panel a{display:block;padding:10px;border-radius:6px}.yc-panel a:hover{background:#1f3041}
.site-hdr{position:relative;z-index:15;font:500 14px/1.5 Inter,system-ui,sans-serif;text-align:left;letter-spacing:normal;margin:0 0 20px;isolation:isolate}
.site-hdr .yc-inner{width:100%}
.site-hdr .yc-top{background:transparent}
.site-hdr .yc-top a,.site-hdr .yc-menu a{text-transform:none;border:none;background:transparent;box-shadow:none}
.site-hdr .yc-menu{margin:0 0 14px;flex-wrap:wrap}
.site-hdr .yc-menu details,.site-hdr .yc-menu summary{position:static;border:0;padding:0;margin:0;box-shadow:none;background:none;font:inherit}
.site-hdr .yc-menu details:last-child{margin-left:auto}
.yc-menu summary::before{content:none}
.site-hdr .yc-menu a[aria-current],.site-hdr .yc-menu details:has([aria-current]) summary{color:#54efac;font-weight:660}
.site-hdr .yc-menu .yc-panel{z-index:19;line-height:1.5}
.yc-sub{font:550 12px/1.5 ui-monospace,monospace;color:#a9baca;letter-spacing:.025em}
@media(max-width:745px){.site-hdr .yc-menu{display:grid;grid-template-columns:repeat(3,auto);justify-content:space-between;gap:4px;padding:5px 0;font-size:12px}.site-hdr .yc-menu details:last-child{margin:0}.site-hdr .yc-menu>a,.site-hdr .yc-menu summary{display:flex;min-height:38px;align-items:center}.site-hdr .yc-menu .yc-panel{left:0;right:auto;width:100%;max-height:55vh;overflow:auto}.site-hdr .yc-panel a{white-space:normal}}
@media(max-width:470px){.site-hdr .yc-menu{grid-template-columns:1fr 1fr;gap:0}}
@media print{.site-hdr{display:none}}
"""
    bar = f"""<div class="yc-top"><div class="yc-inner">
<a class="yc-word" href="index.html" aria-label="YuClaw home"><img class="yc-symbol" src="yuclaw-human-trace-symbol-transparent.png" alt="" width="36" height="36">YU<b>CLAW</b><span class="yc-ver">{escape(VERSION)}</span></a>
<div role="navigation" aria-label="Products" class="yc-switch">
<a href="index.html" aria-current="true"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 3v18h18M6 15l5-6 4 3 6-8M16 4h5v5"/></svg>Financial AI</a>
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
<details name="research"><summary>Resources</summary><div class="yc-panel"><a href="methodology.html">Methodology</a><a href="https://github.com/YuClawLab/yuclaw-trust">Ledger</a><a href="https://pypi.org/project/yuclaw/">PyPI</a><a href="tour.html">5-minute tour</a><a href="index.html#about">About YUCLAW</a></div></details>
</div>"""
    if active and active != "index.html":
        link = f'href="{escape(active)}"'
        bar = bar.replace(link, link + ' aria-current="page"', 1)
    caption = f'<div class="yc-sub">{escape(subtitle)}</div>' if subtitle and active != 'evidence_scoreboard.html' else ''
    return f"""
    <div class="site-hdr"><style>{styles}</style>
      <div class="hdr-nav">{bar}</div>
      {caption}
    </div>"""


# The approved C6 status sentence. VERBATIM wherever C6 status appears —
# do not paraphrase, shorten, or update outside a dedicated methodology order.
C6_APPROVED_SENTENCE = (
    "rareness confirmed OOS 2026-07-06 (22% fire rate, n=9 held-out); "
    "sign confirmation pending (elevated arm n=2; accrual live from 2026-07-16)"
)

# ---------------------------------------------------------------------------
# Part H — proven / not proven / accruing (single source, four pages)
# ---------------------------------------------------------------------------
STATUS_PROVEN = [
    "Replay checks the core expected tables and bundled ledger consistency; external provenance requires a separately acquired ledger",
    "Ledger anchored daily — sha-256 daily roots committed to a public git repository before pages update",
    "Evidence traces to filings — every accepted event carries a source URL, accession number, and verified excerpt",
    "Coverage measured — SEC-filer weight per lens is stated as measured, never rounded up",
    "Snapshots are point-in-time — daily as-of writes, zero retroactive edits (outage window disclosed, not repaired)",
    "Evidence-tier names are never scored — enforced by positive gating and a standing negative check",
]
STATUS_NOT_PROVEN = [
    "Forward alpha — no spread, IC, or alpha significant at 5% with adequate power",
    f"C6 risk-gate sign — {C6_APPROVED_SENTENCE}",
    "Peer-model CAR lead — event-study lead over peer models is not established; live-era sample remains small",
]
STATUS_ACCRUING = [
    "Forward out-of-sample record — one period per trading day, accruing daily",
    "Matured CAR events — each accepted event matures into the event study after its forward window completes",
    "C6 elevated arm — live Form-4 ingestion since 2026-07-16 restores the insider stream to production inputs",
    "External replications — the replication log accrues as independent runs are reported",
]


def status_block_html() -> str:
    """The shared status block. Rendered identically on every page that calls it."""
    def li(items: list[str], mark: str, color: str) -> str:
        return "".join(
            f'<li style="margin:5px 0;color:#A0AEC0;font-size:12.5px;line-height:1.55">'
            f'<span style="color:{color};font-weight:700">{mark}</span> {escape(x)}</li>'
            for x in items)
    col = (
        '<div style="flex:1;min-width:250px">'
        '<div style="font-size:10px;text-transform:uppercase;letter-spacing:1px;color:{c};margin-bottom:6px">{h}</div>'
        '<ul style="list-style:none;padding:0">{body}</ul></div>'
    )
    return f"""
    <div style="background:#151A23;border:1px solid #1E232D;border-radius:12px;padding:22px;margin-bottom:20px" id="status-block">
      <div style="font-size:13px;font-weight:700;color:#FFF;margin-bottom:8px">Status — proven · not proven · accruing</div>
      <p style="font-size:11.5px;color:#718096;margin:0 0 10px">
        Rendered from one shared source (<code>v3/web/useful_blocks.py</code>) on every page that shows it,
        so the copies cannot drift. Statuses are measured, not aspirational.
      </p>
      <div style="display:flex;gap:22px;flex-wrap:wrap">
        {col.format(c="#00E676", h="Proven (verifiable today)", body=li(STATUS_PROVEN, "✓", "#00E676"))}
        {col.format(c="#FF3366", h="Not proven", body=li(STATUS_NOT_PROVEN, "✗", "#FF3366"))}
        {col.format(c="#FBA94B", h="Accruing", body=li(STATUS_ACCRUING, "·", "#FBA94B"))}
      </div>
    </div>"""


# ---------------------------------------------------------------------------
# Part B — "Use YUCLAW in your research" (Dashboard + Lab + Canada + Open Index)
# ---------------------------------------------------------------------------
SUNCOR_TRACE_HREF = "trace_su.html"


# ---------------------------------------------------------------------------
# Current guide, historical PDFs, and the local workbench (8.0.1 C05 / C07 / C12).
# ONE source for the landing generator and for tools/yuclaw_stage_static_surfaces.py
# (which restages these static fragments on a candidate site without the database).
GUIDE_URL = "https://github.com/YuClawLab/yuclaw-brain/blob/main/v8/workbench/resources/OPERATOR_GUIDE.md"
USER_GUIDE_DIR = "https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/guide/v8"     # the v8 user guides (EN + FR; software 8.0.1); the PDFs are also served by Pages under guide/v8/
USER_GUIDE_LABEL = "User Guide / Guide utilisateur (v8 \u00b7 8.0.1)"
GUIDE_MARK, WORKBENCH_MARK, FOOTER_GUIDE_MARK = "STATIC:guide-links", "STATIC:workbench-card", "STATIC:footer-guides"


def _marked(name: str, html: str) -> str:
    return f"<!-- {name} BEGIN -->{html}<!-- {name} END -->"


def guide_links_html() -> str:
    """The maintained CURRENT guide is the primary route; the earlier PDFs stay at their advertised, versionless addresses
    (release-manifest rule B4) and are labelled as history with their real scope and length. Until 8.0.0 this line offered the
    version-5-era PDF as "the" guide and called its 12 pages six."""
    return _marked(GUIDE_MARK, '<p style="font-size:12px;color:#A0AEC0;margin:10px 0 0">'
                   f'<a href="https://github.com/YuClawLab/yuclaw-brain/blob/{VERSION}/guides/v10/README.md">v10 English</a> · '
                   f'<a href="https://github.com/YuClawLab/yuclaw-brain/blob/{VERSION}/guides/v10/FR.md" lang="fr">v10 Français</a><br>'
                   '<a href="https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/guide/v9/GUIDE_EN.md">v9 English</a> · <a href="https://github.com/YuClawLab/yuclaw-brain/blob/main/docs/guide/v9/GUIDE_FR.md">v9 Français</a><br>'
                   f'\U0001F4D6 {USER_GUIDE_LABEL}: <a href="{USER_GUIDE_DIR}/YUCLAW-v8-User-Guide-EN.md">English</a> '
                   '(<a href="guide/v8/YUCLAW-v8-User-Guide-EN.pdf">PDF</a>) \u00b7 '
                   f'<a href="{USER_GUIDE_DIR}/YUCLAW-v8-User-Guide-FR.md">Fran\u00e7ais</a> (<a href="guide/v8/YUCLAW-v8-User-Guide-FR.pdf">PDF</a>) \u00b7 '
                   f'<a href="{GUIDE_URL}">\U0001F4D6 Workbench foundation guide (v8, English)</a>'
                   ' — install, workspaces, roles, the local workbench, the four modules, export and verification; the same text ships in the package '
                   '(<code>yuclaw workbench guide</code>). · <a href="tour.html">5-minute command-line tour</a> · '
                   'Earlier PDF guides — historical: written for the version 5 command line, 12 pages, not updated for v8: '
                   '<a href="YUCLAW_User_Guide.pdf">English</a> · <a href="YUCLAW_Guide_Utilisateur_FR.pdf">Fran\u00e7ais</a></p>')


def footer_guide_links_html() -> str:
    return _marked(FOOTER_GUIDE_MARK, '<a href="#install">Installation guides</a><a href="#archived-guides">Earlier manuals</a>')


def workbench_card_html() -> str:
    """What v8 added, where it runs, how to start it, and its actual status — in plain language."""
    pre = ("# Earlier workbench example using PyPI 9.1.0 in a separate environment\n"
           "pip install yuclaw==9.1.0\n"
           "yuclaw workbench selftest                                  # checks this installation in a temporary fictional workspace\n"
           "yuclaw workbench principals init --workspace ~/yuclaw-ws   # optional: roles for the four modules; prints the first administrator's credential once\n"
           "yuclaw workbench serve --workspace ~/yuclaw-ws             # then open http://127.0.0.1:8765  (Ctrl-C stops it)\n"
           "yuclaw workbench guide                                     # the full guide, from the package")
    return _marked(WORKBENCH_MARK, f"""
    <div class="card" id="workbench">
      <div class="card-title">Research briefs (v9), built on the local workbench (v8)</div>
      <p>Version 9 adds sentence inspection, brief composition, tracked edits and translations, imported provenance records, portable verification and operation counts. It does not include live model-generation or watermark-detection connectors.</p>
      <p style="font-size:13px;color:#A0AEC0;line-height:1.7">
        This website is the <strong style="color:#E2E8F0">research-content site</strong>: evidence, labs and records you can read and re-compute.
        The v8 <strong style="color:#E2E8F0">workbench</strong> is a different thing: an application that runs <strong style="color:#E2E8F0">on your own computer</strong>
        (it binds 127.0.0.1 only; your data stays in the folder you name; there is no hosted service and no account). It traces one financial commitment from an exact
        source passage through a typed, frozen claim, its revisions, exact calculation, history and review to an export that a fresh workspace re-verifies.
        Four modules work on the same records: <strong style="color:#E2E8F0">SHD</strong> Distillation Shield (protected evidence intake),
        <strong style="color:#E2E8F0">EVO</strong> Evolution Evidence Audit (what changed in an AI system, and which evidence still applies),
        <strong style="color:#E2E8F0">COM</strong> Research Commons Guard (a fair, bounded review queue) and
        <strong style="color:#E2E8F0">PRC</strong> Independent Practice (attempt first, then compare).
      </p>
      <pre style="background:#0B0E14;padding:14px;border-radius:8px;border:1px solid #1E232D;font-family:JetBrains Mono,monospace;font-size:12.5px;color:#E2E8F0;overflow-x:auto">{pre}</pre>
      <p style="font-size:12px;color:#A0AEC0;margin-top:10px;line-height:1.6">
        In the browser: load a fictional example on the Workspace page, follow its seven steps, build the export, then verify it in a second, fresh workspace
        (<a href="{GUIDE_URL}" style="color:#00E676">current guide</a>).
        <strong style="color:#E2E8F0">Status: experimental, local, owner-operated.</strong> Including the modules activates nothing — no role, approval, budget or study exists until you set one up.
        Protected SHD admission needs Linux with Landlock; on macOS, Windows or a kernel without it that one route stays closed and everything else works.
        No independent security review has been performed, and no user study: human benefit is PENDING. What has and has not been demonstrated is on the
        <a href="evidence_scoreboard.html" style="color:#00E676">evidence scoreboard</a>, under its own as-of time.
      </p>
    </div>""")


def use_in_research_html(packet_href: str | None = None,
                         guide_link: bool = False) -> str:
    """Three paths, three lines each. packet_href: this page's evidence packet
    (None on pages without one — the citation path then links the Lab packet).
    guide_link: landing only — adds the User Guide (PDF) line to the block."""
    cite_href = packet_href or "validation_lab.html#evidence-packet"
    guide = guide_links_html() if guide_link else ""
    return f"""
    <div style="background:#151A23;border:1px solid #1E232D;border-radius:12px;padding:22px;margin-bottom:20px" id="use-in-research">
      <div style="font-size:13px;font-weight:700;color:#FFF;margin-bottom:8px">Use YUCLAW in your research</div>
      <div style="display:flex;gap:18px;flex-wrap:wrap">
        <div style="flex:1;min-width:240px">
          <div style="font-size:12px;color:#E2E8F0;font-weight:700;margin-bottom:4px">1 · Verify the record</div>
          <p style="font-size:12px;color:#A0AEC0;line-height:1.6;margin:0">
            <code>pip install yuclaw==9.1.0</code> then <code>yuclaw replay-lab</code> for the legacy published bundle. The current website bundle uses explicit timezone binding; use the standalone verifier below.<br>
            Current data: <a href="https://yuclaw.ca/replay/replay_lab.py">download the current standalone verifier</a>
            (stdlib only) against the published bundle.<br>
            Exit 0 = core tables reproduced and bundled ledger consistency checked; external provenance is separate. <a href="replication.html">How to report a replication →</a>
          </p>
        </div>
        <div style="flex:1;min-width:240px">
          <div style="font-size:12px;color:#E2E8F0;font-weight:700;margin-bottom:4px">2 · Inspect one evidence trace</div>
          <p style="font-size:12px;color:#A0AEC0;line-height:1.6;margin:0">
            One real Suncor 6-K, end to end:<br>
            filing → exhibit → extracted prose → event type → grade → C6 posture.<br>
            <a href="{SUNCOR_TRACE_HREF}">Open the trace →</a> ·
            <a href="examples/evidence_memo_su.md">example evidence memo (Suncor) →</a>
          </p>
        </div>
        <div style="flex:1;min-width:240px">
          <div style="font-size:12px;color:#E2E8F0;font-weight:700;margin-bottom:4px">3 · Cite a research lens</div>
          <p style="font-size:12px;color:#A0AEC0;line-height:1.6;margin:0">
            Every evidence packet ships a ready citation snippet<br>
            (version, data-through, build date, source commit).<br>
            <a href="{cite_href}">Get the citation →</a>
          </p>
        </div>
      </div>
      {guide}
    </div>"""


# ---------------------------------------------------------------------------
# Part A — evidence packet block + citation snippet (Lab / Open Index / Canada)
# ---------------------------------------------------------------------------
def citation_snippet(page_label: str, data_through: str, built: str, commit: str) -> str:
    """The locked citation template (plain text, shown verbatim + shipped in packets)."""
    return (f"YUCLAW {page_label}, {VERSION}, data through {data_through}, "
            f"built {built}, commit {commit[:12]}; evidence-tier names excluded "
            f"from scoring universe.")


def packet_block_from_manifest(kind: str) -> str:
    """Render the packet block from docs/packets/manifest.json; empty string
    when the packet has not been built yet (never a broken link)."""
    m = load_packet_manifest(kind)
    if not m:
        return ""
    return packet_block_html(m["page_label"], f"packets/{m['zip']}", m["files"],
                             m["data_through"], m["built"], m["commit"])


def packet_block_html(page_label: str, packet_href: str, contents: list[str],
                      data_through: str, built: str, commit: str) -> str:
    """"Download evidence packet" card. contents: human list of files inside."""
    cite = citation_snippet(page_label, data_through, built, commit)
    items = "".join(f"<li style='margin:3px 0'>{escape(x)}</li>" for x in contents)
    return f"""
    <div style="background:#151A23;border:1px solid #1E232D;border-radius:12px;padding:22px;margin-bottom:20px" id="evidence-packet">
      <div style="font-size:13px;font-weight:700;color:#FFF;margin-bottom:8px">Download evidence packet</div>
      <p style="font-size:12px;color:#A0AEC0;margin:0 0 8px;line-height:1.6">
        Everything this page derives, as files — YUCLAW-derived data only (derived statistics,
        counts, classifications; never raw vendor price/options data). Regenerated in the daily chain.
      </p>
      <p style="margin:0 0 10px">
        <a href="{packet_href}" download
           style="display:inline-block;background:#00E676;color:#0B0E14;font-weight:800;font-size:13px;
                  padding:8px 16px;border-radius:8px;text-decoration:none">Download packet (.zip)</a>
      </p>
      <ul style="list-style:none;padding:0;font-size:11.5px;color:#718096;font-family:JetBrains Mono,monospace">
        {items}
        <li style='margin:3px 0'>METADATA.json — data-through, build date, source commit, evidence-ledger root, methodology version, scope, known limitations</li>
        <li style='margin:3px 0'>CITATION.txt — the snippet below</li>
      </ul>
      <div style="margin-top:10px;background:#151A23;border:1px solid #1E232D;border-radius:8px;padding:10px 14px">
        <div style="font-size:10px;text-transform:uppercase;letter-spacing:1px;color:#718096;margin-bottom:4px">Cite this page</div>
        <code style="font-size:11.5px;line-height:1.5;display:block;white-space:normal">{escape(cite)}</code>
      </div>
    </div>"""
