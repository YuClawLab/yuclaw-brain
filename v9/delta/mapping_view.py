"""Explicit mapping of a relocated template-1 copy (R03-11 W9). The user confirms each logical input's target cell; the page never
infers meaning from a label. A saved mapping is a draft contract, never an approval; a real copy still needs preview and confirm."""
from __future__ import annotations

import json

from v9.delta import desk as K, research as R, thesis_view as TV, workbook_view as WV, xlupdate as X
from v9.delta.contracts import DeltaRefusal

M = {"en": {"title": "Map a relocated workbook", "lead": "Your supported template workbook moved its input table. Confirm which cell holds each named input. A matching label alone is never enough; nothing is written by saving this.", "logical": "Input", "target": "Cell (Sheet!A1)", "metric": "Metric", "period": "Period", "kind": "Type", "rows": "Period rows (start, end, measure)", "check": "Check this mapping", "save": "Save as a draft mapping", "ok": "This mapping is consistent with the template, the thesis and the workbook.", "refused": "Cannot use this mapping", "saved": "Draft mapping", "preview": "Preview the copy (nothing is written until you confirm)", "flow": "flow", "meta": "metadata", "name": "Workbook", "orig": "The original workbook is never changed.", "back": "Back to workbook"},
     "fr": {"title": "Cartographier un classeur déplacé", "lead": "Le tableau d'entrée de votre classeur modèle a été déplacé. Confirmez quelle cellule contient chaque donnée nommée. Un libellé identique ne suffit jamais ; enregistrer n'écrit rien.", "logical": "Donnée", "target": "Cellule (Feuille!A1)", "metric": "Mesure", "period": "Période", "kind": "Type", "rows": "Lignes de période (début, fin, mesure)", "check": "Vérifier cette carte", "save": "Enregistrer comme carte de brouillon", "ok": "Cette carte est cohérente avec le modèle, la thèse et le classeur.", "refused": "Impossible d'utiliser cette carte", "saved": "Carte de brouillon", "preview": "Prévisualiser la copie (rien n'est écrit avant votre confirmation)", "flow": "flux", "meta": "métadonnée", "name": "Classeur", "orig": "Le classeur original n'est jamais modifié.", "back": "Retour au classeur"}}


def m(k, lang):
    return M["fr" if lang == "fr" else "en"][k]


def _ctx(desk, tkr, q):
    tid = q.get("tid", [""])[0]
    if tid not in TV.theses_for(desk, tkr):
        raise DeltaRefusal("DESK", "no such thesis for this company")
    name = WV._safe(q.get("wb", [""])[0]); data = WV.read_inbox(desk, name); st = TV.store_for(desk); rec = st.get(tid); spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    return tid, name, data, spec, case


def from_form(data, spec, case, name, fields: dict, rows: dict) -> dict:
    """Build a mapping body from the user's confirmed targets. Slot and period come from the template's logical name, never the page."""
    f2 = {}
    for n, tgt in fields.items():
        if n.startswith("IN_"):
            slot, per = n.split("_")[1], n.split("_", 2)[2]; f2[n] = {"target": tgt, "metric": slot, "period": per, "flow_or_balance": "flow", "scenario": "selected thesis inputs"}
        else:
            f2[n] = {"target": tgt, "metric": "META", "period": None, "flow_or_balance": "metadata", "scenario": "selected thesis inputs"}
    m_ = {"schema": X.MAPPING_SCHEMA, "template_id": X.TEMPLATE_ID, "workbook_sha256": X._sha(data), "filename": name, "entity": spec["entity"], "currency": spec["currency"], "unit": spec["unit"], "fields": f2, "period_rows": rows}
    m_["mapping_digest"] = X.mapping_digest(m_)
    return m_


def _row_defaults(wbcells, decl_periods):
    return {}


def v_map(desk, lang, tkr, q, csrf=None) -> bytes:
    e = K.esc; o = [f'<p class="banner">{e(m("lead", lang))}</p>', f'<p class="mut">{e(m("orig", lang))}</p>']
    try:
        tid, name, data, spec, case = _ctx(desk, tkr, q); nt = X.name_targets(data)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, m("title", lang), "thesis", f'{K.refusal_html(exc, lang)}', {}, tkr), exc)
    fields = {n: (q.get(f"m_{n}", [None])[0] if q.get(f"m_{n}", [None])[0] is not None else (nt["fields"].get(n) or "")) for n in nt["fields"]}
    rows = {}
    for r_ in nt.get("period_identity", {}).get("periods", []) if nt.get("period_identity") else []:
        rows[r_["key"]] = {fld: (q.get(f"r_{r_['key']}_{fld}", [""])[0] or "") for fld in ("start", "end", "measure")}
    mid = q.get("mapping", [""])[0]
    if mid:
        try:
            saved = R.ResearchStore(desk.root).get(mid)
            o.append(f'<p class="flash" role="status">{e(m("saved", lang))} {e(mid)} r{e(saved["revision"])}</p>'); fields = {n: f["target"] for n, f in saved["body"]["mapping"]["fields"].items()}; rows = saved["body"]["mapping"].get("period_rows", {})
        except DeltaRefusal as exc:
            o.append(f'{K.refusal_html(exc, lang)}')
    built = from_form(data, spec, case, name, fields, rows); status_html = ""
    try:
        X.validate_mapping(data, spec, case, name, built); status_html = f'<p class="flash" role="status"><strong>{e(m("ok", lang))}</strong></p>'; ok = True
    except DeltaRefusal as exc:
        status_html = f'<p class="flash" role="alert"><strong>{e(m("refused", lang))}</strong>{_frtypo.colon(lang)} {e(K.refusal_plain(exc, lang))}</p>'; ok = False
    o.append(status_html); hid = f'<input type="hidden" name="company" value="{K.esc_exact(tkr)}"><input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="wb" value="{K.esc_exact(name)}">'
    rowf = "".join(f'<tr><td>{e(n)}</td><td><label for="m_{e(n)}" class="mut">{e(m("target", lang))}</label><br><input id="m_{e(n)}" name="m_{e(n)}" value="{K.esc_exact(fields.get(n, ""))}" size="28"></td></tr>' for n in nt["fields"])
    prows = "".join(f'<tr><td>{e(k)}</td>' + "".join(f'<td><input aria-label="{e(k)} {f_}" name="r_{e(k)}_{f_}" value="{K.esc_exact(rows.get(k, {}).get(f_, ""))}" size="20"></td>' for f_ in ("start", "end", "measure")) + "</tr>" for k in rows)
    o.append(f'<form method="get" action="/workbook/map">{hid}<input type="hidden" name="lang" value="{K.esc_exact(lang)}"><table><thead><tr><th>{e(m("logical", lang))}</th><th>{e(m("target", lang))}</th></tr></thead><tbody>{rowf}</tbody></table><h3>{e(m("rows", lang))}</h3><table><tbody>{prows}</tbody></table><p><button>{e(m("check", lang))}</button></p></form>')
    if ok and csrf:
        allh = hid + "".join(f'<input type="hidden" name="m_{e(n)}" value="{K.esc_exact(v)}">' for n, v in fields.items()) + "".join(f'<input type="hidden" name="r_{e(k)}_{f_}" value="{K.esc_exact(rows.get(k, {}).get(f_, ""))}">' for k in rows for f_ in ("start", "end", "measure"))
        o.append(f'<form method="post" action="/workbook/map/save?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{allh}<p><button>{e(m("save", lang))}</button></p></form>')
    if mid and ok and csrf:
        o.append(f'<form method="post" action="/workbook/preview?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="company" value="{K.esc_exact(tkr)}"><input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="wb" value="{K.esc_exact(name)}"><input type="hidden" name="mapping" value="{K.esc_exact(mid)}"><p><button>{e(m("preview", lang))}</button></p></form>')
    o.append(f'<p><a href="{e(K.href("/workbook", lang, {"company": tkr, "tid": tid, "wb": name}))}">{e(m("back", lang))}</a></p>')
    return K.shell(lang, m("title", lang), "thesis", "".join(o), {"company": tkr, "tid": tid, "wb": name}, tkr)


def save_post(desk, form) -> dict:
    tkr = (form.get("company") or "").strip().upper(); q = {"tid": [form.get("tid", "")], "wb": [form.get("wb", "")]}; tid, name, data, spec, case = _ctx(desk, tkr, q); nt = X.name_targets(data)
    fields = {n: (form.get(f"m_{n}") or "").strip() for n in nt["fields"]}; rows = {r_["key"]: {f_: (form.get(f"r_{r_['key']}_{f_}") or "").strip() for f_ in ("start", "end", "measure")} for r_ in nt.get("period_identity", {}).get("periods", [])} if nt.get("period_identity") else {}
    body = from_form(data, spec, case, name, fields, rows); X.validate_mapping(data, spec, case, name, body)
    prev = R.ResearchStore(desk.root).records("WB_MAPPING"); same = [r for r in prev if r["body"]["mapping"]["workbook_sha256"] == body["workbook_sha256"]]
    return R.ResearchStore(desk.root).save("WB_MAPPING", {"mapping": body, "company": tkr, "thesis_id": tid, "note": "draft contract; never an approval"}, parent=same[-1] if same else None, name=f"mapping {name}")

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(M)
