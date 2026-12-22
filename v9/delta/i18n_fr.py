"""French display of stored English explanation text (spec notes, engine explanations, bridge rows, catalog fields).
Display only: stored records, digests and source excerpts are never changed. Source quotations stay in their original
language and are labelled as such by the caller. Exact strings first, then templated patterns; anything not covered is
returned unchanged (and found by the residue scan in the journey)."""
from __future__ import annotations

import re

EXACT = {
    # engine limits, rules and queue note
    "Scenario impact on this base with other assumptions held, not expected value of information, accuracy or probability. Retrieval effort is reported only when measured.":
        "Effet de scénario sur cette base, les autres hypothèses étant maintenues ; ce n'est ni une valeur attendue de l'information, ni une exactitude, ni une probabilité. L'effort de recherche n'est indiqué que s'il est mesuré.",
    "Reserved funds pay only eligible uses of their own account, once, in the period they are applied.": "Les fonds réservés ne paient que les usages admissibles de leur propre compte, une seule fois, dans la période où ils sont utilisés.",
    "Transfers move cash between accounts only where the account permits it; they cancel in the consolidated total.": "Les transferts ne déplacent la trésorerie entre comptes que si le compte le permet ; ils s'annulent dans le total consolidé.",
    "Results hold only for the enumerated cases and stated assumptions; nothing is claimed between grid points or outside the domain.": "Les résultats ne valent que pour les cas énumérés et les hypothèses indiquées ; rien n'est affirmé entre les points testés ni hors du domaine.",
    "Counts of passing cases are not probabilities.": "Les décomptes de cas qui tiennent ne sont pas des probabilités.",
    "Annual periods: a year-end figure does not establish solvency within the year.": "Périodes annuelles : un chiffre de fin d'exercice n'établit pas la solvabilité en cours d'exercice.",
    "Minimal change sets are inclusion-minimal among the SUPPLIED alternatives only — not the nearest, most likely or only failure.": "Les ensembles minimaux le sont par inclusion parmi les changements FOURNIS seulement — ni l'échec le plus proche, ni le plus probable, ni le seul.",
    "Scenario impact on the selected case is not expected value of information, accuracy or a probability.": "L'effet de scénario sur le cas choisi n'est ni une valeur attendue de l'information, ni une exactitude, ni une probabilité.",
    "any purpose (cash available for operations)": "tout usage (trésorerie disponible pour l'exploitation)",
    "no permitted use in this model: carried, never spent; moves only by a permitted transfer": "aucun usage permis dans ce modèle : reporté, jamais dépensé ; ne bouge que par un transfert permis",
    "eligible project capex of this account only, in this period": "investissements de projet admissibles de ce compte seulement, dans cette période",
    "an undrawn facility is not cash received; never counted": "une facilité non tirée n'est pas de la trésorerie reçue ; jamais comptée",
    "Note / source": "Note / source",
    # spec notes (CIFR, CRWV, NBIS)
    "ASSUMPTION: zero floor (no minimum cash); the revolver's minimum-Liquidity covenant is defined in the credit agreement and is not this measure":
        "HYPOTHÈSE : plancher nul (aucune trésorerie minimale) ; la clause de liquidité minimale du crédit renouvelable est définie dans la convention de crédit et n'est pas cette mesure",
    "demonstration input of saved scenario scn-b3550622a3ce (CIFR draft - contract interest), entered in the desk; not a company forecast":
        "donnée de démonstration du scénario enregistré scn-b3550622a3ce (brouillon CIFR — intérêts contractuels), saisie dans le bureau ; pas une prévision de la société",
    "demonstration input of saved scenario scn-b3550622a3ce (CIFR draft - contract interest), entered in the desk; not a company forecast (cash available for operations at 1 Jan 2028)":
        "donnée de démonstration du scénario enregistré scn-b3550622a3ce (brouillon CIFR — intérêts contractuels), saisie dans le bureau ; pas une prévision de la société (trésorerie disponible pour l'exploitation au 1er janv. 2028)",
    "contract coupons by payment date (draft r6), from indenture terms": "coupons contractuels par date de paiement (brouillon r6), tirés des actes",
    "holders keep the 2032 notes (no put, no conversion in the window)": "les porteurs conservent les obligations 2032 (ni put ni conversion dans la fenêtre)",
    "holders put all 2032 notes on 1 Nov 2030 at 100% (contractual right, EX-4.1); no conversion": "les porteurs exercent le put sur toutes les obligations 2032 le 1er nov. 2030 à 100 % (droit contractuel, EX-4.1) ; aucune conversion",
    "purchasers' $150m option treated as not exercised; the case lists its exercise as UNKNOWN": "l'option de 150 M$ des acheteurs est traitée comme non exercée ; le cas indique son exercice comme INCONNU",
    "ASSUMPTION: zero cash floor": "HYPOTHÈSE : plancher de trésorerie nul",
    "demonstration input of the saved baseline scenario (sourced terms, demonstration operating inputs); not a company forecast":
        "donnée de démonstration du scénario de base enregistré (conditions sourcées, données d'exploitation de démonstration) ; pas une prévision de la société",
    "bridge undrawn (draw status unknown at the cutoff)": "facilité relais non tirée (état du tirage inconnu à la date limite)",
    # CNQ notes and bridge
    "ASSUMPTION: zero cash floor; CNQ's covenant is debt-to-book capitalization ≤ 65%, not a cash floor": "HYPOTHÈSE : plancher de trésorerie nul ; la clause de CNQ est un ratio dette / capitalisation comptable ≤ 65 %, pas un plancher de trésorerie",
    "2026 operating capital budget ~6300 (issuer guidance; non-GAAP 'operating capital', not the cash-flow PP&E line) held flat": "budget de capital d'exploitation 2026 ~6300 (orientation de l'émetteur ; « capital d'exploitation » non PCGR, pas la ligne PP&E du tableau des flux) maintenu constant",
    "declared quarterly dividend 0.625 × 4 × 2061.34m shares = 5153.35 per year; board policy, subject to change; no buybacks": "dividende trimestriel déclaré 0,625 × 4 × 2 061,34 M d'actions = 5 153,35 par an ; politique du conseil, modifiable ; aucun rachat",
    "FY2025 operating cash before interest 16084 (= CFO 15106 + interest paid 978, 40-F) held flat; not a forecast; commodity prices of FY2025": "trésorerie d'exploitation avant intérêts 2025 de 16 084 (= flux d'exploitation 15 106 + intérêts payés 978, 40-F) maintenue constante ; pas une prévision ; prix des produits de base de 2025",
    "FY2026 issuer forecasts carried into Y1–Y2: operating capital 5990 + net acquisition capital 1526 = 7516 (net capital basis); not 2027–2028 guidance": "prévisions 2026 de l'émetteur reportées en A1–A2 : capital d'exploitation 5 990 + capital d'acquisition net 1 526 = 7 516 (base nette) ; pas une orientation 2027–2028",
    "one quarter declared at the cutoff; later quarters payout-policy assumption at 0.625 × 4 × shares; no buybacks": "un trimestre déclaré à la date limite ; trimestres suivants : hypothèse de politique de distribution à 0,625 × 4 × actions ; aucun rachat",
    "2026 operating capital forecast": "prévision 2026 de capital d'exploitation", "2026 net acquisition capital forecast": "prévision 2026 de capital d'acquisition net",
    "2026 operating capital budget (initial, 16 Dec 2025)": "budget 2026 de capital d'exploitation (initial, 16 déc. 2025)", "H1 2026 net expenditures on PP&E + E&E (cash-flow statement)": "dépenses nettes du S1 2026 en PP&E + E&E (tableau des flux)",
    "ISSUER_FORECAST (revised Q1, maintained after Q2)": "PRÉVISION_ÉMETTEUR (révisée au T1, maintenue après le T2)", "ISSUER_FORECAST (revised after Q2; 765 in Q1)": "PRÉVISION_ÉMETTEUR (révisée après le T2 ; 765 au T1)",
    "HISTORICAL — SUPERSEDED by the 5,990 forecast before the cutoff": "HISTORIQUE — REMPLACÉ par la prévision de 5 990 avant la date limite",
    "candidate; excludes acquisitions": "candidat ; exclut les acquisitions", "added to operating capital in the base (cash outflow if settled in cash; settlement form not stated)": "ajouté au capital d'exploitation dans la base (sortie de trésorerie si réglé en espèces ; forme de règlement non indiquée)",
    "not used (v1 used it as current guidance: corrected in v2)": "non utilisé (v1 l'utilisait comme orientation actuelle : corrigé en v2)",
    "UNRECONCILED: whether included in operating capital is not stated; shown, not added": "NON RAPPROCHÉ : l'inclusion dans le capital d'exploitation n'est pas indiquée ; affiché, non ajouté",
    "inside cash flows from operating activities: never added to capex (no double count)": "inclus dans les flux d'exploitation : jamais ajouté aux investissements (aucun double comptage)",
    "in 'other long-term liabilities' maturities (363 / 292) as scheduled obligations; not capex": "dans les échéances des « autres passifs à long terme » (363 / 292) comme obligations prévues ; pas des investissements",
    "operating capital (non-GAAP capital management measure)": "capital d'exploitation (mesure de gestion du capital non PCGR)", "net acquisition capital": "capital d'acquisition net",
    "abandonment (in operating cash)": "abandon (dans la trésorerie d'exploitation)", "lease principal (financing)": "principal des loyers (financement)", "net acquisitions": "acquisitions nettes",
    "operating capital": "capital d'exploitation", "carbon capture projects": "projets de captage du carbone", "abandonment and reclamation": "abandon et remise en état",
    "all PP&E and E&E cash spending incl. any acquisitions": "toutes les dépenses en PP&E et E&E, y compris les acquisitions", "contract proceeds (+150), working capital, abandonment": "produits de contrat (+150), fonds de roulement, abandon",
    "the split of H1 net capital expenditures (4,433) between operating and acquisition capital is not in the retrieved text": "la répartition des dépenses nettes du S1 (4 433) entre capital d'exploitation et d'acquisition ne figure pas dans le texte récupéré",
    "whether the 125 carbon-capture target is inside the 5,990 operating capital forecast": "si la cible de 125 pour le captage du carbone est incluse dans la prévision de 5 990",
    "FY2026 forecasts carried into Jul 2026–Jun 2028 are ASSUMPTIONS (no 2027–2028 guidance at the cutoff)": "les prévisions 2026 reportées sur juil. 2026–juin 2028 sont des HYPOTHÈSES (aucune orientation 2027–2028 à la date limite)",
    "the reconciliation is located and the items between the two definitions are identified": "le rapprochement est trouvé et les éléments entre les deux définitions sont identifiés",
    "the Q3 filing is accepted on EDGAR / SEDAR+ and its nine-month figures are located": "le dépôt du T3 est accepté sur EDGAR / SEDAR+ et ses chiffres sur neuf mois sont trouvés",
    "the drawn amount at 30 Sep 2026 is reported": "le montant tiré au 30 sept. 2026 est publié", "a refinancing or repayment is disclosed": "un refinancement ou un remboursement est publié",
    "full-year results and guidance are filed": "les résultats annuels et l'orientation sont déposés", "series maturities are located": "les échéances par série sont trouvées",
    # AEM notes and bridge
    "notes maturity placed after the window (U-notes)": "échéance des billets placée après la fenêtre (U-notes)",
    "nine-month additions to PP&E 2325.805 at the same quarterly rate; no capital guidance located": "acquisitions d'immobilisations sur neuf mois de 2 325,805 au même rythme trimestriel ; aucune orientation d'investissement trouvée",
    "capital expenditures excluding capitalized exploration (guidance)": "investissements hors exploration capitalisée (orientation)", "capitalized exploration (guidance)": "exploration capitalisée (orientation)",
    "total capital expenditures (non-GAAP)": "investissements totaux (non PCGR)", "additions to property, plant and mine development (cash flow)": "acquisitions d'immobilisations corporelles et développement minier (tableau des flux)",
    "Q4 2026 remainder implied by guidance": "reliquat du T4 2026 implicite dans l'orientation", "H2 2026 remainder implied by guidance": "reliquat du S2 2026 implicite dans l'orientation", "2027–2028 capital spending": "investissements 2027–2028",
    "sustaining + development capital expenditures": "investissements de maintien + de développement", "capitalized exploration; working capital adjustments": "exploration capitalisée ; ajustements du fonds de roulement",
    "sustaining + development capitalized exploration": "exploration capitalisée de maintien + de développement", "expensed exploration (inside operating cash)": "exploration passée en charges (dans la trésorerie d'exploitation)",
    "all four categories": "les quatre catégories", "working capital adjustments": "ajustements du fonds de roulement", "total capital expenditures + working capital adjustments": "investissements totaux + ajustements du fonds de roulement",
    "both guided measures": "les deux mesures orientées", "both guided measures (midpoints)": "les deux mesures orientées (milieux)", "Q4 working capital adjustment (unknown; 0 assumed)": "ajustement du fonds de roulement du T4 (inconnu ; 0 supposé)",
    "H2 working capital adjustment (0 assumed)": "ajustement du fonds de roulement du S2 (0 supposé)", "FY2026 guidance midpoints carried forward": "milieux de l'orientation 2026 reportés",
    "no 2027–2028 guidance at the cutoff; alternatives: nine-month average annualized and Q3 run-rate": "aucune orientation 2027–2028 à la date limite ; alternatives : moyenne des neuf mois annualisée et rythme du T3",
    "2027–2028 capital spending is not guided": "les investissements 2027–2028 ne sont pas orientés", "ISSUER_GUIDANCE": "ORIENTATION_ÉMETTEUR", "REPORTED": "PUBLIÉ", "DERIVED": "DÉRIVÉ", "ASSUMPTION": "HYPOTHÈSE",
    "REPORTED (non-GAAP)": "PUBLIÉ (non PCGR)", "ISSUER_TARGET": "CIBLE_ÉMETTEUR",
    # catalog / ETF
    "computed per issuer from the thesis store (linked / evaluated / owner-reviewed)": "calculée par émetteur à partir des thèses (liée / évaluée / revue par le propriétaire)",
    "AVAILABLE (complete, same-date files only)": "DISPONIBLE (fichiers complets à la même date seulement)", "REFUSED (no current complete holdings)": "REFUSÉ (aucun portefeuille complet actuel)",
    "LEAD_ONLY (Mac observation, not archived)": "PISTE_SEULEMENT (observation sur le Mac, non archivée)", "SOURCE_UNAVAILABLE (challenge 403, 2026-11-04, not retried)": "SOURCE_INDISPONIBLE (défi 403, 2026-11-04, non retenté)",
    "PENDING (0 reviewed)": "EN ATTENTE (0 revue)", "NONE": "AUCUN", "REPORTED_MER": "RFG_PUBLIÉ", "LEAD_ONLY": "PISTE_SEULEMENT", "UNKNOWN": "INCONNU", "SOURCED": "SOURCÉ",
    "Quarterly in March, June, September and December": "Trimestrielle en mars, juin, septembre et décembre",
    "NOT_STATED_ON_PRODUCT_PAGE (not inferred from the CAD trading line)": "NON_INDIQUÉ_SUR_LA_PAGE (non déduit de la ligne de négociation en CAD)",
    "fee components are shown as published with their periods; MER already includes the management fee and is never added to it": "les composantes des frais sont affichées telles que publiées avec leurs périodes ; le RFG inclut déjà les frais de gestion et ne s’y ajoute jamais",
    "sponsor page refused automated access from Spark (HTTP 403, 2026-11-04); not retried; no ETF Facts retrieved": "la page du gestionnaire a refusé l'accès automatisé depuis le Spark (HTTP 403, 2026-11-04) ; non retenté ; aucun Aperçu du FNB récupéré",
    "Global X ETF Facts PDF or SEDAR+ fund documents (allowed access only)": "PDF Aperçu du FNB de Global X ou documents du fonds sur SEDAR+ (accès permis seulement)",
    "a sponsor holdings file listing the XTSE line with its market currency, or an issuer document pricing the TSX line": "un fichier de portefeuille du gestionnaire listant la ligne XTSE avec sa devise de marché, ou un document de l'émetteur cotant la ligne TSX",
    "not an SEC registrant: observations need the issuer's Canadian filings (SEDAR+) or issuer documents — not retrieved": "pas un émetteur inscrit à la SEC : les observations exigent les dépôts canadiens (SEDAR+) ou des documents de l'émetteur — non récupérés",
    "listing line and currency (not verified from an allowed document)": "ligne de cotation et devise (non vérifiées dans un document permis)", "fees": "frais", "holdings": "portefeuille", "distribution policy": "politique de distribution",
    "Canadian energy equities with a covered-call overlay (R02 seed description; unverified on Spark)": "actions canadiennes de l'énergie avec options d'achat couvertes (description de départ R02 ; non vérifiée sur le Spark)",
    "2020 Note Purchase Agreement (EX-99.3)": "Convention d'achat de billets 2020 (EX-99.3)",
    "ASSUMPTION: zero cash floor; CNQ's covenant is debt-to-book capitalization ≤ 65%, not a cash floor": "HYPOTHÈSE : plancher de trésorerie nul ; la clause de CNQ est un ratio dette / capitalisation comptable ≤ 65 %, pas un plancher de trésorerie",
    "SOURCED_CASH_CASE (v2 same-cutoff correction of v1, Q3 2026, cutoff 2026-10-28; Q2 replay AEM-T1-replay)": "CAS_DE_TRÉSORERIE_SOURCÉ (v2, correction de v1 à la même date limite, T3 2026, date limite 2026-10-28 ; rejeu T2 AEM-T1-replay)",
    "OEM and software financing: REFERENCED_DOCUMENT_UNAVAILABLE": "Financement OEM et logiciels : DOCUMENT_RÉFÉRENCÉ_INDISPONIBLE",
    "(bridge facility)": "(facilité relais)",
    "adjusted MER (hypothetical full-year application of a management-fee reduction; NOT an additional fee and NOT a verified current MER)": "RFG ajusté (application hypothétique sur un exercice complet d'une baisse des frais de gestion ; PAS des frais supplémentaires et PAS un RFG actuel vérifié)",
    "10-for-1 unit split announced 2026-07-24 (record 2026-08-05, payment 2026-08-07) — per R02 register; exchange effective date not verified here": "fractionnement de parts de 10 pour 1 annoncé le 2026-07-24 (inscription 2026-08-05, paiement 2026-08-07) — selon le registre R02 ; date d'effet à la bourse non vérifiée ici",
    "raw historical prices must be split-adjusted before any price return": "les prix historiques bruts doivent être ajustés du fractionnement avant tout rendement de prix",
    "management fee": "frais de gestion", "MER (includes the management fee)": "RFG (inclut les frais de gestion)", "MER (as reported)": "RFG (tel que publié)",
    "not stated on the page; retrieved 2026-11-04": "non indiqué sur la page ; récupéré le 2026-11-04", "ETF Facts dated 2026-01-23 (fund year to 2025)": "Aperçu du FNB daté du 2026-01-23 (exercice du fonds jusqu'en 2025)", "ETF Facts dated 2026-01-23": "Aperçu du FNB daté du 2026-01-23",
    "Quarterly (product page)": "Trimestrielle (page du produit)", "Semi-Annual (product page)": "Semestrielle (page du produit)", "Annually in December": "Annuelle en décembre", "NOT_STATED_IN_ETF_FACTS": "NON_INDIQUÉ_DANS_L'APERÇU_DU_FNB",
    "MER and TER as observed on the Mac are leads; reported vs adjusted MER not distinguishable without the ETF Facts document": "RFG et RFO observés sur le Mac : des pistes ; RFG publié et ajusté indiscernables sans l'Aperçu du FNB",
    "IDENTITY_EXPOSURE_AND_3_SOURCED_OBSERVATIONS": "IDENTITÉ_EXPOSITION_ET_3_OBSERVATIONS_SOURCÉES", "IDENTITY_AND_EXPOSURE_ONLY": "IDENTITÉ_ET_EXPOSITION_SEULEMENT",
    "TSX_CAD_LINE_OBSERVED_IN_SPONSOR_FILE": "LIGNE_TSX_CAD_OBSERVÉE_DANS_UN_FICHIER_DE_GESTIONNAIRE", "TSX_CAD_LINE_FROM_ISSUER_DOCUMENT": "LIGNE_TSX_CAD_SELON_UN_DOCUMENT_DE_L'ÉMETTEUR",
    "TSX_LISTING_SOURCED_CURRENCY_UNVERIFIED": "COTATION_TSX_SOURCÉE_DEVISE_NON_VÉRIFIÉE", "VERIFIED_SPONSOR_FILE": "VÉRIFIÉ_FICHIER_DU_GESTIONNAIRE", "VERIFIED_ETF_FACTS": "VÉRIFIÉ_APERÇU_DU_FNB",
    "Cash available for operations": "Trésorerie disponible pour l'exploitation",
    "Inclusion-minimal among the supplied alternatives only; this does not establish the globally nearest, most likely or only failure.": "Minimal par inclusion parmi les changements fournis seulement ; cela n'établit ni l'échec globalement le plus proche, ni le plus probable, ni le seul.",
    "THESIS_BASELINE: the base case is FAILS: a minimal-change search needs a base that holds (a failed base is not a new stress)": "THESIS_BASELINE : le cas de base ÉCHOUE ; une recherche de changement minimal exige une base qui tient (une base en échec n'est pas un nouveau stress)",
    "shareholder distributions: policy assumption, not an obligation": "distributions aux actionnaires : hypothèse de politique, pas une obligation", "used for capped-call offset only": "utilisé seulement pour la compensation de l'option d'achat plafonnée",
    "not reported for 1 Jan of the first window year": "non publié au 1er janvier de la première année de la fenêtre", "for the break-even row": "pour la ligne du point mort",
    "new shares ÷ (baseline + new shares) (fraction of the company existing holders no longer own)": "nouvelles actions ÷ (base + nouvelles actions) (part de la société que les actionnaires existants ne détiennent plus)",
    "pending owner review (PARSER_EXTRACTED)": "en attente de revue du propriétaire (PARSER_EXTRACTED)",
    "ASSUMPTION: nine-month lease repayments at the same quarterly rate; lease payments after 2028 are not modelled (no maturity analysis in the Q3 report)": "HYPOTHÈSE : remboursements de loyers sur neuf mois au même rythme trimestriel ; loyers après 2028 non modélisés (aucune analyse des échéances dans le rapport T3)",
    "contract maturities (2020 NPA §8.1, Exhibits 1-A/1-B); AIF 19 Mar 2026: only these notes outstanding; Q3 Note 10: principal 200 at 30 Sep 2026, no 2026 repayment, no note event in Note 19": "échéances contractuelles (convention 2020 §8.1, annexes 1-A/1-B) ; notice annuelle du 19 mars 2026 : seuls billets en circulation ; note 10 du T3 : principal de 200 au 30 sept. 2026, aucun remboursement en 2026, aucun événement sur les billets à la note 19",
    "MD&A contractual maturities at 30 Jun 2026; USD debt at the 30 Jun translation; includes the $4,000m non-revolving term facility maturing Dec 2027": "échéances contractuelles du rapport de gestion au 30 juin 2026 ; dette en USD convertie au 30 juin ; inclut la facilité à terme non renouvelable de 4 000 M$ échéant en déc. 2027",
    "MD&A contractual maturities at 30 Jun 2026": "échéances contractuelles du rapport de gestion au 30 juin 2026",
    "issuer table: interest and other financing expense by maturity bucket (30 Jun 2026)": "tableau de l'émetteur : intérêts et autres charges de financement par tranche d'échéance (30 juin 2026)",
    "maturity dates not stated in the Q3 note; placed after the window as an ASSUMPTION (research question U-notes)": "échéances non indiquées dans la note du T3 ; placées après la fenêtre comme HYPOTHÈSE (question de recherche U-notes)",
    "ASSUMPTION: nine-month lease repayments at the same quarterly rate": "HYPOTHÈSE : remboursements de loyers sur neuf mois au même rythme trimestriel",
    "nine-month interest paid at the same quarterly rate (operating cash is taken before interest so it is not counted twice)": "intérêts payés sur neuf mois au même rythme trimestriel (la trésorerie d'exploitation est prise avant intérêts, sans double comptage)",
    "ASSUMPTION: six-month lease repayments at the same quarterly rate; lease payments after 2028 are not modelled": "HYPOTHÈSE : remboursements de loyers sur six mois au même rythme trimestriel ; loyers après 2028 non modélisés",
    "coupons (contract) + other interest paid at the six-month rate (H1 interest paid 3.339 − 7 Apr 2026 coupons 2.83)": "coupons (contrat) + autres intérêts payés au rythme des six mois (intérêts payés au S1 3,339 − coupons du 7 avr. 2026 2,83)",
    "rest of converted principal is paid in cash": "le reste du principal converti est payé en espèces",
    "ASSUMED: 30 Jun 2026 balance carried to the window start (H2 2026 spending, releases and top-ups not reported)": "SUPPOSÉ : solde du 30 juin 2026 reporté au début de la fenêtre (dépenses, déblocages et dotations du S2 2026 non publiés)",
    "debt-service reserve applied (assumption)": "réserve de service de la dette utilisée (hypothèse)", "customer estimate; blank = unknown": "estimation du client ; vide = inconnu", "assumption (default 0)": "hypothèse (0 par défaut)",
    "OEM and software financing": "Financement OEM et logiciels", "DDTL amortization schedules (Schedule 1.01 / 2.08)": "Échéanciers d'amortissement DDTL (annexe 1.01 / 2.08)",
    "Toronto Stock Exchange": "Bourse de Toronto",
    "Keep swap exposure separate from collateral/holdings. No automatic sum of separately stated swap cap and MER/TER. Source displayed mixed dates and an October 31 Last Trade label (Saturday); do not accept a common-date price/return from that field without clarification.":
        "Garder l'exposition par swap distincte des garanties et du portefeuille. Aucune addition automatique d'un plafond de frais de swap indiqué séparément et du RFG/RFO. La source affichait des dates mélangées et une mention « dernière transaction » du 31 octobre (un samedi) ; n'accepter aucun prix ni rendement à date commune tiré de ce champ sans clarification.",
    "DDTL 2.0 third amendment": "troisième modification DDTL 2.0", "DDTL 2.1 agreement": "convention DDTL 2.1", "Magnetar loan agreement": "convention de prêt Magnetar", "SOFR path": "trajectoire du SOFR",
    # checkpoint profiles
    "linear (6 of 12 months)": "linéaire (6 mois sur 12)", "operating cash back-loaded (40% by December)": "trésorerie d'exploitation tardive (40 % à décembre)", "capex front-loaded (60% by December)": "investissements anticipés (60 % à décembre)",
}
SEED = {"Oil and gas producer": "Producteur de pétrole et de gaz", "Pipelines and energy infrastructure": "Pipelines et infrastructures énergétiques", "Pipelines and midstream": "Pipelines et intermédiaire",
        "Uranium and nuclear fuel": "Uranium et combustible nucléaire", "Gold producer": "Producteur d'or", "Gold and copper producer": "Producteur d'or et de cuivre", "Royalties and streaming": "Redevances et flux de métaux",
        "Diversified mining": "Exploitation minière diversifiée", "Copper producer": "Producteur de cuivre", "Base metals development and production": "Développement et production de métaux de base",
        "Potash and crop nutrients": "Potasse et nutriments agricoles", "Canadian energy equities with a covered-call overlay": "Actions canadiennes de l'énergie avec options d'achat couvertes", "Natural gas producer": "Producteur de gaz naturel", "Integrated oil": "Pétrolière intégrée", "Oil sands and refining": "Sables bitumineux et raffinage"}
PAT = [
    (r"^(\S+): margin (-?[\d.]+) (\w+) millions — the condition holds with this margin; a change larger than the margin in this period breaks it$",
     lambda m: f"{m[1]} : marge de {m[2]} millions de {m[3]} — la condition tient avec cette marge ; un changement plus grand que la marge dans cette période la fait échouer"),
    (r"^(\S+): margin (-?[\d.]+) (\w+) millions — unmet funding requirement of ([\d.]+) \(not money held; no new financing assumed\)$",
     lambda m: f"{m[1]} : marge de {m[2]} millions de {m[3]} — besoin de financement non couvert de {m[4]} (pas un solde détenu ; aucun nouveau financement supposé)"),
    (r"^interest and scheduled principal of its own instrument \((\w+)\) only; never a convertible put or maturity$", lambda m: f"intérêts et principal prévu de son propre instrument ({m[1]}) seulement ; jamais un put ni une échéance de convertible"),
    (r"^(.*) \(year-ends\)$", lambda m: f"{m[1]} (fins de période)"),
    (r"^only (\d+) positions \(([\d.]+)%\) are disclosed in this document; the rest is not shown and is never rescaled$", lambda m: f"seulement {m[1]} positions ({m[2]} %) sont publiées dans ce document ; le reste n'est pas affiché et n'est jamais remis à l'échelle"),
    (r"^COMPLETE as of (\S+)$", lambda m: f"COMPLET au {m[1]}"), (r"^PARTIAL as of (\S+)$", lambda m: f"PARTIEL au {m[1]}"),
    (r"^(\S+) \(ETF Facts top 10; stale for current overlap\)$", lambda m: f"{m[1]} (10 principales positions de l'Aperçu du FNB ; périmé pour un chevauchement actuel)"), (r"^(\S+) \(sponsor file\)$", lambda m: f"{m[1]} (fichier du gestionnaire)"),
    (r"^(\w+(?:/\w+)?) \(XBRL units of the ([\w-]+) filed (\S+)\)$", lambda m: f"{m[1]} (unités XBRL du {m[2]} déposé le {m[3]})"),
    (r"^only (\d+) tagged observation\(s\) found in companyfacts$", lambda m: f"seulement {m[1]} observation(s) balisée(s) trouvée(s) dans companyfacts"),
    (r"^(.*) \(R02 seed description(; unverified on Spark)?\)$", lambda m: f"{SEED.get(m[1], m[1])} (description de départ R02{' ; non vérifiée sur le Spark' if m[2] else ''})"),
    (r"^FY2026 guidance midpoints carried forward \((\d+)\); not (\d{4}) guidance$", lambda m: f"milieux de l'orientation 2026 reportés ({m[1]}) ; pas une orientation {m[2]}"),
    (r"^FY2026 guidance midpoints \(2,700 excl\. capitalized exploration \+ 310 capitalized exploration\) − comparable 9M \(([\d.]+) \+ ([\d.]+)\) = ([\d.]+); Q4 working capital adjustment assumed 0$",
     lambda m: f"milieux de l'orientation 2026 (2 700 hors exploration capitalisée + 310 d'exploration capitalisée) − comparables sur 9 mois ({m[1]} + {m[2]}) = {m[3]} ; ajustement du fonds de roulement du T4 supposé nul"),
    (r"^FY2026 guidance midpoints \(2,700 \+ 310\) − comparable H1 \(([\d.]+) \+ ([\d.]+)\) = ([\d.]+); H2 working capital adjustment assumed 0$",
     lambda m: f"milieux de l'orientation 2026 (2 700 + 310) − comparables du S1 ({m[1]} + {m[2]}) = {m[3]} ; ajustement du fonds de roulement du S2 supposé nul"),
    (r"^(nine|six)-month operating cash before interest ([\d.]+) \(CFO ([\d.]+) \+ interest ([\d.]+)\) at the same quarterly rate; not a forecast(; gold price of 2026)?$",
     lambda m: f"trésorerie d'exploitation avant intérêts sur {'neuf' if m[1] == 'nine' else 'six'} mois de {m[2]} (flux d'exploitation {m[3]} + intérêts {m[4]}) au même rythme trimestriel ; pas une prévision{' ; prix de l’or de 2026' if m[5] else ''}"),
    (r"^Q4 2026: declared ([\d.]+); 2027–2028 payout policy at 0\.45/share; no buybacks in the base$", lambda m: f"T4 2026 : déclaré {m[1]} ; 2027–2028 : politique de distribution à 0,45/action ; aucun rachat dans la base"),
    (r"^Q3 2026 declared ([\d.]+) \+ Q4 policy ([\d.]+); 2027–2028 payout policy at 0\.45/share; no buybacks in the base$", lambda m: f"T3 2026 déclaré {m[1]} + politique T4 {m[2]} ; 2027–2028 : politique de distribution à 0,45/action ; aucun rachat dans la base"),
    (r"^comparable (9M|H1) = ([\d.]+) \+ ([\d.]+) = ([\d.]+)$", lambda m: f"comparable {'9 mois' if m[1] == '9M' else 'S1'} = {m[2]} + {m[3]} = {m[4]}"),
    (r"^([\d.]+) \+ ([\d.]+) = ([\d.]+) \(check PASS\); the cash outlay used for 9M$", lambda m: f"{m[1]} + {m[2]} = {m[3]} (contrôle RÉUSSI) ; la sortie de trésorerie utilisée pour 9 mois"),
    (r"^the Q4 working capital adjustment between capital expenditures and cash additions is not guided \(9M: \+([\d.]+)\)$", lambda m: f"l'ajustement du fonds de roulement du T4 entre investissements et acquisitions en trésorerie n'est pas orienté (9 mois : +{m[1]})"),
    (r"^annualized ×2 = ([\d,]+) as an ASSUMPTION candidate \(not issuer guidance\)$", lambda m: f"annualisé ×2 = {m[1]} comme HYPOTHÈSE candidate (pas une orientation de l'émetteur)"),
    (r"^reference case — (.*)$", lambda m: f"cas de référence — {fr(m[1])}"),
    (r"^total cash interest kept as a line: contractual coupons \(DERIVED from the note terms; 7 Oct 2026 = ([\d.]+) in Q4\) \+ other interest and fees paid at the nine-month rate \(ASSUMPTION: 9M interest paid ([\d.]+) − 7 Apr 2026 coupons ([\d.]+) = ([\d.]+); composition not disclosed\)\. v1 spread ([\d.]+) evenly and so put ([\d.]+) in Q4 although the 7 Oct coupon alone is ([\d.]+)\.$",
     lambda m: f"intérêts payés conservés en une ligne : coupons contractuels (DÉRIVÉS des conditions des billets ; 7 oct. 2026 = {m[1]} au T4) + autres intérêts et frais au rythme des neuf mois (HYPOTHÈSE : intérêts payés sur 9 mois {m[2]} − coupons du 7 avr. 2026 {m[3]} = {m[4]} ; composition non publiée). v1 répartissait {m[5]} uniformément et plaçait donc {m[6]} au T4 alors que le seul coupon du 7 oct. est de {m[7]}."),
    (r"^([\d.]+)–([\d.]+) \(midpoint ([\d.]+)\)$", lambda m: f"{m[1]}–{m[2]} (milieu {m[3]})"),
    (r"^(.*): (REFERENCED_DOCUMENT_UNAVAILABLE|NOT_RETRIEVED|TERM_NOT_FOUND_IN_REVIEWED_DOCUMENTS|UNSOURCED)$",
     lambda m: f"{EXACT.get(m[1], m[1])} : {STATUS_FR[m[2]]}"),
    (r"^case (\w+) v(\d+) ([0-9a-f]+)$", lambda m: f"cas {m[1]} v{m[2]} {m[3]}"), (r"^reconciliation (.*)$", lambda m: f"rapprochement {m[1]}"),
    (r"^commencement search (.*)$", lambda m: f"recherche de mise en service {m[1]}"), (r"^R7 discovery (.*)$", lambda m: f"découverte R7 {m[1]}"),
    (r"^draft (scn-\w+)$", lambda m: f"brouillon {m[1]}"), (r"^alternative (scn-\w+)$", lambda m: f"variante {m[1]}"),
    (r"^bridge: (.*)$", lambda m: f"rapprochement : {m[1]}"),
    (r"^(.*) — includes: (.*); excludes: (.*)$", lambda m: f"{fr(m[1])} — inclut : {fr(m[2])} ; exclut : {fr(m[3]) if m[3] else '—'}"),
    (r"^(.*) — includes: (.*); excludes:$", lambda m: f"{fr(m[1])} — inclut : {fr(m[2])} ; exclut : —"),
    (r"^(.*) — an undrawn facility is not cash received; never counted$", lambda m: f"{m[1]} — une facilité non tirée n'est pas de la trésorerie reçue ; jamais comptée"),
    (r"^(.*) · principal non daté (avant|après)$", lambda m: f"{fr(m[1])} · principal non daté {m[2]}"),
    (r"^(\w+) (10-Q|10-K|6-K|40-F|20-F) filed (\S+) \(period (\S+)\)$", lambda m: f"{m[1]} {m[2]} déposé le {m[3]} (période {m[4]})"),
    (r"^(\w+) (10-Q|10-K|6-K|40-F|20-F) filed (\S+) \((.*)\)$", lambda m: f"{m[1]} {m[2]} déposé le {m[3]} ({EXACT.get('(' + m[4] + ')', '(' + m[4] + ')')[1:-1]})"),
]
# ---- Global X product cards (R03-5 packet): fixed phrases and templates generated by the catalog v7 builder
_LOC = lambda s: re.sub(r"(?<=\d)\.(?=\d)", ",", re.sub(r"(?<=\d),(?=\d{3}\b)", " ", s))
EXACT.update({
    "management fee (plus applicable sales tax)": "frais de gestion (plus les taxes de vente applicables)",
    "MER (includes the management fee and sales tax; excludes trading costs)": "RFG (inclut les frais de gestion et les taxes de vente ; exclut les coûts d'opérations)",
    "TER (trading costs; separate from the MER)": "RFO (coûts d'opérations ; distinct du RFG)",
    "swap fee (stated maximum; inclusion in the MER not stated)": "frais de swap (maximum indiqué ; inclusion dans le RFG non indiquée)",
    "components are shown separately with their own dates and never summed: the MER already includes the management fee; the TER is a separate trading-cost ratio; spreads, premiums/discounts and taxes are not in either ratio":
        "les composantes sont affichées séparément avec leurs propres dates et ne sont jamais additionnées : le RFG inclut déjà les frais de gestion ; le RFO est un ratio distinct des coûts d'opérations ; les écarts acheteur-vendeur, primes/escomptes et impôts ne figurent dans aucun des deux",
    "components are shown separately with their own dates and never summed: the MER already includes the management fee; the TER is a separate trading-cost ratio; the swap fee is a stated maximum and the page does not say whether it is inside the MER, so it is not added; spreads, premiums/discounts and taxes are not in either ratio":
        "les composantes sont affichées séparément avec leurs propres dates et ne sont jamais additionnées : le RFG inclut déjà les frais de gestion ; le RFO est un ratio distinct des coûts d'opérations ; les frais de swap sont un maximum indiqué et la page ne dit pas s'ils sont compris dans le RFG, ils ne sont donc pas ajoutés ; les écarts acheteur-vendeur, primes/escomptes et impôts ne figurent dans aucun des deux",
    "the page field 'Currency CAD' is the unit's currency on this TSX line; it says nothing about the currency of the underlying holdings or of any reporting":
        "le champ « Currency CAD » de la page est la devise de la part sur cette ligne du TSX ; il ne dit rien de la devise des placements sous-jacents ni d'une quelconque présentation financière",
    "no swap fee or counterparty exposure on the page; top-10 table lists securities by name and weight": "aucuns frais de swap ni exposition à une contrepartie sur la page ; le tableau des 10 principales positions liste des titres par nom et poids",
    "held investment fund (Global X NRGY); its contents are not looked through in the direct table": "fonds d'investissement détenu (Global X NRGY) ; son contenu n'est pas transparisé dans le tableau direct",
    "trust (the page's sector table lists 'MUTUAL FUND CORP & TRUST 17.50%'); not an operating company": "fiducie (le tableau sectoriel de la page indique « MUTUAL FUND CORP & TRUST 17.50% ») ; pas une société d'exploitation",
    "synthetic total-return-swap fund (swap fee and counterparty exposure are stated on the page): this top-10 table is shown as the swap's reference exposure, not as securities held; collateral and swap positions are not on the page":
        "fonds synthétique à swap de rendement total (frais de swap et exposition à la contrepartie indiqués sur la page) : ce tableau des 10 principales positions est présenté comme l'exposition de référence du swap, pas comme des titres détenus ; les garanties et les positions de swap ne figurent pas sur la page",
    "synthetic fund: securities held as collateral and the swap positions are not on the product page; the top-10 table is shown as swap reference exposure":
        "fonds synthétique : les titres détenus en garantie et les positions de swap ne figurent pas sur la page du produit ; le tableau des 10 principales positions est présenté comme exposition de référence du swap",
    "fund financial statements (the page lists a 2026 Interim Report) for collateral and swap positions — not retrieved": "états financiers du fonds (la page mentionne un rapport intermédiaire 2026) pour les garanties et les positions de swap — non récupérés",
    "complete holdings file (not in the packet)": "fichier complet des positions (absent du paquet)",
    "the sponsor's separate 'Top Underlying Holdings' table (top 10); shown beside the direct table and never added to it": "le tableau distinct « Top Underlying Holdings » du promoteur (10 principales) ; affiché à côté du tableau direct et jamais additionné à celui-ci",
    "Top Sector Allocations": "Principales répartitions sectorielles", "Top Geographic Exposure": "Principale exposition géographique",
    "NAV per unit": "VL par part", "net assets (all classes)": "actif net (toutes catégories)", "counterparty exposure (% of net assets)": "exposition à la contrepartie (% de l'actif net)",
    "12-month trailing yield (sponsor definition, on NAV)": "rendement sur 12 mois (définition du promoteur, sur la VL)",
    "average coverage (covered-call metric)": "couverture moyenne (indicateur d'options d'achat couvertes)", "average option annualized yield (covered-call metric)": "rendement annualisé moyen des options (indicateur d'options d'achat couvertes)",
    "indicative yield (covered-call metric)": "rendement indicatif (indicateur d'options d'achat couvertes)",
    "amounts and periods as published; tax character (income, capital gains, return of capital) is not on the page": "montants et périodes tels que publiés ; la nature fiscale (revenu, gains en capital, remboursement de capital) ne figure pas sur la page",
    "Monthly": "Mensuelle", "Annually": "Annuelle",
    "1 mo": "1 mois", "3 mo": "3 mois", "6 mo": "6 mois", "YTD": "depuis le 1er janv.", "1 yr": "1 an", "3 yr": "3 ans", "5 yr": "5 ans", "10 yr": "10 ans", "Since Inception": "depuis la création",
    "as published in the sponsor's 'Annualized Performance (%)' table; whether it is price or NAV based is not stated in the table": "tel que publié dans le tableau « Annualized Performance (%) » du promoteur ; le tableau n'indique pas s'il repose sur le cours ou la VL",
    "not ranked or compared with other sponsors' figures (no common measure and basis established)": "ni classé ni comparé aux chiffres d'autres promoteurs (aucune mesure ni base commune établie)",
    "MER": "RFG", "YTD return": "rendement depuis le 1er janv.", "AUM": "actif sous gestion",
    "SAME_VALUE": "MÊME_VALEUR", "DIFFERS (both kept; the page value is the sourced one)": "DIFFÈRE (les deux sont conservées ; la valeur de la page est la valeur sourcée)",
    "NOT_COMPARED (different dates and unknown basis)": "NON_COMPARÉ (dates différentes et base inconnue)", "NOT_COMPARED (owner date not given)": "NON_COMPARÉ (date du propriétaire non indiquée)",
    "HISTORICAL_UNVERIFIED (owner message, recorded 2026-11-04)": "HISTORIQUE_NON_VÉRIFIÉ (message du propriétaire, enregistré le 2026-11-04)",
    "At Manager's discretion (product page)": "À la discrétion du gestionnaire (page du produit)",
    "N/A (as published; the page does not say whether foreign-currency exposure is hedged — not inferred)": "S.O. (tel que publié ; la page ne dit pas si l'exposition aux devises étrangères est couverte — non déduit)",
    "Seeks to hedge the U.S. dollar value of its portfolio to the Canadian dollar at all times (as published; only the U.S. dollar value is stated as hedged — other currencies are not inferred)":
        "extrait original (anglais) : « Seeks to hedge the U.S. dollar value of its portfolio to the Canadian dollar at all times » (seule la valeur en dollars américains est indiquée comme couverte — les autres devises ne sont pas déduites)",
    "VERIFIED_SPONSOR_PAGE (archived owner packet)": "VÉRIFIÉE_PAGE_DU_PROMOTEUR (paquet archivé du propriétaire)", "REPORTED_MER_AND_TER (components, not summed)": "RFG_ET_RFO_PUBLIÉS (composantes, non additionnées)",
    "REFUSED (no complete holdings)": "REFUSÉ (aucun portefeuille complet)",
    "collateral holdings and swap positions": "titres en garantie et positions de swap", "swap fee actually charged and whether it is inside the MER": "frais de swap réellement facturés et leur inclusion éventuelle dans le RFG",
    "tax character of distributions": "nature fiscale des distributions", "a common-date return series comparable across sponsors": "une série de rendements à date commune comparable entre promoteurs",
    "contents of the held NRGY units in the direct table (the sponsor's underlying table is separate)": "contenu des parts NRGY détenues dans le tableau direct (le tableau sous-jacent du promoteur est distinct)",
    "Canadian energy index (S&P/TSX Capped Energy Index, total return) via a total return swap": "Indice canadien de l'énergie (S&P/TSX Capped Energy Index, rendement total) par un swap de rendement total",
    "Canadian oil & gas equities (equal-weight index) with covered-call writing; part held through Global X NRGY": "Actions canadiennes du pétrole et du gaz (indice équipondéré) avec vente d'options d'achat couvertes ; une partie détenue via Global X NRGY",
    "Uranium miners, explorers and uranium-related companies; the page states up to 25% may provide direct exposure to the price of uranium": "Sociétés minières, d'exploration et liées à l'uranium ; la page indique que jusqu'à 25 % peuvent offrir une exposition directe au prix de l'uranium",
    "Copper-producer equities listed on select North American exchanges (Solactive North American Listed Copper Producers Index)": "Actions de producteurs de cuivre cotées sur certaines bourses nord-américaines (Solactive North American Listed Copper Producers Index)",
    "every lead field matches the archived page (2026-11-05 snapshot). The page shows 'Last Trade: November 4, 2026', not the earlier October 31 label; price fields are still not admitted because the header and the dated closing price disagree":
        "chaque champ de la piste correspond à la page archivée (instantané du 2026-11-05). La page affiche « Last Trade: November 4, 2026 », et non l'ancienne mention du 31 octobre ; les champs de cours restent non admis, car l'en-tête et le cours de clôture daté divergent",
    "the page names the issuer only; the share class (TECK.B vs TECK.A) is not stated": "la page ne nomme que l'émetteur ; la catégorie d'actions (TECK.B ou TECK.A) n'est pas indiquée",
    "exposure": "exposition", "OWNER_LEAD_CONFIRMED_BY_ARCHIVED_PAGE": "PISTE_DU_PROPRIÉTAIRE_CONFIRMÉE_PAR_LA_PAGE_ARCHIVÉE",
})
PAT.extend([
    (r"^not dated on the page; page snapshot (.+) UTC$", lambda m: f"non datée sur la page ; instantané de la page {m[1]} UTC"),
    (r"^as at (\S+) \(sponsor's stated period\)$", lambda m: f"au {m[1]} (période indiquée par le promoteur)"),
    (r"^price and premium/discount fields: the header shows 'Last Close' (\S+) while 'Closing Price' as at (\S+) is (\S+) on the same page — not admitted$",
     lambda m: f"champs de cours et de prime/escompte : l'en-tête indique « Last Close » {_LOC(m[1])} alors que « Closing Price » au {m[2]} est {_LOC(m[3])} sur la même page — non admis"),
    (r"^(-?[\d.]+) \(reported as of (\S+), basis (\w+)\)$", lambda m: f"{_LOC(m[1])} (déclaré au {m[2]}, base {'INCONNUE' if m[3] == 'UNKNOWN' else m[3]})"),
    (r"^([\d.]+) × CAD 100m \(date not given(, approximate)?\)$", lambda m: f"{_LOC(m[1])} × 100 M CAD (date non indiquée{', approximatif' if m[2] else ''})"),
    (r"^(-?[\d.]+) \(as at (\S+)\)$", lambda m: f"{_LOC(m[1])} (au {m[2]})"), (r"^(-?[\d.]+) \(as at (\S+), sponsor table\)$", lambda m: f"{_LOC(m[1])} (au {m[2]}, tableau du promoteur)"),
    (r"^CAD ([\d,]+) \(as at (\S+), all classes\)$", lambda m: f"{_LOC(m[1])} CAD (au {m[2]}, toutes catégories)"),
    (r"^(Monthly|Annually) \(if any\) \(product page, distribution metrics as at (\S+)\)$", lambda m: f"{'Mensuelle' if m[1] == 'Monthly' else 'Annuelle'} (le cas échéant) (page du produit, indicateurs de distribution au {m[2]})"),
    (r"^PARTIAL as of (\S+) \(top 10\)$", lambda m: f"PARTIEL au {m[1]} (10 principales)"), (r"^SWAP_REFERENCE_ONLY \(top 10, (\S+)\)$", lambda m: f"RÉFÉRENCE_DU_SWAP_SEULEMENT (10 principales, {m[1]})"),
    (r"^(\S+) tables; NAV (\S+); MER/TER (\S+)$", lambda m: f"tableaux {m[1]} ; VL {m[2]} ; RFG/RFO {m[3]}"),
    (r"^holdings beyond the top 10 \(([\d.]+)% not shown\)$", lambda m: f"positions au-delà des 10 principales ({_LOC(m[1])} % non affichés)"),
    (r"^one line on the page: ticker (\S+), CUSIP (\S+), currency CAD; no other class line \(such as a USD '\.U' line\) is shown(; 'Corporate Class' is part of the fund's own name on the page)?; net assets are stated for all classes together, so they are not a per-line figure$",
     lambda m: f"une seule ligne sur la page : symbole {m[1]}, CUSIP {m[2]}, devise CAD ; aucune autre catégorie (comme une ligne « .U » en USD) n'est affichée{' ; « Corporate Class » fait partie du nom même du fonds sur la page' if m[3] else ''} ; l'actif net est indiqué pour toutes les catégories ensemble, ce n'est donc pas un chiffre par ligne"),
    (r"^(\d{4}-\d{2}-\d{2}) CAD ([\d.,]+)$", lambda m: f"{m[1]} {_LOC(m[2])} CAD"), (r"^(\d{4}-\d{2}-\d{2}) (-?[\d.]+)%$", lambda m: f"{m[1]} {_LOC(m[2])} %"),
    (r"^(\w+(?:\.\w)?): PARTIAL snapshot \((\S+)\)$", lambda m: f"{m[1]} : instantané PARTIEL ({m[2]})"), (r"^different snapshot dates (\S+) vs (\S+)$", lambda m: f"dates d'instantané différentes : {m[1]} et {m[2]}"),
    (r"^(\w+): no holdings$", lambda m: f"{m[1]} : aucune position"), (r"^(\w+): structure (\S+) \(economic exposure is not ordinary holdings\)$", lambda m: f"{m[1]} : structure {m[2]} (une exposition économique n'est pas un portefeuille ordinaire)"),
    (r"^cash and equivalents (\d{1,2}) (Jun|Sep|Dec|Mar) (\d{4})$", lambda m: f"trésorerie et équivalents au {m[1]} {dict(Jun='juin', Sep='sept.', Dec='déc.', Mar='mars')[m[2]]} {m[3]}"),
])
STATUS_FR = {"REFERENCED_DOCUMENT_UNAVAILABLE": "DOCUMENT_RÉFÉRENCÉ_INDISPONIBLE (document cité, non récupéré)", "NOT_RETRIEVED": "NON_RÉCUPÉRÉ",
             "TERM_NOT_FOUND_IN_REVIEWED_DOCUMENTS": "CLAUSE_NON_TROUVÉE_DANS_LES_DOCUMENTS_EXAMINÉS", "UNSOURCED": "NON_SOURCÉ"}
_C = [(re.compile(p), f) for p, f in PAT]


def fr(s):
    if not isinstance(s, str) or not s:
        return s
    if s in EXACT:
        return EXACT[s]
    for p, f in _C:
        m = p.match(s)
        if m:
            return f(m)
    return s


# R03-43 xl: page-only French for engine rule sentences that pages showed in English (files keep calling fr(), so their bytes do not change)
PAGE_EXACT = {
    "A release in a later period cannot pay an earlier period's obligation or repair an earlier shortfall.":
        "Un déblocage dans une période ultérieure ne peut ni payer l’obligation d’une période antérieure ni combler un manque antérieur.",
    "No automatic equity, borrowing, rollover or unrestricted release fills a gap.":
        "Aucune émission d’actions, aucun emprunt, aucun renouvellement ni aucun déblocage non restreint automatique ne comble un manque.",
    # R03-44 yj: the practice workspace's fixed product label (practice.LABEL), written into practice records as their note; pages only
    "FICTIONAL PRACTICE DATA: no real company, fund or filing": "DONNÉES D’EXERCICE FICTIVES\u00a0: aucune société, aucun fonds ni dépôt réels",
    # R03-48 wj (R0348-WJ-PRIOFR-01): the priority example's own question and model text (priority.fixture_interaction), shown in English
    # on the French page; display only (the analysis and its digest keep the English bytes)
    "value of x": "valeur de x", "value of y": "valeur de y", "margin = x + y − 100": "marge = x + y − 100",
}


class _Slot:
    """Stands for a match whose groups are replaced by sentinels: the template's own words can be set in French typography while the
    captured stored values keep their bytes."""
    def __init__(self, m):
        self.m = m; self.vals = []

    def _s(self, v):
        if v is None:
            return None
        self.vals.append(v); return f"\x02{len(self.vals) - 1}\x03"

    def __getitem__(self, k):
        return self._s(self.m[k])

    def group(self, *k):
        r = tuple(self._s(self.m.group(x)) for x in (k or (0,)))
        return r[0] if len(r) == 1 else r

    def groups(self, default=None):
        return tuple(self._s(v) if v is not None else default for v in self.m.groups())

    def groupdict(self, default=None):
        return {k: (self._s(v) if v is not None else default) for k, v in self.m.groupdict().items()}


def _untypo(s):
    return s.replace("’", "'").replace("\u00a0", " ")


def fr_page(s):
    """R03-43 xl: fr() for a PAGE, with the French typography of product-authored text (’ and U+00A0 before ; : ! ?).
    A whole-string translation (EXACT, PAGE_EXACT) is set in full. A pattern translation is set in its template words only: the stored
    values it captures are put back byte for byte, and if the template cannot be separated from its values the plain fr() result is
    returned. Untranslated text is returned unchanged. Files and replayed records (workbooks, research briefs, packages) keep calling fr()."""
    from v9.delta.frtypo import fr as _typo
    if not isinstance(s, str) or not s:
        return s
    if s in EXACT:
        from v9.delta.frtypo import quoted_from as _qf                             # R03-43 xf2 (IR43-S2-02): source quotations keep their bytes
        return _typo(EXACT[s], keep=_qf(EXACT[s], s))
    if s in PAGE_EXACT:
        return PAGE_EXACT[s]
    for p, f in _C + _PAGE_C:                                              # R03-51 xj: + page-only patterns (files keep calling fr())
        m = p.match(s)
        if m:
            plain = f(m)
            try:
                slot = _Slot(m); tpl = f(slot)
                if not isinstance(tpl, str):
                    return plain
                out = _typo(re.sub("\x02(\\d+)\x03", lambda k: "{" + k.group(1) + "}", tpl))
                out = re.sub(r"\{(\d+)\}", lambda k: slot.vals[int(k.group(1))], out) if "{" not in tpl else None
            except Exception:                                              # a template that computes on its values: plain translation
                return plain
            return out if out is not None and _untypo(out) == _untypo(plain) and len(out) >= len(plain) else plain
    return s


def _unit_page(m, k):
    """R03-52 xj (R0352-XJ-FRUNIT-01): group k of a page pattern match, a money unit: '<CCY> units|thousands|millions|billions' is product
    vocabulary and is written in French ('unités de USD'); any other unit text is a stored value and keeps its bytes (m[k], a slot under
    fr_page's typography pass)."""
    real = m.m[k] if isinstance(m, _Slot) else m[k]
    u = re.fullmatch(r"([A-Z]{3}) (units|thousands|millions|billions)", real or "")
    if u is None:
        return m[k]
    from v9.delta.thesis_view import unit_fr
    return unit_fr(real, u[1])


# R03-51 xj (R0351-XJ-FRMARGIN-01): the binding-period consequence for a case whose unit is not "<CCY> millions" (e.g. the practice question's
# "USD units") was shown in English on French pages. PAGE ONLY: fr() (files, workbooks, briefs, packages) is unchanged, so no exported byte changes.
# The unit text is kept as stored. Tried after every fr() pattern, so a "... millions" sentence keeps its existing translation.
_PAGE_C = [(re.compile(p), f) for p, f in (
    (r"^(\S+): margin (-?[\d.]+) (.+?) — the condition holds with this margin; a change larger than the margin in this period breaks it$",
     lambda m: f"{m[1]} : marge de {m[2]} {_unit_page(m, 3)} — la condition tient avec cette marge ; un changement plus grand que la marge dans cette période la fait échouer"),
    (r"^(\S+): margin (-?[\d.]+) (.+?) — unmet funding requirement of ([\d.]+) \(not money held; no new financing assumed\)$",
     lambda m: f"{m[1]} : marge de {m[2]} {_unit_page(m, 3)} — besoin de financement non couvert de {m[4]} (pas un solde détenu ; aucun nouveau financement supposé)"),
)]


def fr_join(s, sep="; "):
    """A list joined in English (e.g. 'a; b; c'): translate item by item."""
    return sep.join(fr(x.strip()) for x in s.split(sep)) if isinstance(s, str) else s

# R03-6: CNQ case v3 (Q3 2026 information, periods re-based to 30 Sep)
EXACT.update({
    "linear (3 of 12 months)": "linéaire (3 mois sur 12)", "operating cash back-loaded (20% by December)": "trésorerie d'exploitation tardive (20 % à décembre)",
    "capex front-loaded (30% by December)": "investissements anticipés (30 % à décembre)",
    "9M 2026 net expenditures on PP&E + E&E (cash-flow statement)": "dépenses nettes 9 mois 2026 en PP&E + E&E (tableau des flux de trésorerie)",
    "9M 2026 net capital expenditures (non-GAAP)": "dépenses en immobilisations nettes 9 mois 2026 (non conforme aux PCGR)",
    "shown; the split between operating and acquisition capital is not stated": "présenté ; la répartition entre capital d'exploitation et d'acquisition n'est pas indiquée",
    "Buybacks at the 9M 2026 pace (policy, not contractual)": "Rachats au rythme des 9 mois 2026 (politique, non contractuel)",
    "non-revolving term facility (due December 2027)": "facilité à terme non renouvelable (échéance décembre 2027)",
    "Q3 2026 report filed (new information); same condition and scenario policy; periods re-based to 30 Sep": "Rapport du T3 2026 déposé (nouvelle information) ; même condition et même politique de scénario ; périodes recalées au 30 sept.",
})
PAT.extend([
    (r"^annualized ×4/3 = ([\d.,]+) as an ASSUMPTION candidate \(not issuer guidance\)$", lambda m: f"annualisé ×4/3 = {m[1]} comme HYPOTHÈSE candidate (pas une orientation de l'émetteur)"),
    (r"^rest of the Y2 principal \(([\d.]+) debt \+ ([\d.]+) other liabilities\); dates not stated — tested before and after$", lambda m: f"reste du principal A2 ({m[1]} de dette + {m[2]} d'autres passifs) ; dates non indiquées — testé avant et après"),
])
EXACT["the split of 9M net capital expenditures (6,316) between operating and acquisition capital is not in the Q3 text (searched); the 2026 forecasts were not restated"] = \
    "la répartition des dépenses en immobilisations nettes sur 9 mois (6 316) entre capital d'exploitation et d'acquisition ne figure pas au T3 (recherché) ; les orientations 2026 n'ont pas été reprises"
_C.extend((re.compile(p), f) for p, f in PAT[-2:])                  # the compiled list was built before this R03-6 block

EXACT.update({
    "period re-basing and checkpoint allocation (Jul–Jun, 6/12 → Oct–Sep, 3/12): method consequence, not new information": "recalage des périodes et répartition au point de contrôle (juil.–juin, 6/12 → oct.–sept., 3/12) : conséquence de méthode, pas une nouvelle information",
    "dividend base: declared 5 Nov × 30 Sep shares (5,113.81) instead of 6 Aug basis (5,153.35)": "base des dividendes : déclaré le 5 nov. × actions au 30 sept. (5 113,81) au lieu de la base du 6 août (5 153,35)",
    "interest buckets at 30 Sep (964 / 734) instead of 30 Jun (979 / 790)": "tranches d'intérêts au 30 sept. (964 / 734) au lieu du 30 juin (979 / 790)",
    "principal buckets at 30 Sep (debt 1,772 / 4,254; other 339 / 286) instead of 30 Jun (2,214 / 4,320; 363 / 292)": "tranches de principal au 30 sept. (dette 1 772 / 4 254 ; autres 339 / 286) au lieu du 30 juin (2 214 / 4 320 ; 363 / 292)",
    "opening cash 30 Sep 2026 (4,516) instead of 30 Jun (2,618)": "trésorerie d'ouverture au 30 sept. 2026 (4 516) au lieu du 30 juin (2 618)",
    "same-cutoff correction (v4): Q3 undrawn facilities; U-capex label; dated capex carry-forward": "correction à la même date limite (v4) : facilités non tirées du T3 ; libellé U-capex ; report daté de l'orientation d'investissement",
})

# R03-11: explanations of the new research pages (exact strings; values stay in the patterns below)
EXACT.update({
    "A shortfall is an unmet funding requirement under the stated inputs, not a reported negative bank balance.": "Un manque est un besoin de financement non couvert selon les données indiquées, pas un solde bancaire négatif publié.",
    "Annual inputs give period-end results only; no date inside a period is implied unless a dated check is shown.": "Des données annuelles ne donnent que des résultats de fin de période ; aucune date à l'intérieur d'une période n'est impliquée sans contrôle daté affiché.",
    "Undrawn facilities are not cash; drawing them would be new financing, which the condition excludes.": "Les facilités non tirées ne sont pas de la trésorerie ; les tirer serait un nouveau financement, que cette condition exclut.",
    "Tested runs are counts, not probabilities.": "Les essais testés sont des décomptes, pas des probabilités.",
    "Each restricted account pays only its own eligible use, capped by release, balance and eligible amount, before operations. Everything else falls on operations. The engine does not search other allocations, so a failure is failure of this rule, not of every possible allocation.": "Chaque compte affecté ne paie que son propre usage admissible, plafonné par le déblocage, le solde et le montant admissible, avant l'exploitation. Tout le reste revient à l'exploitation. Le moteur ne cherche pas d'autres répartitions : un échec est l'échec de cette règle, pas de toute répartition possible.",
    "This case discloses no restricted accounts; all usable cash is one pool.": "Ce dossier ne présente aucun compte affecté ; toute la trésorerie utilisable forme une seule réserve.",
    "changing this answer changes the condition status": "changer cette réponse change le statut de la condition",
    "changing this answer changes the earliest failed payment": "changer cette réponse change le premier paiement non couvert",
    "it moves a margin but not the status or the earliest failure": "elle déplace une marge mais pas le statut ni le premier manque",
    "it moves the end balance but cannot repair an earlier failed payment": "elle déplace le solde final mais ne peut pas réparer un paiement antérieur non couvert",
    "it moves the end balance; the tightest tested point does not change": "elle déplace le solde final ; le point testé le plus serré ne change pas",
    "its alternatives produce identical modeled values in this domain": "ses alternatives produisent des valeurs modélisées identiques dans ce domaine",
    "no alternatives are recorded for this question; it stays unknown and no value is invented": "aucune alternative n'est enregistrée pour cette question ; elle reste inconnue et aucune valeur n'est inventée",
    "exhaustive only over the tested assignments listed; nothing is claimed about any other value": "exhaustif seulement sur les affectations testées listées ; rien n'est affirmé sur toute autre valeur",
    "category order, then ties. No universal score across conditions or currencies.": "ordre des catégories, puis égalités. Aucun score universel entre conditions ou devises.",
    "These columns use the same documents; they are not independent corroboration of each other.": "Ces colonnes utilisent les mêmes documents ; elles ne se corroborent pas de façon indépendante.",
    "Some documents are shared; only the listed documents are independent between columns.": "Certains documents sont partagés ; seuls les documents listés sont indépendants entre colonnes.",
    "The columns share no document.": "Les colonnes ne partagent aucun document.",
    "the saved board is unchanged; accepting a rebase of a draft board would not accept its financial facts": "le tableau enregistré reste inchangé ; accepter le rebasage d'un tableau de brouillon n'accepterait pas ses faits financiers",
    "not on a common basis: no arithmetic between these columns": "pas sur une base commune : aucune arithmétique entre ces colonnes",
    "The stored Q2 2026 replay case cites the later Q3 2026 report in seven places. The Q2 report itself states every value; this draft proposes the Q2 citations without changing any number.": "Le dossier de reconstitution du T2 2026 cite le rapport ultérieur du T3 2026 à sept endroits. Le rapport du T2 indique lui-même chaque valeur ; ce brouillon propose les citations du T2 sans changer aucun chiffre.",
    "FY2026 issuer forecasts stated 6 Aug 2026 (Q2 MD&A) and not restated in the Q3 documents, carried into Y1–Y2: operating capital 5990 + net acquisition capital 1526 = 7516 (net capital basis); a dated ASSUMPTION, not 2027–2028 guidance": "prévisions 2026 de l'émetteur (rapport de gestion T2, 6 août 2026), non reprises dans les documents du T3, reportées en A1–A2 : capital d'exploitation 5990 + capital d'acquisition net 1526 = 7516 (base nette) ; une HYPOTHÈSE datée, pas une indication pour 2027–2028",
    "the instrument split of the 1-year and 1–2-year buckets is located": "la répartition par instrument des tranches à 1 an et 1–2 ans est trouvée",
    "completed; nothing to do": "terminée ; rien à faire",
    "still running; check back or cancel it": "toujours en cours ; revenez plus tard ou annulez-la",
    "no output was written; retry this draft computation (retrying is idempotent)": "aucune sortie écrite ; relancez ce calcul de brouillon (une reprise est idempotente)",
    "no output was written; preview the copy again to confirm it (a restart is not fresh authority)": "aucune sortie écrite ; prévisualisez de nouveau la copie pour la confirmer (un redémarrage n'est pas une autorité nouvelle)",
    "a verified copy exists; open it on the workbook page. To recalculate it, run the workbook retry; no new approval is created": "une copie vérifiée existe ; ouvrez-la à la page du classeur. Pour la recalculer, lancez la reprise du classeur ; aucune nouvelle approbation n'est créée",
    "a partial file from this operation exists and will be replaced safely by a new preview and confirmation of the same copy": "un fichier partiel de cette opération existe et sera remplacé sans risque par un nouvel aperçu et la confirmation de la même copie",
    "another file is at the destination; nothing was overwritten. Remove or rename it, then preview the copy again": "un autre fichier occupe la destination ; rien n'a été écrasé. Retirez-le ou renommez-le, puis prévisualisez de nouveau la copie",
    "cross-sponsor return comparison stays unavailable unless dates, price or NAV basis, split adjustments and reinvestment conventions are aligned": "la comparaison de rendements entre gestionnaires reste indisponible tant que les dates, la base prix ou VNI, les ajustements de fractionnement et les conventions de réinvestissement ne sont pas alignés",
})
_R311 = [
    (r"^Fictional top-holdings disclosure: (\d+(?:[.,]\d+)?) % of the fund is not shown\.$",                                    # R03-52 xj (R0352-XJ-FRTXT-01)
     lambda m: f"Publication fictive des principales positions\u00a0: {m.group(1).replace('.', ',')}\u00a0% du fonds n’est pas montré."),
    (r"^(\d+) of (\d+) tested assignments pass\. A count over a finite list is not a probability\.$", lambda m: f"{m.group(1)} des {m.group(2)} affectations testées passent. Un décompte sur une liste finie n'est pas une probabilité."),
    (r"^a complete dated (\S+) table for (\S+) \(as of (\S+) or later\); (\S+) of 100 is not shown$", lambda m: f"un tableau {m.group(1)} complet et daté pour {m.group(2)} (au {m.group(3)} ou après) ; {m.group(4)} sur 100 n'est pas présenté"),
    (r"^which share class (\S+) holds for the lines marked class not stated$", lambda m: f"quelle catégorie d'actions {m.group(1)} détient pour les lignes marquées catégorie non indiquée"),
    (r"^(\S+) swap collateral statements; pending permitted delivery \(the challenged sponsor endpoints are not retried\)$", lambda m: f"relevés de garantie du swap {m.group(1)} ; en attente d'une livraison permise (les adresses contestées du gestionnaire ne sont pas réessayées)"),
    (r"^(.+): (\d+\S*) financial field\(s\) differ$", lambda m: m.group(0)),
    (r"^(\d+) financial field\(s\) differ$", lambda m: f"{m.group(1)} champ(s) financier(s) différent(s)"),
    (r"^(\d+) citation\(s\) have no located replacement published by the cutoff$", lambda m: f"{m.group(1)} citation(s) sans remplacement localisé publié avant la date limite"),
    (r"^the proposed case still cites (\d+) source\(s\) after its information cutoff$", lambda m: f"le dossier proposé cite encore {m.group(1)} source(s) après sa date limite d'information"),
]
PAT.extend(_R311)
_C.extend((re.compile(p), f) for p, f in _R311)

# R03-48 wr (R0348-WR-NEXTSOURCE-FR-01): French for the two PROPOSED Canadian card phrases (HXE next source, ZGD unknown). They take effect only if
# the owner applies the proposed catalog patch; until then no stored catalog contains them, so no page changes.
EXACT.update({
    "quarterly portfolio disclosure as at 2026-09-30 (collateral and swap positions nearest the cutoff); the 2026 interim report (positions at 2026-06-30) is archived":
        "divulgation trimestrielle du portefeuille au 2026-09-30 (garanties et positions de swap les plus proches de la date limite) ; le rapport intermédiaire 2026 (positions au 2026-06-30) est archivé",
    "holdings near the cutoff: the 2026 semi-annual management report of fund performance (period ended 2026-06-30) has not been retrieved":
        "positions proches de la date limite : le rapport semestriel de la direction sur le rendement du fonds 2026 (période close le 2026-06-30) n'a pas été récupéré",
})
