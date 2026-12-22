"""Add a dated holdings snapshot from an archived document (V10 R03-26 W02/W03). Projects → a project → "Add a holdings snapshot" /
"Ajouter un relevé d'avoirs". Draft research only.

A snapshot is the existing typed record (etfrel schema yuclaw.etf-holdings/1, record kind ETF_HOLDINGS) read from ONE document pinned
in this workspace's source index:
  CSV    a sponsor's full holdings file, parsed by the existing etf.parse_blackrock_csv (equity lines become DIRECT_EQUITY keyed by an
         issuer only when you map the ticker or name to one; otherwise by listing line; cash lines become CASH; others OTHER);
  LINES  typed statement lines you read from the document (for example a fund's schedule of investments): each line's quotation must
         be found in the same document; a swap's index constituents are recorded as references, never as owned shares.
The fund's exchange, share class and trading currency and the weight basis (the document's denominator) are required. Weights are
fractions of that denominator and are never rescaled: a remainder is kept as an UNKNOWN position 'not attributed in this document'.
Saving a snapshot for a fund that already has one in the project saves a new revision, so links saved against the old one show stale."""
from __future__ import annotations

import re
from decimal import Decimal as D, InvalidOperation

from v9.delta import isolation as _ISO                 # R03-48 wp: CSV text is parsed only by the protected reader
from v9.delta import desk as K, etf as EF, etfcmp_view as EC, etfrel as ER, funding_view as FV, project_view as V, research as R, rproject as P, workspace as w
from v9.delta.contracts import DeltaRefusal

e = K.esc
T = {"en": {"h": "Add a holdings snapshot", "lead": "Read one dated holdings statement from an archived document of this workspace into typed positions. Weights stay fractions of the document's own denominator and are never rescaled; what the document does not attribute stays unattributed. A swap's index constituents are references, not owned shares.",
            "doc": "Document", "mode": "How to read it", "CSV": "sponsor full holdings file (CSV)", "LINES": "typed statement lines", "fund": "Fund ticker", "mic": "Exchange (MIC)", "cls": "Share class / unit class", "ccy": "Trading currency",
            "asof": "Holdings date", "asofq": "Quotation stating that date (statement lines)", "basis": "Weight basis (denominator)", "basisq": "Quotation stating the denominator (optional)", "cov": "Coverage", "COMPLETE": "complete statement", "PARTIAL": "partial (e.g. top holdings only)",
            "map": "Issuer mapping, one per line: TICKER or NAME = issuer key (your declaration)", "lines": "Statement lines, one per line: TYPE | weight % | label | quotation from the document | ref: KEY=index weight %; …",
            "preview": "Preview", "save": "Save this snapshot (draft)", "snap": "Snapshots in this project", "none": "None.", "pos": "Positions", "type": "Type", "w": "Weight", "label": "Label", "key": "Issuer / line", "quote": "Quotation",
            "coverage": "Coverage of this snapshot", "total": "Positions total", "attr": "Attributed to an issuer", "lineonly": "Listing line only (no issuer mapped)", "cash": "Cash", "notattr": "Not attributed to an issuer", "swapx": "Economic exposure through swaps", "unknown": "unknown (not computed)",
            "remainder": "not attributed in this document", "stated_total": "Weights as stated in the document total", "draft": "Draft only. Not an account, ownership or recommendation.", "revision": "a new revision of the existing snapshot for this fund"},
     "fr": {"h": "Ajouter un relevé d'avoirs", "lead": "Lire un relevé d'avoirs daté d'un document archivé de cet espace en positions typées. Les pondérations restent des fractions du dénominateur du document et ne sont jamais rééchelonnées ; ce que le document n'attribue pas reste non attribué. Les constituants d'indice d'un swap sont des références, pas des actions détenues.",
            "doc": "Document", "mode": "Mode de lecture", "CSV": "fichier complet des avoirs du promoteur (CSV)", "LINES": "lignes typées du relevé", "fund": "Symbole du fonds", "mic": "Bourse (MIC)", "cls": "Catégorie de parts", "ccy": "Devise de négociation",
            "asof": "Date des avoirs", "asofq": "Citation indiquant cette date (lignes du relevé)", "basis": "Base de pondération (dénominateur)", "basisq": "Citation indiquant le dénominateur (facultatif)", "cov": "Couverture", "COMPLETE": "relevé complet", "PARTIAL": "partiel (p. ex. principaux titres)",
            "map": "Correspondance des émetteurs, une par ligne : SYMBOLE ou NOM = clé d'émetteur (votre déclaration)", "lines": "Lignes du relevé, une par ligne : TYPE | pondération % | libellé | citation du document | ref: CLÉ=pondération d'indice % ; …",
            "preview": "Aperçu", "save": "Enregistrer ce relevé (brouillon)", "snap": "Relevés de ce projet", "none": "Aucun.", "pos": "Positions", "type": "Type", "w": "Pondération", "label": "Libellé", "key": "Émetteur / ligne", "quote": "Citation",
            "coverage": "Couverture de ce relevé", "total": "Total des positions", "attr": "Attribué à un émetteur", "lineonly": "Ligne de cotation seulement (aucun émetteur associé)", "cash": "Trésorerie", "notattr": "Non attribué à un émetteur", "swapx": "Exposition économique par swaps", "unknown": "inconnue (non calculée)",
            "remainder": "non attribué dans ce document", "stated_total": "Les pondérations indiquées dans le document totalisent", "draft": "Provisoire uniquement. Ni compte, ni propriété, ni recommandation.", "revision": "une nouvelle révision du relevé existant pour ce fonds"}}
REFUSALS = {"en": {"ETF_IDENTITY": "State the fund's exchange, share class and trading currency. Nothing was saved.", "ETF_INPUT": "A holdings snapshot needs its date, its weight basis (the document's denominator) and valid weights. Nothing was saved.",
                   "QUOTE_NOT_IN_SOURCE": "A quotation was not found in the chosen document. Nothing was saved.", "NO_DOCUMENT": "That document is not on file. Nothing was saved.", "ETF_HOLDINGS": "This file is not a sponsor holdings file this page can read. Nothing was saved.",
                   "PREVIEW_STALE": "The snapshot changed since it was shown. Nothing was saved."},
            "fr": {"ETF_IDENTITY": "Indiquez la bourse, la catégorie de parts et la devise de négociation du fonds. Rien n'a été enregistré.", "ETF_INPUT": "Un relevé d'avoirs exige sa date, sa base de pondération (le dénominateur du document) et des pondérations valides. Rien n'a été enregistré.",
                   "QUOTE_NOT_IN_SOURCE": "Une citation est introuvable dans le document choisi. Rien n'a été enregistré.", "NO_DOCUMENT": "Ce document est introuvable. Rien n'a été enregistré.", "ETF_HOLDINGS": "Ce fichier n'est pas un fichier d'avoirs de promoteur lisible ici. Rien n'a été enregistré.",
                   "PREVIEW_STALE": "Le relevé a changé depuis son affichage. Rien n'a été enregistré."}}
KEYS = ("sha", "mode", "fund", "mic", "cls", "ccy", "asof", "asofq", "basis", "basisq", "cov", "map", "lines")
MIC = {"Toronto Stock Exchange": "XTSE", "New York Stock Exchange Inc.": "XNYS", "NASDAQ": "XNAS"}


def t(k, lang):
    return T["fr" if lang == "fr" else "en"][k]


def refusal(exc, lang):
    if exc.code in ER.WEIGHT_REASONS:
        return ER.WEIGHT_REASONS[exc.code][lang == "fr"]
    return REFUSALS["fr" if lang == "fr" else "en"].get(exc.code, FV.refusal(exc, lang))


def _g(q, k):
    return EC._g(q, k)


def _pct(v: str, what: str) -> D:
    try:
        d = D(v.strip().replace(",", ".").rstrip("%").strip())
    except InvalidOperation:
        raise DeltaRefusal("ETF_INPUT", f"{what}: {v!r} is not a percentage") from None
    if not d.is_finite():
        raise DeltaRefusal("ETF_INPUT", f"{what}: not finite")
    if d and (d.adjusted() < -98 or d.adjusted() > 98 or len(d.as_tuple().digits) > 28):
        raise DeltaRefusal("ETF_INPUT", "unsupported percentage precision")
    return d / 100


def _mapping(text: str) -> dict:
    out = {}
    for line in (text or "").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
    return out


def snapshot(desk, q) -> dict:
    """The typed snapshot from the page's fields (nothing written). Raises a typed refusal."""
    sha = _g(q, "sha"); raw = EC._open(desk, sha); D_ = EC.docs(desk)
    if raw is None:
        raise DeltaRefusal("NO_DOCUMENT", "the document is not on file")
    idn = {"ticker": _g(q, "fund").strip().upper(), "exchange": _g(q, "mic").strip().upper(), "share_class": _g(q, "cls").strip(), "trading_currency": _g(q, "ccy").strip().upper()}
    mode = _g(q, "mode") or "CSV"; basis = _g(q, "basis"); cov = _g(q, "cov") or "COMPLETE"; mp = _mapping(_g(q, "map")); pos = []; stated_total = None
    if mode == "CSV":
        h = _parse_csv(raw)
        as_of, as_of_stmt = h["as_of"], {"state": "STATED", "basis": "FILE_HEADER 'Fund Holdings as of'"}
        for i, r_ in enumerate(h["rows"]):
            wt = str(D(r_["weight"]) / 100); line = f'{MIC.get(r_["exchange"], r_["exchange"] or "-")}:{r_["ticker"]}'
            base = {"weight": wt, "name": r_["name"], "ticker": r_["ticker"], "row": i, "market_currency": r_.get("market_currency")}
            if r_["asset_class"] == "Equity":
                iss = mp.get(r_["ticker"]) or mp.get(r_["name"])
                pos.append(base | {"type": "DIRECT_EQUITY", "issuer": iss, "issuer_mapping": "USER_DECLARED" if iss else None, "line": line})
            elif r_["asset_class"] == "Cash":
                pos.append(base | {"type": "CASH"})
            else:
                pos.append(base | {"type": "OTHER", "asset_class": r_["asset_class"]})
        stated_total = str(D(h["weight_total"]) / 100)
        _csv_extras(raw, pos)
    elif mode == "LINES":
        as_of = _g(q, "asof").strip(); aq = _g(q, "asofq")
        if not as_of:
            raise DeltaRefusal("ETF_INPUT", "a holdings snapshot states its as_of")
        if not aq or not EC.quote_found(desk, raw, aq):
            raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", "holdings date: the quotation is not in the document")
        qd = EC._date_in(aq)
        if qd and qd != as_of:
            raise DeltaRefusal("ETF_INPUT", f"holdings date {as_of} differs from {qd} in the quotation")
        as_of_stmt = {"state": "STATED", "quote": EC._norm(aq)}
        for n, line in enumerate(l_ for l_ in (_g(q, "lines") or "").splitlines() if l_.strip()):
            parts = [x.strip() for x in line.split("|")]
            if len(parts) < 4:
                raise DeltaRefusal("ETF_INPUT", f"statement line {n + 1}: TYPE | weight % | label | quotation")
            typ, wt, label, quote = parts[0].upper(), _pct(parts[1], f"line {n + 1}"), parts[2], parts[3]
            if typ not in ER.TYPES:
                raise DeltaRefusal("ETF_INPUT", f"line {n + 1}: position type must be one of {', '.join(ER.TYPES)}")
            if not EC.quote_found(desk, raw, quote):
                raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", f"line {n + 1}: the quotation is not in the document")
            p = {"type": typ, "weight": str(wt), "name": label, "quote": EC._norm(quote), "line_no": n + 1}
            if typ == "DIRECT_EQUITY":
                p["issuer"] = mp.get(label); p["issuer_mapping"] = "USER_DECLARED" if p["issuer"] else None
            if typ == "SWAP" and len(parts) > 4 and parts[4].lower().startswith("ref:"):
                refs = []
                for item in parts[4][4:].split(";"):
                    if "=" in item:
                        k, v = item.split("=", 1); refs.append({"issuer": mp.get(k.strip(), k.strip()), "name": k.strip(), "issuer_mapping": "USER_DECLARED" if k.strip() in mp else None, "weight": str(_pct(v, f"line {n + 1} reference")), "relationship": "REFERENCE_INDEX_CONSTITUENT (not owned)"})
                p["index_constituents"] = refs
            if typ == "HELD_FUND":
                p["fund"] = label
            pos.append(p)
        stated_total = str(sum((D(p["weight"]) for p in pos), D(0)))
    else:
        raise DeltaRefusal("ETF_INPUT", "choose how to read the document")
    if not basis:
        raise DeltaRefusal("ETF_INPUT", "a holdings snapshot states its weight_basis")
    bq = _g(q, "basisq")
    if bq and not EC.quote_found(desk, raw, bq):
        raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", "weight basis: the quotation is not in the document")
    rem = D(1) - D(stated_total)
    if rem > 0:
        pos.append({"type": "UNKNOWN", "weight": str(rem), "name": "not attributed in this document", "derived": "1 - stated weights total"})
    pub = D_.get(sha, {})
    snap = {"schema": ER.SCHEMA, "fund": idn["ticker"], "as_of": as_of, "weight_basis": basis, "identity": {k: v for k, v in idn.items() if k != "ticker"} | {"ticker": idn["ticker"], "basis": "DECLARED"},
            "coverage": cov, "positions": pos, "weights_stated_total": stated_total, "unattributed_remainder": str(rem) if rem > 0 else "0",
            "source": {"doc_sha256": sha, "bytes_verified": True, "url": pub.get("url"), "title": pub.get("title"), "form": pub.get("form"), "fictional": pub.get("fictional", False), "publication": {"date": pub.get("published"), "calendar": "UTC_END_OF_DAY"}, "read_as": mode},
            "as_of_statement": as_of_stmt, "weight_basis_statement": {"state": "STATED", "quote": EC._norm(bq)} if bq else {"state": "DECLARED"}, "issuer_mapping": {k: v for k, v in mp.items()}, "fictional": pub.get("fictional", False)}
    if not idn["ticker"]:
        raise DeltaRefusal("ETF_IDENTITY", "the fund's ticker is required")
    ER.validate(snap)
    # Keep sponsor CSV reproductions intact, including disclosed rounding residuals.
    # Neither a signed strategy nor a derivative snapshot qualifies for ordinary overlap.
    if mode == "LINES" and not any(p["type"] in ("SWAP", "HELD_FUND", "WRITTEN_OPTION") for p in pos):
        issue = ER.physical_weight_issue(snap)
        if issue:
            raise DeltaRefusal(issue, ER.WEIGHT_REASONS[issue][0])
    return snap


def _parse_csv(raw: bytes) -> dict:
    """R03-39 wc (repair): the supported sponsor CSV layout only. A file with the date line but another column layout (no 'Ticker,' header,
    a missing column, a weight that is not a number) is refused as ETF_HOLDINGS instead of failing with an untyped error."""
    try:
        h = EF.parse_blackrock_csv(raw.decode("utf-8-sig", "replace"))
        for r_ in h["rows"]:
            D(r_["weight"])
        return h
    except DeltaRefusal:
        raise
    except (StopIteration, KeyError, InvalidOperation, ValueError, IndexError, TypeError, AttributeError):
        raise DeltaRefusal("ETF_HOLDINGS", "the file is not in the supported sponsor holdings layout (date line, 'Ticker,' header with Name, Asset Class, Weight (%), Exchange and Currency columns)") from None


def _csv_extras(raw: bytes, pos: list):
    """Shares and market value of each parsed CSV line, read from the same file (kept as text; never recomputed)."""
    import csv, io
    lines = raw.decode("utf-8-sig", "replace").split("\n"); hdr = next(i for i, l in enumerate(lines) if l.startswith("Ticker,"))
    rows = [r for r in _ISO.csv_dicts("\n".join(lines[hdr:])) if r.get("Ticker") and r.get("Weight (%)") not in (None, "")]
    for r, p in zip(rows, pos):
        p["shares"] = (r.get("Shares") or "").strip() or None; p["market_value"] = (r.get("Market Value") or "").strip() or None


def _token(snap) -> str:
    return w.digest({"snapshot": snap, "route": "/project/holdings"})


PARTS = {"en": {"part": "of which", "SWAP": "swaps (a reference relationship, not owned shares)", "HELD_FUND": "held funds (not looked through in this table)", "WRITTEN_OPTION": "written options",
                "UNKNOWN": "weight the document does not state (100% minus its stated total)", "OTHER": "other position, as the document labels it", "UNKNOWN_LINE": "position the document does not identify", "over": "The document's own weights total more than 100%; shown as stated, never rescaled."},
         "fr": {"part": "dont", "SWAP": "swaps (relation de référence, pas des actions détenues)", "HELD_FUND": "fonds détenus (non transparisés dans ce tableau)", "WRITTEN_OPTION": "options vendues",
                "UNKNOWN": "pondération que le document n’indique pas (100\u00a0% moins son total indiqué)", "OTHER": "autre position, selon le libellé du document", "UNKNOWN_LINE": "position que le document n’identifie pas", "over": "Les pondérations du document totalisent plus de 100\u00a0%\u00a0; affichées telles quelles, jamais remises à l’échelle."}}


def coverage_parts(snap) -> list:
    """R03-43 xk (R0343-XK-COV-01): what makes up the weight 'not attributed to an issuer' besides listing-only lines, each kept apart:
    swaps, held funds, written options, every other position under the document's OWN asset-class label (for example a sponsor file's
    'Futures' or 'Cash Collateral and Margins': never reclassified), and the remainder the document does not state. Read only from the
    snapshot; nothing is saved and coverage_summary (used by saved packages) is unchanged."""
    out = {}
    for p in (snap or {}).get("positions") or []:
        if p["type"] in ("SWAP", "HELD_FUND", "WRITTEN_OPTION"):
            k = (p["type"], "")
        elif p["type"] == "UNKNOWN":
            k = ("UNKNOWN", "") if p.get("derived") else ("UNKNOWN_LINE", str(p.get("name") or ""))
        elif p["type"] == "OTHER":
            k = ("OTHER", str(p.get("asset_class") or p.get("name") or ""))
        else:
            continue
        out[k] = out.get(k, D(0)) + D(p["weight"])
    order = {"SWAP": 0, "HELD_FUND": 1, "WRITTEN_OPTION": 2, "OTHER": 3, "UNKNOWN_LINE": 4, "UNKNOWN": 5}
    return [{"type": k[0], "label": k[1], "weight": str(v)} for k, v in sorted(out.items(), key=lambda kv: (order[kv[0][0]], kv[0][1]))]


def coverage_html(lang, cov, snap=None) -> str:
    pc = lambda v: K.num(str(D(v) * 100), lang, 2) + (" %" if lang == "fr" else "%")
    pt = PARTS[lang] if lang in PARTS else PARTS["en"]
    rows = [[e(t("total", lang)), f'<span data-cov-total="{e(cov["positions_total"])}">{pc(cov["positions_total"])}</span>'], [e(t("attr", lang)), f'<span data-cov-attr="{e(cov["issuer_attributed"])}">{pc(cov["issuer_attributed"])}</span>'],
            [e(t("lineonly", lang)), f'<span data-cov-line="{e(cov["listing_only"])}">{pc(cov["listing_only"])}</span>'], [e(t("cash", lang)), f'<span data-cov-cash="{e(cov["cash"])}">{pc(cov["cash"])}</span>'],
            [e(t("notattr", lang)), f'<span data-cov-unknown="{e(cov["not_issuer_attributed"])}">{pc(cov["not_issuer_attributed"])}</span>']]
    for x in coverage_parts(snap):                                             # R03-43 xk (R0343-XK-COV-01): each kind kept apart
        lab = f'{pt["part"]} — {pt[x["type"]]}' + ((f" «\u00a0{x['label']}\u00a0»" if lang == "fr" else f" “{x['label']}”") if x["label"] else "")
        rows.append([e(lab), f'<span data-cov-part="{e(x["type"])}" data-cov-part-label="{e(x["label"])}" data-cov-part-weight="{e(x["weight"])}">{pc(x["weight"])}</span>'])
    if cov.get("weights_stated_total") is not None:
        rows.append([e(t("stated_total", lang)), f'<span data-cov-stated="{e(cov["weights_stated_total"])}">{pc(cov["weights_stated_total"])}</span>'])
    if cov.get("swap_economic_exposure"):
        rows.append([e(t("swapx", lang)), f'<span data-swap-exposure="UNKNOWN">{e(t("unknown", lang))}</span>'])
    over = '' if D(cov["positions_total"]) <= 1 else f'<p class="mut" data-cov-over-100="{e(cov["positions_total"])}">{e(pt["over"])}</p>'
    if snap and (snap.get("source") or {}).get("read_as") == "LINES":
        note = ("Saisie manuelle. Vérifiez le sens de chaque citation et la correspondance des émetteurs."
                if lang == "fr" else "Manual entry. Check what each quotation means and confirm the issuer mapping.")
        over += f'<p class="mut">{e(note)}</p>'
    return over + K.table(f'{t("coverage", lang)} — {cov["fund"]} ({cov["as_of"]}, {cov["weight_basis"]})', ["", t("w", lang)], rows, numeric_from=1)


def positions_html(lang, snap) -> str:
    pc = lambda v: K.num(str(D(v) * 100), lang, 2) + (" %" if lang == "fr" else "%")
    rows = [[e(p["type"]), f'<span data-pos-w="{e(p["weight"])}">{pc(p["weight"])}</span>', e(p.get("name") or ""), e(p.get("issuer") or (p.get("line") and "line:" + p["line"]) or "—") + (f' · {e(p.get("shares"))}' if p.get("shares") else ""),
             e(p.get("quote") or "") + ("".join(f'<br><span class="mut" data-ref="{e(c["issuer"])}">ref {e(c["issuer"])} {pc(c["weight"])}</span>' for c in p.get("index_constituents") or []))] for p in snap["positions"][:400]]
    return K.table(t("pos", lang), [t("type", lang), t("w", lang), t("label", lang), t("key", lang), t("quote", lang)], rows, numeric_from=9)


def _snaps(desk, pid):
    return {r_["body"]["fund"]: r_ for r_ in R.ResearchStore(desk.root).current("ETF_HOLDINGS") if r_["body"].get("project") == pid}


def v_holdings(desk, lang, q, csrf, flash=None):
    if _g(q, "act") == "reload":                                             # R03-39 wc (T9): reload a saved snapshot from a newer document
        return v_reload(desk, lang, q, csrf, flash)
    rec = V._pid(desk, q); pid = rec["id"]; D_ = EC.docs(desk); g = lambda k: _g(q, k)
    out = [f'<p>{e(t("lead", lang))}</p>', f'<p class="banner">{e(t("draft", lang))}</p>']
    opts = '<option value="">—</option>' + "".join(f'<option value="{K.esc_exact(s_)}"{" selected" if s_ == g("sha") else ""}>{e((d_["title"] or "")[:90])} · {e(d_.get("form") or "")} · {e(d_.get("published") or "")}</option>' for s_, d_ in sorted(D_.items(), key=lambda kv: kv[1]["title"] or ""))
    sel = lambda k, vals, cur: f'<select name="{k}">' + "".join(f'<option value="{v}"{" selected" if v == cur else ""}>{e(lb)}</option>' for v, lb in vals) + "</select>"
    inp = lambda k, typ="text": f'<label>{e(t(k, lang))}<input name="{k}" type="{typ}" value="{K.esc_exact(g(k))}"></label>'
    form = (V.hid("pid", pid) + f'<div class="grid"><label>{e(t("doc", lang))}<select name="sha">{opts}</select></label><label>{e(t("mode", lang))}{sel("mode", [("CSV", t("CSV", lang)), ("LINES", t("LINES", lang))], g("mode") or "CSV")}</label>'
            + inp("fund") + inp("mic") + inp("cls") + inp("ccy") + inp("asof", "date") + inp("asofq") + f'<label>{e(t("basis", lang))}{sel("basis", [("", "—")] + [(b, b) for b in ER.BASES], g("basis"))}</label>' + inp("basisq")
            + f'<label>{e(t("cov", lang))}{sel("cov", [("COMPLETE", t("COMPLETE", lang)), ("PARTIAL", t("PARTIAL", lang))], g("cov") or "COMPLETE")}</label></div>'
            + f'<label>{e(t("map", lang))}<textarea name="map" rows="3" style="width:100%">{e(g("map"))}</textarea></label><label>{e(t("lines", lang))}<textarea name="lines" rows="6" style="width:100%">{e(g("lines"))}</textarea></label>')
    out.append(f'{K.prg_open("/project/holdings", lang)}<input type="hidden" name="lang" value="{K.esc_exact(lang)}">{form}<p><button name="go" value="1">{e(t("preview", lang))}</button></p></form>')
    if g("go"):
        try:
            snap = snapshot(desk, q); prior = _snaps(desk, pid).get(snap["fund"])
            keep = "".join(V.hid(k, g(k)) for k in KEYS if g(k))
            out.append(f'<section data-preview="1"><h2>{e(snap["fund"])} — {e(snap["as_of"])}</h2>' + (f'<p class="mut" data-revision-of="{e(prior["id"])}">{e(t("revision", lang))} ({e(prior["id"])} v{prior["revision"]})</p>' if prior else "")
                       + coverage_html(lang, ER.coverage_summary(snap), snap) + positions_html(lang, snap)
                       + f'<form method="post" action="{e(K.href("/project/holdings/save", lang, {}))}" data-save-offered="1">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{keep}{V.hid("token", _token(snap))}<button>{e(t("save", lang))}</button></form></section>')
        except DeltaRefusal as exc:
            out.append(f'<p class="flash" role="alert" data-refused="{e(exc.code)}">{e(refusal(exc, lang))}</p>')
    sn = _snaps(desk, pid)
    rl_cell = lambda r_: (f'<span data-reload-offered="{e(r_["id"])}">' + V.a("/project/holdings", lang, rl("reload_link", lang), pid=pid, act="reload", rec=r_["id"]) + "</span>") if newer_for(desk, r_["body"]) else "—"   # R03-39 wc (T9)
    from v9.delta.contracts import later_version
    def _later_row(f, r_):                                                    # R03-40 wc: a snapshot saved by a later build is named; its fields are not read as /1
        sch = r_["body"].get("schema"); fr_ = lang == "fr"
        msg = (f"enregistré au format {sch}, une version plus récente que celle que cette version lit (yuclaw.etf-holdings/1). Rien n’en a été lu ni calculé. Ouvrez-le avec la version de YUCLAW qui l’a enregistré, ou une plus récente."
               if fr_ else f"saved as {sch}, a later version than this build reads (yuclaw.etf-holdings/1). Nothing was read or calculated from it. Open it with the version of YUCLAW that saved it, or a later one.")
        return [e(f), e(r_["id"]) + f' v{r_["revision"]}', f'<span data-holdings-state="UNSUPPORTED_VERSION">{e(msg)}</span>', "", "", "", ""]
    rows = [(_later_row(f, r_) if later_version("etf-holdings", r_["body"].get("schema")) else
             [e(f), e(r_["id"]) + f' v{r_["revision"]}', e(r_["body"]["as_of"]), e(r_["body"]["weight_basis"]), e(r_["body"].get("coverage") or ""), e(((r_["body"].get("source") or {}).get("doc_sha256") or "")[:16]), rl_cell(r_)]) for f, r_ in sorted(sn.items())]
    out.append(K.table(t("snap", lang), [t("fund", lang), "Id", t("asof", lang), t("basis", lang), t("cov", lang), "sha256", ""], rows, numeric_from=9) if rows else f'<h2>{e(t("snap", lang))}</h2><p>{e(t("none", lang))}</p>')
    out.append(f'<p>{V.a("/project/etf", lang, V.x("t_etf", lang), pid=pid)}</p>')
    return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


def post(desk, path, form, multi, lang, csrf):
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]
        if path == "/project/holdings/reload":                               # R03-39 wc (T9)
            try:
                return post_reload(desk, form, lang, csrf)
            except DeltaRefusal as exc:
                return ("html", 409, v_reload(desk, lang, {k: [v] for k, v in form.items() if k not in ("csrf", "token", "rev")} | {"act": ["reload"], "go": ["1"]}, csrf, flash=rl_refusal(exc, lang)))
        if path != "/project/holdings/save":
            return ("html", 404, b"not found")
        if not R.is_isolated(desk.root):
            raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "drafts are saved only in an isolated workspace")
        snap = snapshot(desk, form)
        if _token(snap) != form.get("token"):
            raise DeltaRefusal("PREVIEW_STALE", "the snapshot changed since it was shown; nothing was saved")
        st = R.ResearchStore(desk.root); prior = _snaps(desk, pid).get(snap["fund"])
        st.save("ETF_HOLDINGS", snap | {"project": pid}, parent=prior, name=f'Holdings of {snap["fund"]} ({snap["as_of"]})')
        return ("redirect", K.href("/project/etf", lang, {"pid": pid}))
    except (DeltaRefusal, KeyError) as exc:
        msg = refusal(exc, lang) if isinstance(exc, DeltaRefusal) else str(exc)
        if not form.get("pid"):
            return ("html", 409, FV.shell(lang, t("h", lang), f'<p class="flash" role="alert">{e(msg)}</p>', {}))
        return ("html", 409, v_holdings(desk, lang, {k: [v] for k, v in form.items() if k not in ("csrf", "token")}, csrf, flash=msg))


# ---------------------------------------------------------------- R03-39 wc (T9): reload a saved snapshot from a newer document
# HOLDINGS_RELOAD_REQUIRED (a source revision) and a newer copy of the snapshot's file lead here. The new document is re-read with the
# supported sponsor-CSV parser only (statement lines are typed again by hand); the old snapshot is never changed; the preview shows the
# difference line by line and writes nothing; Save writes ONE new revision of the same snapshot, bound to the previewed document and to the
# snapshot revision that was shown. Saved company links that used the old revision are not rewritten: they show HOLDINGS_CHANGED.
RL = {"en": {"h": "Reload holdings from a new document", "lead": "Read the same fund's holdings again from a newer document. The saved snapshot is kept as it is; this page shows what changed and writes nothing. Only an explicit save adds a new version.",
             "prior": "Saved snapshot", "doc": "New document", "newer": "Newer copies from the same address", "choose": "use this document", "none_newer": "No newer copy of this snapshot's file is in this workspace's archive. You may choose another archived document below.",
             "show": "Show the difference", "same_addr": "same address as the saved snapshot's file", "other_addr": "a different address from the saved snapshot's file: check it is the same fund",
             "diff": "Difference from the saved snapshot", "key": "Issuer / line", "was": "Saved", "now": "New", "chg": "Change", "added": "added", "removed": "removed", "changed": "weight changed", "unchanged": "unchanged", "shares": "shares",
             "asof": "Holdings date", "cnt": "{a} added, {r} removed, {c} changed, {u} unchanged", "rem": "Not attributed in the document", "older": "The new document is dated before the saved snapshot.", "samedate": "Same holdings date, different bytes: the sponsor restated the file.",
             "links": "Saved company links that use this snapshot", "nolinks": "No saved company link uses this snapshot.", "lk_note": "After you save, each of these links is marked stale (holdings changed) and keeps its saved version until you recheck it and save a new version.",
             "lk_w": "weight of {c}: {o} saved → {n} in the new document", "lk_rel": "relationship: {o} → {n}", "recheck": "recheck this link",
             "carry": "Carried from the saved snapshot (your declarations): fund, exchange, share class, trading currency, weight basis. Issuer mapping (edit if needed):", "cov": "Coverage",
             "save": "Save as a new version of this snapshot", "cancel": "Cancel (nothing is written)", "draft": "Draft only. Not an account, ownership or recommendation.", "saved_v": "versions",
             "reload_link": "reload from a newer copy", "lines_retype": "This snapshot was typed from statement lines. Lines are never re-read automatically: open the snapshot form with the new document and type its lines again.", "open_form": "open the snapshot form with the new document"},
      "fr": {"h": "Recharger les avoirs depuis un nouveau document", "lead": "Relire les avoirs du même fonds depuis un document plus récent. Le relevé enregistré reste tel quel ; cette page montre ce qui a changé et n’écrit rien. Seul un enregistrement explicite ajoute une nouvelle version.",
             "prior": "Relevé enregistré", "doc": "Nouveau document", "newer": "Copies plus récentes à la même adresse", "choose": "utiliser ce document", "none_newer": "Aucune copie plus récente du fichier de ce relevé n’est dans l’archive de cet espace. Vous pouvez choisir un autre document archivé ci-dessous.",
             "show": "Afficher la différence", "same_addr": "même adresse que le fichier du relevé enregistré", "other_addr": "une autre adresse que le fichier du relevé enregistré : vérifiez qu’il s’agit du même fonds",
             "diff": "Différence avec le relevé enregistré", "key": "Émetteur / ligne", "was": "Enregistré", "now": "Nouveau", "chg": "Variation", "added": "ajouté", "removed": "retiré", "changed": "pondération modifiée", "unchanged": "inchangé", "shares": "actions",
             "asof": "Date des avoirs", "cnt": "{a} ajouté(s), {r} retiré(s), {c} modifié(s), {u} inchangé(s)", "rem": "Non attribué dans le document", "older": "Le nouveau document est daté d’avant le relevé enregistré.", "samedate": "Même date des avoirs, octets différents : le promoteur a retraité le fichier.",
             "links": "Liens d’entreprise enregistrés qui utilisent ce relevé", "nolinks": "Aucun lien d’entreprise enregistré n’utilise ce relevé.", "lk_note": "Après l’enregistrement, chacun de ces liens est marqué périmé (avoirs modifiés) et garde sa version enregistrée jusqu’à ce que vous le revérifiiez et en enregistriez une nouvelle version.",
             "lk_w": "pondération de {c} : {o} enregistrée → {n} dans le nouveau document", "lk_rel": "relation : {o} → {n}", "recheck": "revérifier ce lien",
             "carry": "Repris du relevé enregistré (vos déclarations) : fonds, bourse, catégorie de parts, devise de négociation, base de pondération. Correspondance des émetteurs (à modifier au besoin) :", "cov": "Couverture",
             "save": "Enregistrer comme nouvelle version de ce relevé", "cancel": "Annuler (rien n’est écrit)", "draft": "Provisoire uniquement. Ni compte, ni propriété, ni recommandation.", "saved_v": "versions",
             "reload_link": "recharger depuis une copie plus récente", "lines_retype": "Ce relevé a été saisi en lignes de relevé. Les lignes ne sont jamais relues automatiquement : ouvrez le formulaire de relevé avec le nouveau document et saisissez de nouveau ses lignes.", "open_form": "ouvrir le formulaire de relevé avec le nouveau document"}}
RL_REFUSALS = {"en": {"RELOAD_NO_CHANGE": "The chosen document has the same bytes as the saved snapshot’s file: there is nothing to reload and nothing was written.",
                      "RELOAD_UNKNOWN": "That holdings snapshot is not in this project. Nothing was written.", "RELOAD_LINES": "This snapshot was typed from statement lines; type its lines again from the new document. Nothing was written.",
                      "PREVIEW_STALE": "The saved snapshot changed since the difference was shown (another version was saved). Nothing was written; show the difference again.",
                      "NOT_AN_ISOLATED_WORKSPACE": "Drafts are saved only in an isolated workspace. Nothing was written."},
               "fr": {"RELOAD_NO_CHANGE": "Le document choisi a les mêmes octets que le fichier du relevé enregistré : il n’y a rien à recharger et rien n’a été écrit.",
                      "RELOAD_UNKNOWN": "Ce relevé d’avoirs n’est pas dans ce projet. Rien n’a été écrit.", "RELOAD_LINES": "Ce relevé a été saisi en lignes de relevé ; saisissez de nouveau ses lignes depuis le nouveau document. Rien n’a été écrit.",
                      "PREVIEW_STALE": "Le relevé enregistré a changé depuis l’affichage de la différence (une autre version a été enregistrée). Rien n’a été écrit ; affichez de nouveau la différence.",
                      "NOT_AN_ISOLATED_WORKSPACE": "Les brouillons ne sont enregistrés que dans un espace isolé. Rien n’a été écrit."}}


def _col(lang) -> str:
    return "\u00a0: " if lang == "fr" else ": "


def rl(k, lang):
    return RL["fr" if lang == "fr" else "en"][k]


def rl_refusal(exc, lang):
    return RL_REFUSALS["fr" if lang == "fr" else "en"].get(getattr(exc, "code", None)) or refusal(exc, lang)


def prior(desk, pid, rid) -> dict:
    """The latest revision of a holdings snapshot of this project (the version a reload replaces)."""
    st = R.ResearchStore(desk.root)
    try:
        h = st.history(rid)
    except DeltaRefusal:
        h = []
    if not h or h[-1]["kind"] != "ETF_HOLDINGS" or h[-1]["body"].get("project") != pid:
        raise DeltaRefusal("RELOAD_UNKNOWN", f"{rid!r} is not a holdings snapshot of this project")
    return h[-1]


def _mapping_text(body) -> str:
    return "\n".join(f"{k}={v}" for k, v in sorted((body.get("issuer_mapping") or {}).items()))


def reload_query(pr: dict, sha: str, q) -> dict:
    """The snapshot request for the new document: identity, weight basis and coverage carried from the saved snapshot (declarations, shown);
    the issuer mapping carried unless the page gives one. Positions are never carried: they are parsed again from the new bytes."""
    b = pr["body"]; idn = b.get("identity") or {}
    if ((b.get("source") or {}).get("read_as") or "CSV") != "CSV":
        raise DeltaRefusal("RELOAD_LINES", "statement lines are typed again from the new document")
    if sha and sha == (b.get("source") or {}).get("doc_sha256"):
        raise DeltaRefusal("RELOAD_NO_CHANGE", "the chosen document is the saved snapshot's own file")
    m = _g(q, "map") if "map" in q else _mapping_text(b)
    return {k: [v] for k, v in {"sha": sha, "mode": "CSV", "fund": b["fund"], "mic": idn.get("exchange") or "", "cls": idn.get("share_class") or "", "ccy": idn.get("trading_currency") or "",
                                 "basis": b.get("weight_basis") or "", "basisq": _g(q, "basisq"), "cov": _g(q, "cov") or b.get("coverage") or "COMPLETE", "map": m}.items()}


def _pos_key(p) -> str:
    if p["type"] == "DIRECT_EQUITY":
        return p.get("issuer") or ("line:" + p["line"] if p.get("line") else "name:" + str(p.get("name")))
    if p["type"] == "CASH":
        return "cash:" + str(p.get("name"))
    if p["type"] == "UNKNOWN":
        return "remainder"
    return f'{p["type"].lower()}:{p.get("ticker") or p.get("fund") or p.get("name")}'


def diff(old: dict, new: dict) -> dict:
    """Line-by-line difference of two snapshots of one fund, keyed by mapped issuer, else listing line, cash line or position name. Weights are the
    documents' own fractions (Decimal, never rescaled); the unattributed remainder is compared separately."""
    def agg(s):
        out = {}
        for p in s.get("positions") or []:
            k_ = _pos_key(p)
            if k_ == "remainder":
                continue
            x = out.setdefault(k_, {"weight": D(0), "shares": [], "name": p.get("name"), "type": p["type"]})
            x["weight"] += D(str(p["weight"]))
            if p.get("shares"):
                x["shares"].append(p["shares"])
        return out
    a, b = agg(old), agg(new); rows = []
    for k_ in sorted(set(a) | set(b)):
        o, n = a.get(k_), b.get(k_)
        st_ = "ADDED" if o is None else ("REMOVED" if n is None else ("CHANGED" if (o["weight"], o["shares"]) != (n["weight"], n["shares"]) else "UNCHANGED"))
        rows.append({"key": k_, "state": st_, "name": (n or o)["name"], "type": (n or o)["type"], "old": str(o["weight"]) if o else None, "new": str(n["weight"]) if n else None,
                     "delta": str(n["weight"] - o["weight"]) if o and n else None, "shares_old": " + ".join(o["shares"]) if o and o["shares"] else None, "shares_new": " + ".join(n["shares"]) if n and n["shares"] else None})
    cnt = {s_: sum(1 for r_ in rows if r_["state"] == s_) for s_ in ("ADDED", "REMOVED", "CHANGED", "UNCHANGED")}
    return {"fund": new.get("fund"), "as_of": [old.get("as_of"), new.get("as_of")], "documents": [(old.get("source") or {}).get("doc_sha256"), (new.get("source") or {}).get("doc_sha256")], "rows": rows, "counts": cnt,
            "remainder": {"old": old.get("unattributed_remainder"), "new": new.get("unattributed_remainder")}, "rule": "weights are each document's own fractions; nothing is rescaled or carried over"}


def affected_links(desk, pid, pr: dict, new_body: dict) -> list:
    """Saved company links of this project whose view used the saved revision of this snapshot, with the company's weight then and in the new
    document (read-only; nothing is rewritten)."""
    from v9.delta import etf_view as EV
    st = R.ResearchStore(desk.root); snaps = {f: r_["body"] for f, r_ in _snaps(desk, pid).items()}; after = dict(snaps, **{pr["body"]["fund"]: new_body}); out = []
    from v9.delta.contracts import later_version
    for r_ in st.current("COMPANY_LINK"):
        b = r_["body"]
        if b.get("project") == pid and later_version("company-etf-link", b.get("schema")):    # R03-40 wc: saved by a later build: named; its pins,
            out.append({"id": r_["id"], "revision": r_["revision"], "later": b.get("schema"), "state": "UNSUPPORTED_VERSION"})   # weights and relationship are not read
            continue
        if b.get("project") != pid or (b.get("snapshots") or {}).get(pr["body"]["fund"], {}).get("id") != pr["id"]:
            continue
        old_w = str(sum((D(l_["weight"]) for l_ in (b.get("details") or {}).get("lines") or []), D(0)))
        new_lines = EV.details(after, b["fund"], b["company"], b.get("condition"))["lines"]
        v = ER.look_through(after, b["fund"], b["company"], cutoff=b.get("cutoff"))
        out.append({"id": r_["id"], "revision": r_["revision"], "fund": b["fund"], "company": b["company"], "relationship": b.get("relationship"), "relationship_new": ER.company_link(v, {})["relationship"],
                    "weight_saved": old_w, "weight_new": str(sum((D(l_["weight"]) for l_ in new_lines), D(0))), "pinned": b["snapshots"][pr["body"]["fund"]], "after_save": "STALE (HOLDINGS_CHANGED)"})
    return out


def _reload_token(snap, pr) -> str:
    return w.digest({"snapshot": snap, "prior": {"id": pr["id"], "revision": pr["revision"], "record_digest": pr.get("record_digest")}, "route": "/project/holdings/reload"})


def reload_preview(desk, pid, rid, sha, q) -> dict:
    """Everything the reload page shows, computed without writing: the saved revision, the new snapshot, the difference and the affected links."""
    pr = prior(desk, pid, rid); rq = reload_query(pr, sha, q); snap = snapshot(desk, rq)
    old_url = (pr["body"].get("source") or {}).get("url"); new_url = (snap.get("source") or {}).get("url")
    return {"prior": pr, "query": rq, "snapshot": snap, "diff": diff(pr["body"], snap), "links": affected_links(desk, pid, pr, snap), "token": _reload_token(snap, pr),
            "same_address": bool(old_url) and old_url == new_url, "older": snap["as_of"] < (pr["body"].get("as_of") or ""), "same_date": snap["as_of"] == pr["body"].get("as_of")}


def newer_for(desk, body) -> list:
    from v9.delta import etf_view as EV
    return EV.newer_copies(desk, (body.get("source") or {}).get("doc_sha256") or "")


def diff_html(lang, df) -> str:
    pc = lambda v: "—" if v is None else K.num(str(D(v) * 100), lang, 2) + (" %" if lang == "fr" else "%")
    sg = lambda v: "—" if v is None else (("+" if D(v) > 0 else "") + pc(v))
    word = {"ADDED": "added", "REMOVED": "removed", "CHANGED": "changed", "UNCHANGED": "unchanged"}
    rows = [[e(r_["key"]) + (f' <span class="mut">{e(r_["name"] or "")}</span>' if r_["name"] and r_["name"] != r_["key"] else ""), f'<span data-diff-state="{e(r_["state"])}">{e(rl(word[r_["state"]], lang))}</span>',
             f'<span data-diff-old="{e(r_["old"] or "")}">{pc(r_["old"])}</span>' + (f'<br><span class="mut">{e(r_["shares_old"])} {e(rl("shares", lang))}</span>' if r_["shares_old"] else ""),
             f'<span data-diff-new="{e(r_["new"] or "")}">{pc(r_["new"])}</span>' + (f'<br><span class="mut">{e(r_["shares_new"])} {e(rl("shares", lang))}</span>' if r_["shares_new"] else ""),
             f'<span data-diff-delta="{e(r_["delta"] or "")}">{sg(r_["delta"])}</span>'] for r_ in df["rows"] if r_["state"] != "UNCHANGED"]
    un = [r_ for r_ in df["rows"] if r_["state"] == "UNCHANGED"]
    c = df["counts"]
    out = [f'<p data-diff-asof="{e(df["as_of"][0])}→{e(df["as_of"][1])}"><strong>{e(rl("asof", lang))}{_col(lang).rstrip()}</strong> {e(df["as_of"][0])} → {e(df["as_of"][1])}</p>',
           f'<p data-diff-counts="{c["ADDED"]}/{c["REMOVED"]}/{c["CHANGED"]}/{c["UNCHANGED"]}">{e(rl("cnt", lang).format(a=c["ADDED"], r=c["REMOVED"], c=c["CHANGED"], u=c["UNCHANGED"]))}</p>']
    if rows:
        out.append(K.table(rl("diff", lang), [rl("key", lang), "", rl("was", lang), rl("now", lang), rl("chg", lang)], rows, numeric_from=2))
    if un:
        out.append(f'<p class="mut">{e(rl("unchanged", lang))}{_col(lang)}' + ", ".join(f'<span data-diff-same="{e(r_["key"])}">{e(r_["key"])} {pc(r_["old"])}</span>' for r_ in un) + "</p>")
    out.append(f'<p data-diff-remainder="{e(df["remainder"]["old"] or "")}→{e(df["remainder"]["new"] or "")}">{e(rl("rem", lang))}{_col(lang)}{pc(df["remainder"]["old"])} → {pc(df["remainder"]["new"])}</p>')
    return "".join(out)


def links_html(desk, lang, pid, links) -> str:
    from v9.delta import etf_view as EV
    pc = lambda v: K.num(str(D(v) * 100), lang, 2) + (" %" if lang == "fr" else "%")
    later = [x for x in links if x.get("later")]; links = [x for x in links if not x.get("later")]
    lat = ""
    if later:                                                                   # R03-40 wc: named by id and version; nothing read, nothing offered
        fr_ = lang == "fr"
        lat = (f'<section data-not-readable="{len(later)}"><h3>{e("Liens d’entreprise que cette version ne peut pas lire" if fr_ else "Company links this version cannot read")}</h3><ul class=c>' + "".join(
            f'<li data-link-state="UNSUPPORTED_VERSION" data-later-link="{e(x["id"])}">' + e(
                f"{x['id']} v{x['revision']} — enregistré au format {x['later']}, une version plus récente que celle que cette version lit (yuclaw.company-etf-link/1). On ne sait donc pas s’il utilise ce relevé\u00a0: rien n’en a été lu ni calculé, et il ne sera ni marqué périmé ni revérifié ici. Ouvrez-le avec la version de YUCLAW qui l’a enregistré, ou une plus récente.".replace(" :", "\u00a0:")
                if fr_ else f"{x['id']} v{x['revision']} — saved as {x['later']}, a later version than this build reads (yuclaw.company-etf-link/1). Whether it uses this snapshot was therefore not read: nothing was read or calculated from it, and it is neither marked stale nor rechecked here. Open it with the version of YUCLAW that saved it, or a later one.")
            + "</li>" for x in later) + "</ul></section>")
    if not links:
        return f'<section data-affected-links="0"><h3>{e(rl("links", lang))}</h3><p>{e(rl("nolinks", lang))}</p></section>' + lat
    items = "".join(f'<li data-affected-link="{e(x["id"])}" data-link-weight="{e(x["weight_saved"])}→{e(x["weight_new"])}" data-link-rel="{e(x["relationship"])}→{e(x["relationship_new"])}">{e(x["id"])} v{x["revision"]} · {e(x["fund"])} — {e(x["company"])}{_col(lang)}'
                    f'{e(rl("lk_w", lang).format(c=x["company"], o=pc(x["weight_saved"]), n=pc(x["weight_new"])))}; {e(rl("lk_rel", lang).format(o=EV.wd(x["relationship"], lang), n=EV.wd(x["relationship_new"], lang)))}</li>' for x in links)
    return f'<section data-affected-links="{len(links)}"><h3>{e(rl("links", lang))}</h3><ul class=c>{items}</ul><p class="mut">{e(rl("lk_note", lang))}</p></section>' + lat


def v_reload(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; g = lambda k: _g(q, k); D_ = EC.docs(desk)
    out = [f'<h1>{e(rl("h", lang))}</h1><p>{e(rl("lead", lang))}</p>', f'<p class="banner">{e(rl("draft", lang))}</p>']
    try:
        pr = prior(desk, pid, g("rec"))
    except DeltaRefusal as exc:
        out.append(f'<p class="flash" role="alert" data-refused="{e(exc.code)}">{e(rl_refusal(exc, lang))}</p>')
        return FV.shell(lang, rl("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    b = pr["body"]; src = b.get("source") or {}; newer = newer_for(desk, b)
    sha = g("sha") or (newer[-1]["sha256"] if len(newer) == 1 else "")
    out.append(f'<section data-reload-prior="{e(pr["id"])}@{pr["revision"]}"><h2>{e(rl("prior", lang))}{_col(lang)}{e(b["fund"])} — {e(pr["id"])} v{pr["revision"]}</h2><p>{e(b["as_of"])} · {e(b["weight_basis"])} · {e(t(b["coverage"], lang) if b.get("coverage") in ("COMPLETE", "PARTIAL") else (b.get("coverage") or ""))} · '
               f'{e((src.get("title") or "")[:80])} · <code>{e((src.get("doc_sha256") or "")[:12])}</code></p></section>')
    if newer:
        out.append(f'<section data-newer-copies="{len(newer)}"><h3>{e(rl("newer", lang))}</h3><ul class=c>' + "".join(
            f'<li data-newer="{e(x["sha256"])}">{e(x.get("available_at") or "—")} · {e(x.get("retrieved_at") or "—")} · <code>{e(x["sha256"][:12])}</code> — {V.a("/project/holdings", lang, rl("choose", lang), pid=pid, act="reload", rec=pr["id"], sha=x["sha256"], go="1")}</li>' for x in newer) + "</ul></section>")
    else:
        out.append(f'<p data-newer-copies="0">{e(rl("none_newer", lang))}</p>')
    opts = '<option value="">—</option>' + "".join(f'<option value="{K.esc_exact(s_)}"{" selected" if s_ == sha else ""}>{e((d_["title"] or "")[:90])} · {e(d_.get("published") or "")} · {e(s_[:12])}</option>' for s_, d_ in sorted(D_.items(), key=lambda kv: kv[1]["title"] or "") if s_ != src.get("doc_sha256"))
    form = (V.hid("pid", pid) + V.hid("act", "reload") + V.hid("rec", pr["id"]) + V.hid("go", "1") + f'<label>{e(rl("doc", lang))}<select name="sha">{opts}</select></label>'
            + f'<p class="mut">{e(rl("carry", lang))}</p><p data-carried="1">{e(b["fund"])} · {e((b.get("identity") or {}).get("exchange") or "")} · {e((b.get("identity") or {}).get("share_class") or "")} · {e((b.get("identity") or {}).get("trading_currency") or "")} · {e(b.get("weight_basis") or "")}</p>'
            + f'<label>{e(t("map", lang))}<textarea name="map" rows="3" style="width:100%">{e(g("map") if "map" in q else _mapping_text(b))}</textarea></label>'
            + f'<label>{e(rl("cov", lang))}<select name="cov">' + "".join(f'<option value="{c_}"{" selected" if c_ == (g("cov") or b.get("coverage") or "COMPLETE") else ""}>{e(t(c_, lang))}</option>' for c_ in ("COMPLETE", "PARTIAL")) + "</select></label>")
    out.append(V.fm("/project/holdings", lang, form, csrf, button=rl("show", lang), method="prg"))
    if (src.get("read_as") or "CSV") != "CSV":
        out.append(f'<p class="flash" role="alert" data-refused="RELOAD_LINES">{e(rl("lines_retype", lang))} '
                   + V.a("/project/holdings", lang, rl("open_form", lang), pid=pid, sha=sha, mode="LINES", fund=b["fund"], mic=(b.get("identity") or {}).get("exchange") or "", cls=(b.get("identity") or {}).get("share_class") or "",
                         ccy=(b.get("identity") or {}).get("trading_currency") or "", basis=b.get("weight_basis") or "", cov=b.get("coverage") or "") + "</p>")
    elif sha:
        try:
            pv = reload_preview(desk, pid, pr["id"], sha, q)
            sn = pv["snapshot"]
            notes = [rl("same_addr", lang) if pv["same_address"] else rl("other_addr", lang)] + ([rl("older", lang)] if pv["older"] else []) + ([rl("samedate", lang)] if pv["same_date"] else [])
            keep = V.hid("pid", pid) + V.hid("rec", pr["id"]) + V.hid("rev", str(pr["revision"])) + V.hid("sha", sha) + V.hid("map", pv["query"]["map"][0]) + V.hid("cov", pv["query"]["cov"][0]) + (V.hid("basisq", g("basisq")) if g("basisq") else "")
            out.append(f'<section data-preview="1" data-reload-new="{e(sha)}"><h2>{e(rl("doc", lang))}{_col(lang)}{e(sn["fund"])} — {e(sn["as_of"])}</h2>'
                       + "".join(f'<p class="mut" data-reload-note="1">{e(n_)}</p>' for n_ in notes)
                       + f'<section data-reload-diff="1">{diff_html(lang, pv["diff"])}</section>' + coverage_html(lang, ER.coverage_summary(sn), sn) + links_html(desk, lang, pid, pv["links"])
                       + f'<form method="post" action="{e(K.href("/project/holdings/reload", lang, {}))}" data-save-offered="1">{V.hid("csrf", csrf)}{keep}{V.hid("token", pv["token"])}<button>{e(rl("save", lang))}</button> {V.a("/project/holdings", lang, rl("cancel", lang), pid=pid)}</form></section>')
        except DeltaRefusal as exc:
            out.append(f'<section data-preview="0"><p class="flash" role="alert" data-refused="{e(exc.code)}">{e(rl_refusal(exc, lang))}</p><p data-save-offered="0">{V.a("/project/holdings", lang, rl("cancel", lang), pid=pid)}</p></section>')
    return FV.shell(lang, rl("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


def post_reload(desk, form, lang, csrf):
    """Save ONE new revision of the snapshot: bound to the previewed document and the revision that was shown; refused when either moved."""
    rec = P.get(desk, form["pid"]); pid = rec["id"]
    R.require_isolated(desk.root, "a holdings reload")
    pr = prior(desk, pid, form.get("rec") or "")
    if str(pr["revision"]) != str(form.get("rev")):
        raise DeltaRefusal("PREVIEW_STALE", f'{pr["id"]} is now at revision {pr["revision"]}; the preview showed revision {form.get("rev")}')
    pv = reload_preview(desk, pid, pr["id"], form.get("sha") or "", {k: [v] for k, v in form.items()} | {"go": ["1"]})
    if pv["token"] != form.get("token"):
        raise DeltaRefusal("PREVIEW_STALE", "the document or the snapshot changed since the difference was shown")
    R.ResearchStore(desk.root).save("ETF_HOLDINGS", pv["snapshot"] | {"project": pid}, parent=pr, name=f'Holdings of {pv["snapshot"]["fund"]} ({pv["snapshot"]["as_of"]})')
    return ("redirect", K.href("/project/etf", lang, {"pid": pid}))

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T, REFUSALS)
