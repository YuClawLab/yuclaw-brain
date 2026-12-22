"""Organized financing workbook (N4): Overview, Sources, Assumptions, Obligations, Cash bridge, Shares, Sensitivities,
Proposed changes. Formulas use DEFINED NAMES over the Assumptions sheet (yellow cells are the only editable cells);
every formula row carries the literal value YUCLAW computed for the saved scenario in the next column, so a spreadsheet
application's recalculation can be checked cell by cell (recalc_check). Missing customer inputs give the text
UNAVAILABLE in both columns, never zero. Source facts are literal and protected."""
from __future__ import annotations

import io
import pathlib
import re
import shutil
import subprocess
from decimal import Decimal as D

from v9.delta.export import _put
from v9.delta import workspace as w

SHEETS = ("Overview", "Sources", "Assumptions", "Obligations", "Cash bridge", "Shares", "Sensitivities", "Proposed changes")
UNAV = "UNAVAILABLE"
T = {"item": ("Item", "Élément"), "formula": ("Spreadsheet result (formula, approximate)", "Résultat du tableur (formule, approximatif)"), "yuclaw": ("Recorded YUCLAW value (not a formula)", "Valeur YUCLAW enregistrée (pas une formule)"), "note": ("Note", "Note"),
     "value": ("Value — edit yellow cells", "Valeur — modifiez les cellules jaunes"), "unit": ("Unit", "Unité"), "meaning": ("Meaning", "Signification"),
     "oc": ("Operating cash before interest", "Trésorerie d'exploitation avant intérêts"), "capex": ("Capex (excl. capitalized interest)", "Investissements (hors intérêts capitalisés)"),
     "int": ("Cash interest", "Intérêts payés"), "prin": ("Principal due", "Principal dû"), "after": ("Cash after obligations", "Trésorerie après obligations"),
     "shares": ("Shares at period end (m)", "Actions en fin de période (M)"), "dist": ("Shareholder distributions", "Distributions aux actionnaires"), "ps": ("Per share ($)", "Par action ($)"), "close": ("Closing usable cash", "Trésorerie utilisable de clôture"),
     "hurdle": ("Operating cash needed for the target per share", "Trésorerie d'exploitation requise pour la cible par action"), "gap": ("Gap to your operating cash", "Écart avec votre trésorerie d'exploitation"),
     "put": ("put fraction (0-1)", "fraction remboursée (0-1)"), "conv": ("convert fraction (0-1)", "fraction convertie (0-1)"), "settle": ("share-settled fraction (0-1)", "fraction réglée en actions (0-1)"),
     "convper": ("conversion period", "période de conversion"), "option": ("purchasers' option exercised (0/1)", "option des acheteurs exercée (0/1)"),
     "price": ("share price at conversion (0 = not applied)", "cours à la conversion (0 = non appliqué)"), "open": ("usable cash at window start (blank = unknown)", "trésorerie utilisable au début (vide = inconnue)"),
     "target": ("target cash per share (blank = none)", "cible de trésorerie par action (vide = aucune)"), "addp": ("additional principal", "principal supplémentaire"), "iss": ("new shares issued (m)", "actions nouvelles émises (M)"),
     "w_peff": ("principal in scenario", "principal dans le scénario"), "w_put": ("put for cash", "put en numéraire"), "w_noput": ("no put", "pas de put"), "w_convp": ("converted principal", "principal converti"),
     "w_held": ("held to maturity", "conservé jusqu'à l'échéance"), "w_csh": ("share-settled conversion shares (m)", "actions de conversion réglées en actions (M)"), "w_ccash": ("cash-settled converted principal", "principal converti réglé en numéraire"),
     "w_off": ("capped-call offset shares (m)", "actions compensées par le capped call (M)"), "w_check": ("check put + convert <= 1", "contrôle put + conversion <= 1"), "w_due": ("Principal due by period (all instruments)", "Principal dû par période (tous instruments)"),
     "w_tl": ("Timeline by instrument — YUCLAW values for the saved scenario (literal)", "Calendrier par instrument — valeurs YUCLAW du scénario enregistré (littérales)"), "w_instr": ("instrument", "instrument"), "w_oc": ("opening → closing", "ouverture → clôture"),
     "w_bridge": ("Reported bridge (literal, from the filing)", "Pont publié (littéral, tiré du dépôt)"), "w_bcheck": ("check: opening + operating + investing + financing − closing", "contrôle : ouverture + exploitation + investissement + financement − clôture"),
     "w_conv": ("Convention", "Convention"), "w_src": ("fact id|value|unit|date|status|source (URL)|exact passage (source language)", "identifiant du fait|valeur|unité|date|statut|source (URL)|passage exact (langue de la source)"),
     "w_sens": ("Values computed by YUCLAW for this scenario (literal, not live formulas)", "Valeurs calculées par YUCLAW pour ce scénario (littérales, pas des formules)"), "w_rows": ("rows", "lignes"), "w_cols": ("columns", "colonnes"),
     "w_nosens": ("No sensitivity grid for this scenario.", "Pas de grille de sensibilité pour ce scénario."), "w_pc": ("item|current model|proposed|status|basis", "élément|modèle actuel|proposé|statut|base"),
     "w_nopc": ("No proposed changes.", "Aucun changement proposé."), "w_cmp": ("group|item|before|after|change", "groupe|élément|avant|après|écart"),
     "w_four": ("metric|A|B|C|D|put effect (B-A)|capex effect (C-A)|D-A|interaction", "mesure|A|B|C|D|effet du put (B-A)|effet des investissements (C-A)|D-A|interaction"),
     "dscap": ("Debt-service cap (own instrument)", "Plafond de service de la dette (propre instrument)"),
     "opening_at_start": ("opening at window start", "ouverture au début de la fenêtre"), "elig": ("Eligible project capex", "Investissements de projet admissibles"),
     "rel": ("Authorized project-fund release", "Déblocage autorisé des fonds de projet"), "dsrel": ("Debt-service reserve applied", "Réserve de service de la dette utilisée"),
     "transfer": ("Net internal transfer to", "Transfert interne net vers"), "funded_capex": ("capex paid from these funds", "investissements payés par ces fonds"),
     "funded_ds": ("debt service paid from these funds", "service de la dette payé par ces fonds"), "closing": ("closing", "clôture"),
     "close_ops": ("Closing cash available for operations", "Trésorerie de clôture disponible pour l'exploitation"),
     "readme": ("Edit only yellow cells on 'Assumptions'. Formulas are calculated by your spreadsheet application; the literal YUCLAW column lets you check them. Research draft, pending owner review; not investment advice.",
                "Modifiez seulement les cellules jaunes de « Assumptions ». Les formules sont calculées par votre tableur ; la colonne littérale YUCLAW permet de les vérifier. Brouillon de recherche, en attente de revue ; pas un conseil en placement.")}


def _t(k, lang):
    return T[k][0 if lang == "en" else 1]


def _L(x, lang):
    return x.get(lang) or x.get("en") if isinstance(x, dict) else x


def _nm(*parts) -> str:
    n = "_".join(re.sub(r"[^A-Za-z0-9]", "", str(p).replace("+", "plus")) for p in parts)
    return "y_" + n if not n[:1].isalpha() else n


def _lit(v):
    """Literal YUCLAW value cell: Decimal number or the UNAVAILABLE text. R03-33: an exact value that a spreadsheet number cannot hold
    (an exact fraction 'p/q', or more than 15 significant digits) is written as its exact text instead of a rounded double."""
    if v is None:
        return UNAV
    sv = str(v)
    if "/" in sv or len(sv.replace("-", "").replace(".", "").lstrip("0") or "0") > 15:
        return sv
    return D(sv)


def _ibasis(case, basis, lang):
    """French interest basis: the case's own French text when stored, else the display translation; English otherwise."""
    if lang != "fr":
        return basis
    from v9.delta.i18n_fr import fr
    fb = (case.get("interest") or {}).get("basis_fr"); en = (case.get("interest") or {}).get("basis", "")
    head, sep, tail = basis.partition(" — ")
    if sep and tail == en:
        return f"{'cas ' + head.replace(' case', '') if head.endswith(' case') else head} — {fb or fr(en)}"
    return fr(basis)


def _evidence(case) -> list[dict]:
    out, seen = [], set()
    def walk(x):
        if isinstance(x, dict):
            if "fact_id" in x and "url" in x and x["fact_id"] not in seen:
                seen.add(x["fact_id"]); out.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(case); return out


# R03-35 (R34-NATIVE-LAYOUT-01): readable columns at 100% zoom. Widths are in characters; long text wraps and its row is made tall enough.
LAYOUT = {"Overview": (60, 34, 20, 20, 20, 20, 20, 20, 20), "Sources": (30, 20, 18, 14, 26, 46, 80), "Assumptions": (58, 22, 20, 60), "Obligations": (58, 26, 26, 60),
          "Cash bridge": (58, 26, 26, 60), "Shares": (58, 26, 26, 60), "Sensitivities": (60,), "Proposed changes": (34, 34, 34, 30, 60)}
RESULT_SHEETS = ("Obligations", "Cash bridge", "Shares")


# the generator's own fixed English strings on a French sheet (whole-cell patterns; source passages, customer text and formulas are not touched)
FR_FIXED = [(re.compile("^" + a + "$"), b) for a, b in (
    (r"customer estimate; blank = unknown", "estimation du client ; vide = inconnu"), (r"customer override", "valeur saisie par le client"), (r"assumption \(default 0\)", "hypothèse (0 par défaut)"),
    (r"shareholder distributions: policy assumption, not an obligation", "distributions aux actionnaires : hypothèse de politique, pas une obligation"),
    (r"UNKNOWN in filings: an assumption", "INCONNU dans les dépôts : une hypothèse"), (r"used for capped-call offset only", "utilisé seulement pour la compensation du capped call"),
    (r"not reported for 1 Jan of the first window year", "non publié au 1er janvier de la première année de la fenêtre"), (r"for the break-even row", "pour la ligne du seuil"),
    (r"holder put on (.+)", r"put du porteur le \1"), (r"no put: keep 0", "pas de put : laisser 0"), (r"put \+ convert must not exceed 1", "put + conversion ne doivent pas dépasser 1"),
    (r"rest of converted principal is paid in cash", "le reste du principal converti est payé en numéraire"), (r"period", "période"), (r"period in which conversions settle", "période de règlement des conversions"),
    (r"hypothetical unless sourced eligibility exists", "hypothétique sauf admissibilité sourcée"), (r"authorized release \(assumption\)", "déblocage autorisé (hypothèse)"),
    (r"debt-service reserve applied \(assumption\)", "réserve de service de la dette utilisée (hypothèse)"), (r"net internal transfer \(cancels in total\)", "transfert interne net (nul au total)"),
    (r"YUCLAW contract-derived cap \(literal\): own instrument interest \+ own principal", "plafond contractuel calculé par YUCLAW (littéral) : intérêts et principal du même instrument"),
    (r"dated balance carried to window start \(no roll-forward\)", "solde daté reporté au début de la fenêtre (sans mise à jour)"),
    (r"only if exercised", "seulement si exercée"), (r"must read OK", "doit indiquer OK"), (r"must be 0", "doit être 0"), (r"(.+) — option principal", r"\1 — principal de l'option"),
    (r"(.+) — conversion rate per \$1,000", r"\1 — taux de conversion par 1 000 $"), (r"(.+) — capped-call cap \(\$; 0 = none/not retrieved\)", r"\1 — plafond du capped call ($ ; 0 = aucun/non obtenu)"),
    (r"Increase over the old count \(new ÷ baseline\)", "Hausse par rapport à l'ancien nombre (nouvelles ÷ base)"), (r"Ownership given up by existing holders \(new ÷ total\)", "Part cédée par les porteurs existants (nouvelles ÷ total)"),
    (r"new shares ÷ baseline shares \(how much the count grows\)", "actions nouvelles ÷ actions de base (croissance du nombre)"),
    (r"new shares ÷ \(baseline \+ new shares\) \(fraction of the company existing holders no longer own\)", "actions nouvelles ÷ (base + nouvelles) (part de la société que les porteurs existants ne détiennent plus)"),
    (r"([A-Z]{3}) per share", r"\1 par action"), (r"([A-Z]{3}) units", r"\1 (unités)"), (r"([A-Z]{3}) thousands", r"milliers de \1"), (r"([A-Z]{3}) millions", r"millions de \1"), (r"([A-Z]{3}) billions", r"milliards de \1"),
    (r"million shares", "millions d'actions"), (r"thousand shares", "milliers d'actions"), (r"shares", "actions"), (r"Window (\S+) — (.*)", r"Période \1 — \2"),
    (r"(.+) — as of (\S+) — scenario: (.*)", r"\1 — au \2 — scénario : \3"))]


def _fr_labels(wb) -> None:
    for ws in wb.worksheets:
        if ws.title == "Sources":
            continue
        for row in ws.iter_rows():
            for c in row:
                if c.data_type == "s" and isinstance(c.value, str) and c.column != 2:      # column B: values, formulas and choices
                    for rx, fr in FR_FIXED:
                        if rx.match(c.value):
                            c.value = rx.sub(fr, c.value); c.data_type = "s"; break


def _lines(text: str, width: float) -> int:
    import textwrap
    return sum(max(1, len(textwrap.wrap(x, max(4, int(width)), break_long_words=True))) for x in text.split("\n")) or 1


def apply_layout(wb) -> None:
    """Column widths, wrapping, alignment and row heights only: no value, formula, type, name, number format or protection changes."""
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter
    for title, widths in LAYOUT.items():
        ws = wb[title]
        wd = lambda j: widths[j - 1] if j <= len(widths) else 22
        for j in range(1, max(ws.max_column, len(widths)) + 1):
            ws.column_dimensions[get_column_letter(j)].width = wd(j)
        for row in ws.iter_rows():
            n = 1
            for c in row:
                if c.value is None:
                    continue
                figure = title in RESULT_SHEETS and c.column in (2, 3) or title == "Assumptions" and c.column == 2
                text = c.value if isinstance(c.value, str) and not c.value.startswith("=") else ""
                # formula results, recorded values, UNAVAILABLE and exact fractions share one right edge; everything else reads from the left
                right = figure and len(text) <= 60
                c.alignment = Alignment(horizontal="right" if right else "left" if text else None, vertical="top", wrap_text=True, indent=1 if text and not right and c.column > 1 else 0)
                n = max(n, _lines(text, wd(c.column) * (0.9 if c.font.b else 1)))
            if n > 1:
                ws.row_dimensions[row[0].row].height = min(409, 15 * n + 1)
        if title in RESULT_SHEETS + ("Assumptions", "Sources"):
            ws.freeze_panes = "A2"


def financing_workbook(case: dict, result: dict, *, before: dict | None = None, scenario_name: str = "", overview_lines=(), proposed_changes=(), sensitivity=None, lang="en", four=None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Protection
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.workbook.protection import WorkbookProtection
    from openpyxl.worksheet.datavalidation import DataValidation
    dims = result.get("dimensions")                                                 # R03-37: a converted result carries its scales and the formulas convert the same way
    if not dims:
        w.require_scales(case)                                                      # R03-36: any other result must come from a case with one scale
    K1, K2 = ("*money_scale/share_scale", "*share_scale/money_scale") if dims else ("", "")
    a = result["assumptions"]; pkeys = [p["key"] for p in case["periods"]]; window = result["window"]
    MU = ((case.get("unit") or "USD").split()[0][:3] or "USD") + " m"                 # money unit from the case (CAD cases are not labelled USD)
    if result.get("precision") == "yuclaw.calc-precision/exact-2":                  # R03-33: a full exact result states the case's own money scale
        MU = (case.get("unit") or "USD").split(";")[0].strip() or MU
    parts_ = [x.strip() for x in (case.get("unit") or "").split(";")]                # R03-35: a case not stated in millions is never labelled in millions
    if re.match(r"^[A-Z]{3}( units| thousands| billions)?$", parts_[0]):
        MU = parts_[0]
    SU = re.sub(r"\s*\(.*\)$", "", parts_[1]) if len(parts_) > 1 else "million shares"
    def _t(k, lang, _base=globals()["_t"]):
        v = _base(k, lang)
        return v if SU == "million shares" else re.sub(r" \([mM]\)$", f" ({SU})", v)
    CCY = (case.get("unit") or "USD")[:3]; PSU = f"{CCY} per share"
    wb = Workbook(); sh = {n: (wb.active if i == 0 else wb.create_sheet(n)) for i, n in enumerate(SHEETS)}; sh["Overview"].title = "Overview"
    bold = Font(name="Calibri", size=11, bold=True); yellow = PatternFill("solid", fgColor="FFF2CC")
    names = {}
    def name(n, sheet, row, col="B"):
        names[n] = f"'{sheet}'!${col}${row}"; wb.defined_names[n] = DefinedName(n, attr_text=names[n])
    def hdr(ws, row, *cols):
        for j, c in enumerate(cols, 1):
            _put(ws, row, j, c); ws.cell(row=row, column=j).font = bold
    # ---------------- Assumptions (the only editable sheet)
    s = sh["Assumptions"]; hdr(s, 1, _t("item", lang), _t("value", lang), _t("unit", lang), _t("meaning", lang)); r = 2
    dv01 = DataValidation(type="decimal", operator="between", formula1="0", formula2="1"); dvb = DataValidation(type="whole", operator="between", formula1="0", formula2="1")
    dvp = DataValidation(type="list", formula1='"' + ",".join(pkeys) + '"'); dvn = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0")
    for dv in (dv01, dvb, dvp, dvn):
        s.add_data_validation(dv)
    def edit(n, label, value, unit, meaning, dv=None):
        nonlocal r
        _put(s, r, 1, label); c = s.cell(row=r, column=2); c.value = value; c.fill = yellow; c.protection = Protection(locked=False)
        if dv is not None:
            dv.add(c)
        _put(s, r, 3, unit); _put(s, r, 4, meaning); name(n, "Assumptions", r); r += 1
    for y in window:
        edit(_nm("oc", y), f"{_t('oc', lang)} {y}", None if y not in a["operating_cash"] else D(a["operating_cash"][y]), MU, "customer estimate; blank = unknown")
        edit(_nm("capex", y), f"{_t('capex', lang)} {y}", None if y not in a["capex"] else D(a["capex"][y]), MU, "customer estimate; blank = unknown", dvn)
        if "distributions" in a:
            edit(_nm("dist", y), f"{_t('dist', lang)} {y}", D(a["distributions"].get(y, "0")), MU, "shareholder distributions: policy assumption, not an obligation", dvn)
        iv = result["interest_by_period"][y]["value"]
        edit(_nm("int", y), f"{_t('int', lang)} {y}", None if iv is None else D(iv), MU, _ibasis(case, result["interest_by_period"][y]["basis"], lang)[:250], dvn)
    for p in pkeys:
        edit(_nm("addp", p), f"{_t('addp', lang)} {p}", D(a["additional_principal"].get(p, "0")), MU, "assumption (default 0)", dvn)
        edit(_nm("iss", p), f"{_t('iss', lang)} {p}", D(a["share_issuance"].get(p, "0")), SU, "assumption (default 0)", dvn)
    conv = [o for o in case["obligations"] if o["kind"] == "convertible"]
    for o in conv:
        k = o["key"]; x = a["issues"][k]
        edit(_nm("put", k), f"{_L(o['label'], lang)}: {_t('put', lang)}", D(x["put_fraction"]), "0-1", "holder put on " + str(o.get("put_date")) if o.get("put_date") else "no put: keep 0", dv01)
        edit(_nm("conv", k), f"{_L(o['label'], lang)}: {_t('conv', lang)}", D(x["convert_fraction"]), "0-1", "put + convert must not exceed 1", dv01)
        edit(_nm("settle", k), f"{_L(o['label'], lang)}: {_t('settle', lang)}", D(x["share_settled_fraction"]), "0-1", "rest of converted principal is paid in cash", dv01)
        edit(_nm("convper", k), f"{_L(o['label'], lang)}: {_t('convper', lang)}", w.period_of(case, x["conversion_year"]), "period", "period in which conversions settle", dvp)
    edit("option_exercised", _t("option", lang), 1 if a["option_exercised"] else 0, "0/1", "UNKNOWN in filings: an assumption", dvb)
    edit("share_price", _t("price", lang), D(a["share_price"]) if a["share_price"] is not None else 0, "USD", "used for capped-call offset only", dvn)
    edit("opening_cash", _t("open", lang), None if a["opening_usable_cash"] is None else D(a["opening_usable_cash"]), MU, "not reported for 1 Jan of the first window year")
    accts = case.get("accounts") or []; acc_res = result.get("accounts") or {}
    kind = {x["key"]: x["kind"] for x in accts}; ops_k = next((k for k, v in kind.items() if v == "unrestricted"), None)
    for x in accts:
        if x["key"] == ops_k:
            continue
        ov_ = a.get("opening_reserved", {}).get(x["key"]); val = D(ov_) if ov_ is not None else D(x["opening"]["value"])
        edit(_nm("resopen", x["key"]), f"{_L(x['label'], lang)} — {_t('opening_at_start', lang)}", val, MU, x["opening"].get("carry_status", "dated balance carried to window start (no roll-forward)")[:200])
    if accts:
        from v9.delta.workspace import _instrument_ds
        first_k = {kd: next((x["key"] for x in accts if x["kind"] == kd), None) for kd in ("project", "debt_service")}
        def per(slot, k, y, kd):
            v = (a.get(slot + "_acct") or {}).get(k, {}).get(y)
            return D(v) if v is not None else (D(a.get(slot, {}).get(y, "0")) if k == first_k[kd] else D(0))
        for y in window:
            for x in accts:
                k = x["key"]
                if x["kind"] == "project":
                    edit(_nm("elig", k, y), f"{_t('elig', lang)} — {_L(x['label'], lang)} {y}", per("eligible_project_capex", k, y, "project"), MU, "hypothetical unless sourced eligibility exists", dvn)
                    edit(_nm("rel", k, y), f"{_t('rel', lang)} — {_L(x['label'], lang)} {y}", per("project_release", k, y, "project"), MU, "authorized release (assumption)", dvn)
                elif x["kind"] == "debt_service":
                    edit(_nm("dsrel", k, y), f"{_t('dsrel', lang)} — {_L(x['label'], lang)} {y}", per("debt_service_release", k, y, "debt_service"), MU, "debt-service reserve applied (assumption)", dvn)
                    cap = _instrument_ds(case, a, x, y, None)
                    if cap is not None:
                        lit_cap = _lit(__import__("v9.delta.workspace", fromlist=["xs"]).xs(cap)) if not isinstance(cap, D) else cap      # R03-34: an exact (Fraction) cap is written exactly
                        _put(s, r, 1, f"{_t('dscap', lang)} — {_L(x['label'], lang)} {y}"); s.cell(row=r, column=2).value = lit_cap; _put(s, r, 3, MU); _put(s, r, 4, "YUCLAW contract-derived cap (literal): own instrument interest + own principal")
                        name(_nm("dscap", k, y), "Assumptions", r); r += 1
            for x in accts:
                net = sum((D(tr["amount"]) * (1 if tr["to"] == x["key"] else -1) for tr in a.get("transfers", []) if tr["year"] == y and x["key"] in (tr["to"], tr["from"])), D(0))
                edit(_nm("tr", x["key"], y), f"{_t('transfer', lang)} {_L(x['label'], lang)} {y}", net, MU, "net internal transfer (cancels in total)")
    edit("target_ps", _t("target", lang), None if a["target_per_share"] is None else D(a["target_per_share"]), "USD per share", "for the break-even row")
    if dims:
        for n_, v_, lab_ in (("money_scale", dims["money_scale"], "Money scale — one amount equals this many " + dims["currency"]), ("share_scale", dims["share_scale"], "Share scale — one unit equals this many shares")):
            _put(s, r, 1, lab_); s.cell(row=r, column=2).value = v_; _put(s, r, 3, "×"); _put(s, r, 4, "fixed by the case unit; used by the per-share, target and conversion formulas"); name(n_, "Assumptions", r); r += 1
    s.protection.sheet = True
    # ---------------- Obligations (literal sourced inputs + formulas)
    o_ = sh["Obligations"]; hdr(o_, 1, _t("item", lang), _t("formula", lang), _t("yuclaw", lang), _t("note", lang)); r = 2
    def lit(ws, n, label, value, note=""):
        nonlocal r
        _put(ws, r, 1, label); ws.cell(row=r, column=2).value = value; _put(ws, r, 4, note)
        if n:
            name(n, ws.title, r)
        r += 1
    def fx(ws, n, label, formula, yuclaw, note=""):
        nonlocal r
        _put(ws, r, 1, label); ws.cell(row=r, column=2).value = formula; ws.cell(row=r, column=3).value = _lit(yuclaw); _put(ws, r, 4, note)
        if n:
            name(n, ws.title, r)
        r += 1
    scheds = [x for x in case["obligations"] if x["kind"] == "scheduled"]          # every scheduled obligation (NBIS has eight series)
    for ob in case["obligations"]:
        if ob["kind"] == "scheduled":
            for p in pkeys:
                lit(o_, _nm("sch", ob["key"], p), f"{_L(ob['label'], lang)} — {'prévu' if lang == 'fr' else 'scheduled'} {p}", D(ob["schedule"].get(p, "0")), ((ob.get("basis_fr") if lang == "fr" else None) or ob.get("basis", ""))[:200])
    issues = {i["issue"]: i for i in result["issues"]}
    for ob in conv:
        k = ob["key"]; it = issues[k]
        lit(o_, _nm("prin", k), f"{_L(ob['label'], lang)} — principal", D(ob["principal"]), ((ob.get("basis_fr") if lang == "fr" else None) or ob.get("basis", ""))[:200])
        lit(o_, _nm("opt", k), f"{_L(ob['label'], lang)} — option principal", D(ob.get("option_principal") or 0), "only if exercised")
        lit(o_, _nm("rate", k), f"{_L(ob['label'], lang)} — conversion rate per $1,000", D(ob["conversion_rate_per_1000"]))
        lit(o_, _nm("cap", k), f"{_L(ob['label'], lang)} — capped-call cap ($; 0 = none/not retrieved)", D(ob.get("capped_call_cap") or 0))
        pe = f"({_nm('prin', k)}+IF(option_exercised=1,{_nm('opt', k)},0))"
        fx(o_, _nm("peff", k), f"{k}: {_t('w_peff', lang)}", f"={pe}", it["principal"])
        fx(o_, _nm("putc", k), f"{k}: {_t('w_put', lang)} ({ob.get('put_date') or _t('w_noput', lang)})", f"={pe}*{_nm('put', k)}", it["put_cash"])
        fx(o_, _nm("convp", k), f"{k}: {_t('w_convp', lang)}", f"={pe}*{_nm('conv', k)}", it["converted_principal"])
        fx(o_, _nm("held", k), f"{k}: {_t('w_held', lang)} ({ob['maturity']})", f"={pe}*(1-{_nm('put', k)}-{_nm('conv', k)})", it["held_to_maturity_cash"])
        fx(o_, _nm("csh", k), f"{k}: {_t('w_csh', lang)}", f"={_nm('convp', k)}*{_nm('settle', k)}*{_nm('rate', k)}/1000{K1}", it["share_settled_shares"])
        fx(o_, _nm("ccash", k), f"{k}: {_t('w_ccash', lang)}", f"={_nm('convp', k)}*(1-{_nm('settle', k)})", it["cash_settled_principal"])
        fx(o_, _nm("off", k), f"{k}: {_t('w_off', lang)}", f"=IF(AND(share_price>0,{_nm('cap', k)}>0,{_nm('csh', k)}>0),{_nm('csh', k)}*MAX(0,MIN(share_price,{_nm('cap', k)})-1000/{_nm('rate', k)})/share_price,0)", it["capped_call_offset_shares"])
        fx(o_, None, f"{k}: {_t('w_check', lang)}", f'=IF({_nm("put", k)}+{_nm("conv", k)}<=1,"OK","ERROR: put + convert > 1")', None, "must read OK")
        o_.cell(row=r - 1, column=3).value = "OK"
    r += 1; _put(o_, r, 1, _t("w_due", lang)); o_.cell(row=r, column=1).font = bold; r += 1
    for p in pkeys:
        parts = [_nm("sch", sc["key"], p) for sc in scheds] + [_nm("addp", p)]
        for ob in conv:
            k = ob["key"]
            if ob.get("put_date") and w.period_of(case, ob["put_date"][:4]) == p:
                parts.append(_nm("putc", k))
            if w.period_of(case, ob["maturity"][:4]) == p:
                parts.append(_nm("held", k))
            parts.append(f'IF({_nm("convper", k)}="{p}",{_nm("ccash", k)},0)')
        fx(o_, _nm("due", p), f"{_t('prin', lang)} {p}", "=" + "+".join(parts), result["cash_principal_by_period"][p])
    r += 1; _put(o_, r, 1, _t("w_tl", lang)); o_.cell(row=r, column=1).font = bold; r += 1
    hdr(o_, r, _t("w_instr", lang), *[f"{p} {_t('w_oc', lang)}" for p in pkeys]); r += 1
    for tl in result["timeline"]:
        _put(o_, r, 1, _L(tl["label"], lang))
        for j, p in enumerate(pkeys, 2):
            e = tl["periods"][p]; ev = ", ".join(f"{f} {v}" for f, v in e.items() if f not in ("opening", "closing"))
            _put(o_, r, j, f"{e['opening']} → {e['closing']}" + (f" ({ev})" if ev else ""))
        r += 1
    o_.protection.sheet = True
    # ---------------- Shares
    s_ = sh["Shares"]; hdr(s_, 1, _t("item", lang), _t("formula", lang), _t("yuclaw", lang), _t("note", lang)); r = 2
    for ob_ in case["shares"]["observations"]:
        _put(s_, r, 1, f"{ob_['date']} — {_L(ob_.get('what') or '', lang)}"); _put(s_, r, 2, ob_["value"] if ob_["value"] is not None else "UNKNOWN"); _put(s_, r, 4, (ob_.get("evidence") or {}).get("url", "")); r += 1
    lit(s_, "base_shares", _L(case["shares"]["baseline"].get("definition") or case["shares"]["baseline"].get("formula", ""), lang)[:250], D(case["shares"]["baseline"]["value"]), case["shares"]["baseline"].get("formula", ""))
    for i, p in enumerate(pkeys):
        upto = pkeys[:i + 1]
        conv_terms = []
        for ob in conv:                                          # same formula text; no nested same-quote f-strings (py3.10)
            cond = ",".join(_nm("convper", ob["key"]) + "=" + chr(34) + q + chr(34) for q in upto)
            conv_terms.append("IF(OR(" + cond + ")," + _nm("csh", ob["key"]) + "-" + _nm("off", ob["key"]) + ",0)")
        fx(s_, _nm("shr", p), f"{_t('shares', lang)} {p}", "=base_shares+" + "+".join([_nm("iss", q) for q in upto] + (conv_terms or ["0"])), result["shares"]["by_period_end"][p])
    last = pkeys[-1]
    fx(s_, None, "Increase over the old count (new ÷ baseline)", f"=({_nm('shr', last)}-base_shares)/base_shares", result["shares"]["increase_over_old_count"], result["shares"]["definitions"]["increase_over_old_count"])
    fx(s_, None, "Ownership given up by existing holders (new ÷ total)", f"=({_nm('shr', last)}-base_shares)/{_nm('shr', last)}", result["shares"]["ownership_given_up_by_existing_holders"], result["shares"]["definitions"]["ownership_given_up_by_existing_holders"])
    s_.protection.sheet = True
    # ---------------- Cash bridge
    c_ = sh["Cash bridge"]; hdr(c_, 1, _t("item", lang), _t("formula", lang), _t("yuclaw", lang), _t("note", lang)); r = 2
    cash = case.get("cash") or {}
    if cash.get("bridge_h1_2026"):
        _put(c_, r, 1, _t("w_bridge", lang)); c_.cell(row=r, column=1).font = bold; r += 1; first = r
        for ln in cash["bridge_h1_2026"]:
            lit(c_, None, _L(ln["line"], lang), D(ln["value"]), ln["evidence"])
        fx(c_, None, _t("w_bcheck", lang), f"=B{first}+B{first + 1}+B{first + 2}+B{first + 3}-B{first + 4}", D(cash["bridge_check"]), "must be 0")
        if cash.get("convention"):
            _put(c_, r, 1, _t("w_conv", lang)); _put(c_, r, 4, _L(cash["convention"], lang)); r += 1      # R03-35: prose goes in the wide note column
        r += 1
    _put(c_, r, 1, f"Window {window[0]}–{window[-1]} — {scenario_name}"); c_.cell(row=r, column=1).font = bold; r += 1
    first_year_row = r
    prev = "opening_cash"; prev_ok = "NOT(ISBLANK(opening_cash))"; rprev = {}
    for y in window:
        W = result["waterfall"][y]; oc, cx, it_ = _nm("oc", y), _nm("capex", y), _nm("int", y)
        fx(c_, None, f"{y} {_t('oc', lang)}", f'=IF(ISBLANK({oc}),"{UNAV}",{oc})', W["operating_cash_before_interest"])
        fx(c_, None, f"{y} − {_t('capex', lang)}", f'=IF(ISBLANK({cx}),"{UNAV}",{cx})', W["capex"])
        fx(c_, None, f"{y} − {_t('int', lang)}", f'=IF(ISBLANK({it_}),"{UNAV}",{it_})', W["cash_interest"])
        fx(c_, None, f"{y} − {_t('prin', lang)}", f"={_nm('due', y)}", W["principal"])
        dterm = ""
        if "distributions" in a:
            fx(c_, None, f"{y} − {_t('dist', lang)}", f"={_nm('dist', y)}", W.get("distributions")); dterm = f"-{_nm('dist', y)}"
        fx(c_, _nm("after", y), f"{y} = {_t('after', lang)}", f'=IF(OR(ISBLANK({oc}),ISBLANK({cx}),ISBLANK({it_})),"{UNAV}",{oc}-{cx}-{it_}-{_nm("due", y)}{dterm})', W["cash_after_obligations"])
        fx(c_, None, f"{y} {_t('ps', lang)}", f'=IF(ISNUMBER({_nm("after", y)}),{_nm("after", y)}/{_nm("shr", y)}{K1},"{UNAV}")', W["per_share"])
        extra = ""
        if accts:
            ar = (acc_res.get("by_year") or {}).get(y, {}); ok = "close" in ar; after = _nm("after", y); app = ar.get("applied", {}) if ok else {}
            sched_sum = "+".join([_nm("sch", sc["key"], y) for sc in scheds] + [_nm("addp", y)])
            proj_used, ds_used = [], []
            for x in accts:
                k = x["key"]
                if k == ops_k:
                    continue
                pv = rprev.get(k, _nm("resopen", k)); avail = f"({pv}+{_nm('tr', k, y)})"
                if kind[k] == "project":
                    room = f"({cx}{''.join('-' + u for u in proj_used)})"
                    fx(c_, _nm("fund", k, y), f"{y} {_L(x['label'], lang)}: {_t('funded_capex', lang)}", f'=IF(ISNUMBER({after}),MAX(0,MIN({_nm("elig", k, y)},{room},{avail},{_nm("rel", k, y)})),"{UNAV}")', app.get(k) if ok else None)
                    extra += f"+{_nm('fund', k, y)}"; proj_used.append(_nm("fund", k, y))
                    fx(c_, _nm("rclose", k, y), f"{y} {_L(x['label'], lang)}: {_t('closing', lang)}", f'=IF(ISNUMBER({_nm("fund", k, y)}),{avail}-{_nm("fund", k, y)},"{UNAV}")', ar["close"][k] if ok else None)
                elif kind[k] == "debt_service":
                    left = f"({it_}+{sched_sum}{''.join('-' + u for u in ds_used)})"
                    capx = f",{_nm('dscap', k, y)}" if _nm("dscap", k, y) in names else ""
                    fx(c_, _nm("fund", k, y), f"{y} {_L(x['label'], lang)}: {_t('funded_ds', lang)}", f'=IF(ISNUMBER({after}),MAX(0,MIN({_nm("dsrel", k, y)},{avail},{left}{capx})),"{UNAV}")', app.get(k) if ok else None)
                    extra += f"+{_nm('fund', k, y)}"; ds_used.append(_nm("fund", k, y))
                    fx(c_, _nm("rclose", k, y), f"{y} {_L(x['label'], lang)}: {_t('closing', lang)}", f'=IF(ISNUMBER({_nm("fund", k, y)}),{avail}-{_nm("fund", k, y)},"{UNAV}")', ar["close"][k] if ok else None)
                else:
                    fx(c_, _nm("rclose", k, y), f"{y} {_L(x['label'], lang)}: {_t('closing', lang)}", f'=IF(ISNUMBER({after}),{pv}+{_nm("tr", k, y)},"{UNAV}")', ar["close"][k] if ok else None)
                rprev[k] = _nm("rclose", k, y)
            extra += f"+{_nm('tr', ops_k, y)}"
        fx(c_, _nm("close", y), f"{y} {_t('close_ops' if accts else 'close', lang)}", f'=IF(AND({prev_ok},ISNUMBER({_nm("after", y)})),{prev}+{_nm("after", y)}{extra},"{UNAV}")', W.get("closing_usable_cash"))
        tgt = W.get("hurdle_operating_cash")
        fx(c_, _nm("hurdle", y), f"{y} {_t('hurdle', lang)}", f'=IF(OR(ISBLANK(target_ps),ISBLANK({cx}),ISBLANK({it_})),"{UNAV}",target_ps*{_nm("shr", y)}{K2}+{cx}+{it_}+{_nm("due", y)}{dterm.replace("-", "+")})', tgt)     # R03-37: distributions are part of the target (the engine always counted them)
        fx(c_, None, f"{y} {_t('gap', lang)}", f'=IF(AND(ISNUMBER({_nm("hurdle", y)}),NOT(ISBLANK({oc}))),{_nm("hurdle", y)}-{oc},"{UNAV}")', W.get("hurdle_gap"))
        prev = _nm("close", y); prev_ok = f"ISNUMBER({prev})"
    ps_rows = {f"{y} {_t('ps', lang)}" for y in window}
    for i in range(first_year_row, r):                                              # R03-35: every figure states its unit
        if not c_.cell(row=i, column=4).value:
            _put(c_, i, 4, PSU if c_.cell(row=i, column=1).value in ps_rows else MU)
    c_.protection.sheet = True
    # ---------------- Sources
    src = sh["Sources"]; hdr(src, 1, *(_t("w_src", lang).split("|")))
    for i, e in enumerate(_evidence(case), 2):
        for j, v in enumerate((e["fact_id"], e["value"] if e.get("value") is not None else "(terms / no number)", e.get("unit", ""), e.get("date") or e.get("accepted", ""), e.get("status", "pending owner review"), e["url"], (e.get("quote") or "")[:300]), 1):
            _put(src, i, j, v)
    src.protection.sheet = True
    # ---------------- Sensitivities (literal)
    se = sh["Sensitivities"]
    if sensitivity:
        _put(se, 1, 1, f"{_t('w_sens', lang)}: {sensitivity['output']}"); se.cell(row=1, column=1).font = bold
        _put(se, 2, 1, f"{_t('w_rows', lang)}: {sensitivity['y']['path']}  /  {_t('w_cols', lang)}: {sensitivity['x']['path']}")
        for j, xv in enumerate(sensitivity["x"]["values"], 2):
            _put(se, 3, j, xv); se.cell(row=3, column=j).font = bold
        for i, (yv, line) in enumerate(zip(sensitivity["y"]["values"], sensitivity["grid"]), 4):
            _put(se, i, 1, yv); se.cell(row=i, column=1).font = bold
            for j, v in enumerate(line, 2):
                _put(se, i, j, v if not re.fullmatch(r"-?\d+(\.\d+)?", str(v)) else D(v))
    else:
        _put(se, 1, 1, _t("w_nosens", lang))
    se.protection.sheet = True
    # ---------------- Proposed changes
    pc = sh["Proposed changes"]; hdr(pc, 1, *(_t("w_pc", lang).split("|")))
    for i, ch in enumerate(proposed_changes, 2):
        for j, v in enumerate((ch.get("item"), ch.get("before"), ch.get("after"), ch.get("status", "REVIEW_REQUIRED — not approved"), ch.get("basis", "")), 1):
            _put(pc, i, j, v)
    if not proposed_changes:
        _put(pc, 2, 1, _t("w_nopc", lang))
    pc.protection.sheet = True
    # ---------------- Overview
    ov = sh["Overview"]; r = 1
    for line in [_L(case.get("status", {}), lang), f"{case['entity']} — as of {case['as_of']} — scenario: {scenario_name}", _t("readme", lang), ""] + list(overview_lines):
        _put(ov, r, 1, line); r += 1
    if before is not None:
        r += 1; hdr(ov, r, *(_t("w_cmp", lang).split("|"))); r += 1
        for row in w.compare(before, result):
            if row["changed"]:
                for j, v in enumerate((row["group"], row["item"], row["before"] or UNAV, row["after"] or UNAV, row["change"] or ""), 1):
                    _put(ov, r, j, v)
                r += 1
    if four is not None:                                              # four hypothetical cases with attribution (literal YUCLAW values)
        from v9.delta.desk import case_names, metric_label
        r += 1; _put(ov, r, 1, "Four hypothetical cases (demonstration operating inputs; not forecasts)" if lang == "en" else "Quatre cas hypothétiques (données d'exploitation de démonstration ; pas des prévisions)"); ov.cell(row=r, column=1).font = bold; r += 1
        for k, nm in case_names(four["config"], lang).items():
            _put(ov, r, 1, nm); r += 1
        hdr(ov, r, *(_t("w_four", lang).split("|"))); r += 1
        for x in four["rows"]:
            for j, v in enumerate((metric_label(x["metric"], lang), *(x[k] if x[k] is not None else UNAV for k in ("A", "B", "C", "D", "effect_put", "effect_capex", "combined", "interaction"))), 1):
                _put(ov, r, j, v)
            r += 1
    ov.protection.sheet = True
    if lang == "fr":
        _fr_labels(wb)
    apply_layout(wb)
    wb.security = WorkbookProtection(lockStructure=True)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


def _exact_text(v):
    """The exact value of a YUCLAW literal written as text ('p/q' or a long decimal), else None (display only for the recomputation check)."""
    from fractions import Fraction
    import re as _re
    if _re.fullmatch(r"-?[0-9]+/[0-9]+", v) or _re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", v):
        return Fraction(v)
    return None


def recalc_check(xlsx: bytes, workdir, *, timeout=180) -> dict:
    """Recalculate with LibreOffice (headless, private profile under workdir) and compare every formula result with the
    literal YUCLAW column. Returns counts and mismatches; status SKIPPED when LibreOffice is not installed."""
    from openpyxl import load_workbook
    if not shutil.which("soffice"):
        return {"status": "SKIPPED", "reason": "LibreOffice not installed"}
    d = pathlib.Path(workdir); d.mkdir(parents=True, exist_ok=True); src = d / "book.xlsx"; src.write_bytes(xlsx)
    p = subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{d}/lo-profile", "--convert-to", "xlsx", "--outdir", str(d / "recalc"), str(src)], capture_output=True, timeout=timeout)
    out = d / "recalc" / "book.xlsx"
    if not out.exists():
        return {"status": "FAILED", "stderr": p.stderr.decode(errors="replace")[-400:]}
    wb = load_workbook(out, data_only=True); wf = load_workbook(src); checked = 0; unav = 0; bad = []
    for name in ("Obligations", "Shares", "Cash bridge"):
        for row in wb[name].iter_rows(min_row=2):
            src_b = wf[name].cell(row=row[0].row, column=2).value
            if len(row) < 3 or not (isinstance(src_b, str) and src_b.startswith("=")):
                continue                                # only formula rows are checked
            f, y = row[1].value, row[2].value
            if isinstance(y, str) and y != UNAV and _exact_text(y) is not None:        # R03-34: an exact YUCLAW value written as text (fraction or >15 digits)
                yq = _exact_text(y)                                                   # the spreadsheet's binary recomputation is compared at the same tolerance
                ok = isinstance(f, (int, float)) and abs(float(f) - float(yq)) <= 1e-6 * max(1.0, abs(float(yq)))
            elif isinstance(y, str):
                ok = (f == y); unav += (y == UNAV)
            else:
                ok = isinstance(f, (int, float)) and abs(float(f) - float(y)) <= 1e-6 * max(1.0, abs(float(y)))
            checked += 1
            if not ok:
                bad.append({"sheet": name, "item": row[0].value, "formula": f, "yuclaw": y})
    return {"status": "PASS" if (checked and not bad) else "MISMATCH", "checked": checked, "unavailable_agree": unav, "mismatches": bad[:20]}
