"""Compare two dated ETF returns read from archived documents (V10 R03-26 W01). Projects → a project → "Compare ETF returns" /
"Comparer des rendements de FNB". Draft research only: no ranking, forecast or recommendation.

Each side is ONE value cell of a document pinned in this workspace's source index: the number is read from the cell, never typed. The
fund identity is declared by the user (and labelled so). Each basis field (period end, measure, price vs NAV, reinvestment, fee treatment)
is STATED only with a quotation found in the same archived document; otherwise it is NOT_STATED. etf.compare_returns() applies the
existing compare() rule (one measure, interval, currency and price/NAV basis) field by field: INCOMPATIBLE, LIMITED or SAME_BASIS.
A saved comparison is a NOTE with body schema yuclaw.etf-return-comparison/1 (the R03-16B-FIX funding-brief precedent); reopening it
rechecks every cell and quotation on the current bytes and recomputes the result from the stored observations."""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation

from v9.delta import desk as K, etf as EF, funding_view as FV, project_view as V, research as R, rproject as P, source_view as SV, srcindex as SI, tables as TB, workspace as w
from v9.delta.contracts import DeltaRefusal

e = K.esc
NOTE_NAME = "ETF return comparison"
T = {"en": {"h": "Compare ETF returns", "lead": "Choose one return cell for each fund in an archived document of this workspace. The number is read from the cell. A basis (period end, measure, price or NAV, reinvestment, fee treatment) counts as stated only with a quotation found in the same document; anything else stays not stated. Incompatible returns are not compared; returns with an unstated basis are shown side by side only. Past returns only: no ranking, forecast or recommendation.",
            "side": "Fund", "doc": "Document", "cell": "Return cell", "pick_doc": "Choose a document first, then show its cells.", "show_cells": "Show the cells", "fund": "Ticker", "mic": "Exchange (MIC)", "cls": "Share class / unit class", "ccy": "Trading currency",
            "end": "Period end (date)", "endq": "Quotation stating the period end", "meas": "Measure", "measq": "Quotation stating the measure", "pn": "Price or NAV", "pnq": "Quotation stating price or NAV", "ri": "Distributions", "riq": "Quotation stating reinvestment",
            "ft": "Fees", "ftq": "Quotation stating fee treatment", "fee": "Fee observed (% per year)", "feeq": "Quotation showing that fee", "feep": "Quotation stating the fee's period (leave empty if none)", "sp": "Splits / corporate actions", "spq": "Quotation stating the adjustment",
            "compare": "Compare", "save": "Save this comparison (draft)", "saved": "Saved comparisons", "reopen": "Reopen", "none": "None.", "result": "Result", "values": "Returns as published", "diff": "Difference of the two past returns (percentage points)",
            "diff_note": "Shown only because every basis field is stated and equal. It is not a ranking, a forecast or a recommendation.", "incompat": "Not comparable", "limited": "Side by side only", "assume": "Assumptions (declared, not verified from the document)",
            "fees_h": "Fees as published", "fee_rule": "No fee is subtracted from or added to a return: a stated net return already includes its fees, and the MER already includes the management fee.", "basis": "Basis", "state": "State", "quote": "Quotation", "src": "Source",
            "check": "Source check now", "current": "current", "stale": "the cell or a quotation no longer reads as saved", "nodoc": "the document is not on file", "repro": "recomputed from the saved observations", "repro_ok": "same result", "repro_bad": "different result", "repro_rule": "different result under a rule added later ({rules}); the saved result shown below is exactly what the earlier rule gives; the current answer is {now}",
            "hist": "Historical comparison as saved: its source no longer supports it as current.", "fict": "fictional control", "draft": "Draft only. Not a ranking, forecast or recommendation.", "identity": "Fund identity (declared by you)",
            "pdf": "PDF document: its table cells are not read here. Choose an HTML document.", "row": "row", "col": "column", "tbl": "table", "cellnote": "value read from the cell", "notstated": "not stated", "stated": "stated (quoted)", "declared": "declared"},
     "fr": {"h": "Comparer des rendements de FNB", "lead": "Choisissez une cellule de rendement pour chaque fonds dans un document archivé de cet espace. Le nombre est lu dans la cellule. Une base (fin de période, mesure, prix ou valeur liquidative, réinvestissement, traitement des frais) n'est indiquée que si une citation se trouve dans le même document ; sinon elle reste non indiquée. Des rendements incompatibles ne sont pas comparés ; ceux dont une base n'est pas indiquée sont seulement présentés côte à côte. Rendements passés seulement : ni classement, ni prévision, ni recommandation.",
            "side": "Fonds", "doc": "Document", "cell": "Cellule de rendement", "pick_doc": "Choisissez d'abord un document, puis affichez ses cellules.", "show_cells": "Afficher les cellules", "fund": "Symbole", "mic": "Bourse (MIC)", "cls": "Catégorie de parts", "ccy": "Devise de négociation",
            "end": "Fin de période (date)", "endq": "Citation indiquant la fin de période", "meas": "Mesure", "measq": "Citation indiquant la mesure", "pn": "Prix ou valeur liquidative", "pnq": "Citation indiquant prix ou valeur liquidative", "ri": "Distributions", "riq": "Citation indiquant le réinvestissement",
            "ft": "Frais", "ftq": "Citation indiquant le traitement des frais", "fee": "Frais observés (% par an)", "feeq": "Citation montrant ces frais", "feep": "Citation indiquant la période des frais (vide si aucune)", "sp": "Fractionnements / opérations sur titres", "spq": "Citation indiquant l'ajustement",
            "compare": "Comparer", "save": "Enregistrer cette comparaison (brouillon)", "saved": "Comparaisons enregistrées", "reopen": "Rouvrir", "none": "Aucune.", "result": "Résultat", "values": "Rendements tels que publiés", "diff": "Écart entre les deux rendements passés (points de pourcentage)",
            "diff_note": "Affiché seulement parce que chaque base est indiquée et identique. Ce n'est ni un classement, ni une prévision, ni une recommandation.", "incompat": "Non comparables", "limited": "Côte à côte seulement", "assume": "Hypothèses (déclarées, non vérifiées dans le document)",
            "fees_h": "Frais tels que publiés", "fee_rule": "Aucuns frais ne sont soustraits d'un rendement ni ajoutés : un rendement net indiqué comprend déjà ses frais, et le RFG comprend déjà les frais de gestion.", "basis": "Base", "state": "État", "quote": "Citation", "src": "Source",
            "check": "Vérification de la source maintenant", "current": "à jour", "stale": "la cellule ou une citation ne se lit plus comme enregistrée", "nodoc": "le document est introuvable", "repro": "recalculé à partir des observations enregistrées", "repro_ok": "même résultat", "repro_bad": "résultat différent", "repro_rule": "résultat différent selon une règle ajoutée ensuite ({rules}) ; le résultat enregistré affiché ci-dessous est exactement celui de la règle antérieure ; la réponse actuelle est {now}",
            "hist": "Comparaison historique telle qu'enregistrée : sa source ne la soutient plus comme actuelle.", "fict": "contrôle fictif", "draft": "Provisoire uniquement. Ni classement, ni prévision, ni recommandation.", "identity": "Identité du fonds (déclarée par vous)",
            "pdf": "Document PDF : ses cellules ne sont pas lues ici. Choisissez un document HTML.", "row": "ligne", "col": "colonne", "tbl": "tableau", "cellnote": "valeur lue dans la cellule", "notstated": "non indiqué", "stated": "indiqué (cité)", "declared": "déclaré"}}
WORDS = {"en": {"ANNUALIZED": "annualized", "CUMULATIVE": "cumulative", "CALENDAR_YEAR": "calendar year", "NAV": "net asset value (NAV)", "MARKET_PRICE": "market price", "REINVESTED": "reinvested", "NOT_REINVESTED": "not reinvested", "NET_OF_FEES": "net of fees", "BEFORE_FEES": "before fees",
                "NO_CORPORATE_ACTION_KNOWN": "no split or corporate action known in the period (your declaration)", "ADJUSTED_STATED": "adjustment stated by the document", "NOT_VERIFIED": "adjustment not verified", "NOT_STATED": "not stated", "percent": "percent",
                "SAME_BASIS": "same stated basis", "INCOMPATIBLE": "not comparable", "LIMITED": "side by side only", "INTERVAL_DIFFERS": "the return periods have different lengths", "INTERVAL_NOT_STATED": "a column header does not state a fixed period length",
                "PERIOD_END_DIFFERS": "the stated period ends differ", "PERIOD_END_NOT_STATED": "a period end is not stated", "MEASURE_DIFFERS": "annualized and cumulative (or calendar) returns differ in kind", "MEASURE_NOT_STATED": "a measure is not stated",
                "PRICE_NAV_DIFFERS": "a market-price return and a NAV return", "PRICE_NAV_NOT_STATED": "price or NAV basis not stated", "REINVESTMENT_DIFFERS": "distributions reinvested on one side only", "REINVESTMENT_NOT_STATED": "reinvestment not stated",
                "FEE_TREATMENT_DIFFERS": "net of fees on one side, before fees on the other", "FEE_TREATMENT_NOT_STATED": "fee treatment not stated", "UNIT_DIFFERS": "different units", "UNIT_NOT_STATED": "unit not stated", "CURRENCY_DIFFERS": "different trading currencies",
                "SPLIT_ADJUSTMENT_NOT_VERIFIED_A": "fund A: split adjustment not verified", "SPLIT_ADJUSTMENT_NOT_VERIFIED_B": "fund B: split adjustment not verified", "NO_CORPORATE_ACTION_KNOWN_A": "fund A: no corporate action known (declared)", "NO_CORPORATE_ACTION_KNOWN_B": "fund B: no corporate action known (declared)",
                "FUND_IDENTITY_DECLARED_A": "fund A: identity declared by you", "FUND_IDENTITY_DECLARED_B": "fund B: identity declared by you", "FEE_NOT_OBSERVED": "a fee is not observed", "FEE_PERIOD_NOT_STATED": "a fee period is not stated", "FEE_PERIOD_DIFFERS": "the fee periods differ", "SAME_STATED_PERIOD": "same stated fee period",
                "CURRENT": "current", "STALE": "stale", "NO_DOCUMENT": "document not on file",
                "SAME_LISTING_CLASS_CONFLICT": "the same ticker on the same exchange is declared with two different share classes: one listing line has one class (check the identity of each side)"},
         "fr": {"ANNUALIZED": "annualisé", "CUMULATIVE": "cumulatif", "CALENDAR_YEAR": "année civile", "NAV": "valeur liquidative (VL)", "MARKET_PRICE": "prix du marché", "REINVESTED": "réinvesties", "NOT_REINVESTED": "non réinvesties", "NET_OF_FEES": "nets de frais", "BEFORE_FEES": "avant frais",
                "NO_CORPORATE_ACTION_KNOWN": "aucun fractionnement ni opération connue sur la période (votre déclaration)", "ADJUSTED_STATED": "ajustement indiqué par le document", "NOT_VERIFIED": "ajustement non vérifié", "NOT_STATED": "non indiqué", "percent": "pour cent",
                "SAME_BASIS": "même base indiquée", "INCOMPATIBLE": "non comparables", "LIMITED": "côte à côte seulement", "INTERVAL_DIFFERS": "les périodes de rendement n'ont pas la même durée", "INTERVAL_NOT_STATED": "un en-tête de colonne n'indique pas une durée fixe",
                "PERIOD_END_DIFFERS": "les fins de période indiquées diffèrent", "PERIOD_END_NOT_STATED": "une fin de période n'est pas indiquée", "MEASURE_DIFFERS": "rendements annualisés et cumulatifs (ou civils) de nature différente", "MEASURE_NOT_STATED": "une mesure n'est pas indiquée",
                "PRICE_NAV_DIFFERS": "un rendement au prix du marché et un rendement en VL", "PRICE_NAV_NOT_STATED": "base prix ou VL non indiquée", "REINVESTMENT_DIFFERS": "distributions réinvesties d'un seul côté", "REINVESTMENT_NOT_STATED": "réinvestissement non indiqué",
                "FEE_TREATMENT_DIFFERS": "nets de frais d'un côté, avant frais de l'autre", "FEE_TREATMENT_NOT_STATED": "traitement des frais non indiqué", "UNIT_DIFFERS": "unités différentes", "UNIT_NOT_STATED": "unité non indiquée", "CURRENCY_DIFFERS": "devises de négociation différentes",
                "SPLIT_ADJUSTMENT_NOT_VERIFIED_A": "fonds A : ajustement pour fractionnement non vérifié", "SPLIT_ADJUSTMENT_NOT_VERIFIED_B": "fonds B : ajustement pour fractionnement non vérifié", "NO_CORPORATE_ACTION_KNOWN_A": "fonds A : aucune opération connue (déclarée)", "NO_CORPORATE_ACTION_KNOWN_B": "fonds B : aucune opération connue (déclarée)",
                "FUND_IDENTITY_DECLARED_A": "fonds A : identité déclarée par vous", "FUND_IDENTITY_DECLARED_B": "fonds B : identité déclarée par vous", "FEE_NOT_OBSERVED": "des frais ne sont pas observés", "FEE_PERIOD_NOT_STATED": "une période de frais n'est pas indiquée", "FEE_PERIOD_DIFFERS": "les périodes de frais diffèrent", "SAME_STATED_PERIOD": "même période de frais indiquée",
                "CURRENT": "à jour", "STALE": "périmé", "NO_DOCUMENT": "document introuvable",
                "SAME_LISTING_CLASS_CONFLICT": "le même symbole sur la même bourse est déclaré avec deux catégories de parts différentes\u00a0: une ligne de cotation n’a qu’une catégorie (vérifiez l’identité de chaque côté)"}}
REFUSALS = {"en": {"QUOTE_NOT_IN_SOURCE": "A quotation was not found in the chosen document, so that basis cannot be stated. Nothing was saved.", "NO_DOCUMENT": "That document is not on file. Nothing was saved.",
                   "ETF_IDENTITY": "State the ticker, exchange, share class and trading currency of each fund. Nothing was saved.", "ETF_CELL": "Choose a value cell of the chosen document. Nothing was saved.",
                   "PERIOD_END_MISMATCH": "The date you entered differs from the date in your quotation. Nothing was saved.", "PREVIEW_STALE": "The comparison changed since it was shown. Nothing was saved.", "ETF_COMPARE": "Choose both funds. Nothing was saved."},
            "fr": {"QUOTE_NOT_IN_SOURCE": "Une citation est introuvable dans le document choisi ; cette base ne peut donc pas être indiquée. Rien n'a été enregistré.", "NO_DOCUMENT": "Ce document est introuvable. Rien n'a été enregistré.",
                   "ETF_IDENTITY": "Indiquez le symbole, la bourse, la catégorie de parts et la devise de négociation de chaque fonds. Rien n'a été enregistré.", "ETF_CELL": "Choisissez une cellule de valeur du document choisi. Rien n'a été enregistré.",
                   "PERIOD_END_MISMATCH": "La date saisie diffère de la date de votre citation. Rien n'a été enregistré.", "PREVIEW_STALE": "La comparaison a changé depuis son affichage. Rien n'a été enregistré.", "ETF_COMPARE": "Choisissez les deux fonds. Rien n'a été enregistré."}}
FIELDS = (("meas", "measure"), ("pn", "price_nav"), ("ri", "reinvestment"), ("ft", "fee_treatment"))
MONTHS = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}
MOIS = {"janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12}


def t(k, lang):
    return T["fr" if lang == "fr" else "en"][k]


def wd(k, lang):
    return WORDS["fr" if lang == "fr" else "en"].get(str(k), str(k))


def refusal(exc, lang):
    return REFUSALS["fr" if lang == "fr" else "en"].get(exc.code, FV.refusal(exc, lang))


def docs(desk) -> dict:
    """Every document pinned in this workspace's source index (sha → title, form, publication date, URL, media type, fictional flag)."""
    out = {}
    for sha, d in ((SI.load(desk.root) or {}).get("documents") or {}).items():
        pub = (d.get("publication") or [{}])[0]; ev = (d.get("events") or [{}])[0]
        out[sha] = {"title": pub.get("title") or ev.get("url") or sha[:12], "form": pub.get("form"), "published": pub.get("published_at"), "url": pub.get("url") or ev.get("url"), "media_type": d.get("media_type"),
                    "fictional": bool(pub.get("fictional")) or "FICTIONAL" in str(pub.get("title") or "").upper() or str(pub.get("form") or "").upper() == "FICTIONAL"}
    return out


def _open(desk, sha):
    op = SI.open_verified(desk.root, sha) if isinstance(sha, str) and len(sha) == 64 else None
    return op.get("raw") if op else None


def cells(raw: bytes) -> list:
    """VALUE cells of every parsed table: (table, row, col, row label, header, raw text, unit statement)."""
    out = []
    for tb in TB.extract(raw)["tables"]:
        if tb["status"] != "OK":
            continue
        for row in tb["rows"]:
            for v in row["values"]:
                if v["parsed"]["state"] == "VALUE":
                    out.append({"table": tb["index"], "row": v["row"], "col": v["col"], "row_label": row.get("label") or "", "header": " / ".join(v.get("headers") or []), "raw": v["parsed"]["raw"], "unit": v.get("unit") or {}})
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace(" ", " ").replace(" ", " ")).strip()


def quote_found(desk, raw: bytes, quote: str) -> bool:
    q = _norm(quote)
    return bool(q) and q in _norm(SV.text_view_for(raw, desk)["text"])


def _date_in(quote: str):
    s = _norm(quote).lower()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})", s)
    if m:
        return f"{m.group(3)}-{MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"
    m = re.search(r"\b(\d{1,2})\s+(janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre)\s+(\d{4})", s)
    if m:
        return f"{m.group(3)}-{MOIS[m.group(2)]:02d}-{int(m.group(1)):02d}"
    return None


def _g(q, k):
    v = q.get(k)
    return (v[0] if isinstance(v, list) and v else v) or ""


def observation(desk, q, side: str) -> dict:
    """One side's observation from the page's fields. Raises a typed refusal; never guesses a missing field."""
    g = lambda k: _g(q, f"{k}_{side}")
    sha = _g(q, "s" + side); cell = _g(q, "c" + side); D_ = docs(desk)
    raw = _open(desk, sha)
    if raw is None:
        raise DeltaRefusal("NO_DOCUMENT", f"fund {side.upper()}: the document is not on file")
    m = re.fullmatch(r"(\d+):(\d+):(\d+)", cell)
    hit = next((c for c in cells(raw) if m and (c["table"], c["row"], c["col"]) == tuple(int(x) for x in m.groups())), None) if not raw.startswith(b"%PDF") else None
    if hit is None:
        raise DeltaRefusal("ETF_CELL", f"fund {side.upper()}: choose a value cell")
    fund = {"ticker": g("fund").strip().upper(), "mic": g("mic").strip().upper(), "share_class": g("cls").strip(), "trading_currency": g("ccy").strip().upper(), "identity_basis": "DECLARED"}
    if not all(fund[k] for k in ("ticker", "mic", "share_class", "trading_currency")):
        raise DeltaRefusal("ETF_IDENTITY", f"fund {side.upper()}: ticker, exchange, share class and trading currency are required")

    def stated(value, quote, code):
        if not value or value == "NOT_STATED":
            return {"state": "NOT_STATED", "value": None, "quote": None}
        if not quote or not quote_found(desk, raw, quote):
            raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", f"fund {side.upper()}: {code}: the quotation is not in the document")
        return {"state": "STATED", "value": value, "quote": _norm(quote)}
    obs = {"schema": EF.RETURN_OBS_SCHEMA, "side": side.upper(), "fund": fund,
           "source": {"doc_sha256": sha, "url": D_.get(sha, {}).get("url"), "title": D_.get(sha, {}).get("title"), "form": D_.get(sha, {}).get("form"), "published": D_.get(sha, {}).get("published"), "fictional": D_.get(sha, {}).get("fictional", False),
                      "locator": {"kind": "TABLE_CELL", "table": hit["table"], "row": hit["row"], "col": hit["col"]}, "row_label": hit["row_label"], "header": hit["header"]},
           "value": {"raw": hit["raw"], "read_from": "CELL"}, "interval": {"header": hit["header"], "months": EF.interval_months(hit["header"])}}
    try:
        Decimal(hit["raw"].replace(",", ""))
    except InvalidOperation:
        raise DeltaRefusal("ETF_CELL", f"fund {side.upper()}: the chosen cell is not a number") from None
    end = g("end").strip(); endq = g("endq")
    if end:
        if not endq or not quote_found(desk, raw, endq):
            raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", f"fund {side.upper()}: period end: the quotation is not in the document")
        qd = _date_in(endq)
        if qd and qd != end:
            raise DeltaRefusal("PERIOD_END_MISMATCH", f"fund {side.upper()}: {end} differs from {qd} in the quotation")
        obs["period_end"] = {"state": "STATED", "value": end, "quote": _norm(endq), "date_in_quote": qd}
    else:
        obs["period_end"] = {"state": "NOT_STATED", "value": None, "quote": None}
    for k, f in FIELDS:
        v = g(k)
        if v and v != "NOT_STATED" and v not in EF.RETURN_CHOICES[f]:
            raise DeltaRefusal("ETF_COMPARE", f"fund {side.upper()}: {f}: unknown value")
        obs[f] = stated(v, g(k + "q"), f)
    u = hit["unit"]
    if u.get("state") == "SCOPED" and u.get("unit") == "percent":
        obs["unit"] = {"state": "STATED", "value": "percent", "quote": u.get("statement"), "basis": "TABLE_UNIT_STATEMENT"}
    elif obs["measure"]["state"] == "STATED" and "%" in (obs["measure"]["quote"] or ""):
        obs["unit"] = {"state": "STATED", "value": "percent", "quote": obs["measure"]["quote"], "basis": "MEASURE_QUOTATION"}
    else:
        obs["unit"] = {"state": "NOT_STATED", "value": None, "quote": None}
    fee, feeq, feep = g("fee").strip(), g("feeq"), g("feep")
    if fee:
        try:
            fv = Decimal(fee.replace(",", "."))
        except InvalidOperation:
            raise DeltaRefusal("ETF_COMPARE", f"fund {side.upper()}: the fee is not a decimal number") from None
        if not feeq or not quote_found(desk, raw, feeq) or fee.replace(",", ".") not in _norm(feeq).replace(",", "."):
            raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", f"fund {side.upper()}: fee: the quotation showing {fee}% is not in the document")
        if feep and not quote_found(desk, raw, feep):
            raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", f"fund {side.upper()}: fee period: the quotation is not in the document")
        obs["fee"] = {"state": "STATED", "value_percent": str(fv), "quote": _norm(feeq), "period": _norm(feep) or None}
    else:
        obs["fee"] = {"state": "NOT_OBSERVED"}
    sp = g("sp") or "NOT_VERIFIED"
    if sp not in EF.RETURN_CHOICES["split"]:
        raise DeltaRefusal("ETF_COMPARE", f"fund {side.upper()}: split: unknown value")
    if sp == "ADJUSTED_STATED":
        if not g("spq") or not quote_found(desk, raw, g("spq")):
            raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", f"fund {side.upper()}: split adjustment: the quotation is not in the document")
    obs["split"] = {"value": sp, "quote": _norm(g("spq")) if sp == "ADJUSTED_STATED" else None}
    obs["observation_digest"] = w.digest({k: v for k, v in obs.items() if k != "observation_digest"})
    return obs


def recheck(desk, obs) -> dict:
    """The stored observation against the current bytes: CURRENT, STALE (cell or quotation changed) or NO_DOCUMENT."""
    raw = _open(desk, obs["source"]["doc_sha256"])
    if raw is None:
        return {"state": "NO_DOCUMENT"}
    loc = obs["source"]["locator"]; hit = next((c for c in cells(raw) if (c["table"], c["row"], c["col"]) == (loc["table"], loc["row"], loc["col"])), None)
    why = []
    if hit is None or hit["raw"] != obs["value"]["raw"] or hit["header"] != obs["source"]["header"]:
        why.append("CELL_CHANGED")
    for f in ("period_end", "measure", "price_nav", "reinvestment", "fee_treatment"):
        if (obs.get(f) or {}).get("state") == "STATED" and not quote_found(desk, raw, obs[f]["quote"]):
            why.append(f"QUOTE_MISSING_{f.upper()}")
    for qq in ((obs.get("fee") or {}).get("quote"), (obs.get("fee") or {}).get("period"), (obs.get("split") or {}).get("quote")):
        if qq and not quote_found(desk, raw, qq):
            why.append("QUOTE_MISSING")
    return {"state": "STALE" if why else "CURRENT", "why": why}


def _token(a, b, res) -> str:
    return w.digest({"a": a["observation_digest"], "b": b["observation_digest"], "result": res["result_digest"], "route": "/project/etfcmp"})


def _cell_href(lang, pid, o):
    loc = o["source"]["locator"]
    return K.href("/project/doc", lang, {"pid": pid, "sha": o["source"]["doc_sha256"], "t": loc["table"], "r": loc["row"], "c": loc["col"]}) + "#cell"


def _quote_cell(lang, o, f):
    x_ = o.get(f) or {}
    if x_.get("state") != "STATED":
        return f'<span data-basis="{e(f)}" data-basis-state="NOT_STATED">{e(t("notstated", lang))}</span>'
    link = SV.href(lang, o["source"]["url"], x_["quote"], sha=o["source"]["doc_sha256"]) if o["source"].get("url") else None
    q = f'« {e(x_["quote"])} »' if lang == "fr" else f'“{e(x_["quote"])}”'
    return f'<span data-basis="{e(f)}" data-basis-state="STATED" data-basis-value="{e(x_["value"])}">{e(wd(x_["value"], lang))}</span> — ' + (f'<a href="{e(link)}">{q}</a>' if link else q)


HEDGE_NOTE = {"en": "Currency hedging is not recorded in a return observation: a hedged and an unhedged line that trade in the same currency are not told apart here, and a difference between them includes the hedge result. Check each fund's hedging policy before reading a difference.",
              "fr": "La couverture de change n’est pas enregistrée dans une observation de rendement\u00a0: une ligne couverte et une ligne non couverte négociées dans la même devise ne sont pas distinguées ici, et un écart entre elles inclut le résultat de la couverture. Vérifiez la politique de couverture de chaque fonds avant de lire un écart."}


HEDGE_SHORT = {"en": "currency hedging not established", "fr": "couverture de change non établie"}          # R03-43 xk (WF-06): beside every result state
HEDGE_LINE = {"en": "Currency hedging: not established. These observations do not record a hedging policy, so a hedged and an unhedged line trading in the same currency cannot be told apart.",
              "fr": "Couverture de change\u00a0: non établie. Ces observations n’enregistrent aucune politique de couverture\u00a0; une ligne couverte et une ligne non couverte négociées dans la même devise ne peuvent donc pas être distinguées."}
HEDGE_DIFF = {"en": "may include a currency-hedge result (hedging not established)", "fr": "peut inclure un résultat de couverture de change (couverture non établie)"}


def hedge_html(lang, a, b, res) -> str:
    """R03-43 xk (WF-06): the hedging state of a return comparison, recomputed from the observations (never read from a saved result)."""
    L = "fr" if lang == "fr" else "en"; h = EF.hedging_basis(a, b)
    return f'<p data-hedging="{e(h["state"])}" data-hedging-established="{"1" if h["established"] else "0"}"><strong>{e(HEDGE_LINE[L])}</strong></p>'


def result_html(lang, pid, a, b, res, checks=None) -> str:
    L = "fr" if lang == "fr" else "en"; cols = [a, b]
    head = ["", f'A · {a["fund"]["ticker"]}', f'B · {b["fund"]["ticker"]}']
    rows = [[e(t("identity", lang))] + [e(f'{o["fund"]["ticker"]} · {o["fund"]["mic"]} · {o["fund"]["share_class"]} · {o["fund"]["trading_currency"]} ({t("declared", lang)})') + (f' <span class="tag" data-fictional="1">{e(t("fict", lang))}</span>' if o["source"].get("fictional") else "") for o in cols],
            [e(t("src", lang))] + [e(f'{o["source"]["title"]} · {o["source"].get("form") or ""} · {o["source"].get("published") or ""} · ') + f'<code>{e(o["source"]["doc_sha256"][:16])}…</code>' for o in cols],
            [e(t("values", lang))] + [f'<a data-return-value="{e(o["value"]["raw"])}" href="{e(_cell_href(lang, pid, o))}">{e(o["value"]["raw"])}</a> <span class="mut">({e(t("cellnote", lang))}{_frtypo.colon(lang)} {e(t("tbl", lang))} {o["source"]["locator"]["table"]}, {e(t("row", lang))} {o["source"]["locator"]["row"]}, {e(t("col", lang))} {o["source"]["locator"]["col"]} — {e(o["source"]["row_label"])} / {e(o["source"]["header"])})</span>' for o in cols],
            [e("Période" if L == "fr" else "Period")] + [f'<span data-interval-months="{e(o["interval"]["months"] if o["interval"]["months"] is not None else "")}">{e(o["interval"]["header"])}</span> — ' + (f'<span data-period-end="{e(o["period_end"]["value"])}">{e(o["period_end"]["value"])}</span> ' + _quote_cell(lang, o, "period_end").split(" — ", 1)[-1] if o["period_end"]["state"] == "STATED" else f'<span data-period-end="">{e(t("notstated", lang))}</span>') for o in cols]]
    for k, f in FIELDS:
        rows.append([e(t(k, lang))] + [_quote_cell(lang, o, f) for o in cols])
    rows.append([e("Unité" if L == "fr" else "Unit")] + [f'<span data-unit="{e(o["unit"]["value"] or "")}">{e(wd(o["unit"]["value"], lang) if o["unit"]["value"] else t("notstated", lang))}</span>' for o in cols])
    rows.append([e(t("sp", lang))] + [f'<span data-split="{e(o["split"]["value"])}">{e(wd(o["split"]["value"], lang))}</span>' for o in cols])
    if checks:
        rows.append([e(t("check", lang))] + [f'<span data-source-check="{e(c["state"])}">{e(wd(c["state"], lang))}{(" — " + e(t("stale", lang))) if c["state"] == "STALE" else ""}</span>' for c in checks])
    out = [K.table(t("basis", lang), head, rows, numeric_from=9)]
    st = res["state"]
    hq = f' — <span data-hedging-short="NOT_RECORDED">{e(HEDGE_SHORT[L])}</span>' if st == "SAME_BASIS" else ""             # R03-43 xk (WF-06)
    out.append(f'<section data-cmp-state="{e(st)}" role="status"><h3>{e(t("result", lang))}{chr(0xa0) if L == "fr" else ""}: {e(wd(st, lang))}{hq}</h3>' + hedge_html(lang, a, b, res))
    if res["incompatible"]:
        out.append(f'<p><strong>{e(t("incompat", lang))}{_frtypo.colon(lang)}</strong></p><ul class=c>' + "".join(f'<li data-reason="{e(r_)}">{e(wd(r_, lang))}</li>' for r_ in res["incompatible"]) + "</ul>")
    if res["limited"]:
        out.append(f'<p><strong>{e(t("limited", lang))}{_frtypo.colon(lang)}</strong></p><ul class=c>' + "".join(f'<li data-reason="{e(r_)}">{e(wd(r_, lang))}</li>' for r_ in res["limited"]) + "</ul>")
    if res["difference_pp"] is not None:
        dv = res["difference_pp"].replace(".", ",") if L == "fr" else res["difference_pp"]
        out.append(f'<p data-difference-pp="{e(res["difference_pp"])}"><strong>{e(t("diff", lang))}</strong> (A − B){chr(0xa0) if L == "fr" else ""}: {e(dv)} <span data-difference-hedging="NOT_RECORDED">— {e(HEDGE_DIFF[L])}</span></p><p class="mut">{e(t("diff_note", lang))}</p>')
    if res["assumptions"]:
        out.append(f'<p>{e(t("assume", lang))}{_frtypo.colon(lang)}</p><ul class=c>' + "".join(f'<li data-assumption="{e(x_)}">{e(wd(x_, lang))}</li>' for x_ in res["assumptions"]) + "</ul>")
    fe = res["fees"]
    out.append(f'<h4>{e(t("fees_h", lang))}</h4><ul class=c>' + "".join(f'<li data-fee="{e(r_.get("value_percent") or "")}">{e(r_["fund"])}: ' + (e(f'{(r_["value_percent"].replace(".", ",") if L == "fr" else r_["value_percent"])} % — ') + (f'« {e(r_["quote"])} »' if L == "fr" else f'“{e(r_["quote"])}”') + f' — {e(r_.get("period") or t("notstated", lang))}' if r_.get("state") == "STATED" else e(t("notstated", lang))) + "</li>" for r_ in fe["rows"])
               + f'</ul><p data-fee-state="{e(fe["state"])}">{e(wd(fe["state"], lang))}. {e(t("fee_rule", lang))}</p>'
               + f'<p class="mut" data-hedging-not-recorded="1">{e(HEDGE_NOTE[L])}</p></section>')                     # R03-42 wf (WF-06): hedging is not a field of the observation
    return "".join(out)


def _sidefields(desk, lang, q, side, D_):
    g = lambda k: _g(q, f"{k}_{side}")
    sha = _g(q, "s" + side); cur = _g(q, "c" + side)
    opts = '<option value="">—</option>' + "".join(f'<option value="{K.esc_exact(s_)}"{" selected" if s_ == sha else ""}>{e((d_["title"] or "")[:90])} · {e(d_.get("form") or "")} · {e(d_.get("published") or "")}{" · " + e(t("fict", lang)) if d_["fictional"] else ""}</option>' for s_, d_ in sorted(D_.items(), key=lambda kv: kv[1]["title"] or ""))
    out = [f'<fieldset><legend>{e(t("side", lang))} {side.upper()}</legend><div class="grid"><label>{e(t("doc", lang))}<select name="s{side}">{opts}</select></label>']
    raw = _open(desk, sha) if sha else None
    if raw is not None and raw.startswith(b"%PDF"):
        out.append(f'<p class="mut">{e(t("pdf", lang))}</p>')
    elif raw is not None:
        cs = cells(raw)[:600]; key = lambda c: f'{c["table"]}:{c["row"]}:{c["col"]}'
        out.append(f'<label>{e(t("cell", lang))}<select name="c{side}"><option value="">—</option>' + "".join(f'<option value="{key(c)}"{" selected" if cur == key(c) else ""}>{e(t("tbl", lang))} {c["table"]} · {e(c["row_label"][:50])} · {e(c["header"][:30])} = {e(c["raw"])}</option>' for c in cs) + "</select></label>")
    inp = lambda k, typ="text": f'<label>{e(t(k, lang))}<input name="{k}_{side}" type="{typ}" value="{K.esc_exact(g(k))}"></label>'
    sel = lambda k, f: f'<label>{e(t(k, lang))}<select name="{k}_{side}"><option value="NOT_STATED">{e(t("notstated", lang))}</option>' + "".join(f'<option value="{o}"{" selected" if g(k) == o else ""}>{e(wd(o, lang))}</option>' for o in EF.RETURN_CHOICES[f]) + "</select></label>"
    out.append(inp("fund") + inp("mic") + inp("cls") + inp("ccy") + inp("end", "date") + inp("endq"))
    for k, f in FIELDS:
        out.append(sel(k, f) + inp(k + "q"))
    out.append(inp("fee") + inp("feeq") + inp("feep") + f'<label>{e(t("sp", lang))}<select name="sp_{side}">' + "".join(f'<option value="{o}"{" selected" if (g("sp") or "NOT_VERIFIED") == o else ""}>{e(wd(o, lang))}</option>' for o in EF.RETURN_CHOICES["split"]) + "</select></label>" + inp("spq"))
    out.append("</div></fieldset>")
    return "".join(out)


def saved(desk, pid) -> list:
    return [r_ for r_ in R.ResearchStore(desk.root).current("NOTE") if (r_["body"] or {}).get("schema") == EF.RETURN_CMP_SCHEMA and r_["body"].get("project") == pid]


def v_etfcmp(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; D_ = docs(desk)
    out = [f'<p>{e(t("lead", lang))}</p>', f'<p class="banner">{e(t("draft", lang))}</p>']
    if _g(q, "id"):                                                          # reopen a saved comparison: recheck the bytes, recompute from the stored observations
        r_ = R.ResearchStore(desk.root).get(_g(q, "id")); b = r_["body"]
        if b.get("schema") != EF.RETURN_CMP_SCHEMA or b.get("project") != pid:
            raise DeltaRefusal("ETF_COMPARE", "not a saved ETF return comparison of this project")
        a_, b_ = b["a"], b["b"]; rp = EF.reproduce_returns(b); checks = [recheck(desk, a_), recheck(desk, b_)]
        ok = rp["state"] == "REPRODUCED"; rl = ", ".join(f'{x["code"]} ({x["since"]})' for x in rp["rules"])   # IR42-04
        verdict = t("repro_ok", lang) if ok else (t("repro_rule", lang).format(rules=rl, now=wd(rp["again"]["state"], lang) + " (" + "; ".join(wd(c_, lang) for c_ in rp["again"]["incompatible"]) + ")") if rp["state"] == "RECOMPUTED_UNDER_LATER_RULE" else t("repro_bad", lang))
        out.append(f'<section data-reopened="{e(r_["id"])}" data-reproduced="{"1" if ok else "0"}" data-repro-state="{e(rp["state"])}"><h2>{e(r_["name"])} ({e(r_["id"])} v{r_["revision"]})</h2><p>{e(t("repro", lang))}{_frtypo.colon(lang)} <b>{e(verdict)}</b></p>'
                   + (f'<p class="flash" role="alert" data-historical="1">{e(t("hist", lang))}</p>' if any(c["state"] != "CURRENT" for c in checks) else "") + result_html(lang, pid, a_, b_, b["result"], checks) + "</section>")
    form = (V.hid("pid", pid) + _sidefields(desk, lang, q, "a", D_) + _sidefields(desk, lang, q, "b", D_) + f'<p><button name="go" value="1">{e(t("compare", lang))}</button> <button class="sec" name="go" value="">{e(t("show_cells", lang))}</button></p>')
    if not _g(q, "id"):
        out.append(f'{K.prg_open("/project/etfcmp", lang)}<input type="hidden" name="lang" value="{K.esc_exact(lang)}">{form}</form>')
        if _g(q, "go"):
            try:
                a_, b_ = observation(desk, q, "a"), observation(desk, q, "b"); res = EF.compare_returns(a_, b_)
                keep = "".join(f'<input type="hidden" name="{K.esc_exact(k)}" value="{K.esc_exact(_g(q, k))}">' for k in sorted(q) if k not in ("lang", "csrf", "go", "token") and _g(q, k))
                out.append(f'<section data-preview="1"><h2>{e(t("result", lang))}</h2>{result_html(lang, pid, a_, b_, res)}'
                           f'<form method="post" action="{e(K.href("/project/etfcmp/save", lang, {}))}" data-save-offered="1">{V.hid("csrf", csrf)}{keep}{V.hid("token", _token(a_, b_, res))}<button>{e(t("save", lang))}</button></form></section>')
            except DeltaRefusal as exc:
                out.append(f'<p class="flash" role="alert" data-refused="{e(exc.code)}">{e(refusal(exc, lang))}</p>')
    rows = []
    for r_ in saved(desk, pid):
        b = r_["body"]; ch = [recheck(desk, b["a"]), recheck(desk, b["b"])]; cur = "CURRENT" if all(c["state"] == "CURRENT" for c in ch) else ("NO_DOCUMENT" if any(c["state"] == "NO_DOCUMENT" for c in ch) else "STALE")
        rows.append([f'<a data-saved-cmp="{e(r_["id"])}" href="{e(K.href("/project/etfcmp", lang, {"pid": pid, "id": r_["id"]}))}">{e(r_["id"])}</a>', e(f'{b["a"]["fund"]["ticker"]} / {b["b"]["fund"]["ticker"]}'), f'<span data-saved-state="{e(b["result"]["state"])}">{e(wd(b["result"]["state"], lang))}</span>' + _later_mark(b, lang) + (f' <span data-saved-hedging="NOT_RECORDED">({e(HEDGE_SHORT["fr" if lang == "fr" else "en"])})</span>' if b["result"]["state"] == "SAME_BASIS" else ""), f'<span data-saved-check="{cur}">{e(wd(cur, lang))}</span>'])
    out.append(K.table(t("saved", lang), ["Id", t("side", lang), t("result", lang), t("check", lang)], rows, numeric_from=9) if rows else f'<h2>{e(t("saved", lang))}</h2><p>{e(t("none", lang))}</p>')
    return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


def _later_mark(b, lang) -> str:
    """IR42-205: the saved list says when a rule added later gives a different answer (open the comparison for both)."""
    try:
        rp = EF.reproduce_returns(b)
    except Exception:                                                         # noqa: BLE001 — the reopened page reports it
        return ""
    if rp["state"] != "RECOMPUTED_UNDER_LATER_RULE":
        return ""
    fr = lang == "fr"
    return f' <span data-saved-later-rule="{e(",".join(r_["code"] for r_ in rp["rules"]))}">({e("selon une règle ajoutée ensuite" if fr else "under a rule added later")}{chr(0xa0) if fr else ""}: {e(wd(rp["again"]["state"], lang))})</span>'


def post(desk, path, form, multi, lang, csrf):
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]
        if path != "/project/etfcmp/save":
            return ("html", 404, b"not found")
        if not R.is_isolated(desk.root):
            raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "drafts are saved only in an isolated workspace")
        a_, b_ = observation(desk, form, "a"), observation(desk, form, "b"); res = EF.compare_returns(a_, b_)
        if _token(a_, b_, res) != form.get("token"):
            raise DeltaRefusal("PREVIEW_STALE", "the comparison changed since it was shown; nothing was saved")
        from v9.delta import prep as PRP
        body = {"schema": EF.RETURN_CMP_SCHEMA, "project": pid, "a": a_, "b": b_, "result": EF.saved_result(res), "research_preparation": (PRP.status(desk.root) or {}).get("state"),
                "not_claimed": ["an investment ranking", "a forecast", "a recommendation", "a fee-adjusted return"]}
        r_ = R.ResearchStore(desk.root).save("NOTE", body, name=f'{NOTE_NAME}: {a_["fund"]["ticker"]} / {b_["fund"]["ticker"]} ({res["state"]}{"; HEDGING_NOT_RECORDED" if res["state"] == "SAME_BASIS" else ""})')
        return ("redirect", K.href("/project/etfcmp", lang, {"pid": pid, "id": r_["id"]}))
    except (DeltaRefusal, KeyError) as exc:
        msg = refusal(exc, lang) if isinstance(exc, DeltaRefusal) else str(exc)
        if not form.get("pid"):
            return ("html", 409, FV.shell(lang, t("h", lang), f'<p class="flash" role="alert">{e(msg)}</p>', {}))
        return ("html", 409, v_etfcmp(desk, lang, {k: [v] for k, v in form.items() if k not in ("csrf", "token")}, csrf, flash=msg))

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T, WORDS, REFUSALS)
