"""Controlled funding-plan workbook export and return (V10 R03-16 S3: R16-X01..X03). ONE documented template
("yuclaw.funding-plan-workbook/1"), not an importer of arbitrary workbooks and not a formula engine.

Export   a fixed layout: Inputs (one row per listed item: id, label, date, currency, amount), Result (the arithmetic requested-flow
         balance as a formula over named cells: a display, never coverage), _template (template id and export id). The LOCAL export
         record is the trust anchor: project/fork, plan id/version and digests, dependency/source digests, semantic version, template
         and workbook identity and the typed editable-cell allowlist (type, unit/currency, scale, precision, locale, sign). Ids or
         hashes written inside a workbook are only lookup keys; a forged workbook cannot create a trusted export.
Intake   bounded staging inspection of the returned bytes with the standard library only (zipfile + xml.etree): never launches a
         spreadsheet application, subprocess or external fetch, never resolves a relationship. Refused: macros, external links,
         connections, embedded/OLE/ActiveX content, external relationship targets, traversal/absolute/symlink members, duplicate and
         case/Unicode-colliding names, DTDs/entities and over-limit sizes. R03-16B-FIX: DEFAULT DENY. The export stores the complete
         trusted semantic projection of the bytes it wrote (wbproj; schema yuclaw.funding-export/2) and every cell outside the
         editable allowlist, on every sheet, is protected: a changed, added, missing or re-typed cell, a formula change, a changed
         display format, sheet list/visibility, defined name or scope, hidden row/column, merge or other layout element refuses.
         An older export without a projection is projected from its exported file only when those bytes still hash to the trusted
         recorded digest; otherwise WB_REEXPORT_REQUIRED (trust is never rebuilt from a returned file).
Numbers  OOXML numeric text is parsed exactly (decimal/exponent syntax, never binary float); textual input uses the export's
         explicit locale (EN 1,234.50; FR 1 234,50 with space, NBSP or narrow NBSP); cent precision is strict (12.10 and 1.21E1 pass;
         1.234 and 12.100000000000001 are refused; nothing is rounded); negatives only where the field permits them.
Results  every cached formula value is ignored as input and never proves recalculation; the plan is recomputed independently and a
         differing cache is reported as untrusted. Canonical display rounding is ROUND_HALF_EVEN to cents; rationals stay rational.
Save     re-inspects the exact staged bytes and refuses unless their digest, the canonical edit and the current dependency digests are
         the ones the preview bound (different bytes need a new preview; a refusal writes nothing and consumes nothing).
         The first changed return creates one child draft and atomically marks the export CONSUMED with the canonical edit digest; the
         same edit (any harmless ZIP difference) returns the same child and records each input digest; a different edit is refused as
         EXPORT_ALREADY_CONSUMED; a no-edit return writes nothing and does not consume; changed dependencies are a separate STALE refusal.
Scale    R03-31 W01 (option A of WORKBOOK_SCALE_CONTRACT_DECISION_R03_25): template "yuclaw.funding-plan-workbook/2" carries a plan in
         <CCY> thousands or <CCY> millions in the PLAN'S OWN SCALE. An amount cell holds the plan's number (507066 in USD thousands stays
         507066; 30 in USD millions stays 30); nothing is multiplied or divided on export or return. Every Inputs row has a protected
         Unit cell and the sheet a protected bilingual header; the trusted local export record binds currency, scale, money unit,
         locale, precision (thousands 0.00001, millions 0.00000001: exactly cents), the editable-cell type and the plan version
         (`scale_contract`). The template id is taken from the trusted record; the file's copy is a lookup key that must agree.
         Template 1 (whole units, cents) is unchanged byte for byte."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import re
import stat
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal as D, InvalidOperation, ROUND_HALF_EVEN
from fractions import Fraction

from v9.delta import fplan as F, research as R, wbproj as WP, workspace as w
from v9.delta.contracts import DeltaRefusal

TEMPLATE_ID = "yuclaw.funding-plan-workbook/1"
TEMPLATE_ID2 = "yuclaw.funding-plan-workbook/2"            # R03-31 W01: plans in thousands/millions, kept in their own scale
TEMPLATES = (TEMPLATE_ID, TEMPLATE_ID2)
SCALE_PRECISION = {1: "0.01", 1000: "0.00001", 1000000: "0.00000001"}       # exactly one cent at each scale
SCALE_WORDS = {1000: {"en": "thousands", "fr": "milliers"}, 1000000: {"en": "millions", "fr": "millions"}}
CCY_FR = {"USD": "dollars US", "CAD": "dollars canadiens", "EUR": "euros", "GBP": "livres sterling"}
EXPORT_SCHEMA = "yuclaw.funding-export/2"                 # R03-16B-FIX: /2 adds the trusted semantic projection; /1 records stay readable
RETURN_SCHEMA = "yuclaw.funding-return/1"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships", "pr": "http://schemas.openxmlformats.org/package/2006/relationships"}
LIMITS = {"compressed_bytes": 2_000_000, "uncompressed_bytes": 20_000_000, "parts": 200, "xml_part_bytes": 5_000_000, "ratio": 200}
FORBIDDEN_PREFIXES = ("xl/vbaProject", "xl/externalLinks/", "xl/connections", "xl/embeddings/", "xl/activeX/", "xl/ctrlProps/", "customUI/", "xl/customUI", "xl/queryTables/")
FORBIDDEN_CT = ("macroEnabled", "vbaProject", "oleObject", "activeX", "externalLink", "connections")
MAX_ABS = D("1e15")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(x) -> str:
    return w.digest(x)


# ---------------------------------------------------------------- exact numbers
_OOXML_NUM = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$", re.ASCII)       # R03-17a: ASCII digits only


def parse_ooxml_number(text: str) -> D:
    """The exact decimal an OOXML numeric value states (no binary float)."""
    t = (text or "").strip()
    if not _OOXML_NUM.match(t):
        raise DeltaRefusal("WB_NUMBER", f"{text!r} is not an OOXML number")
    d = D(t)
    if not d.is_finite() or abs(d) >= MAX_ABS:
        raise DeltaRefusal("WB_NUMBER", f"{text!r} is out of range")
    return d


FR_AMBIGUOUS = re.compile(r"-?[1-9]\d{0,2},\d{3}")      # R03-52 xw (XW-WB-FRAMBIG-01): French 8 vs English 8000 for a CHANGED amount typed "8,000"


def parse_text_number(text: str, locale: str) -> D:
    """A typed (text) number under the export's explicit locale; mixed or ambiguous forms are refused."""
    t = (text or "").strip()
    try:
        s_ = F.parse_amount(t, "fr" if locale == "fr" else "en")
    except DeltaRefusal as exc:
        raise DeltaRefusal("WB_NUMBER", f"{text!r}: {str(exc).split(': ', 1)[-1]}") from None
    if locale != "fr" and re.search(r"[   ]", t):
        raise DeltaRefusal("WB_NUMBER", f"{text!r}: spaces are not grouping in English")
    d = D(s_)
    if abs(d) >= MAX_ABS:                                                          # R03-31: the same size bound as a numeric cell
        raise DeltaRefusal("WB_NUMBER", f"{text!r} is out of range")
    return d


def places(precision) -> int:
    """Decimal places of a precision quantum ("0.00000001" -> 8; str(Decimal) would print 1E-8)."""
    return max(0, -D(str(precision)).as_tuple().exponent)


def check_precision(d: D, cell: dict) -> D:
    q = D(cell.get("precision") or "0.01")
    if (d / q) != (d / q).to_integral_value():
        raise DeltaRefusal("WB_PRECISION", f"{d} has more precision than this cell allows ({format(q, 'f')}); enter a literal value with at most {places(q)} decimals in a fresh input (nothing is rounded)")
    if d < 0 and not cell.get("negative_ok"):
        raise DeltaRefusal("WB_SIGN", f"{d}: this cell does not accept negative values")
    return d


def display(v, places: int = 2) -> str:
    """Canonical display: ROUND_HALF_EVEN to cents; a rational stays rational in the record (its display is only a display)."""
    if isinstance(v, Fraction):
        v = D(v.numerator) / D(v.denominator)
    return str(D(v).quantize(D(1).scaleb(-places), rounding=ROUND_HALF_EVEN))


# ---------------------------------------------------------------- export
def _row_unit(plan, item) -> tuple:
    """(currency, money unit) of one listed amount as it is written: its own currency and unit (R03-49 wx), the plan's otherwise."""
    ccy = F._currency(plan, item); pmu = plan["money_unit"]
    if item.get("unit"):
        return ccy, item["unit"]
    sc = pmu.split(" ", 1)[1] if " " in pmu else ""
    return ccy, (f"{ccy} {sc}" if sc else ccy)


def foreign_rows(plan) -> bool:
    """R03-49 wx: any listed amount in a currency other than the plan's (the workbook then carries an FX sheet)."""
    pccy = F.money_unit(plan["money_unit"])[0]
    return bool(plan.get("fx")) or any(_row_unit(plan, x)[0] != pccy for x in ((plan.get("opening") or {}).get("pools") or []) + list(plan.get("receipts") or []) + list(plan.get("obligations") or [])
                                        + [a for a in plan.get("actions") or [] if a.get("kind") in ("DRAW", "EQUITY")])


def own_unit_rows(plan) -> bool:
    """R03-52 xw (XW-WB-SCALE-01): any listed amount written in its own unit that is not the plan's money unit (e.g. a USD-thousands pool in a
    USD-millions plan). Such a row keeps its unit on the Inputs sheet and enters Result!B1 converted by an exact power of ten."""
    pmu = plan["money_unit"]
    return any(x.get("unit") and x["unit"] != pmu for x in ((plan.get("opening") or {}).get("pools") or []) + list(plan.get("receipts") or [])
               + list(plan.get("obligations") or []) + [a for a in plan.get("actions") or [] if a.get("kind") in ("DRAW", "EQUITY")])


def _cells_for(plan: dict) -> list:
    rows = []
    for p in (plan.get("opening") or {}).get("pools") or []:
        rows.append({"item": p["key"], "kind": "POOL", "field": "amount", "label": p.get("label") or p["key"], "date": (plan.get("opening") or {}).get("as_of"), "amount": p["amount"], "sign": 1})
    for r_ in plan.get("receipts") or []:
        rows.append({"item": r_["id"], "kind": "RECEIPT", "field": "amount", "label": r_.get("label") or r_["id"], "date": r_.get("date"), "amount": r_["amount"], "sign": 1})
    for a in plan.get("actions") or []:
        if a["kind"] in ("DRAW", "EQUITY"):
            rows.append({"item": a["id"], "kind": a["kind"], "field": "gross", "label": a.get("label") or a["id"], "date": a.get("date"), "amount": a["gross"], "sign": 1})
    for o in plan.get("obligations") or []:
        rows.append({"item": o["id"], "kind": "OBLIGATION", "field": "amount", "label": o.get("label") or o["id"], "date": o.get("date"), "amount": o["amount"], "sign": -1})
    if foreign_rows(plan) or own_unit_rows(plan):                             # R03-49 wx: each row keeps its own currency and unit (was: the plan's); R03-52 xw: also a same-currency row in another scale
        items = {x.get("key") or x.get("id"): x for x in ((plan.get("opening") or {}).get("pools") or []) + list(plan.get("receipts") or []) + list(plan.get("actions") or []) + list(plan.get("obligations") or [])}
        for r_ in rows:
            r_["currency"], r_["unit"] = _row_unit(plan, items[r_["item"]])
    return rows


NB = " "
FX_T = {"en": {"h1": "Exchange rates and converted amounts. Rates are ASSUMPTION (stated on the plan); converted values are DERIVED. A returned workbook that changes a rate or a currency is refused: change a rate on the plan (preview, then confirm). "
                     "The converted value of an editable amount follows that amount through one exact formula (column N says which); YUCLAW recalculates every value exactly when the workbook is returned and never uses the spreadsheet's figures.",
               "rates": "Stated rates (ASSUMPTION)", "rcols": ("Rate", "Currency", "Per 1", "Reads", "Date", "Source", "Label"),
               "conv": "Converted amounts (DERIVED)", "ccols": ("Item", "Amount", "Currency", "Rate used", "Operation", "Rate date", "Age (days)", "Source", "Exact value", "Settled value", "Settlement rule", "In the plan's unit", "Label", "In this spreadsheet"),
               "blocked": "Not converted (kept out of the calculation; never counted as zero or as paid)", "bcols": ("Item", "Amount", "Currency", "Why", "Label"),
               "op": {"MULTIPLY": "multiplied", "DIVIDE": "divided"}, "reads": "{r} {u} per 1 {p}", "ASSUMPTION": "ASSUMPTION", "DERIVED": "DERIVED", "NOT_CONVERTED": "NOT CONVERTED",
               "result_note": "Rows in another currency enter this balance only through their DERIVED converted value on the FX sheet; a row that is not converted is left out (never counted as zero).",
               "live": "LIVE: follows {cell} ({how}); the stated rate and both unit scales are folded into this one exact number",
               "how": {"/": "the amount divided by {k}", "*": "the amount multiplied by {k}"},
               "fixed": "FIXED: this amount is not editable in this workbook",
               "suppressed": "NOT CALCULATED HERE: recalculated exactly by YUCLAW when the workbook is returned",
               "why": {"NO_EXACT_LITERAL": "the stated rate and unit scales cannot be written as one exact spreadsheet number", "SETTLEMENT_ROUNDS": "the settlement rule rounds, which a spreadsheet does not reproduce exactly",
                       "CHECK_MISMATCH": "the spreadsheet form did not reproduce YUCLAW's exact value", "MORE_THAN_ONE": "this item is converted more than once"},
               "result_suppressed": "NOT CALCULATED IN THIS SPREADSHEET: a converted editable amount cannot be recalculated exactly here ({why}). Return the workbook: YUCLAW recalculates the balance exactly and shows it before anything is saved."},
        "fr": {"h1": f"Taux de change et montants convertis. Les taux sont des HYPOTHÈSES (indiquées dans le plan){NB}; les valeurs converties sont DÉRIVÉES. Un classeur retourné qui change un taux ou une devise est refusé{NB}: changez un taux dans le plan (aperçu, puis confirmation). "
                     f"La valeur convertie d’un montant modifiable suit ce montant par une seule formule exacte (la colonne N l’indique){NB}; YUCLAW recalcule chaque valeur exactement au retour du classeur et n’utilise jamais les chiffres du tableur.",
               "rates": "Taux indiqués (HYPOTHÈSE)", "rcols": ("Taux", "Devise", "Pour 1", "Lecture", "Date", "Source", "Nature"),
               "conv": "Montants convertis (DÉRIVÉS)", "ccols": ("Élément", "Montant", "Devise", "Taux utilisé", "Opération", "Date du taux", "Âge (jours)", "Source", "Valeur exacte", "Valeur réglée", "Règle de règlement", "Dans l’unité du plan", "Nature", "Dans ce tableur"),
               "blocked": f"Non convertis (hors du calcul{NB}; jamais comptés comme zéro ni comme payés)", "bcols": ("Élément", "Montant", "Devise", "Raison", "Nature"),
               "op": {"MULTIPLY": "multiplié", "DIVIDE": "divisé"}, "reads": "{r} {u} pour 1 {p}", "ASSUMPTION": "HYPOTHÈSE", "DERIVED": "DÉRIVÉ", "NOT_CONVERTED": "NON CONVERTI",
               "result_note": f"Les lignes dans une autre devise n’entrent dans ce solde que par leur valeur convertie DÉRIVÉE de la feuille FX{NB}; une ligne non convertie en est exclue (jamais comptée comme zéro).",
               "live": f"EN DIRECT{NB}: suit {{cell}} ({{how}}){NB}; le taux indiqué et les deux échelles d’unité sont réunis en ce seul nombre exact",
               "how": {"/": "le montant divisé par {k}", "*": "le montant multiplié par {k}"},
               "fixed": f"FIXE{NB}: ce montant n’est pas modifiable dans ce classeur",
               "suppressed": f"NON CALCULÉ ICI{NB}: YUCLAW le recalcule exactement au retour du classeur",
               "why": {"NO_EXACT_LITERAL": "le taux indiqué et les échelles d’unité ne s’écrivent pas comme un seul nombre exact du tableur", "SETTLEMENT_ROUNDS": "la règle de règlement arrondit, ce qu’un tableur ne reproduit pas exactement",
                       "CHECK_MISMATCH": "la forme tableur ne reproduisait pas la valeur exacte de YUCLAW", "MORE_THAN_ONE": "cet élément est converti plus d’une fois"},
               "result_suppressed": f"NON CALCULÉ DANS CE TABLEUR{NB}: un montant modifiable converti ne peut pas être recalculé exactement ici ({{why}}). Retournez le classeur{NB}: YUCLAW recalcule le solde exactement et l’affiche avant tout enregistrement."}}
LIVE_SCHEMA = "yuclaw.funding-export-fx/2"                  # R03-51 xw: /2 adds the live/suppressed converted rows; /1 records read exactly as before


def exact_literal(x: Fraction):
    """R03-51 xw: the decimal text of x when a spreadsheet parses it to exactly x (at most 15 significant digits, and x an exact binary
    double); None otherwise. Proved with Fraction/Decimal, never by printing a float."""
    x = Fraction(x)
    if x <= 0 or Fraction(float(x)) != x:
        return None
    d = x.denominator; n = 0
    while d % 2 == 0:
        d //= 2; n += 1
    if d != 1:
        return None
    s_ = format(D(x.numerator) / D(x.denominator), "f") if n else str(x.numerator)
    s_ = s_.rstrip("0").rstrip(".") if "." in s_ else s_
    if len(s_.replace(".", "").strip("0")) > 15 or Fraction(D(s_)) != x:
        return None
    return s_


def live_form(factor: Fraction):
    """(operator, literal) so that `amount <operator> literal` is ONE correctly rounded spreadsheet operation equal to amount x factor:
    division by an integer first (=AMT/1600), then multiplication, then division by any exact literal; None when neither exists."""
    inv = 1 / Fraction(factor); a, b = exact_literal(inv), exact_literal(factor)
    if a is not None and inv.denominator == 1:
        return "/", a
    if b is not None:
        return "*", b
    if a is not None:
        return "/", a
    return None


def _live_plan(plan: dict, res: dict, inputs: dict) -> dict:
    """{item: decision} for every converted row whose input amount is editable: LIVE (factor, operator, literal, per-column forms) or
    SUPPRESSED (why). Every factor is derived here from the stated rate, direction and unit scales, and checked against the engine's own
    exact conversion of the exported amount before it is used."""
    pscale = F.money_unit(plan["money_unit"])[1]; convs = res.get("fx_conversions") or []; out = {}
    for c in convs:
        m = inputs.get(c["item"])
        if not m or not m["editable"]:
            continue
        if sum(1 for x in convs if x["item"] == c["item"]) != 1:
            out[c["item"]] = {"state": "SUPPRESSED", "why": "MORE_THAN_ONE"}; continue
        if (c.get("policy") or "EXACT") != "EXACT":
            out[c["item"]] = {"state": "SUPPRESSED", "why": "SETTLEMENT_ROUNDS"}; continue
        iscale = F.money_unit(m["unit"])[1] if m.get("unit") else pscale; rate = Fraction(D(c["rate"]))
        if rate <= 0 or c["operation"] not in ("DIVIDE", "MULTIPLY"):
            out[c["item"]] = {"state": "SUPPRESSED", "why": "CHECK_MISMATCH"}; continue
        full = Fraction(iscale) / rate if c["operation"] == "DIVIDE" else Fraction(iscale) * rate        # input -> whole units of the plan currency
        factor = full / pscale                                                                          # input -> the plan's unit
        x0 = Fraction(D(str(m["amount"])))
        if x0 * iscale != Fraction(D(c["amount"])) or x0 * full != Fraction(D(c["exact"])) or x0 * factor != Fraction(D(c["plan_amount"])):
            out[c["item"]] = {"state": "SUPPRESSED", "why": "CHECK_MISMATCH"}; continue
        lf = live_form(factor)
        if lf is None:
            out[c["item"]] = {"state": "SUPPRESSED", "why": "NO_EXACT_LITERAL"}; continue
        out[c["item"]] = {"state": "LIVE", "name": m["name"], "input": m["cell"], "factor": f"{factor.numerator}/{factor.denominator}", "op": lf[0], "literal": lf[1],
                          "whole": live_form(Fraction(iscale)), "full": live_form(full)}
    return out


def _fx_sheet(wb, plan: dict, res: dict, lang: str, inputs: dict | None = None) -> tuple:
    """R03-49 wx: the protected FX sheet (rates ASSUMPTION, conversions DERIVED with rate, direction, date, source, exact and settled values,
    items not converted). Returns (defined names, {item: name of its value in the plan's unit}, protected FX cells, live decisions).
    R03-51 xw (WB-FX-STALE-RESULT): a converted row whose input amount is EDITABLE is no longer a fixed number that an edit leaves stale:
    its amount, exact, settled and plan-unit values are live formulas over its own named input with one exact literal (LIVE), or, when no
    exact spreadsheet form exists, a bilingual notice and no number (SUPPRESSED). Column N says which; fixed rows say FIXED."""
    from openpyxl.styles import Font
    from v9.delta import export as EX, fxsurface as FXS
    L = FX_T["fr" if lang == "fr" else "en"]; W = FXS.T["fr" if lang == "fr" else "en"]["why"]
    live = _live_plan(plan, res, inputs or {})
    ws = wb.create_sheet("FX"); EX.put_text(ws, 1, 1, FX_T["en"]["h1"]); EX.put_text(ws, 2, 1, FX_T["fr"]["h1"]); n = 4; names = {}; derived = {}
    EX.put_text(ws, n, 1, L["rates"]); ws.cell(n, 1).font = Font(bold=True); n += 1
    for j, h in enumerate(L["rcols"], 1):
        EX.put_text(ws, n, j, h)
    for r in (plan.get("fx") or {}).get("rates") or []:
        n += 1
        for j, v in enumerate((r["rate"], r["unit_ccy"], r["per_ccy"], L["reads"].format(r=r["rate"], u=r["unit_ccy"], p=r["per_ccy"]), r["date"], r["source"], L["ASSUMPTION"]), 1):
            EX.put_text(ws, n, j, v)
    n += 2; EX.put_text(ws, n, 1, L["conv"]); ws.cell(n, 1).font = Font(bold=True); n += 1
    for j, h in enumerate(L["ccols"], 1):
        EX.put_text(ws, n, j, h)
    for c in res.get("fx_conversions") or []:
        n += 1
        for j, v in enumerate((c["item"], c["amount"], c["from"], c["rate"] + " " + c["quoted"], L["op"][c["operation"]], c["rate_date"], str(c["age_days"]), c["source"], c["exact"], c["settled"], FXS.rule_words(c["policy"], lang)), 1):
            EX.put_text(ws, n, j, v)
        num = _exact_number(c["plan_amount"]); dec = live.get(c["item"])
        if dec and dec["state"] == "LIVE":
            nm_in = dec["name"]
            EX.put_formula(ws, n, 12, f"={nm_in}{dec['op']}{dec['literal']}")
            for col, form in ((2, dec["whole"]), (9, dec["full"]), (10, dec["full"])):
                if form is None:
                    EX.put_text(ws, n, col, L["suppressed"])
                else:
                    EX.put_formula(ws, n, col, f"={nm_in}{form[0]}{form[1]}")
            dec["cell"] = f"FX!L{n}"; dec["formula"] = f"{nm_in}{dec['op']}{dec['literal']}"
            EX.put_text(ws, n, 14, L["live"].format(cell=dec["input"], how=L["how"][dec["op"]].format(k=dec["literal"])))
        elif dec:
            for col in (2, 9, 10, 12):
                EX.put_text(ws, n, col, L["suppressed"])
            dec["cell"] = f"FX!L{n}"; EX.put_text(ws, n, 14, L["suppressed"] + f" ({L['why'][dec['why']]})")
        else:
            if num is None:
                EX.put_text(ws, n, 12, c["plan_amount"])
            else:
                ws.cell(n, 12, num)
            if inputs is not None:
                EX.put_text(ws, n, 14, L["fixed"])
        EX.put_text(ws, n, 13, L["DERIVED"])
        nm = re.sub(r"[^A-Za-z0-9_]", "_", f"FXV_{c['item']}").upper(); names[nm] = f"FX!$L${n}"; derived[c["item"]] = nm
    blocked = res.get("fx_blocked") or []
    if blocked:
        n += 2; EX.put_text(ws, n, 1, L["blocked"]); ws.cell(n, 1).font = Font(bold=True); n += 1
        for j, h in enumerate(L["bcols"], 1):
            EX.put_text(ws, n, j, h)
        for b in blocked:
            n += 1
            for j, v in enumerate((b["item"], b.get("amount"), b.get("currency"), W.get(b.get("code") or "FX_NOT_CONVERTED", b.get("code") or ""), L["NOT_CONVERTED"]), 1):
                EX.put_text(ws, n, j, v)
    for col, wd in zip("ABCDEFGHIJKLMN", (22, 14, 10, 22, 12, 12, 10, 24, 14, 14, 22, 16, 14, 60)):
        ws.column_dimensions[col].width = wd
    ws.protection.sheet = True
    cells = [f"FX!{c.coordinate}" for row in ws.iter_rows() for c in row if c.value is not None]
    return names, derived, cells, live


def _result_cell(rs, formula: str, live: dict, lang: str):
    """Result!B1: the balance formula, or (R03-51 xw) a bilingual-typography notice and no number when a converted editable row is
    SUPPRESSED (the balance would otherwise read a notice or a stale value). Returns the formulas map of the export record."""
    from v9.delta import export as EX
    sup = [d for d in (live or {}).values() if d["state"] == "SUPPRESSED"]
    if sup:
        L = FX_T["fr" if lang == "fr" else "en"]
        EX.put_text(rs, 1, 2, L["result_suppressed"].format(why=L["why"][sup[0]["why"]])); return {}
    EX.put_formula(rs, 1, 2, formula); return {"Result!B1": formula[1:]}


RESULT_RULE_SCHEMA = "yuclaw.funding-result-rule/1"         # R03-52 xw: Result!B1 rounded to the plan's exact step, scaled rows, magnitude and number-format guard
_U = Fraction(1, 2 ** 53)                                    # unit roundoff of an IEEE-754 double
RESULT_T = {"en": {"rule": "Result!B1 adds every row in the plan's unit ({mu}; a row in another scale is converted by an exact power of ten) and rounds the sum to the plan's exact step ({step}), "
                           "so an exact zero shows 0 and the sign is the exact sign. It shows a number only while every amount is at most {bound} {mu} and this spreadsheet reads B10 as 1.5; "
                           "otherwise it shows the notice in B11 or B12. YUCLAW recalculates every value exactly when the workbook is returned.",
                   "probe": "Number-format check: this spreadsheet must read the text in B10 as one and a half",
                   "when_exact": "Result!B1 shows this when an amount is beyond exact spreadsheet arithmetic:",
                   "when_region": "Result!B1 shows this when this spreadsheet reads numbers in another format:",
                   "not_exact": "NOT CALCULATED HERE: an amount is too large for this spreadsheet to add exactly. Return the workbook: YUCLAW recalculates the balance exactly and shows it before anything is saved.",
                   "region": "NOT CALCULATED HERE: this spreadsheet reads decimal numbers differently from this English workbook (decimal point). Use a period-decimal number format, or return the workbook: YUCLAW recalculates the balance exactly.",
                   "rule_none": "Result!B1 is not calculated in this spreadsheet: these amounts have no exact spreadsheet step. YUCLAW recalculates every value exactly when the workbook is returned."},
            "fr": {"rule": f"Result!B1 additionne chaque ligne dans l’unité du plan ({{mu}}{NB}; une ligne dans une autre échelle est convertie par une puissance de dix exacte) et arrondit la somme au pas exact du plan ({{step}}), "
                           f"de sorte qu’un zéro exact affiche 0 et que le signe est le signe exact. Il n’affiche un nombre que si chaque montant vaut au plus {{bound}} {{mu}} et si ce tableur lit B10 comme 1,5{NB}; "
                           f"sinon, il affiche l’avis de B11 ou de B12. YUCLAW recalcule chaque valeur exactement au retour du classeur.",
                   "probe": f"Contrôle du format des nombres{NB}: ce tableur doit lire le texte de B10 comme un et demi",
                   "when_exact": f"Result!B1 affiche ceci quand un montant dépasse le calcul exact du tableur{NB}:",
                   "when_region": f"Result!B1 affiche ceci quand ce tableur lit les nombres dans un autre format{NB}:",
                   "not_exact": f"NON CALCULÉ ICI{NB}: un montant est trop grand pour que ce tableur l’additionne exactement. Retournez le classeur{NB}: YUCLAW recalcule le solde exactement et l’affiche avant tout enregistrement.",
                   "region": f"NON CALCULÉ ICI{NB}: ce tableur lit les nombres décimaux autrement que ce classeur français (virgule décimale). Utilisez un format de nombre à virgule décimale, ou retournez le classeur{NB}: YUCLAW recalcule le solde exactement.",
                   "rule_none": f"Result!B1 n’est pas calculé dans ce tableur{NB}: ces montants n’ont pas de pas exact dans un tableur. YUCLAW recalcule chaque valeur exactement au retour du classeur."}}
PROBE_TEXT = {"en": "1.500", "fr": "1,500"}                  # reads 1.5 only in the export language's number format (1500 or an error otherwise)


def _fgcd(a: Fraction, b: Fraction) -> Fraction:
    a, b = abs(Fraction(a)), abs(Fraction(b))
    import math
    return Fraction(math.gcd(a.numerator * b.denominator, b.numerator * a.denominator), a.denominator * b.denominator)


def _nice_floor(x: Fraction) -> Fraction:
    """The largest 1, 2 or 5 times a power of ten that is <= x (x > 0)."""
    e = len(str(int(x))) - 1 if x >= 1 else -len(str(int(1 / x)))
    best = Fraction(0)
    for k in range(e - 1, e + 2):
        for m_ in (1, 2, 5):
            v = Fraction(m_) * (Fraction(10) ** k)
            if v <= x and v > best:
                best = v
    return best


def _dtext(x: Fraction, lang: str) -> str:
    """Exact decimal text of a terminating fraction (export language), else 'n/d'."""
    d_ = x.denominator; n = 0
    while d_ % 10 == 0 or d_ % 2 == 0 or d_ % 5 == 0:
        if d_ % 10 == 0:
            d_ //= 10
        elif d_ % 2 == 0:
            d_ //= 2
        else:
            d_ //= 5
        n += 1
    if d_ != 1:
        return f"{x.numerator}/{x.denominator}"
    s_ = format(D(x.numerator) / D(x.denominator), "f")
    s_ = s_.rstrip("0").rstrip(".") if "." in s_ else s_
    return s_.replace(".", ",") if lang == "fr" else s_


def _result_rule(plan: dict, cellmap: list, fxd: dict, fxlive: dict, fx_res: dict | None) -> dict:
    """R03-52 xw (XW-WB-SCALE-01, XW-WB-SIGN-01, XW-WB-REGION-01): the terms of Result!B1 in the plan's unit and the proof parameters of the
    rounded, guarded formula. Every row enters in the plan's unit: same currency in another scale through one exact power-of-ten literal,
    another currency through its DERIVED FX value. step = the gcd of every editable row's accepted increment and every fixed value (in the
    plan's unit): every possible exact balance is a multiple of 1/K (K = denominator of step). With n terms each at most M in absolute value,
    the double evaluation (text parsing, one division or multiplication per term, n-1 additions, one multiplication by K) is within
    K*n*M*u*(n+4) < 1/2 of the integer sum*K when M <= 2^51 / (K*n*(n+4)), so ROUND(sum*K,0)/K is the double nearest the exact balance:
    an exact zero is 0 and the sign is the exact sign. M is also capped so that every editable text has at most 15 significant digits."""
    pccy, ps = F.money_unit(plan["money_unit"]); conv = {c["item"]: c for c in ((fx_res or {}).get("fx_conversions") or [])}
    terms, g, bounds = [], None, []
    for m in cellmap:
        ccy = m.get("currency") or pccy; rs_ = F.money_unit(m["unit"])[1] if m.get("unit") else ps
        prec = SCALE_PRECISION.get(rs_); dp = places(prec) if prec else None
        if ccy != pccy:
            nm = fxd.get(m["item"])
            if not nm:
                continue                                                         # not converted: left out (never zero), as before
            dec_ = fxlive.get(m["item"])
            if dec_ and dec_["state"] == "LIVE":
                fac = Fraction(dec_["factor"]); step = Fraction(D(prec)) * fac; kind = "FX_LIVE"; bounds.append(Fraction(10) ** (15 - dp) * fac)
            else:
                step = Fraction(D(conv[m["item"]]["plan_amount"])); kind = "FX_FIXED"
            expr = nm
        else:
            fac = Fraction(rs_, ps)
            if fac == 1:
                expr = m["name"]
            else:
                lf = live_form(fac)
                if lf is None:
                    return {"state": "NO_GUARD", "why": "NO_EXACT_LITERAL"}
                expr = f"{m['name']}{lf[0]}{lf[1]}"
            if m["editable"]:
                step = Fraction(D(prec)) * fac; kind = "INPUT" if fac == 1 else "INPUT_SCALED"; bounds.append(Fraction(10) ** (15 - dp) * fac)
            else:
                step = Fraction(D(str(m["amount"]))) * fac; kind = "FIXED" if fac == 1 else "FIXED_SCALED"
        terms.append({"item": m["item"], "expr": expr, "sign": m["sign"], "kind": kind, "editable": bool(m["editable"])})
        if step:
            g = step if g is None else _fgcd(g, step)
    if not terms:
        return {"state": "EMPTY", "terms": []}
    g = g or Fraction(1); K = g.denominator; n = len(terms)
    m_err = Fraction(2 ** 51, K * n * (n + 4))
    cap = min([m_err] + bounds); bound = _nice_floor(cap) if cap > 0 else Fraction(0)
    if len(str(K)) > 15 or bound <= 0 or len(_dtext(bound, "en").replace(".", "").lstrip("0")) > 15:
        return {"state": "NO_GUARD", "why": "NO_EXACT_STEP", "terms": terms}
    plus = "+".join(t["expr"] for t in terms if t["sign"] > 0); minus = "".join(f"-{t['expr']}" for t in terms if t["sign"] < 0)
    s_ = (plus or "0") + minus; mag = ",".join(f"ABS(0+{t['expr']})" for t in terms); bt = _dtext(bound, "en")
    formula = f"=IF(0+REGION_PROBE=1.5,IF(MAX({mag})>{bt},RESULT_NOT_EXACT,ROUND(({s_})*{K},0)/{K}),RESULT_REGION)"     # no '<' (raw XML stays well formed)
    return {"state": "GUARDED", "schema": RESULT_RULE_SCHEMA, "formula": formula, "sum": s_, "step": f"{g.numerator}/{g.denominator}", "multiplier": K, "bound": bt,
            "bound_proved": f"{m_err.numerator}/{m_err.denominator}", "terms": terms, "unit": plan["money_unit"]}


def _result_block(rs, rule: dict, lang: str, names: dict) -> dict:
    """Writes Result!B1 from _result_rule and its protected rule, check and notice cells (rows 8-12); returns the formulas map."""
    from openpyxl.styles import Protection
    from v9.delta import export as EX
    fr = lang == "fr"; T = RESULT_T["fr" if fr else "en"]
    if rule.get("state") == "EMPTY":
        EX.put_formula(rs, 1, 2, "=0"); return {"Result!B1": "0"}
    for r0, lg in ((8, "en"), (9, "fr")):
        if rule.get("state") == "GUARDED":
            t_ = RESULT_T[lg]["rule"].format(mu=rule["unit"], step=_dtext(Fraction(rule["step"]), lg), bound=_dtext(Fraction(rule["bound"]), lg))
        else:
            t_ = RESULT_T[lg]["rule_none"]
        EX.put_text(rs, r0, 1, t_)
    EX.put_text(rs, 10, 1, T["probe"]); c = EX.put_text(rs, 10, 2, PROBE_TEXT["fr" if fr else "en"]); c.number_format = "@"; c.protection = Protection(locked=True)
    EX.put_text(rs, 11, 1, T["when_exact"]); EX.put_text(rs, 11, 2, T["not_exact"])
    EX.put_text(rs, 12, 1, T["when_region"]); EX.put_text(rs, 12, 2, T["region"])
    names.update({"REGION_PROBE": "Result!$B$10", "RESULT_NOT_EXACT": "Result!$B$11", "RESULT_REGION": "Result!$B$12"})
    if rule.get("state") != "GUARDED":
        EX.put_text(rs, 1, 2, T["not_exact"]); return {}
    EX.put_formula(rs, 1, 2, rule["formula"]); return {"Result!B1": rule["formula"][1:]}


def supported(plan: dict) -> list:
    """Why this plan cannot use template 1 ([] when it can)."""
    why = []
    if not F.is_v2(plan):
        why.append("semantics/1 plan: migrate it to semantics/2 first")
    if F.money_unit(plan["money_unit"])[1] != 1:
        why.append("money unit must be whole currency units (e.g. USD), not thousands or millions")
    if any(a["kind"] not in ("DRAW", "EQUITY") for a in plan.get("actions") or []) or plan.get("instruments") or any((a.get("fee") or {}).get("percent") for a in plan.get("actions") or []):
        why.append("template 1 covers opening pools, receipts, draws/equity receipts with amount fees and listed obligations only")
    return why


def supported2(plan: dict) -> list:
    """Why this plan cannot use template 2 ([] when it can): the same coverage as template 1, in thousands or millions."""
    why = [x for x in supported(plan) if not x.startswith("money unit must be whole")]
    if F.money_unit(plan["money_unit"])[1] not in SCALE_WORDS:
        why.append("template 2 carries plans in thousands or millions only; a whole-unit plan uses template 1")
    return why


def template_for(plan: dict) -> tuple:
    """(template id, reasons it cannot be exported) chosen from the plan's own money unit; nothing is converted."""
    if F.money_unit(plan["money_unit"])[1] == 1:
        return TEMPLATE_ID, supported(plan)
    return TEMPLATE_ID2, supported2(plan)


def unit_header(money_unit: str) -> dict:
    ccy, scale = F.money_unit(money_unit)
    return {"en": f"Amounts in {ccy} {SCALE_WORDS[scale]['en']} (the plan's own unit: {money_unit}; nothing is converted)",
            "fr": f"Montants en {SCALE_WORDS[scale]['fr']} de {CCY_FR.get(ccy, ccy)} (unité du plan\u00a0: {money_unit}\u00a0; rien n’est converti)"}


def text_amount(d, lang: str) -> str:
    """The exact plan-scale value as typed text in the export's language (no grouping, no padding, no rounding)."""
    s_ = format(D(str(d)), "f")
    if "." in s_:
        s_ = s_.rstrip("0").rstrip(".")
    return s_.replace(".", ",") if lang == "fr" else s_


def _exact_number(d):
    """A spreadsheet number only when the binary value prints back to the exact decimal; else None (written as text)."""
    d = D(str(d))
    if d == d.to_integral_value() and abs(d) < D(2) ** 53:
        return int(d)
    f_ = float(d)
    return f_ if D(repr(f_)) == d else None


def build_workbook2(plan: dict, rows: list, editable: set, export_id: str, lang: str, preparation: str | None = None, fx_res: dict | None = None) -> tuple:
    """Template 2 (R03-31 W01): the plan's own scale, a protected Unit column and bilingual header, exact editable text."""
    from openpyxl import Workbook
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.styles import Alignment, Font, Protection
    from v9.delta import export as EX
    fr = lang == "fr"; mu = plan["money_unit"]; ccy, scale = F.money_unit(mu); prec = SCALE_PRECISION[scale]; n_dp = places(prec); hd = unit_header(mu)
    wb = Workbook(); ws = wb.active; ws.title = "Inputs"
    EX.put_text(ws, 1, 1, hd["en"]); EX.put_text(ws, 2, 1, hd["fr"])
    for r0 in (1, 2):
        ws.cell(r0, 1).font = Font(bold=True)
    hdr = ("Id", "Libellé" if fr else "Label", "Date", "Devise" if fr else "Currency", "Unité" if fr else "Unit", "Montant" if fr else "Amount",
           "Décimales permises" if fr else "Decimals accepted", "Modifiable" if fr else "Editable")
    for j, h in enumerate(hdr, start=1):
        EX.put_text(ws, 3, j, h); ws.cell(3, j).font = Font(bold=True); ws.cell(3, j).alignment = Alignment(wrap_text=True, vertical="top")
    names = {}; cellmap = []; dp_txt = (f"{n_dp} au plus" if fr else f"at most {n_dp}")
    show = "#,##0.00" + "#" * (n_dp - 2)                                       # every accepted decimal is visible; nothing shown is rounded away
    for n, r_ in enumerate(rows, start=4):
        name = re.sub(r"[^A-Za-z0-9_]", "_", f"AMT_{r_['kind'][:3]}_{r_['item']}").upper()
        EX.put_text(ws, n, 1, r_["item"]); EX.put_text(ws, n, 2, r_["label"]); EX.put_text(ws, n, 3, r_["date"] or ""); EX.put_text(ws, n, 4, r_.get("currency") or ccy); EX.put_text(ws, n, 5, r_.get("unit") or mu)
        ed = r_["item"] in editable
        if ed:                                                                       # exact text in the export's language, text format: nothing to coerce
            EX.put_text(ws, n, 6, text_amount(r_["amount"], lang)); c = ws.cell(n, 6); c.number_format = "@"
        else:
            num = _exact_number(r_["amount"])
            if num is None:
                EX.put_text(ws, n, 6, text_amount(r_["amount"], lang)); c = ws.cell(n, 6)
            else:
                c = ws.cell(n, 6, num); c.number_format = show
        c.alignment = Alignment(horizontal="right", indent=1)
        r_dp = places(SCALE_PRECISION[F.money_unit(r_["unit"])[1]]) if r_.get("unit") and F.money_unit(r_["unit"])[1] in SCALE_PRECISION else n_dp   # R03-51 xw: the row's own accepted decimals
        EX.put_text(ws, n, 7, dp_txt if r_dp == n_dp else (f"{r_dp} au plus" if fr else f"at most {r_dp}")); EX.put_text(ws, n, 8, ("oui" if fr else "yes") if ed else ("non" if fr else "no"))
        for j in (7, 8):
            ws.cell(n, j).alignment = Alignment(horizontal="left", indent=1)
        c.protection = Protection(locked=not ed)
        names[name] = f"Inputs!$F${n}"; cellmap.append(dict(r_, cell=f"Inputs!F{n}", name=name, editable=ed))
    for col, wd in zip("ABCDEFGH", (40, 34, 12, 10, 18, 24, 18, 12)):
        ws.column_dimensions[col].width = wd
    ws.protection.sheet = True
    rs = wb.create_sheet("Result")
    EX.put_text(rs, 1, 1, ("Solde arithmétique des flux demandés (ni couverture, ni trésorerie)" if fr else "Arithmetic requested-flow balance (not coverage, not bank cash)") + f" — {mu}")
    fxn, fxd, fxcells, fxlive = _fx_sheet(wb, plan, fx_res, lang, {m["item"]: m for m in cellmap}) if fx_res is not None else ({}, {}, [], {})     # R03-49 wx / R03-51 xw
    names.update(fxn)
    if any(d_["state"] == "SUPPRESSED" for d_ in fxlive.values()):              # R03-51 xw: a suppressed converted editable row: notice, no number
        formulas = _result_cell(rs, "", fxlive, lang); rule = None
    else:                                                                       # R03-52 xw: scaled terms, exact step, magnitude and number-format guard
        rule = _result_rule(plan, cellmap, fxd, fxlive, fx_res); formulas = _result_block(rs, rule, lang, names)
    EX.put_text(rs, 2, 1, "Résultat brut de l’application\u00a0; YUCLAW recalcule le plan dans son unité et ne convertit rien" if fr else "Raw application result; YUCLAW recomputes the plan in its own unit and converts nothing")
    EX.put_text(rs, 3, 1, hd["en"]); EX.put_text(rs, 3, 2, hd["fr"])
    if preparation:
        EX.put_text(rs, 4, 1, preparation); EX.put_text(ws, len(rows) + 5, 1, preparation)
    rs.column_dimensions["A"].width = 70; rs.column_dimensions["B"].width = 70
    if fx_res is not None:
        EX.put_text(rs, 5, 1, FX_T["en"]["result_note"]); EX.put_text(rs, 6, 1, FX_T["fr"]["result_note"])
    rs.protection.sheet = True; names["ARITH_END"] = "Result!$B$1"
    t = wb.create_sheet("_template"); EX.put_text(t, 1, 1, TEMPLATE_ID2); EX.put_text(t, 2, 1, export_id); EX.put_text(t, 3, 1, "the local export record is the trust anchor; values here are lookup keys only")
    EX.put_text(t, 4, 1, mu); t.sheet_state = "hidden"; t.protection.sheet = True
    for k, v in names.items():
        wb.defined_names[k] = DefinedName(k, attr_text=v)
    bio = io.BytesIO(); wb.save(bio)
    if fx_res is not None:
        names["__fx_cells__"] = fxcells; names["__fx_live__"] = fxlive
    names["__result_rule__"] = rule
    return bio.getvalue(), cellmap, formulas, names


def build_workbook(plan: dict, rows: list, editable: set, export_id: str, lang: str, preparation: str | None = None, fx_res: dict | None = None) -> tuple:
    from openpyxl import Workbook
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.styles import Protection
    from v9.delta import export as EX
    wb = Workbook(); ws = wb.active; ws.title = "Inputs"; ccy = F.money_unit(plan["money_unit"])[0]
    hdr = ("Id", "Libellé" if lang == "fr" else "Label", "Date", "Devise" if lang == "fr" else "Currency", "Montant" if lang == "fr" else "Amount", "Modifiable" if lang == "fr" else "Editable")
    ws.append(list(hdr)); names = {}; cellmap = []
    for n, r_ in enumerate(rows, start=2):
        name = re.sub(r"[^A-Za-z0-9_]", "_", f"AMT_{r_['kind'][:3]}_{r_['item']}").upper()
        EX.put_text(ws, n, 1, r_["item"]); EX.put_text(ws, n, 2, r_["label"]); EX.put_text(ws, n, 3, r_["date"] or ""); EX.put_text(ws, n, 4, r_.get("currency") or ccy)   # R03-17a: explicit text cells
        c = ws.cell(n, 5, float(D(r_["amount"])) if D(r_["amount"]) != D(r_["amount"]).to_integral_value() else int(D(r_["amount"])))
        ed = r_["item"] in editable
        # Preserve new keystrokes (17%, 3/8) literally; numeric formatting can silently coerce them.
        c.number_format = "@" if ed else "#,##0.00"
        EX.put_text(ws, n, 6, "yes" if ed else "no")
        c.protection = Protection(locked=not ed)
        names[name] = f"Inputs!$E${n}"; cellmap.append(dict(r_, cell=f"Inputs!E{n}", name=name, editable=ed))
    for col, wd in zip("ABCDEF", (30, 44, 12, 10, 20, 12)):                  # R03-35: widths only (cosmetic for the return check)
        ws.column_dimensions[col].width = wd
    ws.protection.sheet = True
    rs = wb.create_sheet("Result"); rs.column_dimensions["A"].width = rs.column_dimensions["B"].width = 70; rs["A1"] = "Arithmetic requested-flow balance (not coverage, not bank cash)" if lang != "fr" else "Solde arithmétique des flux demandés (ni couverture, ni trésorerie)"
    fxn, fxd, fxcells, fxlive = _fx_sheet(wb, plan, fx_res, lang, {m["item"]: m for m in cellmap}) if fx_res is not None else ({}, {}, [], {})     # R03-49 wx / R03-51 xw
    names.update(fxn)
    if any(d_["state"] == "SUPPRESSED" for d_ in fxlive.values()):              # R03-51 xw: a suppressed converted editable row: notice, no number
        formulas = _result_cell(rs, "", fxlive, lang); rule = None
    else:                                                                       # R03-52 xw: scaled terms, exact step, magnitude and number-format guard
        rule = _result_rule(plan, cellmap, fxd, fxlive, fx_res); formulas = _result_block(rs, rule, lang, names)
    rs["A2"] = "Raw application result; YUCLAW recomputes the plan independently and rounds half-even to cents" if lang != "fr" else "Résultat brut de l’application\u00a0; YUCLAW recalcule le plan et arrondit au demi pair au centime"
    if preparation:                                                              # R03-23: visible, protected, part of the trusted projection
        rs["A4"] = preparation; ws.cell(len(rows) + 3, 1, preparation)
    if fx_res is not None:
        EX.put_text(rs, 5, 1, FX_T["en"]["result_note"]); EX.put_text(rs, 6, 1, FX_T["fr"]["result_note"])
    rs.protection.sheet = True; names["ARITH_END"] = "Result!$B$1"
    t = wb.create_sheet("_template"); t["A1"] = TEMPLATE_ID; EX.put_text(t, 2, 1, export_id); t["A3"] = "the local export record is the trust anchor; values here are lookup keys only"; t.sheet_state = "hidden"; t.protection.sheet = True
    for k, v in names.items():
        wb.defined_names[k] = DefinedName(k, attr_text=v)
    bio = io.BytesIO(); wb.save(bio)
    if fx_res is not None:
        names["__fx_cells__"] = fxcells; names["__fx_live__"] = fxlive
    names["__result_rule__"] = rule
    return bio.getvalue(), cellmap, formulas, names


def export(desk, plan_rec: dict, *, project: str, editable: list, lang: str = "en", folder=None) -> dict:
    """Writes one template-1 workbook and its trusted local export record (FUNDING_EXPORT). The plan must be current."""
    st = R.ResearchStore(desk.root); body = F.plan_body(plan_rec)
    if st.history(plan_rec["id"])[-1]["revision"] != plan_rec["revision"]:
        raise DeltaRefusal("WB_STALE", "export the latest version of the plan")
    template, why = template_for(body)
    if why:
        raise DeltaRefusal("WB_TEMPLATE_UNSUPPORTED", "; ".join(why))
    rows = _cells_for(body); ids = {r_["item"] for r_ in rows}
    if template == TEMPLATE_ID and any(r_.get("unit") and F.money_unit(r_["unit"])[1] != 1 for r_ in rows):     # R03-52 xw: template 1 has no unit column
        raise DeltaRefusal("WB_TEMPLATE_UNSUPPORTED", "a listed amount is in thousands or millions; this whole-unit workbook has no unit column, so it would read in the wrong scale. Use a plan in thousands or millions; nothing was exported")
    if not editable or not set(editable) <= ids:
        raise DeltaRefusal("WB_MAPPING", "choose at least one listed amount to make editable")
    sourced = {(x["item"], x["target"]): x["ref"] for x in F.cited_amount_bindings(body)}
    for r_ in rows:
        if r_["item"] in editable and (r_["item"], r_["field"]) in sourced:
            s_ = sourced[(r_["item"], r_["field"])]
            raise DeltaRefusal("WB_SOURCED_NOT_EDITABLE", f"{r_['item']} {r_['field']} is the cited value of {s_['id']} v{s_['rev']}; a sourced amount changes only through its source revision. "
                               "Remove its source in the plan editor to edit it as an assumption; nothing was exported")
    deps = {"plan": {"id": plan_rec["id"], "revision": plan_rec["revision"], "digest": F.digest(body), "fin_digest": F.fin_digest(body)},
            "contexts": [{"item": x.get("id") or x.get("key"), **x["context_ref"]} for x in F._context_items(body) if x.get("context_ref")]
                        + [{"item": f"{k[0]}:{k[1]}", "id": v["id"], "rev": v["rev"]} for k, v in sourced.items() if "target" in v]}
    export_id = canon({"project": project, "plan": deps["plan"], "editable": sorted(editable), "template": template, "lang": lang, "n": len(st.records("FUNDING_EXPORT"))})[:16]
    from v9.delta import prep as PRP
    prep_rec = PRP.record(desk.root)
    fx_res = F.run(body) if foreign_rows(body) else None                         # R03-49 wx: rates and conversions carried on a protected FX sheet
    data, cellmap, formulas, names = (build_workbook if template == TEMPLATE_ID else build_workbook2)(body, rows, set(editable), export_id, lang, preparation=PRP.banner_text(lang) if prep_rec else None, fx_res=fx_res)
    fx_cells = names.pop("__fx_cells__", None); fx_live = names.pop("__fx_live__", None) or {}; rrule = names.pop("__result_rule__", None)
    ccy, scale = F.money_unit(body["money_unit"])
    folder = folder or _folder(desk); folder.mkdir(parents=True, exist_ok=True); fname = f"funding_export_{export_id}.xlsx"; (folder / fname).write_bytes(data)
    struct = structure(data); proj = projection(data)
    def _sc(m):                                                                   # R03-49 wx: a row in its own unit keeps that unit's precision
        return F.money_unit(m["unit"])[1] if m.get("unit") else scale
    if any(m["editable"] and _sc(m) not in SCALE_PRECISION for m in cellmap):
        raise DeltaRefusal("WB_TEMPLATE_UNSUPPORTED", "an editable amount is in a unit this template does not carry; nothing was exported")
    allow = [{"cell": m["cell"], "name": m["name"], "item": m["item"], "kind": m["kind"], "field": m["field"], "type": "decimal", "unit": m.get("currency") or ccy, "scale": _sc(m), "precision": SCALE_PRECISION[_sc(m)], "locale": lang, "negative_ok": False,
              **({"money_unit": m.get("unit") or body["money_unit"]} if template == TEMPLATE_ID2 else {})} for m in cellmap if m["editable"]]
    protected = {m["cell"]: str(D(m["amount"])) for m in cellmap if not m["editable"]}
    rec = {"schema": EXPORT_SCHEMA, "state": "OPEN", "export_id": export_id, "project": project, "fork_lineage": (desk_project(desk, project) or {}).get("forked_from"), "plan": deps["plan"], "dependencies": deps,
           "semantics": F.sem(body), "template": template, "file": fname, "sha256": _sha(data), "allowlist": allow, "protected_values": protected, "formulas": formulas, "names": names, "structure": struct,
           "base_values": {m["cell"]: str(D(m["amount"])) for m in cellmap}, "lang": lang, "projection": proj, "original_sha256": _sha(data),
           "trust": "this local record is the trust anchor; workbook-supplied ids and hashes are lookup keys only; every cell outside the allowlist is protected (default deny)"}
    if fx_res is not None:                                                         # R03-49 wx: the rates, conversions and protected FX/currency cells (trusted here)
        hdr_cols = (4, 5) if template == TEMPLATE_ID2 else (4,)
        cur_cells = [f"Inputs!{'DE'[k - 4]}{int(m['cell'].split('!')[1][1:])}" for m in cellmap for k in hdr_cols]
        rec["fx"] = {"schema": LIVE_SCHEMA, "rates": copy.deepcopy((body.get("fx") or {}).get("rates") or []), "settlement": (body.get("fx") or {}).get("settlement"),
                     "conversions": [{k: c.get(k) for k in ("item", "kind", "from", "to", "amount", "rate", "quoted", "operation", "rate_date", "source", "age_days", "exact", "settled", "policy", "plan_amount")} for c in fx_res.get("fx_conversions") or []],
                     "not_converted": [{k: b.get(k) for k in ("item", "kind", "currency", "amount", "code")} for b in fx_res.get("fx_blocked") or []],
                     "labels": {"rates": "ASSUMPTION", "conversions": "DERIVED"}, "protected_cells": sorted(set((fx_cells or []) + cur_cells)),
                     "rule": "rates and currencies are protected: a returned workbook that changes one is refused; a rate changes only on the plan (preview, then confirm)",
                     "live": [{"item": k, "cell": v["cell"], "input": v["input"], "formula": v["formula"], "factor": v["factor"], "operator": v["op"], "literal": v["literal"]} for k, v in sorted(fx_live.items()) if v["state"] == "LIVE"],
                     "suppressed": [{"item": k, "cell": v["cell"], "why": v["why"]} for k, v in sorted(fx_live.items()) if v["state"] == "SUPPRESSED"],
                     "spreadsheet_rule": "an editable foreign amount's converted values are live formulas with one exact literal (rate and unit scales folded; proved with Fraction) "
                                         "or suppressed with a notice; every FX cell, formula included, is protected; the app never uses a cached figure and recomputes exactly"}
    if rrule and rrule.get("state") in ("GUARDED", "NO_GUARD"):                    # R03-52 xw: how Result!B1 is computed and guarded (new records only; older ones keep their own formula)
        rec["result_rule"] = {"schema": RESULT_RULE_SCHEMA, **{k: v for k, v in rrule.items() if k != "schema"},
                              "region_probe": {"cell": "Result!B10", "text": PROBE_TEXT["fr" if lang == "fr" else "en"], "reads_as": "1.5"},
                              "notices": {"Result!B11": "RESULT_NOT_EXACT", "Result!B12": "RESULT_REGION"},
                              "trust": "the spreadsheet's figure is a convenience; YUCLAW never uses it and recomputes the balance exactly on return"}
    if template == TEMPLATE_ID2:                                                   # R03-31 W01: the trusted scale contract (never read from a returned file)
        rec["scale_contract"] = {"template": TEMPLATE_ID2, "money_unit": body["money_unit"], "currency": ccy, "scale": scale, "precision": SCALE_PRECISION[scale], "locale": lang,
                                 "editable_type": "decimal", "plan": {"id": plan_rec["id"], "revision": plan_rec["revision"]}, "conversion": "NONE",
                                 "rule": "amount cells hold the plan's own number in this unit; nothing is multiplied or divided"}
    if prep_rec:
        rec["research_preparation"] = prep_rec
    r_ = st.save("FUNDING_EXPORT", rec, name=f"Funding workbook export {export_id}")
    return r_


def desk_project(desk, pid):
    from v9.delta import rproject as P
    try:
        return P.get(desk, pid)["body"]
    except DeltaRefusal:
        return None


def _folder(desk):
    from v9.delta import workbook_view as WV
    return WV.folders(desk)[0].parent / "exports"


# ---------------------------------------------------------------- bounded inspection of returned bytes
def _xml(b: bytes, name: str):
    if len(b) > LIMITS["xml_part_bytes"]:
        raise DeltaRefusal("WB_LIMIT", f"{name}: XML part over {LIMITS['xml_part_bytes']} bytes (refused, not truncated)")
    head = b[:4096].decode("utf-8", "replace")
    if "<!DOCTYPE" in head or "<!ENTITY" in head:
        raise DeltaRefusal("WB_FORBIDDEN", f"{name}: DTDs and entities are refused")
    return ET.fromstring(b)


def safe_open(data: bytes) -> tuple:
    """The members of a returned workbook after every package-level refusal. Reads nothing outside the bytes given.
    R03-48 wp: run ONLY inside the protected reader (iso_worker.wbfund_open) and by tests; product code calls projection(), structure(),
    returned_projection() or inspect(), which go through isolation.wbfund_open()."""
    if len(data) > LIMITS["compressed_bytes"]:
        raise DeltaRefusal("WB_LIMIT", f"above {LIMITS['compressed_bytes']} bytes (an explicit refusal; the cap is not removed)")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise DeltaRefusal("WB_INVALID", "not a readable .xlsx package") from None
    infos = z.infolist()
    if len(infos) > LIMITS["parts"]:
        raise DeltaRefusal("WB_LIMIT", f"more than {LIMITS['parts']} parts")
    total = sum(i.file_size for i in infos)
    if total > LIMITS["uncompressed_bytes"] or (data and total / max(1, len(data)) > LIMITS["ratio"] and total > 1_000_000):
        raise DeltaRefusal("WB_LIMIT", "uncompressed size or compression ratio over the declared limit")
    names = [i.filename for i in infos]
    for i in infos:
        n = i.filename
        if n.startswith("/") or ".." in n.split("/") or "\\" in n or (len(n) > 1 and n[1] == ":") or any(ord(ch) < 32 for ch in n):
            raise DeltaRefusal("WB_FORBIDDEN", f"unsafe member path {n!r}")
        if stat.S_ISLNK((i.external_attr >> 16) & 0o177777):
            raise DeltaRefusal("WB_FORBIDDEN", f"symlink member {n!r}")
        if n.startswith(FORBIDDEN_PREFIXES) or n.lower().endswith(".bin") and "printerSettings" not in n:
            raise DeltaRefusal("WB_FORBIDDEN", f"forbidden content {n!r} (macros, external links, connections or embedded objects)")
    if len(set(names)) != len(names):
        raise DeltaRefusal("WB_FORBIDDEN", "duplicate member paths")
    folded = [unicodedata.normalize("NFKC", n).casefold() for n in names]
    if len(set(folded)) != len(folded):
        raise DeltaRefusal("WB_FORBIDDEN", "two members differ only by case or Unicode normalization")
    parts = {n: z.read(n) for n in names}
    ct = parts.get("[Content_Types].xml")
    if ct is None:
        raise DeltaRefusal("WB_INVALID", "no [Content_Types].xml")
    ctx = _xml(ct, "[Content_Types].xml")
    for el in ctx:
        v = el.get("ContentType") or ""
        if any(f in v for f in FORBIDDEN_CT):
            raise DeltaRefusal("WB_FORBIDDEN", f"forbidden content type {v!r}")
    for n, b in parts.items():
        if n.endswith(".rels"):
            for rel in _xml(b, n):
                if (rel.get("TargetMode") or "").lower() == "external":
                    raise DeltaRefusal("WB_FORBIDDEN", f"{n}: an external relationship target is refused and never resolved")
                tgt = rel.get("Target") or ""
                if tgt.startswith(("http:", "https:", "file:", "\\\\")) or ".." in tgt.split("/")[:-1] and tgt.count("..") > 2:
                    raise DeltaRefusal("WB_FORBIDDEN", f"{n}: unexpected relationship target {tgt!r}")
                if any(k in (rel.get("Type") or "") for k in ("vbaProject", "oleObject", "externalLink", "connections", "activeX")):
                    raise DeltaRefusal("WB_FORBIDDEN", f"{n}: forbidden relationship type")
    return parts


def _sheet_paths(parts):
    wbx = _xml(parts["xl/workbook.xml"], "workbook.xml"); rels = _xml(parts["xl/_rels/workbook.xml.rels"], "workbook.xml.rels")
    rid = {r.get("Id"): r.get("Target") for r in rels}
    sheets = []
    for s in wbx.find("m:sheets", NS):
        tgt = rid.get(s.get(f"{{{NS['r']}}}id")) or ""
        tgt = tgt.lstrip("/")
        path = tgt if tgt.startswith("xl/") else "xl/" + tgt
        sheets.append({"name": s.get("name"), "path": path, "state": s.get("state") or "visible"})
    pr = wbx.find("m:workbookPr", NS); d1904 = (pr.get("date1904") if pr is not None else None) in ("1", "true")
    dn = {}
    dns = wbx.find("m:definedNames", NS)
    for x in (dns if dns is not None else []):
        dn[x.get("name")] = _norm_ref(x.text or "")
    return sheets, dn, d1904


def _norm_ref(t: str) -> str:
    """Documented reference normalization only: quotes around a plain sheet name are removed. Nothing else is treated as equal."""
    return re.sub(r"'([A-Za-z_][A-Za-z0-9_]*)'!", r"\1!", t.strip())


def _shared(parts):
    b = parts.get("xl/sharedStrings.xml")
    if not b:
        return []
    return [WP._text(si) for si in _xml(b, "sharedStrings.xml").findall("m:si", NS)]            # phonetic runs excluded


def cells(parts) -> dict:
    """{'Sheet!A1': {'t': type, 'v': raw text, 'f': formula text or None}} with values exactly as written (no float)."""
    sheets, _dn, _d = _sheet_paths(parts); ss = _shared(parts); out = {}
    for s in sheets:
        if s["path"] not in parts:
            raise DeltaRefusal("WB_INVALID", f"sheet part {s['path']} missing")
        x = _xml(parts[s["path"]], s["path"])
        for c in x.iter(f"{{{NS['m']}}}c"):
            t = c.get("t") or "n"; f = c.find("m:f", NS); v = c.find("m:v", NS); is_ = c.find("m:is", NS)
            raw = v.text if v is not None else (WP._text(is_) if is_ is not None else None)
            if t == "s" and raw is not None:
                raw = ss[int(raw)] if raw.isdigit() and int(raw) < len(ss) else None
            out[f"{s['name']}!{c.get('r')}"] = {"t": t, "v": raw, "f": (f.text if f is not None else None), "f_shared": (f is not None and f.get("t") == "shared")}
    return out


def _isolated(data: bytes, want) -> dict:
    """R03-48 wp (A15.06): safe_open, _sheet_paths, cells and wbproj.project run ONLY inside the protected (operating-system confined)
    reader; this process receives their validated JSON results. A package-level refusal arrives as the same DeltaRefusal."""
    from v9.delta import isolation as ISO
    return ISO.wbfund_open(data, tuple(want))


def _part(r: dict, key: str):
    v = r[key]
    if "ambiguous" in v:
        raise WP.Ambiguous(*v["ambiguous"])
    if "refusal" in v:
        raise DeltaRefusal(*v["refusal"])
    return v["value"]


def projection(data: bytes) -> dict:
    """The semantic projection of workbook bytes (wbproj), computed by the protected reader; ambiguity is a DeltaRefusal."""
    try:
        return _part(_isolated(data, ("projection",)), "projection")
    except WP.Ambiguous as exc:
        raise DeltaRefusal(exc.code, exc.detail) from None


def returned_projection(data: bytes) -> dict:
    """Like projection(), but ambiguity stays WP.Ambiguous (for callers that list it as a finding)."""
    return _part(_isolated(data, ("projection",)), "projection")


def trusted_projection(desk, b: dict):
    """(projection, None) from the export record, or rebuilt from the exported file when its bytes still match the trusted
    digest (older /1 exports); (None, reason) otherwise. Never from a returned file."""
    if b.get("projection"):
        return b["projection"], None
    p = _folder(desk) / (b.get("file") or "")
    try:
        data = p.read_bytes()
    except OSError:
        return None, "the original exported file is not in this workspace"
    if _sha(data) != b.get("sha256"):
        return None, "the exported file no longer matches the trusted digest in its record"
    return projection(data), None


def structure(data: bytes) -> dict:
    sheets, dn, d1904 = _part(_isolated(data, ("sheet_paths",)), "sheet_paths")
    return {"sheets": [s["name"] for s in sheets], "states": {s["name"]: s["state"] for s in sheets}, "names": dn, "date1904": d1904}


def _find_export(desk, export_id):
    st = R.ResearchStore(desk.root)
    hits = [r for r in st.current("FUNDING_EXPORT") if r["body"].get("export_id") == export_id]
    return hits[-1] if hits else None


def inspect(desk, data: bytes, filename: str, *, project: str) -> dict:
    """Bounded staging inspection and independent recomputation of a returned template-1 workbook. Writes nothing."""
    iso = _isolated(data, ("sheet_paths", "cells", "projection")); sheets, dn, d1904 = _part(iso, "sheet_paths"); cs = _part(iso, "cells")   # R03-48 wp
    tpl = (cs.get("_template!A1") or {}).get("v"); eid = (cs.get("_template!A2") or {}).get("v")
    if tpl not in TEMPLATES:
        raise DeltaRefusal("WB_TEMPLATE_UNKNOWN", f"not a {' or '.join(TEMPLATES)} workbook (an unsupported template is refused; no unit is assumed)")
    ex = _find_export(desk, eid or "")
    if ex is None:
        raise DeltaRefusal("WB_UNKNOWN_EXPORT", "no trusted local export record has this workbook's export id (a workbook cannot create one); nothing was created")
    b = ex["body"]
    if b["project"] != project:
        raise DeltaRefusal("WB_WRONG_FORK", f"this workbook was exported from project {b['project']}, not {project}; nothing was created")
    unit_problem = scale_contract_problem(desk, b)                                # R03-31 W01: the trusted record decides the template and unit
    if unit_problem:
        raise DeltaRefusal(*unit_problem)
    if tpl != (b.get("template") or TEMPLATE_ID):
        raise DeltaRefusal("WB_TEMPLATE_MISMATCH", f"the file says {tpl} but its trusted export record is {b.get('template')}; nothing was created")
    problems = []
    trusted, why = trusted_projection(desk, b)
    if trusted is None:
        problems.append(("WB_REEXPORT_REQUIRED", f"this export has no trusted projection ({why}); export a fresh workbook"))
    else:
        try:
            got = _part(iso, "projection")
        except WP.Ambiguous as exc:
            got = None; problems.append((exc.code, exc.detail))
        if got is not None:
            found = WP.compare(trusted, got, {a["cell"] for a in b["allowlist"]})
            fxp = set((b.get("fx") or {}).get("protected_cells") or [])          # R03-49 wx: a changed rate or currency is named first, then refused
            hit = sorted({d_.split(":", 1)[0] for c_, d_ in found if d_.split(":", 1)[0] in fxp})
            if hit:
                problems.append(("WB_FX_OR_CURRENCY_CHANGED", f"{', '.join(hit[:6])}: a returned workbook cannot change an exchange rate or a currency; change the rate on the plan (preview, then confirm); nothing was created"))
            problems.extend(found)
    edits, refusals = [], []
    for a in b["allowlist"]:
        c = cs.get(a["cell"]) or {}
        try:
            if c.get("f"):
                raise DeltaRefusal("WB_EDITABLE_FORMULA", f"{a['cell']}: an editable input holds a formula ({c['f']!r}); its cached value is never taken as input")
            if c.get("v") is None:
                raise DeltaRefusal("WB_NUMBER", f"{a['cell']}: the editable cell is empty")
            if c.get("t") == "n":
                val = parse_ooxml_number(c.get("v"))
            elif c.get("t") in ("s", "inlineStr"):
                val = parse_text_number(c.get("v"), a["locale"])
            else:
                raise DeltaRefusal("WB_NUMBER", f"{a['cell']}: a {({'b': 'boolean', 'e': 'error', 'd': 'date', 'str': 'formula text'}).get(c.get('t'), c.get('t'))} value is not an amount")
            val = check_precision(val, a)
            if a["locale"] == "fr" and c.get("t") in ("s", "inlineStr") and FR_AMBIGUOUS.fullmatch((c.get("v") or "").strip()) and val != D(b["base_values"][a["cell"]]):
                raise DeltaRefusal("WB_NUMBER", f"{a['cell']}: {c.get('v')!r} is ambiguous: {format(val, 'f').rstrip('0').rstrip('.')} under the French rule but {(c.get('v') or '').strip().replace(',', '')} under the "
                                   f"English rule; type it without ambiguity (for example {(c.get('v') or '').strip()}0 for the French reading, or {(c.get('v') or '').strip().replace(',', ' ')} for the English one)")
        except DeltaRefusal as exc:
            refusals.append({"cell": a["cell"], "code": exc.code, "detail": str(exc).split(": ", 1)[-1]}); continue
        old = D(b["base_values"][a["cell"]])
        if val != old:
            edits.append({"cell": a["cell"], "item": a["item"], "field": a["field"], "unit": a.get("money_unit") or a.get("unit"), "raw": c.get("v"), "raw_type": c.get("t"), "normalized": str(val), "old": str(old), "new": str(val), "change": str(val - old), "ratio": (str(val / old) if old != 0 else None)})
    # An older numeric-formatted export can hide Excel's percent/date coercion without
    # changing its format. Preserve no-edit inspection, but require a fresh literal-entry
    # export before accepting any edit; never infer what the user originally typed.
    if edits and trusted is not None and any(
        trusted.get("cells", {}).get(a["cell"], {}).get("fmt") != "@" for a in b["allowlist"]
    ):
        problems.append(("WB_REEXPORT_REQUIRED", "this older export can silently convert percent or date input; export a fresh workbook and enter the intended amount again (nothing was created)"))
    caches = {cell: (cs.get(cell) or {}).get("v") for cell in b["formulas"]}
    out = {"schema": RETURN_SCHEMA, "export_id": eid, "export": {"id": ex["id"], "rev": ex["revision"], "state": b["state"]}, "file": filename, "sha256": _sha(data), "problems": [{"code": c_, "detail": d_} for c_, d_ in problems],
           "refusals": refusals, "edits": edits, "application_caches": caches, "process_spawned": 0, "external_reads": 0, "_staged_bytes": data,
           "template": b.get("template") or TEMPLATE_ID, "money_unit": _plan(desk, b)["money_unit"], "precision": (b["allowlist"][0]["precision"] if b["allowlist"] else None)}
    if problems or refusals:
        out["state"] = "REFUSED"; return out
    if not edits:
        out["state"] = "NO_EDIT"; out["note"] = "accepted: no permitted input changed; no draft is written and the export stays open"; return out
    # Older trusted exports may have allowed a cited amount. Never let their
    # allowlist override the current plan's explicit source-equality binding.
    sourced = {(x["item"], x["target"]) for x in F.cited_amount_bindings(_plan(desk, b))}
    for ed in edits:
        if (ed["item"], ed["field"]) in sourced:
            out["refusals"].append({"cell": ed["cell"], "code": "WB_SOURCED_NOT_EDITABLE",
                                    "detail": "a cited amount changes only through its source revision; nothing was saved"})
    if out["refusals"]:
        out["state"] = "REFUSED"; return out
    stale = _stale(desk, b)
    if stale:
        out["state"] = "STALE"; out["stale"] = stale; return out
    child = copy.deepcopy(_plan(desk, b))
    for ed in edits:
        _set(child, ed["item"], ed["field"], ed["new"])
    from v9.delta import citectx as CX                                          # R03-19 W04: the preview states CURRENT source support (re-read bytes), never a recorded one
    cs_new, cs_old = CX.plan_context_states(desk, child), CX.plan_context_states(desk, _plan(desk, b))
    res = F.run(child, context_states=cs_new); base = F.run(_plan(desk, b), context_states=cs_old)
    arith = res["scenarios"][0]["outcomes"]["arithmetic_balance"] if res.get("scenarios") else None
    cache_note = {cell: ("MATCHES_INDEPENDENT_RESULT (secondary evidence only)" if v is not None and arith is not None and _same(v, arith) else "IGNORED_UNTRUSTED (differs from the independent result or absent)") for cell, v in caches.items()}
    edit_digest = canon({"export": eid, "edits": [{k: ed[k] for k in ("cell", "item", "field", "new")} for ed in edits]})
    out.update({"state": "PREVIEW", "edit_digest": edit_digest, "child_body": child, "result": {"old": _summ(base, places(SCALE_PRECISION[F.money_unit(child["money_unit"])[1]])), "new": _summ(res, places(SCALE_PRECISION[F.money_unit(child["money_unit"])[1]]))}, "independent_arithmetic": arith, "cache_check": cache_note,
                "source_contexts": [{"item": c.get("item"), "state": c.get("state")} for c in cs_new],
                "preview_id": _preview_id(desk, b, ex, edit_digest, out["sha256"], cs_new)})
    return out


def scale_contract_problem(desk, b: dict):
    """(code, detail) when the trusted export record's template, unit or precision is not one this reader supports or is not
    consistent with its own plan version; None when it is. Mixed or unknown units are refused, never converted."""
    tpl = b.get("template") or TEMPLATE_ID
    if tpl not in TEMPLATES:
        return ("WB_TEMPLATE_UNSUPPORTED", f"the trusted export record uses {tpl!r}, which this reader does not support; nothing is read as any unit")
    try:
        mu = _plan(desk, b)["money_unit"]; ccy, scale = F.money_unit(mu)
    except (DeltaRefusal, KeyError, TypeError):
        return ("WB_UNIT", "the plan version this export is bound to is not readable here; nothing is assumed")
    want = SCALE_PRECISION.get(scale)
    if (tpl == TEMPLATE_ID) != (scale == 1):
        return ("WB_UNIT", f"{tpl} does not carry a plan in {mu}")
    own = {}
    pl = _plan(desk, b)
    if b.get("fx") or own_unit_rows(pl):                                          # R03-49 wx: a row in another currency carries its own trusted unit; R03-52 xw: also another scale
        for x in ((pl.get("opening") or {}).get("pools") or []) + list(pl.get("receipts") or []) + list(pl.get("actions") or []) + list(pl.get("obligations") or []):
            rc, ru = _row_unit(pl, x); rs = F.money_unit(ru)[1]; own[x.get("key") or x.get("id")] = (rc, rs, SCALE_PRECISION.get(rs), ru)
    for a in b.get("allowlist") or []:
        e_ccy, e_sc, e_want, e_mu = own.get(a.get("item"), (ccy, scale, want, mu))
        if (a.get("unit"), a.get("scale"), a.get("precision"), a.get("type")) != (e_ccy, e_sc, e_want, "decimal") or (tpl == TEMPLATE_ID2 and a.get("money_unit") != e_mu):
            return ("WB_UNIT", f"{a.get('cell')}: unit {a.get('unit')} x{a.get('scale')} at {a.get('precision')} differs from the plan's {mu}; mixed or unknown units are refused, never converted")
    sc = b.get("scale_contract")
    if tpl == TEMPLATE_ID2 and (not sc or (sc.get("money_unit"), sc.get("currency"), sc.get("scale"), sc.get("precision"), sc.get("conversion")) != (mu, ccy, scale, want, "NONE")):
        return ("WB_UNIT", "the template-2 export record has no consistent scale contract; nothing is read as any unit")
    return None


def _preview_id(desk, b, ex, edit_digest, sha, context_states=None):
    """Binds the exact returned bytes, the canonical edit, the export (id and trusted original digest) and the CURRENT dependency
    digests (plan version/digest and every dependency context's latest revision)."""
    st = R.ResearchStore(desk.root); ctx = []
    for c in b["dependencies"].get("contexts") or []:
        try:
            h = st.history(c["id"])[-1]; ctx.append([c["id"], h["revision"], w.digest(h["body"])])
        except (DeltaRefusal, IndexError):
            ctx.append([c["id"], None, None])
    return canon({"edit": edit_digest, "file_sha256": sha, "export": [ex["id"], b.get("original_sha256") or b["sha256"]], "deps": b["dependencies"], "plan_now": _plan_now(desk, b), "contexts_now": ctx,
                  **({"source_states_now": [[c.get("item"), c.get("state")] for c in context_states]} if context_states else {})})


def _same(v, arith):
    try:
        return parse_ooxml_number(v) == D(arith)
    except DeltaRefusal:
        return False


ENGINE_RESULT_PLACES = 6        # LEGACY plans (semantics/1-3): fplan/cashtrace write every result to 6 decimals of the plan unit (workspace.s); in millions that is one dollar.
                                # R03-32: a semantics/4 (exact) result is written exactly, so its display shows a cent in every unit.


def _summ(res, dp: int = 2):
    """dp: decimal places of one cent in the plan's unit (2 whole units, 5 thousands, 8 millions). R03-31 finding ENGINE-6DP: the engine's
    result is already canonicalized to 6 decimals of the plan unit, so the display never pads beyond that (no false precision)."""
    if res.get("precision") != F.PRECISION_EXACT:
        dp = min(dp, ENGINE_RESULT_PLACES)
    s0 = res["scenarios"][0]["outcomes"] if res.get("scenarios") else {}
    return {"claim": res["claim"]["state"], "states": res.get("obligation_states"), "end_cash": s0.get("end_cash"), "unpaid_total": s0.get("unpaid_total"), "arithmetic": s0.get("arithmetic_balance"), "result_digest": res["result_digest"],
            "end_cash_display": display(s0["end_cash"], dp) if s0.get("end_cash") is not None else None, "precision": res.get("precision") or F.PRECISION_LEGACY}


def _plan(desk, b):
    return F.plan_body(R.ResearchStore(desk.root).get(b["plan"]["id"], b["plan"]["revision"]))


def _plan_now(desk, b):
    h = R.ResearchStore(desk.root).history(b["plan"]["id"])[-1]; return {"revision": h["revision"], "digest": F.digest(F.plan_body(h))}


def _stale(desk, b):
    why = []; now = _plan_now(desk, b)
    if now["revision"] != b["plan"]["revision"] or now["digest"] != b["plan"]["digest"]:
        why.append(f"the plan has a newer version ({now['revision']})")
    st = R.ResearchStore(desk.root)
    for c in b["dependencies"].get("contexts") or []:
        try:
            if st.history(c["id"])[-1]["revision"] != c["rev"]:
                why.append(f"source context {c['id']} was revised")
        except (DeltaRefusal, IndexError):
            why.append(f"source context {c['id']} is missing")
    return why


def _set(plan, item, field, value):
    for p in (plan.get("opening") or {}).get("pools") or []:
        if p["key"] == item:
            p[field] = value; return
    for coll in ("receipts", "actions", "obligations"):
        for x in plan.get(coll) or []:
            if x.get("id") == item:
                x[field] = value; return
    raise DeltaRefusal("WB_MAPPING", f"{item} is not in the plan")


def save(desk, ins: dict, preview_id: str, *, project: str, name: str = "", data: bytes | None = None, _interrupt: str | None = None) -> dict:
    """One child draft + export consumption in one transaction (REVISION_TXN markers, children invisible until COMMITTED).
    The exact staged bytes (`data`, or the bytes held by the preview object) are inspected again from scratch: the caller's
    preview content is never trusted, and different bytes, a different edit or changed dependencies need a new preview."""
    if ins.get("state") != "PREVIEW":
        raise DeltaRefusal("WB_NOT_SAVABLE", f"nothing to save ({ins.get('state')})")
    data = data if data is not None else ins.get("_staged_bytes")
    if data is None:
        raise DeltaRefusal("WB_NOT_SAVABLE", "the inspected bytes are not available; inspect the returned file again (nothing was created)")
    fresh = inspect(desk, data, ins.get("file") or "returned.xlsx", project=project)
    if fresh["state"] != "PREVIEW":
        raise DeltaRefusal("WB_NOT_SAVABLE", f"the staged file is {fresh['state']} on re-inspection: " + "; ".join(p["code"] for p in fresh.get("problems", []) + fresh.get("refusals", [])) + " (nothing was created)")
    if fresh["sha256"] != ins.get("sha256") or fresh["preview_id"] != preview_id:
        raise DeltaRefusal("WB_STALE", "the file, the edit or a dependency differs from the preview; preview again (nothing was created)")
    ins = fresh
    st = R.ResearchStore(desk.root); ex = _find_export(desk, ins["export_id"]); b = ex["body"]
    if b["state"] == "CONSUMED":
        if b["consumed"]["edit_digest"] == ins["edit_digest"]:
            t_ = b["consumed"].get("txn")
            if t_ and not any(r["body"].get("txn") == t_ and r["body"].get("state") == "COMMITTED" for r in st.records("REVISION_TXN")):   # recovery: complete the declared transaction
                st.save("REVISION_TXN", {"schema": "yuclaw.revision-transaction/1", "txn": t_, "state": "COMMITTED", "kind": "WORKBOOK_RETURN", "children": [b["consumed"]["child"]], "export": {"id": ex["id"], "rev": ex["revision"]}, "recovered": True}, name=f"Workbook return {t_}")
            if ins["sha256"] in b["consumed"]["input_digests"]:
                return {"state": "ALREADY_SAVED", "child": b["consumed"]["child"], "export": {"id": ex["id"], "rev": ex["revision"]}}
            prov = st.save("FUNDING_EXPORT", dict(b, consumed=dict(b["consumed"], input_digests=sorted(set(b["consumed"]["input_digests"]) | {ins["sha256"]}))), parent=ex, name=ex["name"])
            return {"state": "ALREADY_SAVED", "child": b["consumed"]["child"], "export": {"id": prov["id"], "rev": prov["revision"]}}
        raise DeltaRefusal("EXPORT_ALREADY_CONSUMED", "this export already produced a draft from a different edit; export a fresh workbook for another edit (nothing was created)")
    stale = _stale(desk, b)
    if stale:
        raise DeltaRefusal("WB_STALE", "; ".join(stale) + " (nothing was created)")
    txn = "wb-" + ins["edit_digest"][:17]
    st.save("REVISION_TXN", {"schema": "yuclaw.revision-transaction/1", "txn": txn, "state": "PREPARED", "kind": "WORKBOOK_RETURN", "export_id": ins["export_id"]}, name=f"Workbook return {txn}")
    body = copy.deepcopy(ins["child_body"]); body["project"] = project; body["revision_txn"] = txn
    body["derived_from"] = {"workbook_return": True, "export_id": ins["export_id"], "export_record": {"id": ex["id"], "rev": ex["revision"]}, "edit_digest": ins["edit_digest"], "input_file_sha256": ins["sha256"],
                            "edits": [{k: e_[k] for k in ("item", "field", "old", "new", "raw")} for e_ in ins["edits"]], "note": "a draft scenario from a permitted workbook edit: not a verified fact, not an accepted real workbook change"}
    if b.get("scale_contract"):                                                    # R03-31 W01: the child carries the trusted scale contract (old/new stay in that unit)
        body["derived_from"]["scale_contract"] = {k: b["scale_contract"][k] for k in ("template", "money_unit", "currency", "scale", "precision", "locale", "conversion")}
    body["label"] = (body.get("label") or "Plan") + " — workbook edit (draft)"
    staged = [r for r in st.records("FUNDING_PLAN") if r["body"].get("revision_txn") == txn]        # a retry after an interruption reuses the staged child
    child = staged[-1] if staged else st.save("FUNDING_PLAN", body, name=name or body["label"])
    if _interrupt == "after_child":
        raise DeltaRefusal("WB_INTERRUPTED", "test interruption after the staged child, before consumption")
    cons = st.save("FUNDING_EXPORT", dict(b, state="CONSUMED", consumed={"edit_digest": ins["edit_digest"], "child": {"id": child["id"], "revision": child["revision"]}, "input_digests": [ins["sha256"]], "txn": txn}), parent=ex, name=ex["name"])
    st.save("REVISION_TXN", {"schema": "yuclaw.revision-transaction/1", "txn": txn, "state": "COMMITTED", "kind": "WORKBOOK_RETURN", "children": [{"id": child["id"], "revision": child["revision"]}], "export": {"id": cons["id"], "rev": cons["revision"]}}, name=f"Workbook return {txn}")
    return {"state": "SAVED", "child": {"id": child["id"], "revision": child["revision"]}, "export": {"id": cons["id"], "rev": cons["revision"]}}
