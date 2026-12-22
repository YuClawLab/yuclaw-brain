"""Source binding page (R03-11 W5). Why a finding is or is not linked, what a proposed binding would change, and the exact
document still needed. EN/FR, no script, escaped. A dry run writes nothing; application exists only in an isolated workspace."""
from __future__ import annotations

import json
import pathlib

from v9.delta import bindings as B, desk as K, research as R, watch_adapter as WA
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Source bindings and watch findings", "q": "If I obtain the requested document, which draft will it affect, and why was this watch finding not linked?", "banner": "A finding is data. A document becomes an engine input only through an exact, reviewed binding. Nothing on this page accepts a fact.",
            "reports": "Delivered watch reports", "file": "Report", "dl": "Delivered", "ok": "hash verified", "bad": "hash mismatch", "open": "inspect", "strict": "Importer", "would": "would import", "wouldnot": "would refuse the whole report", "why": "Exact incompatibility",
            "findings": "Findings", "id": "Finding", "cat": "Kind", "TECHNOLOGY_NOTE": "technology observation (not financial evidence, cannot activate anything)", "BOUND_SOURCE": "bound to an exact document", "RESEARCH_NOTE": "research note", "parsed": "parsed", "linked": "linked as a note", "sim": "simulated as input", "used": "used in a draft", "yes": "yes", "no": "no",
            "dates": "Dates", "pub": "published", "ev": "event", "ret": "retrieved", "ns": "not stated", "nocopy": "no local copy of this document is on file", "copy": "archived copy", "unbound": "not bound: no rule names this exact document", "note": "Link as a research note", "note_saved": "Linked as a research note. It is not evidence and activates no input.",
            "form": "Propose a binding", "submit": "Dry run (writes nothing)", "dry": "Dry run", "checks": "Checks", "check": "Check", "state": "Result", "detail": "Detail", "predicted": "Predicted by the real importer in a throwaway copy", "fin": "Status", "reason": "Reason", "req": "Concrete document request", "aff": "What it would affect", "new": "Gets a new draft version", "same": "Same case, not rebound", "scen": "Saved scenarios keep their pin", "boards": "Boards keep their pin", "apply": "Apply in this isolated workspace", "applied": "Applied. Matches the preview:", "writes": "This dry run wrote nothing.",
            "unsupp": "Fields present but not processed", "omitted": "Report sections not processed", "dup": "Same source in more than one finding",
            "f_entity": "Issuer", "f_url": "Exact document address", "f_class": "Document class", "f_metric": "Target metric", "f_unit": "Unit", "f_scale": "Scale", "f_ccy": "Currency", "f_obs": "Observation date", "f_measure": "Measure", "f_av": "Public availability (UTC)", "f_th": "Target thesis", "f_path": "Target case input", "f_asof": "Target case as of", "f_pat": "Extraction pattern (one group)", "f_spec": "Thesis input that repeats it (optional)"},
     "fr": {"title": "Liaisons de sources et constats de veille", "q": "Si j'obtiens le document demandé, quel brouillon sera touché, et pourquoi ce constat de veille n'a-t-il pas été lié ?", "banner": "Un constat est une donnée. Un document ne devient une donnée du moteur que par une liaison exacte et vérifiée. Rien sur cette page n'accepte un fait.",
            "reports": "Rapports de veille livrés", "file": "Rapport", "dl": "Livré", "ok": "empreinte vérifiée", "bad": "empreinte différente", "open": "inspecter", "strict": "Importateur", "would": "importerait", "wouldnot": "refuserait tout le rapport", "why": "Incompatibilité exacte",
            "findings": "Constats", "id": "Constat", "cat": "Nature", "TECHNOLOGY_NOTE": "observation technologique (pas une preuve financière, ne peut rien activer)", "BOUND_SOURCE": "lié à un document exact", "RESEARCH_NOTE": "note de recherche", "parsed": "analysé", "linked": "lié comme note", "sim": "simulé comme donnée", "used": "utilisé dans un brouillon", "yes": "oui", "no": "non",
            "dates": "Dates", "pub": "publié", "ev": "événement", "ret": "récupéré", "ns": "non indiqué", "nocopy": "aucune copie locale de ce document n’est conservée", "copy": "copie archivée", "unbound": "non lié : aucune règle ne nomme ce document exact", "note": "Lier comme note de recherche", "note_saved": "Lié comme note de recherche. Ce n'est pas une preuve et cela n'active aucune donnée.",
            "form": "Proposer une liaison", "submit": "Simulation (n'écrit rien)", "dry": "Simulation", "checks": "Vérifications", "check": "Vérification", "state": "Résultat", "detail": "Détail", "predicted": "Prévu par le vrai importateur dans une copie jetable", "fin": "Statut", "reason": "Motif", "req": "Demande de document concrète", "aff": "Ce que cela toucherait", "new": "Reçoit une nouvelle version de brouillon", "same": "Même dossier, non relié", "scen": "Les scénarios enregistrés gardent leur épingle", "boards": "Les tableaux gardent leur épingle", "apply": "Appliquer dans cet espace isolé", "applied": "Appliqué. Correspond à l’aperçu\u00a0:", "writes": "Cette simulation n'a rien écrit.",
            "unsupp": "Champs présents mais non traités", "omitted": "Sections du rapport non traitées", "dup": "Même source dans plusieurs constats",
            "f_entity": "Émetteur", "f_url": "Adresse exacte du document", "f_class": "Classe de document", "f_metric": "Mesure cible", "f_unit": "Unité", "f_scale": "Échelle", "f_ccy": "Devise", "f_obs": "Date d'observation", "f_measure": "Mesure", "f_av": "Disponibilité publique (UTC)", "f_th": "Thèse cible", "f_path": "Donnée cible du dossier", "f_asof": "Dossier cible au", "f_pat": "Motif d'extraction (un groupe)", "f_spec": "Donnée de thèse qui la répète (facultatif)"}}
FIELDS = (("entity", "f_entity"), ("source_url", "f_url"), ("document_class", "f_class"), ("metric", "f_metric"), ("unit", "f_unit"), ("scale", "f_scale"), ("currency", "f_ccy"), ("observation", "f_obs"), ("measure", "f_measure"), ("available_at", "f_av"), ("target_thesis", "f_th"), ("target_path", "f_path"), ("case_as_of", "f_asof"), ("pattern", "f_pat"), ("spec_path", "f_spec"))


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


CHECK_L = {"entity": ("Company", "Société"), "case_as_of": ("Case date", "Date du dossier"), "currency": ("Currency", "Devise"),      # R03-52 xj (R0352-XJ-NAMES-02)
           "unit_and_scale": ("Unit and scale", "Unité et échelle"), "observation": ("Observation date", "Date d’observation"),
           "target_path": ("Number in the case", "Nombre dans le dossier"), "chronology": ("Chronology", "Chronologie"),
           "target_thesis": ("Saved question", "Question enregistrée"), "rule_exists": ("Existing rule", "Règle existante"), "successor": ("Successor document", "Document successeur")}
STATE_L = {"COMPUTED_DRAFT": ("a new draft was computed (not approved)", "une nouvelle ébauche a été calculée (non approuvée)"),
           "NO_FINANCIAL_CHANGE": ("no financial change", "aucun changement financier")}


def check_label(k, lang) -> str:
    return CHECK_L[k][1 if lang == "fr" else 0] if k in CHECK_L else k


_NB = "\u00a0"
_DETAIL_FR = [     # R03-52 xj (R0352-XJ-FRTXT-01): the importer's check details (bindings.checks) in French on French pages; ids, dates, paths and values keep their bytes
    (r"^thesis entity (\S+) vs proposed (\S+)$", lambda m: f"société de la thèse {m[1]}, proposée {m[2]}"),
    (r"^current case as of (\S+) vs proposed (\S+)$", lambda m: f"dossier actuel au {m[1]}, proposé {m[2]}"),
    (r"^case (\S+) vs proposed (\S+)$", lambda m: f"dossier {m[1]}, proposée {m[2]}"),
    (r"^(.+) × (\S+) matches (.+)$", lambda m: f"{K.unit_words(m[1], 'fr')} × {m[2]} correspond à {K.unit_words(m[3], 'fr')}"),
    (r"^observation (\S+)$", lambda m: f"observation {m[1]}"),
    (r"^(\S+) does not exist in this case$", lambda m: f"{m[1]} n’existe pas dans ce dossier"),
    (r"^(\S+) is not a recorded thesis$", lambda m: f"{m[1]} n’est pas une thèse enregistrée"),
    (r"^available (\S+); the current case cutoff is (\S*)\. A later document opens a new information set, it does not correct the old one\.$",
     lambda m: f"disponible le {m[1]}{_NB}; la date limite du dossier actuel est {m[2] or '—'}. Un document plus tardif ouvre un nouvel ensemble d’information{_NB}; il ne corrige pas l’ancien."),
    (r"^document (\S+): available (\S+); the current case cutoff is (\S*)\. A later document opens a new information set, it does not correct the old one\.$",
     lambda m: f"document {m[1]}{_NB}: disponible le {m[2]}{_NB}; la date limite du dossier actuel est {m[3] or '—'}. Un document plus tardif ouvre un nouvel ensemble d’information{_NB}; il ne corrige pas l’ancien."),
    (r"^document (\S+): available — not recorded for these bytes \(other bytes were known at this address\); the current case cutoff is (\S*)\. A later document opens a new information set, it does not correct the old one\.$",
     lambda m: f"document {m[1]}{_NB}: disponibilité non enregistrée pour ces octets (d’autres octets étaient connus à cette adresse){_NB}; la date limite du dossier actuel est {m[2] or '—'}. Un document plus tardif ouvre un nouvel ensemble d’information{_NB}; il ne corrige pas l’ancien."),
    (r"^(\S+) already names this exact document; the existing binding is kept$", lambda m: f"{m[1]} nomme déjà ce document exact{_NB}; la liaison existante est conservée"),
    (r"^successor of (\S+) \((.*)\): the older binding stays; similarity never implies succession$",
     lambda m: f"successeur de {m[1]} ({m[2]}){_NB}: l’ancienne liaison reste{_NB}; une ressemblance n’implique jamais une succession"),
]


def detail_text(d, lang) -> str:
    """R03-52 xj: a check detail as shown; English as recorded; French from the table above, else the recorded text with French spacing only."""
    s = str(d or "")
    if lang != "fr":
        return s
    import re as _re
    for pat, f in _DETAIL_FR:
        m = _re.match(pat, s)
        if m:
            return f(m)
    return s


def problem_text(p, lang) -> str:
    """R03-52 xj: a refusal line 'check: detail' with the check named in the page language."""
    import re as _re
    m = _re.match(r"^([a-z_]+): (.*)$", str(p))
    if m and m[1] in CHECK_L:
        return f"{check_label(m[1], lang)}{_frtypo.colon(lang)} {detail_text(m[2], lang)}"
    return str(p)


def state_label(k, lang) -> str:
    return STATE_L[k][1 if lang == "fr" else 0] if k in STATE_L else str(k)


def _inbox(desk):
    return pathlib.Path(WA.config(desk.root)["inbox"])


def _find_reports(desk):
    inb = _inbox(desk)
    return sorted(inb.glob("report-*.json")) if inb.is_dir() else []


def _form(lang, csrf, values=None) -> str:
    e = K.esc; v = values or {}; f = "".join(f'<p><label for="b-{e(k)}">{e(x(l, lang))}</label><br><input id="b-{e(k)}" name="{e(k)}" value="{K.esc_exact(v.get(k, ""))}" size="46"></p>' for k, l in FIELDS)
    return f'<h2>{e(x("form", lang))}</h2><form method="post" action="/review/binding/preview?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf or "")}"><p class="mut">{e(x("writes", lang))}</p>{f}<p><button>{e(x("submit", lang))}</button></p></form>'


def _proposal(form) -> dict:
    p = {"schema": B.SCHEMA}
    for k, _l in FIELDS:
        v = (form.get(k) or "").strip()
        if v:
            p[k] = v
    return p


def _q_link(form, tid, version, lang) -> str:
    """R03-42 we (R0342-WE-BIND-NAV): an affected question is a link to it (was a bare id the customer had to look up)."""
    prm = {"company": (form or {}).get("entity") or "", "tid": tid} | ({"v": version} if version else {})
    return f'<a data-affected-link="{K.esc(tid)}" href="{K.esc(K.href("/thesis", lang, prm))}">{K.esc(tid)}</a>'


def _chronology_note(r, lang) -> str:
    """R03-42 we: whether this arrival corrects the current information set or opens a new one (the importer moves the cutoff)."""
    c = next((c_ for c_ in r.get("checks") or [] if c_["check"] == "chronology"), None)
    fr = lang == "fr"
    if c and c.get("relation") == "AVAILABILITY_NOT_RECORDED":                   # R03-43 xf1 (IR43-S1-07): never the earlier document's time
        txt = ("Ce document remplace d’autres octets à la même adresse et aucune heure de publication ou de disponibilité n’est enregistrée pour cette version : l’heure indiquée dans la proposition n’est pas attribuée à une révision. Il ne peut pas entrer dans un ensemble d’information tant que son heure n’est pas enregistrée (journal de réception ou index des sources)." if fr else
               "This document replaces other bytes at the same address and no publication or availability time is recorded for this version: the time typed in the proposal is not attributed to a revision. It cannot enter an information set until its own time is recorded (delivery log or source index).")
        return f'<p class="mut" data-chronology="AVAILABILITY_NOT_RECORDED">{K.esc(txt)}</p>'
    if not c or c.get("after_cutoff") is None:
        return ""
    if c["after_cutoff"] and c.get("relation") == "NOT_ESTABLISHED_BEFORE":      # R03-43 xa (IR42-09): overlap is not 'after', and not 'within'
        txt = (f"Ce document n’est pas établi comme disponible à la date limite d’information du cas ({c['cutoff']}) : son heure enregistrée ({c['available_at']}) chevauche cette date limite. L’appliquer créerait une nouvelle version dont la date limite passe à {c['available_at']} (traitée comme nouvelle information), sans corriger la lecture à la date limite actuelle." if fr else
               f"This document is not established as available by the case information cutoff ({c['cutoff']}): its recorded time ({c['available_at']}) overlaps that cutoff. Applying it would make a new version whose cutoff moves to {c['available_at']} (treated as a new disclosure); it does not correct the reading at the current cutoff.")
    elif c["after_cutoff"]:
        txt = (f"Ce document est disponible après la date limite d’information du cas ({c['cutoff']})\u00a0: l’appliquer créerait une nouvelle version dont la date limite passe à {c['available_at']} (nouvelle information), sans corriger la lecture à la date limite actuelle." if fr else
               f"This document is available after the case information cutoff ({c['cutoff']}): applying it would make a new version whose cutoff moves to {c['available_at']} (new disclosure); it does not correct the reading at the current cutoff.")
    else:
        txt = (f"Ce document était disponible à la date limite d’information du cas ({c['cutoff']})\u00a0: l’appliquer corrigerait la lecture dans le même ensemble d’information." if fr else
               f"This document was available by the case information cutoff ({c['cutoff']}): applying it would correct the reading within the same information set.")
    return f'<p class="mut" data-chronology="{(c.get("relation") if c.get("relation") == "NOT_ESTABLISHED_BEFORE" else "AFTER_CUTOFF") if c["after_cutoff"] else "WITHIN_CUTOFF"}">{K.esc(txt)}</p>'


def _previewed_bytes(r, lang) -> str:
    """R03-43 xf2 (XQ-OBS-01): which bytes this preview read and the availability time it used: the bytes and time the apply step (bound to
    this preview by its token) records. After a same-address revision a refreshed preview names the revision, never the earlier document."""
    sn = r.get("snapshot")
    if not sn:
        return ""
    c = next((c_ for c_ in r.get("checks") or [] if c_["check"] == "chronology"), {}); av = c.get("available_at"); fr = lang == "fr"
    avt = av or ("non enregistrée pour ces octets" if fr else "not recorded for these bytes")
    txt = (f"Document simulé\u00a0: octets {sn['sha256'][:12]} (sha256 {sn['sha256']}), récupérés le {sn.get('retrieved_at') or '—'}\u00a0; disponibilité retenue\u00a0: {avt}. "
           "Ce sont les octets et l’heure que l’application enregistrera (le bouton Appliquer y est lié)." if fr else
           f"Document previewed: bytes {sn['sha256'][:12]} (sha256 {sn['sha256']}), retrieved {sn.get('retrieved_at') or '—'}; availability used: {avt}. "
           "These are the bytes and the time the apply step records (the apply button is bound to them).")
    return f'<p class="mut" data-preview-sha256="{K.esc(sn["sha256"])}" data-preview-available="{K.esc(av or "")}">{K.esc(txt)}</p>'


def _unit_contexts_html(p, lang) -> str:
    """R03-44 ye (XA-INT-UNITREPEAT): every occurrence of the pattern with the unit stated where it occurs, when they disagree with each
    other or with the declared unit. The preview and the apply step use the same importer, so the saved outcome says the same."""
    code = p.get("reason_code")
    if code not in WA.UNIT_CODES:
        return ""
    fr = lang == "fr"; e = K.esc; nb = " "
    lead = {("UNIT_REPEAT_CONFLICT", False): "The pattern matches figures stated in different units. The first match is not taken and no draft is computed. Narrow the pattern to the table in the declared unit, or declare the other unit.",
            ("UNIT_REPEAT_CONFLICT", True): "Le motif trouve des chiffres exprimés dans des unités différentes. La première correspondance n’est pas retenue et aucun brouillon n’est calculé. Restreignez le motif au tableau dans l’unité déclarée, ou déclarez l’autre unité.",
            ("UNIT_STATED_DIFFERS", False): "The document states another unit where the pattern matches. Nothing is converted or chosen and no draft is computed.",
            ("UNIT_STATED_DIFFERS", True): "Le document indique une autre unité là où le motif trouve le chiffre. Rien n’est converti ni choisi et aucun brouillon n’est calculé."}[(code, fr)]
    dec = (p.get("declared_unit") or {}).get("unit") or "—"
    li = "".join(f'<li data-unit-context="{e(o.get("statement") or "")}" data-unit-context-value="{e(o.get("value") or "")}">{e(o.get("value") or "")} — '
                 + (e(o["statement"]) if o.get("statement") else e("aucune unité indiquée avant ce chiffre" if fr else "no unit stated before this figure")) + "</li>" for o in p.get("unit_contexts") or [])
    return (f'<div role="alert" class="flash" data-unit-repeat="{e(code)}"><p>{e(lead)}</p><p>{e("Unité déclarée" if fr else "Declared unit")}{nb + ":" if fr else ":"} {e(dec)}</p>'
            f'<p>{e("Occurrences et unité indiquée" if fr else "Occurrences and the unit stated")}{nb + ":" if fr else ":"}</p><ul class=c>{li}</ul></div>')


def _dry_html(desk, r, lang, csrf, form) -> str:
    e = K.esc; o = [f'<h2>{e(x("dry", lang))}</h2>']
    for p_ in r.get("problems", []):
        o.append(f'<p class="flash" role="alert">{e(problem_text(p_, lang))}</p>')
    if r.get("checks"):
        o.append(K.table(x("checks", lang), [x("check", lang), x("state", lang), x("detail", lang)], [[f'<span data-check="{e(c["check"])}">{e(check_label(c["check"], lang))}</span>', e(c["state"]), e(detail_text(c["detail"], lang))] for c in r["checks"]], numeric_from=9))
    if r["status"] == "SOURCE_MISSING":
        sr = r["source_request"]; o.append(f'<p class="flash" role="status"><strong>{e(x("req", lang))}</strong>{_frtypo.colon(lang)} {e(sr["document_class"])} · {e(sr["document"])} · {e(sr["metric"])} · {e(sr["observation"])}. {e(sr["note"])}</p>')
    o.append(_previewed_bytes(r, lang))
    o.append(_chronology_note(r, lang))
    if r.get("predicted"):
        p = r["predicted"]; o.append(f'<h3>{e(x("predicted", lang))}</h3><p><strong>{e(x("fin", lang))}</strong>{_frtypo.colon(lang)} <span data-state="{e(p["state"])}">{e(state_label(p["state"], lang))}</span> · {e(x("reason", lang))}{_frtypo.colon(lang)} {e(p["reason_code"] if lang == "fr" and p.get("reason_code") in WA.UNIT_CODES else _reason(p.get("reason"), lang))}</p>')   # R03-44 ye (unit codes named in French) + yf (other reasons in French)
        o.append(_unit_contexts_html(p, lang))
        fr = lang == "fr"
        if p.get("changed"):                                                    # R03-27 W04 d: the inputs the arrival would change, before anything is saved
            quotes = {c_["path"]: c_.get("quote") for c_ in p.get("candidate_facts") or []}
            o.append(K.table("Données qui changeraient" if fr else "Inputs that would change", ["Donnée" if fr else "Input", "Maintenant" if fr else "Now", "Après l’arrivée" if fr else "After the arrival", "Unité" if fr else "Unit", "Période" if fr else "Period", "Passage (non revu)" if fr else "Passage (unreviewed)"],
                                 [[e(c_["path"]), f'<span data-changed-old="{e(str(c_["old"]))}">{e(str(c_["old"]))}</span>', f'<span data-changed-new="{e(str(c_["new"]))}">{e(str(c_["new"]))}</span>', e(c_.get("unit") or ""), e(c_.get("period") or ""), e(quotes.get(c_["path"]) or "")] for c_ in p["changed"]], numeric_from=9))
    if r.get("consequences"):
        fr = lang == "fr"; li = []
        for c_ in r["consequences"]:
            if c_.get("refused"):
                li.append(f'<li data-consequence="{e(c_["thesis_id"])}" data-consequence-refused="1">{e(c_["thesis_id"])}: {e(c_["refused"])}</li>'); continue
            n_, a_ = c_["now"], c_["after_arrival"]; sw = lambda k: {"en": {"HOLDS": "holds", "FAILS": "fails", "UNRESOLVED": "unresolved"}, "fr": {"HOLDS": "tient", "FAILS": "échoue", "UNRESOLVED": "non résolu"}}["fr" if fr else "en"].get(k, k)
            li.append(f'<li data-consequence="{e(c_["thesis_id"])}" data-now="{e(n_["status"])}:{e(str(n_["binding_margin"]))}" data-after="{e(a_["status"])}:{e(str(a_["binding_margin"]))}">{_q_link(form, c_["thesis_id"], n_["version"], lang)} v{n_["version"]}{" :" if fr else ":"} {e(sw(n_["status"]))} ({e(str(n_["binding_period"]))}{" :" if fr else ":"} {e(str(n_["binding_margin"]))}) → '
                      + f'{e("brouillon simulé" if fr else "simulated draft")} v{a_["version"]}{(chr(0xa0) + ":") if fr else ":"} {e(sw(a_["status"]))} ({e(str(a_["binding_period"]))}{(chr(0xa0) + ":") if fr else ":"} {e(str(a_["binding_margin"]))})</li>')
        o.append(f'<h3>{e("Conséquences calculées (simulation ; rien n’est enregistré ni accepté)" if fr else "Computed consequences (simulation; nothing is saved or accepted)")}</h3><ul class=c>{"".join(li)}</ul>')
    if r.get("affected"):
        a = r["affected"]; o.append(f'<h3>{e(x("aff", lang))}</h3><ul><li>{e(x("new", lang))}{_frtypo.colon(lang)} {", ".join(_q_link(form, i, None, lang) for i in a["gets_new_draft_version"]) or "—"}</li><li>{e(x("same", lang))}{_frtypo.colon(lang)} {", ".join(_q_link(form, i, None, lang) for i in a["same_case_not_rebound"]) or "—"}</li><li>{e(x("scen", lang))}{_frtypo.colon(lang)} {e(", ".join(a["saved_scenarios_keep_their_pin"]) or "—")}</li><li>{e(x("boards", lang))}{_frtypo.colon(lang)} {e(", ".join(a["boards_keep_their_pin"]) or "—")}</li></ul>')
    if r.get("preview_digest") and csrf and R.is_isolated(desk.root):
        hid = "".join(f'<input type="hidden" name="{e(k)}" value="{K.esc_exact(form.get(k, ""))}">' for k, _l in FIELDS)
        o.append(f'<form method="post" action="/review/binding/apply?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}">{hid}<input type="hidden" name="token" value="{K.esc_exact(r["preview_digest"])}"><button>{e(x("apply", lang))}</button></form>')
    return "".join(o)


def post(desk, path, form, lang, csrf):
    e = K.esc
    try:
        if path == "/review/binding/preview":
            r = B.dry_run(desk, _proposal(form))
            return 200, K.shell(lang, x("title", lang), "desk", _dry_html(desk, r, lang, csrf, form) + _form(lang, csrf, form), {}, None)
        if path == "/review/binding/apply":
            r = B.apply_isolated(desk, _proposal(form), form.get("token", ""))
            fr = lang == "fr"; chg = ", ".join(_q_link(form, i, None, lang) for i in r["changed_theses"]) or "—"           # R03-42 we: open what changed without retyping its id
            return 200, K.shell(lang, x("title", lang), "desk", f'<p class="flash" role="status">{e(x("applied", lang))} {e(("oui" if fr else "yes") if r["matches_preview"] else ("non" if fr else "no"))}. {e(state_label(r["outcome"]["state"], lang)[:1].upper() + state_label(r["outcome"]["state"], lang)[1:])}.</p>'
                                f'<p data-changed-theses="{e(",".join(r["changed_theses"]))}">{e("Questions modifiées (nouvelle version brouillon)" if fr else "Questions changed (new draft version)")}{" :" if fr else ":"} {chg}</p>', {}, None)
        if path == "/review/binding/note":
            B.link_note(desk, finding_id=form.get("finding", ""), report=form.get("report", ""), target={"kind": "correction", "id": form.get("target", "")}, note=form.get("note", ""))
            return 200, K.shell(lang, x("title", lang), "desk", f'<p class="flash" role="status">{e(x("note_saved", lang))}</p>', {}, None)
    except (DeltaRefusal, ValueError) as exc:
        return 409, K.shell(lang, x("title", lang), "desk", f'{K.refusal_html(exc, lang)}')
    return 404, b"not found"


def v_binding(desk, lang, q, csrf=None) -> bytes:
    e = K.esc; o = [f'<p class="banner">{e(x("q", lang))}</p>', f'<p class="mut">{e(x("banner", lang))}</p>']
    reports = _find_reports(desk); name = (q.get("report", [""])[0] or "").strip()
    rows = []
    for p in reports:
        rows.append([e(p.name[:36] + "…"), f'<a href="{e(K.href("/review/binding", lang, {"report": p.name}))}">{e(x("open", lang))}</a>'])
    if rows:
        o.append(K.table(x("reports", lang), [x("file", lang), ""], rows, numeric_from=9))
    if name and any(p.name == name for p in reports):
        r = B.inspect_report(desk, _inbox(desk) / name)
        from v9.delta import watch_preflight as WP
        pf = WP.preflight(desk, name, lang)
        if pf.get("stages"):
            lab = {"en": {"delivery": "Delivery", "schema": "Report format", "binding": "Linked to a saved question", "source_availability": "Source documents", "import": "Import", "recomputation": "Recalculation", "h": "Where this report stands", "next": "What it is waiting for", "emb": "Status written inside the report when it was made", "words": {"DELIVERED_RECEIPT_MATCHES": "Delivered: the producer's receipt names this exact file", "RECEIPT_MISSING": "No delivery receipt on this machine", "RECEIPT_DIGEST_MISMATCH": "The receipt is for a different file", "RECEIPT_STATUS_NOT_DELIVERED": "The receipt does not say it was delivered", "WOULD_IMPORT": "Meets the import rules", "REFUSED": "Does not meet the import rules", "ALL_UNBOUND": "Not linked to a saved question", "SOME_BOUND": "Partly linked", "ALL_BOUND": "Linked to saved questions", "NO_FINDINGS": "Nothing to link", "ALL_ARCHIVED": "All on file", "SOME_SOURCES_NOT_ARCHIVED": "Some not on file", "NOT_REQUIRED": "None needed", "NOT_RUN": "Not run"}}, "fr": {"delivery": "Livraison", "schema": "Format du rapport", "binding": "Lié à une question enregistrée", "source_availability": "Documents sources", "import": "Import", "recomputation": "Recalcul", "h": "Où en est ce rapport", "next": "Ce qu’il attend", "emb": "Statut écrit dans le rapport à sa création", "words": {"DELIVERED_RECEIPT_MATCHES": "Livré\u00a0: le reçu du producteur désigne ce fichier exact", "RECEIPT_MISSING": "Aucun reçu de livraison sur cette machine", "RECEIPT_DIGEST_MISMATCH": "Le reçu concerne un autre fichier", "RECEIPT_STATUS_NOT_DELIVERED": "Le reçu n’indique pas de livraison", "WOULD_IMPORT": "Respecte les règles d’import", "REFUSED": "Ne respecte pas les règles d’import", "ALL_UNBOUND": "Non lié à une question enregistrée", "SOME_BOUND": "Lié en partie", "ALL_BOUND": "Lié à des questions enregistrées", "NO_FINDINGS": "Rien à lier", "ALL_ARCHIVED": "Tous conservés", "SOME_SOURCES_NOT_ARCHIVED": "Certains absents", "NOT_REQUIRED": "Aucun requis", "NOT_RUN": "Non lancé"}}}["fr" if lang == "fr" else "en"]
            stg = pf["stages"]
            o.append(K.table(lab["h"], [lab["h"], ""], [[e(lab[k]), e(lab["words"].get(stg[k]["state"], stg[k]["state"]))] for k in ("delivery", "schema", "binding", "source_availability", "import", "recomputation")], numeric_from=9))
            o.append(f'<p role="status"><strong>{e(lab["next"])}</strong>{_frtypo.colon(lang)} {e(pf["next_action"])}</p>')
            if stg["delivery"].get("embedded_delivery_field"):
                o.append(f'<details><summary>{e(lab["emb"])}</summary><p class="mut">{e(json.dumps(stg["delivery"]["embedded_delivery_field"], ensure_ascii=False))}</p><p class="mut">{e(stg["delivery"].get("explanation") or "")}</p></details>')
        o.append(f'<h2>{e(name[:40])}…</h2><p>{e(x("dl", lang))}{_frtypo.colon(lang)} {e(x("ok", lang) if r["delivered"] == "DELIVERED_HASH_VERIFIED" else x("bad", lang))} · {e(x("strict", lang))}{_frtypo.colon(lang)} {e(x("would", lang) if r.get("strict_import") == "WOULD_IMPORT" else x("wouldnot", lang))}</p>')
        if r.get("strict_import_reasons"):
            o.append(f'<p class="flash" role="status"><strong>{e(x("why", lang))}</strong>{_frtypo.colon(lang)} {e("; ".join(r["strict_import_reasons"]))}</p>')
        fr = []
        for f in r.get("findings", []):
            st = f.get("states", {}); yn = lambda k: e(x("yes", lang) if st.get(k) else x("no", lang))
            dts = "; ".join(_source_cell(desk, lang, s_) for s_ in f.get("sources", [])[:3])         # R03-52 xk (XK-FN50-ORIGIN-01)
            kind = x(f["category"], lang) if f.get("category") in X["en"] else ""
            why_ = "; ".join(f.get("invalid_reasons") or []) or (x("unbound", lang) if not f.get("rule_id") else "")
            fr.append([e(f.get("title") or f["id"]), e(kind), yn("parsed"), yn("linked_as_note"), yn("simulated_as_input"), yn("used_in_draft"), dts, e(why_)])
        o.append(K.table(x("findings", lang), [x("id", lang), x("cat", lang), x("parsed", lang), x("linked", lang), x("sim", lang), x("used", lang), x("dates", lang), x("why", lang)], fr, numeric_from=9))
        if r.get("duplicate_sources"):
            o.append(f'<p class="mut">{e(x("dup", lang))}{_frtypo.colon(lang)} {e(json.dumps(r["duplicate_sources"]))}</p>')
        if r.get("unprocessed_report_sections"):
            o.append(f'<details><summary>{e(x("omitted", lang))}</summary><p class="mut">{e(", ".join(r["unprocessed_report_sections"]))}</p></details>')
    o.append(_form(lang, csrf))
    return K.shell(lang, x("title", lang), "desk", "".join(o), {"report": name} if name else {}, None)


def _source_cell(desk, lang, s_) -> str:
    """R03-52 xk (XK-FN50-ORIGIN-01): one source of a finding — its dates as the report states them ("not stated" when it does not), then
    a link to each verified local copy of the exact address (the bytes match their fetch log; WA.all_snapshots, the importer's own roots),
    or, when there is none, that no local copy is on file (no link). Read only."""
    e = K.esc; ns = x("ns", lang); d = lambda k: e(str(s_.get(k))) if s_.get(k) else e(ns)
    out = f'{e(x("pub", lang))} {d("publication_date")}, {e(x("ev", lang))} {d("event_date")}, {e(x("ret", lang))} {d("retrieved_at")}'
    url = s_.get("url")
    if not url:
        return out
    snaps = WA.all_snapshots(str(url), B._roots(desk)) if str(url).startswith("https://") else []
    if not snaps:
        return out + f' — {e(x("nocopy", lang))}'
    links = [f'<a href="{e(K.href("/source", lang, {"url": url, "sha": sn["sha256"]}))}">{e(x("copy", lang))} {e(sn["sha256"][:12])}</a>'
             for sn in sorted(snaps, key=lambda z: (str(z.get("retrieved_at")), z["sha256"]))]
    return out + " — " + ", ".join(links)


def _reason(s_, lang) -> str:                                           # R03-44 yf: the importer's reason in the page language (identifiers verbatim)
    from v9.delta import inbox_view as _IV
    return _IV.reason_text(s_ or "", lang)


# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X)
