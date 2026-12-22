"""Operations page (R03-11 W11). What ran, what stopped, what exists, what to do next. No script; tracebacks and hashes in details."""
from __future__ import annotations

import pathlib

from v9.delta import desk as K, operations as O
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Operations", "q": "Is the task still running, did it stop, and can I continue without creating duplicate work?", "none": "No operations recorded here.", "kind": "Operation", "state": "State", "phase": "Phase", "started": "Started", "progress": "Last progress", "output": "Output", "next": "Next step", "RUNNING": "running", "COMPLETED": "completed", "FAILED": "failed", "CANCELED": "canceled", "INTERRUPTED": "interrupted (the process stopped before finishing)", "NONE": "none", "VERIFIED_OUTPUT_EXISTS": "verified output exists", "COPY_NOT_RECALCULATED": "copy exists — totals NOT recalculated", "COPY_RECALC_VERIFIED": "copy exists — totals recalculated and matching", "nr_next": "Open the workbook page to retry the recalculation of this same copy (no new approval, no new copy).", "INCOMPLETE_STAGING": "an incomplete staging file exists", "CONFLICTING_FILE": "a different file is at the destination", "ABSENT": "no output was written", "cancel": "Cancel this operation", "retry": "Retry this draft computation", "det": "Technical details", "orig": "The original workbook is never changed by a retry; a real write needs a fresh preview and confirmation.", "ok": "Done."},
     "fr": {"title": "Opérations", "q": "La tâche tourne-t-elle encore, s'est-elle arrêtée, et puis-je continuer sans créer de doublon ?", "none": "Aucune opération enregistrée ici.", "kind": "Opération", "state": "État", "phase": "Phase", "started": "Début", "progress": "Dernier progrès", "output": "Sortie", "next": "Étape suivante", "RUNNING": "en cours", "COMPLETED": "terminée", "FAILED": "échouée", "CANCELED": "annulée", "INTERRUPTED": "interrompue (le processus s'est arrêté avant la fin)", "NONE": "aucune", "VERIFIED_OUTPUT_EXISTS": "sortie vérifiée présente", "COPY_NOT_RECALCULATED": "copie présente — totaux NON recalculés", "COPY_RECALC_VERIFIED": "copie présente — totaux recalculés et concordants", "nr_next": "Ouvrez la page du classeur pour relancer le recalcul de cette même copie (sans nouvelle approbation ni nouvelle copie).", "INCOMPLETE_STAGING": "fichier partiel présent", "CONFLICTING_FILE": "un autre fichier occupe la destination", "ABSENT": "aucune sortie écrite", "cancel": "Annuler cette opération", "retry": "Relancer ce calcul de brouillon", "det": "Détails techniques", "orig": "Le classeur original n'est jamais modifié par une reprise ; une écriture réelle exige un nouvel aperçu et une confirmation.", "ok": "Fait."}}


def _tr(v, lang):
    from v9.delta import thesis_view as TV
    return TV.tr(v, lang)


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def _log(desk):
    return O.OperationLog(pathlib.Path(desk.root) / "review" / "ops")


def v_ops(desk, lang, q, csrf=None, flash=None) -> bytes:
    e = K.esc; ops = _log(desk).all_states(40); o = [f'<p class="banner">{e(x("q", lang))}</p>', f'<p class="mut">{e(x("orig", lang))}</p>']
    if flash:
        o.append(f'<p class="flash" role="status">{e(flash)}</p>')
    if not ops:
        o.append(f'<p>{e(x("none", lang))}</p>')
    rows = []
    for op in reversed(ops):
        os_ = O.output_state(op); det = f'<details><summary>{e(x("det", lang))}</summary><p class="mut">{e(op["op_id"])} · {e(op["request_digest"][:16])} · {e(op.get("error_class") or "")} · {e(op["process"].get("pid"))}</p></details>'
        act = ""
        if csrf and op["state"] == "RUNNING":
            act = f'<form method="post" action="/operations/cancel?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="op" value="{K.esc_exact(op["op_id"])}"><button>{e(x("cancel", lang))}</button></form>'
        out_l, nxt = x(os_["state"], lang), _tr(O.next_action(op, os_), lang)
        if op["kind"] == "WORKBOOK_RECALCULATION" and os_["state"] == "VERIFIED_OUTPUT_EXISTS":      # R03-50 wb: a written copy is not a recalculated one
            from v9.delta import workbook_view as WV
            stt = WV.copy_status_for_path(desk, op.get("output") or {})
            out_l = x("COPY_RECALC_VERIFIED" if stt["values_verified"] else "COPY_NOT_RECALCULATED", lang)
            nxt = WV.status_text(stt, lang) + ("" if stt["values_verified"] else " " + x("nr_next", lang))
        rows.append([e(op.get("label") or op["kind"]), e(x(op["state"], lang)), e(op["phase"]), e(op["started_at"]), e(op["last_progress_at"]), e(out_l), e(nxt) + det + act])
    if rows:
        o.append(K.table(x("title", lang), [x("kind", lang), x("state", lang), x("phase", lang), x("started", lang), x("progress", lang), x("output", lang), x("next", lang)], rows, numeric_from=9))
    return K.shell(lang, x("title", lang), "desk", "".join(o), {}, None)


def post(desk, path, form, lang, csrf):
    e = K.esc
    try:
        if path == "/operations/cancel":
            _log(desk).cancel(form.get("op", ""))
            return 200, v_ops(desk, lang, {}, csrf=csrf, flash=x("ok", lang))
    except DeltaRefusal as exc:
        return 409, K.shell(lang, x("title", lang), "desk", f'{K.refusal_html(exc, lang)}')
    return 404, b"not found"

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
