"""R03-37 W03: the pages of content_review. Reading, comparing and exporting decide nothing; a decision is previewed in full and written only by a
separate confirmation (owner_auth). No option is preselected. EN/FR, no script."""
from __future__ import annotations

import difflib
import json
import re

from v9.delta import content_review as CR, desk as K, owner_auth as OA, project_view as V, rproject as P
from v9.delta.contracts import DeltaRefusal

e = K.esc
ROUTES = ("/project/content", "/project/content.json")
T = {"en": {"h": "Content review", "lead": "Each text is reviewed on its own. Opening or exporting this page decides nothing.", "none": "No text is waiting for review in this project.", "item": "Text", "kind": "Kind", "state": "Review", "open": "Open", "back": "All texts", "packet": "Download the review packet (JSON)",
            "cur": "Text in use", "nocur": "No text is in use yet.", "prop": "Proposed text", "added": "Marked words are new.", "src": "Sources", "doc": "Document", "dated": "Dated", "avail": "Available from", "sup": "What it supports", "bytes": "Archived copy", "nosrc": "No source is attached. The text rests on the assumptions below.",
            "scope": "What this covers", "ass": "Assumptions", "unres": "Not resolved", "rec": "French version", "oth": "English version", "lang": "English and French compared", "hist": "Earlier decisions", "nohist": "No decision has been recorded.",
            "decide": "Your decision on this version", "note": "Note (required for a correction or a rejection)", "preview": "Show what will be recorded", "edit": "Edit the proposed text", "edit_note": "Saving creates a new draft version. It then needs its own review; earlier versions and decisions are kept.", "save": "Save as a new draft version",
            "conf_h": "Record exactly this decision?", "conf_b": "Record this decision", "cancel": "Go back without recording", "conf_n": "Nothing has been recorded yet. This page is valid for 5 minutes.", "done": "Recorded.", "again": "This decision was already recorded; nothing was added.",
            "who": "Recorded as", "id": "identity not checked: this program has no sign-in", "fict": "fictional practice workspace", "v": "version",
            "ACCEPT": "Accept this text", "REQUEST_CORRECTION": "Ask for a correction", "REJECT": "Reject it", "LEAVE_UNRESOLVED": "Leave it unresolved", "PENDING": "Waiting for review", "NEEDS_REVIEW": "Needs a new review",
            "s_ACCEPT": "Accepted", "s_REQUEST_CORRECTION": "Correction requested", "s_REJECT": "Rejected", "s_LEAVE_UNRESOLVED": "Left unresolved", "DRAFT_CHANGED": "The text changed after the last decision.", "SOURCE_CHANGED": "A source used for the last decision can no longer be verified here.",
            "VERIFIED": "present, unchanged", "NOT_ARCHIVED": "no archived copy", "NO_DOCUMENT": "not in this workspace", "SOURCE_CHANGED_B": "changed", "SAME": "The same numbers and dates appear in both versions. A person still has to read the meaning.", "CHECK": "Numbers and dates match. The number of negative sentences differs: check that no “not” was lost.",
            "DIFFERENT": "The two versions do not state the same numbers or dates. Correct the draft before accepting it.", "only_en": "only in English", "only_fr": "only in French",
            "BRIEF": "Brief", "CARD": "Card", "CORRECTION": "Correction", "PAGE_TEXT": "Page text", "EXPORT": "Exported sheet"},
     "fr": {"h": "Revue du contenu", "lead": "Chaque texte est examiné séparément. Ouvrir ou exporter cette page ne décide rien.", "none": "Aucun texte n’attend de revue dans ce projet.", "item": "Texte", "kind": "Type", "state": "Revue", "open": "Ouvrir", "back": "Tous les textes", "packet": "Télécharger le dossier de revue (JSON)",
            "cur": "Texte en usage", "nocur": "Aucun texte n’est encore en usage.", "prop": "Texte proposé", "added": "Les mots marqués sont nouveaux.", "src": "Sources", "doc": "Document", "dated": "Daté du", "avail": "Disponible depuis", "sup": "Ce qu’il appuie", "bytes": "Copie archivée", "nosrc": "Aucune source n’est jointe. Le texte repose sur les hypothèses ci-dessous.",
            "scope": "Ce que cela couvre", "ass": "Hypothèses", "unres": "Non résolu", "rec": "Version française", "oth": "Version anglaise", "lang": "Comparaison de l’anglais et du français", "hist": "Décisions antérieures", "nohist": "Aucune décision n’a été enregistrée.",
            "decide": "Votre décision sur cette version", "note": "Note (obligatoire pour une correction ou un rejet)", "preview": "Voir ce qui sera enregistré", "edit": "Modifier le texte proposé", "edit_note": "L’enregistrement crée une nouvelle version du brouillon. Elle devra être examinée à son tour ; les versions et décisions antérieures sont conservées.", "save": "Enregistrer une nouvelle version",
            "conf_h": "Enregistrer exactement cette décision ?", "conf_b": "Enregistrer cette décision", "cancel": "Revenir sans enregistrer", "conf_n": "Rien n’est encore enregistré. Cette page est valable 5 minutes.", "done": "Enregistré.", "again": "Cette décision était déjà enregistrée ; rien n’a été ajouté.",
            "who": "Enregistré au nom de", "id": "identité non vérifiée : ce programme n’a pas de connexion", "fict": "espace d’exercice fictif", "v": "version",
            "ACCEPT": "Accepter ce texte", "REQUEST_CORRECTION": "Demander une correction", "REJECT": "Le rejeter", "LEAVE_UNRESOLVED": "Le laisser non résolu", "PENDING": "En attente de revue", "NEEDS_REVIEW": "À revoir",
            "s_ACCEPT": "Accepté", "s_REQUEST_CORRECTION": "Correction demandée", "s_REJECT": "Rejeté", "s_LEAVE_UNRESOLVED": "Laissé non résolu", "DRAFT_CHANGED": "Le texte a changé depuis la dernière décision.", "SOURCE_CHANGED": "Une source utilisée pour la dernière décision ne peut plus être vérifiée ici.",
            "VERIFIED": "présente, inchangée", "NOT_ARCHIVED": "aucune copie archivée", "NO_DOCUMENT": "absente de cet espace", "SOURCE_CHANGED_B": "modifiée", "SAME": "Les deux versions donnent les mêmes nombres et dates. Une personne doit encore lire le sens.", "CHECK": "Les nombres et dates concordent. Le nombre de phrases négatives diffère : vérifiez qu’aucune négation n’a été perdue.",
            "DIFFERENT": "Les deux versions ne donnent pas les mêmes nombres ou dates. Corrigez le brouillon avant de l’accepter.", "only_en": "seulement en anglais", "only_fr": "seulement en français",
            "BRIEF": "Note", "CARD": "Fiche", "CORRECTION": "Correction", "PAGE_TEXT": "Texte de page", "EXPORT": "Feuille exportée"}}
# R03-43 xh: words of the formatted reading view, the file references a text names, the cited material page and wording set aside by a decision
T["en"].update({"fmt": "Formatted for reading. Display only: headings, lists, tables, bold and code are drawn from the draft’s own markup; quotations are shown exactly as written, and list numbers as written. A passage that could be read two ways (a line opening with a number or a sign, a quotation over several lines, a table of uncertain shape) is shown in its exact characters.", "exact": "Exact characters as stored (what a decision applies to)",
                "refs": "Files this text names", "refs_lead": "A path written in a draft is relative to the folder it was written in. It is resolved here only through the sources attached to this text, by the hash of their bytes, so it opens the same material wherever the workspace or a package is moved.",
                "ATTACHED": "attached source", "ATTACHED_NOT_ARCHIVED": "attached, but no archived copy is pinned (no hash)", "AMBIGUOUS": "two different versions are attached under this name; none is chosen", "NOT_ATTACHED": "not attached to this text: it cannot be opened from here; attach the file as a source (with its hash) in a new draft version",
                "open_src": "open the cited material", "src_h": "Cited material", "src_lead": "A read-only view of the exact bytes with this hash, cited by the text below. Nothing in it is run, imported or saved.", "src_back": "Back to the text", "src_cut": "Shown up to {n} characters; the file is longer.",
                "src_bad": "The cited bytes cannot be shown here", "rep_h": "Wording set aside by a decision on another text", "rep_lead": "This text still contains sentences that a recorded decision on another text of this project set aside. This is a warning only: nothing is changed or blocked.",
                "REPLACED_BY_ACCEPTED_TEXT": "replaced by the accepted version of", "PROPOSED_TEXT_NOT_ACCEPTED": "proposed in a text that was not accepted:", "SUPPLIED": "your copy supplied (matched by hash)", "NOT_SUPPLIED": "no copy with this hash was supplied", "srcs": "Sources and files named"})
T["fr"].update({"fmt": "Mise en forme pour la lecture. Affichage seulement : titres, listes, tableaux, gras et code proviennent du balisage du brouillon ; les citations sont affichées exactement comme écrites, et les numéros de liste tels qu’écrits. Un passage qui pourrait se lire de deux façons (une ligne commençant par un nombre ou un signe, une citation sur plusieurs lignes, un tableau de forme incertaine) est affiché avec ses caractères exacts.", "exact": "Caractères exacts tels qu’enregistrés (ce sur quoi porte une décision)",
                "refs": "Fichiers que ce texte nomme", "refs_lead": "Un chemin écrit dans un brouillon est relatif au dossier où il a été rédigé. Il n’est résolu ici que par les sources jointes à ce texte, selon l’empreinte de leurs octets : il ouvre donc le même document où que l’espace de travail ou un dossier soit déplacé.",
                "ATTACHED": "source jointe", "ATTACHED_NOT_ARCHIVED": "jointe, mais aucune copie archivée n’est épinglée (pas d’empreinte)", "AMBIGUOUS": "deux versions différentes sont jointes sous ce nom ; aucune n’est choisie", "NOT_ATTACHED": "non jointe à ce texte : elle ne peut pas être ouverte d’ici ; joignez le fichier comme source (avec son empreinte) dans une nouvelle version du brouillon",
                "open_src": "ouvrir le document cité", "src_h": "Document cité", "src_lead": "Une vue en lecture seule des octets exacts ayant cette empreinte, cités par le texte ci-dessous. Rien n’y est exécuté, importé ni enregistré.", "src_back": "Revenir au texte", "src_cut": "Affiché jusqu’à {n} caractères ; le fichier est plus long.",
                "src_bad": "Les octets cités ne peuvent pas être affichés ici", "rep_h": "Formulation écartée par une décision sur un autre texte", "rep_lead": "Ce texte contient encore des phrases qu’une décision enregistrée sur un autre texte de ce projet a écartées. C’est un avertissement seulement : rien n’est modifié ni bloqué.",
                "REPLACED_BY_ACCEPTED_TEXT": "remplacée par la version acceptée de", "PROPOSED_TEXT_NOT_ACCEPTED": "proposée dans un texte non accepté :", "SUPPLIED": "votre copie fournie (correspondance par empreinte)", "NOT_SUPPLIED": "aucune copie ayant cette empreinte n’a été fournie", "srcs": "Sources et fichiers nommés"})
# R03-43 xf2 (IR43-S2-04): a file named with a folder is matched by its path; a same-named file from another folder is named, never opened
T["en"].update({"OTHER_FOLDER": "a file with this name is attached from another folder; it is not the file this text names and is not opened from here", "ref_doc": "attached as",
                "refs_lead": T["en"]["refs_lead"] + " A path that names folders opens only a source recorded under the same folders."})
T["fr"].update({"OTHER_FOLDER": "un fichier de ce nom est joint depuis un autre dossier\u00a0; ce n’est pas le fichier que ce texte nomme et il n’est pas ouvert d’ici", "ref_doc": "joint sous le nom",
                "refs_lead": T["fr"]["refs_lead"] + " Un chemin qui nomme des dossiers n’ouvre qu’une source enregistrée sous les mêmes dossiers."})
# R03-43 xf5 (IR43-S5-02): a name outside the link check's allow-list is never said to be another file: it is not opened because of its characters
T["en"].update({"REF_CHARS": "this name uses characters the link check does not accept (for example a look-alike slash or a fullwidth letter), so it is not opened from here",
                "ref_same_name": "a source with this file name is attached as"})
T["fr"].update({"REF_CHARS": "ce nom contient des caractères que la vérification des liens n’accepte pas (par exemple une barre oblique d’apparence semblable ou une lettre pleine chasse)\u00a0; il n’est donc pas ouvert d’ici",
                "ref_same_name": "une source portant ce nom de fichier est jointe sous le nom"})
# R03-44 yj (IR43-S6-05): a '.'/'..' folder after the start has its own reason; a cited name that only ENDS with an attached source's name says so
T["en"].update({"REF_DOTS": "this name has a '.' or '..' folder after its start, which the link check does not accept, so it is not opened from here",
                "ref_ends_with": "the cited name only ends with the name of an attached source:"})
T["fr"].update({"REF_DOTS": "ce nom contient un dossier «\u00a0.\u00a0» ou «\u00a0..\u00a0» après son début, que la vérification des liens n’accepte pas\u00a0; il n’est donc pas ouvert d’ici",
                "ref_ends_with": "le nom cité se termine seulement par le nom d’une source jointe\u00a0:"})


def _ref_reason(r_) -> str:
    """R03-44 yj (IR43-S6-05): which words explain a reference the link check does not accept (wording only; the state is unchanged)."""
    parts = CR._norm_ref(r_["ref"]).split("/")
    while len(parts) > 1 and parts[0] in (".", ".."):
        parts = parts[1:]
    return "REF_DOTS" if any(p_ in (".", "..") for p_ in parts[:-1]) else "REF_CHARS"


def _ref_doc_key(r_) -> str:
    """'a source with this file name' when the cited name is that file name, or reaches it after a separator-like character (a look-alike
    slash, '%2F'); 'only ends with' when the attached name is glued to more of the name (e.g. 'Q3\u2013CLAIM_AUDIT.json')."""
    import unicodedata
    seg = CR._norm_ref(r_["ref"]).lower().rsplit("/", 1)[-1]; b = CR._base(r_.get("document"))
    pre = seg[:len(seg) - len(b)] if b and seg.endswith(b) else None
    if pre == "" or (pre and (pre.endswith(("%2f", "%5c")) or (not pre[-1].isalnum() and pre[-1] not in "._" and unicodedata.category(pre[-1]) != "Pd"))):
        return "ref_same_name"
    return "ref_ends_with"
SRC_SHOW_MAX = 300_000
REFUSE_FR = {"CONTENT_STALE": "ce brouillon a été modifié après son ouverture ; ouvrez la dernière version et décidez de nouveau", "CONTENT_DECISION": "choisissez une des quatre décisions ; rien n’est choisi à votre place",
             "CONTENT_NOTE": "indiquez ce qui doit être corrigé, ou pourquoi le texte est rejeté", "CONTENT_LANGUAGES_DIFFER": "les versions anglaise et française ne donnent pas les mêmes nombres ou dates ; corrigez le brouillon avant de l’accepter",
             "CONTENT_SOURCE_UNVERIFIED": "une source épinglée de ce texte est modifiée, absente ou illisible ici ; il ne peut pas être accepté tant que la source n’est pas rétablie ou que le brouillon ne la cite pas de nouveau",
             "OWNER_ACTION_STALE": "le texte ou ses sources ont changé depuis l’aperçu ; ouvrez la dernière version", "OWNER_ACTION_EXPIRED": "l’aperçu a expiré ; recommencez", "OWNER_CONFIRMATION_REQUIRED": "aucun aperçu en attente ; ouvrez le texte et recommencez"}
REFUSE_EN = {"OWNER_ACTION_STALE": "the text or its sources changed after the preview; open the latest version", "OWNER_ACTION_EXPIRED": "the preview expired; start again", "OWNER_CONFIRMATION_REQUIRED": "no preview is waiting; open the text and start again"}


def _shell(lang, title, body, q, *, flash=None):
    return K.shell(lang, title, "projects", body, q, flash=flash)


def t(k, lang):
    return T["fr" if lang == "fr" else "en"].get(k, k)


def refusal(exc, lang) -> str:
    c = getattr(exc, "code", ""); m = (REFUSE_FR if lang == "fr" else REFUSE_EN).get(c)
    if not m:                                                                      # R03-40 wb: French meaning by code (never the English detail alone) + next action
        m = K.refusal_line(exc, lang, en_text=str(exc).split(": ", 1)[-1]) if isinstance(exc, DeltaRefusal) else str(exc)
    return ("Refusé\u00a0: " if lang == "fr" else "Not recorded: ") + m


def _state_text(s, lang):
    return t("s_" + s["state"], lang) if s["state"] in CR.DECISIONS else t(s["state"], lang) + (f' — {t(s["why"], lang)}' if s.get("why") else "")


def _marked(old, new):
    a, b = re.findall(r"\s+|\S+", old or ""), re.findall(r"\s+|\S+", new); out = []
    for op, _i, _j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        txt = e("".join(b[k:m])); out.append(txt if op == "equal" or not txt.strip() or not old else f"<mark>{txt}</mark>")
    return "".join(out)


def _pre(inner, lg):
    return f'<div lang="{lg}" style="white-space:pre-wrap;overflow-wrap:anywhere;border-left:3px solid var(--line);padding:2px 10px">{inner}</div>'


# ---------------------------------------------------------------- R03-43 xh: the display contract of a draft text
# The stored text is the text a decision applies to and is never changed for display. A draft written with light markup (headings, lists,
# tables, **bold**, `code`) is shown formatted for reading; its exact characters stay one click away (with hidden characters made visible and,
# where a text is in use, the new words marked). The formatter escapes every piece of text itself and emits only its own fixed tags: no link,
# image, attribute or markup from the draft is ever interpreted. Inline markup is not applied inside a quotation (“…”, "…", « … »), so a
# quoted passage keeps every character.
_QUOTED = re.compile(r'“[^”\n]*”|"[^"\n]*"|«[^»\n]*»')
_INLINE = re.compile(r"(?<![\w*])\*\*(?=\S)(.+?)(?<=\S)\*\*(?![\w*])|`([^`\n]+)`")          # R03-43 xf2: "2**10" is not bold
_MARKUP = re.compile(r"^(?:#{1,6}\s|\s*[-*]\s|\s*\d+\.\s|\s*\|)|\*\*\S|`[^`\n]+`", re.M)


def has_markup(text) -> bool:
    return bool(_MARKUP.search(str(text or "")))


def _inline(s: str) -> str:
    out, pos = [], 0
    for q in _QUOTED.finditer(s):
        out.append(_inline_plain(s[pos:q.start()])); out.append(e(q.group(0))); pos = q.end()
    out.append(_inline_plain(s[pos:]))
    return "".join(out)


def _inline_plain(s: str) -> str:
    out, pos = [], 0
    for m in _INLINE.finditer(s):
        out.append(e(s[pos:m.start()])); out.append(f"<strong>{e(m.group(1))}</strong>" if m.group(1) is not None else f"<code>{e(m.group(2))}</code>"); pos = m.end()
    out.append(e(s[pos:]))
    return "".join(out)


def _cells(line: str) -> list:
    return [c.strip() for c in line.strip().strip("|").split("|")]


# R03-43 xf2 (IR43-S2-01): the formatted view never changes a number or a sign. Markup is drawn block by block (a block = lines between blank
# lines), and a block that could be read two ways is shown in its exact characters instead (data-exact-block): a quotation left open at the end
# of a line (a quotation over several lines), a bullet whose text starts with a number or a sign ("- 12.5" may be a negative amount), list lines
# that continue a sentence (a line opening with a year, "2026. ..."), a list followed by lines that may continue its last item, and a table whose
# second line is not a clear separator (each cell at least ---) or whose rows do not all have the header's number of cells. Numbered lines keep
# their own numbers as written (no browser renumbering), and a table row made only of dashes is a data row, kept.
_OL = re.compile(r"^(\s*)(\d+\.)\s+(.*)$")
_UL = re.compile(r"^\s*[-*]\s+(.*)$")
_HEAD = re.compile(r"^(#{1,6})\s+(.*)$")
_SEP = re.compile(r"\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*")
# R03-43 xf3 (IR43-S3-08) listed the amount forms that start a bullet (_NUMLIKE, _CURNUM); R03-43 xf4 (IR43-S4-03) replaced that list with the
# allow-list rule in _list_item_ok below (every form not allowed is exact text).


# R03-43 xf4 (IR43-S4-03): the list rule is an ALLOW-LIST. A dashed line is a
# list item only when its text, after leading emphasis markers, starts with a letter (Unicode category L*), its first token has no digit, and,
# when the second token has a digit, the first token is a label ending ':' ("- Cash: 40"). Anything else may be an amount whose '-' is a minus
# ("- ₹12.5", "- usd 12.5", "- Fr. 12.5", "- R 12.5", "- (4)", "- −3", "- [12.5](#n)"), so the block is shown in its exact characters.
def _list_item_ok(text: str) -> bool:
    import unicodedata
    toks = text.lstrip("*_` \t").split()
    if not toks or not unicodedata.category(toks[0][0]).startswith("L"):
        return False
    digit = lambda t_: any(c.isnumeric() for c in t_)                       # noqa: E731 — every Unicode digit / numeral
    if digit(toks[0]):
        return False
    return not (len(toks) > 1 and digit(toks[1]) and not toks[0].rstrip("*_`").endswith(":"))


def _open_quote(lines) -> bool:
    """A quotation opened and not closed on the same line (or never closed): the block is read as exact text."""
    for ln in lines:
        if ln.count("\u201c") != ln.count("\u201d") or ln.count("\u00ab") != ln.count("\u00bb") or ln.count('"') % 2:
            return True
    return False


def _kind(ln: str) -> str:
    if _HEAD.match(ln):
        return "h"
    if ln.lstrip().startswith("|"):
        return "t"
    if _OL.match(ln):
        return "ol"
    if _UL.match(ln):
        return "ul"
    return "p"


def _table(rows_raw):
    """A clear table (header, a --- separator, rows with the header's number of cells), else None (shown as exact text)."""
    if len(rows_raw) < 2 or not _SEP.fullmatch(rows_raw[1]):
        return None
    rows = [_cells(x) for x in [rows_raw[0]] + rows_raw[2:]]
    if any(len(r_) != len(rows[0]) for r_ in rows) or len(_cells(rows_raw[1])) != len(rows[0]):
        return None
    return ('<div style="overflow-x:auto"><table class="fmt"><thead><tr>' + "".join(f"<th>{_inline(c)}</th>" for c in rows[0]) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r_) + "</tr>" for r_ in rows[1:]) + "</tbody></table></div>")


def _exact_block(lines) -> str:
    return f'<div data-exact-block="1" style="white-space:pre-wrap;margin:.6em 0">{e(chr(10).join(lines))}</div>'


def _block(lines) -> str:
    """One block (no blank line inside) formatted, or None when any line of it is ambiguous for the markdown subset."""
    if _open_quote(lines):
        return None
    runs = []                                                                # [kind, [lines]]: consecutive lines of one kind
    for ln in lines:
        k = _kind(ln)
        if runs and runs[-1][0] == k and k != "h":
            runs[-1][1].append(ln)
        else:
            runs.append([k, [ln]])
    out = []
    for n, (k, ls) in enumerate(runs):
        prev = runs[n - 1] if n else None
        if k == "h":
            h = _HEAD.match(ls[0]); out.append(f'<p class="fmt-h{len(h.group(1))}" role="heading" aria-level="{min(6, len(h.group(1)) + 2)}"><strong>{_inline(h.group(2))}</strong></p>')
        elif k == "t":
            tb = _table(ls)
            if tb is None:
                return None
            out.append(tb)
        elif k in ("ol", "ul"):
            if prev is not None and prev[0] == "p" and not prev[1][-1].rstrip().endswith(":"):
                return None                                                  # a numbered/dashed line inside a sentence ("... in\n2026. The ...")
            if k == "ul":
                items = [_UL.match(x).group(1) for x in ls]
                if not all(_list_item_ok(x) for x in items):                     # R03-43 xf4 (IR43-S4-03): allow-list, see _list_item_ok
                    return None                                              # "- 12.5", "- C$12.5", "- usd 12.5": a sign, not a bullet, may be meant
                out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>")
            else:
                ms = [_OL.match(x) for x in ls]
                out.append('<ol style="list-style:none;padding-left:1em">' + "".join(f'<li><span data-list-number="{e(m.group(2))}">{e(m.group(2))}</span> {_inline(m.group(3))}</li>' for m in ms) + "</ol>")
        else:
            if prev is not None and prev[0] in ("ol", "ul"):
                return None                                                  # may continue the last list item
            out.append("<p>" + "<br>".join(_inline(x) for x in ls) + "</p>")
    return "".join(out)


def formatted(text: str) -> str:
    """Safe formatted reading view of a draft (display only). A block that cannot be formatted without a second reading is shown exactly."""
    lines = str(text or "").replace("\r\n", "\n").split("\n"); out = []; blk = []
    for ln in lines + [""]:
        if ln.strip():
            blk.append(ln); continue
        if blk:
            h = _block(blk); out.append(h if h is not None else _exact_block(blk)); blk = []
    return "".join(out)


def _shown(raw_html, text, lg, lang):
    """A text with markup: formatted first, exact characters one click away. Without markup: the exact view only (unchanged)."""
    if not has_markup(text):
        return _pre(raw_html, lg)
    return (f'<p class="mut"><small>{e(t("fmt", lang))}</small></p><div lang="{lg}" data-view="formatted" style="overflow-wrap:anywhere;border-left:3px solid var(--line);padding:2px 10px">{formatted(text)}</div>'
            f'<details data-view="exact"><summary>{e(t("exact", lang))}</summary>{_pre(raw_html, lg)}</details>')


def _version(rec, lg, lang):
    x = rec["body"]["texts"][lg]
    return (f'<h3>{e(t("cur", lang))}</h3>' + (_shown(e(x["current"]), x["current"], lg, lang) if x["current"] else f'<p class="mut">{e(t("nocur", lang))}</p>')
            + f'<h3>{e(t("prop", lang))}</h3>' + (f'<p class="mut">{e(t("added", lang))}</p>' if x["current"] and not has_markup(x["proposed"]) else "") + _shown(_marked(x["current"], x["proposed"]), x["proposed"], lg, lang))


def _refs_html(lang, refs, link) -> str:
    """The files a text names, each with its resolution state; a link only where the bytes can be opened (`link(sha)` or None)."""
    if not refs:
        return ""
    ch = lambda r_: r_["state"] in ("OTHER_FOLDER", "NOT_ATTACHED") and not CR.accepted(r_["ref"])        # noqa: E731  R03-43 xf5 (IR43-S5-02)
    li = "".join(f'<li><code>{e(r_["ref"])}</code> — <span data-ref-state="{e(r_["state"])}"' + (' data-ref-characters="NOT_ACCEPTED"' if ch(r_) else "") + f'>{e(t(_ref_reason(r_) if ch(r_) else r_["state"], lang))}</span>'
                 + (f' · {e(t(_ref_doc_key(r_) if ch(r_) else "ref_doc", lang))} <code data-ref-document="{e(r_["document"])}">{e(r_["document"])}</code>' if r_.get("document") and r_["state"] in ("ATTACHED", "ATTACHED_NOT_ARCHIVED", "OTHER_FOLDER") else "")
                 + (f' · <span data-ref-bytes="{e(r_["bytes"])}">{e(t(r_["bytes"], lang))}</span>' if r_.get("bytes") else "")
                 + (f' · <a href="{e(h_)}" data-open-cited="{e(r_["sha256"])}">{e(t("open_src", lang))}</a>' if (h_ := (link(r_["sha256"]) if link and r_["state"] == "ATTACHED" else None)) else "") + "</li>" for r_ in refs)
    return f'<section data-references="{len(refs)}"><h2>{e(t("refs", lang))}</h2><p class="mut">{e(t("refs_lead", lang))}</p><ul class="c">{li}</ul></section>'


def _repeats_html(desk, rec, lang) -> str:
    reps = CR.repeats_decided_wording(desk, rec)
    if not reps:
        return ""
    li = "".join(f'<li data-repeat-of="{e(x["key"])}" data-repeat-decision="{e(x["decision"])}"><span lang="{x["lang"]}">“{e(x["sentence"])}”</span><br><small>{e(t(x["basis"], lang))} {V.a("/project/content", lang, x["key"], pid=rec["body"]["project"], item=x["item"])} '
                 f'({e(t("v", lang))} {x["revision"]}, {e(t("s_" + x["decision"], lang))}, {e(x["at"][:10])})</small></li>' for x in reps)
    return f'<section data-repeats-decided-wording="{len(reps)}"><h2>{e(t("rep_h", lang))}</h2><p class="flash" role="status">{e(t("rep_lead", lang))}</p><ul class="c">{li}</ul></section>'


def cited_html(lang, title, document, sha, raw, back) -> str:
    """The read-only body of one cited file (bytes already verified by hash by the caller)."""
    from v9.delta import source_view as SV
    if raw is None:
        return f'<p class="flash" role="alert">{e(t("src_bad", lang))}</p>'
    if raw.startswith(b"%PDF") or raw.lstrip()[:1] == b"<":                         # a PDF through its text reader; HTML as its text view (markup is never served)
        txt = SV.text_view_for(raw)["text"]
    else:
        txt = raw.decode("utf-8", "replace")
    cut = len(txt) > SRC_SHOW_MAX
    return (f'<p class="banner">{e(t("src_lead", lang))}</p><p><a href="{e(back)}">{e(t("src_back", lang))}</a></p><p><b>{e(document)}</b><br><small class="mut">sha256 <code>{e(sha)}</code> · {e(title)}</small></p>'
            + (f'<p class="mut">{e(t("src_cut", lang).format(n=f"{SRC_SHOW_MAX:,}"))}</p>' if cut else "") + f'<pre data-cited-sha="{e(sha)}" style="white-space:pre-wrap;overflow-wrap:anywhere">{e(txt[:SRC_SHOW_MAX])}</pre>')


def v_list(desk, lang, q, csrf):
    pid = V.q1(q, "pid"); P.get(desk, pid); rows = []
    for r in CR.items(desk, pid):
        s = CR.state(desk, r)
        rows.append([V.a("/project/content", lang, r["body"]["title"]["fr" if lang == "fr" else "en"], pid=pid, item=r["id"]), e(r["body"]["entity"] or "—"), e(t(r["body"]["content_kind"], lang)), f'<span data-review-state="{e(s["state"])}">{e(_state_text(s, lang))}</span>'])
    body = f'<p>{e(t("lead", lang))}</p>' + (K.table(t("h", lang), [t("item", lang), "", t("kind", lang), t("state", lang)], rows, numeric_from=9) + f'<p><a href="{e(K.href("/project/content.json", lang, {"pid": pid}))}">{e(t("packet", lang))}</a></p>' if rows else f'<p>{e(t("none", lang))}</p>')
    return _shell(lang, t("h", lang), V._back(lang, pid) + V._isolated_note(desk, lang) + body, q)


def v_cited(desk, lang, q, csrf, flash=None):
    """R03-43 xh: one source attached to this text, opened by its hash (never by a path written in the draft)."""
    rec = CR.get(desk, V.q1(q, "item")); b = rec["body"]; L = "fr" if lang == "fr" else "en"; sha = V.q1(q, "src")
    raw, st_ = CR.cited_bytes(desk, rec, sha); doc = next(s_["document"] for s_ in b["sources"] if s_.get("sha256") == sha)
    back = K.href("/project/content", lang, {"pid": b["project"], "item": rec["id"]})
    body = cited_html(lang, b["title"][L], doc, sha, raw, back) + (f'<p class="mut" data-source-state="{e(st_)}">{e(t("bytes", lang))}{_frtypo.colon(lang)} {e(t(st_, lang))}</p>' if raw is None else "")
    return _shell(lang, f'{t("src_h", lang)} — {doc}', body, q, flash=flash)


def v_item(desk, lang, q, csrf, flash=None):
    if V.q1(q, "src"):
        return v_cited(desk, lang, q, csrf, flash)
    rec = CR.get(desk, V.q1(q, "item")); b = rec["body"]; pid = b["project"]; L = "fr" if lang == "fr" else "en"; other = "en" if L == "fr" else "fr"; s = CR.state(desk, rec); lc = CR.language_check(b["texts"])
    st = {x["sha256"]: x["state"] for x in CR.source_states(desk, rec)}; bw = lambda v: t("SOURCE_CHANGED_B" if v == "SOURCE_CHANGED" else v, lang) if v in ("VERIFIED", "NOT_ARCHIVED", "NO_DOCUMENT", "SOURCE_CHANGED") else v.replace("_", " ").lower()
    o = [f'<p>{V.a("/project/content", lang, t("back", lang), pid=pid)}</p>{V._isolated_note(desk, lang)}<p><span class="tag">{e(t(b["content_kind"], lang))}</span> {e(b["entity"])} · {e(t("v", lang))} {rec["revision"]} · <b data-review-state="{e(s["state"])}">{e(_state_text(s, lang))}</b></p>']
    o.append(f'<section>{_version(rec, L, lang)}<details><summary>{e(t("oth" if L == "fr" else "rec", lang))}</summary>{_version(rec, other, lang)}</details>'
             f'<p class="{"flash" if lc["state"] == "DIFFERENT" else "mut"}" data-language-check="{e(lc["state"])}">{e(t("lang", lang))}{_frtypo.colon(lang)} {e(t(lc["state"], lang))}' + "".join(f' {e(t("only_en", lang))}{_frtypo.colon(lang)} {e(", ".join(d["only_in_en"]) or "—")}; {e(t("only_fr", lang))}{_frtypo.colon(lang)} {e(", ".join(d["only_in_fr"]) or "—")}.' for d in lc["differences"]) + "</p></section>")
    o.append(f'<section><h2>{e(t("scope", lang))}</h2><p>{e(b["scope"][L])}</p>' + "".join(f'<h3>{e(t(h, lang))}</h3><ul class="c">{"".join("<li>" + e(x[L]) + "</li>" for x in b[k])}</ul>' for h, k in (("ass", "assumptions"), ("unres", "unresolved")) if b[k]) + "</section>")
    src = "".join(f'<li><b>{e(x["document"])}</b><br>{e(t("dated", lang))} {e(x["document_date"] or "—")} · {e(t("avail", lang))} {e(x["available_at"] or "—")}<br>{e(t("sup", lang))}{_frtypo.colon(lang)} {e(x["supports"][L])}<br>'
                  f'{e(t("bytes", lang))}{_frtypo.colon(lang)} <span data-source-state="{e(st.get(x["sha256"]) or "")}">{e(bw(st.get(x["sha256"]) or "NOT_ARCHIVED"))}</span>' + (f'<br><small class="mut">{e(x["locator"])}</small>' if x["locator"] else "") + "</li>" for x in b["sources"])
    o.append(f'<section><h2>{e(t("src", lang))}</h2>' + (f'<ul class="c">{src}</ul>' if src else f'<p class="banner">{e(t("nosrc", lang))}</p>') + "</section>")
    refs = [dict(r_, bytes=None) for r_ in CR.resolve_references(b)]                    # R03-43 xh: files named in the draft, resolved by hash through its attached sources
    o.append(_refs_html(lang, refs, lambda sha: K.href("/project/content", lang, {"pid": pid, "item": rec["id"], "src": sha}) if st.get(sha) == "VERIFIED" else None))
    o.insert(1, _repeats_html(desk, rec, lang))
    radios = "".join(f'<label><input type="radio" name="decision" value="{d}" required style="min-height:0;vertical-align:middle"> {e(t(d, lang))}</label>' for d in CR.DECISIONS)
    o.append(f'<section><h2>{e(t("decide", lang))}</h2>' + V.fm("/project/content/decide", lang, V.hid("item", rec["id"]) + V.hid("rev", rec["revision"]) + f'<fieldset><legend>{e(t("decide", lang))}</legend>{radios}</fieldset><label>{e(t("note", lang))}<textarea name="note" rows="2" maxlength="1000" style="width:100%;box-sizing:border-box"></textarea></label>', csrf, button=t("preview", lang)) + "</section>")
    hist = "".join(f'<li>{e(d["at"][:19])} · {e(t("v", lang))} {d["revision"]} · <b>{e(t("s_" + d["decision"], lang))}</b>{" — " + e(d["note"]) if d["note"] else ""}<br><small class="mut">{e(_who(d, lang))}</small></li>' for d in reversed(s["history"]))
    o.append(f'<section><h2>{e(t("hist", lang))}</h2>' + (f'<ul class="c">{hist}</ul>' if hist else f'<p class="mut">{e(t("nohist", lang))}</p>') + "</section>")
    ta = lambda lg: f'<label>{e("English" if lg == "en" else "Français")}<textarea name="{lg}" rows="6" lang="{lg}" style="width:100%;box-sizing:border-box">{K.esc_exact(b["texts"][lg]["proposed"])}</textarea></label>'
    o.append(f'<details><summary>{e(t("edit", lang))}</summary><p class="mut">{e(t("edit_note", lang))}</p>' + V.fm("/project/content/revise", lang, V.hid("item", rec["id"]) + V.hid("rev", rec["revision"]) + ta("en") + ta("fr"), csrf, button=t("save", lang), cls="sec") + "</details>")
    return _shell(lang, b["title"][L], "".join(o), q, flash=flash)


def _who(d, lang):
    a = d["actor"]; return f'{t("who", lang)}{_frtypo.colon(lang)} {t("fict", lang) if a["fictional"] else ("personne utilisant cet ordinateur" if lang == "fr" else a["who"])} ({t("id", lang)})'


def received_html(lang, rows, link=None) -> str:
    """What a received package says about reviewed texts. The sender's decisions are history; this reader has decided nothing.
    R03-43 xh: each carried text lists its sources and the files it names, matched by hash to the copies this reader supplied; `link(sha)`
    opens a supplied copy (the package itself carries no documents)."""
    fr = lang == "fr"; L = "fr" if fr else "en"; ok = lambda x: ("vérifié ici" if fr else "checked here") if x["state"] == "REPRODUCED" else ("ne correspond pas" if fr else "does not match")
    ap = {"THE_CARRIED_TEXT": "sur ce texte" if fr else "on this text", "AN_EARLIER_TEXT": "sur une version antérieure" if fr else "on an earlier version", "NOT_IN_THIS_PACKAGE": "texte absent du dossier" if fr else "text not in this package"}
    h = ("Textes examinés", "Décisions de l’expéditeur, transmises pour information. Elles ne décident rien ici\u00a0: vos copies sont en attente de revue.") if fr else ("Reviewed texts", "The sender’s decisions, carried for information. They decide nothing here: your copies are waiting for review.")
    body = [[e(x["title"][L] if x["kind"] == "CONTENT_ITEM" else (x.get("key") or "")), (e(t("PENDING", lang)) if x["kind"] == "CONTENT_ITEM" else f'{e(t("s_" + str(x.get("decision")), lang))} {e(ap[x["applies_to"]])}' + (f' — {e(x["note"])}' if x.get("note") else "")), f'<span data-content-{"item" if x["kind"] == "CONTENT_ITEM" else "receipt"}="{e(x["state"])}">{e(ok(x))}</span>'] for x in rows]
    det = []
    for x in rows:
        if x["kind"] != "CONTENT_ITEM" or not (x.get("sources") or x.get("references")):
            continue
        su = "".join(f'<li>{e(s_["document"])} · <span data-src-bytes="{e(s_["bytes"])}">{e(t(s_["bytes"], lang))}</span>' + (f' · <a href="{e(link(s_["sha256"]))}" data-open-cited="{e(s_["sha256"])}">{e(t("open_src", lang))}</a>' if link and s_["bytes"] == "SUPPLIED" else "") + "</li>" for s_ in x.get("sources") or [])
        det.append(f'<details data-received-item="{e(x.get("key") or "")}"><summary>{e(x["title"][L])} — {e(t("srcs", lang))}</summary>' + (f'<ul class="c">{su}</ul>' if su else "")
                   + _refs_html(lang, x.get("references") or [], (lambda sha: link(sha) if any(r_["sha256"] == sha and r_.get("bytes") == "SUPPLIED" for r_ in x.get("references") or []) else None) if link else None) + "</details>")
    return f'<section><h2>{e(h[0])}</h2><p>{e(h[1])}</p>' + K.table(h[0], [t("item", lang), t("state", lang), ""], body, numeric_from=9) + "".join(det) + "</section>"


def get(desk, path, lang, q, csrf):
    """(status, bytes, content type, filename|None). Reads only."""
    if path.endswith(".json"):
        pid = V.q1(q, "pid"); P.get(desk, pid)
        return 200, (json.dumps(CR.packet(desk, pid), indent=1, ensure_ascii=False) + "\n").encode("utf-8"), "application/json", f"content_review_{pid}.json"
    return 200, (v_item if V.q1(q, "item") else v_list)(desk, lang, q, csrf), None, None


def _confirm_page(lang, csrf, p, op):
    L = "fr" if lang == "fr" else "en"
    body = (f'<p class="banner">{e(t("conf_n", lang))}</p><p><b>{e(t("s_" + p["decision"], lang))}</b> — {e(p["scope"][L])}</p>' + (f'<p>{e(p["note"])}</p>' if p["note"] else "") + f'<p class="mut">{e(t("v", lang))} {p["revision"]} · <code>{e(p["draft_digest"][:16])}</code> · {e(t("id", lang))}</p>'
            + V.fm("/project/content/confirm", lang, V.hid("op", op), csrf, button=t("conf_b", lang)) + f'<p>{V.a("/project/content", lang, t("cancel", lang), item=p["item"])}</p>')
    return _shell(lang, t("conf_h", lang), body, {"item": p["item"]})


def post(desk, path, form, lang, csrf):
    """("redirect", location) or (status, body). Only /confirm writes a decision; only /revise writes a draft."""
    rid = form.get("item", ""); K.LANG_PATH.cur = "/project/content"
    try:
        if path == "/project/content/revise":
            r = CR.revise(desk, rid, int(form.get("rev") or 0), {lg: form.get(lg) for lg in CR.LANGS})
            return "redirect", K.href("/project/content", lang, {"item": r["id"], "pid": r["body"]["project"]})
        if path == "/project/content/decide":                                           # any role or name sent with the form is ignored
            f = {k: form.get(k, "") for k in ("item", "rev", "decision", "note")}; p = CR.payload(desk, f["item"], f["rev"], f["decision"], f["note"])
            return 200, _confirm_page(lang, csrf, p, OA.ACTIONS.preview(desk.root, CR.OPERATION, p, request=dict(f, _instance=OA.instance_tag(csrf)))["op_id"])
        if path == "/project/content/confirm":
            pend = OA.ACTIONS.pending(desk.root, form.get("op", ""))
            if pend is None or pend["operation"] != CR.OPERATION or pend["request"].get("_instance") != OA.instance_tag(csrf):
                raise DeltaRefusal("OWNER_CONFIRMATION_REQUIRED", "no pending confirmation with this id")
            f = pend["request"]; rid = f["item"]; p = CR.payload(desk, f["item"], f["rev"], f["decision"], f["note"])
            d = CR.record(desk, p, OA.ACTIONS.confirm(desk.root, form.get("op", ""), p))
            return 200, v_item(desk, lang, {"item": [rid], "pid": [CR.get(desk, rid)["body"]["project"]]}, csrf, flash=t("again" if d.get("repeated") else "done", lang))
        return 404, b"not found"
    except (DeltaRefusal, ValueError) as exc:
        try:
            return 409, v_item(desk, lang, {"item": [rid]}, csrf, flash=refusal(exc, lang))
        except DeltaRefusal:
            return 409, _shell(lang, t("h", lang), f'<p class="flash" role="alert">{e(refusal(exc, lang))}</p>', {})
    finally:
        K.LANG_PATH.cur = None

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)
_frtypo.fr_values(REFUSE_FR)
