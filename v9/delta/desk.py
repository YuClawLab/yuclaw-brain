"""Customer interface over a DESK directory (N3/N5/N6): research desk, company brief, scenario workspace, model changes,
exports, printable brief and update inbox. EN/FR with every link preserving company + scenario + inputs.

The desk is read-only data built by a run tool (DESK.json, cases/, briefs/, updates/) plus one writable area: the
append-only scenario journal (scenarios/). Nothing here approves facts, applies model changes or contacts anyone.
Rendering follows the workbench rules: no script, every value escaped, downloads only from per-company whitelists."""
from __future__ import annotations

import contextvars
import html
import json
import pathlib
import re
import urllib.parse
from decimal import Decimal as D, Inexact, Rounded, localcontext

from v9.delta import workspace as w
from v9.delta.brief import fr_numbers
from v9.delta.contracts import DeltaRefusal
from v9.delta.textsafe import ext_href, safe_href, reveal as _reveal
from v9.delta.store import validate_root

TICKER = re.compile(r"^[A-Z]{1,5}$")
COMPANY_BRIEF_SCHEMA = "yuclaw.delta.company-brief/1"
BRIEF_SECTIONS = ("what_changed", "why_it_matters", "could_change", "next_evidence")
MAX_QUESTIONS = 5
STATES = ("MODEL", "BRIEF", "SOURCED_FACTS", "IDENTITY_ONLY")

S = {"en": {"desk": "Research desk", "canada": "Canada (TSX)", "projects": "Projects", "thesis": "Thesis", "brief": "Company brief", "workspace": "Scenarios", "changes": "Model changes", "exports": "Exports", "updates": "Updates", "protection": "AI Protection", "lang": "Français",
            "skip": "Skip to content", "search": "Search ticker or name", "pool": "Pool", "all": "All", "state": "Coverage", "filter": "Filter", "ticker": "Ticker", "name": "Company",
            "latest": "Latest filing retrieved", "checked": "Checked", "fresh": "Freshness", "open": "Open", "no_rank": "No ranking: rows are alphabetical within each pool. Coverage says what YUCLAW has, not what to buy.",
            "MODEL": "Brief + scenario model", "BRIEF": "Brief only (no scenario model)", "SOURCED_FACTS": "Sourced facts, no brief", "IDENTITY_ONLY": "Identity and filings only",
            "neocloud": "Neocloud and AI infrastructure", "technology": "Technology", "oil": "Oil and gas",
            "what_changed": "What changed", "why_it_matters": "Why it matters", "could_change": "What could change this interpretation", "next_evidence": "Next evidence to check",
            "conclusion": "Conclusion", "questions": "Questions for you (at most five)", "sources": "Sources", "limits": "Limitations", "status": "Status",
            "run": "Recalculate", "window": "Three-year window starting", "icase": "Cash interest case", "reference": "reference case", "low": "low case", "high": "high case", "contract": "contract-consistent case",
            "oc": "Operating cash before interest", "capex": "Capex excl. capitalized interest", "your": "your estimate, $m", "issue": "Issue", "put": "Put fraction", "conv": "Convert fraction", "settle": "Share-settled fraction",
            "cyear": "Conversion year", "option": "Purchasers' option exercised (unknown in filings)", "price": "Share price at conversion ($, blank = not applied)", "opencash": "Usable cash at window start ($m, blank = unknown)",
            "target": "Target cash per share ($, blank = none)", "waterfall": "Three-year cash waterfall", "timeline": "Obligation timeline", "shares": "Share bridge", "settlement": "Settlement comparison",
            "breakeven": "Break-even", "sens": "Two-variable sensitivity", "compare": "Before and after", "saved": "Saved scenarios", "save": "Save as new scenario", "savever": "Save as new version",
            "dup": "Duplicate", "sname": "Scenario name", "history": "History", "reopen": "Reopen", "vs": "Compare with", "unavailable": "UNAVAILABLE", "needs": "needs", "item": "Item",
            "before": "Before", "after": "After", "change": "Change", "physical": "Shares (physical)", "cash": "Cash", "combination": "Combination (cash for principal, shares for the rest)",
            "cashout": "cash out ($m)", "newshares": "new shares (m)", "download_wb": "Download financing workbook (xlsx, formulas)", "print": "Printable brief", "grid_x": "Columns vary", "grid_y": "Rows vary",
            "values": "values, comma-separated", "output": "Result shown", "build_grid": "Build grid", "reported": "Reported cash (from filings)", "opening": "opening", "closing": "closing",
            "scheduled": "scheduled", "matured": "matured", "converted_shares": "converted in shares", "converted_cash": "converted, paid in cash", "transactions": "Transaction states",
            "long": "Other obligations to keep in view", "obs": "Dated share observations", "baseline": "Baseline", "inc": "Increase over the old count", "own": "Ownership given up by existing holders",
            "since": "Since the previous brief", "inbox": "Update inbox", "package": "Download change package (zip)", "files": "Files", "verify": "Check: download, then compare its SHA-256 with this list.",
            "proposed": "Proposed (pending your approval)", "current_model": "Current model", "nothing": "Nothing yet.", "reproduced": "reproduced exactly", "CASE_CHANGED": "sourced inputs changed since this was saved",
            "RESULT_MISMATCH": "result differs with identical inputs — engine changed; treat with care", "REPRODUCED": "reproduced exactly", "default": "default (no put, no conversion, blank operating inputs)",
            "saved_version": "saved version", "fictional": "FICTIONAL", "nocase": "No scenario case exists for this company yet.", "nobrief": "No brief yet for this company.", "per_share": "per share ($)",
            "after_obl": "cash after obligations", "hurdle": "operating cash needed for the target", "gap": "gap to your operating cash", "inmoney": "in the money", "conv_price": "conversion price",
            "prin_all": "Principal due by period (all instruments, this scenario)", "trail": "Evidence trail (fact ids behind each statement)", "gap_note": "Negative closing cash in {years} is an UNRESOLVED funding gap: it is shown, never filled by assumed borrowing or share issuance.",
            "practice": "Practice (fictional)", "four": "Four hypothetical cases", "ds_title": "Decision summary", "ds_change": "What materially changed", "ds_rows": "Affected rows", "sched_variant": "Principal schedule view", "print_sel": "Printable brief with this scenario", "unknown": "unknown", "cov_reported": "Last reported schedule ({d}):", "cov2_line": "complete coupon dates {c}; known amount, incomplete dates {i}; unquantified {u}; total {tot} ($m) — {pct}% with complete dates (same date and basis).", "cov_excluded": "Excluded (later than the schedule date)", "cov_recon": "Dated reconstruction ({d}):", "cov_rows": "Membership by instrument, amount basis and date", "cov_dates": "payment dates", "interest_lbl": "interest", "amort": "amortization", "cov_prev": "Audit of the previous 36.2%", "conditional": "conditional", "bridge2_line": "Total {tot}: known {known} + June 2025 series {cond} (conditional on the August exchange settling; {alt} if it did not). Previous figure {prev}.", "by_payment": "By instrument and payment date", "components": "What the totals include", "components_note": "Known and conditional components are shown apart; nothing unresolved is added to an unqualified total.", "known": "known", "if_not_settled": "if the exchange did not settle", "maturity_cash": "maturity cash ($m)", "interest27": "2027 interest ($m)", "unquantified": "Not quantified (unknown, not zero)", "recon_title": "June 2025 notes: principal bridge", "recon_lead": "Original principal, accreted redemption amount and carrying value are different quantities; coupons and conversion use ORIGINAL principal.", "orig_issued": "original issued", "orig_conv": "original converted (2025)", "orig_0630": "original remaining 30 Jun 2026", "orig_exch": "original exchanged 24 Aug 2026 (scheduled)", "orig_left": "original remaining after exchange", "factor": "accretion factor at maturity", "accr_0630": "contract accreted amount 30 Jun 2026", "redemption": "contract redemption at maturity", "issuer_col": "issuer table 'principal outstanding'", "carrying": "carrying amount 30 Jun 2026", "residual": "issuer table − contract", "conv_cap": "conversion shares (capacity)", "conflict": "Source conflict", "missing_ev": "Missing evidence", "exchange": "Exchange", "readings": "Readings tested", "new_issue": "New issue", "coupon": "Coupons", "conversion": "Conversion", "capped_call": "Capped calls", "cost": "cost", "proceeds_bridge": "Financing proceeds bridge ($m) — cash received is not cash still held", "commence_title": "Commencement evidence (amortization triggers)", "trigger": "contract trigger", "latest_ev": "latest evidence", "none_found": "none found", "reviewed_docs": "{n} documents reviewed", "two_figures": "Why two put-case figures ({a} and {b})?", "same": "Same", "differs": "Differs", "prov_case": "Case v{v} ({d}), sources to {asof}", "prov_scn": "scenario {n} v{v}", "sel_scn": "Selected scenario", "ds_since": "What changed since the previous brief (and when the evidence was available)", "ds_uncert": "Uncertainty most able to change this", "kind_fact": "Sourced facts", "kind_derived": "Derived figures", "kind_hypothetical": "Hypothetical inputs", "kind_conflict": "Unresolved conflicts", "ds_ids": "Identifiers and record links", "ds_conseq": "Consequence under the selected assumptions", "ds_ref": "Reference computation (named demonstration, not the selected scenario)", "ds_live": "{name}: cash available for operations ends {y} at {ops}; total cash {tot}.", "ds_live_gap": "First year with a funding gap: {g}.", "ds_live_hidden": "The positive total hides a shortfall in cash available for operations.", "ds_live_nogap": "No funding gap in this window under these inputs — this is not a solvency conclusion.", "ds_unsaved": "Unsaved inputs", "ds_live_noopen": "{name}: cash available for operations is not computed — opening cash not entered.", "ds_next": "Next source that could resolve uncertainty", "mgmt_sched": "Management's dated schedule (10-Q)", "contract_view": "Principal: management schedule vs contract reconstruction", "contract_note": "Commencement dates are not observed; each contract row names its assumption. The difference to management is shown under each value.", "terms_table": "Contract terms (clause, use, condition, evidence, consequence)", "t_use": "permitted use / term", "t_cond": "contractual condition", "t_sat": "evidence the condition is met", "t_cons": "model consequence", "terms_lang": "Clause descriptions summarize the source-language (English) contracts; they are not quotations.", "coverage": "Coverage of dated principal by sourced schedules", "coverage_line": "{src} of {tot} ($m, {pct}%) has sourced coupon dates; the rest is unresolved and interest stays partly a run-rate.", "bridge27": "2027 interest bridge by instrument and payment date", "bridge_line": "Total {tot}: older six series {old} + August 2026 series {new}. The previous figure {prev} used a run-rate for the older series.", "fin_req": "financing requirement — not money held", "hidden_shortfall": "A positive total hides a shortfall in cash available for operations: reserved funds cannot pay these obligations.", "packet": "Review packet", "packet_note": "Only the interpretations that materially change results. Recommendations are evidence-backed; decisions are yours. The full review queue stays available.", "p_evidence": "Evidence", "p_reco": "Recommendation", "p_compet": "Competing interpretation", "p_effect": "Numerical effect", "events": "Filings and amendments affecting this draft", "funding": "Funding by account", "funding_note": "Reserved funds pay only eligible uses, capped by the eligible amount, the balance and the authorized release; they never cover a convertible put or general needs. Release amounts are YOUR hypothetical inputs unless a sourced schedule exists.",
            "funded_capex_row": "Capex paid from project funds", "capex_ops_row": "Capex paid from cash available for operations", "funded_ds_row": "Debt service paid from debt-service funds", "gap_row": "Funding gap in cash available for operations", "reserved_row": "Reserved funds remaining (not usable elsewhere)",
            "first_gap": "First year with a funding gap", "none_in_window": "none in this window", "year_res": "annual inputs: the year, not a month", "acct_detail": "Accounts, permitted uses and sources", "opening_lbl": "opening",
            "elig": "Eligible project capex", "rel": "Project-fund release", "dsrel": "Debt-service reserve applied", "hyp": "hypothetical, $m", "interest_cmp": "Cash interest: flat reference vs dated schedule (low–high)", "total": "Total",
            "eligibility": "Computed eligibility to apply (not your decision)", "eligible_yes": "eligible", "eligible_no": "not eligible", "owner_state": "Your decision", "question": "Research question", "evidence": "Dated evidence summary", "inputs": "Inputs and their status (observed, derived, assumed, unavailable)", "four_base": "Base (case A) taken from", "four_base_screen": "the scenario on screen (select a 'Compare with' scenario to use it as the base)", "four_needs": "Enter operating cash and capex for the window to see the four-case attribution", "eff_put": "put effect (B − A)", "eff_capex": "capex effect (C − A)", "interaction": "interaction",
            "demo_inputs": "Hypothetical: operating cash, capex and opening cash are demonstration inputs entered here, not company forecasts. Sourced terms keep their review status (pending owner review).",
            "reconcile": "{y} closing cash: A {a} − D {d} → D − A = {comb} = put {put} + capex {cap} + interaction {inter}.",
            "interaction_note": "Interaction = (D − A) − (B − A) − (C − A). It is zero here because nothing in the engine couples the two changes (0% coupon on the 2032 notes, no interest on cash, no financing feedback); a non-zero value would be shown, not absorbed.",
            "historical": "Historical / superseded (kept for traceability; not current validated output)", "prin_row": "Principal due ($m)", "int_row": "Cash interest, selected case ($m)",
            "local": "Local private tool. Research draft: figures pending owner review; not investment advice."},
     "fr": {"desk": "Bureau de recherche", "canada": "Canada (TSX)", "projects": "Projets", "thesis": "Thèse", "brief": "Note sur la société", "workspace": "Scénarios", "changes": "Changements du modèle", "exports": "Exports", "updates": "Mises à jour", "protection": "Protection IA", "lang": "English",
            "skip": "Aller au contenu", "search": "Chercher un symbole ou un nom", "pool": "Groupe", "all": "Tous", "state": "Couverture", "filter": "Filtrer", "ticker": "Symbole", "name": "Société",
            "latest": "Dernier dépôt récupéré", "checked": "Vérifié", "fresh": "Fraîcheur", "open": "Ouvrir", "no_rank": "Aucun classement : ordre alphabétique dans chaque groupe. La couverture décrit ce que YUCLAW possède, pas quoi acheter.",
            "MODEL": "Note + modèle de scénario", "BRIEF": "Note seule (pas de modèle de scénario)", "SOURCED_FACTS": "Faits sourcés, pas de note", "IDENTITY_ONLY": "Identité et dépôts seulement",
            "neocloud": "Néo-nuage et infrastructure d'IA", "technology": "Technologie", "oil": "Pétrole et gaz",
            "what_changed": "Ce qui a changé", "why_it_matters": "Pourquoi c'est important", "could_change": "Ce qui pourrait changer cette lecture", "next_evidence": "Prochaines preuves à vérifier",
            "conclusion": "Conclusion", "questions": "Questions pour vous (cinq au plus)", "sources": "Sources", "limits": "Limites", "status": "Statut",
            "run": "Recalculer", "window": "Fenêtre de trois ans commençant en", "icase": "Hypothèse d'intérêts payés", "reference": "cas de référence", "low": "cas bas", "high": "cas haut", "contract": "cas cohérent avec les contrats",
            "oc": "Trésorerie d'exploitation avant intérêts", "capex": "Investissements hors intérêts capitalisés", "your": "votre estimation, M$", "issue": "Émission", "put": "Part vendue (put)", "conv": "Part convertie", "settle": "Part réglée en actions",
            "cyear": "Année de conversion", "option": "Option des acquéreurs exercée (inconnu dans les dépôts)", "price": "Cours à la conversion ($, vide = non appliqué)", "opencash": "Trésorerie utilisable au début (M$, vide = inconnue)",
            "target": "Cible de trésorerie par action ($, vide = aucune)", "waterfall": "Cascade de trésorerie sur trois ans", "timeline": "Calendrier des obligations", "shares": "Pont des actions", "settlement": "Comparaison des règlements",
            "breakeven": "Point mort", "sens": "Sensibilité à deux variables", "compare": "Avant et après", "saved": "Scénarios enregistrés", "save": "Enregistrer comme nouveau scénario", "savever": "Enregistrer une nouvelle version",
            "dup": "Dupliquer", "sname": "Nom du scénario", "history": "Historique", "reopen": "Rouvrir", "vs": "Comparer avec", "unavailable": "INDISPONIBLE", "needs": "requiert", "item": "Élément",
            "before": "Avant", "after": "Après", "change": "Écart", "physical": "Actions (physique)", "cash": "Numéraire", "combination": "Mixte (numéraire pour le principal, actions pour le reste)",
            "cashout": "décaissement (M$)", "newshares": "actions nouvelles (M)", "download_wb": "Télécharger le classeur de financement (xlsx, formules)", "print": "Note imprimable", "grid_x": "Les colonnes varient", "grid_y": "Les lignes varient",
            "values": "valeurs séparées par des virgules", "output": "Résultat affiché", "build_grid": "Construire la grille", "reported": "Trésorerie publiée (dépôts)", "opening": "ouverture", "closing": "clôture",
            "scheduled": "prévu", "matured": "échu", "converted_shares": "converti en actions", "converted_cash": "converti, payé en numéraire", "transactions": "États des opérations",
            "long": "Autres obligations à garder en vue", "obs": "Observations datées du nombre d'actions", "baseline": "Base", "inc": "Hausse par rapport à l'ancien nombre", "own": "Part de propriété cédée par les actionnaires existants",
            "since": "Depuis la note précédente", "inbox": "Boîte des mises à jour", "package": "Télécharger le dossier de changements (zip)", "files": "Fichiers", "verify": "Contrôle : téléchargez, puis comparez le SHA-256 avec cette liste.",
            "proposed": "Proposé (en attente de votre approbation)", "current_model": "Modèle actuel", "nothing": "Rien pour l'instant.", "reproduced": "reproduit à l'identique", "CASE_CHANGED": "les données sourcées ont changé depuis l'enregistrement",
            "RESULT_MISMATCH": "résultat différent avec des données identiques — moteur modifié ; prudence", "REPRODUCED": "reproduit à l'identique", "default": "par défaut (ni put ni conversion, données d'exploitation vides)",
            "saved_version": "version enregistrée", "fictional": "FICTIF", "nocase": "Aucun cas de scénario pour cette société.", "nobrief": "Pas encore de note pour cette société.", "per_share": "par action ($)",
            "after_obl": "trésorerie après obligations", "hurdle": "trésorerie d'exploitation requise pour la cible", "gap": "écart avec votre trésorerie d'exploitation", "inmoney": "dans la monnaie", "conv_price": "prix de conversion",
            "prin_all": "Principal dû par période (tous instruments, ce scénario)", "trail": "Piste de preuves (identifiants des faits derrière chaque énoncé)", "gap_note": "Une trésorerie de clôture négative en {years} est un besoin de financement NON RÉSOLU : il est affiché, jamais comblé par un emprunt ou une émission d'actions supposés.",
            "practice": "Exercice (fictif)", "four": "Quatre cas hypothétiques", "ds_title": "Synthèse de décision", "ds_change": "Ce qui change de façon importante", "ds_rows": "Lignes touchées", "sched_variant": "Vue de l'échéancier du principal", "print_sel": "Note imprimable avec ce scénario", "unknown": "inconnu", "cov_reported": "Dernier échéancier publié ({d}) :", "cov2_line": "dates de coupon complètes {c} ; montant connu, dates incomplètes {i} ; non quantifié {u} ; total {tot} (M$) — {pct} % avec dates complètes (même date, même base).", "cov_excluded": "Exclu (postérieur à la date de l'échéancier)", "cov_recon": "Reconstitution datée ({d}) :", "cov_rows": "Composition par instrument, base de montant et date", "cov_dates": "dates de paiement", "interest_lbl": "intérêts", "amort": "amortissement", "cov_prev": "Audit des 36,2 % précédents", "conditional": "conditionnel", "bridge2_line": "Total {tot} : connu {known} + séries de juin 2025 {cond} (conditionnel au règlement de l'échange d'août ; {alt} sinon). Chiffre précédent {prev}.", "by_payment": "Par instrument et date de paiement", "components": "Ce que comprennent les totaux", "components_note": "Composantes connues et conditionnelles séparées ; rien de non résolu n'entre dans un total sans réserve.", "known": "connu", "if_not_settled": "si l'échange n'a pas été réglé", "maturity_cash": "trésorerie à l'échéance (M$)", "interest27": "intérêts 2027 (M$)", "unquantified": "Non quantifié (inconnu, pas nul)", "recon_title": "Obligations de juin 2025 : pont du principal", "recon_lead": "Principal d'origine, montant de remboursement accrété et valeur comptable sont des grandeurs différentes ; coupons et conversion portent sur le principal d'ORIGINE.", "orig_issued": "principal d'origine émis", "orig_conv": "principal d'origine converti (2025)", "orig_0630": "principal d'origine restant au 30 juin 2026", "orig_exch": "principal d'origine échangé le 24 août 2026 (prévu)", "orig_left": "principal d'origine restant après l'échange", "factor": "facteur d'accrétion à l'échéance", "accr_0630": "montant accrété contractuel au 30 juin 2026", "redemption": "remboursement contractuel à l'échéance", "issuer_col": "tableau de l'émetteur « principal en circulation »", "carrying": "valeur comptable au 30 juin 2026", "residual": "tableau de l'émetteur − contrat", "conv_cap": "actions de conversion (capacité)", "conflict": "Conflit de sources", "missing_ev": "Preuve manquante", "exchange": "Échange", "readings": "Lectures testées", "new_issue": "Nouvelle émission", "coupon": "Coupons", "conversion": "Conversion", "capped_call": "Options d'achat plafonnées", "cost": "coût", "proceeds_bridge": "Pont du produit de financement (M$) — trésorerie reçue n'est pas trésorerie encore détenue", "commence_title": "Preuves de mise en service (déclencheurs d'amortissement)", "trigger": "déclencheur contractuel", "latest_ev": "dernière preuve", "none_found": "aucune trouvée", "reviewed_docs": "{n} documents examinés", "two_figures": "Pourquoi deux chiffres pour le cas du put ({a} et {b}) ?", "same": "Identique", "differs": "Diffère", "prov_case": "Dossier v{v} ({d}), sources jusqu'au {asof}", "prov_scn": "scénario {n} v{v}", "sel_scn": "Scénario choisi", "ds_since": "Ce qui a changé depuis la note précédente (et quand la preuve était disponible)", "ds_uncert": "Incertitude la plus susceptible de changer ce résultat", "kind_fact": "Faits sourcés", "kind_derived": "Chiffres dérivés", "kind_hypothetical": "Données hypothétiques", "kind_conflict": "Conflits non résolus", "ds_ids": "Identifiants et liens vers les registres", "ds_conseq": "Conséquence selon les hypothèses choisies", "ds_ref": "Calcul de référence (démonstration nommée, pas le scénario choisi)", "ds_live": "{name} : la trésorerie disponible pour l'exploitation finit {y} à {ops} ; trésorerie totale {tot}.", "ds_live_gap": "Première année avec un besoin de financement : {g}.", "ds_live_hidden": "Le total positif masque un besoin dans la trésorerie disponible pour l'exploitation.", "ds_live_nogap": "Aucun besoin de financement dans cette fenêtre avec ces données — ce n'est pas une conclusion de solvabilité.", "ds_unsaved": "Données non enregistrées", "ds_live_noopen": "{name} : la trésorerie disponible pour l'exploitation n'est pas calculée — trésorerie d'ouverture non saisie.", "ds_next": "Prochaine source pouvant lever l'incertitude", "mgmt_sched": "Échéancier daté de la direction (10-Q)", "contract_view": "Principal : échéancier de la direction contre reconstitution contractuelle", "contract_note": "Les mises en service ne sont pas observées ; chaque ligne contractuelle nomme son hypothèse. L'écart avec la direction figure sous chaque valeur.", "terms_table": "Clauses contractuelles (clause, usage, condition, preuve, conséquence)", "t_use": "usage / clause", "t_cond": "condition contractuelle", "t_sat": "preuve que la condition est remplie", "t_cons": "conséquence dans le modèle", "terms_lang": "Les descriptions résument les contrats en langue source (anglais) ; ce ne sont pas des citations.", "coverage": "Couverture du principal daté par des échéanciers sourcés", "coverage_line": "{src} sur {tot} (M$, {pct} %) ont des dates de coupon sourcées ; le reste n'est pas résolu et les intérêts restent en partie un rythme.", "bridge27": "Pont des intérêts 2027 par instrument et date de paiement", "bridge_line": "Total {tot} : six séries anciennes {old} + séries d'août 2026 {new}. Le chiffre précédent {prev} utilisait un rythme pour les séries anciennes.", "fin_req": "besoin de financement — pas de l'argent détenu", "hidden_shortfall": "Un total positif masque un besoin dans la trésorerie disponible pour l'exploitation : les fonds réservés ne peuvent pas payer ces obligations.", "packet": "Dossier de revue", "packet_note": "Seulement les interprétations qui changent les résultats. Les recommandations reposent sur les preuves ; les décisions vous appartiennent. La file de revue complète reste disponible.", "p_evidence": "Preuves", "p_reco": "Recommandation", "p_compet": "Interprétation concurrente", "p_effect": "Effet chiffré", "events": "Dépôts et amendements touchant ce brouillon", "funding": "Financement par compte", "funding_note": "Les fonds réservés ne paient que les usages admissibles, plafonnés par le montant admissible, le solde et le déblocage autorisé ; ils ne couvrent jamais un put de convertibles ni des besoins généraux. Les déblocages sont VOS hypothèses sauf échéancier sourcé.",
            "funded_capex_row": "Investissements payés par les fonds de projet", "capex_ops_row": "Investissements payés par la trésorerie d'exploitation", "funded_ds_row": "Service de la dette payé par les fonds réservés", "gap_row": "Besoin de financement de la trésorerie d'exploitation", "reserved_row": "Fonds réservés restants (non utilisables ailleurs)",
            "first_gap": "Première année avec un besoin de financement", "none_in_window": "aucune dans cette fenêtre", "year_res": "données annuelles : l'année, pas un mois", "acct_detail": "Comptes, usages autorisés et sources", "opening_lbl": "ouverture",
            "elig": "Investissements de projet admissibles", "rel": "Déblocage des fonds de projet", "dsrel": "Réserve de service de la dette utilisée", "hyp": "hypothèse, M$", "interest_cmp": "Intérêts payés : référence constante contre échéancier daté (bas–haut)", "total": "Total",
            "eligibility": "Admissibilité calculée à l'application (pas votre décision)", "eligible_yes": "admissible", "eligible_no": "non admissible", "owner_state": "Votre décision", "question": "Question de recherche", "evidence": "Résumé daté des preuves", "inputs": "Données et leur statut (observé, dérivé, supposé, indisponible)", "four_base": "Base (cas A) issue de", "four_base_screen": "le scénario affiché (choisissez un scénario « Comparer avec » pour l'utiliser comme base)", "four_needs": "Saisissez la trésorerie d'exploitation et les investissements de la fenêtre pour voir l'attribution en quatre cas", "eff_put": "effet du put (B − A)", "eff_capex": "effet des investissements (C − A)", "interaction": "interaction",
            "demo_inputs": "Hypothétique : trésorerie d'exploitation, investissements et trésorerie d'ouverture sont des données de démonstration saisies ici, pas des prévisions de la société. Les termes sourcés gardent leur statut de revue (en attente).",
            "reconcile": "Trésorerie de clôture {y} : A {a} − D {d} → D − A = {comb} = put {put} + investissements {cap} + interaction {inter}.",
            "interaction_note": "Interaction = (D − A) − (B − A) − (C − A). Elle est nulle ici car rien dans le moteur ne relie les deux changements (coupon de 0 % des obligations 2032, pas d'intérêts sur la trésorerie, pas de financement induit) ; une valeur non nulle serait affichée, pas absorbée.",
            "historical": "Historique / remplacé (conservé pour la traçabilité ; pas un résultat validé actuel)", "prin_row": "Principal dû (M$)", "int_row": "Intérêts payés, hypothèse retenue (M$)",
            "local": "Outil privé local. Brouillon de recherche\u00a0: chiffres en attente de revue\u00a0; pas un conseil en placement."}}
ROW = {"operating_cash_before_interest": ("Operating cash before interest", "Trésorerie d’exploitation avant intérêts"), "capex": ("− Capex", "− Investissements"),
       "cash_interest": ("− Cash interest", "− Intérêts payés"), "principal": ("− Principal due", "− Principal dû"), "cash_after_obligations": ("= Cash after obligations", "= Trésorerie après obligations"),
       "shares_period_end": ("Shares at period end (m)", "Actions en fin de période (M)"), "per_share": ("Per share ($)", "Par action ($)"), "closing_usable_cash": ("Closing cash available for operations", "Trésorerie de clôture disponible pour l’exploitation"),
       "conversion_shares": ("Conversion shares (m)", "Actions de conversion (M)"), "capped_call_offset": ("Capped-call offset (m)", "Compensation du capped call (M)"),
       "new_shares_net": ("New shares, net (m)", "Actions nouvelles nettes (M)"), "after_all_events": ("Shares after all events (m)", "Actions après tous les événements (M)"),
       "increase_over_old_count": ("Increase over old count", "Hausse vs ancien nombre"), "ownership_given_up_by_existing_holders": ("Ownership given up", "Part de propriété cédée")}
MISSING_FR = {"opening usable cash": "trésorerie utilisable d'ouverture", "operating cash before interest": "trésorerie d'exploitation avant intérêts", "capex": "investissements", "cash interest": "intérêts payés",
              "opening usable cash at the start of the window (customer input)": "trésorerie utilisable au début de la fenêtre (votre donnée)", "share price at conversion": "cours à la conversion"}


# R03-36: the scenario page's labels say ul("$m", lang) and "(m)". For a case stated in another (single) scale they state that scale, so an amount is entered and read in the case's own unit.
_CASE_UNIT = contextvars.ContextVar("yuclaw_case_unit", default=None)
_M_FR = {"units": "{c}", "thousands": "milliers de {c}", "millions": "millions de {c}", "billions": "milliards de {c}"}; _S_FR = {"shares": "actions", "thousand shares": "milliers d’actions", "million shares": "millions d’actions", "billion shares": "milliards d’actions"}


def case_unit_words(case):
    """((money en, fr), (shares en, fr)) when the case is not stated in millions and million shares; None keeps the existing labels."""
    c = w.case_scales(case or {})
    if c["state"] == "UNKNOWN" or c["money"] == c["shares"] == 10 ** 6:
        return None
    cur = c["unit"][:3]; m = next(k for k, v in w.MONEY_SCALES.items() if v == c["money"]); sh = next(k for k, v in w.SHARE_SCALES.items() if v == c["shares"])
    return (cur if m == "units" else f"{cur} {m}", _M_FR[m].format(c=cur)), (sh, _S_FR[sh])


def ul(text: str, lang=None) -> str:
    u = _CASE_UNIT.get()
    if u is None or not isinstance(text, str):
        return text
    (me, mf), (se, sf) = u
    if text in ("m", "$m"):                                                  # a bare column heading follows the page's language
        return {"m": (se, sf), "$m": (me, mf)}[text][lang == "fr"]
    text = text.replace("$m", me).replace("M$", mf)
    return re.sub(r"\(m\)", f"({se})", re.sub(r"\(M\)", f"({sf})", text))


def share_words(text: str, case, lang) -> str:
    """The thesis sentence says 'million shares'; a case stated in another share scale says its own (R03-36)."""
    n = w.case_scales(case)["shares"]; sh = next((k for k, v in w.SHARE_SCALES.items() if v == n), "million shares")
    return text if sh == "million shares" else text.replace("millions d'actions", _S_FR[sh].replace("’", "'")).replace("million shares", sh)


def t(k, lang):
    return ul(S["fr" if lang == "fr" else "en"][k])


def esc(v) -> str:
    """Display escaping: HTML-escaped, with bidi/zero-width/soft-hyphen/BOM/tag/control characters made visible (textsafe.reveal)."""
    return html.escape(_reveal("" if v is None else str(v)), quote=True)


def esc_exact(v) -> str:
    """Escaping that keeps every character: form field values and textareas that are posted back (the stored text never changes)."""
    return html.escape("" if v is None else str(v), quote=True)


def L(x, lang, page=True):
    """page=False: the text goes into a file (workbook) and keeps the translation bytes of earlier builds (R03-43 xl)."""
    own_fr = False
    if isinstance(x, dict):
        own_fr = lang == "fr" and isinstance(x.get("fr"), str) and x.get("fr") != x.get("en")
        x = x.get(lang) if x.get(lang) is not None else x.get("en", "")     # a French field copied from English is still translated below
    if lang == "fr" and isinstance(x, str):                   # stored English-only text: French display where a translation exists
        from v9.delta.i18n_fr import fr as _fr, fr_page as _frp
        if own_fr and page:                                    # R03-51 xj (R0351-XJ-FRTYPO-STORED-01): a record's own French text is set in
            from v9.delta import frtypo as _ft                 # French typography on a page (’, U+00A0 before : ; ! ?); stored bytes and
            y = _frp(x)                                        # files (page=False) unchanged
            return _ft.fr(y) if y == x else y
        return (_frp if page else _fr)(x)
    return x


def num(v, lang, n=3):
    if v is None:
        return t("unavailable", lang)
    if isinstance(v, str) and w.is_rational_str(v):                          # R03-34: an exact fraction (scenario/2) is shown as such with a marked approximation
        fq = w.q(v)
        with localcontext() as c_:
            c_.prec = 10; c_.traps[Inexact] = False; c_.traps[Rounded] = False
            ap = D(fq.numerator) / D(fq.denominator)
        s_ = format(ap, ",f") if ap != 0 else "0"
        return f"{v} (≈ {fr_numbers(s_) if lang == 'fr' else s_})"
    try:
        d = D(str(v))
    except Exception:                                   # noqa: BLE001
        return str(v)
    if w.full_active() and d.is_finite() and not d.is_zero():                 # R03-38 W02: under the exact contract a value is never shown rounded:
        n = max(n, -d.normalize().as_tuple().exponent)                         # every stated decimal is displayed (at least n)
    if d.is_zero():
        d = d.copy_abs()                                  # a zero is never shown signed ("-0.000" reads as a deficit)
    with localcontext() as c_:                            # R03-33: a long exact value is displayed, never an InvalidOperation (same result below 28 digits)
        c_.prec = max(c_.prec, 200); c_.traps[Inexact] = False; c_.traps[Rounded] = False
        q = d.quantize(D(1).scaleb(-n))
        if q.is_zero() and not d.is_zero():               # R03-10: a non-zero value never displays as zero — a 0.0004 shortfall
            q6 = d.quantize(D(1).scaleb(-6)); q = (q6 if not q6.is_zero() else d).normalize()     # stays visible next to its pass/fail status
    s = format(q, ",f")
    return fr_numbers(s) if lang == "fr" else s


def pct(v, lang):
    if v is not None and w.is_rational_str(v):                                 # R03-34: an exact fraction ratio
        fq = w.q(v) * 100
        return num(w.xs(fq), lang) + " %"
    return t("unavailable", lang) if v is None else num(D(v) * 100, lang, 2) + " %"


def check_brief(b: dict) -> list[str]:
    """EN/FR parity and shape of a company brief; returns problems (empty = OK)."""
    p = []
    if b.get("schema") != COMPANY_BRIEF_SCHEMA:
        p.append("schema")
    def both(x, where):
        if isinstance(x, dict) and ("en" in x or "fr" in x):
            if not (str(x.get("en") or "").strip() and str(x.get("fr") or "").strip()):
                p.append(f"missing EN or FR at {where}")
        elif isinstance(x, dict):
            for k, v in x.items():
                both(v, f"{where}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                both(v, f"{where}[{i}]")
    for k in ("title", "status", "conclusion") + BRIEF_SECTIONS + ("questions", "sources", "limitations", "model_changes"):
        if k not in b:
            p.append(f"missing {k}")
        else:
            both(b[k], k)
    if len(b.get("questions", [])) > MAX_QUESTIONS:
        p.append("more than five questions")
    for s_ in b.get("sources", []):
        if not str(s_.get("url", "")).startswith("https://"):
            p.append(f"source without https URL: {L(s_.get('label'), 'en')}")
    return p


class Desk:
    def __init__(self, root):
        self.root = validate_root(pathlib.Path(root).resolve())
        self.meta = json.loads((self.root / "DESK.json").read_text())
        self.store = w.ScenarioStore(self.root / "scenarios")

    def company(self, tkr):
        if not tkr or not TICKER.match(tkr) or tkr not in self.meta["companies"]:
            raise DeltaRefusal("DESK", "unknown company")
        return self.meta["companies"][tkr]

    def _load(self, tkr, key):
        c = self.company(tkr); rel = c.get(key)
        if not rel:
            return None
        p = (self.root / rel).resolve()
        if self.root not in p.parents:
            raise DeltaRefusal("DESK", "path outside desk")
        return json.loads(p.read_text())

    def case(self, tkr):
        return self._load(tkr, "case")

    def unit_inventory(self) -> dict:
        """R03-38 W03: every saved scenario with what it needs before it can be recalculated (workspace.unit_inventory); read only."""
        cases = {}
        for tkr in sorted(self.meta["companies"]):
            try:
                c = self.case(tkr)
            except (DeltaRefusal, OSError, ValueError):
                c = None
            if isinstance(c, dict) and c.get("entity") and c["entity"] not in cases:
                cases[c["entity"]] = (tkr, c)
        return w.unit_inventory(self.store, cases)

    def brief(self, tkr):
        return self._load(tkr, "brief")

    def updates(self, tkr):
        return self._load(tkr, "updates")

    def file(self, tkr, name):
        """Whitelisted download: only names listed in the company's files manifest, from its own directory."""
        c = self.company(tkr); files = {f["name"]: f for f in c.get("files", [])}
        if name not in files or "/" in name or "\\" in name or name.startswith("."):
            raise DeltaRefusal("DESK", "not a listed file")
        d = (self.root / c["files_dir"]).resolve(); p = (d / name).resolve()
        if p.parent != d or self.root not in d.parents or not p.is_file():
            raise DeltaRefusal("DESK", "not a listed file")
        return p.read_bytes(), files[name]


# ---------------------------------------------------------------- query <-> assumptions

_CANON_NUM = re.compile(r"-?\d+(?:\.\d+)?|-?\d+/\d+")
_NUM_LABEL = {"oc_": "oc", "cx_": "capex", "el_": "elig", "rl_": "rel", "dr_": "dsrel", "put_": "put", "conv_": "conv", "settle_": "settle",
              "price": "price", "open": "opencash", "target": "target"}


class ScenarioNumberRefusal(DeltaRefusal):
    """R03-52 xj (R0352-XJ-SCNUM-01): a typed scenario amount that is not a number under the page language's rule. Carries the plain EN/FR
    sentence (field named by its label, the typed text quoted, nothing calculated or saved); the code stays as the reference at the end."""
    def __init__(self, field, label, raw, lang):
        super().__init__("SCENARIO_INPUT", f"{field}: {raw!r} is not a number under the {'French' if lang == 'fr' else 'English'} rule")
        self.plain = {"en": f"{label}: “{raw}” is not a number under the English rule (a point for decimals, commas only between groups of three: 1,234.5). "
                            "Nothing was calculated or saved from it. [SCENARIO_INPUT]",
                      "fr": f"{label}\u00a0: «\u00a0{raw}\u00a0» n’est pas un nombre selon la règle française (virgule décimale, espace entre les milliers\u00a0: "
                            "1\u00a0234,5). Rien n’a été calculé ni enregistré à partir de cette saisie. [SCENARIO_INPUT]"}


def _typed_amount(raw, key, lang):
    """R03-52 xj (R0352-XJ-SCNUM-01): a typed scenario amount read by the page language's rule (the funding editor's fplan.parse_amount), never
    by dropping commas ('1,5' was read as 15 and French '10,5' as 105). The canonical form the product writes into its own links and saved
    assumptions ('10.5', 'p/q') is kept as is in both languages; anything else that is not a number under the rule is refused by name."""
    if not raw or lang not in ("en", "fr") or _CANON_NUM.fullmatch(raw):
        return raw
    from v9.delta import fplan as _F
    try:
        return _F.parse_amount(raw, lang)
    except DeltaRefusal:
        pre = next((p for p in _NUM_LABEL if key.startswith(p)), key); rest = key[len(pre):] if pre.endswith("_") else ""
        raise ScenarioNumberRefusal(key, t(_NUM_LABEL.get(pre, pre), lang).split(" (")[0] + (f" {rest}" if pre in ("oc_", "cx_", "el_", "rl_", "dr_") else ""), raw, lang) from None


def assumptions_from_query(case, q, lang=None) -> dict:
    g0 = lambda k: (q.get(k, [""])[0] or "").strip()
    g = lambda k: _typed_amount(g0(k), k, lang) if k in ("price", "open", "target") or k.startswith(tuple(p for p in _NUM_LABEL if p.endswith("_"))) else g0(k)
    a: dict = {}
    if g("ws"):
        a["window_start"] = g("ws")
    if g("ic"):
        a["interest_case"] = g("ic")
    if g("sv"):
        a["schedule_variant"] = g("sv")
    years = [p["key"] for p in case["periods"]]
    for slot, pre in (("operating_cash", "oc_"), ("capex", "cx_")):
        m = {y: g(pre + y) for y in years if g(pre + y)}
        if m:
            a[slot] = m
    for o in case["obligations"]:
        if o["kind"] != "convertible":
            continue
        k = o["key"]; x = {f: g(f"{p}_{k}") for f, p in (("put_fraction", "put"), ("convert_fraction", "conv"), ("share_settled_fraction", "settle"), ("conversion_year", "cy")) if g(f"{p}_{k}")}
        if x:
            a.setdefault("issues", {})[k] = x
    for slot, pre in (("eligible_project_capex", "el_"), ("project_release", "rl_"), ("debt_service_release", "dr_")):
        m = {y: g(pre + y) for y in years if g(pre + y)}
        if m:
            a[slot] = m
    if g("opt") == "1":
        a["option_exercised"] = True
    for f, k in (("share_price", "price"), ("opening_usable_cash", "open"), ("target_per_share", "target")):
        if g(k):
            a[f] = g(k)
    if g("ax"):                                         # inputs the form has no control for (transfers, per-account releases, …): carried, validated by the engine
        try:
            ax = json.loads(g("ax")[:6000])
        except ValueError:
            raise DeltaRefusal("SCENARIO_INPUT", "carried inputs are not valid JSON")
        if not isinstance(ax, dict) or set(ax) - set(CARRIED):
            raise DeltaRefusal("SCENARIO_INPUT", "carried inputs contain an unknown key")
        for k, v in ax.items():
            if k in ("eligible_project_capex", "project_release", "debt_service_release") and isinstance(v, dict):
                a[k] = dict(a.get(k) or {}, **v)
            else:
                a[k] = v
    return a


CARRIED = ("transfers", "opening_reserved", "interest_override", "additional_principal", "share_issuance", "min_liquidity", "eligible_project_capex", "project_release", "debt_service_release")


def query_from_assumptions(case, a) -> dict:
    q = {}
    if a.get("window_start"):
        q["ws"] = a["window_start"]
    if a.get("interest_case"):
        q["ic"] = a["interest_case"]
    if a.get("schedule_variant"):
        q["sv"] = a["schedule_variant"]
    ax = {}
    for slot, pre in (("operating_cash", "oc_"), ("capex", "cx_"), ("eligible_project_capex", "el_"), ("project_release", "rl_"), ("debt_service_release", "dr_")):
        for y, v in (a.get(slot) or {}).items():
            if isinstance(v, dict):                     # per-account {account: {period: v}}: no form control -> carried
                ax.setdefault(slot, {})[y] = v
            else:
                q[pre + y] = str(v)
    for k in ("transfers", "opening_reserved", "interest_override", "additional_principal", "share_issuance", "min_liquidity"):
        if a.get(k) not in (None, "", [], {}):
            ax[k] = a[k]
    if ax:
        q["ax"] = json.dumps(ax, sort_keys=True, separators=(",", ":"))
    for k, x in (a.get("issues") or {}).items():
        for f, p in (("put_fraction", "put"), ("convert_fraction", "conv"), ("share_settled_fraction", "settle"), ("conversion_year", "cy")):
            if x.get(f) not in (None, ""):
                q[f"{p}_{k}"] = str(x[f])
    if a.get("option_exercised"):
        q["opt"] = "1"
    for f, k in (("share_price", "price"), ("opening_usable_cash", "open"), ("target_per_share", "target")):
        if a.get(f) not in (None, ""):
            q[k] = str(a[f])
    return q


STATE_KEYS = ("plan", "plans", "fpm", "fpt", "ck", "cc", "ccrev", "fact", "company", "t", "t1", "t2", "t3", "tid", "wb", "f", "thr", "thru", "top", "sid", "v", "compare", "cv", "ws", "ic", "sv", "ax", "opt", "price", "open", "target", "sx", "sy", "sxv", "syv", "so", "gx", "gy", "gc", "gs", "nb", "f1", "w1", "f2", "w2", "f3", "w3", "total", "cut", "qq", "ql", "card", "matter", "sel", "id", "rev", "a", "b", "sa", "sb", "url", "q", "fixture", "sha", "occ", "fid", "av", "qh", "qn", "ret", "pid", "prev", "rec", "act", "op", "to_scale", "oid", "quote", "quote_sha", "kind", "field", "document", "explanation", "pv", "sc", "fr", "item", "fld", "vals", "opv", "cap", "item2", "fld2", "vals2", "mr", "wf", "names", "ck", "ckr", "qs", "k", "fmt", "name", "cutoff", "question", "rd", "tid", "trace", "text", "alt", "alts", "cmp", "mode", "wt", "cb", "etf", "pay", "tgt", "opts", "tbl", "trw", "tcl", "spk", "gate", "conds", "feats", "mu", "su", "label", "base", "fmt")


# R03-26 W04 (R0326-LANG-01): page-scoped state that a language switch must keep. The global STATE_KEYS stay unchanged; these keys are
# kept only on the page that owns them (LANG_PATH.cur is that page's path while it renders). /project/cite: the chosen cell (r, c) and
# the typed statement of the check (cite_view.REQ_KEYS) plus 'go' (the read-only preview is recomputed on the current bytes; nothing is
# saved by a switch). /project/doc: the highlighted cell.
PAGE_STATE_KEYS = {"/project/risks": ("pid", "sev"), "/project/content": ("pid", "item", "src"), "/question/inverse": ("tid", "v", "p", "lo", "hi", "inc", "cap", "go"),
                   "/project/cite": ("r", "c", "go", "en_name", "en_scope", "cur", "meas", "ptype", "pstart", "pend", "bucket", "use_map"),
                   "/review/proposal": ("sha", "label", "ccy"),                                                                    # R03-30 W04
                   "/project/doc": ("r", "c"),
                   "/project/calendar": ("label", "currency", "unit", "opening"),                              # R03-45 zg (ZG-D10): a refused new-calendar form
                   # R03-28 (R0328-LANG-02): the inverse request (range or listed domain) and the question editor's fields, including the dated receipts
                   "/project/funding/inverse": ("rcpt", "fpt", "lo", "hi", "go", "dv"),
                   # R03-48 wf: the read-only debt-terms, search and undated-bound pages keep what was typed across a language switch
                   "/project/funding/debt": ("plan", "go", "basis", "ref", "xd", "cd", "win") + tuple(f"inst_{i}{s_}" for i in (1, 2, 3) for s_ in ("", "_obs")) + tuple(f"tr_{j}_{k}" for j in (1, 2, 3) for k in ("ins", "kind", "ob", "date", "state", "amt", "grace", "acc", "cure")),
                   "/project/funding/search": ("plan", "go") + tuple(f"sv_{i}_{k}" for i in (1, 2, 3) for k in ("name", "where", "id", "field", "vals", "where2", "id2", "field2", "vals2")),
                   "/question": ("cutoff", "case", "base", "tpl", "obl", "from", "through", "back", "rc_on") + tuple(f"rc_{i}_{k}" for i in range(1, 5) for k in ("label", "amount", "when", "date", "occ", "origin", "ref", "note"))
                                + ("sd_order", "sd_basis", "sd_ref", "sd_note") + tuple(f"ed_{i}_{k}" for i in range(1, 4) for k in ("later", "earlier", "basis", "ref", "note")),   # R03-29 W01
                   "/project/etf": ("go", "fund", "cond", "csha", "cq", "cdate", "ov", "ova", "ovb"),
                   "/project/holdings": ("go", "sha", "mode", "fund", "mic", "cls", "ccy", "asof", "asofq", "basis", "basisq", "cov", "map", "lines"),
                   "/project/events": ("go", "id", "rid", "kind", "subject", "title") + tuple(f"{k}_{i}" for i in range(1, 13) for k in ("role", "value", "doc", "date", "quote", "rep")),                # R03-37 W04
                   "/project/etfcmp": ("go", "id", "sa", "ca", "sb", "cb", "fund_a", "fund_b", "mic_a", "mic_b", "cls_a", "cls_b", "ccy_a", "ccy_b", "end_a", "end_b", "endq_a", "endq_b",
                                       "meas_a", "meas_b", "measq_a", "measq_b", "pn_a", "pn_b", "pnq_a", "pnq_b", "ri_a", "ri_b", "riq_a", "riq_b", "ft_a", "ft_b", "ftq_a", "ftq_b",
                                       "fee_a", "fee_b", "feeq_a", "feeq_b", "feep_a", "feep_b", "sp_a", "sp_b", "spq_a", "spq_b", "fx")}
# R03-49 wd: the saved-terms fields of the debt page (/2) and the dilution page (fterms_view.DEBT2_KEYS / DIL_KEYS; kept in step by a test)
PAGE_STATE_KEYS["/project/funding/debt"] = PAGE_STATE_KEYS["/project/funding/debt"] + (("pfx",) + tuple(f"inst_{i}_{k}" for i in (1, 2, 3) for k in ("src", "dc", "rates", "from", "to", "pay", "run", "rnd", "rule", "fee", "fdc", "legal", "lb", "lr"))
                                                                                       + tuple(f"tr_{j}_cdays" for j in (1, 2, 3)) + tuple(f"av_{k}_{f}" for k in (1, 2) for f in ("act", "cond", "state")) + ("unsup", "conc"))
PAGE_STATE_KEYS["/project/funding/dilution"] = ("plan", "go", "basis", "ref", "shares", "cashb", "prices") + tuple(f"d_{i}_{k}" for i in (1, 2, 3) for k in ("kind", "id", "w", "k", "x", "exp", "on", "meth", "frule", "fprice", "lim", "red", "redp", "prin", "disc", "flo", "cap"))
PAGE_STATE_KEYS["/project/funding/stress"] = ("plan", "go", "k", "max") + tuple(f"sh_{i}_{s}" for i in (1, 2, 3, 4) for s in ("kind", "item", "vals", "shares"))   # R03-49 wd


def keep(q) -> dict:
    """Every query value worth preserving across language switches and section links."""
    out = {}; page = PAGE_STATE_KEYS.get(getattr(LANG_PATH, "cur", None) or "", ())
    req = getattr(LANG_PATH, "req", None)
    kept_form = bool(req and isinstance(req[1], dict) and req[1].get("fs"))   # R03-52 xj (XJ-PRG-01): a page answering a kept form (?fs=): its
    if kept_form:                                                               # links keep ids and selections only, never what was typed
        page = ()                                                               # (typed fields, page-scoped or value keys stay in the server)
    for k, v in q.items():                              # parsed query (lists) or a state dict (strings)
        if kept_form and (value_key(k) or k not in STATE_KEYS):
            continue
        val = v[0] if isinstance(v, list) and v else v
        if isinstance(val, int) and not isinstance(val, bool):          # R03-48 wj (R0348-WJ-NAVV-01): a version passed as a number (rec["version"]) was
            val = str(val)                                               # dropped, so the section links of a pinned page opened the LATEST version
        if k != "lang" and isinstance(val, str) and val != "" and (k in STATE_KEYS or k in page or re.match(r"^(oc|cx|el|rl|dr|put|conv|settle|cy|t|o|r|ch|as|rq|fp)_[\w+]+$", k)):
            out[k] = val
    return out


def href(path, lang, params) -> str:
    return path + "?" + urllib.parse.urlencode(dict(params, lang=lang))


# ---------------------------------------------------------------- page shell

CSS = ('select,input,textarea{max-width:100%}.grid input{width:100%;box-sizing:border-box}'
       '.grid input[type=checkbox],.grid input[type=radio]{width:auto;margin-right:6px;vertical-align:middle}textarea{box-sizing:border-box}'   # R03-44 yj (YJ-375-01): a checkbox in a form grid was stretched to the full width, away from its label; a textarea passed its column by its padding
       'fieldset{min-width:0;max-width:100%}select{width:100%;box-sizing:border-box}'
       ':root{--bg:#fff;--fg:#1a1a1a;--mut:#555;--line:#d6d6d6;--acc:#0b5cad;--warn:#8a4b00;--bad:#a1121a;--soft:#f4f6f8}'
       '@media (prefers-color-scheme:dark){:root{--bg:#141414;--fg:#ececec;--mut:#aaa;--line:#3a3a3a;--acc:#8ab8ff;--warn:#f0b35a;--bad:#ff8a8a;--soft:#1e2226}}'
       'body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0 auto;max-width:1120px;padding:0 16px 48px}'
       'a{color:var(--acc)}a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid var(--acc);outline-offset:2px}'
       '.skip{position:absolute;left:-9999px}.skip:focus{left:16px;top:8px;background:var(--bg);padding:6px;z-index:2}'
       'nav{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0;border-bottom:1px solid var(--line);padding-bottom:8px}nav a{text-decoration:none;padding:6px 10px;border-radius:6px}nav a[aria-current]{background:var(--acc);color:var(--bg)}'
       '.tw{overflow-x:auto;margin:8px 0}p,li,dd,dt,summary,h1,h2,h3,h4,label,blockquote,figcaption,caption,td a,th a{overflow-wrap:anywhere}table{border-collapse:collapse;min-width:100%}caption{text-align:left;font-weight:600;padding:4px 0}'
       'td,th{border-bottom:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}th{white-space:nowrap}.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}'
       '.banner{border-left:4px solid var(--warn);padding:6px 10px;background:var(--soft)}.mut{color:var(--mut)}.flash{border-left:4px solid var(--bad);padding:6px 10px}'
       '.una{color:var(--warn);font-weight:600}.chg{font-weight:700}.tag{font-size:12px;border:1px solid var(--line);border-radius:4px;padding:0 5px;white-space:nowrap}.tag.long{white-space:normal;overflow-wrap:anywhere}'
       'fieldset{border:1px solid var(--line);border-radius:6px;margin:10px 0;padding:8px 12px}legend{font-weight:600}'
       '.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px 16px}label{display:block}'
       'input,select{font:inherit;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:4px;padding:6px;max-width:100%;box-sizing:border-box;min-height:36px}'
       'button{font:inherit;padding:8px 14px;border-radius:6px;border:1px solid var(--acc);background:var(--acc);color:var(--bg);min-height:40px;cursor:pointer}'
       'button.sec{background:transparent;color:var(--acc)}ul.c li{margin:6px 0}section{margin:18px 0}h2{margin-top:28px}'
       '@media (max-width:640px){tbody th{white-space:normal;min-width:8em}body{font-size:14px;padding:0 12px 40px}td,th{padding:4px 5px}h1{font-size:22px}nav a{padding:8px}}'
       '@media print{nav,.noprint,form,.skip{display:none!important}body{max-width:none;color:#000;background:#fff}a{color:#000}.tw{overflow:visible}}')


PATHS = {"desk": "/desk", "canada": "/canada", "projects": "/projects", "thesis": "/thesis", "brief": "/company", "workspace": "/workspace", "changes": "/changes", "exports": "/exports", "updates": "/updates", "protection": "/protection"}


def q_desk(q) -> dict:
    """Desk filters survive a language switch too."""
    return {k: (v[0] if isinstance(v, list) else v) for k, v in (q or {}).items() if k in ("q", "pool", "state") and v and (v[0] if isinstance(v, list) else v)}


import threading
LANG_PATH = threading.local()                           # per-request sub-page path (e.g. /canada/etf) so the language switch stays on the page


SWITCH_DROP = ("lang", "csrf", "token", "download")


def switch_href(path, lang, params) -> str:
    """R03-42 wj (R0342-WJ-LANG-01): the language switch reopens the SAME request in the other language. The kept state (keep()) is
    extended with every other non-empty value of the GET request being answered (LANG_PATH.req, set by the server around desk pages) when
    the switch link points at that request's own path, so an unsaved edit (/thesis thr), a chosen comparison (/review/board c1..c4), a
    read-only preview (go=1) or a chosen example survives the switch. Nothing is saved by a switch: GET pages only read. Section links
    keep using keep() unchanged; a link to another path never receives these values."""
    return path + "?" + urllib.parse.urlencode(switch_pairs(path, params) + [("lang", lang)])


# R03-43 xn (R0343-XN-PRIV-01): a page that answers a POST (a refused or re-shown form) never turns what the user typed into a link
# address. Free-text fields (names, questions, notes, labels, quotes, statements) are kept out of every URL on such a page: the section
# links carry the selection only, and the language switch becomes a small POST form to /lang/switch that re-opens the same GET page in
# the other language with the same values (unsaved work kept, nothing saved: GET pages only read). GET pages are unchanged.
FREE_TEXT_KEYS = frozenset(("name", "question", "text", "label", "quote", "explanation", "names", "note", "title", "subject", "bname", "en_name", "en_scope", "en", "fr", "memo", "reason", "comment", "template_json"))
_FREE_TEXT_RE = re.compile(r"^(?:.+_)?(note|label|title|quote|name|ref|basis|text|scope|subject|explanation)(?:_[a-z0-9]+)?$")


def free_text_key(k: str) -> bool:
    return k in FREE_TEXT_KEYS or bool(_FREE_TEXT_RE.match(k))


# R03-51 xp (XP-QBUILD-POST-01): on a page answered to a POST, typed AMOUNTS, thresholds and dates are kept out of the section links as
# well (they stay in the POST language-switch form). Ids and selectors (company, question/version, project, plan, case) still travel.
VALUE_KEYS = frozenset(("thr", "amount", "amt", "value", "open", "price", "target", "lo", "hi", "opening"))
_VALUE_RE = re.compile(r"^(?:.+_)?(amount|amt|value|vals?\d*|date|cdate)(?:_[a-z0-9]+)?$")


def value_key(k: str) -> bool:
    return k in VALUE_KEYS or bool(_VALUE_RE.match(k))


def switch_pairs(path, params) -> list:
    """The (key, value) pairs the language switch carries: switch_href's set, before it is encoded."""
    req = getattr(LANG_PATH, "req", None)
    if req and req[0] == path and isinstance(req[1], dict) and req[1].get("fs"):    # R03-52 xp (XP-GETFORM-PRG-01): a kept form's answer is
        return [("fs", x) for x in req[1]["fs"][:1]]                                 # reopened by its id alone; no typed value in the link
    pairs = list(params.items())
    if req and req[0] == path:
        have = set(params) | set(SWITCH_DROP)
        pairs += [(k, x) for k, vs in req[1].items() if k not in have for x in (vs if isinstance(vs, list) else [vs]) if isinstance(x, str) and x != "" and len(x) <= 4000]
    return pairs


def prg_open(action, lang, csrf=None, cls=None, role=None, data=None) -> str:
    """R03-52 xp (XP-GETFORM-PRG-01): the opening tag of a read-only form whose fields carry typed values: it posts to /form/view, which
    keeps the fields server-side and redirects to `action` with an opaque id (formstate.py). Close it with </form>."""
    tok = csrf or getattr(LANG_PATH, "form_csrf", "") or ""
    attrs = (f' class="{esc(cls)}"' if cls else "") + (f' role="{esc(role)}"' if role else "") + (f' {data}="1"' if data and re.fullmatch(r"data-[a-z-]+", data) else "")
    return (f'<form method="post" action="{esc(href("/form/view", lang, {}))}"{attrs}><input type="hidden" name="csrf" value="{esc(tok)}">'
            f'<input type="hidden" name="to" value="{esc(action)}">')


def _post_switch(path, lang, other, params) -> str:
    hid = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc_exact(v)}">' for k, v in switch_pairs(path, params) if k not in SWITCH_DROP)
    return (f'<form method="post" action="{esc(href("/lang/switch", other, {}))}" class="noprint" style="display:inline;margin:0" data-lang-switch="POST">'
            f'<input type="hidden" name="csrf" value="{esc(getattr(LANG_PATH, "csrf", ""))}"><input type="hidden" name="to" value="{esc(path)}">{hid}'
            f'<button type="submit" lang="{other}" class="sec" style="min-height:0;padding:6px 10px;border:0">{esc(t("lang", lang))}</button></form>')


def one_h1(title, body: str) -> str:
    """R03-45 zg (ZG-D09): one top-level heading per page (the header's). A body heading identical to the title is dropped; any other
    body h1 becomes h2 with the same text. Applied by shell() to every page it serves."""
    if "<h1" not in body:
        return body
    body = body.replace(f"<h1>{esc(title)}</h1>", "", 1)
    return re.sub(r"<h1(?=[\s>])", "<h2", body).replace("</h1>", "</h2>")


REFUSED_TITLE = {"en": "This page cannot be shown", "fr": "Cette page ne peut pas être affichée"}


def shell(lang, title, active, body, q=None, tkr=None, flash=None, printable=False) -> bytes:
    if title == "YUCLAW" and 'role="alert"' in body:                    # R03-48 wj (R0348-WJ-TITLE-01): a refusal page was titled "YUCLAW — YUCLAW"
        title = REFUSED_TITLE["fr" if lang == "fr" else "en"]            # (tab, history and screen-reader title said nothing); the alert keeps its code
    params = keep(q or {})
    if tkr:
        params["company"] = tkr
    other = "fr" if lang == "en" else "en"
    nav = ""
    if not printable:
        posted = bool(getattr(LANG_PATH, "post", False)) and bool(getattr(LANG_PATH, "csrf", ""))
        link_params = {k: v for k, v in params.items() if not free_text_key(k) and not value_key(k)} if posted else params
        items = [("desk", "/desk"), ("canada", "/canada"), ("projects", "/projects")] + ([("thesis", "/thesis"), ("brief", "/company"), ("workspace", "/workspace"), ("changes", "/changes"), ("exports", "/exports"), ("updates", "/updates")] if tkr else []) \
            + [("protection", "/protection")]                                   # R03-44 ya: AI Protection / Protection IA in the customer navigation (order §04)
        sw_path = getattr(LANG_PATH, "cur", None) or PATHS[active]; sw_params = params if (active != "desk" or getattr(LANG_PATH, "cur", None)) else dict(q_desk(q))
        nav = "<nav aria-label='sections'>" + "".join(
            f'<a href="{esc(href(p, lang, link_params if k not in ("desk", "canada", "projects", "protection") else {}))}"{" aria-current=page" if k == active else ""}>{esc(t(k, lang))}</a>' for k, p in items) + \
            (_post_switch(sw_path, lang, other, sw_params) if posted else
             f'<a href="{esc(switch_href(sw_path, other, sw_params))}" lang="{other}" class="noprint">{esc(t("lang", lang))}</a>') + '</nav>'
    fl = f'<p class="flash" role="alert">{esc(flash)}</p>' if flash else ""
    body = one_h1(title, body)
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{esc(title)} — YUCLAW</title><style>{CSS}</style></head><body><a class="skip" href="#main">{esc(t("skip", lang))}</a>'
            f'<header><p class="mut">YUCLAW · {esc(t("local", lang))}</p><h1>{esc(title)}</h1></header>{nav}{fl}<main id="main" tabindex="-1">{body}</main></body></html>').encode("utf-8")


def table(caption, head, rows, numeric_from=1, raw_headers=False) -> str:
    """raw_headers (R03-52 xk): the column headers are already-escaped HTML (for example a link), like the cells; default unchanged."""
    th = "".join(f'<th scope="col"{" class=num" if i >= numeric_from else ""}>{h if raw_headers else esc(h)}</th>' for i, h in enumerate(head))
    body = "".join("<tr>" + "".join((f'<th scope="row">{c}</th>' if j == 0 else f'<td{" class=num" if j >= numeric_from else ""}>{c}</td>') for j, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw" role="region" aria-label="{esc(caption)}" tabindex="0"><table><caption>{esc(caption)}</caption><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


GROUPS = {"waterfall": ("Cash waterfall", "Cascade de trésorerie"), "principal by period": ("Principal by period", "Principal par période"), "shares": ("Shares", "Actions")}


def grp(g, lang):
    """Localized comparison group: 'waterfall 2029' -> 'Cash waterfall 2029' / 'Cascade de trésorerie 2029'."""
    for k, (e, f) in GROUPS.items():
        if g == k or g.startswith(k + " "):
            return (e if lang == "en" else f) + g[len(k):]
    return g


def cell(v, lang, n=3, missing=None):
    if v is None:
        m = ", ".join(MISSING_FR.get(x, x) if lang == "fr" else x for x in (missing or []))
        return f'<span class="una">{esc(t("unavailable", lang))}</span>' + (f'<br><span class="mut">{esc(t("needs", lang))}{_frtypo.colon(lang)} {esc(m)}</span>' if m else "")
    return esc(num(v, lang, n))


# ---------------------------------------------------------------- views

def v_desk(desk: Desk, lang, q) -> bytes:
    g = lambda k: (q.get(k, [""])[0] or "").strip()
    term, pool, state = g("q")[:40], g("pool"), g("state")
    pools = desk.meta["pools"]
    form = (f'{prg_open("/desk", lang, cls="noprint", role="search")}<input type="hidden" name="lang" value="{lang}"><div class="grid">'
            f'<label>{esc(t("search", lang))}<input name="q" value="{esc_exact(term)}" maxlength="40" autocomplete="off"></label>'
            f'<label>{esc(t("pool", lang))}<select name="pool"><option value="">{esc(t("all", lang))}</option>' +
            "".join(f'<option value="{k}"{" selected" if pool == k else ""}>{esc(t(k, lang))}</option>' for k in pools) + '</select></label>'
            f'<label>{esc(t("state", lang))}<select name="state"><option value="">{esc(t("all", lang))}</option>' +
            "".join(f'<option value="{k}"{" selected" if state == k else ""}>{esc(t(k, lang))}</option>' for k in STATES) + f'</select></label></div><button>{esc(t("filter", lang))}</button></form>')
    out = [form, f'<p><a href="{esc(href("/packet", lang, {}))}">{esc(t("packet", lang))} →</a></p>' if desk.meta.get("packet") else "", f'<p class="mut">{esc(t("no_rank", lang))}</p>', f'<p class="mut">{esc(L(desk.meta["freshness_note"], lang))}</p>']
    for pk, members in pools.items():
        if pool and pool != pk:
            continue
        rows = []
        for tk in sorted(members):
            c = desk.meta["companies"][tk]
            if state and c["coverage"]["state"] != state:
                continue
            if term and term.lower() not in (tk + " " + c["name"]).lower():
                continue
            lf = c.get("latest_filing") or {}
            fresh = L(c["freshness"]["label"], lang)
            link = f'<a href="{esc(href("/company", lang, {"company": tk}))}">{esc(tk)}</a>'
            extra = f' · <a href="{esc(href("/workspace", lang, {"company": tk}))}">{esc(t("workspace", lang))}</a>' if c.get("case") else ""
            rows.append([link, esc(c["name"]), f'<span class="tag">{esc(t(c["coverage"]["state"], lang))}</span><br><span class="mut">{esc(L(c["coverage"]["detail"], lang))}</span>',
                         esc(f'{lf.get("form", "")} {lf.get("filing_date", "")}'), esc(fresh) + extra])
        if rows:
            out.append(table(t(pk, lang), [t("ticker", lang), t("name", lang), t("state", lang), t("latest", lang), t("fresh", lang)], rows, numeric_from=9))
    if len(out) == 4:
        out.append(f"<p>{esc(t('nothing', lang))}</p>")
    return shell(lang, t("desk", lang), "desk", "".join(out), q)


SAVED_Q = {"en": ("Saved questions for this company", "Ask a funding question →"), "fr": ("Questions enregistrées pour cette société", "Poser une question de financement →")}


def saved_questions_html(desk, lang, tkr) -> str:
    """R03-45 zg (ZG-D07): links to this company's saved questions (latest version each) and to asking a new one. Reads only."""
    from v9.delta import thesis_view as TV
    try:
        st = TV.store_for(desk); ids = TV.theses_for(desk, tkr)
        items = [(i, st.get(i)["version"]) for i in ids]
    except (DeltaRefusal, KeyError, ValueError, OSError):                        # a question that cannot be read is opened (and explained) from its own page
        items = []
    h, ask = SAVED_Q["fr" if lang == "fr" else "en"]
    ask_a = f'<p class="noprint"><a href="{esc(href("/question", lang, {"company": tkr, "back": f"/company?company={tkr}&lang={lang}"}))}">{esc(ask)}</a></p>'
    if not items:
        return ask_a
    return (f'<section data-saved-questions="{len(items)}"><h2>{esc(h)}</h2><ul class="c">' + "".join(f'<li><a href="{esc(href("/thesis", lang, {"company": tkr, "tid": i, "v": v}))}">{esc(i)} v{v}</a></li>' for i, v in items)
            + "</ul>" + ask_a + "</section>")


def v_company(desk: Desk, lang, tkr, q) -> bytes:
    c = desk.company(tkr); b = desk.brief(tkr)
    if b is None:
        cov = c["coverage"]
        body = f'<p class="banner">{esc(t("nobrief", lang))} {esc(L(cov["detail"], lang))}</p>' + "".join(f"<p>{esc(L(x, lang))}</p>" for x in c.get("notes", []))
        body += saved_questions_html(desk, lang, tkr)                  # R03-45 zg (ZG-D07): the first-use path company -> its question
        from v9.delta import riskscan_view as _RSV                     # R03-43 xr
        body += _RSV.company_panel(desk, lang, tkr)
        return shell(lang, f'{tkr} — {c["name"]}', "brief", body, q, tkr)
    out = [decision_html(b, lang), f'<p class="banner"><b>{esc(t("status", lang))}{_frtypo.colon(lang)}</b> {esc(L(b["status"], lang))}</p>']
    from v9.delta import riskscan_view as _RSV                         # R03-43 xr: risks computed from this company's saved questions and projects (reads only)
    out.append(_RSV.company_panel(desk, lang, tkr))
    try:                                                     # a later ingested filing never rewrites a brief; it is flagged above it
        from v9.delta import changes as _C
        newer = [r for r in _C.ChangeStore(desk.root / "changes").records() if r["card"]["entity"] == tkr and str(r["card"]["times"]["new"].get("information_cutoff") or "")[:10] > str(b.get("as_of") or "")]
    except Exception:                                        # noqa: BLE001 — a missing inbox never blocks the brief
        newer = []
    if newer:
        r = newer[-1]; cut = r["card"]["times"]["new"]["information_cutoff"]
        msg = (f"Une publication plus récente a été intégrée après cette note (date limite {cut})\u00a0: la note reste telle qu’écrite au {b.get('as_of')} ; voir la fiche {r['card_id']}."
               if lang == "fr" else f"A newer filing was ingested after this brief (information cutoff {cut}): the brief is kept as written at {b.get('as_of')}; see change card {r['card_id']}.")
        out.insert(0, f'<p class="flash" role="status">{esc(msg)} <a href="{esc(href("/inbox", lang, {"card": r["card_id"]}))}">{esc("ouvrir" if lang == "fr" else "open")}</a></p>')
    if b.get("question") and not b.get("decision_summary"):
        out.append(f'<p><b>{esc(t("question", lang))}{_frtypo.colon(lang)}</b> {esc(L(b["question"], lang))}</p>')
    if b.get("evidence_summary"):
        out.append(f'<details open><summary>{esc(t("evidence", lang))}</summary><ul>' + "".join(f'<li>{esc(x["date"])} — {esc(L(x["what"], lang))}' + (f' · <a href="{esc(safe_href(x["url"]))}" rel="noreferrer">source</a>' if x.get("url") else "") + "</li>" for x in b["evidence_summary"]) + "</ul></details>")
    out += [f'<section aria-labelledby="h-c"><h2 id="h-c">{esc(t("conclusion", lang))}</h2><ul class="c">' + "".join(f"<li>{esc(L(x, lang))}</li>" for x in b["conclusion"]) + "</ul></section>"]
    for sec in BRIEF_SECTIONS:
        out.append(f'<section aria-labelledby="h-{sec}"><h2 id="h-{sec}">{esc(t(sec, lang))}</h2><ul class="c">' +
                   "".join(f'<li>{esc(L(x["text"], lang))}</li>' for x in b[sec]) + "</ul></section>")       # fact ids live in the evidence trail below
    if b.get("comparison"):
        cmp_ = b["comparison"]
        out.append(f'<section><h2>{esc(L(cmp_["title"], lang))}</h2><p class="mut">{esc(L(cmp_["note"], lang))}</p>' +
                   table(L(cmp_["title"], lang), [L(h, lang) for h in cmp_["head"]], [[esc(L(x, lang)) for x in r] for r in cmp_["rows"]], numeric_from=1) + "</section>")
    if b.get("questions"):
        out.append(f'<section><h2>{esc(t("questions", lang))}</h2><ol>' + "".join(f'<li>{esc(L(x["q"], lang))}' + (f'<br><span class="mut">{esc(L(x.get("why"), lang))}</span>' if x.get("why") else "") + "</li>" for x in b["questions"][:MAX_QUESTIONS]) + "</ol></section>")
    links = [("workspace", "/workspace"), ("changes", "/changes"), ("exports", "/exports"), ("updates", "/updates")] if c.get("case") else [("exports", "/exports")]
    links_q = '<a href="' + esc(href("/question", lang, {"company": tkr, "back": f"/company?company={tkr}&lang={lang}"})) + '">' + esc("Poser une question de financement →" if lang == "fr" else "Ask a funding question →") + "</a> · "
    out.append('<p class="noprint">' + links_q + " · ".join(f'<a href="{esc(href(p, lang, dict(keep(q), company=tkr)))}">{esc(t(k, lang))} →</a>' for k, p in links) +
               f' · <a href="{esc(href("/print", lang, {"company": tkr}))}">{esc(t("print", lang))}</a></p>')
    out.append(f'<section><h2>{esc(t("sources", lang))}</h2><ul>' + "".join(f'<li><a href="{esc(safe_href(s_["url"]))}" rel="noreferrer">{esc(L(s_["label"], lang))}</a> <span class="mut">{esc(s_.get("date", ""))}</span></li>' for s_ in b["sources"]) + "</ul></section>")
    out.append(f'<section><h2>{esc(t("limits", lang))}</h2><ul>' + "".join(f"<li>{esc(L(x, lang))}</li>" for x in b["limitations"]) + "</ul></section>")
    trail = [(L(x["text"], lang), x["refs"]) for sec in BRIEF_SECTIONS for x in b[sec] if x.get("refs")]
    if trail:
        out.append(f'<details><summary>{esc(t("trail", lang))}</summary><ul class="mut">' + "".join(f'<li>{esc(txt[:90])}… — <code>{esc(", ".join(refs))}</code></li>' for txt, refs in trail) + "</ul></details>")
    return shell(lang, L(b["title"], lang), "brief", "".join(out), q, tkr)


def v_print(desk: Desk, lang, tkr, q=None) -> bytes:
    tok = _CASE_UNIT.set(case_unit_words(desk.case(tkr)))
    try:
        return _v_print(desk, lang, tkr, q)
    finally:
        _CASE_UNIT.reset(tok)


def _v_print(desk: Desk, lang, tkr, q=None) -> bytes:
    b = desk.brief(tkr)
    if b is None:
        raise DeltaRefusal("DESK", "no brief")
    out = [f'<p><b>{esc(t("status", lang))}{_frtypo.colon(lang)}</b> {esc(L(b["status"], lang))} · {esc(b.get("as_of", ""))}</p>']
    case = desk.case(tkr); q = q or {}; g = lambda k: (q.get(k, [""])[0] or "").strip()
    if case is not None and (g("sid") or assumptions_from_query(case, q, lang)):          # the printed brief carries the SELECTED scenario
        explicit = assumptions_from_query(case, q, lang); rec = desk.store.get(g("sid"), int(g("v")) if g("v").isdecimal() else None) if g("sid") else None     # R03-38 W03: the version asked for
        why = w.record_limit(case, rec) if rec and not explicit else w.scale_problem(case, typed=True)
    else:
        why = None; rec = explicit = None
    if why:                                                                         # R03-36: the brief prints; no current scenario figure does
        out.append(f'<section role="alert" data-refusal="SCENARIO_UNITS"><h2>{esc(t("sel_scn", lang))}</h2><p class="flash">{esc(units_text(DeltaRefusal("SCENARIO_UNITS", why), lang))}</p></section>')
        if rec and not explicit:
            out.append(recorded_limited_html(case, desk.store.reopen(case, g("sid"), rec["version"]), lang))
    elif rec or explicit:
        a = explicit if (explicit or not rec) else rec["assumptions"]; name = rec["name"] if (rec and not explicit) else t("ds_unsaved", lang)
        ex_ = w.scenario_exact(rec) if (rec and not explicit) else True
        res = w.contract_run(case, a, ex_)       # R03-34 W01: the printed scenario under its own contract
        import contextlib as _cl
        with (w.exact_full() if ex_ else _cl.nullcontext()):                    # R03-38 W02: displayed under the same contract (no rounded exact value)
            out.append(f'<h2>{esc(t("sel_scn", lang))}</h2>' + provenance_line(case, res, rec if not explicit else None, lang) + f'<p data-live="1">{esc(live_consequence(res, name, lang))}</p>' + _waterfall(res, lang, case))
    out.append(f'<h2>{esc(t("conclusion", lang))}</h2><ul>' + "".join(f"<li>{esc(L(x, lang))}</li>" for x in b["conclusion"]) + "</ul>")
    for sec in BRIEF_SECTIONS:
        out.append(f'<h2>{esc(t(sec, lang))}</h2><ul>' + "".join(f'<li>{esc(L(x["text"], lang))}</li>' for x in b[sec]) + "</ul>")
    if b.get("comparison"):
        cmp_ = b["comparison"]
        out.append(f'<h2>{esc(L(cmp_["title"], lang))}</h2><p>{esc(L(cmp_["note"], lang))}</p>' + table(L(cmp_["title"], lang), [L(h, lang) for h in cmp_["head"]], [[esc(L(x, lang)) for x in r] for r in cmp_["rows"]]))
    if b.get("questions"):
        out.append(f'<h2>{esc(t("questions", lang))}</h2><ol>' + "".join(f'<li>{esc(L(x["q"], lang))}</li>' for x in b["questions"][:MAX_QUESTIONS]) + "</ol>")
    out.append(f'<h2>{esc(t("sources", lang))}</h2><ul>' + "".join(f'<li>{esc(L(s_["label"], lang))} — {esc(s_["url"])} ({esc(s_.get("date", ""))})</li>' for s_ in b["sources"]) + "</ul>")
    out.append(f'<h2>{esc(t("limits", lang))}</h2><ul>' + "".join(f"<li>{esc(L(x, lang))}</li>" for x in b["limitations"]) + "</ul>")
    return shell(lang, L(b["title"], lang), "brief", "".join(out), None, tkr, printable=True)


REFUSAL_FR = [(r"(?:SCENARIO_UNITS|THESIS_UNITS): ", ""),
              (r"money and shares use different scales \((.*?)\); per-share amounts would be wrong under the recorded calculation, so nothing was calculated or saved\. Start a new scenario \(it converts the scales\), or restate the case in one scale, for example",
               r"la monnaie et les actions n’utilisent pas la même échelle (\1) ; les montants par action seraient faux selon le calcul enregistré, donc rien n’a été calculé ni enregistré. Créez un nouveau scénario (il convertit les échelles) ou reformulez le dossier avec une seule échelle, par exemple"),
              (r"the case unit (.*) does not state both scales clearly, so nothing was calculated or saved\. Write it as currency and scale, then shares, for example",
               r"l’unité du dossier (\1) n’indique pas clairement les deux échelles, donc rien n’a été calculé ni enregistré. Écrivez la devise et son échelle, puis les actions, par exemple"),
              (r"this scenario was saved in '(.*?)' and the case is now stated in '(.*?)'; its saved amounts were not recalculated in the new unit\. Preview the converted version",
               r"ce scénario a été enregistré en « \1 » et le dossier est maintenant exprimé en « \2 » ; ses montants enregistrés n’ont pas été recalculés dans la nouvelle unité. Consultez l’aperçu de la version convertie"),
              (r"this scenario was saved before money and share scales were converted, so its per-share figures are wrong\. Preview the converted version", "ce scénario a été enregistré avant la conversion des échelles de monnaie et d’actions ; ses montants par action sont donc faux. Consultez l’aperçu de la version convertie"),
              (r"this older scenario does not say in which unit its amounts were entered, and its case has changed\. State the unit.*", "cet ancien scénario n’indique pas l’unité de ses montants, et son dossier a changé. Indiquez l’unité dans l’aperçu converti ; rien n’est supposé"),
              (r"this preview no longer matches the case or the saved scenario; open the preview again", "cet aperçu ne correspond plus au dossier ou au scénario enregistré ; ouvrez de nouveau l’aperçu"),
              (r"a newer version \(v(\d+)\) of this scenario was saved after this preview; open the latest version and preview again; nothing was saved", r"une version plus récente (v\1) de ce scénario a été enregistrée après cet aperçu ; ouvrez la dernière version et refaites l’aperçu ; rien n’a été enregistré"),
              (r"a newer version \(v(\d+)\) of this scenario exists, so an earlier version cannot be saved converted; open the latest version and preview again; nothing was saved", r"une version plus récente (v\1) de ce scénario existe ; une version antérieure ne peut donc pas être enregistrée convertie. Ouvrez la dernière version et refaites l’aperçu ; rien n’a été enregistré"),
              (r"this record's unit is known; there is nothing to choose", "l’unité de cet enregistrement est connue ; il n’y a rien à choisir"),
              (r"the saved amounts are in (\w+) and the case is in (\w+); a currency is never converted here", r"les montants enregistrés sont en \1 et le dossier est en \2 ; aucune devise n’est convertie ici"),
              (r"this question was saved under a rule that does not convert money and share scales \(case unit: (.*?)\)\. Save a new version under the full exact contract", r"cette question a été enregistrée selon une règle qui ne convertit pas les échelles de monnaie et d’actions (unité du dossier : \1). Enregistrez une nouvelle version selon le contrat exact complet"),
              (r"the case's share count is missing, not a number or negative; nothing was calculated", "le nombre d’actions du dossier est absent, n’est pas un nombre ou est négatif ; rien n’a été calculé"),
              (r"put ([\d.]+) \+ convert ([\d.]+) > 1 — the same notes cannot be both repaid and converted", r"put \1 + conversion \2 > 1 — les mêmes obligations ne peuvent pas être à la fois remboursées et converties"),
              (r"must be between 0 and 1", "doit être comprise entre 0 et 1"), (r"not a number", "n'est pas un nombre"), (r"must not be negative", "ne doit pas être négatif"),
              (r"unknown period", "période inconnue"), (r"no holder put exists", "aucun put des porteurs n'existe"), (r"exceed the reserved balance", "dépassent le solde réservé"),
              (r"conversion year must not be after maturity", "l'année de conversion ne peut pas suivre l'échéance"),
              (r"carried inputs contain an unknown key", "les données reportées contiennent une clé inconnue"), (r"carried inputs are not valid JSON", "les données reportées ne sont pas du JSON valide"),
              (r"schedule_variant is not defined for this case", "cette vue d'échéancier n'existe pas pour ce dossier")]


def tr_refusal(msg, lang):
    if lang != "fr":
        return msg
    out = str(msg)
    for pat, rep in REFUSAL_FR:
        out = re.sub(pat, rep, out)
    return "Refusé — " + out


def units_text(exc, lang) -> str:
    """A unit refusal in plain words, without its code; the code stays in the page as data-refusal."""
    m = str(exc).split(": ", 1)[-1] if isinstance(exc, DeltaRefusal) else str(exc)
    return tr_refusal(m, lang) if lang == "fr" else m[:1].upper() + m[1:]



# ---------------------------------------------------------------- R03-39 W02/T7: refusals in the page's language, code kept separately
_FR_TABLES = (("v9.delta.project_view", "REFUSALS_FR"), ("v9.delta.funding_view", "REFUSALS_FR"), ("v9.delta.financing_view", "REFUSALS_FR"), ("v9.delta.revision_view", "REFUSALS_FR"),
              ("v9.delta.fork_view", "REFUSALS_FR"), ("v9.delta.qinverse_view", "ERR_FR"), ("v9.delta.content_review_view", "REFUSE_FR"), ("v9.delta.wbfund_view", "CODES_FR"),
              # R03-40 wb: the French tables of the ETF/event pages, so the same code reads the same wherever it is shown
              ("v9.delta.etf_view", "RC_REFUSALS", "fr"), ("v9.delta.etfcmp_view", "REFUSALS", "fr"), ("v9.delta.events_view", "REF", "fr"),
              ("v9.delta.holdings_view", "REFUSALS", "fr"), ("v9.delta.holdings_view", "RL_REFUSALS", "fr"))


def _fr_code(code) -> tuple[str, bool]:
    """(French meaning of a refusal code, whether it is specific to the code). View tables first (their wording), then the shared table in
    contracts, then the code's family; never the English detail."""
    import importlib
    from v9.delta import contracts as C
    if code in C.REFUSALS_FR:                                                      # the shared table first: codes such as DESK are used by many pages
        return C.REFUSALS_FR[code], True
    for mod, name, *sub in _FR_TABLES:
        try:
            tab = getattr(importlib.import_module(mod), name, {})
        except ImportError:                                                        # pragma: no cover - every module ships with the package
            continue
        for k in sub:
            tab = tab.get(k, {})
        if code in tab:
            m = tab[code]; return (m[:1].upper() + m[1:]).rstrip(), True
    fam = (code or "").split("_", 1)[0]
    return C.FAMILY_FR.get(fam, C.GENERIC_FR), False


_DETAIL_RX = []


def _fr_detail(detail) -> str | None:
    from v9.delta import contracts as C
    if len(_DETAIL_RX) != len(C.DETAIL_FR):                                    # R03-40 wb: compiled once (the table outgrew re's own cache)
        _DETAIL_RX[:] = [(re.compile(pat), fn) for pat, fn in C.DETAIL_FR]
    for rx, fn in _DETAIL_RX:
        m = rx.fullmatch(detail or "")
        if m:
            return fn(m)
    return None


def refusal_parts(exc, lang) -> dict:
    """{code, text, technical}: `text` is in the page's language. English keeps the message as stored (code first, unchanged from earlier
    builds); French gives the meaning keyed by the stable code, the identifier-bearing detail in French where its pattern is known, and
    otherwise the English detail separately as `technical` (shown labelled, never as the message)."""
    code = getattr(exc, "code", None) or ""; full = str(exc)
    detail = full[len(code) + 2:] if code and full.startswith(code + ": ") else ("" if full == code else full)
    if lang != "fr":                                                               # R03-52 xj (R0352-XJ-CODELAST-01): the plain sentence first;
        return {"code": code, "text": _en_sentence(detail) if code else full, "technical": None}       # the code follows as the reference
    main, _specific = _fr_code(code)
    if code in ("SCENARIO_UNITS", "THESIS_UNITS"):
        return {"code": code, "text": units_text(exc, lang), "technical": None}
    d_fr = _fr_detail(detail)
    return {"code": code, "text": main + (f" — {d_fr}" if d_fr else ""), "technical": None if (d_fr or not detail) else detail}


def _en_sentence(detail) -> str:
    """R03-52 xj (R0352-XJ-CODELAST-01): an English refusal detail as the first sentence ('give the board a name' -> 'Give the board a name.')."""
    d = (detail or "").strip()
    if not d:
        return "This request was refused."
    if re.match(r"[a-z][a-z'’-]*(?=[\s,;:]|$)", d):                      # a plain word starts the sentence; a file name or identifier keeps its bytes
        d = d[:1].upper() + d[1:]
    return d if d[-1:] in ".!?" else d + "."


def refusal_text(exc, lang) -> str:
    return refusal_parts(exc, lang)["text"]


def refusal_plain(exc, lang) -> str:
    """One line for a flash: the message, then (French only, where no translation of an identifier-bearing detail exists) that detail, labelled."""
    p = refusal_parts(exc, lang)
    line = p["text"] + (f" — détail technique (en anglais)\u00a0: {p['technical']}" if p["technical"] else "")
    line += next_action(p["code"], lang, lead=(" " if line.rstrip()[-1:] in ".!?" else ". "), exc=exc)
    return line + (f" [{p['code']}]" if lang != "fr" and p["code"] else "")                 # R03-52 xj: English code last, as the reference


def refusal_line(exc, lang, en_text=None, action=True) -> str:
    """R03-40 wb: one line for a renderer that shows a refusal in its own element. French: the code's French meaning (+ translated detail, or
    the English detail labelled), English: `en_text` (the renderer's own English wording; default the stored message); then the next action."""
    code = getattr(exc, "code", None) or ""
    if lang == "fr":
        txt = refusal_plain(exc, lang) if action else (lambda p: p["text"] + (f" — détail technique (en anglais)\u00a0: {p['technical']}" if p["technical"] else ""))(refusal_parts(exc, lang))
        return txt
    if en_text is None:                                                         # R03-52 xj (R0352-XJ-CODELAST-01): plain sentence, code last
        txt = refusal_parts(exc, lang)["text"]
        return txt + (next_action(code, lang, lead=" ", exc=exc) if action else "") + (f" [{code}]" if code else "")
    txt = en_text
    txt = txt.rstrip(": ") if txt.endswith(": ") else txt                        # a message without detail ("CODE: ") ends at the code
    return txt + (next_action(code, lang, lead=(" " if txt.rstrip()[-1:] in ".!?" else ". "), exc=exc) if action and txt else "")


def next_action(code, lang, lead="", exc=None) -> str:
    """R03-40 wb: the next action for a code, in the page's language ('' when the message itself already says it). R0340-NA-01: given the refusal,
    a record that is not there (a record-not-found detail, e.g. SCENARIO_STORE 'unknown scenario' on a page opened from a link) gets the
    unknown-record action, not the code's form-correction action; stored-data failures (READ_FAILURES, NEXT_ACTION codes) keep their own."""
    from v9.delta import contracts as C
    if exc is not None and code and code not in UNAVAILABLE and record_not_found(exc):      # only a record-not-found detail; stored-data failures keep their own action
        code = "RESEARCH_UNKNOWN"
    elif exc is not None and case_file_failure(exc):                                      # R03-42 wj (R0342-WJ-NA-03): put the file back, not "the link may be out of date"
        code = case_file_failure(exc)
    a = (NEXT_ACTION.get(code) or getattr(C, "ACTIONS", {}).get(code) or {}).get("fr" if lang == "fr" else "en")
    return (lead + a) if a else ""


UNAVAILABLE = ("DESK", "SCENARIO_UNKNOWN", "RESEARCH_UNKNOWN", "PROJECT_UNKNOWN", "OPERATION_UNKNOWN", "QINV_UNKNOWN")
UNAVAILABLE_DETAIL = ("unknown scenario", "no thesis ", "no draft research record ", "unknown version", "no saved stress request ")      # R03-41 (IR41-S1-02/07): a stale version or stress link
NO_VERSION_DETAIL = re.compile(r"^\S{1,200}: no version \S{1,40}$")      # R03-42 wj (R0342-WJ-NA-02): ThesisStore.get's stale version link (a known question, a version not there)
FUNDING_PLAN_ABSENT = re.compile(r"^(?:no funding plan '[^']{1,80}' in this workspace|funding plan \S{1,80} has no revision '[^']{0,40}')$")   # R03-49 wj (R0349-WJ-404-01)
CASE_FILE_DETAIL = re.compile(r"^bound case ([0-9a-f]{12}) (is not stored with the thesis journal|(?:on disk )?does not match its address)$")   # R03-42 wj (R0342-WJ-NA-03)


def case_file_failure(exc) -> str | None:
    """R03-42 wj (R0342-WJ-NA-03): a saved question whose stored case file (theses/cases/<digest>.json) is gone or altered is a stored-data
    failure, not a stale link: 'THESIS_CASE_MISSING' / 'THESIS_CASE_CHANGED', else None. Only ThesisStore's own two wordings."""
    if (getattr(exc, "code", "") or "") != "THESIS":
        return None
    m = CASE_FILE_DETAIL.match(str(exc)[len("THESIS: "):])
    return None if not m else ("THESIS_CASE_MISSING" if m.group(2).startswith("is not") else "THESIS_CASE_CHANGED")


THESIS_BACK = {"en": "Open this company’s thesis (its latest saved version)", "fr": "Ouvrir la thèse de cette société (sa dernière version enregistrée)"}


def record_not_found(exc) -> bool:
    """R0340-NA-01 (R03-41): the refusal says a record is not there (an unknown id or a link without one), as opposed to a stored file that
    cannot be read (READ_FAILURES, HISTORY_MISSING/INCOMPLETE, which keep their own recovery action)."""
    from v9.delta.contracts import READ_FAILURES
    code = getattr(exc, "code", "") or ""
    if code in READ_FAILURES or code in NEXT_ACTION:
        return False
    detail = str(exc)[len(code) + 2:]
    return code in UNAVAILABLE or detail.startswith(UNAVAILABLE_DETAIL) or bool(code == "THESIS" and NO_VERSION_DETAIL.match(detail))


SCENARIO_PICK_ACTION = {"en": "This download needs a saved scenario: open this company’s scenarios (link below), open the scenario you want, then use its package or export link there. The link you followed may be out of date.",
                        "fr": "Ce téléchargement demande un scénario enregistré\u00a0: ouvrez les scénarios de cette société (lien ci-dessous), ouvrez le scénario voulu, puis utilisez son lien de dossier ou d’export. Le lien suivi est peut-être périmé."}
SCENARIO_NO_CASE_ACTION = {"en": "This company has no scenario case yet, so there is no saved scenario to open, package or export. Open the research desk and choose a company that has one.",    # IR41-S1-03
                           "fr": "Cette société n’a pas encore de cas de scénario\u00a0: il n’y a donc aucun scénario enregistré à ouvrir, à mettre en dossier ou à exporter. Ouvrez le bureau de recherche et choisissez une société qui en a un."}
SCENARIO_PICK = {"en": "Open this company’s scenarios: choose a saved one (its package and export are on its page) or start a new one",       # R0340-NA-01 (R03-41)
                 "fr": "Ouvrir les scénarios de cette société\u00a0: choisissez-en un enregistré (son dossier et son export sont sur sa page) ou créez-en un nouveau"}


def refusal_status(exc) -> int:
    """404 for a record that is not there, the read-failure status for a stored file that cannot be read, 409 for a later saved version, else 400."""
    from v9.delta.contracts import READ_FAILURES, UNSUPPORTED_VERSION
    code = getattr(exc, "code", "") or ""; detail = str(exc)[len(code) + 2:]
    if code in READ_FAILURES:
        return READ_FAILURES[code]
    if code in ("PREPARATION_MARKER_UNREADABLE",):                                    # a stored marker that cannot be read: as RECORD_ACCESS_DENIED
        return 503
    if code == UNSUPPORTED_VERSION or code in ("HISTORY_RESTART_ALREADY", "HISTORY_RESTART_STALE", "HISTORY_RESTART_IMPOSSIBLE", "HISTORY_RESTART_CHANGED"):          # R03-40 wa: a conflict with the current state
        return 409
    if code == "HISTORY_RESTART_NOT_WRITTEN":
        return 503
    cf = case_file_failure(exc)                                                       # R03-42 wj (R0342-WJ-NA-03): a stored case file gone (404) or altered (503)
    if cf:
        return 404 if cf == "THESIS_CASE_MISSING" else 503
    if code == "FUNDING_PLAN" and FUNDING_PLAN_ABSENT.match(detail):             # R03-49 wj (R0349-WJ-404-01): an unknown plan or plan version is not there (404),
        return 404                                                                # not a conflict; a plan of another project keeps its refusal
    return 404 if code in UNAVAILABLE or detail.startswith(UNAVAILABLE_DETAIL) or (code == "THESIS" and NO_VERSION_DETAIL.match(detail)) else 400


class RefusedPage(bytes):
    """R03-39 W02: a page whose content is only a refusal. The server answers it with the refusal's status (refusal_status), never 200, so an
    unavailable record does not look like a valid page."""
    status = 400


def refused(body: bytes, exc) -> bytes:
    b = RefusedPage(body); b.status = refusal_status(exc)
    return b


def reason_text(text, lang) -> str:
    """A stored 'CODE: detail' reason (package checks keep their reasons as text) in the page's language."""
    m = re.match(r"^([A-Z][A-Z0-9_]+): (.*)$", text or "", re.S)
    if m and lang != "fr":                                                       # R03-40 wb: the English reason also says what to do next
        return text + next_action(m.group(1), lang, lead=(" " if text.rstrip()[-1:] in ".!?" else ". "))
    return refusal_plain(DeltaRefusal(m.group(1), m.group(2)), lang) if (m and lang == "fr") else (text or "")


def authenticity_text(text, lang) -> str:
    from v9.delta.contracts import AUTHENTICITY_UNSIGNED
    if lang == "fr" and text == AUTHENTICITY_UNSIGNED:
        return "NON SIGNÉ\u00a0: les empreintes sont des métadonnées d’intégrité cohérentes entre elles\u00a0; elles n’établissent ni qui a fait ce dossier ni dans quelle intention"
    return text or ""


TECH = {"en": "Technical detail", "fr": "Détail technique (en anglais)"}


RESTART_LINK = {"en": "No copy or backup? See what is lost and restart this history explicitly (earlier records stay unavailable)",
                "fr": "Aucune copie ni sauvegarde\u00a0? Voir ce qui est perdu et reprendre explicitement cet historique (les enregistrements antérieurs restent indisponibles)"}


NEXT_ACTION = {"HISTORY_MISSING": {                                                 # R03-40 wa (R0340-HIST-01)
    "en": "Nothing was created in its place and nothing you were saving was written: an empty replacement would hide the saved versions. Put the file back from a copy or backup of this workspace (same folder, same name), then open this page again. The records that show it existed were not changed.",
    "fr": "Rien n’a été créé à sa place et rien de ce que vous enregistriez n’a été écrit\u00a0: un remplacement vide masquerait les versions enregistrées. Remettez le fichier en place depuis une copie ou une sauvegarde de cet espace (même dossier, même nom), puis rouvrez cette page. Les enregistrements qui montrent qu’il existait n’ont pas été modifiés."},
    "E_CHAIN": {                                                                     # R03-40 wa (R0340-INT-01/02)
    "en": "Nothing was read from the facts ledger (delta.jsonl) and nothing was written to it: a record no longer matches the digest chain written with it. Keep a copy of the file as it is, restore it from your backup, then open this page again.",
    "fr": "Rien n’a été lu dans le registre des faits (delta.jsonl) et rien n’y a été écrit\u00a0: un enregistrement ne correspond plus à la chaîne d’empreintes écrite avec lui. Gardez une copie du fichier tel quel, restaurez-le depuis votre sauvegarde, puis rouvrez cette page."},
    "THESIS_CASE_MISSING": {                                                          # R03-42 wj (R0342-WJ-NA-03)
    "en": "The saved question is still on record, but the case file it was calculated on (in the workspace folder theses/cases, named after the identifier shown above) is not there. Nothing was created in its place and nothing was saved. Put the file back from a copy or backup of this workspace (same folder, same name), then open this page again.",
    "fr": "La question enregistrée existe toujours, mais le fichier de cas sur lequel elle a été calculée (dans le dossier theses/cases de l’espace, nommé d’après l’identifiant affiché ci-dessus) est introuvable. Rien n’a été créé à sa place et rien n’a été enregistré. Remettez le fichier en place depuis une copie ou une sauvegarde de cet espace (même dossier, même nom), puis rouvrez cette page."},
    "THESIS_CASE_CHANGED": {
    "en": "The case file this saved question was calculated on (in the workspace folder theses/cases) no longer matches the identifier it was saved under, so it was not used. It was not changed or repaired, and nothing was saved. Keep a copy of it as it is, restore it from your backup, then open this page again.",
    "fr": "Le fichier de cas sur lequel cette question enregistrée a été calculée (dans le dossier theses/cases de l’espace) ne correspond plus à l’identifiant sous lequel il a été enregistré ; il n’a donc pas été utilisé. Il n’a été ni modifié ni réparé, et rien n’a été enregistré. Gardez-en une copie telle quelle, restaurez-le depuis votre sauvegarde, puis rouvrez cette page."},
    "HISTORY_INCOMPLETE": {
    "en": "The file was not changed and nothing you were saving was written. It holds fewer saved records than this workspace shows it had (for example an empty or older copy was put back). Keep a copy of it as it is, put back the complete file from a copy or backup, then open this page again.",
    "fr": "Le fichier n’a pas été modifié et rien de ce que vous enregistriez n’a été écrit. Il contient moins d’enregistrements que cet espace ne montre qu’il en avait (par exemple une copie vide ou plus ancienne a été remise en place). Gardez-en une copie telle quelle, remettez en place le fichier complet depuis une copie ou une sauvegarde, puis rouvrez cette page."},
    "HISTORY_MARKER_MISSING": {                                                          # R03-52 xr (lead follow-up to ENG-R0352-08)
    "en": "Lost: a small file of this workspace's research history (review/research.head.json or review/research.identity.json), which shows the saved records are complete and belong to this workspace. The history file itself was not changed and nothing you were saving was written. Two ways forward: restore the whole review folder from your backup, then open this page again; or, without a backup, start a new history after confirming below: the existing records stay in the file unchanged but are no longer read, and new records are saved after them.",
    "fr": "Perdu : un petit fichier de l’historique de recherche de cet espace (review/research.head.json ou review/research.identity.json), qui montre que les enregistrements sont complets et appartiennent à cet espace. Le fichier d’historique lui-même n’a pas été modifié et rien de ce que vous enregistriez n’a été écrit. Deux façons de continuer : restaurer tout le dossier review depuis votre sauvegarde, puis rouvrir cette page ; ou, sans sauvegarde, commencer un nouvel historique après confirmation ci-dessous : les enregistrements existants restent dans le fichier, inchangés, mais ne sont plus lus, et les nouveaux sont enregistrés à leur suite."},
    "HISTORY_OTHER_WORKSPACE": {                                                         # R03-52 xr (ENG-R0352-08)
    "en": "The research history in this workspace holds records saved in another workspace (for example its file was copied here on its own). It was not read as this workspace's history and nothing you were saving was written. Keep the files as they are, put back this workspace's own review folder from your backup, then open this page again.",
    "fr": "L’historique de recherche de cet espace contient des enregistrements faits dans un autre espace de travail (par exemple son fichier a été copié seul ici). Il n’a pas été lu comme l’historique de cet espace et rien de ce que vous enregistriez n’a été écrit. Gardez les fichiers tels quels, remettez le dossier review de cet espace depuis votre sauvegarde, puis rouvrez cette page."},
    "JOURNAL_DAMAGED": {
    "en": "The damaged file was not changed: YUCLAW does not write to a saved history while one of its committed lines is damaged, so anything you were saving was not added to it. Keep a copy of the file as it is, restore it from your backup, then open this page again.",
    "fr": "Le fichier endommagé n’a pas été modifié\u00a0: YUCLAW n’écrit pas dans un historique enregistré tant qu’une de ses lignes est endommagée, donc ce que vous enregistriez n’y a pas été ajouté. Gardez une copie du fichier tel quel, restaurez-le depuis votre sauvegarde, puis rouvrez cette page."},
               # R0340-ERR-01: the English page had no next action (and said "nothing was exported" on a page view)
               "PREPARATION_MARKER_UNREADABLE": {
    "en": "Make ISOLATED_WORKSPACE.json readable for the account that runs YUCLAW, or restore it from your backup (if a later YUCLAW build wrote it, open this workspace with that build), then open this page again.",
    "fr": "Rendez le fichier ISOLATED_WORKSPACE.json lisible pour le compte qui exécute YUCLAW, ou restaurez-le depuis votre sauvegarde (si une version plus récente de YUCLAW l’a écrit, ouvrez cet espace avec celle-ci), puis rouvrez cette page."}}


def restart_link_html(exc, lang) -> str:
    """R03-40 wa: the link to the explicit restart of a lost history ('' unless the refusal carries one). R03-52 xr: one function, so every
    page that shows a history refusal offers it (the project pages showed none), and HISTORY_MARKER_MISSING offers it too."""
    if getattr(exc, "code", None) in ("HISTORY_MISSING", "HISTORY_INCOMPLETE", "HISTORY_MARKER_MISSING") and (getattr(exc, "history", None) or {}).get("journal"):
        return (f'<p data-restart-link="1"><a href="{esc(href("/history/restart", lang, {"file": exc.history["journal"]}))}">'
                f'{esc(RESTART_LINK["fr" if lang == "fr" else "en"])}</a></p>')
    return ""


def refusal_html(exc, lang, back: tuple | None = None, action: str | None = None) -> str:
    """The refusal element of the existing contract (role=alert, data-refusal=CODE), in the page's language, with an optional return link
    (path, label) that keeps the language."""
    p = refusal_parts(exc, lang)
    cf = case_file_failure(exc)                                                       # R03-42 wj (R0342-WJ-NA-03): marked as a stored-data failure (code unchanged)
    out = f'<p class="flash" role="alert" data-refusal="{esc(p["code"] or "REFUSED")}"' + (f' data-stored-failure="{cf}"' if cf else "") + f'>{esc(p["text"])}' + (f' <span class="mut">[{esc(p["code"])}]</span>' if p["code"] else "") + "</p>"
    if p["technical"]:
        out += f'<details><summary>{esc(TECH["fr" if lang == "fr" else "en"])}</summary><p lang="en">{esc(p["technical"])}</p></details>'
    if action or next_action(p["code"], lang, exc=exc):                              # R03-39: what the customer can do (R03-40 wb: every code with an action)
        out += f'<p data-next-action="{esc(p["code"])}">{esc(action or next_action(p["code"], lang, exc=exc))}</p>'
    out += restart_link_html(exc, lang)                                              # R03-40 wa: the explicit recovery
    if back:
        out += f'<p><a href="{esc(href(back[0], lang, back[2] if len(back) > 2 else {}))}">{esc(back[1])}</a></p>'
    return out

UR = {"h": {"en": "This scenario cannot be calculated", "fr": "Ce scénario ne peut pas être calculé"},
      "rec_h": {"en": "Saved record — not a current answer", "fr": "Enregistrement conservé — pas une réponse actuelle"},
      "rec": {"en": "These are the figures as recorded. Cash figures are in the case’s money unit. The marked rows mix money and shares of different scales and are wrong; do not use them.",
              "fr": "Voici les chiffres tels qu’enregistrés. Les chiffres de trésorerie sont dans l’unité monétaire du dossier. Les lignes marquées mêlent monnaie et actions d’échelles différentes et sont fausses ; ne les utilisez pas."},
      "unread": {"en": "These are the figures as recorded. The case unit does not show whether money and shares match, so the marked rows cannot be relied on.",
                 "fr": "Voici les chiffres tels qu’enregistrés. L’unité du dossier ne montre pas si la monnaie et les actions concordent ; les lignes marquées ne sont donc pas fiables."},
      "none": {"en": "The saved record is kept unchanged. Its figures are not shown because they no longer match the case.", "fr": "L’enregistrement est conservé sans changement. Ses chiffres ne sont pas affichés car ils ne correspondent plus au dossier."},
      "bad": {"en": "recorded, not reliable", "fr": "enregistré, non fiable"}, "list": {"en": "Saved scenarios (records only)", "fr": "Scénarios enregistrés (consultation seulement)"}}
UNRELIABLE = ("shares_period_end", "per_share", "hurdle_operating_cash", "hurdle_gap")


def recorded_limited_html(case, ro, lang) -> str:
    """R03-36: a saved scenario whose units cannot be calculated: the recorded figures, labelled as recorded; no figure is presented as verified."""
    L_ = "fr" if lang == "fr" else "en"; rec = ro["record"]; res = ro["result"]
    o = [f'<section data-recorded-limited="{esc(ro["status"])}"><h2>{esc(UR["rec_h"][L_])}</h2><p><b>{esc(rec["name"])}</b> — v{rec["version"]} · {esc(rec["saved_at"])} · <code>{esc(rec["schema"])}</code></p>']
    if res is None:
        return o[0] + f'<p>{esc(UR["none"][L_])}</p></section>'
    years = res["window"]; wf = res["waterfall"]; known = w.case_scales(case)["state"] == "MISMATCHED"
    o.append(f'<p class="banner">{esc(UR["rec" if known else "unread"][L_])}</p>'); rows = []
    lab = dict({k: v[0 if L_ == "en" else 1] for k, v in ROW.items()}, hurdle_operating_cash=t("hurdle", lang), hurdle_gap=t("gap", lang)); lab["shares_period_end"] = re.sub(r" \([mM]\)$", "", lab["shares_period_end"])
    for k in ("operating_cash_before_interest", "capex", "cash_interest", "principal", "cash_after_obligations", "closing_usable_cash") + UNRELIABLE:
        if all(wf[y].get(k) is None for y in years):
            continue
        bad = k in UNRELIABLE and (k != "shares_period_end" or not known or any(w.num(i["share_settled_shares"]) != 0 for i in res["issues"])); name = esc(lab[k]) + (f' <span class="tag">{esc(UR["bad"][L_])}</span>' if bad else "")
        rows.append([name] + [(f'<s data-unreliable="{esc(k)}">{esc(num(wf[y].get(k), lang, 4))}</s>' if bad and wf[y].get(k) is not None else esc(num(wf[y].get(k), lang))) for y in years])
    return "".join(o) + table(UR["rec_h"][L_], [t("item", lang)] + years, rows) + "</section>"


MG = {"other": {"en": "Another currency or unit", "fr": "Une autre devise ou unité"}, "othermsg": {"en": "Amounts in another currency or unit cannot be converted here. Start a new scenario and enter them again.", "fr": "Des montants dans une autre devise ou unité ne peuvent pas être convertis ici. Créez un nouveau scénario et saisissez-les de nouveau."},
      "h": {"en": "Converted version (preview, nothing is saved)", "fr": "Version convertie (aperçu, rien n’est enregistré)"},
      "from": {"en": "Saved in", "fr": "Enregistré en"}, "to": {"en": "Case unit now", "fr": "Unité actuelle du dossier"}, "basis": {"en": "How the saved unit is known", "fr": "Comment l’unité enregistrée est connue"},
      "RECORDED": {"en": "stated in the saved scenario", "fr": "indiquée dans le scénario enregistré"}, "CASE_OF_THE_RECORD": {"en": "the case the scenario was saved on has not changed", "fr": "le dossier du scénario n’a pas changé"},
      "STATED_BY_USER": {"en": "stated by you just now", "fr": "indiquée par vous à l’instant"},
      "inputs": {"en": "Amounts you saved, restated", "fr": "Vos montants enregistrés, reformulés"}, "results": {"en": "Results before and after", "fr": "Résultats avant et après"}, "old": {"en": "Saved", "fr": "Enregistré"}, "new": {"en": "Converted", "fr": "Converti"},
      "norep": {"en": "The saved results cannot be recalculated because the case has changed; only the converted results are shown.", "fr": "Les résultats enregistrés ne peuvent pas être recalculés car le dossier a changé ; seuls les résultats convertis sont affichés."},
      "lim": {"en": "Prices per share, fractions, dates and choices are not amounts and stay as saved. The saved version stays exactly as it is. Earlier builds of YUCLAW cannot open a version that converts scales.",
              "fr": "Les prix par action, fractions, dates et choix ne sont pas des montants et restent tels quels. La version enregistrée reste inchangée. Les versions antérieures de YUCLAW ne peuvent pas ouvrir une version qui convertit les échelles."},
      "save": {"en": "Save the converted version", "fr": "Enregistrer la version convertie"}, "ask": {"en": "This older scenario does not say in which unit its amounts were entered, and its case has changed. Choose the unit to see a converted preview; nothing is assumed.",
                                                                                                    "fr": "Cet ancien scénario n’indique pas l’unité de ses montants, et son dossier a changé. Choisissez l’unité pour voir un aperçu converti ; rien n’est supposé."},
      "unit": {"en": "Unit of the saved amounts", "fr": "Unité des montants enregistrés"}, "choose": {"en": "Choose…", "fr": "Choisir…"}, "show": {"en": "Show the converted preview", "fr": "Afficher l’aperçu converti"}, "newscn": {"en": "Start a new scenario", "fr": "Créer un nouveau scénario"},
      # R03-38 W03
      "known_h": {"en": "What the saved record holds (amounts as entered)", "fr": "Ce que contient l’enregistrement (montants tels que saisis)"},
      "kind": {"en": "Kind", "fr": "Nature"}, "value": {"en": "As entered", "fr": "Tel que saisi"}, "unitof": {"en": "Unit recorded", "fr": "Unité enregistrée"}, "notrec": {"en": "not recorded", "fr": "non enregistrée"},
      "MONEY": {"en": "amount of money", "fr": "montant"}, "SHARES": {"en": "number of shares", "fr": "nombre d’actions"}, "PRICE_PER_SHARE": {"en": "price per single share (currency only)", "fr": "prix par action (devise seulement)"},
      "FRACTION_OR_CHOICE": {"en": "fraction or choice (no unit)", "fr": "fraction ou choix (sans unité)"}, "CHOICE": {"en": "choice or date (no unit)", "fr": "choix ou date (sans unité)"},
      "miss_h": {"en": "Unit information that is missing", "fr": "Information d’unité manquante"},
      "currency": {"en": "currency of the saved amounts", "fr": "devise des montants enregistrés"}, "money_scale": {"en": "money scale (units, thousands, millions or billions)", "fr": "échelle monétaire (unités, milliers, millions ou milliards)"},
      "share_scale": {"en": "share scale (shares, thousand, million or billion shares)", "fr": "échelle des actions (actions, milliers, millions ou milliards d’actions)"},
      "aff": {"en": "affects", "fr": "concerne"}, "affnone": {"en": "no saved amount depends on it", "fr": "aucun montant enregistré n’en dépend"},
      "never": {"en": "YUCLAW does not guess it from today’s case, a file name, the company or the size of the amounts.", "fr": "YUCLAW ne la devine pas à partir du dossier actuel, d’un nom de fichier, de la société ni de la taille des montants."},
      "cmp_h": {"en": "How each reading changes the result (comparison only — nothing is chosen)", "fr": "Effet de chaque lecture sur le résultat (comparaison seulement — rien n’est choisi)"},
      "cmp_note": {"en": "Each row recalculates the saved amounts as if they had been entered in that unit. None of these is the scenario’s answer until you choose a unit below, check the preview and save it.",
                   "fr": "Chaque ligne recalcule les montants enregistrés comme s’ils avaient été saisis dans cette unité. Aucune n’est la réponse du scénario tant que vous n’avez pas choisi une unité ci-dessous, vérifié l’aperçu et enregistré."},
      "reading": {"en": "If the saved amounts were in", "fr": "Si les montants enregistrés étaient en"}, "same": {"en": "same result as", "fr": "même résultat que"}, "refused": {"en": "refused", "fr": "refusé"},
      "cl": {"en": "closing usable cash", "fr": "trésorerie utilisable de clôture"}, "ps": {"en": "per share", "fr": "par action"},
      "notlatest": {"en": "This is not the latest version of the scenario (the latest is v{n}). Only the latest version can be saved converted, so a later version is never replaced by older inputs.",
                    "fr": "Ce n’est pas la dernière version du scénario (la dernière est v{n}). Seule la dernière version peut être enregistrée convertie ; une version plus récente n’est donc jamais remplacée par des données plus anciennes."},
      "conv": {"en": "This version was already converted and saved as v{n}, with its amounts read as {u} (your choice when it was saved). This version stays as it was.",
               "fr": "Cette version a déjà été convertie et enregistrée comme v{n}, ses montants étant lus en {u} (votre choix lors de l’enregistrement). Cette version reste telle quelle."},
      "done": {"en": "This conversion was already saved as v{n}, the latest version. Nothing more is saved.", "fr": "Cette conversion a déjà été enregistrée comme v{n}, la dernière version. Rien de plus n’est enregistré."},
      "review": {"en": "All saved scenarios that need a unit decision", "fr": "Tous les scénarios enregistrés qui demandent une décision d’unité"}}


def migration_html(desk, case, rec, lang, tkr, csrf, unit="") -> str:
    """R03-37 W01: the explicit migration of a saved scenario: original unit, converted inputs, results before and after, limits; saved only on request."""
    L_ = "fr" if lang == "fr" else "en"; g = lambda k: esc(MG[k][L_]); cur = str(case.get("unit") or "")[:3]
    if unit == "OTHER":
        return f'<section data-migration="REFUSED"><h2>{g("h")}</h2><p class="flash">{g("othermsg")}</p></section>'
    try:
        p = desk.store.migration(case, rec["scenario_id"], rec["version"], unit or None)
    except DeltaRefusal as exc:
        if exc.code != "SCENARIO_UNIT_NEEDED":
            return f'<section data-migration="REFUSED"><h2>{g("h")}</h2><p class="flash">{esc(units_text(exc, lang))}</p></section>'
        opts = "".join(f'<option value="{esc_exact(f"{cur} {m}; {s_}")}">{esc(unit_words(f"{cur} {m}; {s_}", L_))}</option>' for m in w.MONEY_SCALES for s_ in w.SHARE_SCALES)   # R03-38: French labels; the submitted value stays the canonical unit text
        last = desk.store.history(rec["scenario_id"])[-1]["version"]
        conv = [h for h in desk.store.history(rec["scenario_id"]) if (h.get("migration") or {}).get("from_version") == rec["version"]]      # R03-38 W13: say so when this version was already converted
        nl = (f'<p class="flash" data-migration-not-latest="{last}" data-converted-as="{conv[-1]["version"]}">{esc(MG["conv"][L_].format(n=conv[-1]["version"], u=conv[-1]["migration"].get("unit_from", "")))} '
              f'<a href="{esc(href("/workspace", lang, {"company": tkr, "sid": rec["scenario_id"], "v": conv[-1]["version"]}))}">v{conv[-1]["version"]}</a></p>') if conv else \
             (f'<p class="flash" data-migration-not-latest="{last}">{esc(MG["notlatest"][L_].format(n=last))}</p>' if last != rec["version"] else "")
        return (f'<section data-migration="UNIT_NEEDED"><h2>{g("h")}</h2><p>{g("ask")}</p>' + nl + unit_needed_detail(desk, case, rec, lang)
                + f'<form method="get" action="/workspace" class="noprint"><input type="hidden" name="lang" value="{lang}"><input type="hidden" name="company" value="{esc_exact(tkr)}">'
                f'<input type="hidden" name="sid" value="{esc_exact(rec["scenario_id"])}"><input type="hidden" name="v" value="{rec["version"]}"><label>{g("unit")}<select name="mu" required><option value="">{g("choose")}</option>{opts}<option value="OTHER">{g("other")}</option></select></label><button>{g("show")}</button></form></section>')
    o = [f'<section data-migration="PREVIEW" data-migration-to="{esc(p["to"])}"><h2>{g("h")}</h2><p><b>{g("from")}</b>: {esc(p["unit_from"])} · <b>{g("to")}</b>: {esc(p["unit_to"])} · <b>{g("basis")}</b>: {g(p["unit_basis"])}</p>']
    if p["inputs"]:
        o.append(table(MG["inputs"][L_], [t("item", lang), MG["old"][L_], MG["new"][L_]], [[f'<code>{esc(r["path"])}</code>', esc(r["old"]), esc(r["new"])] for r in p["inputs"]]))
    lab = dict({k: v[0 if L_ == "en" else 1] for k, v in ROW.items()}, hurdle_operating_cash=t("hurdle", lang), hurdle_gap=t("gap", lang)); rows = []
    for y in p["after"]["window"]:
        b_, a_ = ((p["before"] or {}).get("waterfall") or {}).get(y, {}), p["after"]["waterfall"][y]
        for k in ("closing_usable_cash", "shares_period_end", "per_share", "hurdle_operating_cash", "hurdle_gap"):
            if a_.get(k) is not None or b_.get(k) is not None:
                with w.exact_full():                                             # R03-38 W02: the converted (exact) value is never shown rounded
                    after_txt = num(a_.get(k), lang, 8)
                rows.append([f"{esc(y)} · {esc(re.sub(r' [(][mM][)]$', '', lab[k]))}", esc(num(b_.get(k), lang, 6)) if p["before"] else "—", f'<span data-mig-after="{esc(y)}|{esc(k)}|{esc(str(a_.get(k)))}">{esc(after_txt)}</span>'])
    o.append(table(MG["results"][L_], [t("item", lang), MG["old"][L_], MG["new"][L_]], rows) + ("" if p["before"] else f'<p class="mut">{g("norep")}</p>') + f'<p class="mut">{g("lim")}</p>')
    if p.get("latest"):                                                          # R03-38 W03: an earlier version is previewed, never saved over a later one
        ca = f' data-converted-as="{p["converted_as"]}"' if p.get("converted_as") else ""
        o.append(f'<p class="flash" data-migration-not-latest="{p["latest"]["version"]}"{ca}>{esc(MG["done" if p.get("converted_as") else "notlatest"][L_].format(n=p["latest"]["version"]))} <a href="{esc(href("/workspace", lang, {"company": tkr, "sid": rec["scenario_id"]}))}">v{p["latest"]["version"]}</a></p></section>')
        return "".join(o)
    o.append(f'<form method="post" action="/workspace/save?lang={lang}" class="noprint"><input type="hidden" name="csrf" value="{esc_exact(csrf)}"><input type="hidden" name="company" value="{esc_exact(tkr)}"><input type="hidden" name="sid" value="{esc_exact(rec["scenario_id"])}">'
             f'<input type="hidden" name="v" value="{rec["version"]}"><input type="hidden" name="mu" value="{esc_exact(unit)}"><input type="hidden" name="token" value="{p["token"]}"><button name="mode" value="migrate">{g("save")}</button></form></section>')
    return "".join(o)


def saved_inputs_html(st: dict, lang) -> str:
    """R03-38 W03: the saved record's inputs exactly as entered, with the kind of quantity each one is and the unit the record states for it."""
    L_ = "fr" if lang == "fr" else "en"; g = lambda k: MG[k][L_]
    unit = st.get("recorded_unit") or g("notrec")
    rows = [[f'<code>{esc(x["path"])}</code>', f'<span data-as-entered="{esc(x["path"])}">{esc(x["value"])}</span>', esc(g(x["kind"])), esc(unit if x["kind"] in ("MONEY", "SHARES", "PRICE_PER_SHARE") else "—")] for x in st["inputs"]]
    return table(g("known_h"), [t("item", lang), g("value"), g("kind"), g("unitof")], rows, numeric_from=9)


def missing_units_html(st: dict, lang) -> str:
    L_ = "fr" if lang == "fr" else "en"; g = lambda k: MG[k][L_]
    if not st["missing"]:
        return ""
    li = "".join(f'<li data-unit-missing="{esc(m)}"><b>{esc(g(m))}</b> — {esc(g("aff"))}: {esc(", ".join(st["affects"][m]) if st["affects"][m] else g("affnone"))}</li>' for m in st["missing"])
    return f'<h3>{esc(g("miss_h"))}</h3><ul>{li}</ul><p class="mut">{esc(g("never"))}</p>'


def interpretations_html(desk, case, rec, lang) -> str:
    """R03-38 W03: the converted result under each supported reading, side by side; read only, nothing preselected or saved."""
    L_ = "fr" if lang == "fr" else "en"; g = lambda k: MG[k][L_]
    try:
        rows_ = desk.store.interpretations(case, rec["scenario_id"], rec["version"])
    except DeltaRefusal:
        return ""
    years = next((list(r["figures"]) for r in rows_ if r["status"] == "PREVIEW"), [])
    head = [g("reading")] + [f"{y} · {g(k)}" for y in years for k in ("cl", "ps")] + [g("same")]
    rows = []
    for r in rows_:
        if r["status"] != "PREVIEW":
            rows.append([esc(unit_words(r["unit"], L_))] + ["—"] * (2 * len(years)) + [esc(g("refused"))]); continue
        with w.exact_full():                                                     # exact results: every decimal shown (never rounded for display)
            cells = [f'<span data-interp="{esc(r["unit"])}|{esc(y)}|{k}|{esc(str(r["figures"][y][k]))}">{esc(num(r["figures"][y][k], lang, 3))}</span>' for y in years for k in ("closing_usable_cash", "per_share")]
        rows.append([esc(unit_words(r["unit"], L_))] + cells + [esc(unit_words(r["same_result_as"], L_)) if r["same_result_as"] != r["unit"] else "—"])
    return f'<section data-interpretations="{len(rows_)}"><h3>{esc(g("cmp_h"))}</h3><p class="banner">{esc(g("cmp_note"))}</p>' + table(g("cmp_h"), head, rows) + "</section>"


def unit_words(u: str, L_: str) -> str:
    """R03-38: a canonical unit text ("USD thousands; million shares") in the page language; anything not of that form is shown as is."""
    m_ = re.fullmatch(r"([A-Z]{3}) (units|thousands|millions|billions); (shares|thousand shares|million shares|billion shares)", str(u or ""))
    if L_ != "fr" or not m_:
        return str(u)
    return f"{_M_FR[m_.group(2)].format(c=m_.group(1))}\u00a0; {_S_FR[m_.group(3)]}"            # R03-52 xj: U+00A0 before ';'


def unit_needed_detail(desk, case, rec, lang) -> str:
    st = w.unit_status(case, rec)
    return saved_inputs_html(st, lang) + missing_units_html(st, lang) + interpretations_html(desk, case, rec, lang)


UV = {"h": {"en": "Saved workspace scenarios: unit decisions", "fr": "Scénarios enregistrés de l’espace de travail : décisions d’unité"},
      "intro": {"en": "Every saved scenario on this desk, classified from its own record and its company’s case. Nothing here is converted or saved; open a scenario to preview and confirm it.",
                "fr": "Chaque scénario enregistré sur ce poste, classé d’après son propre enregistrement et le dossier de sa société. Rien n’est converti ni enregistré ici ; ouvrez un scénario pour voir l’aperçu et le confirmer."},
      "A_UNIT_ABSENT_CASE_CHANGED": {"en": "(a) unit not recorded and the case has changed — you must state the unit", "fr": "(a) unité non enregistrée et dossier modifié — vous devez indiquer l’unité"},
      "B_UNIT_INCOMPATIBLE": {"en": "(b) unit recorded but incompatible (another currency or an unreadable unit) — cannot be converted; enter it again in a new scenario", "fr": "(b) unité enregistrée mais incompatible (autre devise ou unité illisible) — conversion impossible ; saisissez-le de nouveau dans un nouveau scénario"},
      "C_CASE_UNIT_CHANGED": {"en": "(c) unit recorded; the case is now stated in another unit — preview the converted version", "fr": "(c) unité enregistrée ; le dossier est maintenant exprimé dans une autre unité — consultez l’aperçu de la version convertie"},
      "E_SCALE_CONVERSION_PENDING": {"en": "unit known; saved before money and share scales were converted — preview the converted version (no unit to choose)", "fr": "unité connue ; enregistré avant la conversion des échelles — consultez l’aperçu de la version convertie (aucune unité à choisir)"},
      "F_CASE_UNIT_UNREADABLE": {"en": "the company’s case does not state its unit clearly — the case must be corrected first", "fr": "le dossier de la société n’indique pas clairement son unité — il doit d’abord être corrigé"},
      "G_NO_CASE": {"en": "no current case for this company on the desk — cannot be calculated", "fr": "aucun dossier actuel pour cette société sur ce poste — calcul impossible"},
      "D_NO_ACTION": {"en": "(d) no unit action needed", "fr": "(d) aucune action d’unité requise"},
      "name": {"en": "Scenario", "fr": "Scénario"}, "co": {"en": "Company", "fr": "Société"}, "saved": {"en": "Saved", "fr": "Enregistré"}, "schema": {"en": "Contract", "fr": "Contrat"},
      "inputs": {"en": "Saved inputs (as entered)", "fr": "Données enregistrées (telles que saisies)"}, "miss": {"en": "Missing unit information", "fr": "Information d’unité manquante"},
      "count": {"en": "{n} of {t} scenarios (latest versions) need a decision before they can be recalculated; {r} saved records in all.", "fr": "{n} des {t} scénarios (dernières versions) demandent une décision avant de pouvoir être recalculés ; {r} enregistrements au total."},
      "older": {"en": "Earlier versions (kept as recorded; only the latest version can be converted)", "fr": "Versions antérieures (conservées telles qu’enregistrées ; seule la dernière version peut être convertie)"},
      "oldsum": {"en": "Earlier versions by what they would need", "fr": "Versions antérieures selon ce qu’elles demanderaient"}, "none": {"en": "No saved scenario on this desk.", "fr": "Aucun scénario enregistré sur ce poste."}}
UV_ORDER = ("A_UNIT_ABSENT_CASE_CHANGED", "B_UNIT_INCOMPATIBLE", "C_CASE_UNIT_CHANGED", "E_SCALE_CONVERSION_PENDING", "F_CASE_UNIT_UNREADABLE", "G_NO_CASE", "D_NO_ACTION")


def unit_review_html(desk, lang) -> str:
    """R03-38 W03: the reviewable list of saved workspace scenarios by what they need (latest version of each; earlier versions are counted).
    Read only: each row links to the existing preview → confirm flow on /workspace."""
    L_ = "fr" if lang == "fr" else "en"; g = lambda k: UV[k][L_]; inv = desk.unit_inventory()
    o = [f'<section id="units" data-unit-review="{inv["records"]}"><h2>{esc(g("h"))}</h2><p>{esc(g("intro"))}</p>']
    if not inv["records"]:
        return o[0] + f'<p class="mut">{esc(g("none"))}</p></section>' + not_readable_html(desk, None, lang)      # R03-40 wc
    latest = [r for r in inv["rows"] if r["is_latest"]]; need = sum(1 for r in latest if r["class"] != "D_NO_ACTION")
    o.append(f'<p data-unit-need="{need}">{esc(g("count").format(n=need, t=len(latest), r=inv["records"]))}</p>')
    older = {}                                                                 # earlier versions stay as recorded; only the latest can be converted
    for r in sorted(inv["rows"], key=lambda r: r["version"]):
        if not r["is_latest"]:
            older.setdefault(r["scenario_id"], {}).setdefault(r["class"], []).append(r["version"])
    old_n = {k: sum(1 for r in inv["rows"] if not r["is_latest"] and r["class"] == k) for k in UV_ORDER}
    if any(v for k, v in old_n.items() if k != "D_NO_ACTION"):
        o.append(f'<p class="mut" data-unit-older="{"|".join(f"{k}={v}" for k, v in old_n.items() if v)}">{esc(g("oldsum"))}: '
                 + "; ".join(f"{esc(g(k).split(' — ')[0])}: {v}" for k, v in old_n.items() if v) + "</p>")
    for cls in UV_ORDER:
        rs = sorted((r for r in latest if r["class"] == cls), key=lambda r: (str(r["ticker"]), r["saved_at"], r["scenario_id"]))
        if not rs:
            continue
        rows = []
        for r in rs:
            link = esc(href("/workspace", lang, {"company": r["ticker"], "sid": r["scenario_id"], "v": r["version"]})) if r["ticker"] else ""
            nm = f'<a href="{link}">{esc(r["name"])}</a>' if link else esc(r["name"])
            ins = "<br>".join(f'<code>{esc(x["path"])}</code> = {esc(x["value"])}' for x in r["inputs"][:12]) + (" …" if len(r["inputs"]) > 12 else "")
            miss = "<br>".join(esc(MG[m][L_]) for m in r["missing"]) or "—"
            ev = "<br>".join(f'{esc(g(k).split(" — ")[0])}: ' + " ".join(f'<a href="{esc(href("/workspace", lang, {"company": r["ticker"], "sid": r["scenario_id"], "v": v_}))}">v{v_}</a>' if r["ticker"] else f"v{v_}" for v_ in vs)
                             for k, vs in older.get(r["scenario_id"], {}).items()) or "—"
            rows.append([nm + f'<br><span class="mut">{esc(r["scenario_id"])} · v{r["version"]}</span>', esc(r["ticker"] or r["entity"]), esc(r["saved_at"]), f'<code>{esc(r["schema"])}</code>', ins, miss, ev])
        o.append(f'<h3 data-unit-class="{cls}" data-unit-class-n="{len(rs)}">{esc(g(cls))} — {len(rs)}</h3>'
                 + table(g(cls), [g("name"), g("co"), g("saved"), g("schema"), g("inputs"), g("miss"), g("older")], rows, numeric_from=9))
    return "".join(o) + "</section>" + not_readable_html(desk, None, lang)       # R03-40 wc: later versions and damaged lines, named


def _v_units_refused(desk, case, lang, tkr, q, flash, ro, why, csrf="") -> bytes:
    L_ = "fr" if lang == "fr" else "en"
    out = [f'<section role="alert" data-refusal="SCENARIO_UNITS"><h2>{esc(UR["h"][L_])}</h2><p class="flash">{esc(units_text(DeltaRefusal("SCENARIO_UNITS", why), lang))}</p></section>']
    if ro:
        out.append(recorded_limited_html(case, ro, lang))
        if w.case_scales(case)["state"] != "UNKNOWN":
            out.append(migration_html(desk, case, ro["record"], lang, tkr, csrf, (q.get("mu", [""])[0] or "").strip()))
            out.append(f'<p><a href="{esc(href("/workspace", lang, {"company": tkr}))}">{esc(MG["newscn"][L_])}</a> · <a href="{esc(href("/review/scenarios", lang, {}))}#units">{esc(MG["review"][L_])}</a></p>')
    rows = []
    for r in _readable_latest(desk, case["entity"]):
        link = lambda h: esc(href("/workspace", lang, {"company": tkr, "sid": h["scenario_id"], "v": h["version"]}))      # noqa: E731
        vers = " ".join(f'<a href="{link(h)}">v{h["version"]}</a>' for h in desk.store.history(r["scenario_id"]))
        rows.append(f'<li><a href="{link(r)}">{esc(r["name"])}</a> <span class="mut">{esc(r["saved_at"])}</span> · {vers}</li>')
    if rows:
        out.append(f'<section><h2>{esc(UR["list"][L_])}</h2><ul class="c">{"".join(rows)}</ul></section>')
    out.append(not_readable_html(desk, case["entity"], lang))                    # R03-40 wc
    return shell(lang, f"{tkr} — {t('workspace', lang)}", "workspace", "".join(out), q, tkr, None if flash == units_text(DeltaRefusal("SCENARIO_UNITS", why), lang) else flash)


# R03-40 wc (order item 4): saved scenarios this build cannot open are named, with what to do; never shown as ordinary rows, never silently absent
UNS = {"h": {"en": "Saved scenarios this version cannot open", "fr": "Scénarios enregistrés que cette version ne peut pas ouvrir"},
       "later": {"en": "{sid} v{v} ({name}) — saved as {schema}, a later version than this build reads ({known}). Nothing was opened or calculated from it, and it is kept unchanged. Open it with the version of YUCLAW that saved it, or a later one.",
                 "fr": "{sid} v{v} ({name}) — enregistré au format {schema}, une version plus récente que celles que cette version lit ({known}). Rien n’en a été ouvert ni calculé, et il est conservé sans changement. Ouvrez-le avec la version de YUCLAW qui l’a enregistré, ou une plus récente."},
       "nocheck": {"en": "Its integrity rule is not known to this version, so its integrity was not checked.", "fr": "Sa règle d’intégrité n’est pas connue de cette version\u00a0; son intégrité n’a donc pas été vérifiée."},
       "damaged": {"en": "{journal}, line {line}: this saved line cannot be read ({why}). It was not opened, repaired or moved, and nothing was calculated from it. Keep a copy of the file as it is and restore it from your backup, or open it with the version of YUCLAW that wrote it.",
                   "fr": "{journal}, ligne {line}\u00a0: cette ligne enregistrée ne peut pas être lue ({why}). Elle n’a été ni ouverte, ni réparée, ni déplacée, et rien n’en a été calculé. Gardez une copie du fichier tel quel et restaurez-le depuis votre sauvegarde, ou ouvrez-le avec la version de YUCLAW qui l’a écrit."},
       "why": {"NOT_UTF8": ("not UTF-8 text", "pas du texte UTF-8"), "NOT_A_WHOLE_RECORD": ("not a whole record", "pas un enregistrement complet"),
               "NOT_A_LATER_SCENARIO_RECORD": ("not a scenario record this version recognises", "pas un enregistrement de scénario que cette version reconnaît"),
               "CHAIN_BROKEN": ("its digest chain does not match: it was changed or damaged after saving", "sa chaîne d’empreintes ne correspond pas\u00a0: elle a été modifiée ou endommagée après l’enregistrement"),
               "TOO_LARGE_TO_INSPECT": ("the file is too large to inspect", "le fichier est trop volumineux pour être examiné")}}


def not_readable_html(desk, entity, lang) -> str:
    """The saved scenarios of this company (or of no readable company) that this build cannot open: later versions by id, damaged lines by place."""
    from v9.delta.contracts import FORMATS
    L_ = "fr" if lang == "fr" else "en"; rows = []
    for x in desk.store.not_readable():
        if entity is not None and x["state"] == "UNSUPPORTED_VERSION" and x.get("entity") not in (entity, None):
            continue
        if x["state"] == "UNSUPPORTED_VERSION":
            txt = UNS["later"][L_].format(sid=x.get("scenario_id") or "—", v=x.get("version") or "?", name=x.get("name") or "—", schema=x.get("schema") or "?", known=", ".join(FORMATS["scenario"][1]))
            if x.get("integrity") == "NOT_CHECKED":
                txt += " " + UNS["nocheck"][L_]
            rows.append(f'<li data-scenario-state="UNSUPPORTED_VERSION" data-scenario-id="{esc(x.get("scenario_id") or "")}">{esc(txt)}</li>')
        else:
            why = UNS["why"].get(x.get("reason"), (x.get("reason") or "?", x.get("reason") or "?"))[1 if L_ == "fr" else 0]
            rows.append(f'<li data-scenario-state="DAMAGED" data-journal="{esc(x.get("journal") or "")}">{esc(UNS["damaged"][L_].format(journal=x.get("journal") or "?", line=x.get("line") or "?", why=why))}</li>')
    return f'<section data-not-readable="{len(rows)}"><h2>{esc(UNS["h"][L_])}</h2><ul class="c">{"".join(rows)}</ul></section>' if rows else ""


def _readable_latest(desk, entity) -> list:
    """latest() without the records of a later version (those are listed by not_readable_html, not as ordinary rows)."""
    from v9.delta.contracts import later_version
    return [r for r in desk.store.latest(entity) if not later_version("scenario", r.get("schema"))]


def _run_or_refuse(case, a):
    try:
        return w.run(case, a), None
    except DeltaRefusal as e:
        return None, str(e)


WS_PREC = {"en": "Calculation: the scenario workspace shows results at the recorded precision (6 decimals of the case unit; one dollar in USD millions). It decides no question: a thesis question saved under the full exact contract (spec/3) is calculated without rounding on its own page.",
           "fr": "Calcul : l’espace de scénarios affiche les résultats à la précision enregistrée (6 décimales de l’unité du dossier ; un dollar en millions de USD). Il ne tranche aucune question : une question de thèse enregistrée selon le contrat exact complet (spec/3) est calculée sans arrondi sur sa propre page."}


def require_scenario_versions(desk, q) -> None:
    """R03-39 W06: a saved scenario of a later version (a record this build's journals hold but whose schema it does not implement) is refused
    by name before it is reopened, calculated, printed, exported or packaged. (A later build that adds a journal of its own stays invisible
    here: that is the reader's 'unknown scenario', handed to the scenario-store owner.)"""
    from v9.delta.contracts import require_supported
    for k, kv in (("sid", "v"), ("compare", "cv")):
        sid = (q.get(k, [""])[0] or "").strip(); ver = (q.get(kv, [""])[0] or "").strip()
        if sid:
            try:
                rec = desk.store.get(sid, int(ver) if ver.isdecimal() else None)
            except DeltaRefusal as exc:
                if exc.code == "UNSUPPORTED_VERSION":                            # R03-40 wc: get() itself now refuses a later version (IR40-02)
                    raise
                continue                                                         # unknown ids keep their own refusal where the page reopens them
            require_supported("scenario", rec.get("schema"), f"scenario {sid} v{rec.get('version')}")


def _scenario_exact_for(desk, q) -> bool:
    """R03-34 W01: the contract of the page: a saved record's own contract; an unsaved (new) scenario is exact."""
    sid = (q.get("sid", [""])[0] or "").strip(); ver = (q.get("v", [""])[0] or "").strip()
    if sid:
        try:
            return w.scenario_exact(desk.store.get(sid, int(ver) if ver.isdecimal() else None))
        except DeltaRefusal:
            return True
    return True


def v_workspace(desk: Desk, lang, tkr, q, flash=None, csrf="") -> bytes:
    import contextlib as _cl
    exact = _scenario_exact_for(desk, q); tok = _CASE_UNIT.set(case_unit_words(desk.case(tkr)))
    try:
        with (w.exact_full() if exact else _cl.nullcontext()):
            return _v_workspace(desk, lang, tkr, q, flash, csrf, exact)
    finally:
        _CASE_UNIT.reset(tok)


WS_T = {"typed": {"en": "Calculation: exact with converted scales (scenario/3). This case is stated in {u}: one amount is {m:,} {c} and one share unit is {s:,} shares. Per-share figures are in {c} per single share; amounts and share counts stay in the case’s units.",
                  "fr": "Calcul : exact avec échelles converties (scenario/3). Ce dossier est exprimé en {u} : un montant vaut {m:,} {c} et une unité d’actions vaut {s:,} actions. Les montants par action sont en {c} par action ; les montants et nombres d’actions restent dans les unités du dossier."},
        "exact": {"en": "Calculation: exact (scenario/2, yuclaw.calc-precision/exact-2). Every amount, comparison, attribution and sensitivity cell is calculated without rounding; a value with no terminating decimal (for example a per-share amount) is kept as an exact fraction p/q with an approximation marked ≈.",
                  "fr": "Calcul : exact (scenario/2, yuclaw.calc-precision/exact-2). Chaque montant, comparaison, attribution et cellule de sensibilité est calculé sans arrondi ; une valeur sans décimale finie (par exemple un montant par action) est conservée comme fraction exacte p/q avec une approximation marquée ≈."},
        "legacy": {"en": "Calculation: recorded precision (scenario/1). This saved scenario replays its recorded result (6 decimals of the case unit; one dollar in USD millions); it is not relabelled exact.",
                   "fr": "Calcul : précision enregistrée (scenario/1). Ce scénario enregistré rejoue son résultat enregistré (6 décimales de l’unité du dossier ; un dollar en millions de USD) ; il n’est pas présenté comme exact."},
        "mig_h": {"en": "Exact calculation of this same scenario (preview, nothing saved)", "fr": "Calcul exact de ce même scénario (aperçu, rien n’est enregistré)"},
        "mig_same": {"en": "No value changes under the exact contract.", "fr": "Aucune valeur ne change selon le contrat exact."},
        "mig_save": {"en": "Save a new version under the exact contract", "fr": "Enregistrer une nouvelle version selon le contrat exact"},
        "mig_note": {"en": "The recorded version stays exactly as it is; saving creates a new version (no reverse migration).", "fr": "La version enregistrée reste telle quelle ; l’enregistrement crée une nouvelle version (aucune migration inverse)."},
        "rec": {"en": "Recorded", "fr": "Enregistré"}, "ex": {"en": "Exact", "fr": "Exact"}, "item": {"en": "Item", "fr": "Élément"}}


def _scenario_contract_html(desk, case, rec, lang, tkr, csrf, exact, unit="") -> str:
    L_ = "fr" if lang == "fr" else "en"
    if exact:
        dm = w.case_dimensions(case) or {}
        if dm.get("conversion"):                                              # R03-37: the case states two scales; every per-share, target and conversion figure is converted
            return f'<p class="mut" data-precision="{esc(w.PRECISION_FULL)}" data-contract="SCENARIO_TYPED" data-scales="{dm["money_scale"]}|{dm["share_scale"]}">{esc(WS_T["typed"][L_].format(u=unit_words(case["unit"], L_), m=dm["money_scale"], s=dm["share_scale"], c=dm["currency"]))}</p>'
        return f'<p class="mut" data-precision="{esc(w.PRECISION_FULL)}" data-contract="SCENARIO_EXACT">{esc(WS_T["exact"][L_])}</p>'
    o = [f'<p class="mut" data-precision="LEGACY_6DP" data-contract="SCENARIO_RECORDED">{esc(WS_T["legacy"][L_])}</p>']
    if rec is None:
        return "".join(o)
    if rec["case_digest"] != w.digest(case):                                  # R03-37: the record does not say its unit and the case changed: the unit is asked for
        return "".join(o) + migration_html(desk, case, rec, lang, tkr, csrf, unit)
    try:
        old = w.contract_run(case, rec["assumptions"], False); new = w.contract_run(case, rec["assumptions"], True)
        with w.exact_full():
            rows = [r for r in w.compare(old, new) if r["changed"]]
    except DeltaRefusal:
        return "".join(o)
    tt = lambda k: S["fr" if lang == "fr" else "en"].get(k, k)
    body = "".join(f'<tr><th scope="row">{esc(r["group"])} · {esc(tt(r["item"]))}</th><td>{esc(num(r["before"], lang, 6))}</td>'
                   f'<td data-mig-exact="{esc(r["group"])}|{esc(r["item"])}|{esc(str(r["after"]))}">{esc(num(r["after"], lang, 8) if not w.is_rational_str(r["after"]) else num(r["after"], lang))}</td></tr>' for r in rows[:40])
    aj = esc(json.dumps(rec["assumptions"], sort_keys=True))
    o.append(f'<section data-scenario-migration="{"CHANGED" if rows else "SAME"}"><h3>{esc(WS_T["mig_h"][L_])}</h3>'
             + (f'<div class="tw" role="region" aria-label="{esc(WS_T["mig_h"][L_])}" tabindex="0"><table><tr><th>{esc(WS_T["item"][L_])}</th><th>{esc(WS_T["rec"][L_])}</th><th>{esc(WS_T["ex"][L_])}</th></tr>{body}</table></div>' if rows else f'<p class="mut">{esc(WS_T["mig_same"][L_])}</p>')
             + f'<form method="post" action="/workspace/save?lang={lang}" class="noprint"><input type="hidden" name="csrf" value="{esc_exact(csrf)}"><input type="hidden" name="company" value="{esc_exact(tkr)}">'
               f'<input type="hidden" name="a" value="{aj}"><input type="hidden" name="sid" value="{esc_exact(rec["scenario_id"])}"><input type="hidden" name="name" value="{esc_exact(rec["name"])}"><input type="hidden" name="contract" value="exact"><input type="hidden" name="base" value="{esc_exact(_latest_digest(desk, rec["scenario_id"]))}">'
               f'<button name="mode" value="version">{esc(WS_T["mig_save"][L_])}</button></form><p class="mut">{esc(WS_T["mig_note"][L_])}</p></section>')
    return "".join(o)


def _v_workspace(desk: Desk, lang, tkr, q, flash=None, csrf="", exact=True) -> bytes:
    require_scenario_versions(desk, q)                  # R03-39 W06: also when a refused save re-renders this page
    case = desk.case(tkr)
    if case is None:
        return shell(lang, f"{tkr} — {t('workspace', lang)}", "workspace", f"<p>{esc(t('nocase', lang))}</p>", q, tkr)
    g = lambda k: (q.get(k, [""])[0] or "").strip()
    sid, ver, cmp_sid, cmp_ver = g("sid"), g("v"), g("compare"), g("cv")
    rec = reopen = None
    try:
        explicit = assumptions_from_query(case, q, lang)
    except DeltaRefusal as e:                           # malformed carried inputs: refused on the page, nothing computed from them
        explicit = {}; flash = (e.plain["fr" if lang == "fr" else "en"] if isinstance(e, ScenarioNumberRefusal)                         # R03-52 xj: plain sentence first
                                else refusal_line(e, lang) if lang == "fr" else tr_refusal(str(e), lang))          # R03-40 wb: French meaning by code
    if sid:
        try:
            reopen = desk.store.reopen(case, sid, int(ver) if ver.isdecimal() else None); rec = reopen["record"]
        except DeltaRefusal as e:                       # R03-39 W02: a saved scenario that cannot be reopened is never shown as the default calculator
            back = f'<p><a href="{esc(href("/workspace", lang, {"company": tkr}))}">{esc(t("workspace", lang))}</a> · <a href="{esc(href("/review/scenarios", lang, {}))}">{esc(UR["list"]["fr" if lang == "fr" else "en"])}</a></p>'
            return refused(shell(lang, f"{tkr} — {t('workspace', lang)}", "workspace", refusal_html(e, lang) + back, q, tkr, flash), e)
    why = (reopen or {}).get("limitation") or w.scale_problem(case, typed=True)                        # R03-36: refused before any current figure is calculated or shown
    if why:
        return _v_units_refused(desk, case, lang, tkr, q, flash, reopen, why, csrf)
    a = explicit if (explicit or not rec) else rec["assumptions"]
    res, err = _run_or_refuse(case, a)
    if err:
        flash = tr_refusal(err, lang); a = rec["assumptions"] if rec else {}; res = w.run(case, a)
    if cmp_sid:
        try:
            ro_ = desk.store.reopen(case, cmp_sid, int(cmp_ver) if cmp_ver.isdecimal() else None); w.require_current(case, ro_["record"]); before = ro_["result"]; blabel = desk.store.get(cmp_sid)["name"]
        except DeltaRefusal as e:
            if e.code == "SCENARIO_UNITS":
                flash = units_text(e, lang); cmp_sid = ""
            before = w.run(case, {}); blabel = t("default", lang)
    elif rec:
        before = reopen["result"]; blabel = f'{rec["name"]} — {t("saved_version", lang)} {rec["version"]}'
    else:
        before = w.run(case, {}); blabel = t("default", lang)
    state = dict(query_from_assumptions(case, a), company=tkr, **({"sid": sid} if sid else {}), **({"compare": cmp_sid} if cmp_sid else {}))
    out = [f'<p class="banner">{esc(L(case.get("status", {}), lang))}. {esc(L(case["cash"].get("convention", {}), lang)) if case.get("cash") else ""}</p>']
    out.append(_scenario_contract_html(desk, case, rec, lang, tkr, csrf, exact, g("mu")))           # R03-34 W01: the page's calculation contract (and the migration preview)
    if rec:
        out.append(f'<p><b>{esc(rec["name"])}</b> — v{rec["version"]} · {esc(rec["saved_at"])} · <span class="tag">{esc(t(reopen["status"], lang))}</span></p>')
    out.insert(0, decision_html(desk.brief(tkr), lang, live_consequence(res, rec["name"] if (rec and not explicit) else t("ds_unsaved", lang), lang)))
    out.insert(1, provenance_line(case, res, rec if not explicit else None, lang))
    out.append(_compare(before, res, blabel, lang))                    # result first: what changed against the reference
    if cmp_sid and case.get("attribution"):
        try:
            cr_ = desk.store.get(cmp_sid, int(cmp_ver) if cmp_ver.isdecimal() else None); four_base, four_name = cr_["assumptions"], cr_["name"]      # R03-38: the compared version
        except DeltaRefusal:
            four_base, four_name = a, None
    else:
        four_base, four_name = a, None
    out.append(attribution_html(case, four_base, lang, four_name))
    out.append(_accounts_html(case, res, lang))
    out.append(_waterfall(res, lang, case))
    out.append(_issue_html(case, lang)); out.append(_components_html(case, lang)); out.append(_cifr_evidence_html(case, lang))
    out.append(_interest_html(case, lang)); out.append(_bridge_html(case, lang)); out.append(_contract_html(case, lang)); out.append(_coverage_html(case, lang)); out.append(_reconciliation_html(case, lang))
    out.append(_form(case, a, lang, tkr, sid, cmp_sid))
    out.append(_timeline(case, res, lang)); out.append(_shares(case, res, lang)); out.append(_settlement(res, lang)); out.append(_sens(desk, case, a, q, lang, tkr, state))
    out.append(f'<p><a href="{esc(href("/workspace/export", lang, state))}">{esc(t("download_wb", lang))}</a> · <a href="{esc(href("/print", lang, state))}">{esc(t("print_sel", lang))}</a>'
               + (f' · <a href="{esc(href("/workspace/package", lang, {"company": tkr, "sid": rec["scenario_id"], "v": rec["version"]}))}">{"Dossier de ce scénario (recalculable hors ligne)" if lang == "fr" else "Package of this saved scenario (can be recalculated offline)"}</a>' if rec and not explicit and reopen["status"] == "REPRODUCED" else "") + "</p>")
    out.append(_saved(desk, case, a, lang, tkr, sid, csrf))
    out.append(_input_status(case, lang))
    if case.get("cash"):
        out.append(_reported_cash(case, lang))
    return shell(lang, f"{tkr} — {t('workspace', lang)}", "workspace", "".join(out), state, tkr, flash)


def _form(case, a, lang, tkr, sid, cmp_sid) -> str:
    years = [p["key"] for p in case["periods"]]; choices = case.get("window_choices", case["window_years"])
    win = a.get("window_start") or case["window_years"][0]
    span = choices[choices.index(win): choices.index(win) + 3] if win in choices else case["window_years"]
    f = [f'<form method="get" action="/workspace" class="noprint"><input type="hidden" name="lang" value="{lang}"><input type="hidden" name="company" value="{esc_exact(tkr)}">']
    if sid:
        f.append(f'<input type="hidden" name="sid" value="{esc_exact(sid)}">')
    if cmp_sid:
        f.append(f'<input type="hidden" name="compare" value="{esc_exact(cmp_sid)}">')
    carried = query_from_assumptions(case, a).get("ax")
    if carried:
        f.append(f'<input type="hidden" name="ax" value="{esc_exact(carried)}">')
    f.append(f'<fieldset><legend>{esc(t("waterfall", lang))}</legend><div class="grid">')
    if case.get("schedule_variants"):
        sv = a.get("schedule_variant") or case.get("default_schedule_variant") or ""
        f.append(f'<label class="wide">{esc(t("sched_variant", lang))}<select name="sv">' + "".join(f'<option value="{esc_exact(k)}"{" selected" if k == sv else ""}>{esc(L(v["label"], lang))}</option>' for k, v in case["schedule_variants"].items()) + "</select></label>")
    if len(choices) > 3:
        f.append(f'<label>{esc(t("window", lang))}<select name="ws">' + "".join(f'<option{" selected" if y == win else ""}>{esc(y)}</option>' for y in choices[:len(choices) - 2]) + "</select></label>")
    if any(len(v) > 1 for v in case["interest"]["by_period"].values()):
        ic = a.get("interest_case") or case.get("default_interest_case") or "reference"; labs = case.get("interest_case_labels") or {}
        present = [k for k in w.INTEREST_CASES if any(v.get(k) is not None for v in case["interest"]["by_period"].values())]
        f.append(f'<label>{esc(t("icase", lang))}<select name="ic">' + "".join(f'<option value="{k}"{" selected" if k == ic else ""}>{esc(L(labs[k], lang) if k in labs else t(k, lang))}</option>' for k in present) + "</select></label>")
    for y in span:
        for slot, pre, lab in (("operating_cash", "oc_", "oc"), ("capex", "cx_", "capex")):
            v = (a.get(slot) or {}).get(y, "")
            f.append(f'<label>{esc(t(lab, lang))} {esc(y)} <span class="mut">({esc(t("your", lang))})</span><input name="{pre}{esc(y)}" value="{esc_exact(v)}" inputmode="decimal" autocomplete="off"></label>')
    if case.get("accounts") and any(x["kind"] in ("project", "debt_service") for x in case["accounts"]):
        for y in span:
            for slot, pre, lab in (("eligible_project_capex", "el_", "elig"), ("project_release", "rl_", "rel"), ("debt_service_release", "dr_", "dsrel")):
                if (lab != "dsrel" and any(x["kind"] == "project" for x in case["accounts"])) or (lab == "dsrel" and any(x["kind"] == "debt_service" for x in case["accounts"])):
                    v = (a.get(slot) or {}).get(y, "")
                    f.append(f'<label>{esc(t(lab, lang))} {esc(y)} <span class="mut">({esc(t("hyp", lang))})</span><input name="{pre}{esc(y)}" value="{esc_exact(v)}" inputmode="decimal" placeholder="0"></label>')
    for k, lab in (("opening_usable_cash", "opencash"), ("target_per_share", "target")):
        f.append(f'<label>{esc(t(lab, lang))}<input name="{"open" if k == "opening_usable_cash" else "target"}" value="{esc_exact(a.get(k) or "")}" inputmode="decimal"></label>')
    f.append("</div></fieldset>")
    conv = [o for o in case["obligations"] if o["kind"] == "convertible"]
    if conv:
        f.append(f'<fieldset><legend>{esc(t("settlement", lang))}</legend>')
        for o in conv:
            k = o["key"]; x = (a.get("issues") or {}).get(k, {})
            f.append(f'<div class="grid" role="group" aria-label="{esc(L(o["label"], lang))}"><p><b>{esc(L(o["label"], lang))}</b><br><span class="mut">{esc(o.get("put_date") and ("put " + o["put_date"]) or "")} · {esc(o["maturity"])}</span></p>')
            if o.get("put_date"):
                f.append(f'<label>{esc(t("put", lang))}<input name="put_{k}" value="{esc_exact(x.get("put_fraction", ""))}" inputmode="decimal" placeholder="0"></label>')
            f.append(f'<label>{esc(t("conv", lang))}<input name="conv_{k}" value="{esc_exact(x.get("convert_fraction", ""))}" inputmode="decimal" placeholder="0"></label>'
                     f'<label>{esc(t("settle", lang))}<input name="settle_{k}" value="{esc_exact(x.get("share_settled_fraction", ""))}" inputmode="decimal" placeholder="1"></label>'
                     f'<label>{esc(t("cyear", lang))}<input name="cy_{k}" value="{esc_exact(x.get("conversion_year", ""))}" inputmode="numeric" placeholder="{esc(o.get("conversion_year") or o["maturity"][:4])}"></label></div>')
        if any(o.get("option_principal") for o in conv):
            f.append(f'<label><input type="checkbox" name="opt" value="1"{" checked" if a.get("option_exercised") else ""}> {esc(t("option", lang))}</label>')
        f.append(f'<label>{esc(t("price", lang))}<input name="price" value="{esc_exact(a.get("share_price") or "")}" inputmode="decimal"></label></fieldset>')
    f.append(f'<button>{esc(t("run", lang))}</button></form>')
    return "".join(f)


def live_consequence(res, name, lang) -> str:
    """The consequence of the scenario actually on screen, computed from its result (not the brief's fixed sentence)."""
    y = res["window"][-1]; acc = res.get("accounts")
    if acc and "close" not in acc["by_year"].get(y, {}):
        return t("ds_live_noopen", lang).format(name=name)
    if acc:
        r = acc["by_year"][y]; ops, tot = r["close"][next(k for k, v in acc["kinds"].items() if v == "unrestricted")], r["consolidated_close"]
        g = acc.get("first_unrestricted_gap")
    else:
        ops = res["waterfall"][y].get("closing_usable_cash"); tot = None
        if ops is None:
            return t("ds_live_noopen", lang).format(name=name)
        g = next((p for p in res["window"] if w.num(res["waterfall"][p]["closing_usable_cash"]) < 0), None)
    if res.get("schedule_variant"):
        name = f'{name} [{L(res["schedule_variant"]["label"], lang).split(" — ")[0].split(" (")[0]}]'
    neg = lambda v: num(v, lang) + (f' ({t("fin_req", lang)})' if w.num(v) < 0 else "")          # a negative balance is a financing requirement, never money held
    out = t("ds_live", lang).format(name=name, y=y, ops=neg(ops), tot=neg(tot) if tot is not None else "—")
    out += " " + (t("ds_live_gap", lang).format(g=g) if g else t("ds_live_nogap", lang))
    if acc and acc["by_year"][y].get("hidden_shortfall"):
        out += " " + t("ds_live_hidden", lang)
    return out


def decision_html(b, lang, live=None) -> str:
    """The opening view answers five questions in order: what changed since the previous brief (and when that evidence
    was available), which obligation or cash calculation changed, the consequence under the selected assumptions, the
    uncertainty most able to change it, and the next filing or contract to check. Facts, derived figures, hypothetical
    inputs and unresolved conflicts are listed apart; identifiers stay in an expandable section."""
    ds = (b or {}).get("decision_summary")
    if not ds:                                          # no brief: the selected scenario's consequence is still stated first
        return (f'<section class="banner" aria-labelledby="h-ds"><h2 id="h-ds">{esc(t("ds_conseq", lang))}</h2><p data-live="1">{esc(live)}</p></section>') if live else ""
    def dd(lab, k):
        return f'<dt><b>{esc(t(lab, lang))}</b></dt><dd>{esc(L(ds[k], lang))}</dd>' if ds.get(k) else ""
    body = dd("question", "question") + dd("ds_since", "since_previous") + dd("ds_change", "material_change") + dd("ds_rows", "affected_rows")
    if live:
        body += f'<dt><b>{esc(t("ds_conseq", lang))}</b></dt><dd data-live="1">{esc(live)}</dd>'
    body += dd("ds_uncert", "top_uncertainty") + dd("ds_next", "next_source")
    if ds.get("consequence"):
        body += f'<dt><b>{esc(t("ds_ref", lang))}</b></dt><dd class="mut">{esc(L(ds["consequence"], lang))}</dd>'
    kinds = ds.get("kinds") or {}
    if kinds:
        body += "</dl><div class=\"grid kinds\">" + "".join(f'<div><h3>{esc(t("kind_" + k, lang))}</h3><ul>' + "".join(f"<li>{esc(L(x, lang))}</li>" for x in kinds.get(k, [])) + "</ul></div>" for k in ("fact", "derived", "hypothetical", "conflict") if kinds.get(k)) + "</div><dl>"
    if ds.get("ids"):
        body += f'</dl><details><summary>{esc(t("ds_ids", lang))}</summary><ul class="mut">' + "".join(f"<li>{esc(L(x, lang))}</li>" for x in ds["ids"]) + "</ul></details><dl>"
    return '<section class="banner" aria-labelledby="h-ds"><h2 id="h-ds">' + esc(t("ds_title", lang)) + "</h2><dl>" + body + "</dl></section>"


def _contract_html(case, lang) -> str:
    cv = case.get("contract_view")
    if not cv:
        return ""
    per = list(cv["management_schedule"])
    rows = [[esc(t("mgmt_sched", lang))] + [esc(num(cv["management_schedule"][p], lang)) for p in per]]
    for k, s_ in cv["scenarios"].items():
        rows.append([esc(s_["label"])] + [esc(num(s_["by_period"][p], lang)) + f'<br><span class="mut">{esc(num(s_["difference_vs_management"][p], lang))}</span>' for p in per])
    terms = "".join(f'<tr><th scope="row">{esc(r["instrument"])}<br><span class="mut">{esc(r["clause"])}</span></th><td>{esc(r["permitted_use_or_term"])}</td><td>{esc(r["contractual_condition"])}</td><td>{esc(r["evidence_condition_satisfied"])}</td><td>{esc(r["model_consequence"])}</td><td><a href="{esc(safe_href(r["url"]))}" rel="noreferrer">source</a> <span class="mut">{esc(r["amendment_precedence"])}</span></td></tr>' for r in cv["terms"])
    return (f'<section><h2>{esc(t("contract_view", lang))}</h2><p class="mut">{esc(t("contract_note", lang))}</p>' + table(t("contract_view", lang), [t("item", lang)] + per, rows) +
            f'<details><summary>{esc(t("terms_table", lang))}</summary><div class="tw"><table><thead><tr><th>{esc(t("item", lang))}</th><th>{esc(t("t_use", lang))}</th><th>{esc(t("t_cond", lang))}</th><th>{esc(t("t_sat", lang))}</th><th>{esc(t("t_cons", lang))}</th><th>source</th></tr></thead><tbody>{terms}</tbody></table></div><p class="mut">{esc(t("terms_lang", lang))}</p></details></section>')


def _coverage_html(case, lang) -> str:
    cv = case.get("coverage")
    if not cv:
        return ""
    if cv.get("schema") != "coverage/2":
        rows = [[esc(r["facility"]), esc(num(r["principal_20260630"], lang, 0)), f'<span class="tag">{esc(r["status"])}</span>', esc(r["basis"])] for r in cv["rows"]]
        return (f'<section><h2>{esc(t("coverage", lang))}</h2><p>{esc(t("coverage_line", lang).format(src=num(cv["sourced_schedule"], lang, 0), tot=num(cv["denominator"], lang, 0), pct=num(D(cv["share_sourced"]) * 100, lang, 1)))}</p>'
                + table(t("coverage", lang), [t("item", lang), ul("$m", lang), t("status", lang), "basis"], rows, numeric_from=1) + f'<p class="mut">{esc(cv["after_30_jun"])} · {esc(cv["interest_note"])}</p></section>')
    rows = [[esc(r["facility"]) + (f' · <a href="{esc(safe_href(r["url"]))}" rel="noreferrer">source</a>' if r.get("url") else ""), esc(num(r["amount"], lang, 0)), esc(r["recourse"]),
             f'<span class="tag">{esc(r["dates"])}</span>', esc(r["interest"]), esc(r["amortization"])] for r in cv["rows"]]
    rc = cv["reconstruction"]; mv = "".join(f'<li>{esc(m["date"])} — {esc(m["what"])}: {esc(num(m["amount"], lang, 0) if m["amount"] else t("unknown", lang))} <span class="tag">{esc(m["status"])}</span></li>' for m in rc["movements"])
    return (f'<section><h2>{esc(t("coverage", lang))}</h2>'
            f'<p><b>{esc(t("cov_reported", lang).format(d=cv["as_of"]))}</b> {esc(t("cov2_line", lang).format(c=num(cv["complete_dates"], lang, 0), i=num(cv["incomplete_dates"], lang, 0), u=num(cv["unquantified"], lang, 0), tot=num(cv["denominator"], lang, 0), pct=num(D(cv["share_complete"]) * 100, lang, 1)))}</p>'
            f'<p class="mut">{esc(cv["basis"])}. {esc(t("cov_excluded", lang))}{_frtypo.colon(lang)} ' + "; ".join(f'{esc(x["facility"])} {esc(num(x["amount"], lang, 0))} ({esc(x["effective"])})' for x in cv["excluded_later"]) + '</p>'
            f'<p><b>{esc(t("cov_recon", lang).format(d=rc["as_of"]))}</b> {esc(num(rc["start"]["amount"], lang, 0))} + … = {esc(num(rc["documented_total"], lang, 0))} — <b>{esc(rc["label"])}</b></p><ul>{mv}</ul>'
            f'<details><summary>{esc(t("cov_rows", lang))}</summary>' + table(t("coverage", lang), [t("item", lang), ul("$m", lang), "recourse", t("cov_dates", lang), t("interest_lbl", lang), t("amort", lang)], rows, numeric_from=1)
            + f'<p class="mut">{esc(t("cov_prev", lang))}{_frtypo.colon(lang)} {esc(cv["previous"]["audit"])}</p></details></section>')


def _bridge_html(case, lang) -> str:
    br = (case.get("interest") or {}).get("bridge_2027")
    if not br:
        return ""
    rows = [[esc(r["instrument"]) + (f' <span class="tag">{esc(t("conditional", lang))}</span>' if r.get("conditional") else ""), esc(r["date"]), esc(r["accrual_start"]), esc(r["days_30_360"]), esc(num(r["amount"], lang, 5))] for r in br["rows"]]
    if "known_component" in br:
        line = t("bridge2_line", lang).format(tot=num(br["total"], lang, 5), known=num(br["known_component"], lang, 5), cond=num(br["conditional_component"], lang, 5), alt=num(br["conditional_if_exchange_not_settled"], lang, 3), prev=num(br["previous_reported"], lang, 4))
        expl = br.get("explanation_fr") if lang == "fr" and br.get("explanation_fr") else br["explanation"]
    else:
        line = t("bridge_line", lang).format(tot=num(br["total"], lang, 5), old=num(br["older_series"], lang, 5), new=num(br["august_series"], lang, 5), prev=num(br["previous_reported"], lang, 5)); expl = br["explanation"]
    return (f'<section><h2>{esc(t("bridge27", lang))}</h2><p>{esc(line)}</p><p class="mut">{esc(expl)}</p><details><summary>{esc(t("by_payment", lang))}</summary>'
            + table(t("bridge27", lang), [t("item", lang), "date", "accrual start", "30/360 days", ul("$m", lang)], rows, numeric_from=3) + '</details></section>')


def _components_html(case, lang) -> str:
    cp = case.get("components")
    if not cp:
        return ""
    k, c_ = cp["known"], cp["conditional"]
    rows = [[esc(L(k["label"], lang)), esc(num(k["maturity_cash"], lang, 3)), esc(num(k["interest_2027"], lang, 3)), f'<span class="tag">{esc(t("known", lang))}</span>'],
            [esc(L(c_["label"], lang)), esc(num(c_["maturity_cash"], lang, 3)) + f'<br><span class="mut">{esc(t("if_not_settled", lang))}{_frtypo.colon(lang)} {esc(num(c_["if_not_settled"], lang, 3))}</span>',
             esc(num(c_["interest_2027"], lang, 3)) + f'<br><span class="mut">{esc(t("if_not_settled", lang))}{_frtypo.colon(lang)} {esc(num(c_["interest_2027_if_not_settled"], lang, 3))}</span>', f'<span class="tag">{esc(t("conditional", lang))}</span>']]
    unq = "".join(f"<li>{esc(L(x, lang))}</li>" for x in cp["unquantified"])
    return (f'<section><h2>{esc(t("components", lang))}</h2><p class="mut">{esc(t("components_note", lang))}</p>'
            + table(t("components", lang), [t("item", lang), t("maturity_cash", lang), t("interest27", lang), t("status", lang)], rows, numeric_from=1)
            + f'<p><b>{esc(t("unquantified", lang))}</b></p><ul>{unq}</ul></section>')


def _reconciliation_html(case, lang) -> str:
    rc = case.get("reconciliation")
    if not rc:
        return ""
    F = (("original_issued", "orig_issued"), ("original_converted_2025", "orig_conv"), ("original_remaining_20260630", "orig_0630"), ("original_exchanged_20260824_scheduled", "orig_exch"),
         ("original_remaining_after_exchange", "orig_left"), ("maturity_factor", "factor"), ("contractual_accreted_20260630", "accr_0630"), ("contractual_redemption_at_maturity_after_exchange", "redemption"),
         ("issuer_table_principal_outstanding_20260630", "issuer_col"), ("issuer_table_carrying_20260630", "carrying"), ("issuer_table_vs_contract_residual", "residual"), ("conversion_shares_capacity_after_exchange", "conv_cap"))
    ser = list(rc["series"])
    rows = [[esc(t(lab, lang))] + [esc(num(rc["series"][k][f], lang, 3)) for k in ser] for f, lab in F]
    tested = "".join(f'<li>{esc(x["reading"])}: {esc(num(x["original_remaining"], lang, 3))} — {esc(x["verdict"])}</li>' for x in rc["series"][ser[0]]["readings_tested"])
    ex = rc["exchange"]
    return (f'<section><h2>{esc(t("recon_title", lang))}</h2><p>{esc(t("recon_lead", lang))}</p>' + table(t("recon_title", lang), [t("item", lang)] + ser, rows, numeric_from=1)
            + f'<p class="flash">{esc(t("conflict", lang))}{_frtypo.colon(lang)} {esc(rc["conflict"]["statement"])} <b>{esc(rc["conflict"]["effect"])}</b>. {esc(t("missing_ev", lang))}{_frtypo.colon(lang)} {esc(rc["conflict"]["missing_evidence"])}</p>'
            + f'<p><b>{esc(t("exchange", lang))}{_frtypo.colon(lang)}</b> {esc(ex["status"])} — {esc(ex["settlement_date_rule"])}; {esc(ex["closing_observed"])}. {esc(t("missing_ev", lang))}{_frtypo.colon(lang)} {esc(ex["missing_evidence"])}</p>'
            + f'<details><summary>{esc(t("readings", lang))}</summary><ul>{tested}</ul></details></section>')


def _issue_html(case, lang) -> str:
    ni = case.get("new_issue")
    if not ni:
        return ""
    br = "".join(f'<tr><th scope="row">{esc(x["step"])}</th><td class="n">{esc(num(x["amount"], lang, 1)) if x.get("amount") else esc(x.get("status", ""))}</td></tr>' for x in ni["proceeds_bridge"])
    cv = ni["conversion"]
    return (f'<section><h2>{esc(t("new_issue", lang))}{_frtypo.colon(lang)} {esc(L(ni["label"], lang))}</h2><p>{esc(L(ni["changes"], lang))}</p>'
            f'<ul><li>{esc(t("coupon", lang))}{_frtypo.colon(lang)} {esc(ni["coupon"])} — 2027: {esc(num(ni["coupons_2027"], lang, 3))}</li>'
            f'<li>{esc(t("conversion", lang))} <span class="tag">{esc(t("conditional", lang))}</span>{_frtypo.colon(lang)} {esc(cv["rate_per_1000"])} / $1,000 ({esc(cv["price"])}) → {esc(cv["shares_if_all_converted"])}; {esc(cv["settlement"])}</li>'
            f'<li>{esc(t("capped_call", lang))}{_frtypo.colon(lang)} {esc(t("cost", lang))} {esc(num(ni["capped_call"]["cost"], lang, 1))}, cap ${esc(ni["capped_call"]["cap_price"])} — {esc(ni["capped_call"]["effect"])}</li></ul>'
            f'<div class="tw"><table><caption>{esc(t("proceeds_bridge", lang))}</caption><tbody>{br}</tbody></table></div><p class="mut"><a href="{esc(safe_href(ni["url"]))}" rel="noreferrer">8-K</a></p></section>')


def _cifr_evidence_html(case, lang) -> str:
    ce, rr = case.get("commencement_evidence"), case.get("result_reconciliation")
    if not ce and not rr:
        return ""
    out = [f'<section><h2>{esc(t("commence_title", lang))}</h2>']
    if ce:
        rows = []
        for k, lab in (("cipher_compute", "Cipher Compute (Barber Lake)"), ("black_pearl", "Black Pearl"), ("stingray", "Stingray")):
            x = ce[k]; le = x.get("latest_evidence")
            rows.append([esc(lab), f'<span class="tag">{esc(x["status"])}</span>', esc(x["trigger"]), (esc(le["date"]) + " — " + esc(le["text"]) + f' · <a href="{esc(safe_href(le["url"]))}" rel="noreferrer">source</a>') if le else esc(t("none_found", lang))])
        out.append(table(t("commence_title", lang), [t("item", lang), t("status", lang), t("trigger", lang), t("latest_ev", lang)], rows) + f'<p class="mut">{esc(ce["note"])} ({esc(t("reviewed_docs", lang).format(n=ce["documents_reviewed"]))})</p>')
    if rr:
        f1, f2 = rr["figures"]
        out.append(f'<details><summary>{esc(t("two_figures", lang).format(a=num(f1["value"], lang, 3), b=num(f2["value"], lang, 3)))}</summary><ul>'
                   + "".join(f'<li>{esc(num(f_["value"], lang, 3))}: {esc(f_["where"])} — {esc(f_["scenario_id"])}, case v{esc(f_["case_version"])} ({esc(f_["case_digest"][:12])}), interest {esc(f_["interest_case"])}</li>' for f_ in rr["figures"])
                   + f'<li>{esc(t("same", lang))}{_frtypo.colon(lang)} {esc(rr["same"])}</li><li>{esc(t("differs", lang))}{_frtypo.colon(lang)} {esc(rr["differs"])} = {esc(num(rr["difference"], lang, 6))}</li><li><span class="tag">{esc(rr["status"])}</span> {esc(rr["v5"])}</li></ul></details>')
    return "".join(out) + "</section>"


def provenance_line(case, res, rec, lang) -> str:
    """Every displayed result names its case version, source cutoff, scenario and schedule variant."""
    sv = res.get("schedule_variant")
    parts = [t("prov_case", lang).format(v=case.get("version", "?"), d=(case.get("case_digest") or w.digest(case))[:12], asof=case.get("as_of", "")),
             t("prov_scn", lang).format(n=rec["name"], v=rec["version"]) if rec else t("ds_unsaved", lang)]
    if sv:
        parts.append(L(sv["label"], lang))
    ic = res["assumptions"].get("interest_case"); labs = case.get("interest_case_labels") or {}
    parts.append(t("icase", lang) + _frtypo.colon(lang) + " " + (L(labs[ic], lang) if ic in labs else t(ic, lang)))
    parts.append(("Unité\u00a0: " if lang == "fr" else "Unit: ") + (unit_words(case.get("unit"), "fr" if lang == "fr" else "en") if case.get("unit") else "?"))   # R03-52 xj (R0352-XJ-NAMES-02): French unit words                        # R03-37 W07: the unit and the contract beside every result
    parts.append({"typed": "scenario/3", "exact": "scenario/2"}.get("typed" if res.get("dimensions") else "exact" if res.get("precision") == w.PRECISION_FULL else "", "scenario/1"))
    return f'<p class="mut" data-prov="1">{esc(" · ".join(parts))}</p>'


def _accounts_html(case, res, lang) -> str:
    acc = res.get("accounts")
    if not acc:
        return ""
    years = res["window"]; keys = list(acc["labels"]); rows = []
    def bal_cell(k, y):
        v = (acc["by_year"][y].get("close") or {}).get(k)
        if v is not None and acc["kinds"][k] == "unrestricted" and w.num(v) < 0:
            return cell(v, lang) + f'<br><span class="una">{esc(t("fin_req", lang))}</span>'
        return cell(v, lang)
    for k in keys:
        rows.append([f'<b>{esc(L(acc["labels"][k], lang))}</b>'] + [bal_cell(k, y) for y in years])
    kinds = set(acc["kinds"].values())
    for f, lab in (("project_funded_capex", "funded_capex_row"), ("capex_from_operations", "capex_ops_row"), ("debt_service_funded", "funded_ds_row"), ("unrestricted_gap", "gap_row"), ("reserved_not_available_elsewhere", "reserved_row")):
        if (f == "project_funded_capex" and "project" not in kinds) or (f == "debt_service_funded" and "debt_service" not in kinds) or (f == "capex_from_operations" and "project" not in kinds):
            continue                                                  # rows only for account kinds this company has
        rows.append([esc(t(lab, lang))] + [cell(acc["by_year"][y].get(f), lang) for y in years])
    first = acc["first_unrestricted_gap"]
    head = f'<section><h2>{esc(t("funding", lang))}</h2><p class="banner">{esc(t("funding_note", lang))}</p>'
    if any(acc["by_year"][y].get("hidden_shortfall") for y in years):
        head += f'<p class="flash" role="alert">{esc(t("hidden_shortfall", lang))}</p>'
    gap = f'<p><b>{esc(t("first_gap", lang))}{_frtypo.colon(lang)}</b> {esc(first or t("none_in_window", lang))} <span class="mut">({esc(t("year_res", lang))})</span></p>'
    det = "".join(f'<li><b>{esc(L(x["label"], lang))}</b> — {esc(L(x.get("uses", {}), lang))}; {esc(t("opening_lbl", lang))} {esc(num(x["opening"]["value"], lang))} ({esc(x["opening"].get("date", ""))}; {esc(L(x["opening"].get("carry", {}), lang) or acc["opening_status"].get(x["key"], ""))})'
                  + (f' · <a href="{esc(safe_href(x["opening"]["evidence"]["url"]))}" rel="noreferrer">source</a>' if x["opening"].get("evidence") else "") + f' <span class="mut">[{esc(x["key"])}]</span></li>' for x in case["accounts"])
    return head + table(t("funding", lang), [t("item", lang)] + years, rows) + gap + f'<details><summary>{esc(t("acct_detail", lang))}</summary><ul>{det}</ul></details></section>'


def _interest_html(case, lang) -> str:
    sch = (case.get("interest") or {}).get("schedule")
    if not sch:
        return ""
    yrs = sorted({r["year"] for r in sch["reconciliation"]}); rows = []
    for inst in dict.fromkeys(r["instrument"] for r in sch["reconciliation"]):
        rr = {r["year"]: r for r in sch["reconciliation"] if r["instrument"] == inst}; lab = next(iter(rr.values())).get("instrument_fr") if lang == "fr" else inst
        rows.append([esc(lab or inst)] + [f'{esc(num(rr[y]["flat"], lang))}<br><span class="mut">{esc(num(rr[y]["low"], lang))}–{esc(num(rr[y]["high"], lang))}</span>' for y in yrs])
    rows.append([f'<b>{esc(t("total", lang))}</b>'] + [f'<b>{esc(num(sch["flat_total"], lang))}</b><br><span class="mut">{esc(num(sch["low"][y], lang))}–{esc(num(sch["high"][y], lang))}</span>' for y in yrs])
    return (f'<section><h2>{esc(t("interest_cmp", lang))}</h2><p class="mut">{esc(L(sch["note"], lang))}</p>' + table(t("interest_cmp", lang), [t("item", lang)] + yrs, rows) + "</section>")


def _waterfall(res, lang, case=None) -> str:
    years = res["window"]; wf = res["waterfall"]
    rows = []
    for k in ("operating_cash_before_interest", "capex", "cash_interest", "principal", "cash_after_obligations", "shares_period_end", "per_share", "closing_usable_cash"):
        n = 4 if k == "per_share" else 3
        rows.append([esc(ul(ROW[k][0 if lang == "en" else 1]))] + [cell(wf[y].get(k), lang, n, wf[y]["missing"] if k in ("cash_after_obligations", "per_share") else (wf[y].get("closing_missing") if k == "closing_usable_cash" else None)) for y in years])
    if any("hurdle_operating_cash" in wf[y] for y in years):
        rows.append([esc(t("hurdle", lang))] + [cell(wf[y].get("hurdle_operating_cash"), lang) for y in years])
        rows.append([esc(t("gap", lang))] + [cell(wf[y].get("hurdle_gap"), lang) for y in years])
    if any("funding_gap_vs_minimum" in wf[y] for y in years):
        rows.append(["funding gap vs minimum"] + [cell(wf[y].get("funding_gap_vs_minimum"), lang) for y in years])
    ib = (case or {}).get("interest") or {}
    basis = (t(res["assumptions"]["interest_case"], lang) + " — " + (ib.get("basis_fr") if lang == "fr" and ib.get("basis_fr") else ib.get("basis", ""))) if ib else "; ".join(sorted({wf[y]["cash_interest_basis"] for y in years}))
    neg = [y for y in years if wf[y].get("closing_usable_cash") is not None and w.num(wf[y]["closing_usable_cash"]) < 0]
    if neg:
        basis = t("gap_note", lang).format(years=", ".join(neg)) + " " + basis
    pp = res["cash_principal_by_period"]; ib = res["interest_by_period"]
    prin = table(t("prin_all", lang), [t("item", lang)] + list(pp), [[esc(t("prin_row", lang))] + [esc(num(v, lang)) for v in pp.values()],
                                                                    [esc(t("int_row", lang))] + [cell(ib[k]["value"], lang) for k in pp]])
    return f'<section><h2>{esc(t("waterfall", lang))}</h2>' + table(t("waterfall", lang), [t("item", lang)] + years, rows) + f'<p class="mut">{esc(basis)}</p>' + prin + "</section>"


def _compare(before, after, blabel, lang) -> str:
    rows = [r for r in w.compare(before, after) if r["changed"]]
    if not rows:
        return f'<section><h2>{esc(t("compare", lang))}</h2><p class="mut">{esc(t("vs", lang))}{_frtypo.colon(lang)} {esc(blabel)} — {esc(t("nothing", lang))}</p></section>'
    body = [[esc(grp(r["group"], lang)) + " · " + esc(ul(ROW.get(r["item"], (r["item"], r["item"]))[0 if lang == "en" else 1])), cell(r["before"], lang, 4), cell(r["after"], lang, 4),
             f'<span class="chg">{cell(r["change"], lang, 4)}</span>' if r["change"] else ""] for r in rows]
    return f'<section><h2>{esc(t("compare", lang))}</h2><p class="mut">{esc(t("vs", lang))}{_frtypo.colon(lang)} {esc(blabel)}</p>' + table(t("compare", lang), [t("item", lang), t("before", lang), t("after", lang), t("change", lang)], body) + "</section>"


METRIC = {"cash_after_obligations": ("cash after obligations", "trésorerie après obligations"), "closing_usable_cash": ("closing cash available for operations", "trésorerie de clôture disponible pour l'exploitation"),
          "cash_principal_by_period": ("principal due", "principal dû"), "conditional_shares_remaining": ("conditional conversion shares still possible (m)", "actions de conversion encore possibles (M)")}


def metric_label(path, lang):
    parts = path.split("."); i = 0 if lang == "en" else 1
    if parts[0] == "waterfall":
        return f"{parts[1]} {METRIC[parts[2]][i]}"
    if parts[0] == "cash_principal_by_period":
        lab = parts[1] if parts[1] != "2031+" else ("2031 and later" if lang == "en" else "2031 et après")
        return f"{lab} {METRIC['cash_principal_by_period'][i]}"
    return ul(METRIC.get(parts[-1], (path, path))[i])


def case_names(cfg, lang):
    c = cfg["capex_add"]; y = cfg["capex_period"]
    if lang == "fr":
        return {"A": "A — obligations 2032 conservées ; investissements saisis", "B": "B — A + put de toutes les obligations 2032 le 1er nov. 2030 (100 % du principal)",
                "C": ul(f"C — A + {c} M$ d'investissements en {y}"), "D": "D — B et C ensemble"}
    return {"A": "A — 2032 notes held; capex as entered", "B": "B — A + put of all 2032 notes on 1 Nov 2030 (100% of principal)", "C": f"C — A + ${c}m capex in {y}" if _CASE_UNIT.get() is None else f"C — A + {c} {_CASE_UNIT.get()[0][0]} capex in {y}", "D": "D — B and C together"}


def attribution_html(case, a, lang, base_name=None) -> str:
    """`a` is the BASE of the four cases: the compared (reference) scenario when one is selected, otherwise the scenario
    on screen. Using a scenario that already contains a case's change as the base would shift every level."""
    cfg = case.get("attribution")
    if not cfg:
        return ""
    head = f'<section><h2>{esc(L(cfg.get("label", {}), lang) or t("four", lang))}</h2>'
    try:
        r = w.four_cases(case, a)
    except DeltaRefusal as e:
        return head + f'<p class="mut">{esc(t("four_needs", lang))} ({esc(e)})</p></section>'
    names = case_names(cfg, lang)
    out = [head, f'<p class="mut">{esc(t("four_base", lang))}{_frtypo.colon(lang)} <b>{esc(base_name or t("four_base_screen", lang))}</b></p>', '<ul class="c">' + "".join(f"<li><b>{esc(n)}</b></li>" for n in names.values()) + "</ul>", f'<p class="banner">{esc(t("demo_inputs", lang))}</p>']
    rows = [[esc(metric_label(x["metric"], lang))] + [cell(x[k], lang) for k in ("A", "B", "C", "D")] + [cell(x[k], lang) for k in ("effect_put", "effect_capex", "combined", "interaction")] for x in r["rows"]]
    out.append(table(t("four", lang), [t("item", lang), "A", "B", "C", "D", t("eff_put", lang), t("eff_capex", lang), "D − A", t("interaction", lang)], rows))
    cl = next(x for x in r["rows"] if x["metric"] == f"waterfall.{cfg['put_period']}.closing_usable_cash")
    if cl["combined"] is not None:
        out.append(f'<p>{esc(t("reconcile", lang).format(y=cfg["put_period"], a=num(cl["A"], lang), d=num(cl["D"], lang), comb=num(cl["combined"], lang), put=num(cl["effect_put"], lang), cap=num(cl["effect_capex"], lang), inter=num(cl["interaction"], lang)))}</p>')
    out.append(f'<p class="mut">{esc(t("interaction_note", lang))}</p></section>')
    return "".join(out)


def _timeline(case, res, lang) -> str:
    pk = [p for p in case["periods"]]; rows = []
    for tl in res["timeline"]:
        cells = []
        for p in pk:
            e = tl["periods"][p["key"]]; ev = [f'{t(f, lang) if f in ("scheduled", "matured", "converted_shares", "converted_cash") else f} {num(v, lang)}' for f, v in e.items() if f not in ("opening", "closing") and w.num(v) != 0]
            cells.append(f'{esc(num(e["opening"], lang))} → <b>{esc(num(e["closing"], lang))}</b>' + (f'<br><span class="mut">{esc("; ".join(ev))}</span>' if ev else ""))
        ob_ = next((o for o in case["obligations"] if o["key"] == tl["key"]), {}); bas = ob_.get("basis_fr") if lang == "fr" and ob_.get("basis_fr") else tl.get("basis", "")
        rows.append([esc(L(tl["label"], lang)) + (f'<br><span class="mut">{esc(bas)}</span>' if bas else "")] + cells)
    out = f'<section><h2>{esc(t("timeline", lang))}</h2>' + table(t("timeline", lang), [t("item", lang)] + [L(p.get("label") or p["key"], lang) for p in pk], rows)
    tx = case.get("transactions") or []
    if tx:
        trs = []
        for x in tx:
            st = "; ".join(f'{s_["state"]}: {s_["date"] or "—"}' + (f' ({s_.get("note_fr") if lang == "fr" and s_.get("note_fr") else s_["note"]})' if s_.get("note") else "") for s_ in x["states"])
            trs.append([esc(L(x["label"], lang)), esc(st)])
        out += table(t("transactions", lang), [t("item", lang), t("status", lang)], trs, numeric_from=9)
    lo = case.get("long_obligations") or []
    if lo:
        out += f'<h3>{esc(t("long", lang))}</h3><ul>' + "".join(f'<li><b>{esc(L(x["label"], lang))}</b>: {esc(L(x.get("note") or "", lang))}</li>' for x in lo) + "</ul>"
    return out + "</section>"


def _shares(case, res, lang) -> str:
    sb = res["shares"]; rows = []
    for o in sb["observations"]:
        rows.append([esc(o["date"]), esc(L(o["what"], lang)), esc(o["value"] if o["value"] is not None else t("unavailable", lang))])
    obs = table(t("obs", lang), ["date", t("item", lang), ul("m", lang)], rows, numeric_from=2) if rows else ""
    br = [[esc(t("baseline", lang)), esc(num(sb["baseline"]["value"], lang)), esc(L(sb["baseline"]["definition"], lang))]]
    for k in ("conversion_shares", "capped_call_offset", "new_shares_net", "after_all_events"):
        br.append([esc(ul(ROW[k][0 if lang == "en" else 1])), esc(num(sb[k], lang)), ""])
    dfn = {"increase_over_old_count": ("new shares ÷ baseline shares (how much the count grows)", "actions nouvelles ÷ actions de base (croissance du nombre)"),
           "ownership_given_up_by_existing_holders": ("new shares ÷ (baseline + new shares) (fraction of the company existing holders no longer own)", "actions nouvelles ÷ (base + actions nouvelles) (part de la société que les actionnaires existants ne détiennent plus)")}
    br.append([esc(t("inc", lang)), esc(pct(sb["increase_over_old_count"], lang)), esc(dfn["increase_over_old_count"][0 if lang == "en" else 1])])
    br.append([esc(t("own", lang)), esc(pct(sb["ownership_given_up_by_existing_holders"], lang)), esc(dfn["ownership_given_up_by_existing_holders"][0 if lang == "en" else 1])])
    return f'<section><h2>{esc(t("shares", lang))}</h2>{obs}' + table(t("shares", lang), [t("item", lang), ul("m", lang), ""], br, numeric_from=1) + "</section>"


def _settlement(res, lang) -> str:
    if not res["settlement"]:
        return ""
    rows = []
    for s_ in res["settlement"]:
        def part(x):
            if x.get("status") == w.UNAVAILABLE:
                return cell(None, lang, missing=x["missing"])
            return f'{esc(num(x["cash"], lang))} / {esc(num(x["shares"], lang))}'
        rows.append([esc(L(s_["label"], lang)) + f'<br><span class="mut">{esc(t("conv_price", lang))} {esc(num(s_["conversion_price"], lang, 2))}' + (f' · cap {esc(s_["capped_call_cap"])}' if s_.get("capped_call_cap") else "") + "</span>",
                     esc(num(s_["principal_if_all_converted"], lang)), part(s_["physical"]), part(s_["cash"]), part(s_["combination"])])
    head = [t("issue", lang), "principal", f'{t("physical", lang)}{_frtypo.colon(lang)} {t("cashout", lang)} / {t("newshares", lang)}', f'{t("cash", lang)}{_frtypo.colon(lang)} {t("cashout", lang)} / {t("newshares", lang)}', t("combination", lang)]
    return f'<section><h2>{esc(t("settlement", lang))}</h2>' + table(t("settlement", lang), head, rows) + "</section>"


def _sens_vars(case, a, res):
    years = res["window"]
    xs = [f"capex.{y}" for y in years] + [f"operating_cash.{y}" for y in years] + ["share_price"]
    for o in case["obligations"]:
        if o["kind"] == "convertible":
            xs += ([f"issues.{o['key']}.put_fraction"] if o.get("put_date") else []) + [f"issues.{o['key']}.convert_fraction"]
    outs = [f"waterfall.{y}.cash_after_obligations" for y in years] + [f"waterfall.{y}.per_share" for y in years] + ["shares.after_all_events"] + [f"cash_principal_by_period.{p['key']}" for p in case["periods"]]
    return xs, outs


_SENS_PRINCIPAL = ("Cash principal paid", "Principal payé en trésorerie")


def sens_label(path, case, lang) -> str:
    """R03-52 xj (R0352-XJ-NAMES-01): the customer label of a sensitivity variable or result ('operating_cash.2027' -> 'Operating cash before
    interest 2027'); the path stays the form value and the engine's key. An unknown path is shown as it is."""
    i = 1 if lang == "fr" else 0; p = str(path).split(".")
    short = lambda k: t(k, lang).split(" (")[0]
    try:
        if p[0] in ("capex", "operating_cash") and len(p) == 2:
            return f'{short("capex" if p[0] == "capex" else "oc")} {p[1]}'
        if p == ["share_price"]:
            return short("price")
        if p[0] == "issues" and len(p) == 3:
            o = next((o for o in case["obligations"] if o["key"] == p[1]), None)
            return f'{L(o["label"], lang) if o else p[1]} — {short("put" if p[2] == "put_fraction" else "conv")}'
        if p[0] == "waterfall" and len(p) == 3 and p[2] in ROW:
            return f'{ROW[p[2]][i].lstrip("=− ").strip()} {p[1]}'
        if p == ["shares", "after_all_events"]:
            return ROW["after_all_events"][i]
        if p[0] == "cash_principal_by_period" and len(p) == 2:
            return f"{_SENS_PRINCIPAL[i]} {p[1]}"
    except (KeyError, IndexError, TypeError):
        pass
    return str(path)


def _sens_label(path, case, lang) -> str:
    """sens_label without a unit in parentheses ('(m)', '($)'): the case states its own unit (R03-36 matched-scale pages)."""
    return re.sub(r" \((?:m|M|\$)\)", "", sens_label(path, case, lang))


def _sens(desk, case, a, q, lang, tkr, state) -> str:
    res = w.run(case, a); xs, outs = _sens_vars(case, a, res)
    g = lambda k, d="": (q.get(k, [d])[0] or d).strip()
    sx = g("sx", xs[len(res["window"]) - 1]); sy = g("sy", next((x for x in xs if x.endswith("put_fraction")), xs[-1])); so = g("so", outs[len(res["window"]) - 1])
    sxv, syv = g("sxv"), g("syv")
    form = [f'<form method="get" action="/workspace" class="noprint">'] + [f'<input type="hidden" name="{esc(k)}" value="{esc_exact(v)}">' for k, v in state.items() if k not in ("sx", "sy", "sxv", "syv", "so")] + [f'<input type="hidden" name="lang" value="{lang}"><div class="grid">']
    for nm, cur, lab in (("sx", sx, "grid_x"), ("sy", sy, "grid_y")):
        form.append(f'<label>{esc(t(lab, lang))}<select name="{nm}">' + "".join(f'<option value="{esc_exact(x)}"{" selected" if x == cur else ""}>{esc(_sens_label(x, case, lang))}</option>' for x in xs) + "</select></label>")
        form.append(f'<label>{esc(t("values", lang))}<input name="{nm}v" value="{esc_exact(sxv if nm == "sx" else syv)}" placeholder="e.g. 0, 0.5, 1"></label>')
    form.append(f'<label>{esc(t("output", lang))}<select name="so">' + "".join(f'<option value="{esc_exact(x)}"{" selected" if x == so else ""}>{esc(_sens_label(x, case, lang))}</option>' for x in outs) + f'</select></label></div><button class="sec">{esc(t("build_grid", lang))}</button></form>')
    out = f'<section><h2>{esc(t("sens", lang))}</h2>' + "".join(form)
    if sxv and syv:
        try:
            vx = [v.strip() for v in sxv.split(",") if v.strip()][:8]; vy = [v.strip() for v in syv.split(",") if v.strip()][:8]
            if sx not in xs or sy not in xs or so not in outs or sx == sy:
                raise DeltaRefusal("SCENARIO_INPUT", "choose two different listed variables and a listed result")
            grid = w.sensitivity(case, a, (sx, vx), (sy, vy), so)
            rows = [[esc(yv)] + [cell(c, lang, 4) if c != w.UNAVAILABLE and not str(c).startswith("REFUSED") else f'<span class="una">{esc(t("unavailable", lang) if c == w.UNAVAILABLE else c)}</span>' for c in line] for yv, line in zip(grid["y"]["values"], grid["grid"])]
            lx, ly, lo = (_sens_label(v_, case, lang) for v_ in (sx, sy, so))                     # R03-52 xj: labels, not engine paths
            out += table(f"{lo} — {ly} × {lx}", [f"{ly} \\ {lx}"] + grid["x"]["values"], rows)
        except DeltaRefusal as e:
            out += f'<p class="flash">{esc(e)}</p>'
    return out + "</section>"


def _latest_digest(desk, sid) -> str:
    """R03-39 (wb T5-UNBOUND-SAVE): the latest saved version this page saw; a 'save as new version' is refused if another one arrived since."""
    try:
        h = desk.store.history(sid)
    except DeltaRefusal:
        return ""
    return h[-1]["digest"] if h else ""


def _saved(desk, case, a, lang, tkr, sid, token) -> str:
    csrf = f'<input type="hidden" name="csrf" value="{esc_exact(token)}">'
    aj = esc(json.dumps(a, sort_keys=True))
    out = [f'<section><h2>{esc(t("saved", lang))}</h2>']
    out.append(f'<form method="post" action="/workspace/save?lang={lang}" class="noprint">{csrf}<input type="hidden" name="company" value="{esc_exact(tkr)}"><input type="hidden" name="a" value="{aj}">'
               f'<label>{esc(t("sname", lang))}<input name="name" maxlength="80" required></label>'
               + (f'<input type="hidden" name="sid" value="{esc_exact(sid)}"><input type="hidden" name="base" value="{esc_exact(_latest_digest(desk, sid))}"><button name="mode" value="version">{esc(t("savever", lang))}</button> ' if sid else "")
               + f'<button name="mode" value="new" class="{"sec" if sid else ""}">{esc(t("save", lang))}</button></form>')
    rows = []
    for r in _readable_latest(desk, case["entity"]):
        hist = desk.store.history(r["scenario_id"])
        vers = " ".join(f'<a href="{esc(href("/workspace", lang, {"company": tkr, "sid": r["scenario_id"], "v": h["version"]}))}">v{h["version"]}</a>' for h in hist)
        cmpl = f'<a href="{esc(href("/workspace", lang, dict(query_from_assumptions(case, a), company=tkr, compare=r["scenario_id"], **({"sid": sid} if sid else {}))))}">{esc(t("vs", lang))}</a>'
        dup = (f'<form method="post" action="/workspace/duplicate?lang={lang}" class="noprint">{csrf}<input type="hidden" name="company" value="{esc_exact(tkr)}"><input type="hidden" name="sid" value="{esc_exact(r["scenario_id"])}">'
               f'<label class="mut">{esc(t("sname", lang))}<input name="name" maxlength="80" required></label><button class="sec">{esc(t("dup", lang))}</button></form>')
        parent = f' · ← {esc(r["parent"]["scenario_id"])} v{r["parent"]["version"]}' if r.get("parent") else ""
        rows.append([f'<a href="{esc(href("/workspace", lang, {"company": tkr, "sid": r["scenario_id"]}))}">{esc(r["name"])}</a><br><span class="mut">{esc(r["scenario_id"])}{parent}</span>',
                     f'{esc(t("history", lang))}{_frtypo.colon(lang)} {vers}<br><span class="mut">{esc(r["saved_at"])}</span>', cmpl, dup])
    out.append(table(t("saved", lang), [t("sname", lang), t("history", lang), t("vs", lang), t("dup", lang)], rows, numeric_from=9) if rows else f'<p class="mut">{esc(t("nothing", lang))}</p>')
    return "".join(out) + "</section>" + not_readable_html(desk, case["entity"], lang)      # R03-40 wc


def _input_status(case, lang) -> str:
    fr_ = {"OBSERVED": "OBSERVÉ", "DERIVED": "DÉRIVÉ", "ASSUMED": "SUPPOSÉ", "UNAVAILABLE": "INDISPONIBLE"}
    rows = [[esc(x.get("input_fr") if lang == "fr" and x.get("input_fr") else x["input"]), f'<span class="tag">{esc(fr_.get(x["status"], x["status"]) if lang == "fr" else x["status"])}</span>',
             esc(x.get("basis_fr") if lang == "fr" and x.get("basis_fr") else x["basis"])] for x in case.get("input_status", [])]
    return f'<section><h2>{esc(t("inputs", lang))}</h2>' + table(t("inputs", lang), [t("item", lang), t("status", lang), "basis"], rows, numeric_from=9) + "</section>" if rows else ""


def _reported_cash(case, lang) -> str:
    rows = [[esc(x["date"]), esc(L(x["what"], lang)), esc(num(x["evidence"]["value"], lang)), f'<a href="{esc(safe_href(x["evidence"]["url"]))}" rel="noreferrer">source</a>'] for x in case["cash"]["reported"]]
    br = [[esc(L(x["line"], lang)), esc(num(x["value"], lang)), esc(x["evidence"])] for x in case["cash"].get("bridge_h1_2026", [])]
    oe = case["cash"].get("october_estimate")
    return (f'<section><h2>{esc(t("reported", lang))}</h2>' + table(t("reported", lang), ["date", t("item", lang), ul("$m", lang), ""], rows, numeric_from=2) +
            (table("H1 2026", [t("item", lang), ul("$m", lang), "fact"], br, numeric_from=1) if br else "") +
            (f'<p class="mut">{"October" if lang == "en" else "Octobre"} : ≈{esc(num(oe["value"], lang, 1))} — {esc(oe["formula"])} — {esc(oe["status"] if lang == "en" else "ESTIMATION avant frais d’émission ; pas une trésorerie publiée")}</p>' if oe else "") +
            f'<p class="mut">{esc(L(case["cash"]["window_opening"], lang))}</p></section>')


def v_changes(desk: Desk, lang, tkr, q, proposals=None) -> bytes:
    b = desk.brief(tkr); rows = []
    for ch in (b or {}).get("model_changes", []):
        rows.append([esc(L(ch["item"], lang)), esc(L(ch.get("before"), lang)), esc(L(ch.get("after"), lang)), esc(L(ch.get("status"), lang)), esc(L(ch.get("basis"), lang))])
    body = f'<p class="banner">{esc(t("proposed", lang))}</p>' + (table(t("changes", lang), [t("item", lang), t("current_model", lang), t("proposed", lang), t("status", lang), "basis"], rows, numeric_from=9) if rows else f'<p>{esc(t("nothing", lang))}</p>')
    if b and b.get("model_changes_note"):
        body += f'<p class="mut">{esc(L(b["model_changes_note"], lang))}</p>'
    if proposals:
        pr = [[esc(x["proposal_id"]), esc(x["state"]), f'<span class="tag">{esc(t("eligible_yes" if x["eligible"] else "eligible_no", lang))}</span><br><span class="mut">{esc("; ".join(x["reasons"])[:400])}</span>'] for x in proposals]
        body += table(t("eligibility", lang), ["proposal", t("owner_state", lang), t("eligibility", lang)], pr, numeric_from=9)
    return shell(lang, f"{tkr} — {t('changes', lang)}", "changes", body, q, tkr)


def v_exports(desk: Desk, lang, tkr, q) -> bytes:
    c = desk.company(tkr); rows = []; hist = []
    for f in c.get("files", []):
        if f.get("status") == "HISTORICAL_SUPERSEDED":
            hist.append([f'<a href="{esc(href("/files/" + urllib.parse.quote(f["name"]), lang, {"company": tkr}))}">{esc(L(f["label"], lang))}</a>', esc(f["name"]), f'<code>{esc(f["sha256"][:16])}…</code>', esc(L(f.get("why", ""), lang))])
            continue
        rows.append([f'<a href="{esc(href("/files/" + urllib.parse.quote(f["name"]), lang, {"company": tkr}))}">{esc(L(f["label"], lang))}</a>', esc(f["name"]), f'<code>{esc(f["sha256"][:16])}…</code>', esc(f["bytes"])])
    body = [f'<p class="mut">{esc(t("verify", lang))}</p>', table(t("files", lang), [t("item", lang), "file", "sha256", "bytes"], rows, numeric_from=3) if rows else f'<p>{esc(t("nothing", lang))}</p>']
    if hist:
        body.append(table(t("historical", lang), [t("item", lang), "file", "sha256", "why"], hist, numeric_from=9))
    if c.get("case"):
        body.append(f'<p><a href="{esc(href("/workspace/export", lang, dict(keep(q), company=tkr)))}">{esc(t("download_wb", lang))}</a></p>')
    if c.get("brief"):
        body.append(f'<p><a href="{esc(href("/print", lang, {"company": tkr}))}">{esc(t("print", lang))}</a></p>')
    return shell(lang, f"{tkr} — {t('exports', lang)}", "exports", "".join(body), q, tkr)


def v_updates(desk: Desk, lang, tkr, q) -> bytes:
    u = desk.updates(tkr)
    if u is None:
        return shell(lang, f"{tkr} — {t('updates', lang)}", "updates", f"<p>{esc(t('nothing', lang))}</p>", q, tkr)
    out = [f'<p class="banner">{esc(L(u["status"], lang))}</p>', f'<h2>{esc(t("inbox", lang))}</h2>']
    rows = [[esc(i["date"]), esc(L(i["what"], lang)), esc(L(i["state"], lang)), (f'<a href="{esc(safe_href(i["url"]))}" rel="noreferrer">source</a>' if i.get("url") else "")] for i in u.get("inbox", [])]
    out.append(table(t("inbox", lang), ["date", t("item", lang), t("status", lang), ""], rows, numeric_from=9) if rows else "")
    if u.get("events"):
        out.append(f'<h2>{esc(t("events", lang))}</h2>' + table(t("events", lang), ["date", "kind", t("item", lang), "changes", "draft"],
                   [[esc(e["date"]), f'<span class="tag">{esc(e["kind"])}</span>', esc(L(e["what"], lang)), esc("; ".join(f"{k}: {', '.join(v)}" for k, v in e["changes"].items())), esc(e["draft_prepared"])] for e in u["events"]], numeric_from=9))
    s_ = u.get("since")
    if not s_:
        return shell(lang, f"{tkr} — {t('updates', lang)}", "updates", "".join(out), q, tkr)
    out.append(f'<h2>{esc(t("since", lang))}</h2><p>{esc(L(s_["summary"], lang))}</p>' + (f'<p class="banner">{esc(L(s_["reconstruction"], lang))}</p>' if s_.get("reconstruction") else ""))
    out.append(table(t("since", lang) + " — facts", ["filing", t("item", lang), "value"], [[esc(f["filing"]), esc(L(f["what"], lang)), esc(f["value"])] for f in s_["new_facts"]], numeric_from=2))
    out.append(table(t("since", lang) + " — results", [t("item", lang), t("before", lang), t("after", lang), t("change", lang)],
                     [[esc(grp(r["group"], lang) + " · " + ROW.get(r["item"], (r["item"], r["item"]))[0 if lang == "en" else 1]), cell(r["before"], lang), cell(r["after"], lang), cell(r["change"], lang)] for r in s_["changed_results"]]))
    if u.get("package"):
        out.append(f'<p><a href="{esc(href("/files/" + urllib.parse.quote(u["package"]), lang, {"company": tkr}))}">{esc(t("package", lang))}</a></p>')
    return shell(lang, f"{tkr} — {t('updates', lang)}", "updates", "".join(out), q, tkr)


def v_internal(desk: Desk, lang) -> bytes:
    """INTERNAL (owner only, not in customer navigation): unit economics with contracted / cash / recognized separate,
    and the private delivery record. Nothing is invented: zero customers stays zero."""
    rel = desk.meta.get("internal")
    if not rel:
        raise DeltaRefusal("DESK", "no internal record")
    p = (desk.root / rel).resolve()
    if desk.root not in p.parents:
        raise DeltaRefusal("DESK", "path outside desk")
    d = json.loads(p.read_text()); ue = d["unit_economics"]
    rev = [[esc(k.replace("_", " ")), esc(v["value_usd"]), esc(v["status"])] for k, v in ue["revenue"].items() if isinstance(v, dict)]
    c = ue["costs"]; cost = [["external cash", esc(c["external_cash_usd"]["value"]), esc(c["external_cash_usd"]["status"])], ["paid API calls", esc(c["paid_api_calls"]["value"]), esc(c["paid_api_calls"]["status"])],
                            ["local model operations", esc(c["local_model_operations"]["count"]), esc(json.dumps(c["local_model_operations"]["by_outcome"]) + " · " + c["local_model_operations"]["cost_usd"])],
                            ["founder hours", "—", esc(c["founder_hours"]["status"])], ["SEC requests", "—", esc(c["sec_requests"])]]
    dl = [[esc(x["delivery_id"]), esc(x["delivered_at"]), esc(x["recipient"]), esc(len(x["items"])), esc(x["channel"].get("preview", "") if isinstance(x["channel"], dict) else x["channel"])] for x in d.get("deliveries", [])]
    body = (f'<p class="banner">INTERNAL — owner only. {esc(ue["customers"]["status"])}. {esc(ue["revenue"]["rule"])}.</p>' +
            table("Revenue (kept separate)", ["state", "USD", "status"], rev, numeric_from=1) + table("Costs", ["item", "value", "status"], cost, numeric_from=1) +
            (table("Private deliveries", ["id", "at", "recipient", "items", "channel"], dl, numeric_from=3) if dl else "<p class='mut'>No delivery recorded yet.</p>") +
            f'<p class="mut">computed {esc(ue["computed_at"])} · not claimed: {esc(", ".join(ue["not_claimed"]))}</p>')
    return shell(lang, "Internal — unit economics and deliveries", "desk", body, None)


def v_packet(desk: Desk, lang) -> bytes:
    rel = desk.meta.get("packet")
    if not rel:
        raise DeltaRefusal("DESK", "no review packet")
    p = (desk.root / rel).resolve()
    if desk.root not in p.parents:
        raise DeltaRefusal("DESK", "path outside desk")
    pk = json.loads(p.read_text())
    body = f'<p class="banner">{esc(t("packet_note", lang))}</p>' + "".join(
        f'<section><h2>{esc(x["id"])} · {esc(x["company"])} — {esc(L(x["interpretation"], lang))}</h2>' + (f'<p><span class="tag">{esc(L(x["status"], lang))}</span></p>' if x.get("status") else "") + f'<dl><dt>{esc(t("p_evidence", lang))}</dt><dd>{esc(x["evidence"])}</dd><dt>{esc(t("p_reco", lang))}</dt><dd>{esc(x["recommendation"])}</dd>'
        f'<dt>{esc(t("p_compet", lang))}</dt><dd>{esc(L(x["competing"], lang))}</dd><dt>{esc(t("p_effect", lang))}</dt><dd>{esc(x["effect"])}</dd></dl><p><a href="{esc(href("/company", lang, {"company": x["company"]}))}">{esc(x["company"])} →</a></p></section>' for x in pk["items"])
    return shell(lang, t("packet", lang), "desk", body, None)


ROUTES_FINANCING = ("/project/financing", "/project/financing/compare", "/project/financing/trace", "/project/financing/recovery", "/project/financing/brief", "/project/financing/brief.html", "/project/financing/brief.json", "/project/financing/links", "/project/financing/map", "/project/financing/import", "/project/context", "/project/context.json", "/project/support", "/project/received")
ROUTES_FUNDING = ("/project/funding", "/project/funding.json", "/project/funding/compare", "/project/funding/recovery", "/project/funding/inverse", "/project/funding/debt", "/project/funding/search", "/project/funding/undated", "/project/funding/dilution", "/project/funding/stress", "/project/fork", "/project/revisions", "/project/sensitivity", "/project/etf", "/project/etfcmp", "/project/holdings", "/project/coverage", "/project/events", "/project/wbfund", "/project/wbfund/file")
ROUTES_PROJECT = ROUTES_FINANCING + ROUTES_FUNDING + ("/projects", "/project", "/project/sources", "/project/doc", "/project/cite", "/project/recon", "/project/bridge", "/project/calendar", "/project/explore", "/project/plan", "/project/plan.csv", "/project/plan.json", "/project/batch", "/project/conflicts", "/project/workbook", "/project/workbook/file", "/project/checkpoints", "/project/checkpoint", "/project/compare", "/project/package", "/project/report", "/project/export", "/project/risks", "/project/risks.json")   # R03-43 xr: computed risk scan (reads only)
ROUTES_GET = ROUTES_PROJECT + ("/project/content", "/project/content.json", "/operations", "/workbook/map", "/thesis/context", "/thesis/evidence", "/thesis/evidence.json", "/thesis/brief", "/thesis/brief.json", "/review/board", "/review/board.json", "/review/binding", "/thesis/priority", "/thesis/priority.json", "/thesis/trace", "/thesis/trace.json", "/question", "/question/inverse", "/question/rebase", "/review/correction", "/review/correction.json", "/stress", "/controls", "/protection", "/notebook", "/inbox", "/review/workspace", "/review/workspace/packet", "/review/compare", "/review/compare.json", "/review/scenario", "/review/scenario.json", "/review/scenarios", "/review/versions", "/review/versions.json", "/source", "/source.json", "/review/proposal", "/review/proposal/check", "/inbox/impact.json", "/review/owner-packet", "/review/owner-packet.json", "/canada", "/canada/etf", "/canada/compare", "/canada/company", "/thesis", "/thesis/export", "/workbook", "/workbook/draft", "/workbook/copy", "/workbook/template", "/packet", "/desk", "/company", "/workspace", "/workspace/export", "/workspace/package", "/changes", "/exports", "/updates", "/print", "/internal",
                             "/history/restart")                                     # R03-40 wa: preview of an explicit restart of a lost history

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(S, UR, MG, UV, WS_PREC, WS_T)
_frtypo.fr_values(MISSING_FR, REFUSAL_FR)
