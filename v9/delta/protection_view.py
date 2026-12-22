"""AI Protection / Protection IA (V10 R03-31 W03): a reduced, READ-ONLY customer view built from records that already exist.

What it reads (explicit allow-list; nothing else, no directory scan, no network, no model, no write):
  1. the installed package's own metadata (importlib.metadata: version and the digest of its RECORD file);
  2. the workspace isolation marker (ISOLATED_WORKSPACE.json) through prep/research helpers, for the workspace's declared purpose;
  3. <desk>/controls_evidence.json, the existing operator-recorded rehearsal record also shown on /controls (at most 256 KB);
  4. counts and latest timestamps of existing research-store records (FUNDING_EXPORT, WB_RETURN, CITATION_CONTEXT, SOURCE_REVISION)
     and the number of .zip files in the received-package inbox (names are not shown);
  5. the operation map derived from the source code (opmap) and the receipts of route tests (receipts.py);
  6. constants of this code: served-page CSP, the default-off model setting, the parser confinement design;
  7. R03-48 wp: the confined reader's last check and the outbound-lock state this server process holds IN MEMORY (isolation.last_status(),
     netlock.state()); the page never runs the check, never locks and never starts a program.
R03-32 W02/W03: every read goes through local_file() (no symbolic link at any component below the workspace root, no hard link,
regular file, resolved inside the workspace, size-bounded, O_NOFOLLOW + identity re-check); the research journal is parsed directly
(no store object, so nothing is created or locked). Every record-derived text is shown through safe_text() (paths replaced, bounded).
The rehearsal record is exactly one of MISSING, UNAVAILABLE, MALFORMED, NOT_TESTED, FUTURE_DATED, WRONG_BUILD, STALE,
RECORDED_FAILURE, SOURCE_CHANGED, MODULE_CHANGED, REUSED_JUSTIFIED or SUPPORTED (other applicable conditions are listed). Observations made now are kept apart from design statements
of the code (constants, not verified by opening the page). Record counts are "records exist", never a pass; returned workbooks are
counted from import records, never from exports. A checker named "independent:..." is a claim in the record, never authenticated.
No score, percentage or overall badge is computed, and absence of errors never becomes "secure", "offline" or "Canadian hosted"."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import pathlib
import re
import stat

from v9.delta import desk as K

SCHEMA = "yuclaw.ai-protection-view/1"
STALE_DAYS = 30
MAX_RECORD_BYTES = 256 * 1024
EVIDENCE_FILE = "controls_evidence.json"
WATCHED_KINDS = ("FUNDING_EXPORT", "WB_RETURN", "CITATION_CONTEXT", "SOURCE_REVISION")
PARSERS = {"en": ("HTML/text tables and iXBRL", "PDF text (pdftotext, started inside the confinement)", "OOXML workbooks: inspection, values, names, writing a copy", "returned funding workbooks",
                  "project, case and scenario packages (zip)", "ETF holdings files (CSV)"),                            # R03-48 wp: read by the confined worker (isolation.py)
           "fr": ("tableaux HTML/texte et iXBRL", "texte PDF (pdftotext, lancé dans le confinement)", "classeurs OOXML : inspection, valeurs, noms, écriture d’une copie", "classeurs de financement retournés",
                  "dossiers de projet, de cas et de scénario (zip)", "fichiers de positions de FNB (CSV)")}
PARSERS_IN = {"en": ("this workspace’s own records and journals (JSON lines)", "the members of a package after the confined reader unpacked them (JSON, size-limited)",
                     "workbooks this product generated itself (exports, the French copy)", "the version check of pdftotext (no document is given to it)"),
              "fr": ("les enregistrements et journaux propres à cet espace (lignes JSON)", "les éléments d’un dossier une fois décompressés par le lecteur confiné (JSON, taille limitée)",
                     "les classeurs produits par ce produit lui-même (exports, la copie française)", "la vérification de version de pdftotext (aucun document ne lui est remis)")}

W = {"en": {
    "title": "AI Protection", "lead": "What this local workspace has on record about how untrusted documents, workbooks, packages and optional model output are kept from acting on your data — and what has NOT been shown. Read-only: opening this page changes nothing, fetches nothing and runs no model.",
    "concerns": "What this page concerns", "installed": "Installed software (observed now)", "workspace": "Workspace folder", "purpose": "Declared workspace purpose", "observed_at": "Observed at",
    "current": "Current observation (read from this installation's configuration at the time shown)", "old": "Recorded evidence (written earlier; may describe another build or date)",
    "model": "Optional model", "model_v": "Off by default. Routing and extraction are deterministic; a local model fallback exists only as an explicit experimental diagnostic and is never used on the customer path. No hosted provider is configured or permitted.",
    "server": "Product server", "server_v": "Designed to listen on loopback (127.0.0.1) and to make no outbound request; pages are written with a no-script content policy:",
    "offline": "Offline setting", "offline_on": "YUCLAW_OFFLINE=1 is set in this server process: public-source fetches are deferred. This is a setting, not a verified network boundary.", "offline_off": "YUCLAW_OFFLINE is not set in this server process. Public-source retrieval is a separate operator step; this observation does not test the network.",
    "egress": "Egress controls", "egress_v": "Stated from code inspection and the author’s tests. By default nothing in the operating system blocks an outbound connection from this server; with the opt-in outbound lock (--egress-lock, or the private profile) the server itself refuses outbound TCP, new listeners and UDP, raw, netlink and local (unix) sockets, and does not start LibreOffice. The confined reader has no network access. Without the lock, workbook recalculation (LibreOffice, Linux) runs under a seccomp filter that refuses IP sockets; a local AF_UNIX relay would not be blocked.",
    "evidence": "Evidence that exists for each kind of decision", "kind": "Decision", "state": "State", "detail": "What the record says", "where": "Where to look or act",
    "import": "Returned workbooks (import)", "replay": "Package replay", "source": "Source checks", "reject": "Refusals",
    "replay_v": "Replay is computed when you open a received package; its result is not stored.", "reject_v": "A refusal writes nothing by design, so no refusal record exists; open the item again to see the refusal and its reason.",
    "rehearsal": "Recorded rehearsal checks", "checked_by": "Checked by", "worker": "worker only (not independent qualification)", "indep": "recorded as independently checked by", "indep_note": "as recorded; this page cannot verify who checked",
    "parsers": "Parser isolation", "parsers_v": "On Linux these readers run in a separate worker process that the operating system confines (Landlock file and network rules, a seccomp system-call filter, resource limits, an empty environment, no inherited files). The worker sees only the one file it is given and its result is checked before use. If the confinement cannot be set up, the file is refused — never read inside this program:",
    "parsers_in": "Still read inside this program:", "parsers_note": "Not shown on this computer: macOS. On a Mac this build uses the system sandbox instead, and reads a file only after the same kind of live check passes on that Mac. The confinement uses no separate namespaces and cannot protect against a flaw in the operating system itself.",
    # R03-49 wm: the macOS backend (iso_mac): shown when this server runs on macOS
    "parsers_v_mac": "On macOS these readers run in a separate worker process inside the system sandbox (Seatbelt, started with sandbox-exec, which Apple marks as deprecated): it may read only the one file it is given, the system libraries and the Python standard library, write only its own scratch folder, open no network connection and start no other program; CPU time, file size and open files are limited by the system, memory by this program. Its result is checked before use. If the sandbox or its live check fails, the file is refused — never read inside this program:",
    "parsers_note_mac": "Limits on macOS: memory is limited by this program watching the reader (an allocation can briefly exceed the limit before it is stopped); the reader can still see the names, sizes and dates of other files, not their contents; sandbox-exec is deprecated by Apple and a future macOS may remove it, in which case files are refused. The sandbox cannot protect against a flaw in macOS itself.",
    "iso_ok_mac": "Last check of the confined reader in this running server: available — every required refusal was observed, the memory control was stopped and a valid control file was read at {t} ({p}, macOS sandbox, policy {h}…, yuclaw {v}).",
    "iso_none": "Last check of the confined reader in this running server: none yet (it runs the first time a file is read; opening this page does not start it).",
    "iso_ok": "Last check of the confined reader in this running server: available — every required refusal was observed at {t} ({p}, Landlock ABI {a}, policy {h}…, yuclaw {v}).",
    "iso_bad": "Last check of the confined reader in this running server: unavailable at {t} ({p}) — files are refused, not read here.",
    "lock_on": "Outbound lock of this server: on since {t}; its live self-check observed every refusal.", "lock_off": "Outbound lock of this server: off (the default; start the server with --egress-lock to turn it on).",
    # R03-49 wp (order s4 last bullet): processing location, access, outbound behaviour by profile, platform, limits and recovery
    "run_h": "Where processing happens, what it can reach, and how to recover",
    "run_where": "Processing location: on this computer only — this server process and, for each imported file, a separate confined reader process. No hosted AI provider is configured and optional model processing is off (see the answers above).",
    "run_access": "Access: this server reads and writes files in this workspace folder with your account’s rights. The confined reader sees only the one file it is given and writes only its own temporary folder, which is removed afterwards.",
    "run_out_default": "Outbound behaviour with the default profile: nothing in the operating system blocks an outbound connection of this server; that its pages make no outbound request is read from the code, not enforced.",
    "run_out_locked": "Outbound behaviour with the outbound lock (--egress-lock, or the private profile): the operating system refuses this server outbound and new TCP connections and UDP, raw, netlink and local (unix) sockets, in all its threads and in the programs it starts; the page socket keeps working; LibreOffice recalculation is not started.",
    "run_private": "This server: private profile — offline setting on, page on this computer only (loopback), outbound lock required and on since {t}; local (unix) sockets refused; LibreOffice not started.",
    "run_locked": "This server: default profile with the outbound lock on since {t}; local (unix) sockets refused; LibreOffice not started.",
    "run_default": "This server: default profile, outbound lock off (the standard start). Start it with --profile private (offline, loopback only, lock required) or --egress-lock to enforce the outbound refusals.",
    # R03-50 wa: macOS private start (launcher + sandboxed server); the server profile is UNVERIFIED ON MAC and says so
    "lock_on_mac": "Outbound refusal of this server: on since {t}, applied by the macOS system sandbox (server profile) before this server started; its live self-check observed every refusal. UNVERIFIED ON MAC: this server profile has not yet been confirmed by a run on a real Mac.",
    "run_out_locked_mac": "Outbound behaviour with the private profile (or --egress-lock) on macOS: the system sandbox refuses this server every network connection (internet and local unix-socket relays), new listeners, socket creation, new programs and system services; the page socket, opened before the sandbox started, keeps working; LibreOffice recalculation is not started.",
    "run_private_mac": "This server: private profile on macOS — offline setting on, page on this computer only (loopback), and since {t} this server process runs inside the macOS system sandbox (sandbox-exec, server profile): no network connection of any kind, no socket creation, no new program, no system service, no file written outside this workspace and a private scratch folder for this session (removed at the end); its live self-check observed each refusal, and that an unrelated test folder stayed untouched. Imported files are read by separate sandboxed reader processes started by a small launcher outside this server. UNVERIFIED ON MAC: this server profile has not yet been confirmed by a run on a real Mac.",
    "run_locked_mac": "This server: default profile on macOS with --egress-lock — since {t} this server process runs inside the macOS system sandbox (server profile): no network connection of any kind, no socket creation, no new program, no system service, no file written outside this workspace and a private scratch folder for this session (removed at the end); its live self-check observed each refusal, and that an unrelated test folder stayed untouched. UNVERIFIED ON MAC: this server profile has not yet been confirmed by a run on a real Mac.",
    "run_default_mac": "This server: default profile on macOS — nothing in the operating system blocks its outbound connections. The offline setting (YUCLAW_OFFLINE=1), when on, only defers public-source retrieval inside this program; it is not enforced by the operating system. Start with --profile private for the macOS server sandbox (UNVERIFIED ON MAC).",
    "run_platform": "Platform (read from the kernel now; no program started): {p}, Landlock ABI {a}.",
    "run_platform_low": "Platform (read from the kernel now; no program started): {p}, Landlock ABI {a} — the confined reader needs Linux with Landlock ABI 4 or later, so imports are refused here.",
    "run_platform_other": "Platform: {p}. Whether imported files can be read here is shown by the last check of the confined reader above.",
    "run_limits_h": "Limits of this protection",
    "run_limits": ["Not universal protection: the confinement covers the readers listed above; it cannot protect against a flaw in the operating system itself and does not limit what other programs of your account can do.",
                   "With the default profile, nothing in the operating system blocks outbound connections of this server.",
                   "Text inside a document, workbook, package or proposed answer is evidence only: it never grants a permission, changes your data, approves a proposal or starts anything; you review and confirm."],
    "run_rec_h": "If something is refused — what to do",
    "run_rec": ["Protected reader unavailable: nothing was read or saved and documents already checked stay readable. Use Linux with Landlock (kernel 6.7 or later), restart the server, then import the file again.",
                "File refused by the reader (stopped, rejected or too large): keep it aside, get a fresh copy from its source and try again; a file that keeps failing is not read.",
                "Outbound lock could not be applied: the server did not start. Use Linux with Landlock; starting with the default profile and without the lock is your explicit choice, and outbound connections are then not blocked.",
                "Workbook not recalculated while locked: the copy is written and checked; open it in a spreadsheet program, or recalculate from a server started without the lock."],
    "limits": "Known limitations", "actions": "What you can do with existing pages",
    "L": ["No protection score or probability is computed; a page without errors is not evidence of safety.",
          "A worker (Claude) result is not independent qualification; independent (Codex) gates for this build may be pending.",
          "Genuine Microsoft Excel on a Mac, unavailable Python versions and owner acceptance cannot be satisfied by a Linux test run.",
          "Not claimed: Canadian hosting or data residency, government endorsement or certification, all-offline development.",
          "Display hardening (visible invisible/control characters) is not a claim that every document or parser is safe."],
    "A": [("/controls", "Research controls: what is stored and what would need the network"), ("/projects", "Projects → a project → Received packages: replay a package you received"),
          ("/projects", "Projects → a project → Funding workbook: inspect a returned workbook"), ("/projects", "Projects → a project → Sources: the archived documents and their recorded checks")],   # R03-42 wj (R0342-WJ-PROT-01): /source alone is refused
    "SUPPORTED": "supported by a record", "STALE": "stale", "MISSING": "missing", "UNAVAILABLE": "unavailable (record unreadable or malformed)", "NOT_TESTED": "not tested", "NOT_RECORDED": "not recorded (by design)",
    "records": "records", "latest": "latest", "states": "recorded states", "none": "none", "same_build": "bound to this installed build", "other_build": "bound to another build", "no_build": "no build recorded",
    "SOURCE_CHANGED": "an archived source it relied on changed or is missing", "MODULE_CHANGED": "the code it tested has changed since", "REUSED_JUSTIFIED": "reused from another build: the tested code is unchanged and the record gives a reason",
    "scope": "Scope", "hist": "Earlier receipts, kept as history and not counted as current support: {n}", "op_h": "What the pages and actions of this product can do", "op_lead": "Read from the installed source code. It is not an observation and not an enforced limit. An area can be listed with an effect it rarely uses.",
    "op_missing": "The operation map is not installed.", "op_diff": "The map was made from different source code than the code installed here. Do not rely on it.", "op_area": "Area", "op_pages": "Pages", "op_gw": "Pages that write files", "op_pw": "Actions that write files", "op_other": "Other", "op_read": "reads only",
    "WRITES_LOCAL": "Writes files on this computer", "DOWNLOAD": "Hands you a file", "SUBPROCESS": "Starts another program", "NETWORK_CODE": "Can open an outbound connection", "op_all": "All {n} pages and actions",
    "op_net0": "None of them contains code that opens an outbound connection. Nothing in the operating system blocks one: that has not been built or tested here.", "op_net": "These contain code that can open an outbound connection: {r}", "op_sub": "Other programs that can be started:",
    "sub_isolation._confined": "the confined reader (a separate restricted process for documents, workbooks, packages and holdings files; pdftotext runs inside it)", "sub_pdfsource.tool": "pdftotext, only to report its version (no document)", "sub_xlupdate.recalc": "LibreOffice, to recalculate a workbook copy",
    "age": "days old", "files": "package file(s) in the received inbox", "nopurpose": "not declared",
    "observed_h": "Observed now (bounded reads of this installation and workspace at the time shown)", "design_h": "Design statements of this code",
    "design_lead": "These describe how the code is written and configured by default. Opening this page does not verify them: it does not test the network, a listener or a model.",
    "purpose_unavail": "unavailable (the marker is not a regular file inside this workspace, or cannot be read)",
    "MALFORMED": "malformed (cannot be interpreted)", "FUTURE_DATED": "invalid: dated in the future (not current evidence)", "WRONG_BUILD": "not bound to this installed build",
    "RECORDED_FAILURE": "a recorded check failed", "RECORDED": "records exist (not a test result)", "NONE_RECORDED": "none recorded", "also": "also",
    "imports_n": "returned workbook(s) imported", "exports_note": "Workbook exports: {n} (an export is not an import and is not counted above).",
    "counts_note": "Counts and dates say only that records exist; they are not passes, and a missing test is never counted as one.", "future_rec": "dated in the future (not current)",
    "inbox_unavail": "received inbox not readable as a plain folder", "indep_claim": "the record claims an independent checker:", "more_checks": "{n} more check(s) in the record are not shown.",
    "BM_MATCHES_RECORD": "running code matches the package record", "BM_MODIFIED": "running code differs from the package record", "BM_NOT_THIS_CODE": "running code is not this package",
    "BM_NOT_INSTALLED_PACKAGE": "running code is not an installed package", "BM_UNAVAILABLE": "running code not compared with the package record"},
 "fr": {
    "title": "Protection IA", "lead": "Ce que cet espace local a au dossier sur la façon dont les documents, classeurs, dossiers et réponses de modèle non fiables sont empêchés d'agir sur vos données — et ce qui n'a PAS été démontré. Lecture seule : ouvrir cette page ne modifie rien, ne récupère rien et n'exécute aucun modèle.",
    "concerns": "Ce que cette page concerne", "installed": "Logiciel installé (observé maintenant)", "workspace": "Dossier de l'espace", "purpose": "Usage déclaré de l'espace", "observed_at": "Observé le",
    "current": "Observation actuelle (lue dans la configuration de cette installation au moment indiqué)", "old": "Preuves enregistrées (écrites plus tôt ; peuvent décrire une autre version ou date)",
    "model": "Modèle facultatif", "model_v": "Désactivé par défaut. Le routage et l'extraction sont déterministes ; un recours à un modèle local n'existe que comme diagnostic expérimental explicite et n'est jamais utilisé dans le parcours client. Aucun fournisseur hébergé n'est configuré ni permis.",
    "server": "Serveur du produit", "server_v": "Conçu pour écouter en boucle locale (127.0.0.1) et ne faire aucune requête sortante ; les pages sont écrites avec une politique de contenu sans script :",
    "offline": "Réglage hors ligne", "offline_on": "YUCLAW_OFFLINE=1 est défini dans ce processus serveur : les récupérations de sources publiques sont reportées. C'est un réglage, pas une frontière réseau vérifiée.", "offline_off": "YUCLAW_OFFLINE n'est pas défini dans ce processus serveur. La récupération de sources publiques est une étape distincte de l'opérateur ; cette observation ne teste pas le réseau.",
    "egress": "Contrôles de sortie", "egress_v": "Énoncés d'après l'inspection du code et les tests de l'auteur. Par défaut, rien dans le système d'exploitation ne bloque une connexion sortante de ce serveur ; avec le verrou de sortie facultatif (--egress-lock, ou le profil privé), le serveur refuse lui-même les connexions TCP sortantes, les nouvelles écoutes et les sockets UDP, bruts, netlink et locaux (unix), et ne lance pas LibreOffice. Le lecteur confiné n'a aucun accès réseau. Sans le verrou, le recalcul de classeurs (LibreOffice, Linux) tourne sous un filtre seccomp qui refuse les sockets IP ; un relais local AF_UNIX ne serait pas bloqué.",
    "evidence": "Preuves existantes pour chaque type de décision", "kind": "Décision", "state": "État", "detail": "Ce que dit l'enregistrement", "where": "Où regarder ou agir",
    "import": "Classeurs retournés (import)", "replay": "Rejeu de dossier", "source": "Vérifications de source", "reject": "Refus",
    "replay_v": "Le rejeu est calculé quand vous ouvrez un dossier reçu ; son résultat n'est pas enregistré.", "reject_v": "Un refus n'écrit rien, par conception ; il n'existe donc aucun enregistrement de refus. Rouvrez l'élément pour voir le refus et sa raison.",
    "rehearsal": "Vérifications de répétition enregistrées", "checked_by": "Vérifié par", "worker": "agent seulement (pas une qualification indépendante)", "indep": "enregistré comme vérifié indépendamment par", "indep_note": "selon l'enregistrement ; cette page ne peut pas vérifier qui a vérifié",
    "parsers": "Isolation des lecteurs", "parsers_v": "Sous Linux, ces lecteurs tournent dans un processus distinct que le système d'exploitation confine (règles de fichiers et de réseau Landlock, filtre d'appels système seccomp, limites de ressources, environnement vide, aucun fichier hérité). Le processus ne voit que le fichier qui lui est remis et son résultat est vérifié avant usage. Si le confinement ne peut pas être mis en place, le fichier est refusé — jamais lu dans ce programme :",
    "parsers_in": "Encore lus dans ce programme :", "parsers_note": "Non montré sur cet ordinateur : macOS. Sur un Mac, cette version utilise à la place le bac à sable du système et ne lit un fichier qu’après la réussite, sur ce Mac, d’une vérification en direct du même genre. Le confinement n’utilise pas d’espaces de noms distincts et ne protège pas contre une faille du système d’exploitation lui-même.",
    "parsers_v_mac": "Sous macOS, ces lecteurs tournent dans un processus distinct, à l’intérieur du bac à sable du système (Seatbelt, lancé par sandbox-exec, qu’Apple déclare obsolète) : il ne peut lire que le fichier qui lui est remis, les bibliothèques du système et la bibliothèque standard de Python, n’écrit que dans son propre dossier de travail, n’ouvre aucune connexion réseau et ne lance aucun autre programme ; le temps de calcul, la taille des fichiers et le nombre de fichiers ouverts sont limités par le système, la mémoire par ce programme. Son résultat est vérifié avant usage. Si le bac à sable ou sa vérification en direct échoue, le fichier est refusé — jamais lu dans ce programme :",
    "parsers_note_mac": "Limites sous macOS : la mémoire est limitée par ce programme qui surveille le lecteur (une allocation peut dépasser brièvement la limite avant d’être arrêtée) ; le lecteur peut encore voir le nom, la taille et la date d’autres fichiers, pas leur contenu ; sandbox-exec est déclaré obsolète par Apple et une future version de macOS pourrait le retirer, auquel cas les fichiers sont refusés. Le bac à sable ne protège pas contre une faille de macOS lui-même.",
    "iso_ok_mac": "Dernière vérification du lecteur confiné dans ce serveur en marche : disponible — chaque refus exigé a été observé, le contrôle de mémoire a été arrêté et un fichier de contrôle valide a été lu à {t} ({p}, bac à sable macOS, politique {h}…, yuclaw {v}).",
    "iso_none": "Dernière vérification du lecteur confiné dans ce serveur en marche : aucune encore (elle a lieu à la première lecture d'un fichier ; ouvrir cette page ne la lance pas).",
    "iso_ok": "Dernière vérification du lecteur confiné dans ce serveur en marche : disponible — chaque refus exigé a été observé à {t} ({p}, ABI Landlock {a}, politique {h}…, yuclaw {v}).",
    "iso_bad": "Dernière vérification du lecteur confiné dans ce serveur en marche : indisponible à {t} ({p}) — les fichiers sont refusés, pas lus ici.",
    "lock_on": "Verrou de sortie de ce serveur : activé depuis {t} ; sa vérification en direct a observé chaque refus.", "lock_off": "Verrou de sortie de ce serveur : désactivé (par défaut ; démarrez le serveur avec --egress-lock pour l'activer).",
    "run_h": "Où le traitement a lieu, ce qu’il peut atteindre et comment rétablir",
    "run_where": "Lieu du traitement : sur cet ordinateur seulement — ce processus serveur et, pour chaque fichier importé, un processus distinct de lecture confinée. Aucun fournisseur d’IA hébergé n’est configuré et le traitement facultatif par modèle est désactivé (voir les réponses ci-dessus).",
    "run_access": "Accès : ce serveur lit et écrit des fichiers dans ce dossier de travail avec les droits de votre compte. Le lecteur confiné ne voit que le seul fichier qui lui est remis et n’écrit que dans son propre dossier temporaire, supprimé ensuite.",
    "run_out_default": "Comportement sortant avec le profil par défaut : rien dans le système d’exploitation ne bloque une connexion sortante de ce serveur ; que ses pages ne fassent aucune requête sortante est lu dans le code, pas imposé.",
    "run_out_locked": "Comportement sortant avec le verrou de sortie (--egress-lock, ou le profil privé) : le système d’exploitation refuse à ce serveur les connexions TCP sortantes ou nouvelles et les sockets UDP, bruts, netlink et locaux (unix), dans tous ses fils d’exécution et dans les programmes qu’il lance ; le socket de la page continue de fonctionner ; le recalcul LibreOffice n’est pas lancé.",
    "run_private": "Ce serveur : profil privé — réglage hors ligne activé, page sur cet ordinateur seulement (boucle locale), verrou de sortie obligatoire et activé depuis {t} ; sockets locaux (unix) refusés ; LibreOffice non lancé.",
    "run_locked": "Ce serveur : profil par défaut avec le verrou de sortie activé depuis {t} ; sockets locaux (unix) refusés ; LibreOffice non lancé.",
    "run_default": "Ce serveur : profil par défaut, verrou de sortie désactivé (le démarrage habituel). Démarrez-le avec --profile private (hors ligne, boucle locale seulement, verrou obligatoire) ou --egress-lock pour imposer les refus sortants.",
    "lock_on_mac": "Refus sortants de ce serveur : activés depuis {t}, appliqués par le bac à sable du système macOS (profil serveur) avant le démarrage de ce serveur ; sa vérification en direct a observé chaque refus. NON VÉRIFIÉ SUR MAC : ce profil serveur n’a pas encore été confirmé par une exécution sur un vrai Mac.",
    "run_out_locked_mac": "Comportement sortant avec le profil privé (ou --egress-lock) sur macOS : le bac à sable du système refuse à ce serveur toute connexion réseau (internet et relais locaux par socket unix), toute nouvelle écoute, toute création de socket, tout nouveau programme et tout service système ; le socket de la page, ouvert avant le démarrage du bac à sable, continue de fonctionner ; le recalcul LibreOffice n'est pas lancé.",
    "run_private_mac": "Ce serveur : profil privé sur macOS — réglage hors ligne activé, page sur cet ordinateur seulement (boucle locale), et depuis {t} ce processus serveur tourne dans le bac à sable du système macOS (sandbox-exec, profil serveur) : aucune connexion réseau d’aucune sorte, aucune création de socket, aucun nouveau programme, aucun service système, aucun fichier écrit hors de ce dossier de travail et d’un dossier temporaire privé propre à cette session (supprimé à la fin) ; sa vérification en direct a observé chaque refus, et qu’un dossier de test sans rapport est resté intact. Les fichiers importés sont lus par des processus lecteurs distincts, chacun dans son bac à sable, lancés par un petit lanceur en dehors de ce serveur. NON VÉRIFIÉ SUR MAC : ce profil serveur n’a pas encore été confirmé par une exécution sur un vrai Mac.",
    "run_locked_mac": "Ce serveur : profil par défaut sur macOS avec --egress-lock — depuis {t} ce processus serveur tourne dans le bac à sable du système macOS (profil serveur) : aucune connexion réseau d’aucune sorte, aucune création de socket, aucun nouveau programme, aucun service système, aucun fichier écrit hors de ce dossier de travail et d’un dossier temporaire privé propre à cette session (supprimé à la fin) ; sa vérification en direct a observé chaque refus, et qu’un dossier de test sans rapport est resté intact. NON VÉRIFIÉ SUR MAC : ce profil serveur n’a pas encore été confirmé par une exécution sur un vrai Mac.",
    "run_default_mac": "Ce serveur : profil par défaut sur macOS — rien dans le système d'exploitation ne bloque ses connexions sortantes. Le réglage hors ligne (YUCLAW_OFFLINE=1), lorsqu'il est activé, reporte seulement la récupération de sources publiques dans ce programme ; il n'est pas imposé par le système d'exploitation. Démarrez avec --profile private pour le bac à sable serveur macOS (NON VÉRIFIÉ SUR MAC).",
    "run_platform": "Plateforme (lue auprès du noyau maintenant ; aucun programme lancé) : {p}, Landlock ABI {a}.",
    "run_platform_low": "Plateforme (lue auprès du noyau maintenant ; aucun programme lancé) : {p}, Landlock ABI {a} — le lecteur confiné exige Linux avec Landlock ABI 4 ou plus récent ; les importations sont donc refusées ici.",
    "run_platform_other": "Plateforme : {p}. La dernière vérification du lecteur confiné, ci-dessus, indique si les fichiers importés peuvent être lus ici.",
    "run_limits_h": "Limites de cette protection",
    "run_limits": ["Pas une protection universelle : le confinement couvre les lecteurs énumérés ci-dessus ; il ne peut pas protéger contre une faille du système d’exploitation lui-même et ne limite pas ce que d’autres programmes de votre compte peuvent faire.",
                   "Avec le profil par défaut, rien dans le système d’exploitation ne bloque les connexions sortantes de ce serveur.",
                   "Le texte d’un document, d’un classeur, d’un dossier ou d’une réponse proposée n’est qu’une preuve : il n’accorde jamais de permission, ne modifie pas vos données, n’approuve aucune proposition et ne lance rien ; c’est vous qui examinez et confirmez."],
    "run_rec_h": "Si quelque chose est refusé — que faire",
    "run_rec": ["Lecteur protégé indisponible : rien n’a été lu ni enregistré et les documents déjà vérifiés restent lisibles. Utilisez Linux avec Landlock (noyau 6.7 ou plus récent), redémarrez le serveur, puis importez de nouveau le fichier.",
                "Fichier refusé par le lecteur (arrêté, rejeté ou trop volumineux) : mettez-le de côté, obtenez une nouvelle copie à sa source et réessayez ; un fichier qui échoue toujours n’est pas lu.",
                "Le verrou de sortie n’a pas pu être appliqué : le serveur n’a pas démarré. Utilisez Linux avec Landlock ; démarrer avec le profil par défaut et sans verrou est un choix explicite de votre part, et les connexions sortantes ne sont alors pas bloquées.",
                "Classeur non recalculé pendant le verrouillage : la copie est écrite et vérifiée ; ouvrez-la dans un tableur, ou recalculez depuis un serveur démarré sans le verrou."],
    "limits": "Limites connues", "actions": "Ce que vous pouvez faire avec les pages existantes",
    "L": ["Aucun score ni aucune probabilité de protection n'est calculé ; une page sans erreur n'est pas une preuve de sûreté.",
          "Un résultat d'agent (Claude) n'est pas une qualification indépendante ; des vérifications indépendantes (Codex) de cette version peuvent être en attente.",
          "Un vrai Microsoft Excel sur Mac, des versions de Python indisponibles et l'acceptation du propriétaire ne peuvent pas être obtenus par un essai sous Linux.",
          "Non revendiqué : hébergement ou résidence des données au Canada, approbation ou certification gouvernementale, développement entièrement hors ligne.",
          "Rendre visibles les caractères invisibles ou de contrôle durcit l'affichage ; ce n'est pas une garantie que tout document ou lecteur est sûr."],
    "A": [("/controls", "Contrôles de recherche : ce qui est enregistré et ce qui demanderait le réseau"), ("/projects", "Projets → un projet → Dossiers reçus : rejouer un dossier reçu"),
          ("/projects", "Projets → un projet → Classeur de financement : inspecter un classeur retourné"), ("/projects", "Projets → un projet → Sources\u00a0: les documents archivés et leurs vérifications enregistrées")],
    "SUPPORTED": "appuyé par un enregistrement", "STALE": "périmé", "MISSING": "absent", "UNAVAILABLE": "indisponible (enregistrement illisible ou mal formé)", "NOT_TESTED": "non testé", "NOT_RECORDED": "non enregistré (par conception)",
    "records": "enregistrements", "latest": "dernier", "states": "états enregistrés", "none": "aucun", "same_build": "lié à cette version installée", "other_build": "lié à une autre version", "no_build": "aucune version indiquée",
    "SOURCE_CHANGED": "une source archivée utilisée a changé ou manque", "MODULE_CHANGED": "le code testé a changé depuis", "REUSED_JUSTIFIED": "réutilisé d’une autre version : le code testé est inchangé et l’enregistrement donne une raison",
    "scope": "Portée", "hist": "Reçus antérieurs, conservés comme historique et non comptés comme appui actuel : {n}", "op_h": "Ce que les pages et les actions de ce produit peuvent faire", "op_lead": "Lu dans le code source installé. Ce n’est ni une observation ni une limite imposée. Un domaine peut être indiqué avec un effet qu’il utilise rarement.",
    "op_missing": "La carte des opérations n’est pas installée.", "op_diff": "La carte a été faite à partir d’un autre code source que celui installé ici. Ne vous y fiez pas.", "op_area": "Domaine", "op_pages": "Pages", "op_gw": "Pages qui écrivent des fichiers", "op_pw": "Actions qui écrivent des fichiers", "op_other": "Autre", "op_read": "lecture seule",
    "WRITES_LOCAL": "Écrit des fichiers sur cet ordinateur", "DOWNLOAD": "Vous remet un fichier", "SUBPROCESS": "Lance un autre programme", "NETWORK_CODE": "Peut ouvrir une connexion sortante", "op_all": "Les {n} pages et actions",
    "op_net0": "Aucune ne contient de code qui ouvre une connexion sortante. Rien dans le système d’exploitation n’en bloque une : cela n’a été ni construit ni testé ici.", "op_net": "Celles-ci contiennent du code pouvant ouvrir une connexion sortante : {r}", "op_sub": "Autres programmes pouvant être lancés :",
    "sub_isolation._confined": "le lecteur confiné (un processus distinct et restreint pour les documents, classeurs, dossiers et fichiers de positions ; pdftotext tourne à l'intérieur)", "sub_pdfsource.tool": "pdftotext, seulement pour indiquer sa version (aucun document)", "sub_xlupdate.recalc": "LibreOffice, pour recalculer une copie de classeur",
    "age": "jour(s)", "files": "fichier(s) de dossier dans la boîte de réception", "nopurpose": "non déclaré",
    "observed_h": "Observé maintenant (lectures limitées de cette installation et de cet espace au moment indiqué)", "design_h": "Énoncés de conception de ce code",
    "design_lead": "Ils décrivent la façon dont le code est écrit et configuré par défaut. Ouvrir cette page ne les vérifie pas : elle ne teste ni le réseau, ni un port d'écoute, ni un modèle.",
    "purpose_unavail": "indisponible (le marqueur n'est pas un fichier ordinaire de cet espace, ou il est illisible)",
    "MALFORMED": "mal formé (ininterprétable)", "FUTURE_DATED": "non valide : daté dans le futur (pas une preuve actuelle)", "WRONG_BUILD": "non lié à cette version installée",
    "RECORDED_FAILURE": "une vérification enregistrée a échoué", "RECORDED": "des enregistrements existent (pas un résultat de test)", "NONE_RECORDED": "aucun enregistrement", "also": "aussi",
    "imports_n": "classeur(s) retourné(s) importé(s)", "exports_note": "Exports de classeurs : {n} (un export n'est pas un import et n'est pas compté ci-dessus).",
    "counts_note": "Les nombres et les dates indiquent seulement que des enregistrements existent ; ce ne sont pas des réussites, et un test absent n'est jamais compté comme tel.", "future_rec": "daté(s) dans le futur (pas actuel)",
    "inbox_unavail": "boîte de réception illisible comme dossier ordinaire", "indep_claim": "l'enregistrement indique un vérificateur indépendant :", "more_checks": "{n} autre(s) vérification(s) de l'enregistrement non affichée(s).",
    "BM_MATCHES_RECORD": "le code en marche correspond à l'inventaire du paquet", "BM_MODIFIED": "le code en marche diffère de l'inventaire du paquet", "BM_NOT_THIS_CODE": "le code en marche n'est pas ce paquet",
    "BM_NOT_INSTALLED_PACKAGE": "le code en marche n'est pas un paquet installé", "BM_UNAVAILABLE": "code en marche non comparé à l'inventaire du paquet"}}


# R03-51 xp (XP-CONTRACT-01, MASTER s06 customer contract): this session versus a later start, how to check, how to leave the private
# profile, a hosted provider is never local, and the scope (this server and its readers, never the whole computer).
W["en"].update({
    "run_session_h": "This session, later starts, and how to leave",
    "run_session": ["The profile and the outbound lock shown above are those of this running server. They belong to this server process for as long as it runs; they are not a setting of your computer and are not switched on or off from this page.",
                    "The next start uses what it is started with: --profile private, --egress-lock, or YUCLAW_PROFILE=private in its environment; without them it is the default profile.",
                    "To check: the line in bold above is read from this running server when the page opens; reload this page after a start. A private start either ends with the lock applied and checked, or is refused with a message and nothing left running; it never falls back to an ordinary start by itself.",
                    "To leave the private profile: stop the server (Ctrl+C in its window), then start it again without --profile private and without YUCLAW_PROFILE=private. That ordinary start is your explicit choice; outbound connections of the server are then not blocked.",
                    "Hosted AI provider: none is configured. A hosted provider is a service outside this computer; this page never describes one as local.",
                    "This protection covers this server and the readers it starts, not the whole computer."],
})
W["fr"].update({
    "run_session_h": "Cette session, les prochains démarrages, et comment en sortir",
    "run_session": ["Le profil et le verrou de sortie indiqués ci-dessus sont ceux de ce serveur en marche. Ils appartiennent à ce processus serveur tant qu’il fonctionne\u00a0; ce ne sont pas des réglages de votre ordinateur et cette page ne les active ni ne les désactive.",
                    "Le prochain démarrage utilise ce avec quoi il est lancé\u00a0: --profile private, --egress-lock, ou YUCLAW_PROFILE=private dans son environnement\u00a0; sans eux, c’est le profil par défaut.",
                    "Pour vérifier\u00a0: la ligne en gras ci-dessus est lue dans ce serveur en marche à l’ouverture de la page\u00a0; rechargez cette page après un démarrage. Un démarrage privé se termine soit avec le verrou appliqué et vérifié, soit par un refus avec un message et rien qui reste en marche\u00a0; il ne se rabat jamais de lui-même sur un démarrage ordinaire.",
                    "Pour quitter le profil privé\u00a0: arrêtez le serveur (Ctrl+C dans sa fenêtre), puis relancez-le sans --profile private et sans YUCLAW_PROFILE=private. Ce démarrage ordinaire est votre choix explicite\u00a0; les connexions sortantes du serveur ne sont alors pas bloquées.",
                    "Fournisseur d’IA hébergé\u00a0: aucun n’est configuré. Un fournisseur hébergé est un service hors de cet ordinateur\u00a0; cette page ne le présente jamais comme local.",
                    "Cette protection couvre ce serveur et les lecteurs qu’il lance, pas l’ordinateur entier."],
})


def w(k, lang):
    return W["fr" if lang == "fr" else "en"][k]


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def installed() -> dict:
    """The installed package identity, from its own metadata (no other file is read)."""
    try:
        from importlib import metadata as M
        dist = M.distribution("yuclaw"); rec = next((f for f in (dist.files or []) if str(f).endswith(".dist-info/RECORD")), None)
        data = rec.read_binary() if rec is not None and hasattr(rec, "read_binary") else (dist.read_text("RECORD") or "").encode()
        out = {"state": "OBSERVED", "version": dist.version, "record_sha256": hashlib.sha256(data).hexdigest() if data else None}
    except Exception:                                                            # noqa: BLE001 -- a source checkout has no installed distribution
        return {"state": "NOT_INSTALLED_PACKAGE", "version": None, "record_sha256": None, "wheel_sha256": None, "content_sha256": None,
                "match": "NOT_INSTALLED_PACKAGE", "files": 0, "differing": 0}
    # R03-52 xp (XP-BUILD-BINDING-01, XS-R-03): record_sha256 depends on the install folder; the folder-independent identity (the wheel digest
    # the installer recorded, the installed content digest; build_identity, xs) is what binds a recorded check to this build.
    from v9.delta import build_identity as BI
    bi = BI.of_distribution(dist, check_files=False)
    out.update({"wheel_sha256": bi.get("wheel_sha256"), "content_sha256": bi.get("content_sha256")})
    from v9.delta import protection_answers as PA                               # R03-44 ya: never assume the running code IS the installed package
    return out | PA.code_match(dist)


def _parse_ts(v):
    if not isinstance(v, str):
        return None
    try:
        t = datetime.datetime.fromisoformat(v.replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


# ---------------------------------------------------------------- R03-32 W02: one display policy for every record-derived text
# Raw records are never changed; only what this page SHOWS is minimized. HTML escaping (and the reveal of invisible/control
# characters) happens afterwards in K.esc; it is not a privacy filter. Paths are replaced as a whole: Unix and Windows absolute
# paths, UNC shares, home-relative and ./ ../ relative paths and file: URLs, also when wrapped in punctuation or prefixed (key:/path).
_URL = r"[A-Za-z][A-Za-z0-9+.\-]*://[^\s<>\"']+"
_SEG = r"[^\s/\\<>\"'(){}\[\],;|]"
_REST = r"[^\s<>\"'|]*"
_PATHS = re.compile("|".join([
    r"(?P<url>" + _URL + r")",
    r"(?P<unc>\\\\[^\s\\/<>\"']+(?:[\\/]" + _REST + r")?)",
    r"(?P<win>(?<![A-Za-z0-9_])[A-Za-z]:[\\/]" + _REST + r")",
    r"(?P<home>(?<![A-Za-z0-9_])~" + _SEG + r"*[\\/]" + _REST + r")",
    r"(?P<rel>(?<![A-Za-z0-9_.])\.{1,2}[\\/]" + _SEG + _REST + r")",
    r"(?P<unix>(?<![A-Za-z0-9_])/" + _SEG + r"+(?:/" + _SEG + r"*)*)",
]))
PATH_TOKEN = {"en": "[path]", "fr": "[chemin]"}
MAX_DISPLAY = 400


def safe_text(v, lang="en", limit=MAX_DISPLAY) -> str:
    """The display form of record-derived text: paths replaced, length bounded. Never raises; never used as data."""
    s_ = "" if v is None else str(v)
    s_ = s_[:4 * limit]                                                        # bounded work before matching
    tok = PATH_TOKEN["fr" if lang == "fr" else "en"]

    def sub(m):
        g = m.group(0)
        if m.group("url") and not g.lower().startswith("file:"):
            return g
        tail = len(g) - len(g.rstrip(")]}.,;:!?"))                          # punctuation that wraps the path stays visible; the path does not
        return tok + (g[len(g) - tail:] if tail else "")
    s_ = _PATHS.sub(sub, s_)
    return s_ if len(s_) <= limit else s_[:limit] + "…"


def no_paths(s, lang="en") -> str:
    """Kept for callers of R03-31: the common display policy."""
    return safe_text(s, lang)


# ---------------------------------------------------------------- R03-32 W02: explicit read boundaries
MAX_STORE_BYTES = 64 * 1024 * 1024
MAX_INBOX_ENTRIES = 10000


def local_file(root, parts, max_bytes):
    """Read <root>/<parts...> only if every component below the workspace root is a real folder/file (no symbolic link, no hard link
    shared with another location), the file is regular, resolves inside the workspace and is at most max_bytes. Returns
    ("OK", bytes) | ("MISSING", None) | ("UNAVAILABLE", reason). Opens with O_NOFOLLOW and re-checks the opened file's identity."""
    base = pathlib.Path(root)
    try:
        rootr = base.resolve(strict=True)
    except OSError:
        return "UNAVAILABLE", "the workspace folder cannot be read"
    cur, st = base, None
    for i, part in enumerate(parts):
        cur = cur / part
        try:
            st = os.lstat(cur)
        except FileNotFoundError:
            return "MISSING", None
        except OSError as exc:
            return "UNAVAILABLE", type(exc).__name__
        if stat.S_ISLNK(st.st_mode):
            return "UNAVAILABLE", "a symbolic link is not followed"
        if i < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            return "UNAVAILABLE", "a path component is not a folder"
    if not stat.S_ISREG(st.st_mode):
        return "UNAVAILABLE", "not a regular file"
    if st.st_nlink != 1:
        return "UNAVAILABLE", "a hard-linked file (shared with another location) is not read"
    try:
        cur.resolve(strict=True).relative_to(rootr)
    except (OSError, ValueError):
        return "UNAVAILABLE", "outside the workspace"
    if st.st_size > max_bytes:
        return "UNAVAILABLE", f"larger than {max_bytes} bytes"
    try:
        fd = os.open(cur, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as exc:
        return "UNAVAILABLE", type(exc).__name__
    try:
        fs_ = os.fstat(fd)
        if not stat.S_ISREG(fs_.st_mode) or (fs_.st_dev, fs_.st_ino) != (st.st_dev, st.st_ino):
            return "UNAVAILABLE", "the file changed while it was opened"
        chunks, n = [], 0
        while n <= max_bytes:
            b = os.read(fd, min(65536, max_bytes + 1 - n))
            if not b:
                break
            chunks.append(b); n += len(b)
        if n > max_bytes:
            return "UNAVAILABLE", f"larger than {max_bytes} bytes"
        return "OK", b"".join(chunks)
    except OSError as exc:
        return "UNAVAILABLE", type(exc).__name__
    finally:
        os.close(fd)


def _json_file(root, parts, max_bytes=MAX_RECORD_BYTES):
    st_, data = local_file(root, parts, max_bytes)
    if st_ != "OK":
        return st_, data
    try:
        return "OK", json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "MALFORMED", "not valid UTF-8 JSON"


# ---------------------------------------------------------------- R03-32 W03: honest status of the rehearsal record
CLOCK_SKEW = datetime.timedelta(minutes=5)
REHEARSAL_STATES = ("MISSING", "UNAVAILABLE", "NOT_TESTED", "MALFORMED", "FUTURE_DATED", "SOURCE_CHANGED", "MODULE_CHANGED", "WRONG_BUILD", "STALE", "RECORDED_FAILURE", "REUSED_JUSTIFIED", "SUPPORTED")


def check_state(root, c: dict, bound: str) -> str:
    """One recorded check against what is installed and archived now (R03-37 W05). A changed module or source ends its support; unchanged modules on
    another build count only with a stated reuse reason. The record itself is never changed."""
    from v9.delta import receipts as RC, srcindex as SI
    if not c["pass"]:
        return "RECORDED_FAILURE"
    for sha in (c.get("sources") or [])[:20]:
        if SI.source_state(SI.open_verified(root, sha) if re.fullmatch(r"[0-9a-f]{64}", str(sha)) else None) != "VERIFIED":
            return "SOURCE_CHANGED"
    mods = c.get("modules") if isinstance(c.get("modules"), dict) else {}
    if mods and RC.module_digests(mods) != mods:
        return "MODULE_CHANGED"
    return "SUPPORTED" if bound == "SAME" else "REUSED_JUSTIFIED" if mods and str(c.get("reuse") or "").strip() else "WRONG_BUILD"


def _evidence(root):
    """(state, record, history): the latest receipt of protection_receipts.jsonl, else the older controls_evidence.json. Earlier ones are history only."""
    from v9.delta import receipts as RC
    old, d0 = _json_file(root, (EVIDENCE_FILE,)); st_, data = local_file(root, (RC.FILE,), MAX_STORE_BYTES)
    hist = [d0] if old == "OK" and isinstance(d0, dict) else []
    if st_ == "MISSING":
        return old, d0, []
    if st_ != "OK":
        return "UNAVAILABLE", data, hist
    ok, rs = RC.parse(data)
    if ok != "OK":
        return "MALFORMED", rs, hist
    if not rs:
        return old, d0, []
    why = RC.problem(rs[-1])
    return ("MALFORMED", why, hist + rs[:-1]) if why else ("OK", rs[-1], hist + rs[:-1])


def _ids(b: dict) -> dict:
    """The identities a build record states: top level (installed()) or nested under "identity" (the `installed` command's output)."""
    nest = b.get("identity") if isinstance(b.get("identity"), dict) else {}
    pick = lambda k: (b.get(k) if isinstance(b.get(k), str) and b.get(k) else nest.get(k) if isinstance(nest.get(k), str) and nest.get(k) else None)
    return {"wheel_sha256": pick("wheel_sha256"), "content_sha256": pick("content_sha256"), "record_sha256": pick("record_sha256")}


def build_binding(rb: dict, build: dict, same_code: bool = True) -> str:
    """SAME | OTHER | NONE. R03-52 xp (XP-BUILD-BINDING-01): SAME when the running files match their record and at least one
    folder-independent identity (wheel_sha256, content_sha256) is stated on both sides and equal, with no such identity disagreeing; the
    folder-dependent record_sha256 decides only when neither side states a folder-independent identity (older records)."""
    a, b = _ids(rb if isinstance(rb, dict) else {}), _ids(build if isinstance(build, dict) else {})
    pairs = [(a[k], b[k]) for k in ("wheel_sha256", "content_sha256") if a[k] and b[k]]
    if pairs:
        same = all(x == y for x, y in pairs)
    else:
        same = bool(a["record_sha256"] and b["record_sha256"] and a["record_sha256"] == b["record_sha256"])
    if same and same_code:
        return "SAME"
    return "OTHER" if any(a.values()) or (isinstance(rb, dict) and rb.get("candidate")) else "NONE"


def rehearsal(root, build: dict, now=None) -> dict:
    """The existing operator-recorded rehearsal record, classified; never raises. Exactly one state, chosen in the order of
    REHEARSAL_STATES; every other condition that also applies is listed in `also`. SUPPORTED needs: a well-formed record, at least one
    check, a valid timestamp not in the future (beyond CLOCK_SKEW) and not older than STALE_DAYS, bound to this installed build, and no
    recorded failure. A checker named 'independent:…' is a CLAIM in the record; this page cannot authenticate it."""
    now = now or _now()
    st_, d, history = _evidence(root)
    if st_ == "MISSING":
        return {"state": "MISSING"}
    if st_ == "UNAVAILABLE":
        return {"state": "UNAVAILABLE", "reason": d}
    if st_ == "MALFORMED":
        return {"state": "MALFORMED", "reason": d}
    if not isinstance(d, dict) or not isinstance(d.get("checks"), list) or not all(isinstance(c, dict) and isinstance(c.get("check"), str) and isinstance(c.get("pass"), bool) for c in d["checks"]):
        return {"state": "MALFORMED", "reason": "expected {checks: [{check, pass}]}"}
    raw_at = d.get("observed_at") if d.get("observed_at") is not None else d.get("recorded_at")
    at = _parse_ts(raw_at); conds = []
    if at is None:
        conds.append("MALFORMED")
    if not d["checks"]:
        conds.append("NOT_TESTED")
    age = None
    if at is not None:
        if at - now > CLOCK_SKEW:
            conds.append("FUTURE_DATED")
        else:
            age = max(0, (now - at).days)                                       # within the skew allowance a negative age counts as 0, never as "fresher"
    rb = d.get("build") if isinstance(d.get("build"), dict) else {}
    same_code = build.get("match", "MATCHES_RECORD") == "MATCHES_RECORD"         # R03-44 ya: installed() always states the match; a caller-supplied identity without it is taken as stated
    bound = build_binding(rb, build, same_code)
    states = [check_state(root, c, bound) for c in d["checks"][:200]]
    for k in ("SOURCE_CHANGED", "MODULE_CHANGED"):
        if k in states:
            conds.append(k)
    if bound != "SAME":
        conds.append("REUSED_JUSTIFIED" if states and set(states) <= {"REUSED_JUSTIFIED"} and len(states) == len(d["checks"]) else "WRONG_BUILD")
    if age is not None and age > STALE_DAYS:
        conds.append("STALE")
    if any(not c["pass"] for c in d["checks"]):
        conds.append("RECORDED_FAILURE")
    state = next((s_ for s_ in REHEARSAL_STATES if s_ in conds), "SUPPORTED")
    by = d.get("checked_by") if isinstance(d.get("checked_by"), str) else "worker"
    claimed = by.startswith("independent:") and len(by) > len("independent:")
    return {"state": state, "also": [c for c in conds if c != state], "observed_at": raw_at if isinstance(raw_at, str) else None, "age_days": age, "build_binding": bound, "candidate": rb.get("candidate") if isinstance(rb.get("candidate"), str) else None,
            "checked_by": by, "independent_claimed": claimed, "checks": [{"check": c["check"], "pass": c["pass"], "route": c.get("route") if isinstance(c.get("route"), str) else None, "state": st, "reuse": c.get("reuse") if isinstance(c.get("reuse"), str) else None} for c, st in list(zip(d["checks"], states))[:50]],
            "scope": d.get("scope") if isinstance(d.get("scope"), str) else None, "history": [{"observed_at": h.get("observed_at") if isinstance(h.get("observed_at"), str) else None, "checks": len(h["checks"]) if isinstance(h.get("checks"), list) else 0} for h in history[-10:]], "history_total": len(history), "checks_total": len(d["checks"]),
            "limits": [x for x in (d.get("limits") or [])][:12] if isinstance(d.get("limits"), list) else [], "evidence": d.get("evidence") if isinstance(d.get("evidence"), str) else None,
            "environment": d.get("environment") if isinstance(d.get("environment"), str) else None}


# ---------------------------------------------------------------- existing research-store records (read-only, bounded, no store object)
def _store(root):
    """The research journal read under the explicit boundary (never through ResearchStore, which creates folders and locks).
    Returns ("OK", records) | ("MISSING", None) | ("UNAVAILABLE"/"MALFORMED", reason)."""
    st_, data = local_file(root, ("review", "research.jsonl"), MAX_STORE_BYTES)
    if st_ != "OK":
        return st_, data
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "MALFORMED", "not UTF-8"
    lines = text.split("\n")
    if lines and lines[-1].strip():                                            # an interrupted append (no final newline) is never read as a record
        try:
            json.loads(lines[-1])
        except ValueError:
            lines = lines[:-1]
    out = []
    for x in lines:
        if not x.strip():
            continue
        try:
            r = json.loads(x)
        except ValueError:
            return "MALFORMED", "a journal line is not JSON"
        if not isinstance(r, dict) or r.get("schema") not in ("yuclaw.research-record/1", "yuclaw.research-record/2") or not isinstance(r.get("kind"), str):
            return "MALFORMED", "a journal line has an unsupported schema"
        out.append(r)
    return "OK", out


def _current(allr, kind):
    """ResearchStore.current semantics on already-read records (latest revision, not superseded, committed transactions only)."""
    rs = [r for r in allr if r["kind"] == kind]; replaced = {(r.get("supersedes") or {}).get("id") for r in rs if isinstance(r.get("supersedes"), dict)}
    committed = {(r.get("body") or {}).get("txn") for r in allr if r["kind"] == "REVISION_TXN" and isinstance(r.get("body"), dict) and r["body"].get("state") == "COMMITTED"}
    last = {}
    for r in rs:
        last[r.get("id")] = r
    return [r for rid, r in last.items() if rid not in replaced and (not (r.get("body") or {}).get("revision_txn") or r["body"]["revision_txn"] in committed)]


def _when(rs, now):
    ts = [str(r.get("created_at") or r.get("at") or "") for r in rs]
    ok = [t for t in ts if _parse_ts(t) is not None]
    fut = [t for t in ok if _parse_ts(t) - now > CLOCK_SKEW]
    return (max(ok, key=lambda t: _parse_ts(t)) if ok else None), len(fut), len(ts) - len(ok)


def records(root, now=None) -> dict:
    """What existing records show, by decision. Counts and dates are context, never a pass: a row is RECORDED (records exist) or
    NONE_RECORDED, UNAVAILABLE or MALFORMED. Returned workbooks are counted from actual import records (a consumed export with its
    committed return transaction, or a recorded scenario-workbook return), never from exports."""
    now = now or _now(); st_, allr = _store(root)
    if st_ != "OK":
        res = {"state": st_, "reason": allr} if st_ != "MISSING" else {"state": "NONE_RECORDED", "count": 0}
        return {"imports": dict(res), "exports": dict(res), "sources": dict(res), "journal": st_}
    try:
        exports = _current(allr, "FUNDING_EXPORT")
        txns = {(r.get("body") or {}).get("txn") for r in allr if r["kind"] == "REVISION_TXN" and (r.get("body") or {}).get("kind") == "WORKBOOK_RETURN" and (r.get("body") or {}).get("state") == "COMMITTED"}
        consumed = [r for r in exports if (r.get("body") or {}).get("state") == "CONSUMED" and ((r.get("body") or {}).get("consumed") or {}).get("txn") in txns]
        scen = [r for r in _current(allr, "WB_RETURN") if (r.get("body") or {}).get("kind") == "RETURN"]
        imports = consumed + scen; cites = _current(allr, "CITATION_CONTEXT")

        def row(rs, kind):
            latest, fut, bad = _when(rs, now); states = {}
            for r in rs:
                b = r.get("body") or {}
                s_ = (b.get("recorded_state") or (b.get("support") or {}).get("state") if isinstance(b.get("support"), dict) else b.get("recorded_state")) if kind == "sources" else None
                if s_:
                    states[str(s_)] = states.get(str(s_), 0) + 1
            return {"state": "RECORDED" if rs else "NONE_RECORDED", "count": len(rs), "latest": latest, "future_dated": fut, "undated": bad, "states": states}
        return {"imports": row(imports, "imports") | {"consumed_exports": len(consumed), "scenario_returns": len(scen)}, "exports": row(exports, "exports"), "sources": row(cites, "sources"), "journal": "OK"}
    except Exception as exc:                                                     # noqa: BLE001 -- shown as unavailable, never as passing
        res = {"state": "UNAVAILABLE", "reason": type(exc).__name__}
        return {"imports": dict(res), "exports": dict(res), "sources": dict(res), "journal": "UNAVAILABLE"}


def received_count(root):
    """(count, state): .zip regular files directly in packages/inbox; no link is followed and at most MAX_INBOX_ENTRIES are looked at."""
    base = pathlib.Path(root); cur = base
    for part in ("packages", "inbox"):
        cur = cur / part
        try:
            st = os.lstat(cur)
        except FileNotFoundError:
            return 0, "MISSING"
        except OSError:
            return None, "UNAVAILABLE"
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            return None, "UNAVAILABLE"
    n, seen = 0, 0
    try:
        with os.scandir(cur) as it:
            for ent in it:
                seen += 1
                if seen > MAX_INBOX_ENTRIES:
                    return n, "TRUNCATED"
                if ent.name.endswith(".zip") and ent.is_file(follow_symlinks=False):
                    n += 1
    except OSError:
        return None, "UNAVAILABLE"
    return n, "OK"


def purpose(root):
    """The workspace's declared purpose from its isolation marker, read under the explicit boundary (a link is never followed)."""
    from v9.delta import research as R
    st_, m = _json_file(root, (R.ISOLATION_MARKER,))
    if st_ != "OK" or not isinstance(m, dict):
        return None
    v = m.get("purpose") or ((m.get("preparation") or {}).get("label") if isinstance(m.get("preparation"), dict) else None)
    return str(v) if isinstance(v, (str, int, float)) and str(v) else None


def purpose_state(root) -> str:
    from v9.delta import research as R
    st_, m = _json_file(root, (R.ISOLATION_MARKER,))
    return "OK" if st_ == "OK" and isinstance(m, dict) else ("MALFORMED" if st_ == "OK" else st_)


def parsers_html(lang) -> str:
    """R03-48 wp: what reads untrusted files, and what this running server holds in memory about its last reader check and its outbound
    lock. Memory only: no probe, no lock, no program, no file read."""
    from v9.delta import isolation as ISO, netlock as NL
    e = K.esc; L = "fr" if lang == "fr" else "en"; cap = ISO.last_status(); lk = NL.state()
    mac = ISO.backend() == "macos-seatbelt"                                           # R03-49 wm: the macOS backend's own texts
    if cap is None:
        chk, st = w("iso_none", lang), "NOT_CHECKED"
    elif cap.get("available") and mac:
        chk, st = w("iso_ok_mac", lang).format(t=cap.get("checked_at") or "—", p=cap.get("platform") or "—", h=(cap.get("policy_identity") or "—")[:16], v=cap.get("build") or "—"), "AVAILABLE"
    elif cap.get("available"):
        chk, st = w("iso_ok", lang).format(t=cap.get("checked_at") or "—", p=cap.get("platform") or "—", a=cap.get("landlock_abi"), h=(cap.get("policy_identity") or "—")[:16], v=cap.get("build") or "—"), "AVAILABLE"
    else:
        chk, st = w("iso_bad", lang).format(t=cap.get("checked_at") or "—", p=cap.get("platform") or "—"), "UNAVAILABLE"
    on = bool(lk.get("applied") and lk.get("self_check_passed"))
    mac_lock = on and lk.get("mechanism") == NL.MAC_MECHANISM                       # R03-50 wa: the macOS server sandbox (UNVERIFIED ON MAC), named as such
    lock = w("lock_on_mac" if mac_lock else "lock_on", lang).format(t=lk.get("applied_at") or "—") if on else w("lock_off", lang)
    return (f'<div id="protection-parsers"></div><section data-protection="parsers" data-parser-isolation="CONFINED_WORKER" data-reader-check="{st}" data-egress-lock="{"ON" if on else "OFF"}"'
            f' data-reader-backend="{e(ISO.backend())}">'
            f'<h2>{e(w("parsers", lang))}</h2><p>{e(w("parsers_v_mac" if mac else "parsers_v", lang))}</p><ul class=c>' + "".join(f"<li>{e(p)}</li>" for p in PARSERS[L]) + "</ul>"
            f'<p>{e(w("parsers_in", lang))}</p><ul class=c>' + "".join(f"<li>{e(p)}</li>" for p in PARSERS_IN[L]) + "</ul>"
            f'<p data-observed="memory">{e(chk)}</p><p data-observed="memory">{e(lock)}</p><p class="mut">{e(w("parsers_note_mac" if mac else "parsers_note", lang))}</p></section>')


def runtime_html(lang) -> str:
    """R03-49 wp: where processing happens, what it can reach, the outbound behaviour of the default and locked profiles and of THIS server
    (from memory: netlock.state()), the platform (a kernel query; no program is started), the limits and the recovery steps."""
    import platform as _pf
    import sys as _sys
    from v9.delta import isolation as ISO, netlock as NL
    e = K.esc; lk = NL.state(); on = bool(lk.get("applied") and lk.get("self_check_passed"))
    prof = (lk.get("profile") or "default") if on else "default"    # a private profile is only ever served locked (serve() refuses otherwise)
    mac = on and lk.get("mechanism") == NL.MAC_MECHANISM or _sys.platform == "darwin"     # R03-50 wa: macOS wording (Linux text unchanged)
    sfx = "_mac" if mac else ""
    cur = (w("run_private" + sfx, lang) if prof == "private" else w("run_locked" + sfx, lang)).format(t=lk.get("applied_at") or "—") if on else w("run_default" + sfx, lang)
    plat = f"{_pf.system()} {_pf.release()} {_pf.machine()}"
    nst, nline, rlv, rline = observed_limits(lang, on)
    if _sys.platform == "linux":
        abi = ISO.landlock_abi(); ptxt = w("run_platform" if abi >= 4 else "run_platform_low", lang).format(p=plat, a=abi)
    else:
        abi = 0; ptxt = w("run_platform_other", lang).format(p=plat)
    return (f'<div id="protection-runtime"></div><section data-protection="runtime" data-profile="{e(prof)}" data-egress-lock="{"ON" if on else "OFF"}" '
            f'data-unix-sockets="{"REFUSED" if on else "ALLOWED"}" data-recalculation="{"NOT_STARTED_WHILE_LOCKED" if on else "NETWORK_DENIED_FILTER"}" data-landlock-abi="{abi}"'
            + (f' data-lock-mechanism="{e(lk.get("mechanism") or "NONE") if on else "NONE"}" data-server-profile-verified-on-mac="{"YES" if on and lk.get("verified_on_mac") is True else "NO"}"' if mac else "") + '>'
            f'<h2>{e(w("run_h", lang))}</h2><ul class=c><li>{e(w("run_where", lang))}</li><li>{e(w("run_access", lang))}</li>'
            f'<li>{e(w("run_out_default", lang))}</li><li>{e(w("run_out_locked" + sfx, lang))}</li><li data-observed="memory"><strong>{e(cur)}</strong></li>'
            f'<li data-observed="kernel">{e(ptxt)}</li></ul>'
            f'<h3>{e(w("run_limits_h", lang))}</h3><ul class=c>' + "".join(f"<li>{e(x)}</li>" for x in w("run_limits", lang))
            + f'<li data-observed="probe" data-namespaces="{e(nst)}" data-namespaces-used="NO">{e(nline)}</li><li data-recalc-confinement="{e(rlv)}">{e(rline)}</li></ul>'
            f'<h3>{e(w("run_rec_h", lang))}</h3><ol>' + "".join(f"<li>{e(x)}</li>" for x in w("run_rec", lang)) + "</ol>"
            f'<h3>{e(w("run_session_h", lang))}</h3><ul class=c data-contract="SESSION_SCOPE">' + "".join(f"<li>{e(x)}</li>" for x in w("run_session", lang)) + "</ul></section>")


# R03-52 xp (XP-NS-DETECT-01, XP-RECALC-CONFINED-01): two limits lines now come from this computer (observed / queried), not fixed text
W["en"].update({
    "ns_AVAILABLE": "Separate namespaces (observed {t}): this computer allows an unprivileged user namespace with its identity mapping, but they are not used by this version; the readers rely on Landlock and seccomp instead.",
    "ns_RESTRICTED": "Separate namespaces (observed {t}): a user namespace can be created on this computer, but its identity mapping is refused (a security policy of this computer), so no isolation can be built from it; not used — the readers rely on Landlock and seccomp instead.",
    "ns_UNAVAILABLE": "Separate namespaces (observed {t}): this computer refuses to create an unprivileged user namespace; not used — the readers rely on Landlock and seccomp instead.",
    "ns_NOT_CHECKED": "Separate namespaces: not checked by this server; not used by this version — the readers rely on Landlock and seccomp instead.",
    "ns_NOT_APPLICABLE": "Separate namespaces: not applicable on this system; the readers rely on the system sandbox instead.",
    "rc_CONFINED": "Workbook recalculation with LibreOffice (default profile) on this computer: confined — it can read only its own runtime files and write only its own temporary folder (removed afterwards), with no network, no local connection and no new program; a check under the same rules runs before each recalculation, and if it fails the totals are marked not recalculated.",
    "rc_NETWORK_DENIED_ONLY": "Workbook recalculation with LibreOffice (default profile) on this computer: internet sockets are refused, but it is not confined to its own files and local (unix) connections stay possible ({why}).",
    "rc_NOT_STARTED_WHILE_LOCKED": "Workbook recalculation: LibreOffice is not started while the outbound lock is on; written copies say their totals are not recalculated.",
    "rc_NOT_INSTALLED": "Workbook recalculation: LibreOffice is not installed on this computer; written copies say their totals are not recalculated.",
})
W["fr"].update({
    "ns_AVAILABLE": "Espaces de noms séparés (observé {t}) : cet ordinateur permet un espace de noms utilisateur non privilégié avec sa correspondance d’identité, mais cette version ne les utilise pas ; les lecteurs reposent plutôt sur Landlock et seccomp.",
    "ns_RESTRICTED": "Espaces de noms séparés (observé {t}) : un espace de noms utilisateur peut être créé sur cet ordinateur, mais sa correspondance d’identité est refusée (une politique de sécurité de cet ordinateur), donc aucune isolation ne peut en être tirée ; non utilisés — les lecteurs reposent plutôt sur Landlock et seccomp.",
    "ns_UNAVAILABLE": "Espaces de noms séparés (observé {t}) : cet ordinateur refuse de créer un espace de noms utilisateur non privilégié ; non utilisés — les lecteurs reposent plutôt sur Landlock et seccomp.",
    "ns_NOT_CHECKED": "Espaces de noms séparés : non vérifiés par ce serveur ; non utilisés par cette version — les lecteurs reposent plutôt sur Landlock et seccomp.",
    "ns_NOT_APPLICABLE": "Espaces de noms séparés : sans objet sur ce système ; les lecteurs reposent plutôt sur le bac à sable du système.",
    "rc_CONFINED": "Recalcul de classeurs avec LibreOffice (profil par défaut) sur cet ordinateur : confiné — il ne peut lire que ses propres fichiers d’exécution et n’écrire que dans son propre dossier temporaire (effacé ensuite), sans réseau, sans connexion locale et sans nouveau programme ; une vérification selon les mêmes règles précède chaque recalcul et, si elle échoue, les totaux sont indiqués comme non recalculés.",
    "rc_NETWORK_DENIED_ONLY": "Recalcul de classeurs avec LibreOffice (profil par défaut) sur cet ordinateur : les sockets Internet sont refusés, mais il n’est pas confiné à ses propres fichiers et les connexions locales (unix) restent possibles ({why}).",
    "rc_NOT_STARTED_WHILE_LOCKED": "Recalcul de classeurs : LibreOffice n’est pas lancé tant que le verrou de sortie est activé ; les copies écrites indiquent que leurs totaux ne sont pas recalculés.",
    "rc_NOT_INSTALLED": "Recalcul de classeurs : LibreOffice n’est pas installé sur cet ordinateur ; les copies écrites indiquent que leurs totaux ne sont pas recalculés.",
})


def observed_limits(lang, locked: bool) -> tuple:
    """(namespace state, its line, recalculation level, its line): from this server's memory (namespaces) and a kernel query (Landlock
    ABI, LibreOffice's program file); no program is started here."""
    import shutil as _sh
    import sys as _sys
    from v9.delta import isolation as ISO, recalc_isolation as RI
    ns = ISO.namespaces_last()
    if ns is None and _sys.platform != "linux":
        ns = {"state": "NOT_APPLICABLE"}
    nst = (ns or {}).get("state") or "NOT_CHECKED"
    if nst not in ("AVAILABLE", "RESTRICTED", "UNAVAILABLE", "NOT_APPLICABLE"):
        nst = "NOT_CHECKED"
    nline = w("ns_" + nst, lang).format(t=(ns or {}).get("observed_at") or "—")
    if locked:
        lvl, why = "NOT_STARTED_WHILE_LOCKED", ""
    elif not _sh.which("soffice"):
        lvl, why = "NOT_INSTALLED", ""
    else:
        ok, why = RI.confined_supported()
        lvl = "CONFINED" if ok else "NETWORK_DENIED_ONLY"
    return nst, nline, lvl, w("rc_" + lvl, lang).format(why=no_paths(why, lang) if why else "—")


# R03-52 xp (XP-START-KIND-01, FN-01; XP-PRIVATE-DEFAULT-01, G3): "This start" — requested vs in effect vs an earlier refused start vs
# the workspace's start setting; reader, provider, last observed check, what is not verified, how to leave or retry.
W["en"].update({
    "st_h": "This start",
    "st_req_NONE": "Requested: an ordinary start (default profile); no private start was asked for.",
    "st_req_default": "Requested: an ordinary start (default profile), chosen explicitly ({by}).",
    "st_req_private": "Requested: a private start ({by}).",
    "st_req_lock": "Requested: the outbound lock with the default profile ({by}).",
    "by_COMMAND_LINE": "on the command line", "by_ENVIRONMENT": "in the environment (YUCLAW_PROFILE or YUCLAW_EGRESS_LOCK)", "by_WORKSPACE_SETTING": "this workspace’s start setting",
    "by_LAUNCHER": "by the private launcher", "by_UNKNOWN": "not recorded", "by_NONE": "nothing asked",
    "st_eff_PRIVATE_EFFECTIVE": "In effect: Private start requested and in effect since {t} — outbound lock applied and checked by its live self-check, offline setting on, page on this computer only.",
    "st_eff_LOCKED_EFFECTIVE": "In effect: the outbound lock, applied and checked by its live self-check since {t} (default profile).",
    "st_eff_ORDINARY": "In effect: Ordinary start — this server’s outbound connections are not blocked by the operating system; this session is not private.",
    "st_eff_NOT_RECORDED": "In effect: not recorded by this server (it was not started by this version’s start command); see the profile line below.",
    "st_reader_AVAILABLE": "Protected reader: available (last checked {t}); imported files are read only inside it.",
    "st_reader_UNAVAILABLE": "Protected reader: unavailable (last checked {t}); every import is refused.",
    "st_reader_NOT_CHECKED": "Protected reader: not checked yet in this session; it is checked before the first import, and an import is refused if the check fails.",
    "st_prov_NONE_RECORDED": "Model provider: none recorded for this workspace; no page of this product calls a model provider.",
    "st_prov_TASKS_WITHOUT_PROVIDER": "Model provider: none named in this workspace’s task setups; no page of this product calls a model provider.",
    "st_prov_RECORDED": "Model provider: this workspace’s ledger names {p}; a recorded permission is not use — no page of this product calls a provider. A hosted provider is outside this computer and is never shown as local.",
    "st_prov_UNAVAILABLE": "Model provider: unknown — this workspace’s ledger could not be read.",
    "st_prov_NO_LEDGER": "Model provider: no workspace ledger for this server, so none can be configured.",
    "st_last": "Last observed check: {t} ({what}).", "st_last_none": "Last observed check: none yet in this session.",
    "what_lock": "outbound-lock self-check", "what_reader": "protected-reader check",
    "st_ws_private": "This workspace starts private by default (setting written {t}); an ordinary start needs an explicit --profile default.",
    "st_ws_default": "This workspace’s start setting is the ordinary default (written {t}).",
    "st_ws_NONE": "This workspace has no start setting: it starts with the ordinary default unless a private start is asked for.",
    "st_ws_explicit": "This start was ordinary by your explicit choice, although this workspace starts private by default.",
    "st_refused": "An earlier start ({t}) asked for {what} and was refused: {why}. A refused start never falls back by itself; this session is the one described above.",
    "st_refused_ord": "This session is not private.",
    "ref_EGRESS_LOCK_UNAVAILABLE": "the outbound lock could not be applied, so nothing was started",
    "ref_WRITE_LIMIT_UNAVAILABLE": "the file-write limit could not be applied or verified, so nothing was started",
    "ref_START_DEFAULTS_UNREADABLE": "this workspace’s start setting could not be read, so nothing was started",
    "ref_PROFILE_UNKNOWN": "the requested profile is not known", "ref_LOOPBACK_ONLY": "the page can only be served on this computer (loopback)",
    "ref_PORT_IN_USE": "the port was already in use by another program", "ref_OTHER": "the start could not be completed",
    "what_private": "a private start", "what_default": "an ordinary start", "what_lock_req": "the outbound lock",
    "st_unverified": "Not verified by this page: macOS behaviour, Excel, an independent review of this build; flaws in the operating system itself are outside this protection.",
    "st_exit": "To leave or retry: stop this server (Ctrl+C in its window) and start it again with the options you want (see “This session, later starts, and how to leave” below).",
})
W["fr"].update({
    "st_h": "Ce démarrage",
    "st_req_NONE": "Demandé : un démarrage ordinaire (profil par défaut) ; aucun démarrage privé n’a été demandé.",
    "st_req_default": "Demandé : un démarrage ordinaire (profil par défaut), choisi explicitement ({by}).",
    "st_req_private": "Demandé : un démarrage privé ({by}).",
    "st_req_lock": "Demandé : le verrou de sortie avec le profil par défaut ({by}).",
    "by_COMMAND_LINE": "en ligne de commande", "by_ENVIRONMENT": "dans l’environnement (YUCLAW_PROFILE ou YUCLAW_EGRESS_LOCK)", "by_WORKSPACE_SETTING": "réglage de démarrage de cet espace",
    "by_LAUNCHER": "par le lanceur privé", "by_UNKNOWN": "non enregistré", "by_NONE": "rien de demandé",
    "st_eff_PRIVATE_EFFECTIVE": "En vigueur : Démarrage privé demandé et en vigueur depuis {t} — verrou de sortie appliqué et vérifié par son autocontrôle en direct, réglage hors ligne activé, page sur cet ordinateur seulement.",
    "st_eff_LOCKED_EFFECTIVE": "En vigueur : le verrou de sortie, appliqué et vérifié par son autocontrôle en direct depuis {t} (profil par défaut).",
    "st_eff_ORDINARY": "En vigueur : Démarrage ordinaire — les connexions sortantes de ce serveur ne sont pas bloquées par le système d’exploitation ; cette session n’est pas privée.",
    "st_eff_NOT_RECORDED": "En vigueur : non enregistré par ce serveur (il n’a pas été lancé par la commande de démarrage de cette version) ; voir la ligne du profil ci-dessous.",
    "st_reader_AVAILABLE": "Lecteur protégé : disponible (dernière vérification {t}) ; les fichiers importés ne sont lus qu’à l’intérieur.",
    "st_reader_UNAVAILABLE": "Lecteur protégé : indisponible (dernière vérification {t}) ; toute importation est refusée.",
    "st_reader_NOT_CHECKED": "Lecteur protégé : pas encore vérifié dans cette session ; il est vérifié avant la première importation, et une importation est refusée si la vérification échoue.",
    "st_prov_NONE_RECORDED": "Fournisseur de modèles : aucun enregistré pour cet espace ; aucune page de ce produit n’appelle un fournisseur de modèles.",
    "st_prov_TASKS_WITHOUT_PROVIDER": "Fournisseur de modèles : aucun nommé dans les configurations de tâches de cet espace ; aucune page de ce produit n’appelle un fournisseur de modèles.",
    "st_prov_RECORDED": "Fournisseur de modèles : le registre de cet espace nomme {p} ; une permission enregistrée n’est pas une utilisation — aucune page de ce produit n’appelle un fournisseur. Un fournisseur hébergé est hors de cet ordinateur et n’est jamais présenté comme local.",
    "st_prov_UNAVAILABLE": "Fournisseur de modèles : inconnu — le registre de cet espace n’a pas pu être lu.",
    "st_prov_NO_LEDGER": "Fournisseur de modèles : aucun registre d’espace pour ce serveur, donc aucun ne peut être configuré.",
    "st_last": "Dernière vérification observée : {t} ({what}).", "st_last_none": "Dernière vérification observée : aucune pour l’instant dans cette session.",
    "what_lock": "autocontrôle du verrou de sortie", "what_reader": "vérification du lecteur protégé",
    "st_ws_private": "Cet espace démarre en mode privé par défaut (réglage écrit le {t}) ; un démarrage ordinaire exige un --profile default explicite.",
    "st_ws_default": "Le réglage de démarrage de cet espace est le défaut ordinaire (écrit le {t}).",
    "st_ws_NONE": "Cet espace n’a pas de réglage de démarrage : il démarre avec le défaut ordinaire, sauf si un démarrage privé est demandé.",
    "st_ws_explicit": "Ce démarrage est ordinaire par votre choix explicite, bien que cet espace démarre en mode privé par défaut.",
    "st_refused": "Un démarrage précédent ({t}) demandait {what} et a été refusé : {why}. Un démarrage refusé ne se replie jamais de lui-même ; cette session est celle décrite ci-dessus.",
    "st_refused_ord": "Cette session n’est pas privée.",
    "ref_EGRESS_LOCK_UNAVAILABLE": "le verrou de sortie n’a pas pu être appliqué, donc rien n’a été lancé",
    "ref_WRITE_LIMIT_UNAVAILABLE": "la limite d’écriture des fichiers n’a pas pu être appliquée ou vérifiée, donc rien n’a été lancé",
    "ref_START_DEFAULTS_UNREADABLE": "le réglage de démarrage de cet espace n’a pas pu être lu, donc rien n’a été lancé",
    "ref_PROFILE_UNKNOWN": "le profil demandé n’est pas connu", "ref_LOOPBACK_ONLY": "la page ne peut être servie que sur cet ordinateur (boucle locale)",
    "ref_PORT_IN_USE": "le port était déjà utilisé par un autre programme", "ref_OTHER": "le démarrage n’a pas pu être mené à bien",
    "what_private": "un démarrage privé", "what_default": "un démarrage ordinaire", "what_lock_req": "le verrou de sortie",
    "st_unverified": "Non vérifié par cette page : le comportement sous macOS, Excel, un examen indépendant de cette version ; les failles du système d’exploitation lui-même sont hors de cette protection.",
    "st_exit": "Pour en sortir ou réessayer : arrêtez ce serveur (Ctrl+C dans sa fenêtre) et relancez-le avec les options voulues (voir « Cette session, les prochains démarrages, et comment en sortir » ci-dessous).",
})


def start_html(desk, lang, store=None) -> str:
    """This start, from this server's memory (startrec.current, netlock.state, isolation.last_status), the workspace's start record and
    start setting (bounded reads, no write) and the ledger's provider state (read only). Starts no program, probes nothing."""
    from v9.delta import isolation as ISO, netlock as NL, protection_answers as PA, startrec as SR
    e = K.esc; cur = SR.current(); lk = NL.state(); cap = ISO.last_status()
    locked = bool(lk.get("applied") and lk.get("self_check_passed"))
    outcome = cur.get("outcome") if cur.get("outcome") in ("PRIVATE_EFFECTIVE", "LOCKED_EFFECTIVE", "ORDINARY") else "NOT_RECORDED"
    if outcome in ("PRIVATE_EFFECTIVE", "LOCKED_EFFECTIVE") and not locked:
        outcome = "NOT_RECORDED"                                                    # never show protection that this process does not hold
    reqp = cur.get("requested_profile") or "default"; by = cur.get("requested_by") or "UNKNOWN"
    lines = []
    if reqp == "private":
        lines.append(w("st_req_private", lang).format(by=w("by_" + by, lang) if "by_" + by in W["en"] else by))
    elif cur.get("egress_lock_requested_by"):
        lines.append(w("st_req_lock", lang).format(by=w("by_" + cur["egress_lock_requested_by"], lang) if "by_" + cur["egress_lock_requested_by"] in W["en"] else "—"))
    elif by == "NONE" or not cur:
        lines.append(w("st_req_NONE", lang))
    else:
        lines.append(w("st_req_default", lang).format(by=w("by_" + by, lang) if "by_" + by in W["en"] else by))
    eff = w("st_eff_" + outcome, lang).format(t=lk.get("applied_at") or "—")
    rst = "NOT_CHECKED" if not cap else ("AVAILABLE" if cap.get("available") else "UNAVAILABLE")
    reader = w("st_reader_" + rst, lang).format(t=(cap or {}).get("checked_at") or "—")
    try:
        ps = PA.provider_state(store)
    except Exception:                                                                # noqa: BLE001
        ps = {"state": "UNAVAILABLE"}
    pk = ps.get("state") if ps.get("state") in ("NONE_RECORDED", "TASKS_WITHOUT_PROVIDER", "RECORDED", "UNAVAILABLE", "NO_LEDGER") else "UNAVAILABLE"
    prov = w("st_prov_" + pk, lang).format(p=safe_text(", ".join(f"{a} {b}" for a, b, *_ in ps.get("providers") or []) or "—", lang, 200))
    checks = [(t_, what) for t_, what in (((lk.get("applied_at") if locked else None), "what_lock"), ((cap or {}).get("checked_at"), "what_reader")) if t_]
    last_t, last_w = max(checks) if checks else (None, None)
    last = w("st_last", lang).format(t=last_t, what=w(last_w, lang)) if last_t else w("st_last_none", lang)
    try:
        wsd = SR.workspace_default(desk.root) if desk is not None else None; wst = (wsd or {}).get("profile") or "NONE"
    except Exception:                                                                # noqa: BLE001 -- an unreadable setting refuses the start; here it is only described
        wsd, wst = None, "UNREADABLE"
    ws_line = (w("st_ws_" + wst, lang).format(t=(wsd or {}).get("set_at") or "—") if wst in ("private", "default", "NONE") else w("ref_START_DEFAULTS_UNREADABLE", lang))
    if wst == "private" and outcome == "ORDINARY" and by == "COMMAND_LINE":
        ws_line += " " + w("st_ws_explicit", lang)
    ref = SR.last_refused(desk.root) if desk is not None else None
    ref_line = ""
    if ref:
        code = str(ref.get("code") or ""); why = w("ref_" + code, lang) if "ref_" + code in W["en"] else w("ref_OTHER", lang)
        rp = ref.get("requested_profile"); what = w("what_private", lang) if rp == "private" else (w("what_lock_req", lang) if ref.get("egress_lock_requested_by") else w("what_default", lang))
        ref_line = w("st_refused", lang).format(t=safe_text(ref.get("at") or "—", lang, 40), what=what, why=why) + (" " + w("st_refused_ord", lang) if outcome != "PRIVATE_EFFECTIVE" else "")
    attrs = (f'data-start-outcome="{e(outcome)}" data-start-requested="{e(reqp)}" data-start-requested-by="{e(by if cur else "NONE")}" data-workspace-default="{e(wst)}" '
             f'data-reader="{e(rst)}" data-provider="{e(pk)}" data-last-check-at="{e(last_t or "")}" data-last-refused-at="{e((ref or {}).get("at") or "")}" '
             f'data-last-refused-requested="{e((ref or {}).get("requested_profile") or "") if ref else ""}"')
    items = lines + [f"<strong>{e(eff)}</strong>", reader, prov, last, ws_line] + ([ref_line] if ref_line else []) + [w("st_unverified", lang), w("st_exit", lang)]
    return (f'<div id="protection-start"></div><section data-protection="start" {attrs}><h2>{e(w("st_h", lang))}</h2><ul class=c>'
            + "".join(f"<li>{x if x.startswith('<strong>') else e(x)}</li>" for x in items) + "</ul></section>")


def status(desk) -> dict:
    """Observed now (bounded reads at the time shown) is kept apart from design statements of this code (constants; not verified by
    opening this page)."""
    root = desk.root; b = installed(); now = _now(); n_in, in_state = received_count(root)
    return {"schema": SCHEMA, "observed_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "installed": b, "workspace": root.name, "purpose": purpose(root), "purpose_state": purpose_state(root),
            "observed": {"offline_setting": os.environ.get("YUCLAW_OFFLINE", "") == "1"},
            "design": {"optional_model": "OFF_BY_DEFAULT (code default)", "hosted_inference": "NOT_CONFIGURED (code)", "server": "LOOPBACK_NO_OUTBOUND (design)", "parser_isolation": "CONFINED_WORKER (Linux: Landlock + seccomp; macOS: system sandbox after its live check; refused elsewhere)"},
            "rehearsal": rehearsal(root, b, now), "records": records(root, now), "received_packages": n_in, "received_state": in_state}


AREAS = (("/project", "Projects", "Projets"), ("/projects", "Projects", "Projets"), ("/thesis", "Questions", "Questions"), ("/question", "Questions", "Questions"), ("/workbook", "Workbooks", "Classeurs"), ("/workspace", "Scenarios", "Scénarios"), ("/scenario", "Scenarios", "Scénarios"),
         ("/review", "Review", "Revue"), ("/owner", "Review", "Revue"), ("/canada", "Canada", "Canada"), ("/source", "Sources", "Sources"), ("/inbox", "Inbox", "Boîte de réception"), ("/notebook", "Notebook", "Carnet"), ("/export", "Exports", "Exports"), ("/files", "Exports", "Exports"), ("/packet", "Exports", "Exports"), ("/print", "Exports", "Exports"))


def operations_html(lang) -> str:
    """What the product's own routes can do, read from its source code (opmap). Not an observation and not a boundary."""
    from v9.delta import opmap as OM
    e = K.esc; d = OM.stored(); i = 2 if lang == "fr" else 1
    if d is None:
        return f'<div id="protection-operations"></div><section data-protection="operations" data-map="MISSING"><h2>{e(w("op_h", lang))}</h2><p class="flash">{e(w("op_missing", lang))}</p></section>'
    same = OM.source_digest(OM.sources()) == d["source_digest"]; by = {}
    for r_ in d["routes"]:
        area = next((a for a in sorted(AREAS, key=lambda a: -len(a[0])) if r_["route"] == a[0] or r_["route"].startswith(a[0] + "/")), None); by.setdefault(area[i] if area else w("op_other", lang), []).append(r_)
    cnt = lambda rs, k, m: sum(1 for x in rs if k in x["effects"] and x["method"] == m)                # noqa: E731
    rows = [[e(a), str(sum(1 for x in rs if x["method"] == "GET")), str(cnt(rs, "WRITES_LOCAL", "GET")), str(cnt(rs, "WRITES_LOCAL", "POST")), str(sum(1 for x in rs if "DOWNLOAD" in x["effects"])), str(sum(1 for x in rs if "SUBPROCESS" in x["effects"]))]
            for a, rs in sorted(by.items())]
    prog = sorted({x["effects"]["SUBPROCESS"] for x in d["routes"] if "SUBPROCESS" in x["effects"]}); net = [x for x in d["routes"] if "NETWORK_CODE" in x["effects"]]
    det = "".join(f'<li><code>{e(x["method"])} {e(x["route"])}</code> {e(", ".join(w(k, lang) for k in x["effects"]) or w("op_read", lang))}</li>' for x in d["routes"])
    return (f'<div id="protection-operations"></div><section data-protection="operations" data-map="{"CURRENT" if same else "DIFFERENT_SOURCE"}" data-network-routes="{len(net)}"><h2>{e(w("op_h", lang))}</h2><p class="mut">{e(w("op_lead", lang))}</p>'
            + ("" if same else f'<p class="flash" role="alert">{e(w("op_diff", lang))}</p>')
            + K.table(w("op_h", lang), [w("op_area", lang), w("op_pages", lang), w("op_gw", lang), w("op_pw", lang), w("DOWNLOAD", lang), w("SUBPROCESS", lang)], rows)
            + f'<p>{e(w("op_net0" if not net else "op_net", lang).format(r=", ".join(x["route"] for x in net)))}</p><p>{e(w("op_sub", lang))} {e(", ".join(w("sub_" + p_, lang) if "sub_" + p_ in W["en"] else p_ for p_ in prog))}</p>'
            + f'<details><summary>{e(w("op_all", lang).format(n=len(d["routes"])))}</summary><ul class=c>{det}</ul></details></section>')


MAX_SOURCE_LINKS = 12


def _project_sources_html(desk, lang) -> str:
    """R03-44 lead (journey H, yi R0344-YI-H01): each project's Sources page (archived documents and their state), at most MAX_SOURCE_LINKS,
    read only; nothing is opened beyond the project list. A failure to list shows nothing rather than failing the page.
    R03-44 yz (IR44-S2-11): the list is read through this page's own boundary (_store -> local_file: no symbolic or hard link, inside the
    workspace, at most MAX_STORE_BYTES), never through ResearchStore; a journal the page does not read lists no project."""
    try:
        from v9.delta import rproject as RP
        jst, allr = _store(desk.root)
        if jst == "MISSING":
            allr = []
        elif jst != "OK":
            return (f'<li data-project-list="{K.esc(jst)}">' + K.esc("Sources des projets\u00a0: la liste des projets n’est pas affichée, car cette page ne lit pas le journal de recherche (voir les enregistrements ci-dessus)."
                                                                if lang == "fr" else "Project sources: the project list is not shown, because this page does not read the research journal (see the records above).") + "</li>")
        recs = sorted((r for r in _current(allr, "PROJECT") if isinstance(r.get("body"), dict) and isinstance(r.get("id"), str) and not RP.is_later(r)),
                      key=lambda r: (str(r.get("name") or ""), str(r.get("id"))))
    except Exception:                                                            # noqa: BLE001 -- Protection must open even if the project store does not
        return ""
    if not recs:
        return "<li>" + K.esc("Sources des projets\u00a0: aucun projet enregistré." if lang == "fr" else "Project sources: no saved project.") + "</li>"
    more = len(recs) - MAX_SOURCE_LINKS
    return ("<li>" + K.esc("Sources des projets (documents archivés et leur état)\u00a0:" if lang == "fr" else "Project sources (archived documents and their state):") + " "
            + ", ".join(f'<a href="{K.esc(K.href("/project/sources", lang, {"pid": r["id"]}))}">{K.esc(safe_text(r.get("name") or r["id"], lang, 80))}</a>' for r in recs[:MAX_SOURCE_LINKS])
            + (K.esc(f" (+{more} autres sur la page Projets)" if lang == "fr" else f" (+{more} more on the Projects page)") if more > 0 else "") + "</li>")


def v_protection(desk, lang, q, store=None) -> bytes:
    from v9.delta import web as WEB, protection_answers as PA                   # R03-44 ya: plain answers + labelled register; `store` = the workspace ledger (read only)
    e = K.esc; s = status(desk); fr = lang == "fr"; L = "fr" if fr else "en"; st_ = lambda k: f'<b data-state="{e(k)}">{e(w(k, lang))}</b>'
    sx = lambda v, n=MAX_DISPLAY: e(safe_text(v, lang, n))                       # R03-32 W02: every record-derived text goes through the one display policy
    o = [f'<p class="banner">{e(w("lead", lang))}</p>', start_html(desk, lang, store), PA.answers_html(s, lang, store), PA.register_html(lang)]     # R03-52 xp: this start first
    ins = s["installed"]
    o.append(f'<section data-protection="observed"><h2>{e(w("observed_h", lang))}</h2><ul class=c>'
             f'<li>{e(w("installed", lang))}{_frtypo.colon(lang)} <span data-installed-version="{e(ins.get("version") or "")}">yuclaw {e(ins.get("version") or "—")}</span> · RECORD <code data-installed-record="{e(ins.get("record_sha256") or "")}">{e((ins.get("record_sha256") or "—")[:16])}</code> · wheel <code data-installed-wheel="{e(ins.get("wheel_sha256") or "")}" data-installed-content="{e(ins.get("content_sha256") or "")}">{e((ins.get("wheel_sha256") or "—")[:16])}</code> · <span data-build-match="{e(ins.get("match") or "")}">{e(w("BM_" + (ins.get("match") or "NOT_INSTALLED_PACKAGE"), lang))}</span></li>'
             f'<li>{e(w("workspace", lang))}{_frtypo.colon(lang)} <code>{sx(s["workspace"], 80)}</code> · {e(w("purpose", lang))}{_frtypo.colon(lang)} <span data-purpose-state="{e(s["purpose_state"])}">{sx(s["purpose"]) if s["purpose"] else e(w("nopurpose", lang) if s["purpose_state"] == "MISSING" else w("purpose_unavail", lang))}</span></li>'
             f'<li>{e(w("offline", lang))}{_frtypo.colon(lang)} <span data-offline-setting="{1 if s["observed"]["offline_setting"] else 0}">{e(w("offline_on" if s["observed"]["offline_setting"] else "offline_off", lang))}</span></li>'
             f'<li>{e(w("observed_at", lang))}{_frtypo.colon(lang)} <time data-observed-at="{e(s["observed_at"])}">{e(s["observed_at"])}</time></li></ul></section>')
    o.append(f'<div id="protection-design"></div><section data-protection="design"><h2>{e(w("design_h", lang))}</h2><p class="mut">{e(w("design_lead", lang))}</p><dl>'
             f'<dt>{e(w("model", lang))}</dt><dd data-design-model="OFF_BY_DEFAULT">{e(w("model_v", lang))}</dd>'
             f'<dt>{e(w("server", lang))}</dt><dd data-design-server="LOOPBACK">{e(w("server_v", lang))} <code>{e(WEB.CSP)}</code></dd>'
             f'<dt>{e(w("egress", lang))}</dt><dd>{e(w("egress_v", lang))}</dd></dl></section>')
    rc = s["records"]

    def rec_cell(k, what):
        x = rc.get(k) or {}
        if x.get("state") in ("UNAVAILABLE", "MALFORMED"):
            return st_(x["state"]), sx(x.get("reason") or "")
        if not x.get("count"):
            return st_("NONE_RECORDED"), e(w("none", lang))
        sts = ", ".join(f"{safe_text(a, lang, 60)}: {n}" for a, n in sorted((x.get("states") or {}).items()))
        txt = f'{x["count"]} {w(what, lang)} · {w("latest", lang)} {safe_text(x.get("latest") or "—", lang, 40)}' + (f' · {w("states", lang)} {sts}' if sts else "")
        if x.get("future_dated"):
            txt += f' · {x["future_dated"]} {w("future_rec", lang)}'
        return st_("RECORDED"), e(txt)
    imp_s, imp_d = rec_cell("imports", "imports_n"); src_s, src_d = rec_cell("sources", "records")
    ex_n = (rc.get("exports") or {}).get("count")
    imp_d += f'<br><small data-exports="{e(str(ex_n if ex_n is not None else ""))}">{e(w("exports_note", lang).format(n=ex_n if ex_n is not None else "—"))}</small>'
    rp, rps = s["received_packages"], s["received_state"]
    rows = [[e(w("import", lang)), imp_s, imp_d, f'<a href="{e(K.href("/projects", lang, {}))}">{e("Projets" if fr else "Projects")}</a>'],
            [e(w("replay", lang)), st_("NOT_RECORDED"), e(w("replay_v", lang) + (f" ({rp} {w('files', lang)})" if rp is not None else f" ({w('inbox_unavail', lang)})")), f'<a href="{e(K.href("/projects", lang, {}))}">{e("Projets" if fr else "Projects")}</a>'],
            [e(w("source", lang)), src_s, src_d, f'<a href="{e(K.href("/projects", lang, {}))}">{e("Projets" if fr else "Projects")}</a>'],      # R03-42 wj (R0342-WJ-PROT-01)
            [e(w("reject", lang)), st_("NOT_RECORDED"), e(w("reject_v", lang)), "—"]]
    o.append(f'<section data-protection="decisions" data-inbox-state="{e(rps)}"><h2>{e(w("evidence", lang))}</h2><p class="mut">{e(w("counts_note", lang))}</p>' + K.table(w("evidence", lang), [w("kind", lang), w("state", lang), w("detail", lang), w("where", lang)], rows, numeric_from=9) + "</section>")
    rh = s["rehearsal"]; sec = [f'<div id="protection-recorded"></div><section data-protection="rehearsal" data-rehearsal-state="{e(rh["state"])}"><h2>{e(w("old", lang))}</h2><p>{e(w("rehearsal", lang))}{_frtypo.colon(lang)} {st_(rh["state"])}']
    if "checks" in rh:
        bind = {"SAME": "same_build", "OTHER": "other_build", "NONE": "no_build"}[rh["build_binding"]]
        sec.append((f' · <span data-also="{e(",".join(rh["also"]))}">{e(w("also", lang))}{_frtypo.colon(lang)} {e(", ".join(w(a_, lang) for a_ in rh["also"]))}</span>' if rh.get("also") else "")
                   + f' · {e(w("observed_at", lang))} {sx(rh.get("observed_at") or "—", 40)}' + (f' ({rh["age_days"]} {e(w("age", lang))})' if rh.get("age_days") is not None else "")
                   + f' · <span data-build-binding="{e(rh["build_binding"])}">{e(w(bind, lang))}</span>' + (f' · {sx(rh["candidate"], 80)}' if rh.get("candidate") else "") + "</p>")
        who = (f'<span data-checked-by="CLAIMED_INDEPENDENT_UNVERIFIED">{e(w("indep_claim", lang))} {sx(rh["checked_by"].split(":", 1)[1], 120)} ({e(w("indep_note", lang))})</span>' if rh["independent_claimed"]
               else f'<span data-checked-by="WORKER_ONLY">{e(w("worker", lang))}</span>')
        sec.append(f'<p>{e(w("checked_by", lang))}{_frtypo.colon(lang)} {who}</p><ul class=c>' + "".join(f'<li data-check-pass="{1 if c["pass"] else 0}" data-check-state="{e(c["state"])}">{sx(c["check"], 200)}{" — " + sx(c["route"], 80) if c["route"] else ""}: {e("PASS" if c["pass"] else "FAIL")}{" · " + e(w(c["state"], lang)) if c["state"] != "SUPPORTED" or not c["pass"] else ""}{" (" + sx(c["reuse"], 200) + ")" if c["reuse"] and c["state"] == "REUSED_JUSTIFIED" else ""}</li>' for c in rh["checks"]) + "</ul>"
                   + (f'<p class="mut">{e(w("more_checks", lang).format(n=rh["checks_total"] - len(rh["checks"])))}</p>' if rh["checks_total"] > len(rh["checks"]) else ""))
        if rh.get("scope"):
            sec.append(f'<p class="mut">{e(w("scope", lang))}{_frtypo.colon(lang)} {sx(rh["scope"])}</p>')
        if rh.get("history"):
            sec.append(f'<details data-receipt-history="{rh["history_total"]}"><summary>{e(w("hist", lang).format(n=rh["history_total"]))}</summary><ul class=c>' + "".join(f'<li>{sx(h["observed_at"] or "—", 40)} · {h["checks"]}</li>' for h in reversed(rh["history"])) + "</ul></details>")
        if rh.get("limits"):
            sec.append(f'<p class="mut">{"; ".join(sx(x, 200) for x in rh["limits"])}</p>')
        if rh.get("evidence") or rh.get("environment"):
            sec.append(f'<p class="mut">{sx(rh.get("evidence") or "")} · {sx(rh.get("environment") or "", 200)}</p>')
    else:
        sec.append((f' — {sx(rh["reason"], 200)}' if rh.get("reason") else "") + "</p>")
    o.append("".join(sec) + "</section>")
    o.append(operations_html(lang))
    o.append(parsers_html(lang))
    o.append(runtime_html(lang))                                                     # R03-49 wp
    o.append(f'<section data-protection="limits"><h2>{e(w("limits", lang))}</h2><ul class=c>' + "".join(f"<li>{e(x)}</li>" for x in w("L", lang)) + "</ul></section>")
    src = ((("/inbox", "Documents reçus et état de leur importation (rien n’est importé en ouvrant la page)"), ("/controls", "Contrôles de recherche et ce qu’ils couvrent"))
           if lang == "fr" else (("/inbox", "Received documents and their import state (opening the page imports nothing)"), ("/controls", "Research controls and what they cover")))
    o.append(f'<div id="protection-source-status"></div><section data-protection="source-status"><h2>{e("État des sources" if lang == "fr" else "Source status")}</h2><ul class=c>'      # R03-44 lead (journey H, yi): Protection -> source status + controls
             + "".join(f'<li><a href="{e(K.href(p_, lang, {}))}">{e(lbl)}</a></li>' for p_, lbl in src)
             + "<li>" + e("Changements de sources et révisions\u00a0: sur la page de chaque société (Changements)." if lang == "fr" else "Source changes and revisions: on each company’s page (Changes).") + "</li>"
             + _project_sources_html(desk, lang) + "</ul></section>")
    o.append(f'<section data-protection="actions"><h2>{e(w("actions", lang))}</h2><ul class=c>' + "".join(f'<li><a href="{e(K.href(p, lang, {}))}">{e(lbl)}</a></li>' for p, lbl in w("A", lang)) + "</ul></section>")
    return K.shell(lang, w("title", lang), "protection", "".join(o), {}, None)          # R03-44 ya: Protection is a section of the customer navigation

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(W)
PARSERS["fr"] = tuple(_frtypo.fr(x) for x in PARSERS["fr"]); PARSERS_IN["fr"] = tuple(_frtypo.fr(x) for x in PARSERS_IN["fr"])
