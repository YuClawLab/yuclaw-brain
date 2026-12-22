"""Owner decisions (V10, single-user, no password): /owner explains the mode; every decision route is preview → confirm.
Submitting a decision form only REQUESTS it: the confirmation page shows the exact server-side payload (fact record,
value, unit, period, source version, decision, scope), and only POST /owner/confirm with that pending action id writes,
after recomputing the payload from current records. No cookie or session exists; the per-process CSRF token and the
loopback/Host/Origin checks in web.py keep other websites out. EN/FR, no script."""
from __future__ import annotations

import html
import json

from v9.delta import owner_auth as OA, proposal as PR, review as RV
from v9.delta import desk as K
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Owner decisions", "state": "Mode of this workspace",
            OA.MODE: "Single-user local mode — no password or sign-in. Every decision is shown in full first and is written only when you press Confirm.",
            "FIXTURE": "Fictional fixture workspace",
            "limits": "Limits: this is confirmation, not authentication. Anyone or any program that can use this computer account or reach this local port can preview and confirm a decision; records say \"confirmed locally, not authenticated\". Other websites cannot submit decisions (local address only, origin checks, a per-start form token).",
            "confirm_h": "Confirm exactly this decision", "confirm": "Confirm this decision", "cancel": "Cancel", "scope": "Scope",
            "expires": "This confirmation expires in 5 minutes and is checked again against current records when you confirm. Nothing has been written yet.",
            "recorded": "Recorded", "refused": "Refused", "need": "No pending confirmation with this id (expired, the server restarted, or it was never previewed). Open the record and submit the decision again.",
            "field": "Field", "value": "Value", "packet": "Owner review packet (every decision pending)"},
     "fr": {"title": "Décisions du propriétaire", "state": "Mode de cet espace",
            OA.MODE: "Mode local à utilisateur unique — sans mot de passe ni connexion. Chaque décision est d'abord affichée en entier et n'est enregistrée que lorsque vous appuyez sur Confirmer.",
            "FIXTURE": "Espace de démonstration fictif",
            "limits": "Limites : il s'agit d'une confirmation, pas d'une authentification. Toute personne ou tout programme pouvant utiliser ce compte ou joindre ce port local peut prévisualiser et confirmer une décision ; les enregistrements indiquent « confirmé localement, non authentifié ». Les autres sites Web ne peuvent pas soumettre de décision (adresse locale seulement, contrôle d'origine, jeton de formulaire propre à chaque démarrage).",
            "confirm_h": "Confirmer exactement cette décision", "confirm": "Confirmer cette décision", "cancel": "Annuler", "scope": "Portée",
            "expires": "Cette confirmation expire dans 5 minutes et est revérifiée contre les enregistrements actuels au moment de confirmer. Rien n'a encore été enregistré.",
            "recorded": "Enregistré", "refused": "Refusé", "need": "Aucune confirmation en attente avec cet identifiant (expirée, serveur redémarré ou jamais prévisualisée). Rouvrez l'enregistrement et soumettez de nouveau la décision.",
            "field": "Champ", "value": "Valeur", "packet": "Dossier d'examen du propriétaire (toutes les décisions en attente)"}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def _page(lang, body):
    e = K.esc
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(x("title", lang))} — YUCLAW</title>'
            '<style>body{font:15px/1.5 system-ui,sans-serif;max-width:900px;margin:0 auto;padding:0 16px 40px}table{border-collapse:collapse}td,th{border-bottom:1px solid #ccc;padding:4px 8px;text-align:left;vertical-align:top;overflow-wrap:anywhere}'
            '.banner{border-left:4px solid #8a4b00;padding:6px 10px;background:#f4f6f8}.flash{border-left:4px solid #a1121a;padding:6px 10px}button{padding:8px 14px;min-height:40px}'
            'a:focus-visible,button:focus-visible{outline:3px solid #0b5cad;outline-offset:2px}.skip{position:absolute;left:-9999px}pre{white-space:pre-wrap;overflow-wrap:anywhere}.skip:focus{left:8px;top:8px;background:#fff;padding:6px}</style></head>'
            f'<body><a class="skip" href="#main">{"Aller au contenu" if lang == "fr" else "Skip to content"}</a><header><h1>{e(x("title", lang))}</h1><p><a href="/owner?lang={"en" if lang == "fr" else "fr"}">{"English" if lang == "fr" else "Français"}</a></p></header><main id="main" tabindex="-1">{body}</main></body></html>').encode("utf-8")


def v_owner(workspace, lang, flash=None) -> bytes:
    e = K.esc; st = OA.status(workspace); o = []
    if flash:
        o.append(f'<p class="flash" role="alert">{e(flash)}</p>')
    o.append(f'<h2>{e(x("state", lang))}</h2><p class="banner">{e(x(st["state"], lang))}</p>')
    o.append(f'<p><a href="/review/owner-packet?lang={lang}">{e(x("packet", lang))}</a></p><p style="color:#555">{e(x("limits", lang))}</p>')
    return _page(lang, "".join(o))


def _confirm_page(lang, csrf, preview) -> bytes:
    e = K.esc; p = preview["payload"]
    rows = "".join(f"<tr><th>{e(k)}</th><td>{e(json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))}</td></tr>" for k, v in p.items() if k != "scope")
    return _page(lang, f'<h2>{e(x("confirm_h", lang))}</h2><table><tr><th>{e(x("field", lang))}</th><th>{e(x("value", lang))}</th></tr>{rows}</table>'
                       f'<p class="banner"><strong>{e(x("scope", lang))}</strong>{_frtypo.colon(lang)} {e(p.get("scope", ""))}</p><p>{e(x("expires", lang))}</p>'
                       f'<form method="post" action="/owner/confirm?lang={lang}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="op" value="{K.esc_exact(preview["op_id"])}">'
                       f'<button type="submit">{e(x("confirm", lang))}</button></form><p><a href="/owner?lang={lang}">{e(x("cancel", lang))}</a></p>')


def _payload_for(store, operation, fields) -> dict:
    if operation == "FACT_DECISION":
        return RV.decision_payload(store, fact_id=fields["fact_id"], decision=fields["decision"], reason=fields["reason"], corrected_value=fields.get("corrected_value"),
                                   corrected_fields=fields.get("corrected_fields"), error_codes=fields.get("error_codes"))
    if operation == "PROPOSAL_DECISION":
        return PR.decision_payload(store, proposal_id=fields["proposal_id"], decision=fields["decision"], reason=fields["reason"])
    raise DeltaRefusal("OWNER_OPERATION", f"{operation} has no web confirmation route")


def post(store, path, form, lang, csrf):
    """Returns (status, body). A decision form → preview page (writes nothing); /owner/confirm → the one write."""
    ws = store.root
    try:
        if path in ("/review/fact", "/review/decide"):
            if path == "/review/fact":
                ec = [c for c in [form.get("error_class", "").strip()] if c]
                fields = {"fact_id": form.get("fact_id", ""), "decision": form.get("decision", ""), "reason": form.get("reason", "").strip() or "(no reason given)",
                          "corrected_value": form.get("corrected") or None, "error_codes": ec}
                op = "FACT_DECISION"
            else:
                fields = {"proposal_id": form.get("proposal_id", ""), "decision": form.get("decision", ""), "reason": form.get("reason", "").strip() or "(no reason given)"}
                op = "PROPOSAL_DECISION"
            pv = OA.ACTIONS.preview(ws, op, _payload_for(store, op, fields), request=dict(fields, _instance=OA.instance_tag(csrf)))    # role / reviewer fields ignored; bound to this serving instance
            return 200, _confirm_page(lang, csrf, pv)
        if path == "/owner/confirm":
            pend = OA.ACTIONS.pending(ws, form.get("op", ""))
            if pend is None or pend["request"].get("_instance") != OA.instance_tag(csrf):
                raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", "no pending confirmation with this id")
            fields = pend["request"]; cur = _payload_for(store, pend["operation"], fields)        # recomputed from CURRENT records
            a = OA.ACTIONS.confirm(ws, form.get("op", ""), cur)
            if pend["operation"] == "FACT_DECISION":
                r = RV.record(store, fact_id=fields["fact_id"], decision=fields["decision"], reviewer_label="owner (local confirmation)", reason=fields["reason"],
                              corrected_value=fields.get("corrected_value"), error_codes=fields.get("error_codes"), authority=a)
                msg = f'{x("recorded", lang)}{_frtypo.colon(lang)} {r["decision"]} {r["fact_id"]} ({r["review_id"]})'
            else:
                r = PR.review(store, proposal_id=fields["proposal_id"], decision_id=f"dec:{a.op_id[-16:]}", reviewer_label="owner (local confirmation)", decision=fields["decision"],
                              reason=fields["reason"], op_id=f"owner-decision:{a.op_id}", authority=a)
                msg = f'{x("recorded", lang)}{_frtypo.colon(lang)} {r["decision"]} {r["proposal_id"]} ({r["decision_id"]})'
            return 200, v_owner(ws, lang, flash=msg)
    except DeltaRefusal as exc:
        from v9.delta.contracts import READ_FAILURES
        if exc.code in READ_FAILURES:                                     # FX-07: a stored-data failure (E_CHAIN, a damaged or missing history) is
            raise                                                         # the typed page with its status, next action and saved line (web._guarded)
        code = 403 if exc.code == "OWNER_CONFIRMATION_REQUIRED" else 409
        msg = x("need", lang) if exc.code == "OWNER_CONFIRMATION_REQUIRED" else K.refusal_line(exc, lang)       # R03-40 wb: French meaning + next action
        return code, v_owner(ws, lang, flash=f'{x("refused", lang)}{_frtypo.colon(lang)} {msg} [{exc.code}]')
    return 404, b"not found"

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
