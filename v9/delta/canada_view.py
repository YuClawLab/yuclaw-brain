"""TSX/CAD energy & resources pages (R03 C5): ETF list → card (exposure, what dominates it, dated fees, distributions,
holdings date, unknowns, look-through) → compare up to three → company card → the company's executable thesis.
Read-only over desk/canada/CATALOG_v*.json. EN/FR, no script, every value escaped."""
from __future__ import annotations

import json

from v9.delta import dated_evidence as _DE, desk as K, etf          # R03-44 yh (R0344-YH-FXMARK-01): one hedging-stated rule for card and compare
from v9.delta.contracts import DeltaRefusal

X = {"en": {"canada": "Canada: TSX energy & resources", "etfs": "TSX/CAD ETFs", "companies": "Leading-company research candidates", "pool": "Pool", "energy": "Energy", "resources": "Resources",
            "listing": "Listing", "exposure": "Exposure", "structure": "Structure", "holdings": "Holdings", "verified": "verified", "unverified": "unverified", "open": "Open",
            "dominates": "What dominates it", "fees": "Fee components (as published)", "fee_note": "MER already includes the management fee; components are never added together here.",
            "dist": "Distribution policy", "fx": "Currency hedging", "hold_date": "Holdings date", "complete": "complete sponsor file", "partial": "partial (top positions only)",
            "unknown": "Not known", "lt": "Which holdings are modeled", "issuer": "Issuer", "weight": "Weight (%)", "status": "Coverage", "modeled": "modeled (company thesis)", "unmodeled": "held, no company model",
            "unmatched": "no issuer key", "not_shown": "not shown in this snapshot", "cash_other": "cash and other", "thesis": "Open the company thesis", "compare": "Compare (up to three)",
            "cmp_note": "Side by side with each field's own date. No performance ranking: the retrieved figures do not share one measure, interval and basis.",
            "overlap": "Holdings overlap", "ov_ok": "Overlap on {d}: {p}% (sum of the smaller weight of each common issuer; complete same-date physical snapshots).", "ov_no": "Overlap not computed: {r}",
            "impact": "A company cash shortfall does not imply an equal fall in the share price or the ETF. Estimating a market impact would need a valuation model, prices and correlations — not built here.",
            "company": "Company card", "line": "TSX/CAD line", "evidence": "Evidence", "reporting": "Reporting currency", "in_etfs": "Held in", "card_status": "Card status",
            "gaps": "Gaps", "obs": "Sourced observations", "age": "Data age", "lead": "Owner lead (observed on the Mac, not verified on this machine)", "lead_raw": "values as recorded by the lead, not archived evidence", "not_input": "Broader issuer measure (includes projects in development and equity contributions): shown as evidence, never used as a capex input without a reconciliation.", "ccy_ev": "Reporting currency, from the document itself", "sic": "'ollars' [sic] in the original document",  "na": "unavailable", "why": "why", "next": "next source",
            "selection": "Representative sector coverage, not a size or buy ranking.", "cov3": "Covered weight by level", "cov_linked": "linked to a company thesis", "cov_evaluated": "evaluated at the current version", "cov_owner_reviewed": "owner-reviewed", "corp": "Corporate actions", "draft": "Research draft — sources retrieved 4–5 Nov 2026 (each field shows its own date); nothing is owner-approved."},
     "fr": {"canada": "Canada\u00a0: énergie et ressources du TSX", "etfs": "FNB TSX en CAD", "companies": "Sociétés candidates pour la recherche", "pool": "Groupe", "energy": "Énergie", "resources": "Ressources",
            "listing": "Inscription", "exposure": "Exposition", "structure": "Structure", "holdings": "Positions", "verified": "vérifiée", "unverified": "non vérifiée", "open": "Ouvrir",
            "dominates": "Ce qui domine", "fees": "Composantes de frais (telles que publiées)", "fee_note": "Le RFG inclut déjà les frais de gestion\u00a0; les composantes ne sont jamais additionnées ici.",
            "dist": "Politique de distribution", "fx": "Couverture de change", "hold_date": "Date des positions", "complete": "fichier complet du gestionnaire", "partial": "partiel (principales positions seulement)",
            "unknown": "Inconnu", "lt": "Quelles positions sont modélisées", "issuer": "Émetteur", "weight": "Poids (%)", "status": "Couverture", "modeled": "modélisée (thèse de société)", "unmodeled": "détenue, sans modèle",
            "unmatched": "sans clé d'émetteur", "not_shown": "non montré dans cet instantané", "cash_other": "trésorerie et autres", "thesis": "Ouvrir la thèse de la société", "compare": "Comparer (trois au plus)",
            "cmp_note": "Côte à côte avec la date de chaque champ. Aucun classement de rendement\u00a0: les chiffres récupérés n'ont pas la même mesure, période et base.",
            "overlap": "Chevauchement des positions", "ov_ok": "Chevauchement au {d}\u00a0: {p} % (somme du plus petit poids de chaque émetteur commun\u00a0; instantanés complets à la même date).", "ov_no": "Chevauchement non calculé\u00a0: {r}",
            "impact": "Un manque de trésorerie d'une société n'implique pas une baisse égale du cours ou du FNB. Estimer un effet de marché exigerait un modèle d'évaluation, des cours et des corrélations — non construit ici.",
            "company": "Fiche de société", "line": "Ligne TSX en CAD", "evidence": "Preuve", "reporting": "Devise de présentation", "in_etfs": "Détenue dans", "card_status": "État de la fiche",
            "gaps": "Lacunes", "obs": "Observations sourcées", "age": "Âge des données", "lead": "Piste du propriétaire (observée sur le Mac, non vérifiée sur cette machine)", "lead_raw": "valeurs telles que notées par la piste, pas une preuve archivée", "not_input": "Mesure plus large de l'émetteur (inclut projets en développement et apports aux participations)\u00a0: affichée comme preuve, jamais utilisée comme donnée d'investissement sans rapprochement.", "ccy_ev": "Devise de présentation, selon le document lui-même", "sic": "« ollars » [sic] dans le document original",  "na": "indisponible", "why": "raison", "next": "source suivante",
            "selection": "Couverture sectorielle représentative, pas un classement par taille ni une recommandation.", "cov3": "Poids couvert par niveau", "cov_linked": "liée à une thèse de société", "cov_evaluated": "évaluée à la version actuelle", "cov_owner_reviewed": "revue par le propriétaire", "corp": "Opérations sur titres", "draft": "Brouillon de recherche — sources récupérées les 4 et 5 nov. 2026 (chaque champ indique sa date)\u00a0; rien n'est approuvé."}}


PFR = (("MER (includes the management fee)", "RFG (inclut les frais de gestion)"), ("management fee", "frais de gestion"), ("adjusted MER", "RFG ajusté"),
       ("MER (as reported)", "RFG (publié)"), ("not stated on the page; retrieved", "non indiquée sur la page\u00a0; récupéré le"), ("(product page)", "(page du produit)"),
       ("NOT_STATED_ON_PRODUCT_PAGE (not inferred from the CAD trading line)", "NON INDIQUÉE sur la page (non déduite de la ligne en CAD)"), ("NOT_STATED_IN_ETF_FACTS", "NON INDIQUÉE dans l’Aperçu du FNB"),
       ("Quarterly", "Trimestrielle"), ("Semi-Annual", "Semestrielle"), ("Annual", "Annuelle"), ("hedging policy (not stated)", "politique de couverture (non indiquée)"),
       ("MER reporting period", "période du RFG"), ("common-date total return series for comparison", "série de rendements totaux à date commune"),
       ("current holdings (only 30 Nov 2025 top 10 retrieved)", "positions actuelles (seulement les 10 principales au 30 nov. 2025)"), ("current MER", "RFG actuel"),
       ("holdings dated 2025-11-30; not current", "positions datées du 2025-11-30\u00a0; non actuelles"), ("ETF Facts dated 2026-01-23 (fund year to 2025)", "Aperçu du FNB daté du 2026-01-23 (exercice 2025)"),
       ("ETF Facts dated 2026-01-23", "Aperçu du FNB daté du 2026-01-23"))



STRUCTURE_L = {"physical_equity": ("Physical equities", "Actions détenues directement"),             # R03-52 xj (R0352-XJ-NAMES-02): etf.STRUCTURES shown
               "synthetic_total_return_swap": ("Synthetic (total-return swap)", "Synthétique (swap de rendement total)"),   # by label; the key stays the
               "covered_call_equity": ("Equities with covered calls", "Actions avec options d’achat couvertes"),            # stored value
               "physical_unknown": ("Physical (holdings not stated)", "Physique (positions non indiquées)")}


def structure_label(k, lang) -> str:
    return STRUCTURE_L[k][1 if lang == "fr" else 0] if k in STRUCTURE_L else k

def cf(v, lang):
    """French display of the catalog's fixed phrases; values, tickers and identifiers are untouched."""
    v = "" if v is None else str(v)
    if lang == "fr":
        from v9.delta.i18n_fr import fr as _fr
        t_ = _fr(v)
        if t_ != v:
            return _nbsp(t_)
        for a, b in PFR:
            v = v.replace(a, b)
        return _nbsp(v)
    return v


NBSP = "\u00a0"                                                               # R03-42 wf: usable inside f-string expressions on Python 3.10


def _nbsp(t: str) -> str:
    """R03-40 wb: a French phrase's colon after a word takes a no-break space (shared phrase tables write a plain space).
    R03-42 wf (WF-01): the same for ; ! ? (French typography: a no-break space before each double punctuation mark)."""
    import re
    return re.sub(r"(?<=\S) ([:;!?])(?=\s|$)", "\u00a0\\1", t)


X["en"].update({"held_fund": "held through another fund (not looked through)", "swap_ref": "Swap reference exposure (synthetic fund; not holdings)", "underlying": "Sponsor's underlying table (separate; never added to the direct table)",
                "dist_hist": "Distribution history (as published)", "perf": "Sponsor performance table (as published; not ranked)", "owner_snap": "Owner's October snapshot (historical, unverified) and today's page",
                "id_ev": "Identity evidence (product page)", "excluded": "Not admitted", "allocs": "Sponsor allocation tables", "field": "Field", "owner": "Owner snapshot", "page": "Archived page",
                "recon": "Reconciliation", "amount": "Amount per unit", "ex_date": "Ex-date", "pay_date": "Payment date", "period": "Period", "rows_on_page": "rows on the page", "share_class": "Share class",
                "structure_ev": "Structure evidence", "lead_res": "Lead resolution", "dated": "Dated sponsor fields", "eq_only": "equities only; positions held through funds are listed separately below"})
X["fr"].update({"held_fund": "détenu via un autre fonds (non transparisé)", "swap_ref": "Exposition de référence du swap (fonds synthétique\u00a0; pas des positions)", "underlying": "Tableau sous-jacent du promoteur (distinct\u00a0; jamais additionné au tableau direct)",
                "dist_hist": "Historique des distributions (tel que publié)", "perf": "Tableau de rendement du promoteur (tel que publié\u00a0; non classé)", "owner_snap": "Instantané d'octobre du propriétaire (historique, non vérifié) et page actuelle",
                "id_ev": "Preuve d'identité (page du produit)", "excluded": "Non admis", "allocs": "Tableaux de répartition du promoteur", "field": "Champ", "owner": "Instantané du propriétaire", "page": "Page archivée",
                "recon": "Rapprochement", "amount": "Montant par part", "ex_date": "Date ex-dividende", "pay_date": "Date de paiement", "period": "Période", "rows_on_page": "lignes sur la page", "share_class": "Catégorie de parts",
                "structure_ev": "Preuve de structure", "lead_res": "Résolution de la piste", "dated": "Champs datés du promoteur", "eq_only": "actions seulement\u00a0; les positions détenues via des fonds sont indiquées séparément ci-dessous"})


X["en"].setdefault("practice", "Practice (fictional)"); X["fr"].setdefault("practice", "Exercice (fictif)")     # R03-15: the practice catalog's pool (crawl found the list page failing)


def _c(lang) -> str:
    """R03-40 wb: a label's colon in the page's typography (French: a no-break space before it)."""
    return "\u00a0:" if lang == "fr" else ":"


def x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


def catalog(desk) -> dict:
    d = desk.root / "canada"
    try:
        cur = (d / "CURRENT.txt").read_text().strip()
        if not cur.startswith("CATALOG_v") or "/" in cur:
            raise DeltaRefusal("DESK", "bad catalog pointer")
        c = json.loads((d / cur).read_text())
    except (OSError, ValueError):                                              # R03-38 W10: typed, and the message names no folder
        raise DeltaRefusal("DESK", "the company catalog of this workspace is missing, unreadable or malformed; nothing was changed") from None
    if not isinstance(c, dict):
        raise DeltaRefusal("DESK", "the company catalog of this workspace is malformed; nothing was changed")
    return c | {"_file": cur}


def _shell(lang, title, body, q):
    return K.shell(lang, title, "canada", body, q)


def v_list(desk, lang, q) -> bytes:
    c = catalog(desk); e = K.esc; out = [f'<p class="banner">{e(x("draft", lang))}</p>']
    pools = ("energy", "resources") + tuple(sorted({cd.get("pool") for cd in c["etfs"].values()} - {"energy", "resources", None}))   # R03-52 xk (XK-NAV-ETF-01): every pool that
    for pool in pools:                                                          # holds an ETF gets its table (the practice pool's cards were never linked)
        rows = []
        for t, cd in sorted(c["etfs"].items()):
            if cd["pool"] != pool:
                continue
            h = cd.get("holdings"); ver = cd["listing_id"].startswith("XTSE:")
            rows.append([f'<a href="{e(K.href("/canada/etf", lang, {"t": t}))}">{e(t)}</a>', e(cf(cd["exposure"], lang)), e(structure_label(cd["structure"], lang)),
                         e(f'{cd["listing_id"]} ({x("verified", lang) if ver else x("unverified", lang)})'),
                         e(f'{h["as_of"]} · {x("complete", lang) if h["completeness"] == "COMPLETE" else x("partial", lang)}' if h else x("na", lang))])
        out.append(K.table(f'{x("etfs", lang)} — {x(pool, lang)}', ["ETF", x("exposure", lang), x("structure", lang), x("listing", lang), x("holdings", lang)], rows, numeric_from=9))
    nbl = "Carnet d’exposition aux FNB (privé)" if lang == "fr" else "ETF exposure notebook (private)"
    inl = "Ce qui a changé (fiches de changement)" if lang == "fr" else "What changed (change cards)"
    out.append(f'<p><a href="{e(K.href("/notebook", lang, {}))}">{e(nbl)}</a> · <a href="{e(K.href("/inbox", lang, {}))}">{e(inl)}</a> · <a href="{e(K.href("/review/workspace", lang, {}))}">{e("Revue" + _c(lang) + " ce qui demande votre jugement" if lang == "fr" else "Review: what needs your judgment")}</a> · <a href="{e(K.href("/controls", lang, {}))}">{e("Contrôles de recherche" if lang == "fr" else "Research controls")}</a> · <a href="{e(K.href("/protection", lang, {}))}">{e("Protection IA" if lang == "fr" else "AI Protection")}</a></p>')
    out.append(f'<form method="get" action="/canada/compare" class="noprint"><input type="hidden" name="lang" value="{lang}"><fieldset><legend>{e(x("compare", lang))}</legend><div class="grid">' +
               "".join(f'<label>ETF {i}<br><select name="t{i}"><option value="">—</option>' + "".join(f'<option>{e(t)}</option>' for t in sorted(c["etfs"])) + '</select></label>' for i in (1, 2, 3)) +
               f'</div><p><button type="submit">{e(x("compare", lang))}</button></p></fieldset></form>')
    rows = [[f'<a href="{e(K.href("/canada/company", lang, {"t": t}))}">{e(t)}</a>', e(cc["name"]), e(x(cc["pool"], lang)), e((cc.get("listing") or {}).get("listing_id") or x("unverified", lang)), e(cf(cc.get("card_status"), lang) if cc.get("card_status") else x("unverified", lang))]
            for t, cc in c["companies"].items()]
    out.append(K.table(x("companies", lang), ["", "", x("pool", lang), x("line", lang), x("card_status", lang)], rows, numeric_from=9) + f'<p class="mut">{e(x("selection", lang))}</p>')
    out.append(universe_html(c, lang))                                               # R03-45 zh (s30): the limits of this research universe, fixed denominators
    return _shell(lang, x("canada", lang), "".join(out), {})


def _lt_table(c, lt, lang):
    e = K.esc
    rows = [[e(x("modeled", lang)), e(K.num(lt["modeled_weight"], lang, 2))], [e(x("unmodeled", lang)), e(K.num(lt["unmodeled_weight"], lang, 2))],
            [e(x("unmatched", lang)), e(K.num(lt["unmatched_weight"], lang, 2))], [e(x("cash_other", lang)), e(K.num(lt["cash_and_other_weight"], lang, 2))]]
    if lt.get("cash_and_other_weight") not in (None, "0") and "cash_weight" in lt:   # R03-45 zh: cash, derivatives, collateral and unclassified kept apart
        rows += [[e(zh(k_, lang)), f'<span data-lt-part="{f_}">{e(K.num(lt[f_], lang, 2))}</span>'] for k_, f_ in (("of_cash", "cash_weight"), ("of_deriv", "derivative_weight"), ("of_coll", "collateral_weight"), ("of_other", "other_unclassified_weight"))]
    if lt.get("held_fund_weight") not in (None, "0"):
        rows.append([e(x("held_fund", lang)), e(K.num(lt["held_fund_weight"], lang, 2))])
    if lt["completeness"] == "PARTIAL":
        rows.append([e(x("not_shown", lang)), e(K.num(lt["not_shown_weight"], lang, 2))])
    return K.table(f'{x("lt", lang)} ({lt["as_of"]})', [x("status", lang), x("weight", lang)], rows)


def v_etf(desk, lang, q) -> bytes:
    c = catalog(desk); t = (q.get("t", [""])[0] or "").upper(); e = K.esc
    cd = c["etfs"].get(t)
    if cd is None:
        raise DeltaRefusal("DESK", "unknown ETF")
    out = [f'<p class="banner">{e(x("draft", lang))}</p><p><strong>{e(cf(cd["exposure"], lang))}</strong> · {e(cd["listing_id"])} · {e(cd.get("sponsor"))}</p>']
    h = cd.get("holdings")
    if h:
        con = etf.concentration(h)
        dom = ", ".join(f"{n} {K.num(wv, lang, 2)}%" for n, wv in con["largest"])
        out.append(f'<h2>{e(x("dominates", lang))}</h2><p>{e(dom)} — top 3 {e(K.num(con["top3"], lang, 2))}% · top 10 {e(K.num(con["top10"], lang, 2))}% ({e(x("hold_date", lang))} {e(h["as_of"])}, '
                   f'{e(x("complete", lang) if h["completeness"] == "COMPLETE" else x("partial", lang))})'
                   + (f' — {e(x("eq_only", lang))}' if any(r.get("asset_class") == "Investment fund" for r in h["rows"]) else "") + '</p>')
        if h["completeness"] != "COMPLETE":
            out.append(f'<p class="flash">{e(cf(h.get("note"), lang))}</p>')
    else:
        out.append(f'<p class="flash">{e(x("holdings", lang))}{_c(lang)} {e(x("na", lang))} — {e(x("why", lang))}{_c(lang)} {e(cf(cd.get("holdings_unavailable"), lang))} · {e(x("next", lang))}{_c(lang)} {e(cf(cd.get("next_source"), lang))}</p>')
    out.append(f'<h2>{e(x("fees", lang))}</h2>' + (K.table(x("fees", lang), ["", x("period", lang), "%"], [[e(cf(f["component"], lang)), e(cf(f.get("period"), lang)), e(K.num(f["value_percent"], lang, 2) if f.get("value_percent") else x("na", lang))] for f in cd["fees"]], numeric_from=2) if cd["fees"] else f'<p>{e(x("na", lang))}</p>') +
               f'<p class="mut">{e(cf(cd["fee_rule"], lang) if cd.get("fee_rule") else x("fee_note", lang))}</p>')
    if any(f.get("definition") for f in cd["fees"]):
        out.append('<p class="mut">' + " ".join(e(_q(f["definition"], lang)) for f in cd["fees"] if f.get("definition")) + "</p>")
    out.extend(_gx_sections(cd, lang))
    if not cd.get("identity_evidence"):                                      # R03-39 W04 (DEF-WD-01): every card names its unit class/series, or says none is stated
        sc_ = cd.get("share_class")
        out.append(f'<p>{e(x("share_class", lang))}{_c(lang)} <span data-share-class="{"STATED" if sc_ else "NOT_STATED"}">{e(cf(sc_, lang) if sc_ else ("non indiquée" if lang == "fr" else "not stated"))}</span></p>')
    ns_ = "non indiqué" if lang == "fr" else "not stated"                    # R03-38 W07: an unstated policy is said to be unstated (CAD trading never implies hedging)
    out.append(f'<p>{e(x("dist", lang))}{_c(lang)} <span data-dist-policy="{"STATED" if cd.get("distribution_policy") else "NOT_STATED"}">{e(cf(cd["distribution_policy"], lang) if cd.get("distribution_policy") else ns_)}</span> · '
               f'{e(x("fx", lang))}{_c(lang)} <span data-fx-policy="{"STATED" if _DE.hedging_policy(cd.get("fx_policy")) else "NOT_STATED"}">{e(cf(cd["fx_policy"], lang) if cd.get("fx_policy") else cf("hedging policy (not stated)", lang))}</span></p>')
    out.append(mix_html(cd, lang))                                                    # R03-44 yh (R10): market-currency mix of a complete file; a CAD line is not an exposure
    if cd.get("data_age_warning"):
        out.append(f'<p class="flash">{e(x("age", lang))}{_c(lang)} {e(cf(cd["data_age_warning"], lang))}</p>')
    for ca in cd.get("corporate_actions", []):
        out.append(f'<p>{e(x("corp", lang))}{_c(lang)} {e(cf(ca["event"], lang))} — {e(cf(ca["consequence"], lang))}'
                   + ("" if ca.get("completion") else f'<br><strong data-completion="NOT_EVIDENCED">{e("Completion not evidenced on this card; a passed date does not prove it." if lang != "fr" else "Réalisation non établie sur cette fiche" + NBSP + "; une date passée ne la prouve pas.")}</strong>') + "</p>")
    if cd.get("lead"):
        LK = {"en": {"ticker": "ticker", "exchange": "exchange", "currency": "currency", "CUSIP": "CUSIP", "MER_percent": "MER (%)", "TER_percent": "TER (%)", "fee_observation_date": "fee observation date", "MER_note": "note"},
              "fr": {"ticker": "symbole", "exchange": "bourse", "currency": "devise", "CUSIP": "CUSIP", "MER_percent": "RFG (%)", "TER_percent": "RFO (%)", "fee_observation_date": "date d’observation des frais", "MER_note": "note"}}["fr" if lang == "fr" else "en"]
        items = "".join(f'<li>{e(LK.get(k, k))}{_c(lang)} {e(cf(v, lang) if isinstance(v, str) else (K.num(v, lang, 2) if isinstance(v, (int, float)) else v))}</li>' for k, v in cd["lead"]["fields"].items())
        out.append(f'<div class="mut"><p>{e(x("lead", lang))} — {e(x("lead_raw", lang))}</p><ul>{items}</ul><p>{e(cf(cd["lead"]["caution"], lang))}</p>'
                   + (f'<p><strong>{e(x("lead_res", lang))}</strong>{_c(lang)} {e(cf(cd["lead"]["resolution"], lang))}</p>' if cd["lead"].get("resolution") else "") + '</div>')
    # look-through for candidate issuers held here
    hits = [(tk, cc) for tk, cc in c["companies"].items() if any(l["fund"] == t for l in cc.get("etf_weights") or [])]   # R03-14: practice catalogs carry no weights list
    if h and hits:
        mods = []
        for tk, cc in hits:
            lt = etf.look_through(cd, cc["issuer_key"], c["issuer_keys"], coverage_sets(desk, c)["evaluated"])
            link = f' · <a href="{e(K.href("/thesis", lang, {"company": tk}))}">{e(x("thesis", lang))}</a>' if cc["card_status"].startswith("SOURCED_CASH_CASE") else ""
            mods.append([f'<a href="{e(K.href("/canada/company", lang, {"t": tk}))}">{e(tk)}</a>{link}', e(PV_weight(lt, lang)), e(x("modeled", lang) if cc["issuer_key"] in coverage_sets(desk, c)["evaluated"] else x("unmodeled", lang))])
        out.append(K.table(f'{x("companies", lang)} — {t} ({h["as_of"]})', ["", x("weight", lang), x("status", lang)], mods))
        cov = coverage_sets(desk, c)
        lts = {k: etf.look_through(cd, hits[0][1]["issuer_key"], c["issuer_keys"], cov[k]) for k in cov}
        out.append(_lt_table(c, lts["evaluated"], lang))
        out.append(K.table(x("cov3", lang), [x("status", lang), x("weight", lang)], [[e(x(f"cov_{k}", lang)), e(K.num(lts[k]["modeled_weight"], lang, 2))] for k in ("linked", "evaluated", "owner_reviewed")]))
        out.append(f'<p class="mut">{e(x("impact", lang))}</p>')
    fin = financing_links_for_card(desk, cd, lang)
    if fin:
        out.append(fin)
    out.append(_saved_links(desk, lang, fund=t))                                     # R03-38 W07: saved company conditions linked to this fund (read-only)
    if cd.get("field_status"):
        out.append(_fs(cd["field_status"], lang))
    out.append(f'<p class="mut">{e(x("unknown", lang))}{_c(lang)} {e("; ".join(cf(u, lang) for u in cd.get("unknown", [])))}</p>')
    out.append("<details><summary>Sources</summary><ul>" + "".join(f'<li>{e(s["url"])} · {e(s["retrieved_at"])} · sha256 {e(s["sha256"])}</li>' for s in cd.get("sources", [])) + "</ul></details>")
    return _shell(lang, f"{t} — {x('canada', lang)}", "".join(out), {"t": t})


def _gx_sections(cd, lang) -> list[str]:
    """Sponsor-page fields ingested from an archived product page: identity quotes, structure evidence, dated tables kept apart
    (swap reference / direct / underlying), distributions as published, the sponsor's own performance table, what was not
    admitted, and the owner's historical snapshot beside today's page. Renders nothing for cards without these fields."""
    e = K.esc; out = []
    if cd.get("identity_evidence"):
        out.append(f'<p class="mut">{e(x("id_ev", lang))}{_c(lang)} ' + " · ".join(e(_q(qq, lang)) for qq in cd["identity_evidence"]) + f'<br>{e(x("share_class", lang))}{_c(lang)} {e(cf(cd["share_class"], lang))}<br>{e(cf(cd["currency_note"], lang))}</p>')
    if cd.get("structure_evidence"):
        out.append(f'<p class="mut">{e(x("structure_ev", lang))}{_c(lang)} ' + " · ".join(e(_q(qq, lang) if qq[:1].isupper() else cf(qq, lang)) for qq in cd["structure_evidence"]) + "</p>")
    sr = cd.get("swap_reference")
    if sr:
        out.append(K.table(f'{x("swap_ref", lang)} ({sr["as_of"]})', ["", x("weight", lang)], [[e(r["name"]), e(K.num(r["weight"], lang, 2))] for r in sr["rows"]] + [[e("Σ"), e(K.num(sr["weight_total"], lang, 2))]])
                   + f'<p class="mut">{e(cf(sr["note"], lang))}</p>')
    h = cd.get("holdings")
    if h and any(r.get("asset_class") == "Investment fund" for r in h["rows"]):
        out.append('<p class="mut">' + " · ".join(f'{e(r["name"])} {e(K.num(r["weight"], lang, 2))} % — {e(cf(r.get("note"), lang))}' for r in h["rows"] if r.get("asset_class") == "Investment fund") + "</p>")
    u = cd.get("underlying_holdings")
    if u:
        out.append(K.table(f'{x("underlying", lang)} ({u["as_of"]})', ["", x("weight", lang)], [[e(r["name"]), e(K.num(r["weight"], lang, 2))] for r in u["rows"]])
                   + f'<p class="mut">{e(cf(u["note"], lang))}. {e(_q(u["sponsor_note"], lang))}</p>')
    if cd.get("allocations"):
        out.append(f'<p class="mut">{e(x("allocs", lang))}{_c(lang)} ' + " · ".join(f'{e(cf(a["heading"], lang))} ({e(a["as_of"])}){_c(lang)} ' + ", ".join(f'{e(r["category"])} {e(K.num(r["weight"], lang, 2))} %' for r in a["rows"]) for a in cd["allocations"].values() if a) + "</p>")
    if cd.get("identity_evidence") and cd.get("observations"):
        out.append(f'<h2>{e(x("dated", lang))}</h2><ul>' + "".join(f'<li>{e(cf(o["field"], lang))}{_c(lang)} {e(cf(o["value"], lang))} — {e(_q(o["quote"], lang))}</li>' for o in cd["observations"]) + "</ul>")
    dh = cd.get("distribution_history")
    if dh:
        out.append(K.table(f'{x("dist_hist", lang)} — {dh["rows_on_page"]} {x("rows_on_page", lang)}', [x("ex_date", lang), x("pay_date", lang), x("amount", lang) + " (CAD)", x("period", lang)],
                           [[e(r["ex_date"]), e(r["payment_date"]), e(K.num(r["amount_per_unit"], lang, 5)), e(cf(r["period"], lang))] for r in dh["rows"]], numeric_from=2) + f'<p class="mut">{e(cf(dh["note"], lang))}</p>')
    pf = cd.get("performance")
    if pf and pf.get("rows"):
        out.append(K.table(f'{x("perf", lang)} ({pf["as_of"]})', [""] + [cf(p_, lang) for p_ in pf["periods"]], [[e(r["name"])] + [e(K.num(v, lang, 2) if v not in ("-", "") else "—") for v in r["values"].values()] for r in pf["rows"]], numeric_from=1)
                   + f'<p class="mut">{e(cf(pf["basis"], lang))}; {e(cf(pf["use"], lang))}</p>')
    if cd.get("excluded_fields"):
        out.append(f'<p class="flash">{e(x("excluded", lang))}{_c(lang)} ' + "; ".join(e(cf(z, lang)) for z in cd["excluded_fields"]) + "</p>")
    os_ = cd.get("owner_snapshot")
    if os_:
        out.append(K.table(x("owner_snap", lang), [x("field", lang), x("owner", lang), x("page", lang), x("recon", lang)],
                           [[e(cf(r["field"], lang)), e(cf(r["owner"], lang)), e(cf(r["page"], lang)), e(cf(r["status"], lang))] for r in os_["reconciliation"]], numeric_from=9)
                   + f'<p class="mut">{e(cf(os_["status"], lang))} · {e(os_["source_file"])}</p>')
    return out


def v_compare(desk, lang, q) -> bytes:
    c = catalog(desk); e = K.esc
    ts = [(q.get(f"t{i}", [""])[0] or "").upper() for i in (1, 2, 3)]; ts = [t for t in dict.fromkeys(ts) if t]
    if not ts or any(t not in c["etfs"] for t in ts):
        raise DeltaRefusal("DESK", "choose one to three known ETFs")
    cards = [c["etfs"][t] for t in ts]; cm = etf.compare(cards)
    lab = {"en": {"exposure": "Exposure", "structure": "Structure", "trading_currency": "Trading currency", "fx_policy": "Currency hedging", "distribution_policy": "Distribution policy", "benchmark": "Benchmark"},
           "fr": {"exposure": "Exposition", "structure": "Structure", "trading_currency": "Devise de négociation", "fx_policy": "Couverture de change", "distribution_policy": "Politique de distribution", "benchmark": "Indice de référence"}}["fr" if lang == "fr" else "en"]
    ns = "non indiqué" if lang == "fr" else "not stated"                      # R03-22 A11.03: an unstated policy is said to be unstated, never a blank cell
    rows = [[e(lab.get(r["field"], cf(r["field"], lang)))] + [e((structure_label(v, lang) if r["field"] == "structure" else cf(v, lang)) if v not in (None, "") else (cf("hedging policy (not stated)", lang) if r["field"] == "fx_policy" else ns)) for v in r["values"]] for r in cm["fields"]]
    rows.append([e(x("fees", lang))] + [e("; ".join(f'{cf(f["component"], lang)} {K.num(f["value_percent"], lang, 2)} % ({cf(f.get("period"), lang)})' if lang == "fr" else f'{f["component"]} {f["value_percent"]}% ({f.get("period")})' for f in fe["components"]) or x("na", lang)) for fe in cm["fees"]])
    rows.append([e(x("dominates", lang))] + [e(f'{h["as_of"]}{_c(lang)} top 3 {h["top3"]}%' + (f' ({zh("dom_partial", lang)})' if h.get("completeness") == "PARTIAL" else "") if h.get("as_of") else x("na", lang)) for h in cm["concentration"]])   # R03-45 zh: a partial snapshot is labelled
    rows.append([e(zh("listing_row", lang))] + [e(f'{k.get("listing_id") or x("unverified", lang)} · {k.get("sponsor") or x("na", lang)}') for k in cards])
    rows.append([e(zh("cov_row", lang))] + [f'<span data-holdings-coverage="{e((k.get("holdings") or {}).get("completeness") or "NONE")}">{e(coverage_text(k, lang))}</span>' for k in cards])
    rows.append([e(yh("cmp_mix", lang))] + [f'<span data-currency-mix="{e(currency_mix(k)["state"])}">{e(mix_text(currency_mix(k), lang))}</span>' for k in cards])   # R03-44 yh (R10)
    heads = [f'<a href="{e(K.href("/canada/etf", lang, {"t": t}))}">{e(t)}</a>' for t in ts]    # R03-52 xk (XK-NAV-ETF-01): each compared fund opens its card
    out = [K.table(x("compare", lang), [""] + heads, rows, numeric_from=9, raw_headers=True), f'<p class="mut">{e(x("cmp_note", lang))}</p><p class="mut">{e(cf(cm["fee_note"], lang))}</p>',
           f'<p class="mut" data-r10="TRADING_CURRENCY_IS_NOT_EXPOSURE">{e(yh("r10", lang))}</p>']
    from v9.delta import events_view as EVN                                          # R03-37 W04: why published returns can or cannot be compared
    out.append(EVN.basis_html(lang, cards))
    if len(cards) >= 2:                                                              # R03-45 zh: every pair, not only the first two funds
        out.append(overlap_html(cards, ts, c, lang))
    return _shell(lang, x("compare", lang), "".join(out), {f"t{i + 1}": t for i, t in enumerate(ts)})


def v_company(desk, lang, q) -> bytes:
    c = catalog(desk); t = (q.get("t", [""])[0] or "").upper(); e = K.esc
    cc = c["companies"].get(t)
    if cc is None:
        raise DeltaRefusal("DESK", "unknown company")
    if "listing" not in cc:                                                # R03-15: an identity-only entry (the practice catalog) has no company card
        det = ((cc.get("coverage") or {}).get("detail") or {}).get("fr" if lang == "fr" else "en") or ""
        body = (f'<p class="banner">{e(x("draft", lang))}</p><p><strong>{e(cc.get("name") or t)}</strong> · {e(x(cc["pool"], lang) if cc.get("pool") in X["en"] else (cc.get("pool") or ""))}</p>'
                f'<p>{e("Entrée d’identité seulement" + _c(lang) + " aucune fiche de société n’existe pour cette entrée." if lang == "fr" else "Identity-only entry: no company card exists for this entry.")} {e(det)}</p>'
                f'<p><a href="{e(K.href("/canada", lang, {}))}">{e(x("back", lang) if "back" in X["en"] else "Canada")}</a></p>')
        return _shell(lang, cc.get("name") or t, body + _saved_links(desk, lang, company=t), q)
    out = [f'<p class="banner">{e(x("draft", lang))}</p><p><strong>{e(cc["name"])}</strong> · {e(cf(cc["exposure"], lang))} · {e(x("issuer", lang))} {e(cc["issuer_key"])}</p>',
           f'<p>{e(x("line", lang))}{_c(lang)} {e(cc["listing"]["listing_id"] or x("unverified", lang))}' + (f' <span class="mut" data-line-basis="1">({e(listing_basis(cc, lang))})</span>' if listing_basis(cc, lang) else "") + f' · {e(x("reporting", lang))}{_c(lang)} {e(cf(cc["reporting_currency"], lang))} · {e(x("card_status", lang))}{_c(lang)} {e(cf(cc["card_status"], lang))}</p>']
    from v9.delta import events_view as EVN                                          # R03-37 W04: the six elements of the listing line, each with its own evidence
    out.append(f'<h2>{e(x("listing", lang))}</h2>' + EVN.card_listing_html(lang, cc))
    if cc["etf_weights"]:
        out.append(K.table(x("in_etfs", lang), ["ETF", x("weight", lang), x("hold_date", lang), x("status", lang)],
                           [[e(l["fund"]), e(K.num(l["weight"], lang, 2)), e(l["as_of"]), e((x("complete", lang) if l["completeness"] == "COMPLETE" else x("partial", lang)) + basis_label(l, lang))] for l in cc["etf_weights"]]))
        out.append(f'<p class="mut">{e(x("impact", lang))}</p>')
    out.append(unattributed_html(c, cc, lang))                                         # R03-44 yh (ZGD attribution): no weight recorded is not 'not held'
    cas = cc.get("corporate_actions") or []
    out.append(f'<p data-corporate-actions="{"RECORDED" if cas else "NONE_RECORDED"}">{e(x("corp", lang))}{_c(lang)} '
               + ("; ".join(f'{e(cf(a.get("event"), lang))} — {e(cf(a.get("consequence"), lang))}' for a in cas) if cas else e(yh("corp_none", lang))) + "</p>")
    if cc["card_status"].startswith("SOURCED_CASH_CASE"):
        out.append(f'<p><a href="{e(K.href("/thesis", lang, {"company": t}))}">{e(x("thesis", lang))} →</a></p>')
    from v9.delta import thesis_view as _TV
    if _TV.theses_for(desk, t):
        lbl = "Poser une question de financement →" if lang == "fr" else "Ask a funding question →"
        out.append(f'<p class="noprint"><a href="{e(K.href("/question", lang, {"company": t, "back": f"/canada/company?t={t}&lang={lang}"}))}">{e(lbl)}</a></p>')
    bf = desk.root / "content" / "r034_briefs" / f"{t}.json"
    if bf.exists() and t not in desk.meta["companies"]:              # catalog-only company: its brief is shown here
        import json as _j
        br = _j.loads(bf.read_text()); L = K.L
        out.append(f'<section aria-labelledby="h-br"><h2 id="h-br">{e(L(br["title"], lang))}</h2><p class="banner">{e(L(br["status"], lang))}</p><ul class="c">' + "".join(f"<li>{e(L(c_, lang))}</li>" for c_ in br["conclusion"]) + "</ul>"
                   + "".join(f'<h3>{e(K.t(sec, lang))}</h3><ul>' + "".join(f'<li>{e(L(i_["text"], lang))}</li>' for i_ in br[sec]) + "</ul>" for sec in K.BRIEF_SECTIONS if br.get(sec))
                   + (f'<h3>{e(K.t("questions", lang))}</h3><ol>' + "".join(f'<li>{e(L(q_["q"], lang))}</li>' for q_ in br.get("questions", [])) + "</ol>")
                   + f'<p class="mut">' + " · ".join(f'<a href="{e(K.safe_href(s_["url"]))}" rel="noreferrer">{e(L(s_["label"], lang))}</a> {e(s_.get("date", ""))}' for s_ in br["sources"]) + "</p>"
                   + "".join(f'<p class="mut">{e(L(l_, lang))}</p>' for l_ in br["limitations"]) + "</section>")
    from v9.delta import riskscan as RS, riskscan_view as RV
    out.append(RV.catalog_html(RS.catalog_checks(cc), lang))
    if cc["observations"]:
        out.append(f'<h2>{e(x("obs", lang))}</h2><ul>' + "".join(f'<li>{e(o.get("what_fr") if lang == "fr" and o.get("what_fr") else cf(o.get("what") or "—", lang))}{_c(lang)} {e(_ov(o, lang))} {e(o.get("unit") or "—")} — {e(_q(o.get("quote") or "—", lang))}'
                                                             + (f' · <span class="mut">{e(o["url"])}</span>' if o.get("url") else "")
                                                             + (f'<br><span class="mut">{e(x("not_input", lang))}</span>' if o.get("not_a_model_input") else "") + "</li>" for o in cc["observations"] if isinstance(o, dict)) + "</ul>")
    if cc.get("currency_evidence"):
        ce = cc["currency_evidence"]
        out.append(f'<p class="mut">{e(x("ccy_ev", lang))}{_c(lang)} {e(_q(ce["quote"], lang))} ({e(x("sic", lang))}) — {e(ce["url"])}, p. {e(ce["page"])}</p>')
    qev = [ev_ for ev_ in (cc.get("listing") or {}).get("evidence") or [] if ev_.get("quote")]   # R03-39 W04 (DEF-WD-02): each quotation with its own document address
    if qev:
        out.append(f'<p class="mut">{e(x("evidence", lang))}{_c(lang)} ' + " · ".join(f'{e(_q(ev_["quote"], lang))} — {e(ev_.get("url") or "")}' for ev_ in qev) + '</p>')
    if cc.get("field_status"):
        out.append(_fs(cc["field_status"], lang))
    out.append(_saved_links(desk, lang, company=t))                                  # R03-38 W07: this company's saved links to funds, with their state
    if cc["gaps"] or cc["listing"]["next_source"]:
        out.append(f'<p class="mut">{e(x("gaps", lang))}{_c(lang)} {e("; ".join(cf(g_, lang) for g_ in cc["gaps"] + ([cc["listing"]["next_source"]] if cc["listing"]["next_source"] else [])))}</p>')
    return _shell(lang, f"{t} — {x('company', lang)}", "".join(out), {"t": t})


def _saved_links(desk, lang, **kw) -> str:
    from v9.delta import etf_view as EV
    try:
        return EV.links_section(desk, lang, **kw)
    except (DeltaRefusal, OSError, ValueError, KeyError) as exc:             # R0339-IR-09: a store that cannot be read is stated, never shown as 'no saved link'
        code = getattr(exc, "code", "") or "RECORD_UNREADABLE"
        msg = {"en": "The saved links of this company could not be read, so none are shown here; this does not mean there are none.",
               "fr": "Les liens enregistrés de cette société n’ont pas pu être lus\u00a0; aucun n’est affiché ici, ce qui ne veut pas dire qu’il n’y en a pas."}["fr" if lang == "fr" else "en"]
        return f'<section data-saved-links="UNREADABLE" data-refusal="{K.esc(code)}"><p class="flash">{K.esc(msg)} [{K.esc(code)}]</p></section>'


def coverage_sets(desk, c) -> dict:
    """Issuer keys whose ETF weight counts as covered: LINKED (a thesis exists on a stored case version), EVALUATED (its
    current version computes HOLDS or FAILS, not UNRESOLVED) and OWNER_REVIEWED (an owner review record exists — none yet)."""
    from v9.delta import thesis as T
    st = T.ThesisStore(desk.root / "theses"); linked, evaluated = set(), set()
    for tid in st.ids():
        rec = st.get(tid); tk = rec["spec"]["entity"]; cc = c["companies"].get(tk)
        if not cc:
            continue
        try:
            case = st.case(rec["spec"]["case"]["digest"])
        except DeltaRefusal:
            continue
        linked.add(cc["issuer_key"])
        if T.evaluate(rec["spec"], case, T.engine_assumptions(rec["spec"]))["status"] in ("HOLDS", "FAILS"):
            evaluated.add(cc["issuer_key"])
    return {"linked": linked, "evaluated": evaluated, "owner_reviewed": set()}


BASIS = {"en": {"SWAP_REFERENCE_TABLE": "swap reference exposure (synthetic fund; not a holding)",
                "SPONSOR_UNDERLYING_TABLE": "sponsor's underlying table (includes exposure through held funds; never added to the direct weight)",
                "DIRECT_TOP10": "direct holding, top 10 only"},
         "fr": {"SWAP_REFERENCE_TABLE": "exposition de référence du swap (fonds synthétique\u00a0; pas une position)",
                "SPONSOR_UNDERLYING_TABLE": "tableau sous-jacent du promoteur (inclut l'exposition via les fonds détenus\u00a0; jamais additionné au poids direct)",
                "DIRECT_TOP10": "position directe, 10 premières seulement"}}


def basis_label(l, lang) -> str:
    b = l.get("basis"); out = f" — {BASIS['fr' if lang == 'fr' else 'en'][b]}" if b else ""
    if l.get("class_note"):
        out += " — " + cf(l["class_note"], lang)
    return out


def PV_weight(lt, lang) -> str:
    """R03-49 wr: the look-through weight as published; unknown on a partial snapshot, bounded when the sponsor rounds a listed line to 0.00."""
    from v9.delta import project_view as _pv
    return _pv.weight_cell(lt, lang) if lt.get("weight") is None or lt.get("weight_state") == "LISTED_ROUNDED_TO_ZERO" else K.num(lt["weight"], lang, 2)


def held_in(desk, tkr) -> list[dict]:
    """For the thesis page: dated ETF weights of this company from the current catalog (empty if none)."""
    try:
        return catalog(desk)["companies"].get(tkr, {}).get("etf_weights", [])
    except (OSError, DeltaRefusal, ValueError):
        return []


FSL = {"en": {"identity": "identity", "reporting_currency": "reporting currency", "observations": "sourced observations", "cash_case": "cash case", "owner_review": "owner review",
              "holdings": "holdings", "freshness": "freshness", "fees": "fees", "overlap": "overlap", "model_coverage": "model coverage", "title": "Field status"},
       "fr": {"identity": "identité", "reporting_currency": "devise de présentation", "observations": "observations sourcées", "cash_case": "cas de trésorerie", "owner_review": "revue du propriétaire",
              "holdings": "portefeuille", "freshness": "fraîcheur", "fees": "frais", "overlap": "chevauchement", "model_coverage": "couverture du modèle", "title": "État par champ"}}


def _fs(fs, lang) -> str:
    L = FSL["fr" if lang == "fr" else "en"]; e = K.esc
    return K.table(L["title"], ["", ""], [[e(L.get(k, k)), e(cf(v, lang))] for k, v in fs.items()], numeric_from=9)


def _q(q, lang):
    """Source excerpts stay in their original language; French pages label them as original English excerpts."""
    return f"extrait original (anglais)\u00a0: «\u00a0{q}\u00a0»" if lang == "fr" else f"“{q}”"          # R03-42 wf (WF-01): no-break spaces in French typography


def _ov(o, lang):
    """Observation value with enough decimals: per-share amounts keep three, millions one."""
    from decimal import Decimal as _D
    import re
    if not re.fullmatch(r"[+-]?[0-9]+(?:[.][0-9]+)?", str(o.get("value"))):
        return "à vérifier" if lang == "fr" else "check amount"
    v = _D(str(o["value"]))
    return K.num(v, lang, 3 if "per share" in str(o.get("unit", "")) or "/share" in str(o.get("unit", "")) or abs(v) < 10 else 1)


def financing_links_for_card(desk, cd, lang) -> str:
    """R03-14 W7: saved financing comparisons (any project) whose company listing appears in this card's dated rows. Research relevance only: the card's
    weights are not changed and nothing is multiplied by a weight. Reads the research store only."""
    from v9.delta import research as R
    try:
        cmps = [c for c in R.ResearchStore(desk.root).current("FIN_COMPARISON") if c["body"].get("listing")]
    except Exception:                                                     # noqa: BLE001
        return ""
    lines = {}
    for basis, tbl in (("holdings", cd.get("holdings")), ("swap_reference", cd.get("swap_reference")), ("underlying_holdings", cd.get("underlying_holdings"))):
        for r in (tbl or {}).get("rows") or []:
            if r.get("ticker"):
                lines.setdefault(r["ticker"], []).append((basis, (tbl or {}).get("as_of")))
    hits = [c for c in cmps if c["body"]["listing"] in lines]
    if not hits:
        return ""
    e = K.esc; t = cd["ticker"]
    h = "Saved financing comparisons that concern a listing in this fund" if lang != "fr" else "Comparaisons de financement enregistrées qui concernent un titre de ce fonds"
    n = "Research relevance only: the fund's weights are unchanged and no return or loss is computed." if lang != "fr" else "Pertinence de recherche seulement\u00a0: les poids du fonds sont inchangés et aucun rendement ni perte n’est calculé."
    items = "".join(f'<li><a href="{e(K.href("/project/financing/links", lang, {"pid": c["body"].get("project") or "", "cmp": c["id"], "etf": t}))}">{e(c["name"])}</a> — {e(c["body"]["listing"])} ({e(", ".join(f"{b} {d}" for b, d in lines[c["body"]["listing"]]))})</li>' for c in hits)
    return f'<section><h2>{e(h)}</h2><ul class=c>{items}</ul><p class="mut">{e(n)}</p></section>'

# ---------------------------------------------------------------- R03-44 yh (§17/§18): what a card can and cannot say about currency and fund relationships
# Read-only display over the existing catalog /1 records: nothing is stored, no schema changes, no value is computed that the records do not state.
YH = {"en": {"mix_h": "Holdings by market currency of each held line", "mix_ok": "{d}, complete sponsor file, cash lines included, weights as published and never rescaled{c} {m} (lines total {t} %).",
             "mix_note": "A line’s market currency shows the currency it is priced in; it is not a hedging statement.",
             "mix_na": "not available — {r}", "mix_partial": "partial snapshot (top positions only) without a market-currency column", "mix_none": "no holdings table on this card",
             "mix_col": "no market-currency column in this snapshot",
             "r10": "The trading currency is the currency of the fund’s units on its exchange line. The same trading currency does not establish the same currency exposure of the holdings or the same hedging policy.",
             "cmp_mix": "Holdings by market currency (dated)",
             "line_obs": "observed in the {f} holdings file dated {d}; one date only, not a listing interval", "line_issuer": "from issuer-document quotations; no listing interval stated",
             "corp_none": "none recorded on this card. The card was not built from a corporate-action search, so an absence here is not evidence that none occurred.",
             "na_h": "Funds in this catalog with no weight recorded for this company", "na_fund": "Fund", "na_state": "What the card can say", "na_basis": "Dated basis",
             "NOT_IN_COMPLETE_FILE": "no line of the complete sponsor file maps to this issuer", "UNKNOWN_PARTIAL_SNAPSHOT": "unknown: only the top positions are shown and this issuer is not among them; that does not show it is not held",
             "UNKNOWN_NO_HOLDINGS": "unknown: no holdings table on this card", "LINE_IN_FILE_NOT_RECORDED": "a line in the file maps to this issuer but no weight is recorded on the company card",
             "na_note": "Weights are never estimated for these funds; a fund missing from the ‘Held in’ table is not shown to be a fund that does not hold the company.",
             "shown": "{n} lines ({w} %) shown, {d}", "complete_d": "complete sponsor file, {d}"},
      "fr": {"mix_h": "Positions par devise de marché de chaque ligne détenue", "mix_ok": "{d}, fichier complet du promoteur, lignes de trésorerie comprises, poids tels que publiés et jamais remis à l’échelle{c} {m} (total des lignes {t} %).",
             "mix_note": "La devise de marché d’une ligne indique la devise dans laquelle elle est cotée\u00a0; ce n’est pas une déclaration de couverture.",
             "mix_na": "indisponible — {r}", "mix_partial": "instantané partiel (principales positions seulement) sans colonne de devise de marché", "mix_none": "aucun tableau de positions sur cette fiche",
             "mix_col": "aucune colonne de devise de marché dans cet instantané",
             "r10": "La devise de négociation est la devise des parts du fonds sur sa ligne de bourse. Une même devise de négociation n’établit ni la même exposition au change des positions ni la même politique de couverture.",
             "cmp_mix": "Positions par devise de marché (datées)",
             "line_obs": "observée dans le fichier des positions du FNB {f} daté du {d}\u00a0; une seule date, pas une période d’inscription", "line_issuer": "selon des extraits de documents de l’émetteur\u00a0; aucune période d’inscription indiquée",
             "corp_none": "aucune inscrite sur cette fiche. La fiche n’a pas été établie à partir d’une recherche d’opérations sur titres\u00a0; une absence ici ne prouve pas qu’il n’y en a eu aucune.",
             "na_h": "FNB de ce catalogue sans poids inscrit pour cette société", "na_fund": "FNB", "na_state": "Ce que la fiche permet de dire", "na_basis": "Base datée",
             "NOT_IN_COMPLETE_FILE": "aucune ligne du fichier complet du promoteur ne correspond à cet émetteur", "UNKNOWN_PARTIAL_SNAPSHOT": "inconnu\u00a0: seules les principales positions sont indiquées et cet émetteur n’en fait pas partie\u00a0; cela ne montre pas qu’il n’est pas détenu",
             "UNKNOWN_NO_HOLDINGS": "inconnu\u00a0: aucun tableau de positions sur cette fiche", "LINE_IN_FILE_NOT_RECORDED": "une ligne du fichier correspond à cet émetteur, mais aucun poids n’est inscrit sur la fiche de la société",
             "na_note": "Aucun poids n’est estimé pour ces FNB\u00a0; un FNB absent du tableau «\u00a0Détenue dans\u00a0» n’est pas pour autant un FNB qui ne détient pas la société.",
             "shown": "{n} lignes ({w} %) indiquées, {d}", "complete_d": "fichier complet du promoteur, {d}"}}


def yh(k, lang):
    return YH["fr" if lang == "fr" else "en"][k]


def currency_mix(cd: dict):
    """Published weights summed by each held line's market currency, for a COMPLETE sponsor file whose every row carries the column; otherwise
    {'state': 'NOT_AVAILABLE', 'why': …}. Exact decimal sums of the published weights; never rescaled to 100."""
    from decimal import Decimal, InvalidOperation
    h = cd.get("holdings")
    if not h:
        return {"state": "NOT_AVAILABLE", "why": "mix_none"}
    if h.get("completeness") != "COMPLETE":
        return {"state": "NOT_AVAILABLE", "why": "mix_partial"}
    rows = h.get("rows") or []
    if not rows or any(not r.get("market_currency") for r in rows):
        return {"state": "NOT_AVAILABLE", "why": "mix_col"}
    by = {}
    try:
        for r in rows:
            by[r["market_currency"]] = by.get(r["market_currency"], Decimal(0)) + Decimal(str(r["weight"]))
    except (InvalidOperation, ValueError):
        return {"state": "NOT_AVAILABLE", "why": "mix_col"}
    return {"state": "STATED", "as_of": h.get("as_of"), "by_currency": {k: str(v) for k, v in sorted(by.items())}, "lines_total": str(sum(by.values(), Decimal(0)))}


def mix_text(mx, lang) -> str:
    if mx["state"] != "STATED":
        return yh("mix_na", lang).format(r=yh(mx["why"], lang))
    m = ", ".join(f"{k} {K.num(v, lang, 2)} %" for k, v in mx["by_currency"].items())
    return yh("mix_ok", lang).format(d=mx["as_of"], c=_c(lang), m=m, t=K.num(mx["lines_total"], lang, 2))


def mix_html(cd, lang) -> str:
    """The ETF card's currency lines (R10): the market-currency mix where a complete file states it, and why a CAD line is not a currency exposure."""
    e = K.esc; mx = currency_mix(cd)
    return (f'<p data-currency-mix="{e(mx["state"])}">{e(yh("mix_h", lang))}{_c(lang)} {e(mix_text(mx, lang))}' + (f' <span class="mut">{e(yh("mix_note", lang))}</span>' if mx["state"] == "STATED" else "") + "</p>"
            + f'<p class="mut" data-r10="TRADING_CURRENCY_IS_NOT_EXPOSURE">{e(yh("r10", lang))}</p>')


def listing_basis(cc, lang) -> str:
    """How the header's exchange line is known: one dated sponsor-file observation, or issuer quotations — never a listing interval."""
    evs = (cc.get("listing") or {}).get("evidence") or []
    obs = [ev for ev in evs if ev.get("fund") and ev.get("as_of")]
    if obs:
        return yh("line_obs", lang).format(f=obs[0]["fund"], d=obs[0]["as_of"])
    if any(ev.get("quote") for ev in evs):
        return yh("line_issuer", lang)
    return ""


def unattributed(c, cc) -> list[dict]:
    """Catalog funds with no weight recorded for this company, and what each card can say (read-only; nothing estimated)."""
    have = {l.get("fund") for l in cc.get("etf_weights") or []}; out = []
    for f, cd in sorted(c.get("etfs", {}).items()):
        if f in have:
            continue
        h = cd.get("holdings")
        lt = etf.look_through(cd, cc.get("issuer_key"), c.get("issuer_keys") or {}, set()) if h else {"status": "NO_HOLDINGS"}
        if lt["status"] == "NO_HOLDINGS":
            out.append({"fund": f, "state": "UNKNOWN_NO_HOLDINGS", "as_of": None, "basis": cd.get("holdings_unavailable") or ""})
        elif lt["status"] == "OBSERVED":
            out.append({"fund": f, "state": "LINE_IN_FILE_NOT_RECORDED", "as_of": h.get("as_of"), "weight": lt["weight"], "completeness": h.get("completeness"),
                        **{k_: lt[k_] for k_ in ("weight_state", "weight_upper_bound") if k_ in lt}})
        elif h.get("completeness") == "COMPLETE":
            out.append({"fund": f, "state": "NOT_IN_COMPLETE_FILE", "as_of": h.get("as_of")})
        else:
            out.append({"fund": f, "state": "UNKNOWN_PARTIAL_SNAPSHOT", "as_of": h.get("as_of"), "lines": len(h.get("rows") or []), "shown_weight": h.get("weight_total")})
    return out


def unattributed_html(c, cc, lang) -> str:
    e = K.esc; rows = []
    for u in unattributed(c, cc):
        if u["state"] == "UNKNOWN_PARTIAL_SNAPSHOT":
            basis = yh("shown", lang).format(n=u["lines"], w=K.num(u["shown_weight"], lang, 2) if u.get("shown_weight") else "—", d=u["as_of"])
        elif u["state"] in ("NOT_IN_COMPLETE_FILE", "LINE_IN_FILE_NOT_RECORDED"):
            basis = yh("complete_d", lang).format(d=u["as_of"]) if u.get("completeness", "COMPLETE") == "COMPLETE" else yh("shown", lang).format(n="—", w="—", d=u["as_of"])
            if u.get("weight"):
                basis += f" · {PV_weight(u, lang)}" + ("" if u.get("weight_state") == "LISTED_ROUNDED_TO_ZERO" else " %")
        else:
            basis = cf(u["basis"], lang) or "—"
        rows.append([e(u["fund"]), f'<span data-attribution="{e(u["state"])}" data-fund="{e(u["fund"])}">{e(yh(u["state"], lang))}</span>', e(basis)])
    if not rows:
        return ""
    return f'<section data-unattributed="{len(rows)}">' + K.table(yh("na_h", lang), [yh("na_fund", lang), yh("na_state", lang), yh("na_basis", lang)], rows, numeric_from=9) + f'<p class="mut">{e(yh("na_note", lang))}</p></section>'


# ---------------------------------------------------------------- R03-45 zh (order s28, s30): every pair's overlap, what each side's weight is, holdings
# coverage per compared fund, and the limits of this research universe. Read-only display over the catalog /1 records: nothing is stored.
ZH = {"en": {"ov_pair": "Holdings overlap {a}–{b}", "ov_line": "of which {p} % through lines without an issuer key, matched only on the same exchange line",
             "ov_rule": "A line without an issuer key counts only against the same exchange line (exchange and ticker), never by its ticker alone; a line with neither is not matched and its weight is shown here, not guessed.",
             "ov_parts": "What each fund’s weight is (published weights, never rescaled)", "part": "Part of the fund",
             "issuer_keyed": "equity lines with an issuer key", "line_only": "equity lines without an issuer key (exchange line known)", "no_identity": "equity lines with no issuer key and no exchange (not matched)",
             "cash": "cash", "derivative": "derivatives (as classed by the sponsor)", "collateral": "collateral and margin", "other_unclassified": "other or not classified",
             "held_fund": "held through another fund (not looked through)", "file_residual": "not attributed by the file (100 minus the lines’ total)",
             "merged": "One issuer on several lines counted once: {m}.", "lines": "{n} lines",
             "of_cash": "of which cash", "of_deriv": "of which derivatives", "of_coll": "of which collateral and margin", "of_other": "of which other or not classified",
             "listing_row": "Listing line · sponsor", "cov_row": "Holdings date and coverage (of 100)",
             "cov_complete": "{d}, complete sponsor file: {n} lines, {w} % listed", "cov_partial": "{d}, partial: {n} lines, {w} % shown; {r} % not shown (never rescaled)", "cov_none": "no holdings on this card — {r}",
             "dom_partial": "partial snapshot",
             "u_h": "Limits of this research universe", "u_lead": "Fixed lists: every member stays counted, however little is known about it. The US-listed research pools (neocloud and ecosystem, large technology, US-listed oil) are separate and are not part of this catalog.",
             "u_pool": "Pool", "u_dim": "What is counted", "u_den": "Members (fixed)", "u_names": "Members",
             "u_co": "Companies: financial case", "u_etf": "ETFs: holdings", "u_listing": "Companies: listing interval",
             "SUPPORTED": "supported", "PARTIALLY_SUPPORTED": "partially supported", "UNSUPPORTED": "unsupported", "UNAVAILABLE": "unavailable", "MISSING_SOURCE": "missing source", "NOT_APPLICABLE": "not applicable under the original definition",
             "u_rules": "Companies: supported = a sourced cash case on the card; partially supported = sourced observations but no cash case; unsupported = no sourced observation; unavailable = identity-only entry (no card). ETFs: supported = complete dated sponsor file; partially supported = top positions only; unavailable = no holdings and no next source named; missing source = no holdings, next source named; not applicable = a swap-based fund has no ordinary holdings (its swap reference is a different basis). Listing interval: a single dated observation is not an interval, so it is counted as partially supported.",
             "u_none": "none"},
      "fr": {"ov_pair": "Chevauchement des positions {a}–{b}", "ov_line": "dont {p} % par des lignes sans clé d’émetteur, appariées seulement sur la même ligne de bourse",
             "ov_rule": "Une ligne sans clé d’émetteur n’est comparée qu’à la même ligne de bourse (bourse et symbole), jamais par son seul symbole ; une ligne sans l’une ni l’autre n’est pas appariée et son poids est indiqué ici, non deviné.",
             "ov_parts": "Ce que représente le poids de chaque fonds (poids publiés, jamais remis à l’échelle)", "part": "Partie du fonds",
             "issuer_keyed": "lignes d’actions avec une clé d’émetteur", "line_only": "lignes d’actions sans clé d’émetteur (ligne de bourse connue)", "no_identity": "lignes d’actions sans clé d’émetteur ni bourse (non appariées)",
             "cash": "trésorerie", "derivative": "dérivés (selon la catégorie du promoteur)", "collateral": "garanties et marges", "other_unclassified": "autres ou non classés",
             "held_fund": "détenu via un autre fonds (non transparisé)", "file_residual": "non attribué par le fichier (100 moins le total des lignes)",
             "merged": "Un émetteur sur plusieurs lignes est compté une fois : {m}.", "lines": "{n} lignes",
             "of_cash": "dont trésorerie", "of_deriv": "dont dérivés", "of_coll": "dont garanties et marges", "of_other": "dont autres ou non classés",
             "listing_row": "Ligne de cotation · promoteur", "cov_row": "Date et couverture des positions (sur 100)",
             "cov_complete": "{d}, fichier complet du promoteur : {n} lignes, {w} % inscrits", "cov_partial": "{d}, partiel : {n} lignes, {w} % indiqués ; {r} % non indiqués (jamais remis à l’échelle)", "cov_none": "aucune position sur cette fiche — {r}",
             "dom_partial": "instantané partiel",
             "u_h": "Limites de cet univers de recherche", "u_lead": "Listes fixes : chaque membre reste compté, si peu que l’on sache de lui. Les groupes de recherche cotés aux États-Unis (néocloud et écosystème, grandes technologies, pétrole coté aux États-Unis) sont distincts et ne font pas partie de ce catalogue.",
             "u_pool": "Groupe", "u_dim": "Ce qui est compté", "u_den": "Membres (fixe)", "u_names": "Membres",
             "u_co": "Sociétés : dossier financier", "u_etf": "FNB : positions", "u_listing": "Sociétés : période d’inscription",
             "SUPPORTED": "étayé", "PARTIALLY_SUPPORTED": "partiellement étayé", "UNSUPPORTED": "non étayé", "UNAVAILABLE": "indisponible", "MISSING_SOURCE": "source manquante", "NOT_APPLICABLE": "sans objet selon la définition d’origine",
             "u_rules": "Sociétés : étayé = un dossier de trésorerie sourcé sur la fiche ; partiellement étayé = des observations sourcées sans dossier de trésorerie ; non étayé = aucune observation sourcée ; indisponible = entrée d’identité seulement (aucune fiche). FNB : étayé = fichier complet daté du promoteur ; partiellement étayé = principales positions seulement ; indisponible = aucune position et aucune source suivante nommée ; source manquante = aucune position, source suivante nommée ; sans objet = un fonds à swap n’a pas de positions ordinaires (sa référence de swap est une autre base). Période d’inscription : une seule observation datée n’est pas une période ; elle est comptée comme partiellement étayée.",
             "u_none": "aucun"}}
STATES = ("SUPPORTED", "PARTIALLY_SUPPORTED", "UNSUPPORTED", "UNAVAILABLE", "MISSING_SOURCE", "NOT_APPLICABLE")


def zh(k, lang):
    return ZH["fr" if lang == "fr" else "en"][k]


def overlap_html(cards, ts, c, lang) -> str:
    """Every pair of the compared funds (up to three pairs), each computed or refused with its reasons, and what each side's weight is."""
    import itertools
    e = K.esc; out = []
    for (i, a), (j, b) in itertools.combinations(list(enumerate(cards)), 2):
        ov = etf.overlap(a, b, c["issuer_keys"])
        h = f'<section data-overlap-pair="{e(ts[i])}~{e(ts[j])}" data-overlap="{e(ov["status"])}"><h2>{e(zh("ov_pair", lang).format(a=ts[i], b=ts[j]))}</h2>'
        if ov["status"] != "COMPUTED":
            out.append(h + f'<p>{e(x("ov_no", lang).format(r="; ".join(cf(r_, lang) for r_ in ov["reasons"])))}</p></section>'); continue
        txt = x("ov_ok", lang).format(d=ov["as_of"], p=K.num(ov["overlap_percent"], lang, 2))
        if ov["line_matched_percent"] not in ("0", "0.00"):
            txt += " " + zh("ov_line", lang).format(p=K.num(ov["line_matched_percent"], lang, 2)) + "."
        keys = ("issuer_keyed", "line_only", "no_identity", "cash", "derivative", "collateral", "other_unclassified", "held_fund", "file_residual")
        rows = [[e(zh(k, lang))] + [f'<span data-part="{k}">{e(K.num(sd[k + "_weight"], lang, 2))}</span>' for sd in ov["sides"]] for k in keys]
        mg = [f'{sd["fund"]}{_c(lang)} ' + ", ".join(f'{m["issuer"]} ({zh("lines", lang).format(n=m["lines"])}, {K.num(m["weight"], lang, 2)} %)' for m in sd["merged_issuer_lines"]) for sd in ov["sides"] if sd["merged_issuer_lines"]]
        out.append(h + f'<p data-overlap-percent="{e(ov["overlap_percent"])}">{e(txt)}</p>' + K.table(zh("ov_parts", lang), [zh("part", lang)] + [sd["fund"] for sd in ov["sides"]], rows)
                   + (f'<p class="mut" data-merged-lines="1">{e(zh("merged", lang).format(m=_frtypo.sep(lang).join(mg)))}</p>' if mg else "") + "</section>")
    if any('data-overlap="COMPUTED"' in o for o in out):                                  # the identity rule once, after the pairs
        out.append(f'<p class="mut" data-overlap-rule="1">{e(zh("ov_rule", lang))}</p>')
    return "".join(out)


def coverage_text(cd, lang) -> str:
    """One compared fund's holdings date and how much of 100 the card's table covers (complete, partial or none, with the reason)."""
    from decimal import Decimal
    h = cd.get("holdings")
    if not h:
        return zh("cov_none", lang).format(r=cf(cd.get("holdings_unavailable") or x("na", lang), lang))
    n = len(h.get("rows") or []); wt = Decimal(str(h.get("weight_total") or "0"))
    if h.get("completeness") == "COMPLETE":
        return zh("cov_complete", lang).format(d=h["as_of"], n=n, w=K.num(str(wt), lang, 2))
    return zh("cov_partial", lang).format(d=h["as_of"], n=n, w=K.num(str(wt), lang, 2), r=K.num(str(Decimal(100) - wt), lang, 2))


def universe_register(c) -> list[dict]:
    """Per pool: the fixed member lists and each member's state on three counted dimensions. No member is ever dropped; the denominator is
    the number of members recorded in the catalog for that pool."""
    out = []
    for pool in sorted({cd.get("pool") for cd in c.get("etfs", {}).values()} | {cc.get("pool") for cc in c.get("companies", {}).values()} - {None}):
        cos = {t: cc for t, cc in c.get("companies", {}).items() if cc.get("pool") == pool}; efs = {t: cd for t, cd in c.get("etfs", {}).items() if cd.get("pool") == pool}

        def co_case(cc):
            if "listing" not in cc:
                return "UNAVAILABLE"
            fs = cc.get("field_status") or {}
            if str(fs.get("cash_case") or cc.get("card_status") or "").startswith("SOURCED_CASH_CASE"):
                return "SUPPORTED"
            return "PARTIALLY_SUPPORTED" if cc.get("observations") else "UNSUPPORTED"

        def co_listing(cc):
            if "listing" not in cc:
                return "UNAVAILABLE"
            lst = cc.get("listing") or {}
            if not lst.get("listing_id"):
                return "MISSING_SOURCE" if lst.get("next_source") else "UNSUPPORTED"
            return "SUPPORTED" if lst.get("interval") else "PARTIALLY_SUPPORTED"

        def etf_h(cd):
            h = cd.get("holdings")
            if h:
                return "SUPPORTED" if h.get("completeness") == "COMPLETE" else "PARTIALLY_SUPPORTED"
            if cd.get("structure") == "synthetic_total_return_swap":
                return "NOT_APPLICABLE"
            return "MISSING_SOURCE" if cd.get("next_source") else "UNAVAILABLE"
        for dim, members, fn in (("u_co", cos, co_case), ("u_listing", cos, co_listing), ("u_etf", efs, etf_h)):
            st = {k: [] for k in STATES}
            for t, rec in sorted(members.items()):
                st[fn(rec)].append(t)
            if sum(len(v) for v in st.values()) != len(members):                    # the denominator never moves
                raise DeltaRefusal("COVERAGE_DENOMINATOR", f"{pool} {dim}: members not all counted")
            out.append({"pool": pool, "dimension": dim, "denominator": len(members), "states": st})
    return out


def universe_html(c, lang) -> str:
    e = K.esc; rows = []
    for r in universe_register(c):
        pl = x(r["pool"], lang) if r["pool"] in X["en"] else r["pool"]
        cells = [f'<span data-universe="{e(r["pool"])}:{e(r["dimension"])}:{k}" data-count="{len(v)}">{len(v)}</span>' for k, v in r["states"].items()]
        names = _frtypo.sep(lang).join(f'{zh(k, lang)}{_c(lang)} {", ".join(v)}' for k, v in r["states"].items() if v) or zh("u_none", lang)
        rows.append([e(f"{pl} — {zh(r['dimension'], lang)}"), f'<span data-denominator="{r["denominator"]}">{r["denominator"]}</span>'] + cells + [e(names)])
    return (f'<section data-universe-limits="1" aria-labelledby="h-univ"><h2 id="h-univ">{e(zh("u_h", lang))}</h2><p>{e(zh("u_lead", lang))}</p>'
            + K.table(zh("u_h", lang), [zh("u_dim", lang), zh("u_den", lang)] + [zh(k, lang) for k in STATES] + [zh("u_names", lang)], rows, numeric_from=1)
            + f'<p class="mut">{e(zh("u_rules", lang))}</p></section>')


# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(X, BASIS)
_frtypo.fr_tables(YH)
_frtypo.fr_tables(ZH)
