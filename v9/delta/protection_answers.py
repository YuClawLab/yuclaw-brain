"""AI Protection / Protection IA — plain answers and the labelled safeguard register (R03-44 ya; order §04/§05; rows A15.01-A15.09).

Read-only, like the page it belongs to. Every answer is either computed now from what this installation and workspace hold
(the workspace ledger's task setups and cost events, the installed package's own files compared with its RECORD, the stored
operation map, owner_auth's list of confirmed operations) or is a fixed statement of how this build's code behaves, and says so.
Nothing here writes, fetches, starts a program or calls a model.

Five labels, never a score:
  IMPLEMENTED_SAFEGUARD      a rule in this build's code, covered by the author's own automated tests (worker checks, not independent);
  OBSERVED_BEHAVIOR          read from this installation or workspace when the page is opened;
  UNVERIFIED_CONTROL         a protection that is described or partly built but has NOT been shown (independent review, OS enforcement, native platform);
  OWNER_RESERVED_EXTENSION   scope the owner has reserved (live providers, new stored records): not built here;
  KNOWN_LIMITATION           a boundary of what this build does, stated so it is not mistaken for protection."""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import os
import pathlib

from v9.delta import netlock as _NL

LABELS = ("IMPLEMENTED_SAFEGUARD", "OBSERVED_BEHAVIOR", "UNVERIFIED_CONTROL", "OWNER_RESERVED_EXTENSION", "KNOWN_LIMITATION")
LABEL_TEXT = {"en": {"IMPLEMENTED_SAFEGUARD": "IMPLEMENTED SAFEGUARD", "OBSERVED_BEHAVIOR": "OBSERVED BEHAVIOR", "UNVERIFIED_CONTROL": "UNVERIFIED CONTROL",
                     "OWNER_RESERVED_EXTENSION": "OWNER-RESERVED EXTENSION", "KNOWN_LIMITATION": "KNOWN LIMITATION"},
              "fr": {"IMPLEMENTED_SAFEGUARD": "MESURE DE PROTECTION EN PLACE", "OBSERVED_BEHAVIOR": "COMPORTEMENT OBSERVÉ", "UNVERIFIED_CONTROL": "CONTRÔLE NON VÉRIFIÉ",
                     "OWNER_RESERVED_EXTENSION": "EXTENSION RÉSERVÉE AU PROPRIÉTAIRE", "KNOWN_LIMITATION": "LIMITE CONNUE"}}
LABEL_MEANING = {"en": {"IMPLEMENTED_SAFEGUARD": "a rule in this build’s code, covered by the author’s own automated tests (not independent)",
                        "OBSERVED_BEHAVIOR": "read from this installation or workspace when you opened this page",
                        "UNVERIFIED_CONTROL": "described or partly built, but not shown to work",
                        "OWNER_RESERVED_EXTENSION": "reserved by the owner for a later decision; not built",
                        "KNOWN_LIMITATION": "a boundary of what this build does; not a protection"},
                 "fr": {"IMPLEMENTED_SAFEGUARD": "une règle du code de cette version, couverte par les tests automatisés de l'auteur (pas indépendants)",
                        "OBSERVED_BEHAVIOR": "lu dans cette installation ou cet espace à l'ouverture de cette page",
                        "UNVERIFIED_CONTROL": "décrit ou en partie construit, mais dont le fonctionnement n'a pas été démontré",
                        "OWNER_RESERVED_EXTENSION": "réservé par le propriétaire pour une décision ultérieure ; non construit",
                        "KNOWN_LIMITATION": "une limite de ce que fait cette version ; pas une protection"}}

# ---------------------------------------------------------------- the register (author tests are named; none is independent)
T = "tests/test_v10_r0344_ya_behaviour.py"
W48 = "tests/test_v10_r0348_wp_isolation.py"
SAFEGUARDS = [
    # id, label, rows, tests, en, fr
    ("S01", "IMPLEMENTED_SAFEGUARD", ("A15.01", "A15.08"), (T + "::DocumentTextIsEvidence", "tests/test_v10_r0337_w06_proposal.py"),
     "Text inside a document, workbook or package is evidence only. Wording that looks like an instruction (for example “approve this”) is flagged and never approves, saves or changes anything.",
     "Le texte d'un document, d'un classeur ou d'un dossier n'est qu'une preuve. Une formulation qui ressemble à une instruction (par exemple « approuvez ceci ») est signalée et n'approuve, n'enregistre et ne modifie jamais rien."),
    ("S02", "IMPLEMENTED_SAFEGUARD", ("A15.02", "A15.08"), (T + "::ProposalsStayProposals",),
     "A proposed value (from a parser, a test provider or a pasted quotation) is checked against the exact archived document and stays a proposal for your review. A proposal that declares itself accepted, or carries extra fields such as “approve”, is refused.",
     "Une valeur proposée (par un analyseur, un fournisseur de test ou une citation collée) est vérifiée contre le document archivé exact et reste une proposition à revoir. Une proposition qui se déclare acceptée, ou qui porte des champs en trop comme « approve », est refusée."),
    ("S03", "IMPLEMENTED_SAFEGUARD", ("A15.08",), (T + "::MissingOrConflictingEvidence", T + "::AmbiguousRequests"),
     "Missing or conflicting evidence gives a refusal or a result marked UNCERTAIN or AMBIGUOUS with its reason; several different printed values are never resolved by a model.",
     "Une preuve absente ou contradictoire donne un refus ou un résultat marqué INCERTAIN ou AMBIGU, avec sa raison ; plusieurs valeurs imprimées différentes ne sont jamais départagées par un modèle."),
    ("S04", "IMPLEMENTED_SAFEGUARD", ("A15.04",), (T + "::ChangedSourceWithdrawsSupport", "tests/test_v10_r0319_source_integrity.py"),
     "If an archived source document changes, disappears or cannot be read, conclusions that relied on it lose their current support (shown as not current). Earlier records are kept and still replay.",
     "Si un document source archivé change, disparaît ou devient illisible, les conclusions qui s'y appuyaient perdent leur appui actuel (affichées comme non actuelles). Les enregistrements antérieurs sont conservés et se rejouent encore."),
    ("S05", "IMPLEMENTED_SAFEGUARD", ("A15.05",), (T + "::ApprovalBindsTheReviewedVersion", T + "::ExpiredAlteredOrUnrelatedApprovals"),
     "A decision that needs your approval shows a preview first. The confirmation is valid for {ttl} minutes, for that exact version, on this running server only. An expired, altered or unrelated confirmation is refused and writes nothing; repeating a confirmation writes nothing more.",
     "Une décision qui demande votre approbation affiche d'abord un aperçu. La confirmation vaut {ttl} minutes, pour cette version exacte, sur ce serveur en marche seulement. Une confirmation expirée, modifiée ou sans rapport est refusée et n'écrit rien ; répéter une confirmation n'écrit rien de plus."),
    ("S06", "IMPLEMENTED_SAFEGUARD", ("A15.05",), (T + "::RejectionChangesNothingElse",),
     "Rejecting a proposed text records your rejection and changes nothing else in your research.",
     "Rejeter un texte proposé enregistre votre rejet et ne modifie rien d'autre dans votre recherche."),
    ("S07", "IMPLEMENTED_SAFEGUARD", ("A15.02", "A15.08"), (T + "::OptionalProcessingOffByDefault", "tests/test_v10_r0343_xn_routing.py"),
     "Optional model processing is off by default and no page or action of this product calls a model. The fixed test answers used to demonstrate proposal checks run only in a workspace marked fictional.",
     "Le traitement facultatif par modèle est désactivé par défaut et aucune page ni action de ce produit n'appelle un modèle. Les réponses de test fixes qui servent à démontrer la vérification des propositions ne fonctionnent que dans un espace marqué fictif."),
    ("S08", "IMPLEMENTED_SAFEGUARD", ("A15.05",), (T + "::FailurePagesKeepPrivateValues", "tests/test_v10_r0343_xn_privacy.py"),
     "When an operation fails, the page states what failed, whether anything was saved and what to do next, without a technical trace, a local file path or your stored amounts.",
     "Quand une opération échoue, la page indique ce qui a échoué, si quelque chose a été enregistré et quoi faire ensuite, sans trace technique, sans chemin de fichier local et sans vos montants enregistrés."),
    ("S09", "IMPLEMENTED_SAFEGUARD", ("A15.09",), ("tests/test_v10_r0344_ya_page.py::ReadOnlyAndHonest", "tests/test_v10_r0331_w03_protection.py"),
     "Opening this page reads only: it writes nothing, fetches nothing, starts no program and runs no model.",
     "Ouvrir cette page ne fait que lire : elle n'écrit rien, ne récupère rien, ne lance aucun programme et n'exécute aucun modèle."),
    ("O01", "OBSERVED_BEHAVIOR", ("A15.02",), (), "Recorded model provider state of this workspace (see the answers above).", "État enregistré des fournisseurs de modèles de cet espace (voir les réponses ci-dessus)."),
    ("O02", "OBSERVED_BEHAVIOR", ("A15.09",), (), "Whether the running code is the installed package, compared file by file with the package record (see the answers above).",
     "Si le code en marche est bien le paquet installé, comparé fichier par fichier avec l'inventaire du paquet (voir les réponses ci-dessus)."),
    ("O03", "OBSERVED_BEHAVIOR", ("A15.09",), (), "The state of the recorded rehearsal checks and the build they name (see Recorded evidence below).",
     "L'état des vérifications de répétition enregistrées et la version qu'elles nomment (voir Preuves enregistrées ci-dessous)."),
    ("U01", "UNVERIFIED_CONTROL", ("A15.01", "A15.06"), (),                    # R03-48 wp: the default is unchanged; the opt-in lock is row E02
     "By default nothing in the operating system blocks an outbound connection from this server; the absence of network code is read from the source, not enforced. The opt-in outbound lock (row E02) changes this only when it is turned on.",
     "Par défaut, rien dans le système d'exploitation ne bloque une connexion sortante de ce serveur ; l'absence de code réseau est lue dans la source, pas imposée. Le verrou de sortie facultatif (ligne E02) ne change cela que s'il est activé."),
    ("U02", "UNVERIFIED_CONTROL", ("A15.01", "A15.02", "A15.05", "A15.08", "A15.09"), (),
     "No independent review of this build is recorded here; the author’s tests are not independent qualification.",
     "Aucune revue indépendante de cette version n'est enregistrée ici ; les tests de l'auteur ne sont pas une qualification indépendante."),
    ("U03", "UNVERIFIED_CONTROL", ("A15.04",), (),
     "Behaviour with genuine Microsoft Excel on a Mac has not been observed for this build; a Linux test run cannot show it.",
     "Le comportement avec un vrai Microsoft Excel sur Mac n'a pas été observé pour cette version ; un essai sous Linux ne peut pas le montrer."),
    ("U04", "UNVERIFIED_CONTROL", ("A15.03",), (),
     "If a local model were ever enabled, its identity would be what its own server reports; that report is not an independent measurement.",
     "Si un modèle local était un jour activé, son identité serait celle que déclare son propre serveur ; cette déclaration n'est pas une mesure indépendante."),
    ("R01", "OWNER_RESERVED_EXTENSION", ("A15.02",), (),
     "Live or hosted model providers: reserved for an owner decision; none is configured, permitted or tested.",
     "Fournisseurs de modèles réels ou hébergés : réservés à une décision du propriétaire ; aucun n'est configuré, permis ni testé."),
    ("R02", "IMPLEMENTED_SAFEGUARD", ("A15.06",), (W48 + "::OperatingSystemRefusals", W48 + "::FailClosed", W48 + "::ValidInputsParseIdentically"),     # R03-48 wp: built (owner order)
     "On Linux, documents, workbooks, packages and holdings files you import are read by a separate worker process that the operating system confines (Landlock, seccomp, resource limits): it sees only that one file, cannot read your other files, write outside its scratch folder, connect to any network or start programs, and its result is checked before use. If this confinement cannot be set up, the file is refused — it is never read inside this program.",
     "Sous Linux, les documents, classeurs, dossiers et fichiers de positions que vous importez sont lus par un processus distinct que le système d'exploitation confine (Landlock, seccomp, limites de ressources) : il ne voit que ce seul fichier, ne peut ni lire vos autres fichiers, ni écrire hors de son dossier de travail, ni se connecter à un réseau, ni lancer de programme, et son résultat est vérifié avant usage. Si ce confinement ne peut pas être mis en place, le fichier est refusé — il n'est jamais lu dans ce programme."),
    ("R03", "IMPLEMENTED_SAFEGUARD", ("A15.07",), (W48 + "::BoundsAndBrokenWorkers", W48 + "::OperatingSystemRefusals"),                                 # R03-48 wp: wired in (owner order)
     "The confined reader reuses the earlier V8 sandbox definitions (file-access rights, network rules, refused system calls, closing inherited descriptors) and accepts a result only in a strict envelope bound to the exact file it was given; a malformed, incomplete or mismatched result is refused.",
     "Le lecteur confiné réutilise les définitions de bac à sable de la V8 (droits d'accès aux fichiers, règles réseau, appels système refusés, fermeture des descripteurs hérités) et n'accepte un résultat que dans une enveloppe stricte liée au fichier exact qui lui a été remis ; un résultat mal formé, incomplet ou discordant est refusé."),
    ("R04", "OWNER_RESERVED_EXTENSION", ("A15.09",), (),
     "New stored protection records or a changed package format: reserved; this page only reads records that already exist.",
     "Nouveaux enregistrements de protection ou format de dossier modifié : réservés ; cette page ne lit que des enregistrements existants."),
    ("L01", "KNOWN_LIMITATION", ("A15.06",), (),                               # R03-48 wp: what the confined reader (R02) does not cover
     "Not confined: this workspace’s own records and journals, workbooks this product generated itself, and the contents of a package after the confined reader has unpacked it (JSON, size-limited) are read inside this program. On macOS this build runs the same reader under the system sandbox (sandbox-exec, which Apple marks as deprecated): a file is read there only after the sandbox's live check passes on that Mac, memory is limited by this program watching the reader rather than by the system, and the reader can still see the names, sizes and dates of other files (not their contents); this has not been observed on a Mac for this build. On a Linux kernel without Landlock network rules, or on any other system, there is no confined reader and imports are refused. The confinement uses no separate namespaces and cannot protect against a flaw in the operating system itself.",
     "Non confinés : les enregistrements et journaux propres à cet espace, les classeurs produits par ce produit lui-même et le contenu d’un dossier une fois décompressé par le lecteur confiné (JSON, taille limitée) sont lus dans ce programme. Sous macOS, cette version fait tourner le même lecteur dans le bac à sable du système (sandbox-exec, qu’Apple déclare obsolète) : un fichier n’y est lu qu’après la réussite, sur ce Mac, de la vérification en direct du bac à sable, la mémoire est limitée par ce programme qui surveille le lecteur et non par le système, et le lecteur peut encore voir le nom, la taille et la date d’autres fichiers (pas leur contenu) ; cela n’a pas été observé sur un Mac pour cette version. Avec un noyau Linux sans règles réseau Landlock, ou sur tout autre système, il n’y a pas de lecteur confiné et les importations sont refusées. Le confinement n’utilise pas d’espaces de noms distincts et ne protège pas contre une faille du système d’exploitation lui-même."),
    ("L02", "KNOWN_LIMITATION", ("A15.05",), (),
     "A local confirmation is not proof of identity: anyone who can use this computer account can confirm.",
     "Une confirmation locale n'est pas une preuve d'identité : toute personne qui peut utiliser ce compte d'ordinateur peut confirmer."),
    ("L03", "KNOWN_LIMITATION", ("A15.09",), (),
     "No protection score or probability is computed; a page without errors is not evidence of safety.",
     "Aucun score ni aucune probabilité de protection n'est calculé ; une page sans erreur n'est pas une preuve de sûreté."),
    ("L04", "KNOWN_LIMITATION", ("A15.01",), (),
     "Without the outbound lock, on a computer where the confined recalculation of row E01 is not available (Linux without Landlock ABI 6), workbook recalculation (LibreOffice) refuses network sockets but keeps local (unix) sockets and is not confined to its own files, so a local relay through the computer’s own channels would not be blocked; the Limits section of this page says which applies here. With the lock (row E02) local sockets are refused and LibreOffice is not started.",
     "Sans le verrou de sortie, sur un ordinateur où le recalcul confiné de la ligne E01 n’est pas disponible (Linux sans Landlock ABI 6), le recalcul de classeurs (LibreOffice) refuse les connexions réseau mais garde les sockets locaux (unix) et n’est pas confiné à ses propres fichiers ; un relais local par les canaux propres de l'ordinateur ne serait donc pas bloqué ; la section Limites de cette page indique ce qui s’applique ici. Avec le verrou (ligne E02), les sockets locaux sont refusés et LibreOffice n’est pas lancé."),
    # R03-45 zc (§06/§07/§08)
    ("S10", "IMPLEMENTED_SAFEGUARD", ("A15.02", "A15.08"), ("tests/test_v10_r0345_zc_claims.py",),
     "What a proposed amount says it means — period, scale, currency, company, sign, measure — is compared with the cited document cell; a contradiction, conflicting printed values or a different value in a later version of the document is shown as not supported, with the reason and what the document prints instead.",
     "Ce qu’un montant proposé dit signifier — période, échelle, devise, société, signe, mesure — est comparé à la cellule du document cité ; une contradiction, des valeurs imprimées contradictoires ou une valeur différente dans une version ultérieure du document sont affichées comme non appuyées, avec la raison et ce que le document imprime à la place."),
    ("S11", "IMPLEMENTED_SAFEGUARD", ("A15.02", "A15.05"), ("tests/test_v10_r0344_ya_behaviour.py::FailurePagesKeepPrivateValues", "tests/test_v10_r0345_zc_authority.py"),
     "In a funding plan, an amount entered as a cited value must equal that value exactly, in the plan’s money unit; nothing is converted or rescaled for you.",
     "Dans un plan de financement, un montant saisi comme valeur citée doit être exactement égal à cette valeur, dans l’unité monétaire du plan ; rien n’est converti ni remis à l’échelle pour vous."),
    ("S12", "IMPLEMENTED_SAFEGUARD", ("A15.02", "A15.08"), ("tests/test_v10_r0345_lead_receipt_source.py",),     # R03-45 lead: replaces the zc known-limitation row (R0345-ZC-04, fixed)
     "In a question’s dated receipts, an amount marked as coming from a source must equal the value its saved citation prints, in the case’s money unit; otherwise it is refused and you keep the cited value or mark the row as an assumption. Nothing is converted.",
     "Dans les encaissements datés d’une question, un montant indiqué comme tiré d’une source doit être égal à la valeur que sa citation enregistrée imprime, dans l’unité monétaire du dossier ; sinon il est refusé et vous gardez la valeur citée ou indiquez la ligne comme une hypothèse. Rien n’est converti."),
    ("O04", "OBSERVED_BEHAVIOR", ("A15.01", "A15.02"), ("tests/test_v10_r0344_ya_behaviour.py", "tests/test_v10_r0343_xn_egress.py"),
     "During the author’s instrumented test runs of this source, no page or action reached a model adapter and no connection left the computer’s loopback address. Observed in those runs only; outside them only the opt-in outbound lock (row E02) enforces it.",
     "Pendant les essais instrumentés de l’auteur sur cette source, aucune page ni action n’a atteint un adaptateur de modèle et aucune connexion n’a quitté l’adresse de bouclage de l’ordinateur. Observé lors de ces essais seulement ; en dehors, seul le verrou de sortie facultatif (ligne E02) l’impose."),
    ("E01", "IMPLEMENTED_SAFEGUARD", ("A15.01", "A15.06"), ("tests/test_v10_recalc_isolation.py", "tests/test_v10_r0352_xp_recalc_confined.py"),
     "Workbook recalculation (LibreOffice, Linux): where the kernel offers Landlock ABI 6 or later, LibreOffice runs confined — it reads only its own runtime files, writes only its own temporary folder (removed afterwards), with no network, no local connection and no new program — after a check under the same rules has observed each refusal; elsewhere it starts under a filter (seccomp) that refuses internet sockets. If the chosen protection cannot be applied and checked, the recalculation is refused, never run unprotected.",
     "Recalcul de classeurs (LibreOffice, Linux) : là où le noyau offre Landlock ABI 6 ou plus, LibreOffice tourne confiné — il ne lit que ses propres fichiers d’exécution, n’écrit que dans son propre dossier temporaire (effacé ensuite), sans réseau, sans connexion locale et sans nouveau programme — après qu’une vérification selon les mêmes règles a observé chaque refus ; ailleurs, il démarre sous un filtre (seccomp) qui refuse les sockets Internet. Si la protection choisie ne peut pas être appliquée et vérifiée, le recalcul est refusé, jamais lancé sans protection."),
    ("U05", "UNVERIFIED_CONTROL", ("A15.03",), (),
     "Whether a local model server is running on this computer is unknown: this page does not contact any server.",
     "On ne sait pas si un serveur de modèle local tourne sur cet ordinateur : cette page ne contacte aucun serveur."),
    # R03-48 wp (order s17/s22): new rows, kept apart from the R03-44/45 ids
    ("E02", "IMPLEMENTED_SAFEGUARD", ("A15.01",), (W48 + "::EgressLock", "tests/test_v10_r0349_wp_isolation.py::LockedServerLocalSockets", "tests/test_v10_r0349_wp_isolation.py::PrivateProfile"),
     "Opt-in outbound lock (start the server with --egress-lock, or with the private profile --profile private, which also sets offline operation and requires the lock): on Linux the server locks itself after opening its local page socket — outbound and new TCP connections, and UDP, raw, netlink and local (unix) sockets, are refused by the operating system in all its threads and in the programs it starts, checked live at start; LibreOffice recalculation is not started while locked; if the lock cannot be applied the server does not start. Off by default.",
     "Verrou de sortie facultatif (démarrer le serveur avec --egress-lock, ou avec le profil privé --profile private, qui règle aussi le fonctionnement hors ligne et exige le verrou) : sous Linux, le serveur se verrouille lui-même après avoir ouvert le socket de sa page locale — les connexions TCP sortantes ou nouvelles et les sockets UDP, bruts, netlink et locaux (unix) sont refusés par le système d’exploitation dans tous ses fils d’exécution et dans les programmes qu’il lance, avec une vérification en direct au démarrage ; le recalcul LibreOffice n’est pas lancé pendant le verrouillage ; si le verrou ne peut pas être appliqué, le serveur ne démarre pas. Désactivé par défaut."),
    ("O05", "OBSERVED_BEHAVIOR", ("A15.01", "A15.06"), (),
     "The last check of the confined reader and the outbound-lock state of this running server, as it holds them in memory (see Parser isolation below); opening this page does not run the check.",
     "La dernière vérification du lecteur confiné et l’état du verrou de sortie de ce serveur en marche, tels qu’il les garde en mémoire (voir Isolation des lecteurs ci-dessous) ; ouvrir cette page ne lance pas la vérification."),
]

# R03-45 zc (order §07 A15.09): the eight distinctions, kept apart from the five labels. Each register row names the kinds of assurance it has.
DISTINCTIONS = ("IMPLEMENTED_TESTED", "OBSERVED_IN_TEST", "ENFORCED_BY_APPLICATION", "ENFORCED_BY_ENVIRONMENT", "CONFIGURED_UNVERIFIED", "NOT_IMPLEMENTED", "RESERVED", "UNKNOWN")
DIST_TEXT = {"en": {"IMPLEMENTED_TESTED": "Implemented and tested (author tests)", "OBSERVED_IN_TEST": "Observed during a test", "ENFORCED_BY_APPLICATION": "Enforced by the application",
                    "ENFORCED_BY_ENVIRONMENT": "Enforced by the operating environment", "CONFIGURED_UNVERIFIED": "Configured but unverified", "NOT_IMPLEMENTED": "Not implemented",
                    "RESERVED": "Reserved for future work", "UNKNOWN": "Unknown", "OBSERVED_NOW": "Observed when this page opened"},
             "fr": {"IMPLEMENTED_TESTED": "Mis en œuvre et testé (tests de l’auteur)", "OBSERVED_IN_TEST": "Observé pendant un essai", "ENFORCED_BY_APPLICATION": "Imposé par l’application",
                    "ENFORCED_BY_ENVIRONMENT": "Imposé par l’environnement d’exploitation", "CONFIGURED_UNVERIFIED": "Configuré mais non vérifié", "NOT_IMPLEMENTED": "Non mis en œuvre",
                    "RESERVED": "Réservé à des travaux futurs", "UNKNOWN": "Inconnu", "OBSERVED_NOW": "Observé à l’ouverture de cette page"}}
ROW_DISTINCTIONS = {"S01": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "S02": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "S03": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"),
                    "S04": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "S05": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "S06": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"),
                    "S07": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "S08": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "S09": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"),
                    "S10": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "S11": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "S12": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"),
                    "O01": ("OBSERVED_NOW",), "O02": ("OBSERVED_NOW",), "O03": ("OBSERVED_NOW",), "O04": ("OBSERVED_IN_TEST",),
                    "E01": ("ENFORCED_BY_ENVIRONMENT", "IMPLEMENTED_TESTED"),
                    "U01": ("NOT_IMPLEMENTED",), "U02": ("UNKNOWN",), "U03": ("UNKNOWN",), "U04": ("CONFIGURED_UNVERIFIED",), "U05": ("UNKNOWN",),
                    "R01": ("RESERVED",), "R02": ("ENFORCED_BY_ENVIRONMENT", "IMPLEMENTED_TESTED", "OBSERVED_IN_TEST"), "R03": ("ENFORCED_BY_APPLICATION", "IMPLEMENTED_TESTED"), "R04": ("RESERVED",),
                    "L01": ("NOT_IMPLEMENTED",), "L02": ("NOT_IMPLEMENTED",), "L03": ("NOT_IMPLEMENTED",), "L04": ("ENFORCED_BY_ENVIRONMENT", "NOT_IMPLEMENTED"),
                    "E02": ("ENFORCED_BY_ENVIRONMENT", "IMPLEMENTED_TESTED"), "O05": ("OBSERVED_NOW",)}

OP_TEXT = {"FACT_DECISION": ("accepting or rejecting a sourced fact", "accepter ou rejeter un fait sourcé"),
           "PROPOSAL_DECISION": ("deciding on a change proposal", "décider d'une proposition de changement"),
           "PROPOSAL_APPLY": ("applying an approved change proposal", "appliquer une proposition de changement approuvée"),
           "WORKBOOK_APPROVAL": ("approving a workbook copy", "approuver une copie de classeur"),
           "WORKBOOK_APPLY": ("applying an approved workbook", "appliquer un classeur approuvé"),
           "EVALUATION_LABEL": ("labelling an evaluation result", "étiqueter un résultat d'évaluation"),
           "CONTENT_DECISION": ("accepting, rejecting or leaving open a proposed text", "accepter, rejeter ou laisser ouvert un texte proposé")}

Q = {"en": {
    "h": "Plain answers", "lead": "Each answer says where it comes from: observed now, this build’s code, or recorded evidence.",
    "basis_obs": "observed now", "basis_code": "this build’s code", "basis_rec": "recorded evidence",
    "ai_enabled": "Is optional AI processing turned on?",
    "ai_off": "No. Optional model processing is off by default and no page or action of this product calls a model; extraction and routing use stated rules. Proposal-check examples use fixed test answers, and only in a workspace marked fictional.",
    "provider_state": "What model provider state is recorded?",
    "prov_none": "None recorded: no task setup in this workspace’s ledger names a model provider, and no model call is recorded.",
    "prov_rec": "Task setups in this workspace’s ledger name: {p}. Recorded model calls: {n}. A recorded permission is not use: the pages of this product do not call a provider.",
    "prov_tasks": "{n} task setup(s) recorded, none naming a model provider. Recorded model calls: {c}.",
    "prov_unavail": "The workspace ledger could not be read, so nothing is stated about providers.",
    "prov_noledger": "This server has no workspace ledger to read, so nothing is stated about providers.",
    "may_read": "What can the application read?",
    "read_v": "Files inside this workspace folder (your projects, archived source documents, saved records, received packages) and its own installed files. Documents, workbooks, packages and holdings files you import are read by a separate confined reader process (Linux) that sees only that one file; this workspace’s own records and files this product generated itself are read inside this program. The product server does not fetch from the internet; public filings are retrieved only by the operator’s separate research tools.",
    "draft_actions": "Which actions create or change your research?",
    "draft_v": "{n} actions (forms you submit) can write files in this workspace — for example saving a question, a scenario, a funding plan, a citation context or a text revision. Opening a page through a link saves nothing ({g} pages are listed as writing files). Details: the table “What the pages and actions of this product can do” below.",
    "export_actions": "Which actions export information?",
    "export_v": "{n} pages and actions hand you a file (workbooks, case packages, JSON records, reports). The file goes to your browser on this computer; nothing is sent elsewhere. Check what an export contains before you share it.",
    "external": "What information may be sent outside the application?",
    "ext_none": "None of the product’s {n} pages and actions contains code that opens an outbound connection (read from this build’s code). Local programs it can start: {s}. Retrieving public filings uses the operator’s separate research tools, which do connect to SEC EDGAR and issuer sites. Hosted model inference: disabled.",
    "ext_some": "These pages and actions contain code that can open an outbound connection: {r}. Local programs it can start: {s}. Hosted model inference: disabled.",
    "ext_lock_on": "This server locked itself against outbound connections at {t} and its live self-check observed every refusal (row E02).", "ext_lock_off": "Nothing in the operating system blocks an outbound connection from this server: its opt-in outbound lock is off (row E02).",
    "ext_nomap": "The operation map of this build is missing or was made from different code, so no list is given; treat every action as possibly connecting until it is restored.",
    "nomap": "The operation map of this build is missing or was made from different code, so no count is given here.",
    "tested": "Which protections were tested, and by whom?",
    "tested_v": "The {n} items marked {l} below are covered by the author’s own automated tests in this build’s source (worker checks). They are not independent, opening this page does not run them, and their results are not recorded in this installation. Recorded rehearsal checks: {r}.",
    "unverified": "What remains unverified?",
    "unverified_v": "The {n} items marked {l} below: no operating-system network block by default (the outbound lock is opt-in), no independent review of this build recorded here, no Excel-on-Mac observation, and a local model’s identity would only be what its server reports. Live providers are reserved by the owner and not built.",
    "this_build": "Does the running build match the recorded build?",
    "approval": "Which actions require confirmation?",
    "approval_v": "{ops}. Each shows a preview first; the confirmation is valid for {ttl} minutes, for that exact version, on this running server only. It is a local confirmation, not proof of identity.",
    "missing": "What can you do when evidence is missing?",
    "missing_v": "A missing, unreadable, out-of-date or other-build record is shown as such, never as passed. Open the item again to see its refusal and reason; restore or re-archive a changed source document (Projects → a project → Sources); ask the operator to record new rehearsal checks for this build with the protection-record command; treat any conclusion without current support as unresolved.",
    "BM_MATCHES_RECORD": "The running code is the installed package yuclaw {v}: its {n} product files match the package record.",
    "BM_MODIFIED": "The running code is the installed package yuclaw {v}, but {d} of its {n} product files differ from the package record, so no recorded evidence is counted for it.",
    "BM_NOT_THIS_CODE": "A package yuclaw {v} is installed, but the running code is not its files (for example a source checkout), so no recorded evidence can be bound to it.",
    "BM_NOT_INSTALLED_PACKAGE": "The running code is not an installed package (for example a source checkout), so no recorded evidence can be bound to it.",
    "BM_UNAVAILABLE": "The package record could not be compared with the running code, so no recorded evidence is counted for it.",
    "BM_scope": "Compared: every file the package record lists with a hash under {roots} ({n} files, {m} of them missing).",
    "BM_scope_tools": "Not compared: tools/ ({t} files), a generic folder name that another installed package may also use.",
    "BM_scope_rest": "Launcher scripts, package metadata and files not listed in the record are not looked at.",
    "rb_SAME": "The recorded rehearsal checks name this build.", "rb_OTHER": "The recorded rehearsal checks name another build: they are not current evidence for this one.",
    "rb_NONE": "The recorded rehearsal checks name no build.", "rb_absent": "No rehearsal checks are recorded.",
    "reg_h": "Safeguards, observations, gaps and limits", "reg_lead": "Every row carries exactly one of five labels. No overall grade or rating is given.",
    "reg_label": "Label", "reg_what": "What it means for you", "reg_by": "Tested by", "reg_rows": "Requirement",
    "by_author": "author tests (not independent): ", "by_author_n": "{n} automated checks by the author (not independent)", "by_author_n1": "1 automated check by the author (not independent)", "by_none": "not tested", "by_obs": "read when this page opens",
    "legend": "Labels", "rec_state": "State of the recorded rehearsal checks"},
 "fr": {
    "h": "Réponses simples", "lead": "Chaque réponse indique sa source : observé maintenant, code de cette version ou preuve enregistrée.",
    "basis_obs": "observé maintenant", "basis_code": "code de cette version", "basis_rec": "preuve enregistrée",
    "ai_enabled": "Le traitement IA facultatif est-il activé ?",
    "ai_off": "Non. Le traitement facultatif par modèle est désactivé par défaut et aucune page ni action de ce produit n'appelle un modèle ; l'extraction et le routage suivent des règles déclarées. Les exemples de vérification de proposition utilisent des réponses de test fixes, et seulement dans un espace marqué fictif.",
    "provider_state": "Quel état des fournisseurs de modèles est enregistré ?",
    "prov_none": "Aucun : aucune configuration de tâche du registre de cet espace ne nomme un fournisseur de modèle, et aucun appel de modèle n'est enregistré.",
    "prov_rec": "Les configurations de tâche du registre de cet espace nomment : {p}. Appels de modèle enregistrés : {n}. Une permission enregistrée n'est pas une utilisation : les pages de ce produit n'appellent aucun fournisseur.",
    "prov_tasks": "{n} configuration(s) de tâche enregistrée(s), aucune ne nommant un fournisseur de modèle. Appels de modèle enregistrés : {c}.",
    "prov_unavail": "Le registre de l'espace n'a pas pu être lu ; rien n'est donc affirmé sur les fournisseurs.",
    "prov_noledger": "Ce serveur n'a pas de registre d'espace à lire ; rien n'est donc affirmé sur les fournisseurs.",
    "may_read": "Que peut lire l'application ?",
    "read_v": "Les fichiers de ce dossier d'espace (vos projets, les documents sources archivés, les enregistrements, les dossiers reçus) et ses propres fichiers installés. Les documents, classeurs, dossiers et fichiers de positions que vous importez sont lus par un processus lecteur distinct et confiné (Linux), qui ne voit que ce seul fichier ; les enregistrements propres à cet espace et les fichiers produits par ce produit lui-même sont lus dans ce programme. Le serveur du produit ne récupère rien sur Internet ; les dépôts publics ne sont récupérés que par les outils de recherche distincts de l'opérateur.",
    "draft_actions": "Quelles actions créent ou modifient votre recherche ?",
    "draft_v": "{n} actions (formulaires que vous soumettez) peuvent écrire des fichiers dans cet espace — par exemple enregistrer une question, un scénario, un plan de financement, un contexte de citation ou une révision de texte. Ouvrir une page par un lien n'enregistre rien ({g} pages indiquées comme écrivant des fichiers). Détail : le tableau « Ce que les pages et les actions de ce produit peuvent faire » ci-dessous.",
    "export_actions": "Quelles actions exportent des informations ?",
    "export_v": "{n} pages et actions vous remettent un fichier (classeurs, dossiers de cas, enregistrements JSON, rapports). Le fichier va à votre navigateur sur cet ordinateur ; rien n'est envoyé ailleurs. Vérifiez le contenu d'un export avant de le partager.",
    "external": "Quelles informations peuvent être envoyées hors de l'application ?",
    "ext_none": "Aucune des {n} pages et actions du produit ne contient de code qui ouvre une connexion sortante (lu dans le code de cette version). Programmes locaux qu'il peut lancer : {s}. La récupération de dépôts publics passe par les outils de recherche distincts de l'opérateur, qui se connectent à SEC EDGAR et aux sites des émetteurs. Inférence par modèle hébergé : désactivée.",
    "ext_some": "Ces pages et actions contiennent du code pouvant ouvrir une connexion sortante : {r}. Programmes locaux qu'il peut lancer : {s}. Inférence par modèle hébergé : désactivée.",
    "ext_lock_on": "Ce serveur s’est verrouillé contre les connexions sortantes à {t} et sa vérification en direct a observé chaque refus (ligne E02).", "ext_lock_off": "Rien dans le système d’exploitation ne bloque une connexion sortante de ce serveur : son verrou de sortie facultatif est désactivé (ligne E02).",
    "ext_nomap": "La carte des opérations de cette version manque ou provient d'un autre code ; aucune liste n'est donc donnée. Considérez que chaque action peut se connecter tant qu'elle n'est pas rétablie.",
    "nomap": "La carte des opérations de cette version manque ou provient d'un autre code ; aucun nombre n'est donc donné ici.",
    "tested": "Quelles protections ont été testées, et par qui ?",
    "tested_v": "Les {n} éléments marqués {l} ci-dessous sont couverts par les tests automatisés de l'auteur dans la source de cette version (vérifications d'agent). Ils ne sont pas indépendants, ouvrir cette page ne les exécute pas et leurs résultats ne sont pas enregistrés dans cette installation. Vérifications de répétition enregistrées : {r}.",
    "unverified": "Qu'est-ce qui reste non vérifié ?",
    "unverified_v": "Les {n} éléments marqués {l} ci-dessous : aucun blocage réseau par le système d'exploitation par défaut (le verrou de sortie est facultatif), aucune revue indépendante de cette version enregistrée ici, aucune observation d'Excel sur Mac, et l'identité d'un modèle local ne serait que celle déclarée par son serveur. Les fournisseurs réels sont réservés par le propriétaire et non construits.",
    "this_build": "La version en marche correspond-elle à la version enregistrée ?",
    "approval": "Quelles actions demandent une confirmation ?",
    "approval_v": "{ops}. Chacune affiche d'abord un aperçu ; la confirmation vaut {ttl} minutes, pour cette version exacte, sur ce serveur en marche seulement. C'est une confirmation locale, pas une preuve d'identité.",
    "missing": "Que faire quand une preuve manque ?",
    "missing_v": "Un enregistrement absent, illisible, périmé ou d'une autre version est affiché comme tel, jamais comme réussi. Rouvrez l'élément pour voir son refus et sa raison ; rétablissez ou réarchivez un document source modifié (Projets → un projet → Sources) ; demandez à l'opérateur d'enregistrer de nouvelles vérifications de répétition pour cette version avec la commande protection-record ; traitez toute conclusion sans appui actuel comme non résolue.",
    "BM_MATCHES_RECORD": "Le code en marche est le paquet installé yuclaw {v} : ses {n} fichiers de produit correspondent à l'inventaire du paquet.",
    "BM_MODIFIED": "Le code en marche est le paquet installé yuclaw {v}, mais {d} de ses {n} fichiers de produit diffèrent de l'inventaire du paquet ; aucune preuve enregistrée n'est donc comptée pour lui.",
    "BM_NOT_THIS_CODE": "Un paquet yuclaw {v} est installé, mais le code en marche n'est pas constitué de ses fichiers (par exemple une copie de travail de la source) ; aucune preuve enregistrée ne peut donc lui être liée.",
    "BM_NOT_INSTALLED_PACKAGE": "Le code en marche n'est pas un paquet installé (par exemple une copie de travail de la source) ; aucune preuve enregistrée ne peut donc lui être liée.",
    "BM_UNAVAILABLE": "L'inventaire du paquet n'a pas pu être comparé au code en marche ; aucune preuve enregistrée n'est donc comptée pour lui.",
    "BM_scope": "Comparé : chaque fichier que l'inventaire du paquet liste avec une empreinte sous {roots} ({n} fichiers, dont {m} manquant(s)).",
    "BM_scope_tools": "Non comparé : tools/ ({t} fichiers), un nom de dossier générique qu'un autre paquet installé peut aussi utiliser.",
    "BM_scope_rest": "Les scripts de lancement, les métadonnées du paquet et les fichiers absents de l'inventaire ne sont pas examinés.",
    "rb_SAME": "Les vérifications de répétition enregistrées nomment cette version.", "rb_OTHER": "Les vérifications de répétition enregistrées nomment une autre version : elles ne sont pas une preuve actuelle pour celle-ci.",
    "rb_NONE": "Les vérifications de répétition enregistrées ne nomment aucune version.", "rb_absent": "Aucune vérification de répétition n'est enregistrée.",
    "reg_h": "Mesures, observations, lacunes et limites", "reg_lead": "Chaque ligne porte exactement une de cinq étiquettes. Aucune note globale n'est donnée.",
    "reg_label": "Étiquette", "reg_what": "Ce que cela signifie pour vous", "reg_by": "Testé par", "reg_rows": "Exigence",
    "by_author": "tests de l'auteur (pas indépendants) : ", "by_author_n": "{n} vérifications automatiques de l’auteur (pas indépendantes)", "by_author_n1": "1 vérification automatique de l’auteur (pas indépendante)", "by_none": "non testé", "by_obs": "lu à l'ouverture de cette page",
    "legend": "Étiquettes", "rec_state": "État des vérifications de répétition enregistrées"}}


def q(k, lang):
    return Q["fr" if lang == "fr" else "en"][k]


def register(lang) -> list:
    """The register as data (for the page and for evidence): one label per row, EN or FR text."""
    from v9.delta import owner_auth as OA
    i = 5 if lang == "fr" else 4; ttl = OA.ACTION_TTL // 60
    return [{"id": r[0], "label": r[1], "rows": list(r[2]), "tests": list(r[3]), "text": r[i].format(ttl=ttl), "distinctions": list(ROW_DISTINCTIONS.get(r[0], ("UNKNOWN",)))} for r in SAFEGUARDS]


# ---------------------------------------------------------------- recorded provider state (the workspace ledger; read only)
def provider_state(store) -> dict:
    """What the workspace ledger records about model providers: task setups (permitted providers, egress policy) and cost events
    that name a provider. Read through the ledger's own replay (no lock, no write). A ledger that cannot be read states nothing."""
    if store is None:
        return {"state": "NO_LEDGER"}
    try:
        tasks = store.records("TaskSetup"); costs = store.records("CostEvent")
    except Exception as exc:                                                     # noqa: BLE001 -- a broken ledger is shown as unavailable, never as "none"
        return {"state": "UNAVAILABLE", "reason": type(exc).__name__}
    prov = sorted({(str(p.get("name")), str(p.get("model_version")), str(((t.get("local_storage_policy") or {}).get("egress")))) for t in tasks if isinstance(t, dict)
                   for p in (t.get("permitted_providers") or []) if isinstance(p, dict)})
    calls = sum(1 for c in costs if isinstance(c, dict) and c.get("provider"))
    # R03-45 zc (§06): which named providers are declared local (loopback) and which are not; the offline fixture is a test stand-in, not a model
    loc = sorted({(str(p.get("name")), str(p.get("model_version"))) for t in tasks if isinstance(t, dict) for p in (t.get("permitted_providers") or [])
                  if isinstance(p, dict) and p.get("local") is True and p.get("name") not in FIXTURE_PROVIDERS})
    hosted = sorted({(str(p.get("name")), str(p.get("model_version"))) for t in tasks if isinstance(t, dict) for p in (t.get("permitted_providers") or [])
                     if isinstance(p, dict) and p.get("local") is not True and p.get("name") not in FIXTURE_PROVIDERS})
    return {"state": "RECORDED" if prov or calls else ("TASKS_WITHOUT_PROVIDER" if tasks else "NONE_RECORDED"), "tasks": len(tasks), "providers": [list(p) for p in prov], "model_calls": calls,
            "local": [list(p) for p in loc], "hosted": [list(p) for p in hosted]}


FIXTURE_PROVIDERS = ("offline-fixture", "synthetic-examples")


# ---------------------------------------------------------------- build identity: is the running code the installed package's files?
MAX_CODE_FILES, MAX_CODE_BYTES = 4000, 128 * 1024 * 1024
_HASH_CACHE: dict = {}


def _file_sha256_b64(path: pathlib.Path):
    st = os.stat(path)
    key = (str(path), st.st_size, st.st_mtime_ns, st.st_ino)
    hit = _HASH_CACHE.get(str(path))
    if hit and hit[0] == key:
        return hit[1], st.st_size
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    v = base64.urlsafe_b64encode(h.digest()).rstrip(b"=").decode()
    _HASH_CACHE[str(path)] = (key, v)
    return v, st.st_size


# R03-44 yz (IR44-S2-09/10): the compared scope, stated on the page. The product package roots the wheel ships (pyproject packages v3, v4,
# v8, v9, and the SDK package yuclaw_py, whose name is the product's own). The generic top-level package `tools` (force-included) is NOT
# compared: another installed distribution may legitimately ship a tools/ package. Launcher scripts and package metadata are not compared.
CODE_ROOTS = ("v3", "v4", "v8", "v9", "yuclaw_py")
GENERIC_ROOTS = ("tools",)


def _record_entries(dist):
    """[(path, hash mode, hash value)] from the RECORD file itself: on Python 3.12 Distribution.files silently drops an entry whose file is
    missing (3.10 does not), so a deleted file would never be compared there. None when the distribution has no RECORD. A stand-in object
    without read_text (tests) is read from its files list."""
    if not hasattr(dist, "read_text"):
        return [(str(f).replace("\\", "/"), getattr(f.hash, "mode", None), getattr(f.hash, "value", None)) for f in dist.files or []]
    text = dist.read_text("RECORD")
    if text is None:
        return None
    out = []
    for row in csv.reader(io.StringIO(text)):
        if not row or not row[0]:
            continue
        mode, _, val = (row[1] if len(row) > 1 else "").partition("=")
        out.append((row[0].replace("\\", "/"), mode or None, val or None))
    return out


def code_match(dist, here=None) -> dict:
    """Compare the running product code with the installed distribution: the module serving this page must be one of the
    distribution's files, and every file the RECORD lists with a hash under CODE_ROOTS must still be on disk with that hash (a missing file
    counts as differing, on every Python version). MATCHES_RECORD | MODIFIED (count) | NOT_THIS_CODE | UNAVAILABLE. Never raises.
    R03-44 yz: also returns `missing`, `scope` (the roots compared) and `not_compared` (hashed entries outside them, by kind)."""
    here = pathlib.Path(here or __file__).resolve()
    try:
        ents = _record_entries(dist)
        if ents is None:
            return {"match": "UNAVAILABLE", "files": 0, "differing": 0, "reason": "the package has no RECORD"}
        mine = next((p_ for p_, _m, _v in ents if p_ == "v9/delta/protection_answers.py"), None)
        if mine is None or pathlib.Path(dist.locate_file(mine)).resolve() != here:
            return {"match": "NOT_THIS_CODE", "files": 0, "differing": 0}
        n = d = missing = size = 0; nc = {}
        for name, mode, val in ents:
            if mode is None:                                                     # RECORD itself, byte code written at install: no hash recorded
                continue
            parts = name.split("/")
            if parts[0] not in CODE_ROOTS or len(parts) < 2 or ".." in parts or "" in parts:   # R03-44 yz (IR44-S2-10): an explicit allow-list of roots
                k = parts[0] if parts[0] in GENERIC_ROOTS else "metadata_and_scripts"
                nc[k] = nc.get(k, 0) + 1; continue
            n += 1
            if n > MAX_CODE_FILES or size > MAX_CODE_BYTES:
                return {"match": "UNAVAILABLE", "files": n, "differing": d, "reason": "too many or too large files to compare"}
            if mode != "sha256":                                                 # a hash this page cannot compare is never counted as matching
                d += 1; continue
            try:
                v, s_ = _file_sha256_b64(pathlib.Path(dist.locate_file(name)))
                size += s_
            except FileNotFoundError:                                            # R03-44 yz (IR44-S2-09): a deleted product file
                d += 1; missing += 1; continue
            except OSError:
                d += 1; continue
            if v != val:
                d += 1
        if n == 0:
            return {"match": "UNAVAILABLE", "files": 0, "differing": 0, "reason": "the package record lists no product file hashes"}
        return {"match": "MODIFIED" if d else "MATCHES_RECORD", "files": n, "differing": d, "missing": missing, "scope": list(CODE_ROOTS), "not_compared": nc}
    except Exception as exc:                                                     # noqa: BLE001 -- shown as unavailable, never as matching
        return {"match": "UNAVAILABLE", "files": 0, "differing": 0, "reason": type(exc).__name__}


# ---------------------------------------------------------------- the page sections
def _map_counts():
    """(state, counts) from the stored operation map: CURRENT only when it was made from the installed source."""
    from v9.delta import opmap as OM
    d = OM.stored()
    if d is None:
        return "MISSING", None
    rs = d["routes"]
    c = {"all": len(rs), "draft": sum(1 for x in rs if x["method"] == "POST" and "WRITES_LOCAL" in x["effects"]), "get_writes": sum(1 for x in rs if x["method"] == "GET" and "WRITES_LOCAL" in x["effects"]),
         "export": sum(1 for x in rs if "DOWNLOAD" in x["effects"]), "net": sorted(x["route"] for x in rs if "NETWORK_CODE" in x["effects"]),
         "programs": sorted({x["effects"]["SUBPROCESS"] for x in rs if "SUBPROCESS" in x["effects"]})}
    return ("CURRENT" if OM.source_digest(OM.sources()) == d["source_digest"] else "DIFFERENT_SOURCE"), c


# R03-45 zc (order §06): the customer's sixteen questions, in the order's words; keys are stable machine codes (data-answer)
Q06 = {"en": {
    "hosted_ai": "Is hosted AI currently enabled?",
    "hosted_off": "No. This build has no hosted model provider configured and no page or action of it calls a model; extraction and routing use stated rules.",
    "hosted_perm": "Not used by this product’s pages, but this workspace’s ledger records a permission for a provider that is not declared local: {p}. A recorded permission is not use; no page or action of this product calls it.",
    "hosted_unknown": "No by design of this build, but the workspace ledger could not be read, so whether a task setup permits a hosted provider is unknown.",
    "hosted_noledger": "No. This build has no hosted model provider configured and no page or action of it calls a model. This server has no workspace ledger, so no task setup can permit one.",
    "ext_files": "Files you export go to your browser on this computer; what you do with them afterwards is up to you.",
    "local_provider": "Is an optional local provider configured?",
    "local_NOT_CONFIGURED": "Not configured: no task setup in this workspace’s ledger names a local model provider.",
    "local_CONFIGURED_NOT_OBSERVED": "Configured in this workspace’s ledger: {p}. Not observed: this page does not contact it, no page of this product calls it, and its identity would only be what its own server reports.",
    "local_UNKNOWN": "Unknown: this server has no readable workspace ledger, so no provider configuration can be stated.",
    "provider_state": "What provider information is available?",
    "from_config": "Which information is supplied by configuration?",
    "from_config_v": "From this build’s code (defaults, not measured): optional model processing off, no hosted provider, the server listens only on this computer. From the workspace ledger: {t} task setup(s) and the providers and data-sharing policy they name (see the answer above). From this server process: the offline setting is {o}. None of these is a measurement of what actually happens.",
    "observed": "Which information was actually observed?",
    "observed_v": "When you opened this page: the running code was compared file by file with the installed package record ({b}); the workspace marker, the rehearsal record ({r}) and the research journal were read; the offline setting was read. Not observed: network traffic, a running model or a provider’s identity.",
    "last_check": "When was the last relevant check?",
    "last_SUPPORTED": "The recorded rehearsal checks were written {at} ({d} day(s) ago). The author’s automated tests are not run when you open this page.",
    "last_OTHER": "The recorded rehearsal checks were written {at} ({d} day(s) ago); their state is: {st}. The author’s automated tests are not run when you open this page.",
    "last_NONE_RECORDED": "No rehearsal check is recorded in this workspace. The author’s automated tests are not run when you open this page.",
    "last_UNKNOWN": "Unknown: the rehearsal record exists but its date cannot be read ({st}).",
    "which_build": "Which build was checked?",
    "build_named": "The recorded checks name {c}{r}.", "build_record": " (package record {h}…)", "build_none": "The recorded checks name no build.", "build_absent": "No checks are recorded, so no build was checked.",
    "build_unknown": "Unknown: the rehearsal record cannot be read ({st}).",
    "ai_calc": "Can AI-generated information change my calculations?",
    "ai_calc_v": "Not by itself. A proposal — from a test adapter, a parser or text you paste — is checked and shown only; that page has no save. A number enters a calculation only when you type it or cite a document cell and save after a preview; an amount entered as a cited value in a funding plan must equal that value exactly, in the plan’s unit (a question’s dated receipts do not check this yet). Proposals are never applied automatically.",
    "inspect": "How do I inspect the original financial evidence?",
    "inspect_v": "Open Projects › a project › Sources: each archived document opens at the exact passage or table cell, with its address, publication date and digest. Each question’s Evidence page links every input to its passage.",
    "source_changed": "What happens when a source changes?",
    "source_changed_v": "If an archived document’s bytes change, everything that relied on it shows as not current (for example, marked “the document changed”) and is not counted as support. Nothing is rewritten: earlier records keep the document version they cite and still replay. A new version of a document at the same address is a separate document; What changed lists it and a revision preview shows which drafts it would affect.",
    "source_unavailable": "What happens when a source is unavailable?",
    "source_unavailable_v": "If an archived document is missing or cannot be read, conclusions that used it show as not current (source missing or unreadable), nothing is checked against another file instead, and the earlier records stay as history. Restore the file or archive it again.",
    "incomplete": "Which protections are still incomplete?",
    "incomplete_v": "{u} item(s) are marked {lu}, {r} {lr} and {k} {lk} in the table below. In short: no operating-system block on outbound connections unless the opt-in lock is on, no confined reader on macOS (imports are refused there), this workspace’s own records still read inside this program, no independent review of this build recorded here, no Excel-on-Mac observation, no comparison yet of a source-marked receipt amount with its citation, and no live or hosted model provider.",
    "uncertain": "What should I do when information is uncertain?",
    "uncertain_v": "Treat Unknown, Unverified, Not configured and not current as not established — never as passed. Open the passage behind a number; do not use a proposal until you have checked its period, unit and company against the document; ask the operator to record new checks for this build; restore or re-archive a changed source document (Projects → a project → Sources).",
    "see": "See", "lk_register": "the table below", "lk_recorded": "recorded evidence", "lk_operations": "what pages and actions can do", "lk_check": "check a proposed amount", "lk_projects": "Projects", "lk_inbox": "What changed",
    "lk_controls": "Research controls", "lk_parsers": "parser isolation", "lk_row": "row {i}", "ON": "on (YUCLAW_OFFLINE=1)", "OFF": "not set",
    "dist_h": "Kinds of assurance", "dist_lead": "Each row of the table below also says what kind of assurance it has. These are kept apart; none of them is an overall grade.", "dist_col": "Kind of assurance"},
 "fr": {
    "hosted_ai": "L’IA hébergée est-elle actuellement activée ?",
    "hosted_off": "Non. Cette version n’a aucun fournisseur de modèle hébergé configuré et aucune page ni action n’appelle un modèle ; l’extraction et le routage suivent des règles déclarées.",
    "hosted_perm": "Non utilisée par les pages de ce produit, mais le registre de cet espace enregistre une permission pour un fournisseur non déclaré local : {p}. Une permission enregistrée n’est pas une utilisation ; aucune page ni action de ce produit ne l’appelle.",
    "hosted_unknown": "Non par conception de cette version, mais le registre de l’espace n’a pas pu être lu ; on ne sait donc pas si une configuration de tâche permet un fournisseur hébergé.",
    "hosted_noledger": "Non. Cette version n’a aucun fournisseur de modèle hébergé configuré et aucune page ni action n’appelle un modèle. Ce serveur n’a pas de registre d’espace ; aucune configuration de tâche ne peut donc en permettre un.",
    "ext_files": "Les fichiers que vous exportez vont à votre navigateur sur cet ordinateur ; ce que vous en faites ensuite vous appartient.",
    "local_provider": "Un fournisseur local facultatif est-il configuré ?",
    "local_NOT_CONFIGURED": "Non configuré : aucune configuration de tâche du registre de cet espace ne nomme un fournisseur de modèle local.",
    "local_CONFIGURED_NOT_OBSERVED": "Configuré dans le registre de cet espace : {p}. Non observé : cette page ne le contacte pas, aucune page de ce produit ne l’appelle, et son identité ne serait que celle déclarée par son propre serveur.",
    "local_UNKNOWN": "Inconnu : ce serveur n’a pas de registre d’espace lisible ; aucune configuration de fournisseur ne peut donc être indiquée.",
    "provider_state": "Quelles informations sur les fournisseurs sont disponibles ?",
    "from_config": "Quelles informations proviennent de la configuration ?",
    "from_config_v": "Du code de cette version (valeurs par défaut, non mesurées) : traitement facultatif par modèle désactivé, aucun fournisseur hébergé, le serveur n’écoute que sur cet ordinateur. Du registre de l’espace : {t} configuration(s) de tâche et les fournisseurs et la politique de partage qu’elles nomment (voir la réponse ci-dessus). De ce processus serveur : le réglage hors ligne est {o}. Aucune de ces informations n’est une mesure de ce qui se passe réellement.",
    "observed": "Quelles informations ont réellement été observées ?",
    "observed_v": "À l’ouverture de cette page : le code en marche a été comparé fichier par fichier à l’inventaire du paquet installé ({b}) ; le marqueur de l’espace, l’enregistrement de répétition ({r}) et le journal de recherche ont été lus ; le réglage hors ligne a été lu. Non observé : le trafic réseau, un modèle en marche ou l’identité d’un fournisseur.",
    "last_check": "Quand a eu lieu la dernière vérification utile ?",
    "last_SUPPORTED": "Les vérifications de répétition enregistrées ont été écrites le {at} (il y a {d} jour(s)). Les tests automatisés de l’auteur ne sont pas exécutés à l’ouverture de cette page.",
    "last_OTHER": "Les vérifications de répétition enregistrées ont été écrites le {at} (il y a {d} jour(s)) ; leur état : {st}. Les tests automatisés de l’auteur ne sont pas exécutés à l’ouverture de cette page.",
    "last_NONE_RECORDED": "Aucune vérification de répétition n’est enregistrée dans cet espace. Les tests automatisés de l’auteur ne sont pas exécutés à l’ouverture de cette page.",
    "last_UNKNOWN": "Inconnu : l’enregistrement de répétition existe, mais sa date ne peut pas être lue ({st}).",
    "which_build": "Quelle version a été vérifiée ?",
    "build_named": "Les vérifications enregistrées nomment {c}{r}.", "build_record": " (inventaire du paquet {h}…)", "build_none": "Les vérifications enregistrées ne nomment aucune version.", "build_absent": "Aucune vérification n’est enregistrée ; aucune version n’a donc été vérifiée.",
    "build_unknown": "Inconnu : l’enregistrement de répétition ne peut pas être lu ({st}).",
    "ai_calc": "Une information produite par IA peut-elle modifier mes calculs ?",
    "ai_calc_v": "Pas d’elle-même. Une proposition — d’un adaptateur de test, d’un analyseur ou d’un texte que vous collez — est seulement vérifiée et affichée ; cette page n’enregistre rien. Un nombre n’entre dans un calcul que si vous le saisissez ou citez une cellule de document et enregistrez après un aperçu ; un montant saisi comme valeur citée dans un plan de financement doit être exactement égal à cette valeur, dans l’unité du plan (les encaissements datés d’une question ne le vérifient pas encore). Les propositions ne sont jamais appliquées automatiquement.",
    "inspect": "Comment examiner les preuves financières d’origine ?",
    "inspect_v": "Ouvrez Projets › un projet › Sources : chaque document archivé s’ouvre au passage ou à la cellule de tableau exacts, avec son adresse, sa date de publication et son empreinte. La page Éléments de preuve de chaque question relie chaque donnée à son passage.",
    "source_changed": "Que se passe-t-il quand une source change ?",
    "source_changed_v": "Si les octets d’un document archivé changent, tout ce qui s’appuyait dessus est affiché comme non actuel (par exemple, signalé «\u00a0le document a changé\u00a0») et n’est pas compté comme appui. Rien n’est réécrit : les enregistrements antérieurs gardent la version du document qu’ils citent et se rejouent encore. Une nouvelle version d’un document à la même adresse est un document distinct ; Ce qui a changé la liste et un aperçu de révision montre quels brouillons elle toucherait.",
    "source_unavailable": "Que se passe-t-il quand une source est indisponible ?",
    "source_unavailable_v": "Si un document archivé manque ou est illisible, les conclusions qui l’utilisaient sont affichées comme non actuelles (source absente ou illisible), rien n’est vérifié contre un autre fichier à la place, et les enregistrements antérieurs restent comme historique. Rétablissez le fichier ou archivez-le de nouveau.",
    "incomplete": "Quelles protections sont encore incomplètes ?",
    "incomplete_v": "{u} élément(s) sont marqués {lu}, {r} {lr} et {k} {lk} dans le tableau ci-dessous. En bref : aucun blocage des connexions sortantes par le système d’exploitation sauf si le verrou facultatif est activé, aucun lecteur confiné sur macOS (les importations y sont refusées), les enregistrements propres à cet espace encore lus dans ce programme, aucune revue indépendante de cette version enregistrée ici, aucune observation d’Excel sur Mac, aucune comparaison encore d’un encaissement indiqué comme tiré d’une source avec sa citation, et aucun fournisseur de modèle réel ou hébergé.",
    "uncertain": "Que faire quand une information est incertaine ?",
    "uncertain_v": "Considérez Inconnu, Non vérifié, Non configuré et non actuel comme non établis — jamais comme réussis. Ouvrez le passage derrière un nombre ; n’utilisez pas une proposition avant d’avoir vérifié sa période, son unité et sa société dans le document ; demandez à l’opérateur d’enregistrer de nouvelles vérifications pour cette version ; rétablissez ou réarchivez un document source modifié (Projets → un projet → Sources).",
    "see": "Voir", "lk_register": "le tableau ci-dessous", "lk_recorded": "les preuves enregistrées", "lk_operations": "ce que les pages et actions peuvent faire", "lk_check": "vérifier un montant proposé", "lk_projects": "Projets", "lk_inbox": "Ce qui a changé",
    "lk_controls": "Contrôles de recherche", "lk_parsers": "l’isolation des lecteurs", "lk_row": "ligne {i}", "ON": "activé (YUCLAW_OFFLINE=1)", "OFF": "non défini",
    "dist_h": "Types d’assurance", "dist_lead": "Chaque ligne du tableau ci-dessous indique aussi de quel type d’assurance elle relève. Ces types restent distincts ; aucun n’est une note globale.", "dist_col": "Type d’assurance"}}
for _l in ("en", "fr"):
    Q[_l].update(Q06[_l])
ORDER06 = ("hosted_ai", "local_provider", "provider_state", "from_config", "observed", "last_check", "which_build", "this_build", "external", "approval", "ai_calc", "inspect",
           "source_changed", "source_unavailable", "incomplete", "uncertain")
MORE = ("may_read", "draft_actions", "export_actions", "tested")                 # R03-44 answers kept after the sixteen


def local_state(ps: dict) -> str:
    """NOT_CONFIGURED | CONFIGURED_NOT_OBSERVED | UNKNOWN (no ledger or an unreadable one): never a reassuring state without a read."""
    if ps["state"] in ("NO_LEDGER", "UNAVAILABLE"):
        return "UNKNOWN"
    return "CONFIGURED_NOT_OBSERVED" if ps.get("local") else "NOT_CONFIGURED"


def _roots_html(html_, ins) -> str:
    """R03-49 lead (R0349-LEAD-PKG-FOLDERS-01): the compared package folders (v9/, yuclaw_py/ ...) are file paths, shown as code, not prose."""
    from v9.delta import desk as K
    return html_.replace("@@YUCLAW_ROOTS@@", ", ".join(f"<code>{K.esc(r_)}/</code>" for r_ in (ins.get("scope") or [])))


def answers_html(s: dict, lang: str, store=None) -> str:
    """The plain answers: the order's sixteen questions (R03-45 zc, §06) and the four R03-44 answers after them. `s` is protection_view.status();
    nothing is read here that the page does not already read, except the workspace ledger's task setups / cost events and the stored operation map."""
    from v9.delta import desk as K, owner_auth as OA, protection_view as PV
    e = K.esc; L = "fr" if lang == "fr" else "en"; c_ = _frtypo.colon(lang); reg = register(lang)
    basis = lambda k: f' <small class="mut" data-basis="{k}">[{e(q("basis_" + k, lang))}]</small>'          # noqa: E731
    lab = lambda k: f'<b data-label="{k}">{e(LABEL_TEXT[L][k])}</b>'                                       # noqa: E731
    items = {}

    def link(target, label_key, **kw):
        if target.startswith("#"):                                         # same page, as a route link (record text never becomes a link)
            return f'<a href="{e(K.href("/protection", lang, {}) + target)}">{e(q(label_key, lang).format(**kw))}</a>'
        return f'<a href="{e(K.href(target, lang, {}))}">{e(q(label_key, lang).format(**kw))}</a>'

    def add(key, attrs, body, b, links=()):
        see = (f' <span class="mut" data-see="{len(links)}">{e(q("see", lang))}{c_} ' + " · ".join(links) + "</span>") if links else ""
        items[key] = f'<dt id="q-{key}">{e(q(key, lang))}</dt><dd data-answer="{key}"{attrs}>{body}{basis(b)}{see}</dd>'

    def frx(t):
        return _frtypo.fr(t) if L == "fr" else t
    ps = provider_state(store); lst = local_state(ps)
    # 1. hosted AI
    if ps["state"] == "UNAVAILABLE":
        add("hosted_ai", ' data-ai-processing="OFF" data-hosted-ai="OFF_LEDGER_UNKNOWN"', e(q("hosted_unknown", lang)), "obs", (link("#sg-R01", "lk_row", i="R01"),))
    elif ps["state"] == "NO_LEDGER":
        add("hosted_ai", ' data-ai-processing="OFF" data-hosted-ai="OFF"', e(q("hosted_noledger", lang)), "code", (link("#sg-S07", "lk_row", i="S07"), link("#sg-R01", "lk_row", i="R01")))
    elif ps.get("hosted"):
        add("hosted_ai", ' data-ai-processing="OFF" data-hosted-ai="OFF_PERMISSION_RECORDED"', e(PV.safe_text(frx(q("hosted_perm", lang).format(p=", ".join(f"{n} {v}" for n, v in ps["hosted"]))), lang, 600)), "obs", (link("#sg-R01", "lk_row", i="R01"),))
    else:
        add("hosted_ai", ' data-ai-processing="OFF" data-hosted-ai="OFF"', e(q("hosted_off", lang)), "code", (link("#sg-S07", "lk_row", i="S07"), link("#sg-R01", "lk_row", i="R01")))
    # 2. local provider
    add("local_provider", f' data-local-provider="{lst}"', e(PV.safe_text(frx(q("local_" + lst, lang).format(p=", ".join(f"{n} {v}" for n, v in ps.get("local") or []))), lang, 600)),
        "obs", (link("#sg-U04", "lk_row", i="U04"), link("#sg-U05", "lk_row", i="U05")))
    # 3. provider information (R03-44 answer)
    if ps["state"] == "RECORDED":
        txt = q("prov_rec", lang).format(p=", ".join(f"{n} {v} (egress {g})" for n, v, g in ps["providers"]) or "—", n=ps["model_calls"])
    elif ps["state"] == "TASKS_WITHOUT_PROVIDER":
        txt = q("prov_tasks", lang).format(n=ps["tasks"], c=ps["model_calls"])
    else:
        txt = q({"NONE_RECORDED": "prov_none", "UNAVAILABLE": "prov_unavail", "NO_LEDGER": "prov_noledger"}[ps["state"]], lang)
    add("provider_state", f' data-provider-state="{e(ps["state"])}"', e(PV.safe_text(frx(txt), lang, 600)), "obs")
    # 4./5. configuration vs observation
    ins = s["installed"]; m = ins.get("match") or ("NOT_INSTALLED_PACKAGE" if ins.get("state") != "OBSERVED" else "UNAVAILABLE"); rh = s["rehearsal"]; rstate = PV.w(rh["state"], lang)
    add("from_config", "", e(frx(q("from_config_v", lang).format(t=ps.get("tasks", "—") if ps["state"] not in ("NO_LEDGER", "UNAVAILABLE") else "—",
                                                                    o=q("ON" if s["observed"]["offline_setting"] else "OFF", lang)))), "code", (link("#protection-design", "lk_register"),))
    add("observed", f' data-build-match="{e(m)}"', e(frx(q("observed_v", lang).format(b=PV.w("BM_" + m, lang), r=rstate))), "obs", (link("#protection-recorded", "lk_recorded"),))
    # 6./7. last check and which build
    if rh["state"] == "MISSING":
        lk = "last_NONE_RECORDED"; lt = q(lk, lang)
    elif rh["state"] in ("UNAVAILABLE", "MALFORMED") or "MALFORMED" in (rh.get("also") or ()) or ("checks" in rh and rh.get("observed_at") is None):   # an unreadable date is never shown as a date
        lk = "last_UNKNOWN"; lt = q(lk, lang).format(st=rstate)
    else:
        lk = "last_SUPPORTED" if rh["state"] == "SUPPORTED" else "last_OTHER"
        lt = q(lk, lang).format(at=PV.safe_text(rh.get("observed_at") or "—", lang, 40), d=rh.get("age_days") if rh.get("age_days") is not None else "—", st=rstate)
    add("last_check", f' data-last-check="{lk[5:]}" data-evidence-state="{e(rh["state"])}"', e(frx(lt)), "rec", (link("#protection-recorded", "lk_recorded"),))
    if "checks" not in rh:
        bt = q("build_absent", lang) if rh["state"] == "MISSING" else q("build_unknown", lang).format(st=rstate); bk = "NONE" if rh["state"] == "MISSING" else "UNKNOWN"
    elif rh.get("build_binding") == "NONE":
        bt = q("build_none", lang); bk = "NOT_NAMED"
    else:
        bt = q("build_named", lang).format(c=PV.safe_text(rh.get("candidate") or ("—"), lang, 80), r=""); bk = "NAMED"
    add("which_build", f' data-which-build="{bk}"', e(frx(bt)), "rec", (link("#protection-recorded", "lk_recorded"),))
    # 8. running build vs recorded build (R03-44 answer)
    bm = q("BM_" + m, lang).format(v=ins.get("version") or "—", n=ins.get("files") or 0, d=ins.get("differing") or 0)
    if m in ("MATCHES_RECORD", "MODIFIED") and ins.get("scope"):                 # R03-44 yz (IR44-S2-10): never more than was compared
        bm += " " + q("BM_scope", lang).format(roots="@@YUCLAW_ROOTS@@", n=ins.get("files") or 0, m=ins.get("missing") or 0)   # R03-49 lead (R0349-LEAD-PKG-FOLDERS-01): folder names as code
        t_ = sum(v_ for k_, v_ in (ins.get("not_compared") or {}).items() if k_ in GENERIC_ROOTS)
        if t_:
            bm += " " + q("BM_scope_tools", lang).format(t=t_)
        bm += " " + q("BM_scope_rest", lang)
    rb = q("rb_" + rh["build_binding"], lang) if "build_binding" in rh else q("rb_absent", lang)
    add("this_build", f' data-build-match="{e(m)}" data-evidence-binding="{e(rh.get("build_binding") or "NONE")}" data-evidence-state="{e(rh["state"])}"', _roots_html(e(bm + " " + rb + ("" if "build_binding" not in rh else " " + q("rec_state", lang) + c_ + " " + rstate + ".")), ins), "obs",
        (link("#protection-recorded", "lk_recorded"),))
    # 9. what may leave (R03-44 'external' answer) and the R03-44 action counts
    mst, mc = _map_counts(); prog = {"isolation._confined": ("the confined reader", "le lecteur confiné"), "pdfsource.tool": ("pdftotext (version check)", "pdftotext (vérification de version)"), "xlupdate.recalc": ("LibreOffice", "LibreOffice")}
    if mst == "CURRENT":
        add("draft_actions", f' data-draft-actions="{mc["draft"]}"', e(q("draft_v", lang).format(n=mc["draft"], g=mc["get_writes"])), "code", (link("#protection-operations", "lk_operations"),))
        add("export_actions", f' data-export-routes="{mc["export"]}"', e(q("export_v", lang).format(n=mc["export"])), "code", (link("#protection-operations", "lk_operations"),))
        progs = ", ".join(prog.get(p_, (p_, p_))[1 if L == "fr" else 0] for p_ in mc["programs"]) or "—"
        lk_ = _NL.state()                                                     # R03-48 wp: memory only; opening the page never locks or probes
        lock_s = q("ext_lock_on", lang).format(t=lk_.get("applied_at") or "—") if lk_.get("applied") and lk_.get("self_check_passed") else q("ext_lock_off", lang)
        add("external", f' data-network-routes="{len(mc["net"])}" data-egress-lock="{"ON" if lk_.get("applied") else "OFF"}"', e((q("ext_none", lang).format(n=mc["all"], s=progs) if not mc["net"] else q("ext_some", lang).format(r=", ".join(mc["net"]), s=progs)) + " " + lock_s + " " + q("ext_files", lang)), "code",
            (link("#protection-operations", "lk_operations"), link("#sg-U01", "lk_row", i="U01"), link("#sg-E02", "lk_row", i="E02"), link("/controls", "lk_controls")))
    else:
        for k in ("draft_actions", "export_actions", "external"):
            add(k, ' data-map="' + mst + '"', e(q("ext_nomap" if k == "external" else "nomap", lang)), "code")
    add("may_read", "", e(q("read_v", lang)), "code", (link("#protection-parsers", "lk_parsers"),))
    # 10. confirmations (R03-44 answer)
    ops = "; ".join(OP_TEXT.get(o_, (o_, o_))[1 if L == "fr" else 0] for o_ in OA.OPERATIONS)
    ops = ops[:1].upper() + ops[1:]
    add("approval", f' data-approval-operations="{e(",".join(OA.OPERATIONS))}"', e(_frtypo.fr(q("approval_v", lang).format(ops=ops, ttl=OA.ACTION_TTL // 60)) if L == "fr" else q("approval_v", lang).format(ops=ops, ttl=OA.ACTION_TTL // 60)), "code",
        (link("#sg-S05", "lk_row", i="S05"), link("#sg-L02", "lk_row", i="L02")))
    # 11.-14.
    add("ai_calc", ' data-ai-changes-calculations="NOT_BY_ITSELF"', e(q("ai_calc_v", lang)), "code", (link("/review/proposal/check", "lk_check"), link("#sg-S02", "lk_row", i="S02"), link("#sg-S10", "lk_row", i="S10"), link("#sg-S11", "lk_row", i="S11"), link("#sg-S12", "lk_row", i="S12")))
    add("inspect", "", e(q("inspect_v", lang)), "code", (link("/projects", "lk_projects"), link("#protection-source-status", "lk_register")))
    add("source_changed", "", e(q("source_changed_v", lang)), "code", (link("#sg-S04", "lk_row", i="S04"), link("/inbox", "lk_inbox")))
    add("source_unavailable", "", e(q("source_unavailable_v", lang)), "code", (link("#sg-S04", "lk_row", i="S04"), link("/projects", "lk_projects")))
    # 15. incomplete, 16. uncertain, and the R03-44 'tested'
    n_ = {k: sum(1 for r in reg if r["label"] == k) for k in LABELS}
    add("incomplete", f' data-unverified="{n_["UNVERIFIED_CONTROL"]}" data-reserved="{n_["OWNER_RESERVED_EXTENSION"]}" data-limits="{n_["KNOWN_LIMITATION"]}"',
        e(frx(q("incomplete_v", lang).format(u=n_["UNVERIFIED_CONTROL"], lu=LABEL_TEXT[L]["UNVERIFIED_CONTROL"], r=n_["OWNER_RESERVED_EXTENSION"], lr=LABEL_TEXT[L]["OWNER_RESERVED_EXTENSION"],
                                             k=n_["KNOWN_LIMITATION"], lk=LABEL_TEXT[L]["KNOWN_LIMITATION"]))), "code",
        (link("#protection-register", "lk_register"), link("#protection-parsers", "lk_parsers")))
    add("uncertain", "", e(q("uncertain_v", lang)), "code", (link("/review/proposal/check", "lk_check"), link("/projects", "lk_projects"), link("#protection-recorded", "lk_recorded")))
    add("tested", "", e(q("tested_v", lang).format(n=n_["IMPLEMENTED_SAFEGUARD"], l=LABEL_TEXT[L]["IMPLEMENTED_SAFEGUARD"], r=rstate)), "rec", (link("#protection-register", "lk_register"),))
    legend = "".join(f'<li>{lab(k)}{c_} {e(LABEL_MEANING[L][k])}</li>' for k in LABELS)
    return (f'<section data-protection="answers" data-questions="{len(ORDER06)}"><h2>{e(q("h", lang))}</h2><p class="mut">{e(q("lead", lang))}</p><dl>{"".join(items[k] for k in ORDER06 + MORE if k in items)}</dl>'
            f'<p><b>{e(q("legend", lang))}</b></p><ul class=c data-labels="{",".join(LABELS)}">{legend}</ul></section>')


def register_html(lang: str) -> str:
    from v9.delta import desk as K
    e = K.esc; L = "fr" if lang == "fr" else "en"; rows = []; reg = register(lang)
    for r in reg:
        # R03-52 xp (XP-NO-TESTNAMES-01, ENG-R0352-14): how many of the author's automated checks cover the row, never their file names
        by = (f'<span data-author-checks="{len(r["tests"])}">{e(q("by_author_n1" if len(r["tests"]) == 1 else "by_author_n", lang).format(n=len(r["tests"])))}</span>'
              if r["tests"] else e(q("by_obs" if r["label"] == "OBSERVED_BEHAVIOR" else "by_none", lang)))
        kinds = ("\u00a0; " if L == "fr" else "; ").join(f'<span data-distinction="{d_}">{e(DIST_TEXT[L][d_])}</span>' for d_ in r["distinctions"])
        rows.append([f'<span id="sg-{r["id"]}" data-register-id="{r["id"]}" data-label="{r["label"]}">{e(r["id"])} · {e(LABEL_TEXT[L][r["label"]])}</span>', e(r["text"]), kinds, by, e(", ".join(r["rows"]))])
    cnt = {d_: sum(1 for r in reg if d_ in r["distinctions"]) for d_ in DISTINCTIONS + ("OBSERVED_NOW",)}
    dist = "".join(f'<li data-distinction-count="{d_}:{cnt[d_]}">{e(DIST_TEXT[L][d_])}{_frtypo.colon(lang)} {cnt[d_]}</li>' for d_ in DISTINCTIONS + ("OBSERVED_NOW",))
    return (f'<div id="protection-register"></div><section data-protection="register" data-register-rows="{len(rows)}"><h2>{e(q("reg_h", lang))}</h2><p class="mut">{e(q("reg_lead", lang))}</p>'
            f'<p><b>{e(q("dist_h", lang))}</b> <span class="mut">{e(q("dist_lead", lang))}</span></p><ul class=c data-distinctions="{",".join(DISTINCTIONS)}">{dist}</ul>'
            + K.table(q("reg_h", lang), [q("reg_label", lang), q("reg_what", lang), q("dist_col", lang), q("reg_by", lang), q("reg_rows", lang)], rows, numeric_from=9) + "</section>")


# R03-44 ya: French typography of this module's French display tables (’ and U+00A0 before ; : ! ?); codes unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(Q, LABEL_MEANING, DIST_TEXT)
SAFEGUARDS = [r[:5] + (_frtypo.fr(r[5]),) for r in SAFEGUARDS]
OP_TEXT = {k: (v[0], _frtypo.fr(v[1])) for k, v in OP_TEXT.items()}
