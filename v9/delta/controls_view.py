"""Research-control panel page (/controls), EN/FR. Plain statements from the configuration and recorded evidence."""
from __future__ import annotations

from v9.delta import controls as CT, desk as K

X = {"en": {"title": "Research controls", "lead": "What this workspace holds, what would need the network, and what was actually tested. Technical detail is expandable.",
            "mode": "Mode", "saved": "Saved locally", "ops": "Operations and network", "op": "Operation", "net": "Network", "where": "Where", "hosted": "Hosted inference",
            "hosted_v": "Disabled — no hosted provider is configured or permitted.", "egress": "Data leaving the machine from the product runtime", "egress_v": "None by design: the server listens on loopback and its pages contain no code that opens an outbound connection. Nothing in the operating system enforces this.",
            "exports": "Where evidence can be exported", "observed": "Observed tests (recorded, with limits)", "none_obs": "No isolated rehearsal has been recorded for this workspace yet.",
            "not": "Not claimed", "fetch": "Public-source fetch in this mode", "pkg": "Download a case package for a thesis from its page (kind=package).",
            "rstate": "Whether these recorded checks count for the installed build", "rsee": "details, newer route-test receipts and what to do on AI Protection"},
     "fr": {"title": "Contrôles de recherche", "lead": "Ce que cet espace contient, ce qui demanderait le réseau et ce qui a réellement été testé. Le détail technique est dépliable.",
            "mode": "Mode", "saved": "Enregistré localement", "ops": "Opérations et réseau", "op": "Opération", "net": "Réseau", "where": "Où", "hosted": "Inférence hébergée",
            "hosted_v": "Désactivée — aucun fournisseur hébergé n’est configuré ni permis.", "egress": "Données quittant la machine depuis l’exécution du produit", "egress_v": "Aucune par conception\u00a0: le serveur écoute en boucle locale et ses pages ne contiennent aucun code qui ouvre une connexion sortante. Rien dans le système d’exploitation ne l’impose.",
            "exports": "Où les preuves peuvent être exportées", "observed": "Tests observés (enregistrés, avec leurs limites)", "none_obs": "Aucune répétition isolée n’a encore été enregistrée pour cet espace.",
            "not": "Non revendiqué", "fetch": "Récupération de sources publiques dans ce mode", "pkg": "Téléchargez un paquet de cas depuis la page d’une thèse (kind=package).",
            "rstate": "Ces vérifications enregistrées comptent-elles pour la version installée", "rsee": "détails, reçus de tests de routes plus récents et que faire, sur Protection IA"}}
FR_OPS = {"none": "aucun", "required": "requis", "would be required": "serait requis", "none (local IPC only)": "aucun (IPC locale seulement)", "this machine": "cette machine",
          # R03-42 wj (R0342-WJ-CLAIM-01): every statement of this page in French on the French page (the status JSON keeps its English values)
          "open a saved thesis, stress grid, notebook, change card or review item": "ouvrir une thèse, une grille de tension, un carnet, une fiche de changement ou un élément de revue enregistrés",
          "replay / verify a case package (package-verify, thesis-verify)": "rejouer / vérifier un paquet de cas (package-verify, thesis-verify)",
          "export workbooks, bundles and case packages": "exporter des classeurs, des paquets de rejeu et des paquets de cas",
          "this machine (download to the browser on loopback)": "cette machine (téléchargement vers le navigateur en boucle locale)",
          "recalculate a workbook copy (LibreOffice, if installed)": "recalculer une copie de classeur (LibreOffice, s’il est installé)",
          "fetch a new public filing or sponsor page": "récupérer un nouveau dépôt public ou une page de promoteur",
          "operator research tools only (not the product server): SEC EDGAR with the operator's configured identity; issuer/sponsor sites with a generic client name; one request per document per action; after a connection failure, HTTP 429 or 5xx the request is retried at most twice, with a pause; a refused address (other HTTP 4xx) is not retried; a cached copy is reused without a request":   # R03-43 xn
              "outils de recherche de l’opérateur seulement (pas le serveur du produit)\u00a0: SEC EDGAR avec l’identité configurée par l’opérateur\u00a0; sites d’émetteurs ou de promoteurs avec un nom de client générique\u00a0; une requête par document et par action\u00a0; après un échec de connexion ou une réponse HTTP 429 ou 5xx, la requête est réessayée au plus deux fois, après une pause\u00a0; une adresse qui refuse (autre réponse HTTP 4xx) n’est pas réessayée\u00a0; une copie en cache est réutilisée sans nouvelle requête",
          "hosted model inference": "inférence par un modèle hébergé",
          "DISABLED — no hosted provider is configured or permitted": "DÉSACTIVÉE — aucun fournisseur hébergé n’est configuré ni permis"}
FR_NOT = {"Canadian data residency or hosting": "résidence des données ou hébergement au Canada", "government endorsement or certification": "approbation ou certification gouvernementale",
          "all-offline development (the development assistant is a cloud service)": "développement entièrement hors ligne (l’assistant de développement est un service infonuagique)",
          "a public open-source release": "une publication publique en source ouverte"}
FR_MODE = {"OFFLINE": "HORS LIGNE", "LOCAL (loopback server; no outbound requests from the runtime)": "LOCAL (serveur en boucle locale\u00a0; aucune requête sortante depuis l’exécution du produit)"}
SAVED = {"thesis_versions": ("thesis versions", "versions de thèse"), "stress_requests": ("stress requests", "demandes de tension"), "notebook_versions": ("notebook versions", "versions de carnet"),
         "change_cards": ("change cards", "fiches de changement"), "review_drafts": ("review drafts", "brouillons de revue"), "workbook_approvals": ("workbook approvals", "approbations de classeur")}


# R03-51 xj (R0351-XJ-CTRLCODE-01): the public-fetch answer in words; the stored status code stays in data-fetch-status for tools
FETCH_WORDS = {"DEFERRED_OFFLINE": {"en": "not made: offline mode is on, so no network request is made and local replay continues",
                                    "fr": "aucune requête\u00a0: le mode hors ligne est activé, aucune requête réseau n’est faite et le rejeu local continue"},
               "NOT_PERFORMED_BY_RUNTIME": {"en": "not made by this program: retrieving a public source is a separate research step, recorded with its own access log",
                                            "fr": "aucune requête par ce programme\u00a0: la récupération d’une source publique est une étape de recherche distincte, consignée avec son propre journal d’accès"}}


def _fetch_line(lang, c) -> str:
    st = CT.request_public_fetch("https://www.sec.gov/")["status"]; wd = FETCH_WORDS.get(st)
    txt = wd["fr" if lang == "fr" else "en"] if wd else ("état non reconnu (voir le détail technique)" if lang == "fr" else "unrecognised state (see the technical detail)")
    return f'<p data-fetch-status="{K.esc(st)}"><strong>{K.esc(x("fetch", lang))}</strong>{c} {K.esc(txt)}</p>'


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def v_controls(desk, lang, q) -> bytes:
    e = K.esc; s = CT.status(desk); f = (lambda v: FR_OPS.get(v, v)) if lang == "fr" else (lambda v: v); c = "\u00a0:" if lang == "fr" else ":"   # R03-42 wj: FR colon
    o = [f'<p class="banner">{e(x("lead", lang))}</p>', f'<p><strong>{e(x("mode", lang))}</strong>{c} {e(FR_MODE.get(s["mode"], s["mode"]) if lang == "fr" else s["mode"])}</p>',
         K.table(x("saved", lang), ["", ""], [[e(SAVED.get(k, (k.replace("_", " "),) * 2)[1 if lang == "fr" else 0]), e(str(v))] for k, v in s["saved"].items()]),
         K.table(x("ops", lang), [x("op", lang), x("net", lang), x("where", lang)], [[e(f(r["operation"])), e(f(r["network"])), e(f(r["where"]))] for r in s["operations"]], numeric_from=9),
         f'<p><strong>{e(x("hosted", lang))}</strong>{c} {e(x("hosted_v", lang))}</p><p><strong>{e(x("egress", lang))}</strong>{c} {e(x("egress_v", lang))}</p>',
         _fetch_line(lang, c),
         f'<p><strong>{e(x("exports", lang))}</strong>{c} {e("le dossier de cet espace" if lang == "fr" else s["exports"]["desk"])} · {e(x("pkg", lang))}</p>']
    ob = s["observed"]
    if ob.get("status") == "RECORD_UNREADABLE":
        o.append(f'<p class="flash" data-observed="UNREADABLE">{e("Un enregistrement de répétition existe, mais il est illisible." if lang == "fr" else "A rehearsal record exists, but it cannot be read.")}</p>')
    elif ob.get("status") == "NO_RECORDED_REHEARSAL":
        o.append(f'<p class="mut">{e(x("none_obs", lang))}</p>')
    else:
        o.append(f'<details open><summary>{e(x("observed", lang))}</summary><ul>' + "".join(f'<li>{e(t["check"])}: {e("PASS" if t["pass"] else "FAIL")}</li>' for t in ob.get("checks", [])) + "</ul>" +
                 f'<p class="mut">{e("; ".join(ob.get("limits", [])))}</p><p class="mut">{e(ob.get("evidence", ""))} · {e(ob.get("environment", ""))}</p></details>')
    if ob.get("status") != "NO_RECORDED_REHEARSAL":                       # R03-44 ya (R0344-YA-CTRL-01): a listed PASS is never shown without whether it belongs to this build
        from v9.delta import protection_view as PV
        rh = PV.rehearsal(desk.root, PV.installed())
        o.append(f'<p data-rehearsal-state="{e(rh["state"])}" data-build-binding="{e(rh.get("build_binding") or "")}"><strong>{e(x("rstate", lang))}</strong>{c} {e(PV.w(rh["state"], lang))}'
                 + (f' · {e(PV.w("observed_at", lang))} {e(PV.safe_text(rh.get("observed_at") or "—", lang, 40))}' if "checks" in rh else "")
                 + f' — <a href="{e(K.href("/protection", lang, {}))}">{e(x("rsee", lang))}</a></p>')
    o.append(f'<details><summary>{e(x("not", lang))}</summary><ul>' + "".join(f"<li>{e(FR_NOT.get(n, n) if lang == 'fr' else n)}</li>" for n in s["not_claimed"]) + "</ul></details>")
    o.append(f'<p><a href="{e(K.href("/protection", lang, {}))}">{e("Protection IA : ce qui est au dossier et ce qui n’a pas été démontré" if lang == "fr" else "AI Protection: what is on record and what has not been shown")}</a></p>')   # R03-31 W03
    return K.shell(lang, x("title", lang), "desk", "".join(o), {}, None)
