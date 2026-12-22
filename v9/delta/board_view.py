"""Comparison board page (R03-11 W6): up to four pinned drafts side by side; comparable differences as numbers, incompatible
scopes as a named reason. EN/FR, no script, escaped. Building a board from choices writes nothing; only Save and notes post."""
from __future__ import annotations

import json
import re

from v9.delta import board as BD, desk as K, research as R, review_ws as RW, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Comparison board", "q": "Can I keep several plausible readings side by side and return tomorrow without losing which versions I compared?", "banner": "Draft research. A board is not a recommendation or an approved model; saving or viewing accepts no financial fact.", "none": "No board saved yet.", "list": "Saved boards", "new": "New board", "col": "Draft", "name": "Name", "pick": "Draft (record and version)", "reading": "Recorded reading (optional)", "nosel": "the record's own inputs", "go": "Preview board", "save": "Save this board (pins every version)", "cutoff": "Information cutoff", "hor": "Horizon", "pol": "Policy", "unit": "Unit", "res": "Result", "first": "First unmet payment", "tight": "Tightest margin", "end": "End margin", "status_h": "Result", "prov": "Provenance", "rev": "pending owner review", "ver": "Record", "cmp": "Comparisons (against the first column)", "pair": "Pair", "basis": "Common basis", "yes": "yes", "no": "no", "delta": "Margin difference", "why": "Why no arithmetic", "kind": "What differs", "shared": "Shared and different evidence", "same": "Same documents", "ind": "Documents only in some columns", "input": "Input changed", "repro": "Reopened: identical versions and results.", "notrepro": "Reopened: differs from when saved.", "miss": "Pinned draft unavailable", "rb": "Rebase preview", "rbh": "Is there anything newer?", "current": "current", "newer": "newer draft available", "incomp": "becomes incompatible", "qa": "questions added", "qr": "questions removed", "sel_gone": "selection no longer available", "rb_do": "Create a new board revision on the latest drafts", "notes": "Draft notes", "add": "Add a note", "target": "About", "txt": "Note", "isnote": "Plain text; a research note, not evidence.", "dl": "Download (JSON)", "ids": "Technical details", "orderdep": "Order dependent", "ORDER_INDEPENDENT": "same in both orders", "ORDER_DEPENDENT": "depends on the order", "NO_COMPUTATIONAL_CHANGE": "no engine input differs", "bridge": "Bridge", "NEW_DISCLOSURE": "newer information", "CORRECTION": "correction at the same cutoff", "METHOD_EXTENSION": "method extension", "ASSUMPTION_OR_POLICY": "assumption or policy", "PRESENTATION_ONLY": "presentation only", "HORIZON_OR_CONDITION": "horizon or condition differs", "UNSUPPORTED": "not comparable", "column_note": "column", "not_a": "Not a portfolio recommendation or an approved model."},
     "fr": {"title": "Tableau de comparaison", "q": "Puis-je garder plusieurs lectures plausibles côte à côte et revenir demain sans perdre les versions comparées ?", "banner": "Recherche en brouillon. Un tableau n'est ni une recommandation ni un modèle approuvé ; l'enregistrer ou le consulter n'accepte aucun fait financier.", "none": "Aucun tableau enregistré.", "list": "Tableaux enregistrés", "new": "Nouveau tableau", "col": "Brouillon", "name": "Nom", "pick": "Brouillon (dossier et version)", "reading": "Lecture enregistrée (facultatif)", "nosel": "les données du dossier", "go": "Prévisualiser le tableau", "save": "Enregistrer ce tableau (épingle chaque version)", "cutoff": "Date limite d'information", "hor": "Horizon", "pol": "Politique", "unit": "Unité", "res": "Résultat", "first": "Premier paiement non couvert", "tight": "Marge la plus serrée", "end": "Marge finale", "status_h": "Résultat", "prov": "Provenance", "rev": "en attente de revue du propriétaire", "ver": "Dossier", "cmp": "Comparaisons (par rapport à la première colonne)", "pair": "Paire", "basis": "Base commune", "yes": "oui", "no": "non", "delta": "Écart de marge", "why": "Pourquoi aucune arithmétique", "kind": "Ce qui diffère", "shared": "Preuves partagées et différentes", "same": "Mêmes documents", "ind": "Documents présents seulement dans certaines colonnes", "input": "Donnée modifiée", "repro": "Rouvert : versions et résultats identiques.", "notrepro": "Rouvert : diffère de l'enregistrement.", "miss": "Brouillon épinglé indisponible", "rb": "Aperçu du rebasage", "rbh": "Y a-t-il plus récent ?", "current": "à jour", "newer": "brouillon plus récent disponible", "incomp": "devient incompatible", "qa": "questions ajoutées", "qr": "questions retirées", "sel_gone": "sélection non disponible", "rb_do": "Créer une nouvelle révision du tableau sur les derniers brouillons", "notes": "Notes de brouillon", "add": "Ajouter une note", "target": "À propos de", "txt": "Note", "isnote": "Texte simple ; une note de recherche, pas une preuve.", "dl": "Télécharger (JSON)", "ids": "Détails techniques", "orderdep": "Dépend de l'ordre", "ORDER_INDEPENDENT": "identique dans les deux ordres", "ORDER_DEPENDENT": "dépend de l'ordre", "NO_COMPUTATIONAL_CHANGE": "aucune donnée du moteur ne diffère", "bridge": "Pont", "NEW_DISCLOSURE": "information plus récente", "CORRECTION": "correction à la même date limite", "METHOD_EXTENSION": "extension de méthode", "ASSUMPTION_OR_POLICY": "hypothèse ou politique", "PRESENTATION_ONLY": "présentation seulement", "HORIZON_OR_CONDITION": "horizon ou condition différent", "UNSUPPORTED": "non comparable", "column_note": "colonne", "not_a": "Ni une recommandation de portefeuille ni un modèle approuvé."}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


POLICY_L = {"NO_NEW_FINANCING_INFLOWS": ("No new financing inflows", "Aucun nouvel apport de financement")}    # R03-52 xj (R0352-XJ-NAMES-02)


BLOCK_FR = {"template": "modèle de question", "operator": "comparaison", "threshold": "seuil", "financing_policy": "politique de financement", "currency": "devise",
            "unit": "unité", "entity": "société", "scenario": "scénario", "from": "depuis", "through": "jusqu’à", "calculation contract": "contrat de calcul",
            "opening balance date": "date du solde d’ouverture", "period keys": "clés de période", "columns": "colonnes"}
_BLOCK_PART = {"start": "début", "end": "fin", "measure": "mesure", "label": "libellé"}


def block_text(s, lang) -> str:
    """R03-52 xj (R0352-XJ-FRTXT-01): a 'not on a common basis' reason from bridge/xlupdate ('currency: 'CAD' → 'USD'') with its label in
    French on French pages; the compared values keep their bytes. English and unknown forms are shown as they are."""
    s = str(s)
    if lang != "fr":
        return s
    if s == "one side has dated intervals, the other does not":
        return "un côté a des intervalles datés, l’autre non"
    m = re.match(r"^(calculation contract|opening balance date|[a-z_]+): (.*)$", s) or re.match(r"^(period keys|columns) (.*)$", s)
    if m and m[1] in BLOCK_FR:
        return f"{BLOCK_FR[m[1]]}\u00a0: {m[2]}"
    m = re.match(r"^(\S+) (start|end|measure|label): (.*)$", s)
    if m:
        return f"{m[1]} {_BLOCK_PART[m[2]]}\u00a0: {m[3]}"
    return s


def policy_label(k, lang) -> str:
    return POLICY_L[k][1 if lang == "fr" else 0] if k in POLICY_L else k


def _refs(q):
    out = []
    for i in range(1, BD.MAX_COLUMNS + 1):
        ref = (q.get(f"c{i}", [""])[0] or "").strip()
        if not ref:
            continue
        m = re.fullmatch(r"(.+)\.v(\d+)", ref)
        if not m:
            raise DeltaRefusal("BOARD_COLUMN", f"column {i}: choose a record and version")
        sel = {}
        s_ = (q.get(f"c{i}r", [""])[0] or "").strip()
        if s_:
            u, _, idx = s_.partition(":"); sel[u] = int(idx)
        out.append({"thesis_id": m.group(1), "version": int(m.group(2)), "selection": sel, "name": (q.get(f"c{i}n", [""])[0] or "").strip() or f"{m.group(1)} v{m.group(2)}" + (f" ({s_})" if s_ else "")})
    return out


def _options(desk):
    st = TV.store_for(desk); out = []
    for tid in st.ids():
        for r in [x_ for x_ in st.records() if x_["thesis_id"] == tid][-4:]:
            out.append((f'{tid}.v{r["version"]}', f'{r["spec"]["entity"]} · {tid} v{r["version"]}'))
    return out


def _reading_opts(desk, ref):
    m = re.fullmatch(r"(.+)\.v(\d+)", ref or "")
    if not m:
        return []
    try:
        spec = TV.store_for(desk).get(m.group(1), int(m.group(2)))["spec"]
    except DeltaRefusal:
        return []
    return [(f'{u["id"]}:{i}', f'{u["id"]}: {c["label"]["en"] if isinstance(c["label"], dict) else c["label"]}') for u in spec.get("unknowns", []) for i, c in enumerate(u.get("candidates", []))]


def _form(desk, lang, q) -> str:
    e = K.esc; opts = _options(desk); rows = []
    for i in range(1, BD.MAX_COLUMNS + 1):
        cur = (q.get(f"c{i}", [""])[0] or "").strip(); crd = (q.get(f"c{i}r", [""])[0] or "").strip(); cn = (q.get(f"c{i}n", [""])[0] or "").strip()
        sel1 = f'<select id="c{i}" name="c{i}"><option value="">—</option>' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(l)}</option>' for v, l in opts) + "</select>"
        ropts = _reading_opts(desk, cur)
        sel2 = f'<select id="c{i}r" name="c{i}r"><option value="">{e(x("nosel", lang))}</option>' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == crd else ""}>{e(l)}</option>' for v, l in ropts) + "</select>"
        rows.append(f'<fieldset><legend>{e(x("col", lang))} {i}</legend><p><label for="c{i}">{e(x("pick", lang))}</label><br>{sel1}</p><p><label for="c{i}r">{e(x("reading", lang))}</label><br>{sel2}</p><p><label for="c{i}n">{e(x("name", lang))}</label><br><input id="c{i}n" name="c{i}n" value="{K.esc_exact(cn)}" size="40" maxlength="120"></p></fieldset>')
    return f'<h2>{e(x("new", lang))}</h2>{K.prg_open("/review/board", lang)}<input type="hidden" name="lang" value="{K.esc_exact(lang)}">' + "".join(rows) + f'<p><button>{e(x("go", lang))}</button></p></form>'


def _table(desk, lang, body, *, saved=None, csrf=None, q=None):
    e = K.esc; cols = body["columns"]; o = []
    head = [""] + [c["name"] for c in cols]
    rows = [[e(x("ver", lang))] + [e(f'{c["thesis_id"]} v{c["version"]}' + (f' · {c["selection"]}' if c["selection"] else "")) for c in cols],
            [e(x("cutoff", lang))] + [e(c["cutoff"][:19]) for c in cols], [e(x("hor", lang))] + [e(f'{c["horizon"][0]}–{c["horizon"][1]}') for c in cols], [e(x("pol", lang))] + [e(policy_label(c["policy"], lang)) for c in cols], [e(x("unit", lang))] + [e(c["unit"]) for c in cols],
            [e(x("status_h", lang))] + [e(TV.x(c["result"]["status"], lang)) for c in cols], [e(x("first", lang))] + [e(_pt(c["result"]["first_unmet"], lang)) for c in cols], [e(x("tight", lang))] + [e(TV._n((c["result"]["tightest"] or {}).get("margin"), lang)) for c in cols], [e(x("end", lang))] + [e(TV._n((c["result"]["terminal"] or {}).get("margin"), lang)) for c in cols],
            [e(x("prov", lang))] + [e(x("rev", lang)) for c in cols]]
    o.append(K.table(x("title", lang), head, rows, numeric_from=9))
    pr = []
    for p in body["pairs"]:
        br = p.get("bridge") or {}
        if p["comparable"]:
            delta = TV._n(p["margin_delta"], lang) if p["margin_delta"] is not None else "—"
            why = x(br["status"], lang) if br.get("status") in X["en"] else (br.get("status") or "—")
        else:
            delta = "—"; why = TV.tr(p["suppressed"], lang) + " — " + _frtypo.sep(lang).join(block_text(b_, lang) for b_ in p["blocking"])   # R03-52 xj
        pr.append([e(f'{p["a"]} → {p["b"]}'), e(x("yes" if p["comparable"] else "no", lang)), e(delta), e(x(p["kind"], lang) if p["kind"] in X["en"] else p["kind"]), e(why)])
    if pr:
        o.append(K.table(x("cmp", lang), [x("pair", lang), x("basis", lang), x("delta", lang), x("kind", lang), x("why", lang)], pr, numeric_from=9))
    sh = body["shared"]; ch = "; ".join(f'{d["name"]}: {_ch(d) or "—"}' for d in sh["differs"] if d["selection"])
    o.append(f'<h3>{e(x("shared", lang))}</h3><p>{e(TV.tr(sh["statement"], lang))}</p><ul><li>{e(x("same", lang))}{_frtypo.colon(lang)} {e(sh["shared_count"])}</li><li>{e(x("ind", lang))}{_frtypo.colon(lang)} {e(len(sh["independent_sources"]))}</li>' + (f'<li>{e(x("input", lang))}{_frtypo.colon(lang)} {e(ch)}</li>' if ch else "") + "</ul>")
    return "".join(o)


def _ch(d):
    return ", ".join(c_["path"] + " " + str(c_["from"]) + " → " + str(c_["to"]) for c_ in d["changed_inputs"])


def _pt(t, lang):
    return "—" if not t else f'{t.get("id") or t.get("period") or t.get("kind")} ({t.get("date") or ""}){_frtypo.colon(lang)} {TV._n(t.get("margin"), lang)}'


def v_board(desk, lang, q, csrf=None) -> bytes:
    e = K.esc; o = [f'<p class="banner">{e(x("q", lang))}</p>', f'<p class="mut">{e(x("banner", lang))} {e(x("not_a", lang))}</p>']
    rid = (q.get("id", [""])[0] or "").strip(); st = R.ResearchStore(desk.root)
    if rid:
        return _reopen(desk, lang, rid, csrf, q)
    refs = []
    try:
        refs = _refs(q)
    except DeltaRefusal as exc:
        o.append(f'{K.refusal_html(exc, lang)}')
    if refs:
        try:
            b = BD.build_board(desk, refs); o.append(_table(desk, lang, b))
            if csrf:
                hid = "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(v[0])}">' for k, v in q.items() if re.fullmatch(r"c\d(r|n)?", k))
                o.append(f'<form method="post" action="/review/board/save?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{hid}<p><label for="bn">{e(x("name", lang))}</label><br><input id="bn" name="bname" size="40" maxlength="120" required></p><p><button>{e(x("save", lang))}</button></p></form>')
        except DeltaRefusal as exc:
            o.append(f'{K.refusal_html(exc, lang)}')
    cur = st.current("BOARD")
    o.append(f'<h2>{e(x("list", lang))}</h2>' + (("<ul>" + "".join(f'<li><a href="{e(K.href("/review/board", lang, {"id": r["id"]}))}">{e(r["id"])} r{r["revision"]}</a> — {e(r["name"])}</li>' for r in cur) + "</ul>") if cur else f'<p>{e(x("none", lang))}</p>'))
    o.append(_form(desk, lang, q))
    return K.shell(lang, x("title", lang), "desk", "".join(o), {k: v[0] for k, v in q.items() if re.fullmatch(r"c\d(r|n)?", k)}, None)


def _reopen(desk, lang, rid, csrf, q) -> bytes:
    e = K.esc
    try:
        rec = R.ResearchStore(desk.root).get(rid, q.get("rev", [None])[0])
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, x("title", lang), "desk", f'{K.refusal_html(exc, lang)}', {}, None), exc)
    if rec["kind"] != "BOARD":
        return K.shell(lang, x("title", lang), "desk", f'<p class="flash" role="alert">{e(rid)}</p>', {}, None)
    b = rec["body"]; rp = BD.reopen(desk, rec); o = [f'<p class="banner">{e(x("banner", lang))}</p>', f'<h2>{e(rec["name"] or rid)} — {e(rid)} r{rec["revision"]}</h2>']
    if rp["status"] == "REPRODUCED":
        o.append(f'<p class="flash" role="status">{e(x("repro", lang))}</p>')
    elif rp["status"] == "PARENT_MISSING":
        o.append(f'<p class="flash" role="alert"><strong>{e(x("miss", lang))}</strong>{_frtypo.colon(lang)} {e(rp["missing"])} — {e(rp["reason"])}</p>')
    else:
        o.append(f'<p class="flash" role="alert">{e(x("notrepro", lang))}</p>')
    o.append(_table(desk, lang, b))
    rb = BD.rebase_preview(desk, rec); rows = []
    for c in rb["columns"]:
        state = x("current", lang) if c["state"] == "CURRENT" else x("newer", lang)
        detail = "" if c["state"] == "CURRENT" else "; ".join(filter(None, [f'{TV.x(c["new_status"], lang)} {TV._n(c["new_binding_margin"], lang)}', None if c["comparable_with_pin"] else f'{x("incomp", lang)}{_frtypo.colon(lang)} ' + "; ".join(c["blocking"]), f'{x("qa", lang)}{_frtypo.colon(lang)} {", ".join(c["questions_added"])}' if c["questions_added"] else None, f'{x("qr", lang)}{_frtypo.colon(lang)} {", ".join(c["questions_removed"])}' if c["questions_removed"] else None, f'{x("sel_gone", lang)}{_frtypo.colon(lang)} {", ".join(c["selections_no_longer_available"])}' if c["selections_no_longer_available"] else None]))
        rows.append([e(c["column"]), e(f'v{c["pinned"]} / v{c["latest"]}'), e(state), e(detail)])
    o.append(f'<h3>{e(x("rbh", lang))}</h3>' + K.table(x("rb", lang), [x("col", lang), "", "", ""], rows, numeric_from=9) + f'<p class="mut">{e(TV.tr(rb["statement"], lang))}</p>')
    if rb["any_newer"] and csrf:
        o.append(f'<form method="post" action="/review/board/rebase?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="id" value="{K.esc_exact(rid)}"><button>{e(x("rb_do", lang))}</button></form>')
    ns = BD.notes(desk, rid)
    o.append(f'<h3>{e(x("notes", lang))}</h3>' + (("<ul>" + "".join(f'<li>{e(json.dumps(n["body"]["target"], ensure_ascii=False))}: {e(n["body"]["text"])} <small class="mut">({e(n["body"].get("label"))})</small></li>' for n in ns) + "</ul>") if ns else ""))
    if csrf:
        col_opts = "".join(f'<option value="{K.esc_exact(c["name"])}">{e(c["name"])}</option>' for c in b["columns"])
        o.append(f'<form method="post" action="/review/board/note?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="id" value="{K.esc_exact(rid)}"><p><label for="nt">{e(x("target", lang))}</label><br><select id="nt" name="column">{col_opts}</select></p><p><label for="nx">{e(x("txt", lang))}</label><br><textarea id="nx" name="text" rows="3" cols="50" maxlength="{BD.NOTE_LEN}"></textarea></p><p class="mut">{e(x("isnote", lang))}</p><p><button>{e(x("add", lang))}</button></p></form>')
    o.append(f'<p><a href="{e(K.href("/review/board.json", lang, {"id": rid}))}">{e(x("dl", lang))}</a></p><details><summary>{e(x("ids", lang))}</summary><p class="mut">{e(b["board_digest"])}</p></details>')
    return K.shell(lang, x("title", lang), "desk", "".join(o), {"id": rid}, None)


def save_post(desk, form) -> dict:
    refs = _refs({k: [v] for k, v in form.items()}); name = R.clean_text(form.get("bname"), 120)
    if not name:
        raise DeltaRefusal("BOARD_NAME", "give the board a name")
    return R.ResearchStore(desk.root).save("BOARD", BD.build_board(desk, refs), name=name)


def rebase_post(desk, form) -> dict:
    return BD.rebase(desk, R.ResearchStore(desk.root).get(form.get("id", "")))


def note_post(desk, form) -> dict:
    return BD.annotate(desk, form.get("id", ""), target={"column": form.get("column", "")}, text=form.get("text", ""))


def export(desk, q) -> bytes:
    return (json.dumps(BD.export_blob(desk, R.ResearchStore(desk.root).get(q.get("id", [""])[0])), indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
