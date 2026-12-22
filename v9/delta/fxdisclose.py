"""R03-42 wa (R0341-FX-01, order §03): ONE shared disclosure for a payment calendar whose rate is stated 'from_per_to' (item currency per
calendar currency, divided) while its format (payment-calendar/1 or /2) does not declare that quotation.

Every surface that shows, stores or carries such a calendar's result keeps four things apart:
  * the value actually STORED (a checkpoint's result, written when the checkpoint was saved; the checkpoint does not record which version of
    YUCLAW computed it: the writer stays NOT_RECORDED, never inferred from a timestamp, a path or a compatible format),
  * the result RECONSTRUCTED under the old rule (versions before R03-38 multiplied the rate): history only, never a valid answer,
  * the CURRENT computation (the rate read as stated, divided),
  * the effect of the explicit migration (a new revision under payment-calendar/3; the saved version is never rewritten).
Nothing here saves, changes or migrates anything, and nothing here changes a saved format, a result or a digest."""
from __future__ import annotations

import html

from v9.delta import paycal as PC

WRITER_NOT_RECORDED = "NOT_RECORDED"

T = {"en": {"note": "{name}: the rate of {items} is stated as {ic} per {ccy} (from_per_to), but {schema} does not declare that quotation. Current reading (rate divided): {cur}. Versions before R03-38 multiplied the rate and gave {old}: history only, not a valid answer. Nothing was changed.",
            "same": "{name}: the rate of {items} is stated as {ic} per {ccy} (from_per_to), but {schema} does not declare that quotation. Both readings give the same result here ({cur}). Nothing was changed.",
            "open": "Open the calendar to migrate it to payment-calendar/3",
            "stored": "Stored in this checkpoint", "now": "Recomputed now by this version", "writer": "The checkpoint does not record which version of YUCLAW computed the stored result.",
            "eq_old": "The stored result equals the reading of versions before R03-38 (rate multiplied): history only, not a valid answer.",
            "eq_cur": "The stored result equals the current reading.", "eq_none": "The stored result equals neither reading.",
            "differs": "The calendar version pinned here is unchanged; the stored result and the current computation differ.",
            "cmp": "Same calendar version on both sides: no input changed. The two stored results differ because they were computed under different readings of the calendar.",
            "cmp_q": "The rate of {items} is stated as from_per_to, which {schema} does not declare: versions before R03-38 multiplied it, later versions divide it.",
            "status": {"HOLDS": "holds", "FAILS": "fails", "DEPENDS_ON_SAME_DAY_ORDER": "depends on same-day order"}, "slack": "slack", "short": "short by",
            "cur_l": "current reading (rate divided)", "old_l": "versions before R03-38 (rate multiplied), history only, not a valid answer",
            "pkg_h": "Carried calendars whose format does not declare the rate quotation",
            "pkg_lead": "This package declares payment-calendar/3, so versions that do not read the quotation as stated refuse it. The carried calendars themselves are in an older format that does not declare it; the replay below uses the current reading."},
     "fr": {"note": "{name}\u00a0: le taux de {items} est indiqué en {ic} par {ccy} (from_per_to), mais {schema} ne déclare pas ce sens de cotation. Lecture actuelle (taux divisé)\u00a0: {cur}. Les versions antérieures à R03-38 multipliaient le taux et donnaient {old}\u00a0: historique seulement, pas une réponse valable. Rien n’a été modifié.",
            "same": "{name}\u00a0: le taux de {items} est indiqué en {ic} par {ccy} (from_per_to), mais {schema} ne déclare pas ce sens de cotation. Les deux lectures donnent ici le même résultat ({cur}). Rien n’a été modifié.",
            "open": "Ouvrir le calendrier pour le migrer vers payment-calendar/3",
            "stored": "Enregistré dans ce point de contrôle", "now": "Recalculé maintenant par cette version", "writer": "Le point de contrôle n’indique pas quelle version de YUCLAW a calculé le résultat enregistré.",
            "eq_old": "Le résultat enregistré est celui que donnent les versions antérieures à R03-38 (taux multiplié)\u00a0: historique seulement, pas une réponse valable.",
            "eq_cur": "Le résultat enregistré est égal à la lecture actuelle.", "eq_none": "Le résultat enregistré n’est égal à aucune des deux lectures.",
            "differs": "La version du calendrier figée ici n’a pas changé\u00a0; le résultat enregistré et le calcul actuel diffèrent.",
            "cmp": "Même version du calendrier des deux côtés\u00a0: aucune donnée n’a changé. Les deux résultats enregistrés diffèrent parce qu’ils ont été calculés selon des lectures différentes du calendrier.",
            "cmp_q": "Le taux de {items} est indiqué en from_per_to, ce que {schema} ne déclare pas\u00a0: les versions antérieures à R03-38 le multipliaient, les suivantes le divisent.",
            "status": {"HOLDS": "respecté", "FAILS": "non respecté", "DEPENDS_ON_SAME_DAY_ORDER": "dépend de l’ordre le même jour"}, "slack": "marge", "short": "manque",
            "cur_l": "lecture actuelle (taux divisé)", "old_l": "versions antérieures à R03-38 (taux multiplié), historique seulement, pas une réponse valable",
            "pkg_h": "Calendriers transmis dont le format ne déclare pas le sens de cotation du taux",
            "pkg_lead": "Ce dossier déclare payment-calendar/3\u00a0: les versions qui ne lisent pas le sens de cotation tel qu’il est indiqué le refusent. Les calendriers transmis sont eux-mêmes dans un format plus ancien qui ne le déclare pas\u00a0; le rejeu ci-dessous utilise la lecture actuelle."}}


def _L(lang):
    return "fr" if lang == "fr" else "en"


def _e(v) -> str:
    from v9.delta import desk as K
    return K.esc(v)


def _num(v, lang) -> str:
    from v9.delta import project_view as V
    return V.num(v, lang)


def engine_cal(body: dict) -> dict:
    return {k: v for k, v in (body or {}).items() if k not in ("project", "derived_from", "migration", "fork")}


def summary(body: dict) -> dict | None:
    """Machine-readable: None unless the calendar's format leaves a stated 'from_per_to' quotation undeclared."""
    cal = engine_cal(body)
    h = PC.quotation_history(cal)
    if h is None:
        return None
    ccy = cal.get("currency"); items = {i.get("id"): i for i in cal.get("items") or []}
    return {"state": h["state"], "schema": h["schema"], "items": h["items"], "item_currencies": sorted({items[i].get("currency") for i in h["items"] if i in items}), "calendar_currency": ccy,
            "current": h["current"], "before_r03_38": h["before_r03_38"], "changed": h["changed"], "history_is_current_answer": False, "writer": WRITER_NOT_RECORDED,
            "explicit_migration_to": h["explicit_migration_to"]}


def reading(r: dict | None, lang: str) -> str:
    """A result in words: status, slack and the first shortfall; a refusal by its code."""
    Lg = _L(lang)
    if not r:
        return "—"
    if r.get("refused"):
        return str(r["refused"])
    st = T[Lg]["status"].get(r.get("status"), r.get("status") or "—"); ff = r.get("first_failure") or {}
    s = f'{st}, {T[Lg]["slack"]} {_num(r.get("slack"), lang)}'
    if ff.get("shortfall"):
        s += f', {T[Lg]["short"]} {_num(ff["shortfall"], lang)}'
    return s


def _colon(lang) -> str:
    return "\u00a0: " if lang == "fr" else ": "


def _key(r: dict | None) -> str:
    r = r or {}
    return f'{r.get("status") or r.get("refused") or ""}:{r.get("slack") or ""}'


IN = {"en": {"unit": "{name}: item {item} states its own unit ({iu}); this calendar calculates every amount in {cu}, so the item's unit is not used. Check that the amount is written in {cu}. Nothing was changed.",
              "rates": "{name}: items {items} convert {ccy} at different rates for the same rate date ({rd}): {rates} {cal} per {ccy}. Each item is calculated with its own stated rate; no rate is preferred and no consistency check decides between them. Nothing was changed.",
              "undated": "no rate date",
              "acct": "{name}: account {acct} is stated in {ac}, but this calendar calculates in {ccy}; its opening amount {amount} was counted as {ccy} without conversion. The answer may be wrong. Nothing was changed."},
       "fr": {"unit": "{name}\u00a0: l’élément {item} indique sa propre unité ({iu})\u00a0; ce calendrier calcule tous les montants en {cu}, donc l’unité de l’élément n’est pas utilisée. Vérifiez que le montant est écrit en {cu}. Rien n’a été modifié.",
              "rates": "{name}\u00a0: les éléments {items} convertissent {ccy} à des taux différents pour la même date de taux ({rd})\u00a0: {rates} {cal} par {ccy}. Chaque élément est calculé avec son propre taux indiqué\u00a0; aucun taux n’est préféré et aucun contrôle de cohérence ne tranche entre eux. Rien n’a été modifié.",
              "undated": "sans date de taux",
              "acct": "{name}\u00a0: le compte {acct} est exprimé en {ac}, mais ce calendrier calcule en {ccy}\u00a0; son solde d’ouverture de {amount} a été compté en {ccy} sans conversion. La réponse peut être fausse. Rien n’a été modifié."}}


def input_notes(body: dict) -> dict:
    """R03-42 lead (WA-D4, WA-D5): inputs every build accepts but does not use as a reader may expect. Read-only; answers, digests and saved
    formats are unchanged. unit_ignored: an item 'unit' different from the calendar's unit (the engine reads every amount in the calendar's unit).
    conflicting_rates: two or more cross-currency items with the same currency and rate date whose EFFECTIVE rates (calendar currency per item
    currency: to_per_from = rate, from_per_to = 1/rate) differ; each item is still computed with its own rate.
    R03-43 xf1: account_currency_not_converted: an account stated in another currency than the calendar's; every build counts its opening as
    calendar currency without conversion (the answer may be wrong). Disclosed at read time only (code ACCOUNT_CURRENCY_NOT_CONVERTED)."""
    from fractions import Fraction
    cal = engine_cal(body); cu = cal.get("unit"); ccy = cal.get("currency"); out = {"unit_ignored": [], "conflicting_rates": [], "account_currency_not_converted": []}; groups = {}
    for a in ([] if PC.converts_openings(cal) else cal.get("accounts") or []):    # R03-43 xf1: an account stated in another currency; every build counts its (R03-48 wf: /4 converts)
        if isinstance(a, dict) and a.get("currency") not in (None, "", ccy):       # opening as calendar currency (no conversion): disclosed, never changed
            out["account_currency_not_converted"].append({"code": "ACCOUNT_CURRENCY_NOT_CONVERTED", "account": a.get("key"), "account_currency": a.get("currency"), "calendar_currency": ccy,
                                                          "opening": None if a.get("opening") is None else str(a.get("opening"))})
    for i in cal.get("items") or []:
        if not isinstance(i, dict):
            continue
        if i.get("unit") not in (None, "", cu):
            out["unit_ignored"].append({"item": i.get("id"), "item_unit": i.get("unit"), "calendar_unit": cu})
        f = i.get("fx"); ic = i.get("currency") or ccy
        if ic != ccy and isinstance(f, dict) and f.get("rate") not in (None, ""):
            try:
                r = Fraction(str(f["rate"]))
            except (ValueError, ZeroDivisionError):
                continue
            if r <= 0:
                continue
            eff = r if f.get("convention", PC.FX_CONVENTIONS[0]) == PC.FX_CONVENTIONS[0] else 1 / r
            groups.setdefault((ic, f.get("rate_date")), []).append((i.get("id"), eff))
    for (ic, rd), xs in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        effs = sorted({e for _, e in xs})
        if len(effs) > 1:
            out["conflicting_rates"].append({"currency": ic, "rate_date": rd, "items": [k for k, _ in xs], "effective_calendar_per_item": [str(e) for e in effs]})
    return out


def _dec(fr) -> str:
    from decimal import Decimal, localcontext
    with localcontext() as c:
        c.prec = 12
        return format((Decimal(fr.numerator) / Decimal(fr.denominator)).normalize(), "f")


def input_notes_html(body: dict, lang: str, *, name: str | None = None) -> str:
    from fractions import Fraction
    n = input_notes(body); Lg = _L(lang); t = IN[Lg]; cal = engine_cal(body); nm = name or str(cal.get("schema") or "")
    o = [f'<p class="una" role="note" data-item-unit-ignored="{_e(u["item"])}">{_e(t["unit"].format(name=nm, item=u["item"], iu=u["item_unit"], cu=u["calendar_unit"]))}</p>' for u in n["unit_ignored"]]
    for c in n["conflicting_rates"]:
        rates = " / ".join(_num(_dec(Fraction(x)), lang) for x in c["effective_calendar_per_item"])         # R03-43 xc: the language's decimal mark (0,625 in French)
        o.append(f'<p class="una" role="note" data-conflicting-rates="{_e(",".join(c["items"]))}">{_e(t["rates"].format(name=nm, items=", ".join(c["items"]), ccy=c["currency"], rd=c["rate_date"] or t["undated"], rates=rates, cal=cal.get("currency")))}</p>')
    for a in n.get("account_currency_not_converted") or []:                     # R03-43 xf1
        o.append(f'<p class="una" role="note" data-account-currency-not-converted="{_e(a["account"])}" data-code="{_e(a["code"])}" data-valid-answer="unknown">'
                 f'{_e(t["acct"].format(name=nm, acct=a["account"], ac=a["account_currency"], ccy=a["calendar_currency"], amount=_num(a["opening"], lang) if a["opening"] is not None else "—"))}</p>')
    return "".join(o)


def input_notes_lines(body: dict, lang: str, *, name: str | None = None) -> list:
    """R03-43 xf3 (IR43-S3-06): the read-time input notes as plain text (same wording as input_notes_html, code first), for surfaces that are
    not HTML (the workbook's dated-answer sheet). Empty for a calendar without notes. Read-only."""
    from fractions import Fraction
    n = input_notes(body); Lg = _L(lang); t = IN[Lg]; cal = engine_cal(body); nm = name or str(cal.get("schema") or "")
    o = [f'ITEM_UNIT_CONTRADICTS_CALENDAR — {t["unit"].format(name=nm, item=u["item"], iu=u["item_unit"], cu=u["calendar_unit"])}' for u in n["unit_ignored"]]
    for c in n["conflicting_rates"]:
        rates = " / ".join(_num(_dec(Fraction(x)), lang) for x in c["effective_calendar_per_item"])
        o.append(f'FX_RATE_CONFLICT_SAME_DATE — {t["rates"].format(name=nm, items=", ".join(c["items"]), ccy=c["currency"], rd=c["rate_date"] or t["undated"], rates=rates, cal=cal.get("currency"))}')
    for a in n.get("account_currency_not_converted") or []:
        o.append(f'{a["code"]} — {t["acct"].format(name=nm, acct=a["account"], ac=a["account_currency"], ccy=a["calendar_currency"], amount=_num(a["opening"], lang) if a["opening"] is not None else "—")}')
    return o


def note_html(body: dict, lang: str, *, name: str | None = None, href: str | None = None) -> str:
    """A compact disclosure for any page that shows this calendar's result; empty for every other calendar.
    R03-42 lead: followed by the read-time input notes (WA-D4/WA-D5) for any calendar that has them."""
    try:
        extra = input_notes_html(body, lang, name=name)
    except Exception:                                                         # noqa: BLE001 — a note must never stop a page; the calendar's own refusals still apply
        extra = ""
    s = summary(body)
    if s is None:
        return extra
    Lg = _L(lang); f = T[Lg]["note" if s["changed"] else "same"]
    txt = f.format(name=name or s["schema"], items=", ".join(s["items"]), ic="/".join(c for c in s["item_currencies"] if c) or "?", ccy=s["calendar_currency"], schema=s["schema"],
                   cur=reading(s["current"], lang), old=reading(s["before_r03_38"], lang))
    link = f' <a href="{_e(href)}">{_e(T[Lg]["open"])}</a>' if href else ""
    return (f'<p class="una" role="note" data-quotation-not-declared="{_e(",".join(s["items"]))}" data-quotation-current="{_e(_key(s["current"]))}" '
            f'data-quotation-history-value="{_e(_key(s["before_r03_38"]))}" data-valid-answer="false" data-writer="{WRITER_NOT_RECORDED}">{_e(txt)}{link}</p>') + extra


def stored_vs_now(stored: dict | None, body: dict | None) -> dict:
    """A checkpoint's STORED result for one calendar against the CURRENT computation of the same pinned version, and, for an undeclared
    quotation, which reading the stored value equals. The writer of the stored value stays NOT_RECORDED."""
    stored = stored or {}
    out = {"stored": {k: stored.get(k) for k in ("status", "slack", "first_failure", "end_total", "aggregate_end", "result_digest", "reason") if k in stored},
           "writer": WRITER_NOT_RECORDED, "now": None, "differs": None, "quotation": None, "stored_equals": None}
    if body is None:
        return out
    cal = engine_cal(body)
    try:
        r = PC.run(cal); w = r["worst"]
        out["now"] = {"status": r["status"], "slack": w["slack"], "first_failure": w["first_failure"], "end_total": w["end_total"], "aggregate_end": w["aggregate_end"], "result_digest": r["result"]["result_digest"]}
    except Exception as exc:                                                  # noqa: BLE001 — a refusal is a reading too; it is shown, never hidden
        out["now"] = {"status": "NOT_EVALUATED", "refused": getattr(exc, "code", type(exc).__name__)}
    key = lambda x: ((x or {}).get("status"), (x or {}).get("slack"))                  # noqa: E731
    out["differs"] = key(out["stored"]) != key(out["now"]) if stored else None
    s = summary(body)
    if s is not None:
        out["quotation"] = s
        if stored:
            out["stored_equals"] = ("CURRENT_READING" if key(out["stored"]) == key(s["current"]) else "BEFORE_R03_38_READING" if key(out["stored"]) == key(s["before_r03_38"]) else "NEITHER")
    return out


def stored_html(sid: str, sv: dict, lang: str, *, href: str | None = None, detail: str | None = None) -> str:
    """One checkpoint row: the stored value labelled as stored, the writer not recorded, and the current computation when it differs."""
    Lg = _L(lang); t = T[Lg]
    o = [f'<li data-result-basis="STORED_AT_CHECKPOINT" data-writer="{WRITER_NOT_RECORDED}" data-stored-result="{_e(_key(sv["stored"]))}" data-now-result="{_e(_key(sv["now"]))}" data-differs="{"1" if sv.get("differs") else "0"}">'
         f'<b>{_e(sid)}</b>\u2002{_e(t["stored"])}{_colon(lang)}{_e(detail if detail is not None else reading(sv["stored"], lang) if sv["stored"] else "—")}']
    if sv.get("differs"):
        o.append(f'<br><span class="una">{_e(t["now"])}{_colon(lang)}{_e(reading(sv["now"], lang))}. {_e(t["differs"])}</span>')
    if sv.get("stored_equals"):
        o.append(f'<br><span class="una" data-stored-equals="{_e(sv["stored_equals"])}">{_e(t["eq_old" if sv["stored_equals"] == "BEFORE_R03_38_READING" else "eq_cur" if sv["stored_equals"] == "CURRENT_READING" else "eq_none"])}</span>')
    if sv.get("differs") or sv.get("quotation"):
        o.append(f'<br><span class="mut">{_e(t["writer"])}</span>')
    if sv.get("quotation") and href:
        o.append(f' <a href="{_e(href)}">{_e(t["open"])}</a>')
    return "".join(o) + "</li>"


def compare_basis_html(row: dict, lang: str) -> str:
    """The explanation printed under a checkpoint-comparison row whose calendar version is the same on both sides."""
    if row.get("basis") != "SAME_CALENDAR_VERSION":
        return ""
    t = T[_L(lang)]; q = row.get("quotation_not_declared") or {}
    s = t["cmp"] + ((" " + t["cmp_q"].format(items=", ".join(q.get("items") or []), schema=q.get("schema"))) if q else "")
    return f'<p class="una" data-compare-basis="SAME_CALENDAR_VERSION" data-schedule="{_e(row.get("schedule"))}"{(" data-quotation-not-declared=" + chr(34) + _e(",".join(q.get("items") or [])) + chr(34)) if q else ""}>{_e(row.get("schedule"))}\u2002{_e(s)}</p>'


def package_html(items: list, lang: str) -> str:
    """The recipient's view of carried undeclared calendars (from verify3's quotation_not_declared)."""
    if not items:
        return ""
    t = T[_L(lang)]
    li = "".join(f'<li data-quotation-not-declared="{_e(",".join(r["items"]))}" data-quotation-current="{_e(_key(r["current"]))}" data-quotation-history-value="{_e(_key(r["before_r03_38"]))}" data-valid-answer="false">'
                 f'{_e(r["record"])} ({_e(r["schema"])}){_colon(lang)}{_e(t["cur_l"])}{_colon(lang)}{_e(reading(r["current"], lang))}. {_e(t["old_l"])}{_colon(lang)}<s>{_e(reading(r["before_r03_38"], lang))}</s></li>' for r in items)
    return f'<section data-package-quotation-not-declared="{len(items)}"><h2>{_e(t["pkg_h"])}</h2><p>{_e(t["pkg_lead"])}</p><ul class=c>{li}</ul></section>'


# ---------------------------------------------------------------- R03-43 xc (WA-D4, WA-D5): the read-time input notes follow the value
# into every surface that carries the calendar's result (export rows/page/JSON, package and recipient replay, checkpoint page and comparison),
# and the calendar page shows, per cross-currency item, the quoted direction and the rate actually used. Read-only: no answer, digest or saved
# format changes. Two OPTIONS the owner may adopt (never applied by default, never called by a save path): strict_findings (an item unit that
# contradicts the calendar's) and consistency_findings (two effective rates for one currency and rate date); see evidence_r0343_*/xc.
TOKENS = {"unit_ignored": "ITEM_UNIT_NOT_USED", "conflicting_rates": "FX_RATE_CONFLICT_SAME_DATE", "account_currency_not_converted": "ACCOUNT_CURRENCY_NOT_CONVERTED"}


def input_note_tokens(body: dict) -> dict:
    """{item id: [stable tokens]} for the items an input note names (export rows carry them in their transformation column)."""
    n = input_notes(body); out = {}
    for u in n["unit_ignored"]:
        out.setdefault(u["item"], []).append(TOKENS["unit_ignored"])
    for c in n["conflicting_rates"]:
        for i in c["items"]:
            if TOKENS["conflicting_rates"] not in out.get(i, []):
                out.setdefault(i, []).append(TOKENS["conflicting_rates"])
    if n.get("account_currency_not_converted"):                               # R03-43 xf1: every value of the calendar rests on the unconverted opening
        for i in engine_cal(body).get("items") or []:
            if isinstance(i, dict) and i.get("id") is not None:
                out.setdefault(i["id"], []).append(TOKENS["account_currency_not_converted"])
    return out


def input_notes_report(records: list) -> list:
    """For each carried SCHEDULE record with an input note: {record, unit_ignored, conflicting_rates} (machine-readable; empty list when none)."""
    out = []
    for r in records:
        if r.get("kind") == "SCHEDULE" and isinstance(r.get("body"), dict):
            try:
                n = input_notes(r["body"])
            except Exception:                                                     # noqa: BLE001 — a note never stops a reader; the calendar's own refusal stays
                continue
            if any(n.values()):
                out.append(dict(n, record=f'{r.get("id")}@{r.get("revision")}'))
    return out


IN_PKG = {"en": {"h": "Carried calendars with an input the calculation does not use as written", "lead": "Each note names the item; the replay below calculates exactly as the sender's version did."},
          "fr": {"h": "Calendriers transmis dont une donnée n’est pas utilisée telle qu’elle est écrite", "lead": "Chaque note nomme l’élément ; le rejeu ci-dessous calcule exactement comme la version de l’expéditeur."}}


def input_notes_package_html(items: list, bodies: dict | None, lang: str) -> str:
    """The recipient's view of carried input notes (from verify3's input_notes); `bodies` maps record -> body when the page has them."""
    if not items:
        return ""
    t = IN_PKG[_L(lang)]; li = []
    for r in items:
        b = (bodies or {}).get(r["record"])
        txt = input_notes_html(b, lang, name=r["record"]) if b else ""
        if not txt:
            parts = [f'{u["item"]} ({u["item_unit"]} / {u["calendar_unit"]})' for u in r.get("unit_ignored") or []] + [f'{",".join(c["items"])} ({c["currency"]} {c.get("rate_date") or ""})' for c in r.get("conflicting_rates") or []] + [f'{a["account"]} ({a["account_currency"]} / {a["calendar_currency"]}: {a["code"]})' for a in r.get("account_currency_not_converted") or []]
            txt = _e(f'{r["record"]}{_colon(lang)}' + "; ".join(parts))
        li.append(f'<li data-input-notes="{_e(r["record"])}">{txt}</li>')
    return f'<section data-package-input-notes="{len(items)}"><h2>{_e(t["h"])}</h2><p>{_e(t["lead"])}</p><ul class=c>{"".join(li)}</ul></section>'


CONV_T = {"en": {"h": "Currency conversion per item", "item": "Item", "amount": "Amount as written", "rate": "Stated rate", "dir": "Quoted as", "rd": "Rate date", "eff": "Rate used ({cal} per item currency)", "conv": "Converted ({cal})",
                 "to_per_from": "{cal} per {ic} (multiplied)", "from_per_to": "{ic} per {cal} (divided)", "missing": "not stated (read as {cal} per {ic}, multiplied: recorded rule)", "unknown": "unknown word «{w}» (no answer)"},
          "fr": {"h": "Conversion de devise par élément", "item": "Élément", "amount": "Montant tel qu’écrit", "rate": "Taux indiqué", "dir": "Sens de cotation", "rd": "Date du taux", "eff": "Taux utilisé ({cal} par devise de l’élément)", "conv": "Converti ({cal})",
                 "to_per_from": "{cal} par {ic} (multiplié)", "from_per_to": "{ic} par {cal} (divisé)", "missing": "non indiqué (lu comme {cal} par {ic}, multiplié : règle enregistrée)", "unknown": "mot inconnu « {w} » (aucune réponse)"}}


def conversions(body: dict) -> list:
    """Per cross-currency item: the amount as written, the stated rate and quotation, the rate date, the effective rate actually used (calendar
    currency per item currency, exact) and the converted amount the engine used (None when the calendar gives no answer)."""
    from fractions import Fraction
    cal = engine_cal(body); ccy = cal.get("currency"); out = []
    run = None
    try:
        run = PC.run(cal); used = {}
        for ev in run["expansion"]["events"]:
            used.setdefault(ev.get("instance_of") or ev["id"], ev["amount"])
    except Exception:                                                         # noqa: BLE001 — the calendar's own refusal is shown elsewhere
        used = {}
    if PC.converts_openings(cal):                                              # R03-48 wf (/4): each converted account opening, beside the answer
        lgo = {}
        try:
            lgo = {a["key"]: a["opening"] for a in run["ledger"]["accounts"]}
        except Exception:                                                     # noqa: BLE001 — the calendar's own refusal is shown elsewhere
            pass
        for a in PC.foreign_accounts(cal):
            f = a.get("opening_fx") if isinstance(a.get("opening_fx"), dict) else {}; conv = f.get("convention"); eff = None
            try:
                r = Fraction(str(f.get("rate")))
                if r > 0 and conv in PC.FX_CONVENTIONS:
                    eff = _dec(r if conv == PC.FX_CONVENTIONS[0] else 1 / r)
            except (ValueError, ZeroDivisionError):
                pass
            out.append({"item": a.get("key"), "kind": "opening", "amount": str(a.get("opening")), "currency": a.get("currency"), "rate": None if f.get("rate") is None else str(f.get("rate")),
                        "quoted": conv if conv in PC.FX_CONVENTIONS else ("NOT_STATED" if conv is None else "UNKNOWN_WORD"), "word": conv, "rate_date": f.get("rate_date"),
                        "effective_calendar_per_item": eff, "converted": None if lgo.get(a.get("key")) is None else str(lgo[a.get("key")])})
    for i in cal.get("items") or []:
        if not isinstance(i, dict) or (i.get("currency") or ccy) == ccy or not isinstance(i.get("fx"), dict):
            continue
        f = i["fx"]; conv = f.get("convention"); eff = None
        try:
            r = Fraction(str(f.get("rate")))
            if r > 0 and conv in (None, *PC.FX_CONVENTIONS):
                eff = _dec(r if conv in (None, PC.FX_CONVENTIONS[0]) else 1 / r)
        except (ValueError, ZeroDivisionError):
            pass
        out.append({"item": i.get("id"), "amount": str(i.get("amount")), "currency": i.get("currency"), "rate": None if f.get("rate") is None else str(f.get("rate")),
                    "quoted": conv if conv in PC.FX_CONVENTIONS else ("NOT_STATED" if conv is None else "UNKNOWN_WORD"), "word": conv, "rate_date": f.get("rate_date"),
                    "effective_calendar_per_item": eff, "converted": None if used.get(i.get("id")) is None else str(used[i.get("id")])})
    return out


def conversions_html(body: dict, lang: str) -> str:
    rows = conversions(body)
    if not rows:
        return ""
    t = CONV_T[_L(lang)]; cal = engine_cal(body).get("currency")
    def q(r):
        if r["quoted"] in PC.FX_CONVENTIONS:
            return t[r["quoted"]].format(cal=cal, ic=r["currency"])
        return t["missing"].format(cal=cal, ic=r["currency"]) if r["quoted"] == "NOT_STATED" else t["unknown"].format(w=r["word"])
    head = "".join(f'<th scope="col">{_e(t[k].format(cal=cal))}</th>' for k in ("item", "amount", "rate", "dir", "rd", "eff", "conv"))
    op_ = {"en": " (account opening)", "fr": " (ouverture du compte)"}[_L(lang)]          # R03-48 wf: a converted /4 opening is labelled as such
    body_ = "".join(f'<tr data-fx-item="{_e(r["item"])}" data-fx-quoted="{_e(r["quoted"])}" data-fx-effective="{_e(r["effective_calendar_per_item"] or "")}" data-fx-kind="{_e(r.get("kind") or "item")}"><th scope="row">{_e(r["item"])}{_e(op_ if r.get("kind") == "opening" else "")}</th>'
                    f'<td>{_e(_num(r["amount"], lang))} {_e(r["currency"])}</td><td>{_e(_num(r["rate"], lang) if r["rate"] else "—")}</td><td>{_e(q(r))}</td><td>{_e(r["rate_date"] or "—")}</td>'
                    f'<td>{_e(_num(r["effective_calendar_per_item"], lang) if r["effective_calendar_per_item"] else "—")}</td><td>{_e(_num(r["converted"], lang) if r["converted"] else "—")}</td></tr>' for r in rows)
    return f'<section data-fx-conversions="{len(rows)}"><h3>{_e(t["h"])}</h3><div class="tw" role="region" aria-label="{_e(t["h"])}" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body_}</tbody></table></div></section>'


def strict_findings(body: dict) -> list:
    """OPTION (owner decision; not applied by any save or open path): what a strict validation of item units would refuse. An item 'unit' that
    equals the calendar's unit is consistent and passes; one that differs is refused (the format has no per-item unit)."""
    return [{"code": "ITEM_UNIT_CONTRADICTS_CALENDAR", **u} for u in input_notes(body)["unit_ignored"]]


def consistency_findings(body: dict) -> list:
    """OPTION (owner decision; not applied by default): what a cross-item rate consistency rule would refuse: two or more items converting the
    same currency for the same rate date at different EFFECTIVE rates. A reciprocal pair stating the same rate both ways and distinct rate dates
    pass. A sensitivity or recovery run that changes amounts or dates keeps the rates, so it cannot remove a conflict this reports."""
    return [{"code": "FX_RATE_CONFLICT_SAME_DATE", **c} for c in input_notes(body)["conflicting_rates"]]


# ---------------------------------------------------------------- R03-48 wf round 2 (WA-D4, WA-D5; owner choice FX-D4-D5 stays open)
STRICT_SCHEMA = "yuclaw.calendar-fx-strict-reading/1"


def strict_reading(body: dict) -> dict:
    """Both treatments of the same calendar, side by side, read only: TODAY (every build accepts it; the notes above are shown) and the
    STRICT option (b) of FX-D4-D5 (a NEW save would be refused for each listed finding). Nothing is applied to any save or open path; saved
    records are never re-judged."""
    f = strict_findings(body) + consistency_findings(body)
    return {"schema": STRICT_SCHEMA, "today": "ACCEPTED_WITH_NOTES" if f else "ACCEPTED", "strict_option": "WOULD_REFUSE_NEW_SAVE" if f else "WOULD_ACCEPT", "findings": f}


def require_strict(body: dict) -> None:
    """For an explicit opt-in caller only (no save path calls it by default): the typed refusal the strict option would give."""
    from v9.delta.contracts import DeltaRefusal
    f = strict_reading(body)["findings"]
    if f:
        raise DeltaRefusal("CALENDAR_FX_STRICT", "; ".join(f'{x["code"]} {x.get("item") or ",".join(x.get("items") or [])}' for x in f))


SR = {"en": {"h": "Owner choice FX-D4-D5: the same calendar under the stricter rule", "acc": "Today this calendar is accepted; the notes above say what is not used as a reader may expect.",
             "ref": "Under the stricter option (refuse NEW saves only), a new calendar with these inputs would be refused: {x}. Saved calendars are never re-judged. Nothing here is applied.",
             "ok": "Under the stricter option this calendar would also be accepted.", "ITEM_UNIT_CONTRADICTS_CALENDAR": "item {item} states unit {item_unit}, the calendar is in {calendar_unit}",
             "FX_RATE_CONFLICT_SAME_DATE": "{items} convert {currency} on {rate_date} at different rates"},
      "fr": {"h": "Choix du propriétaire FX-D4-D5 : le même calendrier selon la règle plus stricte", "acc": "Aujourd’hui ce calendrier est accepté ; les notes ci-dessus indiquent ce qui n’est pas utilisé comme un lecteur pourrait s’y attendre.",
             "ref": "Selon l’option plus stricte (refuser seulement les NOUVEAUX enregistrements), un nouveau calendrier avec ces données serait refusé : {x}. Les calendriers enregistrés ne sont jamais rejugés. Rien ici n’est appliqué.",
             "ok": "Selon l’option plus stricte, ce calendrier serait aussi accepté.", "ITEM_UNIT_CONTRADICTS_CALENDAR": "l’élément {item} indique l’unité {item_unit}, le calendrier est en {calendar_unit}",
             "FX_RATE_CONFLICT_SAME_DATE": "{items} convertissent {currency} le {rate_date} à des taux différents"}}


def strict_html(body: dict, lang: str) -> str:
    sr = strict_reading(body)
    if not sr["findings"]:
        return ""
    t = SR["fr" if lang == "fr" else "en"]
    x = "; ".join(t[f["code"]].format(**{k: (", ".join(v) if isinstance(v, list) else (v if v is not None else "—")) for k, v in f.items()}) for f in sr["findings"])
    return (f'<details data-fx-strict="{_e(sr["strict_option"])}"><summary>{_e(t["h"])}</summary><p>{_e(t["acc"])}</p><p>{_e(t["ref"].format(x=x))}</p></details>')


from v9.delta import frtypo as _frtypo_sr  # noqa: E402
_frtypo_sr.fr_tables(SR)
