"""Cash-use trace page (R03-11 W3). The first binding constraint comes first; a table is always the accessible form of the
trace, the ledger opens on demand. EN/FR, no script, every value escaped. Reading the trace changes nothing."""
from __future__ import annotations

import json

from v9.delta import cashtrace as CT, desk as K, source_view as SV, thesis as T, thesis_view as TV
from v9.delta.contracts import DeltaRefusal

X = {"en": {"title": "Which cash can pay which obligation", "q": "Why can a company report plenty of cash and still fail this payment in the model?",
            "banner": "A trace of the model's own result under the stated inputs. Nothing here changes a record.", "first": "First binding constraint", "unmet": "First point where the condition is not met", "none": "No tested point falls short of the condition.",
            "unknown": "Not computed: inputs are missing", "by": "Cash by type at each period end", "period": "Period", "unres": "Unrestricted", "restr": "Restricted", "cons": "Total cash in the accounts", "gap": "Unmet requirement", "not_cash": "Not cash",
            "undr": "Undrawn facilities are not cash and are never counted: drawing one is new financing.", "ledger": "Period ledger", "acc": "Account", "move": "Movement", "amount": "Amount", "open": "Opening", "close": "Closing",
            "pre": "Release conditions in this case", "cond": "Condition", "st": "Prerequisite status", "unkp": "Exact prerequisites still unknown", "noun": "None recorded", "resolve": "Would be resolved by", "dated": "Dated payments the model knows of", "date": "Date", "payment": "Payment", "policy": "Allocation policy tested", "limits": "Limits",
            "ids": "Technical details", "src": "open source", "dl": "Download the trace (JSON)", "fx": "Fixture: restricted-cash example", "back": "Back to the question", "agg": "Plain arithmetic of all cash in and out (not a test of feasibility)",
            "OPERATING_INFLOW": "operating inflow", "CAPEX_FROM_OPERATIONS": "capital spending paid by operations", "INTEREST": "interest", "PRINCIPAL": "principal", "DEBT_SERVICE_PAID_BY_RESERVE": "paid by a debt-service reserve (reduces the interest and principal above)", "DISTRIBUTION": "dividends and distributions", "USE_BY_RESTRICTED_ACCOUNT": "paid by this restricted account for its eligible use", "TRANSFER_IN": "transfer in", "TRANSFER_OUT": "transfer out"},
     "fr": {"title": "Quelle trésorerie peut payer quelle obligation", "q": "Pourquoi une société peut-elle publier beaucoup de trésorerie et manquer tout de même ce paiement dans le modèle ?",
            "banner": "Une trace du résultat du modèle selon les données indiquées. Rien ici ne modifie un dossier.", "first": "Première contrainte déterminante", "unmet": "Premier point où la condition n'est pas remplie", "none": "Aucun point testé n'est en dessous de la condition.",
            "unknown": "Non calculé : données manquantes", "by": "Trésorerie par type à chaque fin de période", "period": "Période", "unres": "Non affectée", "restr": "Affectée", "cons": "Trésorerie totale des comptes", "gap": "Besoin non couvert", "not_cash": "Pas de la trésorerie",
            "undr": "Les facilités non tirées ne sont pas de la trésorerie et ne sont jamais comptées : les tirer serait un nouveau financement.", "ledger": "Grand livre de la période", "acc": "Compte", "move": "Mouvement", "amount": "Montant", "open": "Ouverture", "close": "Clôture",
            "pre": "Conditions de déblocage de ce dossier", "cond": "Condition", "st": "État de la condition préalable", "unkp": "Conditions préalables encore inconnues", "noun": "Aucune enregistrée", "resolve": "Résolu par", "dated": "Paiements datés connus du modèle", "date": "Date", "payment": "Paiement", "policy": "Politique de répartition testée", "limits": "Limites",
            "ids": "Détails techniques", "src": "ouvrir la source", "dl": "Télécharger la trace (JSON)", "fx": "Jeu d'essai : exemple de trésorerie affectée", "back": "Retour à la question", "agg": "Simple arithmétique de toute la trésorerie entrée et sortie (pas un test de faisabilité)",
            "OPERATING_INFLOW": "entrée d'exploitation", "CAPEX_FROM_OPERATIONS": "investissements payés par l'exploitation", "INTEREST": "intérêts", "PRINCIPAL": "principal", "DEBT_SERVICE_PAID_BY_RESERVE": "payé par une réserve de service de la dette (réduit les intérêts et le principal ci-dessus)", "DISTRIBUTION": "dividendes et distributions", "USE_BY_RESTRICTED_ACCOUNT": "payé par ce compte affecté pour son usage admissible", "TRANSFER_IN": "transfert entrant", "TRANSFER_OUT": "transfert sortant"}}
FX = {"en": {"title": "Restricted cash example (fictional)", "banner": "FICTIONAL fixture, one currency and unit (USD millions). No company or real account.", "lead": "Opening unrestricted cash 40 and restricted project cash 70. An operating inflow of 30 arrives on June 30. On July 1, 50 of eligible project spending and an 80 corporate debt payment fall due.",
             "res_base": "Without a release, the 70 unrestricted cash cannot cover the 80 payment: short by 10. Restricted cash left after project spending: 20.", "agg_note": "Adding everything gives +10, but that arithmetic does not make the corporate payment feasible.",
             "variants": "Compare", "base": "No release", "timely": "Release of 20 by June 30", "late": "Release of 20 only on July 2", "unknown": "Release with an unknown condition", "binding": "Binding contract restriction", "hypothetical_policy": "Hypothetical policy change (not a source fact)",
             "first": "First payment that fails", "runs": "Runs", "r_order": "Order", "r_unk": "Unknown conditions included", "r_res": "Result", "r_first": "First unmet payment", "short": "short by", "funded": "All payments funded.", "end": "Balances at the end", "ev": "Event", "use": "Use", "paid": "Paid", "elig": "Eligible accounts, in the order used", "rest": "Restriction basis", "CONTRACT": "binding contract clause", "SOURCE_DISCLOSED": "stated in a source", "SCENARIO_POLICY": "hypothetical scenario rule, not a source fact", "IMPLEMENTATION_LIMIT": "no restriction stated (model convention)",
             "unknown_st": "Unknown: the answer depends on a prerequisite nobody has stated. Both results are shown; neither is assumed.", "same": "Depends on the order of events on the same day; both orders are shown.", "conserve": "The transfer moves cash between accounts; total cash is unchanged.", "alloc": "Allocation analysis (tested allocations only)", "dep": "The result depends on which account pays first.", "ind": "The result does not depend on which account pays first."},
      "fr": {"title": "Exemple de trésorerie affectée (fictif)", "banner": "Jeu d'essai FICTIF, une seule devise et unité (millions USD). Aucune société, aucun compte réel.", "lead": "Trésorerie non affectée d'ouverture 40 et trésorerie de projet affectée 70. Une entrée d'exploitation de 30 arrive le 30 juin. Le 1er juillet, 50 de dépenses de projet admissibles et 80 de paiement de dette d'entreprise sont dus.",
             "res_base": "Sans déblocage, les 70 de trésorerie non affectée ne couvrent pas le paiement de 80 : il manque 10. Trésorerie affectée restante après les dépenses de projet : 20.", "agg_note": "Tout additionner donne +10, mais cette arithmétique ne rend pas le paiement d'entreprise faisable.",
             "variants": "Comparer", "base": "Sans déblocage", "timely": "Déblocage de 20 au plus tard le 30 juin", "late": "Déblocage de 20 seulement le 2 juillet", "unknown": "Déblocage à condition inconnue", "binding": "Restriction contractuelle contraignante", "hypothetical_policy": "Changement de politique hypothétique (pas un fait source)",
             "first": "Premier paiement non couvert", "runs": "Exécutions", "r_order": "Ordre", "r_unk": "Conditions inconnues incluses", "r_res": "Résultat", "r_first": "Premier paiement non couvert", "short": "manque de", "funded": "Tous les paiements sont couverts.", "end": "Soldes à la fin", "ev": "Événement", "use": "Usage", "paid": "Payé", "elig": "Comptes admissibles, dans l'ordre utilisé", "rest": "Fondement de la restriction", "CONTRACT": "clause contractuelle contraignante", "SOURCE_DISCLOSED": "indiqué dans une source", "SCENARIO_POLICY": "règle de scénario hypothétique, pas un fait source", "IMPLEMENTATION_LIMIT": "aucune restriction indiquée (convention du modèle)",
             "unknown_st": "Inconnu : la réponse dépend d'une condition préalable que personne n'a indiquée. Les deux résultats sont affichés ; aucun n'est supposé.", "same": "Dépend de l'ordre des événements le même jour ; les deux ordres sont affichés.", "conserve": "Le transfert déplace la trésorerie entre comptes ; la trésorerie totale ne change pas.", "alloc": "Analyse de répartition (répartitions testées seulement)", "dep": "Le résultat dépend du compte qui paie en premier.", "ind": "Le résultat ne dépend pas du compte qui paie en premier."}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def fx(k, lang):
    return FX["fr" if lang == "fr" else "en"][k]


# R03-44 yj (YJ-TRACEFX-01): the fictional restricted-cash example (cashtrace.fixture, generated at each request) named its events and its
# account restrictions in English on the French page; the page now shows them in French (the fixture and its JSON keep their English labels)
FX_LABELS_FR = {"corporate debt payment": "paiement de dette de la société", "eligible project spending": "dépenses de projet admissibles", "operating inflow": "entrée d'exploitation",
                "hypothetical release by June 30": "déblocage hypothétique au plus tard le 30 juin", "hypothetical release on July 2": "déblocage hypothétique le 2 juillet",
                "payment, same date": "paiement, même date", "receipt, same date": "encaissement, même date", "release subject to an unknown condition": "déblocage soumis à une condition inconnue",
                "FICTIONAL contract clause: project cash may pay project spending only": "Clause contractuelle FICTIVE : la trésorerie de projet ne peut payer que les dépenses de projet",
                "HYPOTHETICAL policy change, not a source fact: project cash may also pay corporate debt": "Changement de politique HYPOTHÉTIQUE, pas un fait sourcé : la trésorerie de projet peut aussi payer la dette de la société"}
RUNS_ST = {"en": {"HOLDS": "holds", "FAILS": "fails", "UNRESOLVED": "unresolved"}, "fr": {"HOLDS": "tient", "FAILS": "échoue", "UNRESOLVED": "non résolu"}}


def fxl(v, lang):
    return FX_LABELS_FR.get(v, v) if lang == "fr" and isinstance(v, str) else v


# R03-48 wj (R0348-WJ-TRACEFX-01): the fixture's account and use keys (project_cash, corporate_debt) and the tested order (PAYMENTS_FIRST)
# were shown as identifiers; they are shown in words, the key stays in data-key. Display only: the fixture and its results are unchanged.
FX_KEYS = {"en": {"unrestricted": "unrestricted cash", "project_cash": "restricted project cash", "project_spend": "project spending", "corporate_debt": "corporate debt payment",
                  "PAYMENTS_FIRST": "payments before receipts on the same day", "RECEIPTS_FIRST": "receipts before payments on the same day", "receipt": "receipt", "transfer": "transfer", "payment": "payment"},
           "fr": {"unrestricted": "trésorerie non affectée", "project_cash": "trésorerie de projet affectée", "project_spend": "dépenses de projet", "corporate_debt": "paiement de la dette de la société",
                  "PAYMENTS_FIRST": "paiements avant encaissements le même jour", "RECEIPTS_FIRST": "encaissements avant paiements le même jour", "receipt": "encaissement", "transfer": "virement", "payment": "paiement"}}


def fxk(k, lang) -> str:
    return FX_KEYS["fr" if lang == "fr" else "en"].get(k, k) if isinstance(k, str) else k


def _load(desk, lang, tkr, q):
    got = TV.load(desk, tkr, q)
    if got is None:
        raise DeltaRefusal("DESK", "no thesis for this company")
    st, tid, rec, case = got
    return st, tid, rec, rec["spec"], case


def result(desk, lang, tkr, q):
    st, tid, rec, spec, case = _load(desk, lang, tkr, q)
    return tid, rec, spec, case, CT.trace_engine(spec, case)


def export(desk, lang, tkr, q) -> bytes:
    tid, rec, spec, case, tr = result(desk, lang, tkr, q)
    blob = dict(tr, thesis={"id": tid, "version": rec["version"], "spec_digest": spec["spec_digest"], "case_digest": spec["case"]["digest"]}, assumptions=None, rights="reference only: no archived document is included", authority="NONE")
    return (json.dumps(blob, indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n").encode("utf-8")


def _unit(spec, lang):
    return TV.unit_label(spec, lang)


def v_trace(desk, lang, tkr, q) -> bytes:
    e = K.esc
    try:
        tid, rec, spec, case, tr = result(desk, lang, tkr, q)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, x("title", lang), "thesis", f'{K.refusal_html(exc, lang)}', {}, tkr), exc)
    u = _unit(spec, lang); o = [f'<p class="banner">{e(x("q", lang))}</p>', f'<p class="mut">{e(x("banner", lang))}</p>', f'<p><strong>{e(tid)} v{e(rec["version"])}</strong> · {e(A_stmt(spec, lang))}</p>']
    fu = tr["first_unmet"]
    if fu["state"] == "UNMET":
        o.append(f'<h2>{e(x("first", lang))}</h2><p class="chg" style="font-size:1.1em"><strong>{e(x("unmet", lang))}</strong>{_frtypo.colon(lang)} {e(fu["period"])} · {e(TV._n(fu["margin"], lang))} {e(u)}</p>')
    elif fu["state"] == "UNKNOWN":
        o.append(f'<h2>{e(x("first", lang))}</h2><p class="chg"><strong>{e(x("unknown", lang))}</strong>{_frtypo.colon(lang)} {e(", ".join(fu["missing"]))}</p>')
    else:
        o.append(f'<h2>{e(x("first", lang))}</h2><p>{e(x("none", lang))} {e(fu.get("period") or "")}{_frtypo.colon(lang)} {e(TV._n(fu.get("margin"), lang))} {e(u)}</p>')
    if tr["unknown_prerequisites"]:
        o.append(f'<p class="flash" role="status"><strong>{e(x("unkp", lang))}</strong>{_frtypo.colon(lang)} {e(", ".join(sorted({p["condition"] + " / " + p["prerequisite"] for p in tr["unknown_prerequisites"]})))}</p>')
    rows = []
    for p in tr["periods"]:
        if p["status"] != "COMPUTED":
            rows.append([e(p["period"]), e(x("unknown", lang)), e(", ".join(p.get("missing") or [])), "", ""]); continue
        rows.append([e(p["period"]), e(TV._n(p["unrestricted_close"], lang)), e(TV._n(p["restricted_close"], lang)), e(TV._n(p["consolidated_close"], lang)), e(TV._n(p["unrestricted_gap"], lang))])
    o.append(K.table(f'{x("by", lang)} ({u})', [x("period", lang), x("unres", lang), x("restr", lang), x("cons", lang), x("gap", lang)], rows))
    o.append(f'<p class="mut">{e(x("undr", lang))}</p>')
    if tr["not_cash"]:
        o.append(f'<p class="mut"><strong>{e(x("not_cash", lang))}</strong>{_frtypo.colon(lang)} {e(_frtypo.sep(lang).join(K.L(n.get("label"), lang) if n.get("label") else str(n.get("key")) for n in tr["not_cash"]))}</p>')
    if tr["dated_payments"]:
        o.append(K.table(f'{x("dated", lang)} ({u})', [x("date", lang), x("payment", lang), x("amount", lang)], [[e(d["date"]), e(d["label"]), e(TV._n(d["amount"], lang))] for d in tr["dated_payments"]], numeric_from=2))
    for p in tr["periods"]:
        if p["status"] != "COMPUTED":
            continue
        ledger = []
        for a in p["accounts"]:
            ledger.append([e(a["account"]), e(x("open", lang)), e(TV._n(a["opening"], lang))])
            for m in a["movements"]:
                extra = f' ({e(m.get("counterparty"))})' if m.get("counterparty") else ""
                ledger.append(["", e(x(m["kind"], lang)) + extra, e(TV._n(m["amount"], lang))])
            ledger.append(["", e(x("close", lang)), f'<strong>{e(TV._n(a["closing"], lang))}</strong>'])
        o.append(f'<details><summary>{e(x("ledger", lang))} {e(p["period"])} ({e(u)})</summary>' + K.table(x("ledger", lang), [x("acc", lang), x("move", lang), x("amount", lang)], ledger) + "</details>")
    if tr["prerequisites"]:
        rows2 = []
        for p in tr["prerequisites"]:
            st = _frtypo.sep(lang).join(f'{TV.tr(q_["text"], lang)}{_frtypo.colon(lang)} {TV.x(q_["observed"], lang)}' for q_ in p["prerequisites"]) or "—"
            rows2.append([e(p["condition"]), e(p["account"]), e(st), e("; ".join(str(TV.tr(q_.get("resolves_with"), lang)) for q_ in p["prerequisites"] if q_.get("resolves_with")))])
        o.append(K.table(x("pre", lang), [x("cond", lang), x("acc", lang), x("st", lang), x("resolve", lang)], rows2, numeric_from=9))
    o.append(f'<p><strong>{e(x("policy", lang))}</strong>{_frtypo.colon(lang)} {e(TV.tr(tr["allocation_policy"]["statement"], lang))}</p>')
    o.append(f'<details><summary>{e(x("limits", lang))}</summary><ul>' + "".join(f"<li>{e(TV.tr(l_, lang))}</li>" for l_ in tr["limits"]) + "</ul></details>")
    o.append(f'<details><summary>{e(x("ids", lang))}</summary><p class="mut">{e(tr["input_bundle_digest"])} · {e(tr["trace_digest"])} · {e(tr["cross_check"])}</p></details>')
    o.append(f'<p><a href="{e(K.href("/thesis/trace.json", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(x("dl", lang))}</a> · <a href="{e(K.href("/thesis", lang, {"company": tkr, "tid": tid, "v": rec["version"]}))}">{e(x("back", lang))}</a> · <a href="{e(K.href("/thesis/trace", lang, {"fixture": "base"}))}">{e(x("fx", lang))}</a></p>')
    return K.shell(lang, x("title", lang), "thesis", "".join(o), {"company": tkr, "tid": tid, "v": rec["version"]}, tkr)


def A_stmt(spec, lang):
    from v9.delta import authoring as A
    return A.statement_page(spec, lang)


def v_fixture(lang, q) -> bytes:
    e = K.esc; var = (q.get("fixture", ["base"])[0] or "base"); var = var if var in ("base", "timely", "late", "unknown", "binding", "hypothetical_policy") else "base"
    lg = CT.fixture(var); r_ = CT.ledger(lg); b = r_["base"]; o = [f'<p class="banner">{e(fx("banner", lang))}</p>', f'<p>{e(fx("lead", lang))}</p>']
    links = [f'<a href="{e(K.href("/thesis/trace", lang, {"fixture": v}))}"{" aria-current=true" if v == var else ""}>{e(fx(v, lang))}</a>' for v in ("base", "timely", "late", "unknown", "binding", "hypothetical_policy")]
    o.append(f'<p><strong>{e(fx("variants", lang))}</strong>{_frtypo.colon(lang)} ' + " · ".join(links) + "</p>")
    if r_["status"] == "UNKNOWN_DEPENDS_ON_PREREQUISITE":
        o.append(f'<p class="flash" role="status"><strong>{e(fx("unknown_st", lang))}</strong></p>')
    elif r_["status"] == "DEPENDS_ON_SAME_DAY_ORDER":
        o.append(f'<p class="flash" role="status"><strong>{e(fx("same", lang))}</strong></p>')
    fu = b["first_unmet"]
    if fu:
        o.append(f'<h2>{e(fx(var, lang))}</h2><p class="chg" style="font-size:1.1em"><strong>{e(fx("first", lang))}</strong>{_frtypo.colon(lang)} {e(fxl(fu["label"], lang))} ({e(fu["date"])}) {e(fx("short", lang))} {e(TV._n(fu["shortfall"], lang))}</p>')
    else:
        o.append(f'<h2>{e(fx(var, lang))}</h2><p><strong>{e(fx("funded", lang))}</strong></p>')
    if var == "base":
        o.append(f'<p>{e(fx("res_base", lang))}</p>')
    o.append(f'<p class="mut">{e(x("agg", lang))}{_frtypo.colon(lang)} {e(TV._n(b["aggregate_end"], lang))}. {e(fx("agg_note", lang)) if var == "base" else ""}</p>')
    if any(row["kind"] == "transfer" for row in b["rows"]):
        o.append(f'<p class="mut">{e(fx("conserve", lang))}</p>')
    rows = []
    for row in b["rows"]:
        mv = _frtypo.sep(lang).join(f'{fxk(m["account"], lang)}{_frtypo.colon(lang)} {TV._n(m["delta"], lang)}' for m in row["movements"])
        rows.append([e(row["date"]), e(fxl(row["label"], lang)), f'<span data-key="{e(row.get("use", row["kind"]))}">{e(fxk(row.get("use", row["kind"]), lang))}</span>', e(TV._n(row["amount"], lang)), e(mv), e(TV._n(row.get("shortfall"), lang) if row.get("shortfall") else "—"), e(" · ".join(f'{fxk(k, lang)}{_frtypo.colon(lang)} {TV._n(v, lang)}' for k, v in row["balances_after"].items()))])
    o.append(K.table(f'{fx("ev", lang)}', [x("date", lang), fx("ev", lang), fx("use", lang), x("amount", lang), x("move", lang), fx("short", lang), fx("end", lang)], rows, numeric_from=3))
    o.append(K.table(fx("rest", lang), [x("acc", lang), fx("use", lang), fx("rest", lang)], [[f'<span data-key="{e(a["account"])}">{e(fxk(a["account"], lang))}</span>', e(", ".join(fxk(u_, lang) for u_ in a["allowed_uses"])), e(fx(a["basis"], lang)) + (f'<br><small>{e(fxl(a["ref"], lang))}</small>' if a.get("ref") else "")] for a in r_["restrictions"]], numeric_from=9))
    al = r_.get("allocation")
    if al and al.get("status") == "ANALYSED":
        o.append(f'<p><strong>{e(fx("alloc", lang))}</strong>{_frtypo.colon(lang)} {e(fx("dep", lang) if al["depends_on_policy"] else fx("ind", lang))} ({al["tested_allocations"]})</p>')
    if len(r_["runs"]) > 1:
        o.append(K.table(fx("runs", lang), [fx("r_order", lang), fx("r_unk", lang), fx("r_res", lang), fx("r_first", lang)], [[f'<span data-order="{e(r["order"])}">{e(fxk(r["order"], lang))}</span>', e(", ".join(r["unknown_included"]) or "—"), f'<span data-status="{e(r["status"])}">{e(RUNS_ST["fr" if lang == "fr" else "en"].get(r["status"], r["status"]))}</span>', e(fxl((r["first_unmet"] or {}).get("label", "—"), lang))] for r in r_["runs"]], numeric_from=9))     # R03-44 yj (YJ-TRACEFX-01): headers were English on both pages
    return K.shell(lang, fx("title", lang), "desk", "".join(o), {"fixture": var}, None)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, FX)
_frtypo.fr_values(FX_LABELS_FR)
