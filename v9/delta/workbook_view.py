"""Local UI for F4 (template 1 only): filing change → financial delta → cell-level proposal → draft download → approved copy.
Workbooks are read from the desk's own folder workbooks/inbox (customer-controlled, local); approvals from
workbooks/approvals (append-only); copies go to workbooks/out with unique names. An owner approval is created only by the
explicit preview → confirm action (R03-9): the preview shows exactly what the copy will contain and writes nothing; one
confirmation records the approval for that exact proposal and writes that one copy (no password; recorded as locally
confirmed, authenticated=false). It never accepts the source facts or the model policy."""
from __future__ import annotations

import errno
import json
import os
import pathlib
import re
import stat

from v9.delta import desk as K, thesis as T, thesis_view as TV, workspace as w, xlupdate as X
from v9.delta.contracts import DeltaRefusal

S = {"en": {"title": "Update my workbook", "pick": "Workbooks in your local folder", "none": "No .xlsx workbook in {d}. Put a copy of your template-1 workbook there.",
            "change": "What the filing changed", "change_corr": "What the correction changed (same information cutoff)", "check": "Workbook check", "prop": "Proposed cell changes", "cell": "Cell", "input": "Input", "old": "Workbook now", "new": "Proposed",
            "src": "Source", "why": "Reason", "eff": "Effect on the condition", "dl": "Download the draft (diff + evidence, not approved)", "appr": "Approval",
            "noappr": "No approval is recorded for this exact proposal ({d}). Writing a copy needs an approval bound to this proposal, this workbook baseline, this cell diff and these source versions; approvals are the owner's action and none is created here.",
            "hasappr": "Approval {a} by {who} binds this exact proposal{fict}.", "fict": " — FICTIONAL fixture approval", "apply": "Write the approved copy", "applied": "Copy written",
            "same": "Same delivery as before — the existing copy was returned, nothing rewritten.", "recalc": "Recalculated with LibreOffice", "expected": "matches the YUCLAW engine at every closing and margin cell",
            "mismatch": "differs from the YUCLAW engine", "cli": "Command-line equivalent", "orig": "Your original workbook is never written; its bytes are checked before and after.", "closing": "Cash available for operations at period end",
            "pv": "Preview this copy", "pv_h": "Confirm exactly this workbook copy", "pv_note": "Nothing has been written yet. Confirming records your approval of this copy only and writes it; it does not accept the source facts below or the model policy, and your original stays unchanged. The confirmation expires in 5 minutes and is checked again against the current files.",
            "pv_orig": "Original workbook (never written)", "pv_out": "New copy to be written", "pv_case": "Thesis and case version", "pv_bind": "Column bindings", "pv_srcs": "Sources behind the changed cells",
            "pv_draft": "draft — read by parser, not reviewed", "pv_reviewed": "reviewed", "pv_doc": "filing document", "pv_confirm": "Confirm and create this copy", "pv_cancel": "Cancel",
            "pv_already": "This exact copy was already created: {f}. Confirming again returns the same copy.", "pv_fixture": "This desk's approval store is a FICTIONAL fixture store: use the fixture command instead.",
            "nx": "What to do next", "nx_template": "download a new template-1 workbook from the current thesis version (your file covers other dates and cannot be updated in place)", "nx_preview": "open the workbook again and press Preview this copy; the confirmation is checked against the current files.",
            "nx_output": "move or rename the existing file in the copies folder, then preview again; nothing was overwritten.", "nx_notemplate": "this thesis cannot be exported to the workbook template ({why}); keep it in the YUCLAW model, or update your workbook by hand from the thesis page.", "nx_fix": "correct the cells named above in your workbook (or download a fresh template), save it in the inbox folder and open it again.",
            "nx_nochange": "nothing to update: the new case version moves none of your workbook's inputs.", "nx_intake": "Put a regular .xlsx file (not a link, folder or pipe) directly in the workbooks/inbox folder, at most {n} MB and not a package that inflates beyond the declared limit, then open it again.", "nx_verify": "move the file now at the copy's name aside and keep it as evidence; the approval and copy record are kept, and a retry will not write a second copy.", "orig_changed": "Your original changed after the copy was written; the copy was made from the original with sha256 {h}. Check the file before relying on it.", "orig_unobs": "Your original could not be confirmed unchanged after the copy was written ({why}); the copy was made from the original with sha256 {h}.", "nx_other": "open the workbook again; if the message repeats, keep the draft download as evidence.", "nx_orig": "Your original workbook was not changed.",
            "pv_what": "This copy", "pv_company": "Company and thesis", "pv_periods": "Periods", "pv_units": "Currency and unit", "pv_unres": "Still unresolved — this copy does not decide these", "pv_tech": "Technical details",
            "empty": "empty", "ev_diff": "Cell diff and evidence (draft zip)", "ev_pkg": "Case package for offline replay", "recalc_failed": "Not recalculated: {why}. The copy is written and its inputs are checked; its formula results are NOT confirmed — open it in a spreadsheet program to recalculate, or retry later with `xl-apply --desk … --company … --thesis … --workbook …` (the same approval returns the same copy and recalculates it; nothing new is approved).", "norecalc": "Not recalculated here: LibreOffice is not available on this machine — open the copy in a spreadsheet program to recalculate.", "recalc_locked": "Not recalculated here: this server runs with the outbound lock on, which also refuses the local connections LibreOffice needs, so LibreOffice was not started. The copy is written and its inputs are checked; its formula results are NOT confirmed — open it in a spreadsheet program to recalculate, or recalculate later from a server started without the lock.",
            "created": "Copy created", "file": "File", "orig_loc": "Your original is unchanged at", "start": "start", "end": "end", "measure": "measure", "avail": "available", "status": "status",
            "noappr2": "No copy has been confirmed for this exact proposal ({d}). Preview it first; nothing is written until you confirm.",
            "nr_warn": "Totals NOT recalculated: the formula results in this copy (closing cash, margins, HOLDS/FAILS) have not been recalculated and checked, so they must not be relied on. Its inputs were checked against the approved changes, and your original is unchanged.", "nr_reason": "Reason: {why}.", "nr_RECALC_UNAVAILABLE": "LibreOffice is not available on this machine", "nr_RECALC_LOCKED": "this server runs with the outbound lock on, which also refuses the local connections LibreOffice needs", "nr_RECALC_FAILED": "the recalculation did not complete", "nr_NOT_RECORDED": "no recalculation is recorded for this copy (it may have been written by an earlier version)", "differs_warn": "Recalculated, but the totals DIFFER from the YUCLAW engine: do not rely on this copy's totals.", "ver_ok": "Totals recalculated with LibreOffice on {d}; they match the YUCLAW engine at every closing and margin cell.", "nr_retry": "Retry the recalculation", "nr_retry_note": "A retry recalculates this same copy: it creates no new approval and no new copy, never writes your original, and records the result as a new entry (earlier entries are kept).", "copy_nr": "Download the copy (totals NOT recalculated)", "copy_diff": "Download the copy (totals DIFFER from the engine)", "ok": "valid template 1 workbook", "tpl": "Template", "base": "Baseline", "doc": "Template definition", "copy": "Download the copy", "before": "before", "after": "after"},
     "fr": {"title": "Mettre à jour mon classeur", "pick": "Classeurs de votre dossier local", "none": "Aucun classeur .xlsx dans {d}. Placez-y une copie de votre classeur au modèle 1.",
            "change": "Ce que le dépôt a changé", "change_corr": "Ce que la correction a changé (même date limite d'information)", "check": "Vérification du classeur", "prop": "Modifications de cellules proposées", "cell": "Cellule", "input": "Donnée", "old": "Classeur actuel", "new": "Proposé",
            "src": "Source", "why": "Raison", "eff": "Effet sur la condition", "dl": "Télécharger le brouillon (écarts + preuves, non approuvé)", "appr": "Approbation",
            "noappr": "Aucune approbation n'est enregistrée pour cette proposition exacte ({d}). Écrire une copie exige une approbation liée à cette proposition, à ce classeur de base, à ces écarts et à ces versions de sources ; l'approbation appartient au propriétaire et aucune n'est créée ici.",
            "hasappr": "L'approbation {a} de {who} vise cette proposition exacte{fict}.", "fict": " — approbation FICTIVE de démonstration", "apply": "Écrire la copie approuvée", "applied": "Copie écrite",
            "same": "Même livraison qu'avant — la copie existante est rendue, rien n'est réécrit.", "recalc": "Recalculé avec LibreOffice", "expected": "concorde avec le moteur YUCLAW pour chaque cellule de clôture et de marge",
            "mismatch": "diffère du moteur YUCLAW", "cli": "Équivalent en ligne de commande", "orig": "Votre classeur d'origine n'est jamais écrit ; ses octets sont vérifiés avant et après.", "closing": "Trésorerie disponible pour l'exploitation en fin de période",
            "pv": "Prévisualiser cette copie", "pv_h": "Confirmer exactement cette copie du classeur", "pv_note": "Rien n'a encore été écrit. Confirmer enregistre votre approbation de cette copie seulement et l'écrit ; cela n'accepte ni les faits sources ci-dessous ni la méthode du modèle, et votre original reste inchangé. La confirmation expire après 5 minutes et est revérifiée contre les fichiers actuels.",
            "pv_orig": "Classeur d'origine (jamais écrit)", "pv_out": "Nouvelle copie à écrire", "pv_case": "Thèse et version du dossier", "pv_bind": "Correspondance des colonnes", "pv_srcs": "Sources des cellules modifiées",
            "pv_draft": "brouillon — lu par l'analyseur, non examiné", "pv_reviewed": "examiné", "pv_doc": "document déposé", "pv_confirm": "Confirmer et créer cette copie", "pv_cancel": "Annuler",
            "pv_already": "Cette copie exacte a déjà été créée : {f}. Confirmer de nouveau rend la même copie.", "pv_fixture": "Le registre d'approbations de ce bureau est un registre FICTIF de démonstration : utilisez la commande de démonstration.",
            "nx": "Que faire ensuite", "nx_template": "télécharger un nouveau classeur au modèle 1 depuis la version actuelle de la thèse (votre fichier couvre d'autres dates et ne peut pas être mis à jour sur place)", "nx_preview": "rouvrez le classeur et appuyez sur Prévisualiser cette copie ; la confirmation est vérifiée contre les fichiers actuels.",
            "nx_output": "déplacez ou renommez le fichier existant du dossier des copies, puis prévisualisez de nouveau ; rien n'a été écrasé.", "nx_notemplate": "cette thèse ne peut pas être exportée vers le modèle de classeur ({why}) ; gardez-la dans le modèle YUCLAW, ou mettez votre classeur à jour à la main à partir de la page de thèse.", "nx_fix": "corrigez les cellules nommées ci-dessus dans votre classeur (ou téléchargez un modèle neuf), enregistrez-le dans le dossier d'entrée et rouvrez-le.",
            "nx_nochange": "rien à mettre à jour : la nouvelle version du dossier ne modifie aucune donnée de votre classeur.", "nx_intake": "Placez un fichier .xlsx ordinaire (ni lien, ni dossier, ni tube) directement dans le dossier workbooks/inbox, d'au plus {n} Mo et sans contenu qui se décompresse au-delà de la limite déclarée, puis rouvrez-le.", "nx_verify": "mettez de côté le fichier qui porte maintenant le nom de la copie et gardez-le comme preuve ; l'approbation et l'enregistrement de la copie sont conservés, et une nouvelle tentative n'écrira pas de seconde copie.", "orig_changed": "Votre original a changé après l'écriture de la copie ; la copie a été faite depuis l'original de sha256 {h}. Vérifiez le fichier avant de vous y fier.", "orig_unobs": "Impossible de confirmer que votre original est inchangé après l'écriture de la copie ({why}) ; la copie a été faite depuis l'original de sha256 {h}.", "nx_other": "rouvrez le classeur ; si le message se répète, gardez le brouillon téléchargé comme preuve.", "nx_orig": "Votre classeur d'origine n'a pas été modifié.",
            "pv_what": "Cette copie", "pv_company": "Société et thèse", "pv_periods": "Périodes", "pv_units": "Devise et unité", "pv_unres": "Encore non résolu — cette copie ne tranche pas ces questions", "pv_tech": "Détails techniques",
            "empty": "vide", "ev_diff": "Écarts de cellules et preuves (zip brouillon)", "ev_pkg": "Dossier du cas pour rejeu hors ligne", "recalc_failed": "Non recalculé : {why}. La copie est écrite et ses données sont vérifiées ; ses résultats de formules ne sont PAS confirmés — ouvrez-la dans un tableur pour la recalculer, ou réessayez plus tard avec `xl-apply --desk … --company … --thesis … --workbook …` (la même approbation renvoie la même copie et la recalcule ; rien de nouveau n'est approuvé).", "norecalc": "Non recalculé ici : LibreOffice n'est pas disponible sur cette machine — ouvrez la copie dans un tableur pour la recalculer.", "recalc_locked": "Non recalculé ici : ce serveur tourne avec le verrou de sortie activé, qui refuse aussi les connexions locales dont LibreOffice a besoin ; LibreOffice n'a donc pas été lancé. La copie est écrite et ses données sont vérifiées ; ses résultats de formules ne sont PAS confirmés — ouvrez-la dans un tableur pour la recalculer, ou recalculez plus tard depuis un serveur démarré sans le verrou.",
            "created": "Copie créée", "file": "Fichier", "orig_loc": "Votre original est inchangé à", "start": "début", "end": "fin", "measure": "mesure", "avail": "disponible", "status": "statut",
            "noappr2": "Aucune copie n'a été confirmée pour cette proposition exacte ({d}). Prévisualisez-la d'abord ; rien n'est écrit avant votre confirmation.",
            "nr_warn": "Totaux NON recalculés : les résultats des formules de cette copie (trésorerie de clôture, marges, TIENT/ÉCHOUE) n’ont été ni recalculés ni vérifiés ; ne vous y fiez pas. Ses données ont été vérifiées par rapport aux modifications approuvées, et votre original est inchangé.", "nr_reason": "Raison : {why}.", "nr_RECALC_UNAVAILABLE": "LibreOffice n’est pas disponible sur cette machine", "nr_RECALC_LOCKED": "ce serveur tourne avec le verrou de sortie activé, qui refuse aussi les connexions locales dont LibreOffice a besoin", "nr_RECALC_FAILED": "le recalcul ne s’est pas terminé", "nr_NOT_RECORDED": "aucun recalcul n’est enregistré pour cette copie (elle a peut-être été écrite par une version antérieure)", "differs_warn": "Recalculé, mais les totaux DIFFÈRENT du moteur YUCLAW : ne vous fiez pas aux totaux de cette copie.", "ver_ok": "Totaux recalculés avec LibreOffice le {d} ; ils concordent avec le moteur YUCLAW pour chaque cellule de clôture et de marge.", "nr_retry": "Relancer le recalcul", "nr_retry_note": "Relancer recalcule cette même copie : aucune nouvelle approbation ni nouvelle copie n’est créée, votre original n’est jamais écrit, et le résultat est enregistré comme une nouvelle entrée (les entrées antérieures sont conservées).", "copy_nr": "Télécharger la copie (totaux NON recalculés)", "copy_diff": "Télécharger la copie (totaux DIFFÉRENTS du moteur)", "ok": "classeur valide au modèle 1", "tpl": "Modèle", "base": "Base", "doc": "Définition du modèle", "copy": "Télécharger la copie", "before": "avant", "after": "après"}}


def s(k, lang):
    return S["fr" if lang == "fr" else "en"][k]


def folders(desk):
    r = desk.root / "workbooks"
    return r / "inbox", r / "approvals", r / "out"


def _safe(name: str) -> str:
    if not re.match(r"^[\w ._-]+\.xlsx$", name or "", re.UNICODE) or "/" in name or ".." in name or name.startswith("."):
        raise DeltaRefusal("DESK", "workbook name not allowed")
    return name


def read_inbox(desk, name: str, *, max_bytes: int | None = None) -> bytes:
    """Read one regular workbook from the desk inbox through pinned directory descriptors.

    No symlink is followed below the configured desk root. Size is bounded before
    parsing and during reading; replacement or mutation during the read refuses.
    The default bound is the legacy workbook contract's (xlupdate.LIMITS); the funding
    return passes its own stricter one. This is an intake boundary, not a claim of
    parser process isolation.
    """
    return read_under(desk, ("workbooks", "inbox"), _safe(name), max_bytes=X.LIMITS["file_bytes"] if max_bytes is None else max_bytes)


def read_under(desk, parts: tuple, name: str, *, max_bytes: int) -> bytes:
    """`name` inside desk.root/<parts...>, every component opened relative to its parent without following a link."""
    if not all(hasattr(os, k) for k in ("O_NOFOLLOW", "O_DIRECTORY")):
        raise DeltaRefusal("WB_INVALID", "safe workbook opening is unavailable")
    fds = []
    try:
        fd = os.open(desk.root, os.O_RDONLY | os.O_DIRECTORY)
        fds.append(fd)
        for part in parts:
            fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            fds.append(fd)
        parent = fd
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        fds.append(fd)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not before.st_mode & 0o444:
            raise DeltaRefusal("WB_INVALID", f"{name} is not a readable regular file (a link, folder or pipe is never opened)")
        if before.st_size > max_bytes:
            raise DeltaRefusal("WB_LIMIT", f"{name} is over the {max_bytes}-byte limit (refused, not truncated)")
        chunks = []; size = 0
        while True:
            chunk = os.read(fd, min(65536, max_bytes + 1 - size))
            if not chunk:
                break
            chunks.append(chunk); size += len(chunk)
            if size > max_bytes:
                raise DeltaRefusal("WB_LIMIT", f"{name} is over the {max_bytes}-byte limit (refused, not truncated)")
        after = os.fstat(fd)
        named = os.stat(name, dir_fd=parent, follow_symlinks=False)
        signature = lambda s: (s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        if signature(before) != signature(after) or signature(after) != signature(named):
            raise DeltaRefusal("WB_STALE", f"{name} changed while being read; open it again")
        return b"".join(chunks)
    except OSError as exc:
        why = {errno.ENOENT: "is not there", errno.ELOOP: "is a link (never followed)", errno.EACCES: "cannot be read (permission)", errno.ENOTDIR: "is under a link or a file, not a folder"}.get(exc.errno, "could not be opened safely")
        raise DeltaRefusal("WB_INVALID", f"{name} {why}") from None
    finally:
        for fd in reversed(fds):
            os.close(fd)


def pair(desk, tkr, tid):
    """(old spec, old case) → (new spec, new case): the current version against the version it corrects or supersedes."""
    st = TV.store_for(desk); cur = st.get(tid); cs = st.case(cur["spec"]["case"]["digest"]); rv = cs.get("revision") or {}
    for vv in range(cur["version"] - 1, 0, -1):
        c = st.get(tid, vv); cc = st.case(c["spec"]["case"]["digest"])
        if (rv.get("corrects_version") and cc.get("version") == rv["corrects_version"]) or (not rv.get("corrects_version") and cc.get("version") != cs.get("version")):
            return (c["spec"], cc), (cur["spec"], cs), cur
    raise DeltaRefusal("DESK", "no earlier case version to compare with")


def sources_for(case) -> list:
    out = []
    for r in (case.get("capital_bridge") or {}).get("rows", []):
        if r.get("source") and (r["source"].get("fact_id") or r["source"].get("url")):     # a row citing a URL without a ledger fact is identified by its URL
            sid = r["source"].get("fact_id") or f'url:{r["source"]["url"]}'
            out.append({"source_id": sid, "url": r["source"].get("url"), "quote": r["source"].get("quote"), "available_at": r["source"].get("available_at"), "slots": ["CAPEX"]})
    for k in ("instruments",):
        for fid in (case.get(k) or {}).get("fact_refs", []):
            out.append({"source_id": fid, "slots": ["INT", "PRIN"]})
    for s_ in case.get("sources", []):                                      # a delivered (watch-import) source has a URL and sha256, not always an SEC accession
        sid = f"sec:{s_['accession']}" if s_.get("accession") else (f"url:{s_['url']}" if s_.get("url") else f"sha256:{s_.get('sha256')}")
        out.append({"source_id": sid, "url": s_.get("url"), "available_at": s_.get("available_at"), "retrieved_at": s_.get("retrieved_at"), "slots": ["CAPEX", "INT", "PRIN", "OC", "DIST"]})
    return out


def build(desk, tkr, tid, name, *, mapping_id: str | None = None):
    inbox, appr_dir, out_dir = folders(desk)
    data = read_inbox(desk, name)                                           # R03-21: bounded, no link followed (was (inbox / name).read_bytes())
    mapping = load_mapping(desk, mapping_id) if mapping_id else None
    try:
        (so, co), (sn, cn), cur = pair(desk, tkr, tid)
    except DeltaRefusal as exc:                                             # no corrected predecessor: say WHY this workbook cannot be updated (R03-10 T7)
        st_ = TV.store_for(desk); r_ = st_.get(tid); sc_ = r_["spec"]; cc_ = st_.case(sc_["case"]["digest"])
        try:
            X.validate(data, sc_, cc_, name)
        except DeltaRefusal as v_exc:
            if "PERIOD" in str(v_exc) and not re.search(r"(?:^|[:;] )ENTITY_MISMATCH", str(v_exc)):          # same company, other period basis; a wrong-company workbook keeps its own refusal
                raise DeltaRefusal("WORKBOOK_PERIOD_IDENTITY", f"{tid} v{r_['version']} (case v{cc_.get('version')}) is on a different period basis than this workbook — a re-based horizon, not a correction, so no cell can be carried over: {v_exc}") from None
            raise
        raise DeltaRefusal("NO_CELL_CHANGE", f"this workbook already matches {tid} v{r_['version']} and no earlier version of {tid} is a correction of it: there is nothing to carry over") from None
    wbv = X.validate(data, so, co, name) if mapping is None else X.validate_mapping(data, so, co, name, mapping)
    rv = cn.get("revision") or {}
    reason = {"en": " ".join(x for x in (rv.get("en"), (rv.get("changes") or {}).get("en")) if x) or cur.get("note", ""), "fr": " ".join(x for x in (rv.get("fr"), (rv.get("changes") or {}).get("fr")) if x) or cur.get("note", "")}
    p = X.propose(wbv, thesis_id=tid, old=(so, co), new=(sn, cn), reason=reason, sources=sources_for(cn))
    return data, wbv, p, X.ApprovalStore(appr_dir, create=False), out_dir, (so, co), (sn, cn)


def refusal_html(exc, desk, tkr, tid, lang) -> str:
    """A refusal states what happened AND the next feasible action; the original workbook is never touched."""
    e = K.esc; txt = str(exc); code = getattr(exc, "code", "")
    shown = K.refusal_line(exc, lang, action=False) if isinstance(exc, DeltaRefusal) else txt     # R03-40 wb: French meaning on a French page (txt stays for the checks below)
    if re.search(r"(?:^|[:;] )ENTITY_MISMATCH", txt):                                            # R03-44 lead (R0344-YM-G2-01): a workbook for another company: a fresh template
        nxt = e(s("nx_fix", lang))                                          # for THIS thesis is no answer to it (build() keeps this refusal too)
    elif "PERIOD_IDENTITY_MISMATCH" in txt or "PERIOD_BASIS_CHANGED" in txt or code in ("PERIOD_BASIS_CHANGED", "WORKBOOK_PERIOD_IDENTITY"):
        try:                                                                # offer a fresh template only when one can be made for this thesis (R03-10)
            template_file(desk, lang, tkr, {"tid": [tid]}); nxt = f'<a href="{e(K.href("/workbook/template", lang, {"company": tkr, "tid": tid}))}">{e(s("nx_template", lang))}</a>'
        except DeltaRefusal as t_exc:
            nxt = e(s("nx_notemplate", lang).format(why=t_exc))
    elif code in ("OWNER_ACTION_STALE", "OWNER_ACTION_EXPIRED", "OWNER_CONFIRMATION_REQUIRED"):
        nxt = e(s("nx_preview", lang))
    elif code == "OUTPUT_EXISTS":
        nxt = e(s("nx_output", lang))
    elif code == "TEMPLATE_INVALID" and ("INPUT_OUTSIDE_INPUTS_SHEET" in txt or "INPUTS_SHEET_MOVED" in txt):
        lbl = "Cartographier le tableau déplacé" if lang == "fr" else "Map the moved table"
        nxt = f'<a href="{e(K.href("/workbook/map", lang, {"company": tkr, "tid": tid}))}">{e(lbl)}</a>'
    elif code in ("TEMPLATE_INVALID", "TEMPLATE_UNKNOWN", "TEMPLATE_CELL_MISSING", "TEMPLATE_CELL_NOT_SINGLE", "WORKBOOK_TYPE", "MACROS_REFUSED", "EXTERNAL_LINKS", "DESK"):
        nxt = e(s("nx_fix", lang))
    elif code == "NO_CELL_CHANGE":
        nxt = e(s("nx_nochange", lang))
    elif code in ("WB_INVALID", "WB_LIMIT", "WORKBOOK_LIMIT"):
        nxt = e(s("nx_intake", lang).format(n=X.LIMITS["file_bytes"] // 1_000_000))
    elif code == "WB_STALE":
        nxt = e(s("nx_preview", lang))
    elif code == "COPY_VERIFY_AFTER_WRITE":
        nxt = e(s("nx_verify", lang))
    else:
        nxt = e(s("nx_other", lang))
    return f'<div class="flash" role="alert" data-refusal="{e(code or "REFUSED")}"><p>{e(shown)}</p><p><strong>{e(s("nx", lang))}</strong>{_frtypo.colon(lang)} {nxt} {e(s("nx_orig", lang))}</p></div>'


def v_workbook(desk, lang, tkr, q, csrf=None, flash=None) -> bytes:
    e = K.esc; tid = q.get("tid", [""])[0] or (TV.theses_for(desk, tkr) or [""])[0]; name = q.get("wb", [""])[0]
    inbox, _a, _o = folders(desk); files = sorted(p.name for p in inbox.glob("*.xlsx")) if inbox.exists() else []
    out = [f'<p class="banner">{e(TV.x("draft", lang))}</p>']
    if flash:
        out.append(flash)
    out.append(f'<section><h2>{e(s("pick", lang))}</h2>')
    if not files:
        out.append(f'<p>{e(s("none", lang).format(d=shown_path(inbox)))}</p>')
    out.append('<ul class="c">' + "".join(f'<li><a href="{e(K.href("/workbook", lang, {"company": tkr, "tid": tid, "wb": f}))}">{e(f)}</a></li>' for f in files) + "</ul></section>")
    if name:
        try:
            data, wbv, p, st, out_dir, (so, co), (sn, cn) = build(desk, tkr, tid, name)
        except DeltaRefusal as exc:
            out.append(refusal_html(exc, desk, tkr, tid, lang))
            return K.shell(lang, f"{tkr} — {s('title', lang)}", "thesis", "".join(out), {"company": tkr}, None)
        unit = TV.unit_label(sn, lang); cons = p["consequence"]
        kind = "change_corr" if str((cn.get("revision") or {}).get("kind", "")).startswith("CORRECTION") else "change"
        out.append(f'<section><h2>{e(s(kind, lang))}</h2><p>{e(p["changes"][0]["reason"]["fr" if lang == "fr" else "en"])}</p>')
        rows = [[e(y), e(TV._n(cons["before"]["closing"].get(y), lang)), e(TV._n(cons["after"]["closing"].get(y), lang))] for y in wbv["periods"]]
        out.append(K.table(f'{s("closing", lang)} ({unit})', [TV.x("year", lang), s("before", lang), s("after", lang)], rows) +
                   f'<p>{e(K.L(cons["condition"], lang))}: {e(TV.x(cons["before"]["status"], lang))} ({e(TV._n(cons["before"]["binding"][1], lang))}) → {e(TV.x(cons["after"]["status"], lang))} ({e(TV._n(cons["after"]["binding"][1], lang))})</p></section>')
        out.append(f'<section><h2>{e(s("check", lang))}</h2><p>{e(s("ok", lang))}{_frtypo.colon(lang)} {e(wbv["entity"])} · {e(wbv["currency"])} · {e(wbv["unit"])} · {e(", ".join(wbv["periods"]))} · macros {e(wbv["macros"])} · external links {e(wbv["external_links"])}</p>'
                   f'<p class="mut">{e(s("base", lang))}{_frtypo.colon(lang)} sha256 {e(wbv["sha256"])} · inputs {e(wbv["inputs_digest"][:16])} · formulas {e(wbv["formula_digest"][:16])}</p>'
                   f'<details><summary>{e(s("doc", lang))}</summary><p>{e(X.TEMPLATE_DOC["fr" if lang == "fr" else "en"])}</p></details></section>')
        lab = {c[0]: K.L(c[2], lang) for c in X.SLOTS}
        prow = [[e(c["cell"]), e(f'{lab.get(c["slot"], c["slot"])} {c["period"] or ""}'), e(TV._n(c["old"], lang)), e(TV._n(c["new"], lang)), e(TV._n(c["delta"], lang)),
                 e(f'{len(c["source"])} ' + ("sources" if lang != "fr" else "sources"))] for c in p["changes"]]
        out.append(f'<section><h2>{e(s("prop", lang))}</h2>' + K.table(f'{s("prop", lang)} ({unit})', [s("cell", lang), s("input", lang), s("old", lang), s("new", lang), TV.x("delta", lang), s("src", lang)], prow, numeric_from=2) +
                   f'<p class="mut">{e(p["note"]["fr" if lang == "fr" else "en"])} · proposal {e(p["proposal_digest"][:16])}</p>'
                   f'<details><summary>{e(s("src", lang))}</summary><ul class="mut">' + "".join(f'<li>{e(x_.get("source_id"))}' + (f' — {e(x_["url"])}' if x_.get("url") else "") + "</li>" for x_ in {json.dumps(y_, sort_keys=True): y_ for c in p["changes"] for y_ in c["source"]}.values()) + "</ul></details>"
                   f'<p><a href="{e(K.href("/workbook/draft", lang, {"company": tkr, "tid": tid, "wb": name}))}">{e(s("dl", lang))}</a></p></section>')
        a = st.current(p)
        out.append(f'<section><h2>{e(s("appr", lang))}</h2>')
        if a is None:
            out.append(f'<p>{e(s("noappr2", lang).format(d=p["proposal_digest"][:16]))}</p>')
            if csrf and not st.fixture:
                out.append(f'<form method="post" action="/workbook/preview?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="company" value="{K.esc_exact(tkr)}">'
                           f'<input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="wb" value="{K.esc_exact(name)}"><button type="submit">{e(s("pv", lang))}</button></form>')
            elif st.fixture:
                out.append(f'<p class="mut">{e(s("pv_fixture", lang))}</p>')
        else:
            out.append(f'<p>{e(s("hasappr", lang).format(a=a["approval_id"], who=a["approver_label"], fict=s("fict", lang) if a["fictional"] else ""))}</p>')
            apps = [r for r in st.applications() if r["approval_id"] == a["approval_id"]]
            done = next((r for r in apps if _copy_ok(r)), None)
            if done is None and apps:                                       # recorded, but the file at the copy's name is not that copy
                out.append(f'<p class="flash" role="alert">COPY_VERIFY_AFTER_WRITE: {e(pathlib.Path(apps[-1]["copy"]).name)} (sha256 {e(apps[-1]["copy_sha256"][:16])}) — {e(s("nx_verify", lang))}</p>')
            elif done is not None:
                stt = X.copy_recalc_status(st, done)                         # R03-50 wb: the copy's recorded recalculation state, every time it is shown
                out.append(f'<p>{e(s("created", lang))}{_frtypo.colon(lang)} <a href="{e(K.href("/workbook/copy", lang, {"company": tkr, "tid": tid, "f": pathlib.Path(done["copy"]).name}))}">{e(pathlib.Path(done["copy"]).name)}</a> (sha256 {e(done["copy_sha256"][:16])})</p>'
                           + status_html(stt, lang, csrf=csrf, tkr=tkr, tid=tid, name=name))
            elif csrf:
                out.append(f'<form method="post" action="/workbook/apply?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="company" value="{K.esc_exact(tkr)}">'
                           f'<input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="wb" value="{K.esc_exact(name)}"><button type="submit">{e(s("apply", lang))}</button></form>')
        out.append(f'<p class="mut">{e(s("orig", lang))}</p></section>')
        d = shown_path(desk.root)                                           # R03-45 lead (LOCAL-PATH-ON-PAGE): no OS user name on the page; ~ expands in a shell
        out.append(f'<details><summary>{e(s("cli", lang))}</summary><pre>python3 -m v9.delta xl-propose --desk {e(d)} --company {e(tkr)} --thesis {e(tid)} --workbook {e(name)} --out draft.zip\n'
                   f'python3 -m v9.delta xl-approve --desk {e(d)} --company {e(tkr)} --thesis {e(tid)} --workbook {e(name)}   # preview: prints the copy and a confirmation code, writes nothing\n'
                   f'python3 -m v9.delta xl-approve --desk {e(d)} --company {e(tkr)} --thesis {e(tid)} --workbook {e(name)} --confirm CODE   # records the approval, writes the copy, recalculates\n'
                   f'python3 -m v9.delta xl-apply --desk {e(d)} --company {e(tkr)} --thesis {e(tid)} --workbook {e(name)}   # retry / re-check: the same copy (refused without a bound, current approval)</pre></details>')
    return K.shell(lang, f"{tkr} — {s('title', lang)}", "thesis", "".join(out), {"company": tkr, "tid": tid}, None)



def shown_path(p) -> str:
    """R03-45 lead (LOCAL-PATH-ON-PAGE, A15.05): a local folder as shown on a page — under the home folder it is written ~/… so the page does
    not carry the operating-system user name; the folder is the same and a shell expands ~ in the shown commands."""
    p = pathlib.Path(p)
    try:
        return "~/" + p.resolve().relative_to(pathlib.Path.home().resolve()).as_posix()
    except ValueError:
        pass
    # R03-48 lead (order s21 "prevent leaked local pathnames"): outside the home folder the absolute path is not shown either (it can name
    # a volume, an account or a mount). The page names the folder from the workspace folder the user started the tool with.
    parts = p.resolve().parts
    for anchor in ("desk", "workspace"):
        if anchor in parts:
            i = len(parts) - 1 - parts[::-1].index(anchor)
            return "WORKSPACE/" + "/".join(parts[i:])
    return "WORKSPACE/" + p.name

def draft(desk, lang, tkr, q):
    data, wbv, p, *_ = build(desk, tkr, q.get("tid", [""])[0], q.get("wb", [""])[0])
    return X.draft_zip(p, lang), "application/zip", f"{pathlib.Path(wbv['filename']).stem}_DRAFT_{p['proposal_digest'][:12]}.zip"


def expected_from_engine(spec, case) -> dict:
    f = X.flows(spec, case); thr = spec["threshold"]
    exp = {f"CLOSE_{y}": f["closing"][y] for y in f["periods"]} | {f"MARGIN_{y}": str(T._num(f["closing"][y], "c") - T._num(thr, "t")) for y in f["periods"]}
    exp["MIN_MARGIN"] = f["binding_margin"]; exp["STATUS"] = "HOLDS" if f["status"] == "HOLDS" else "FAILS"
    return exp


def apply_and_check(desk, tkr, tid, name, *, approval_id=None, workdir=None) -> dict:
    data, wbv, p, st, out_dir, old, (sn, cn) = build(desk, tkr, tid, name)
    cur = TV.store_for(desk).get(tid)["spec"]["case"]["digest"]
    r = X.apply(data, name, p, st, out_dir, spec=old[0], case=old[1], current_case_digest=cur, approval_id=approval_id)
    blob = verified_copy(r, out_dir)
    rc = X.recalc(blob, workdir or (out_dir / "_recalc" / pathlib.Path(r["copy"]).stem))
    cmp_ = X.compare_expected(rc.get("values") or {}, expected_from_engine(sn, cn)) if rc["status"] == "RECALCULATED" else {"status": rc["status"]}
    return r | {"recalc": rc, "check": cmp_, "proposal_digest": p["proposal_digest"]} | _recalc_fields(st, r, rc, cmp_) | _observe_original(desk, name, data)


def _observe_original(desk, name, data) -> dict:
    """The original observed after the write/retry through the same bounded intake (never follows a replaced pathname)."""
    try:
        now = read_inbox(desk, name); after, h_after, why = ("UNCHANGED" if X._sha(now) == X._sha(data) else "CHANGED"), X._sha(now), None
    except DeltaRefusal as exc:
        after, h_after, why = "NOT_OBSERVABLE", None, str(exc)
    return {"original": str(folders(desk)[0] / name), "original_sha256": X._sha(data), "original_after": after, "original_sha256_after": h_after, "original_after_reason": why}


def _recalc_fields(st, r, rc, cmp_) -> dict:
    """R03-50 wb: record this attempt for the copy (new event only when it changes what is known) and state the copy's CURRENT
    recalculation state; values_verified is true only after a recorded recalculation that matches the engine."""
    stt = X.record_recalc(st, r, rc, cmp_)
    return {"recalc_record": {k: stt.get(k) for k in ("schema", "outcome", "reason_code", "values_verified", "at", "events", "recorded", "supersedes")},
            "values_verified": stt["values_verified"], "recalc_notice": {lg: status_text(stt, lg) for lg in ("en", "fr")}}


def status_text(stt: dict, lang: str) -> str:
    """The customer sentence for a copy's recalculation state (no stored code is shown)."""
    if stt.get("values_verified"):
        return s("ver_ok", lang).format(d=(stt.get("at") or "")[:10])
    if stt.get("outcome") == "RECALCULATED_DIFFERS":
        return s("differs_warn", lang)
    k = "nr_" + (stt.get("reason_code") or "NOT_RECORDED")
    return s("nr_warn", lang) + " " + s("nr_reason", lang).format(why=s(k if k in S["en"] else "nr_RECALC_FAILED", lang))


def status_html(stt: dict, lang: str, *, csrf=None, tkr="", tid="", name="") -> str:
    """R03-50 wb: the recalculation state shown beside every link to a written copy; a retry form when the totals are not verified."""
    e = K.esc
    if stt.get("values_verified"):
        return f'<p role="status">{e(status_text(stt, lang))}</p>'
    out = f'<p class="flash" role="alert">{e(status_text(stt, lang))}</p>'
    if csrf:
        out += (f'<form method="post" action="/workbook/apply?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="company" value="{K.esc_exact(tkr)}">'
                f'<input type="hidden" name="tid" value="{K.esc_exact(tid)}"><input type="hidden" name="wb" value="{K.esc_exact(name)}"><button type="submit">{e(s("nr_retry", lang))}</button></form>'
                f'<p class="mut">{e(s("nr_retry_note", lang))}</p>')
    return out


def copy_status_for_path(desk, output: dict) -> dict:
    """R03-50 wb: the recalculation state of the recorded copy an operation wrote (matched by its name and sha256); NOT_RECORDED when none."""
    st = X.ApprovalStore(folders(desk)[1], create=False); name = pathlib.Path(output.get("path") or "").name
    app = next((r for r in reversed(st.applications()) if pathlib.Path(r["copy"]).name == name and (not output.get("sha256") or r["copy_sha256"] == output["sha256"])), None)
    return X.copy_recalc_status(st, app) if app else X.copy_recalc_status(st, {"approval_id": None, "copy_sha256": None})


def copy_link_label(stt: dict, lang: str) -> str:
    return s("copy" if stt.get("values_verified") else ("copy_diff" if stt.get("outcome") == "RECALCULATED_DIFFERS" else "copy_nr"), lang)


def v_apply(desk, lang, form, csrf=None) -> bytes:
    tkr = (form.get("company") or "").upper(); tid = form.get("tid", ""); name = form.get("wb", ""); e = K.esc
    try:
        r = apply_and_check(desk, tkr, tid, name)
        stt = r["recalc_record"]
        msg = (f'<p class="flash" role="status">{e(s("applied", lang))}{_frtypo.colon(lang)} {e(pathlib.Path(r["copy"]).name)} (sha256 {e(r["copy_sha256"][:16])}). '
               f'{e(s("same", lang)) if r["idempotent"] else ""} {e(recalc_text(r, lang))}</p>'
               + ("" if stt["values_verified"] else f'<p class="flash" role="alert">{e(r["recalc_notice"]["fr" if lang == "fr" else "en"])}</p>')
               + f'<p><a href="{e(K.href("/workbook/copy", lang, {"company": tkr, "tid": tid, "f": pathlib.Path(r["copy"]).name}))}">{e(copy_link_label(stt, lang))}</a></p>')
    except DeltaRefusal as exc:
        msg = refusal_html(exc, desk, tkr, tid, lang)
    return v_workbook(desk, lang, tkr, {"tid": [tid], "wb": [name]}, csrf=csrf, flash=msg)


def copy_file(desk, lang, tkr, q):
    f = q.get("f", [""])[0]
    if not re.match(r"^[A-Za-z0-9._ -]+__yuclaw_[0-9a-f]{12}__[A-Za-z0-9._-]+\.xlsx$", f or ""):
        raise DeltaRefusal("DESK", "copy name not allowed")
    return read_under(desk, ("workbooks", "out"), f, max_bytes=X.LIMITS["file_bytes"]), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f   # R03-21: a link in the copies folder is not served


def template_file(desk, lang, tkr, q):
    """A fresh template-1 workbook from the CURRENT (or requested) thesis version — the path when an older workbook was
    built on a different period basis and can no longer be updated by a proposal."""
    st = TV.store_for(desk); tid = q.get("tid", [""])[0]
    if tid not in TV.theses_for(desk, tkr):
        raise DeltaRefusal("DESK", "no such thesis for this company")
    v = q.get("v", [""])[0]; rec = st.get(tid, int(v) if v.isdecimal() else None); spec = rec["spec"]; case = st.case(spec["case"]["digest"])
    f = X.flows(spec, case)
    data = X.make_template(spec, case, f["values"], f["periods"], title=f"YUCLAW template 1 — {tid} v{rec['version']} (case v{case.get('version')})", lang=lang)
    return data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{tid}_v{rec['version']}_template1_{lang}.xlsx"


# ---------------------------------------------------------------- R03-9: preview → confirm → new copy (no password)
def _ledger_for(desk):
    from v9.delta.store import DeltaStore
    p = desk.root.parent / "research" / "ledger"
    try:
        return DeltaStore(p, create=False) if p.exists() else None
    except Exception:                                                     # noqa: BLE001 — status is shown as unknown, never guessed
        return None


def source_statuses(p, ledger) -> list:
    """Each distinct source behind the changed cells: a filing document, or a ledger fact with its review status (draft vs reviewed)."""
    from v9.delta import review as RV
    seen = {}
    for c in p["changes"]:
        for s_ in c["source"]:
            sid = s_.get("source_id") or ""
            if sid in seen:
                seen[sid]["cells"].append(c["cell"]); continue
            kind, status = ("DOCUMENT", None) if not sid.startswith("fact:") else ("FACT", "UNKNOWN")
            if kind == "FACT" and ledger is not None:
                f = ledger.get("Fact", sid)
                status = RV.effective(ledger, f)["status"] if f is not None else "NOT_IN_LEDGER"
            seen[sid] = {"source_id": sid, "kind": kind, "review_status": status, "available_at": s_.get("available_at"), "url": s_.get("url"), "cells": [c["cell"]]}
    return list(seen.values())


def _brk(v, every=None) -> str:
    """Escaped text with break opportunities after / . : _ (paths, fact ids) or every N characters (digests), for narrow screens."""
    t = K.esc(v)
    if every:
        return "<wbr>".join(t[i:i + every] for i in range(0, len(t), every))
    for ch in ("/", ".", ":", "_"):
        t = t.replace(ch, ch + "<wbr>")
    return t


def load_mapping(desk, mapping_id: str) -> dict:
    from v9.delta import research as R
    r = R.ResearchStore(desk.root).get(mapping_id)
    if r["kind"] != "WB_MAPPING":
        raise DeltaRefusal("MAPPING_INVALID", f"{mapping_id} is not a workbook mapping")
    return r["body"]["mapping"]


def copy_preview(desk, tkr, tid, name, ledger=None, mapping_id: str | None = None) -> dict:
    data, wbv, p, st, out_dir, old, new = build(desk, tkr, tid, name, mapping_id=mapping_id)
    aid = X.approval_id_for(p); outn = X.output_name(name, p, aid)
    done = next((r for r in st.applications() if r["approval_id"] == aid and _copy_ok(r)), None)
    return {"payload": X.approval_payload(p, wbv, outn), "proposal": p, "wbv": wbv, "store": st, "original": str(folders(desk)[0] / name), "output": str(out_dir / outn),
            "existing": done, "sources": source_statuses(p, ledger if ledger is not None else _ledger_for(desk)), "case_versions": (old[1].get("version"), new[1].get("version")),
            "fixture": st.fixture, "request": {"company": tkr, "tid": tid, "wb": name} | ({"mapping": mapping_id} if mapping_id else {})}


def _unresolved(desk, tid, lang) -> list:
    """Open questions of the CURRENT thesis version: a workbook copy never decides them."""
    rec = TV.store_for(desk).get(tid); spec = rec["spec"]
    return [{"id": u["id"], "question": K.L(u.get("question") or {"en": u["id"], "fr": u["id"]}, lang), "readings": len(u.get("candidates", [])),
             "href": K.href("/review/workspace", lang, {"matter": f'M:{spec["entity"]}:{u["id"]}'})} for u in spec.get("unknowns", [])]


def v_preview(desk, lang, form, csrf, ledger=None) -> bytes:
    """POST /workbook/preview: the exact copy, as a pending confirmation. Writes nothing to disk."""
    from v9.delta import owner_auth as OA
    tkr = (form.get("company") or "").strip().upper(); tid = form.get("tid", ""); name = form.get("wb", ""); e = K.esc; mapping_id = form.get("mapping") or None
    try:
        cp = copy_preview(desk, tkr, tid, name, ledger, mapping_id)
        if cp["fixture"]:
            raise DeltaRefusal("FIXTURE_STORE", s("pv_fixture", lang))
        pv = OA.ACTIONS.preview(cp["store"].root, "WORKBOOK_APPROVAL", cp["payload"], request=dict(cp["request"], _instance=OA.instance_tag(csrf)))   # bound to this serving instance
    except DeltaRefusal as exc:
        return v_workbook(desk, lang, tkr, {"tid": [tid], "wb": [name]}, csrf=csrf, flash=refusal_html(exc, desk, tkr, tid, lang))
    p = cp["proposal"]; wbv = cp["wbv"]; unit = p["thesis"]["unit"]; cons = p["consequence"]; th = TV.store_for(desk).get(tid)
    o = [f'<h2>{e(s("pv_h", lang))}</h2><p class="banner">{e(s("pv_note", lang))}</p>']
    if cp["existing"]:
        o.append(f'<p class="flash" role="status">{e(s("pv_already", lang).format(f=pathlib.Path(cp["existing"]["copy"]).name))}</p>'
                 + status_html(X.copy_recalc_status(cp["store"], cp["existing"]), lang))      # R03-50 wb: its recalculation state (retry from the workbook page)
    pers = (p.get("period_identity") or {}).get("periods", [])
    o.append(K.table(s("pv_what", lang), ["", ""], [
        [e(s("pv_company", lang)), e(f'{p["thesis"]["entity"]} · {tid} v{th["version"]}')],
        [e(s("pv_case", lang)), e(f'v{cp["case_versions"][0]} → v{cp["case_versions"][1]}')],
        [e(s("pv_periods", lang)), e(" · ".join(f'{r_["key"]} {r_.get("start") or "?"}–{r_.get("end") or "?"}' for r_ in pers))],
        [e(s("pv_units", lang)), e(f'{p["thesis"]["currency"]} · {unit}')],
        [e(s("pv_orig", lang)), _brk(pathlib.Path(cp["original"]).name)],
        [e(s("pv_out", lang)), _brk(pathlib.Path(cp["output"]).name)]], numeric_from=9))
    o.append(K.table(f'{s("prop", lang)} ({unit})', [s("cell", lang), s("input", lang), s("old", lang), s("new", lang), TV.x("delta", lang)],
                     [[e(c["cell"]), e(f'{c["slot"]} {c["period"] or ""}'), e(TV._n(c["old"], lang) if c["old"] is not None else s("empty", lang)), e(TV._n(c["new"], lang)), e(TV._n(c["delta"], lang))] for c in p["changes"]], numeric_from=2))
    o.append(f'<p><strong>{e(s("eff", lang))}</strong>{_frtypo.colon(lang)} {e(K.L(cons["condition"], lang))}: {e(TV.x(cons["before"]["status"], lang))} ({e(TV._n(cons["before"]["binding"][1], lang))}) → {e(TV.x(cons["after"]["status"], lang))} ({e(TV._n(cons["after"]["binding"][1], lang))})</p>')
    un = _unresolved(desk, tid, lang)
    if un:
        o.append(f'<h3>{e(s("pv_unres", lang))}</h3><ul>' + "".join(f'<li><a href="{e(u_["href"])}">{e(u_["question"])}</a></li>' for u_ in un) + "</ul>")
    st_l = lambda r_: s("pv_doc", lang) if r_["kind"] == "DOCUMENT" else (s("pv_draft", lang) if r_["review_status"] in ("PARSER_EXTRACTED", "MODEL_EXTRACTED") else (s("pv_reviewed", lang) + f' ({r_["review_status"]})' if r_["review_status"] not in ("UNKNOWN", "NOT_IN_LEDGER") else r_["review_status"]))
    from v9.delta import source_view as _SV
    src_cell = lambda r_: (f'<a href="{e(_SV.href(lang, r_["url"], sha=_SV.source_hash(desk, r_["source_id"])))}">{_brk(r_["source_id"])}</a>' if r_.get("url") else _brk(r_["source_id"]))
    o.append(K.table(s("pv_srcs", lang), [s("src", lang), s("status", lang), s("avail", lang)], [[src_cell(r_), e(st_l(r_)), e((r_["available_at"] or "—")[:10])] for r_ in cp["sources"]], numeric_from=9))
    o.append(f'<form method="post" action="/workbook/confirm?lang={e(lang)}"><input type="hidden" name="csrf" value="{K.esc_exact(csrf)}"><input type="hidden" name="op" value="{K.esc_exact(pv["op_id"])}">'
             f'<button type="submit">{e(s("pv_confirm", lang))}</button></form><p><a href="{e(K.href("/workbook", lang, {"company": tkr, "tid": tid, "wb": name}))}">{e(s("pv_cancel", lang))}</a> · '
             f'<a href="{e(K.href("/workbook/draft", lang, {"company": tkr, "tid": tid, "wb": name}))}">{e(s("dl", lang))}</a></p>')
    o.append(f'<details><summary>{e(s("pv_tech", lang))}</summary>' + K.table(s("pv_tech", lang), ["", ""], [
        [e(s("pv_orig", lang)), _brk(cp["original"])], ["sha256", _brk(wbv["sha256"], 16)], [e(s("pv_out", lang)), _brk(cp["output"])],
        [e("proposal"), _brk(p["proposal_digest"], 16)], [e("cell diff"), _brk(p["cell_diff_digest"], 16)], [e("formulas"), _brk(wbv["formula_digest"], 16)],
        [e("mapping"), e(", ".join(f"{n}={c}" for n, c in sorted(wbv["cells"].items()) if n in {c_["name"] for c_ in p["changes"]}))],
        [e(s("pv_bind", lang)), e("; ".join(f'{r_["key"]}: {r_.get("start")}..{r_.get("end")} {r_.get("measure")}' for r_ in pers))],
        [e("template"), e(X.TEMPLATE_ID)]], numeric_from=9) + "</details>")
    return K.shell(lang, f"{tkr} — {s('pv_h', lang)}", "thesis", "".join(o), {"company": tkr, "tid": tid}, None)


def confirm_and_write(desk, authority_for, tkr, tid, name, *, approver_label="owner (local confirmation)", workdir=None, mapping_id=None) -> dict:
    """Recompute the payload from the current files, obtain the authority for exactly it (`authority_for(store_root, payload)`),
    then record the approval (once) and write the copy; recalculate and compare with the engine."""
    data, wbv, p, st, out_dir, old, (sn, cn) = build(desk, tkr, tid, name, mapping_id=mapping_id)
    aid = X.approval_id_for(p); payload = X.approval_payload(p, wbv, X.output_name(name, p, aid))
    a = authority_for(st.root, payload)
    cur = TV.store_for(desk).get(tid)["spec"]["case"]["digest"]
    from v9.delta import operations as O
    with O.track(desk.root, "WORKBOOK_RECALCULATION", {"proposal": p["proposal_digest"], "output": payload.get("output")}, label=f"workbook copy {tid}", output={"path": str(out_dir / X.output_name(name, p, aid))}) as t_:
        t_.phase("WRITING"); r = X.confirm_copy(data, name, p, wbv, st, out_dir, spec=old[0], case=old[1], current_case_digest=cur, authority=a, approver_label=approver_label, mapping=wbv.get("mapping"))
        t_.phase("VERIFYING")
        # R03-21: the recorded copy is re-read without following a link; other bytes there are a verification failure of a
        # copy that WAS written and recorded (a retry returns or refuses it, never writes a second one), not a failed copy.
        blob = verified_copy(r, out_dir)
        t_.done({"path": r["copy"], "sha256": X._sha(blob)})                 # operation record unchanged; its page reads the copy's recalculation journal (R03-50 wb)
        t_.phase("RECALCULATING"); rc = X.recalc(blob, workdir or (out_dir / "_recalc" / pathlib.Path(r["copy"]).stem))
        cmp_ = X.compare_expected(rc.get("values") or {}, expected_from_engine(sn, cn)) if rc["status"] == "RECALCULATED" else {"status": rc["status"]}
        rf = _recalc_fields(st, r, rc, cmp_)
    # observe the original through the same bounded intake: never follow a replaced pathname
    return r | {"recalc": rc, "check": cmp_, "proposal_digest": p["proposal_digest"]} | rf | _observe_original(desk, name, data)


def verified_copy(r: dict, out_dir) -> bytes:
    """The recorded copy's bytes, re-read without following a link; other bytes there are a verification failure of a copy that
    WAS written and recorded (a retry returns or refuses it, never writes a second one), not a failed copy."""
    blob = X._read_nofollow(r["copy"]) if pathlib.Path(r["copy"]).parent == pathlib.Path(out_dir) else None
    if blob is None or X._sha(blob) != r["copy_sha256"]:
        raise DeltaRefusal("COPY_VERIFY_AFTER_WRITE", f"the copy {pathlib.Path(r['copy']).name} was written and recorded (sha256 {r['copy_sha256'][:16]}), but the file now at that name "
                           f"{'is not a readable regular file' if blob is None else 'holds other bytes'}; it was not recalculated and no second copy is written")
    return blob


def _copy_ok(r: dict) -> bool:
    b = X._read_nofollow(r["copy"])
    return b is not None and X._sha(b) == r["copy_sha256"]


def recalc_text(r, lang) -> str:
    st = r["check"]["status"]; state = (r.get("recalc") or {}).get("recalc_state")
    if st == "PASS" and state == "RECALCULATED_UNDER_TESTED_RESTRICTION" and ((r.get("recalc") or {}).get("confinement") or {}).get("level") == "CONFINED":
        how = (" (confiné\u00a0: LibreOffice ne pouvait lire que ses propres fichiers d’exécution et n’écrire que dans son propre dossier temporaire, effacé ensuite\u00a0; "
               "sans réseau, aucune connexion locale, aucun nouveau programme\u00a0; vérifié d’abord)" if lang == "fr" else
               " (confined: LibreOffice could read only its own runtime files and write only its own temporary folder, removed afterwards; "
               "no network, no local connection, no new program; verified first)")          # R03-52 xp (XP-RECALC-CONFINED-01)
        return f'{s("recalc", lang)}{how}: {s("expected", lang)}'
    if st == "PASS":
        how = {"RECALCULATED_UNDER_TESTED_RESTRICTION": {"en": " (under network denial: every IP socket refused, verified first)", "fr": " (sans réseau\u00a0: toute connexion IP refusée, vérifié d’abord)"},
               "RECALCULATED_OUTSIDE_NETWORK_DENIAL": {"en": " (no network restriction applied)", "fr": " (aucune restriction réseau appliquée)"}}.get(state, {"en": "", "fr": ""})["fr" if lang == "fr" else "en"]
        return f'{s("recalc", lang)}{how}: {s("expected", lang)}'
    if st == "SKIPPED" and state == "NOT_RECALCULATED_LOCKED":               # R03-49 wp: the outbound lock is on (LibreOffice not started)
        return s("recalc_locked", lang)
    if st == "SKIPPED":
        return s("norecalc", lang)
    if st == "FAILED":                                                       # R03-10: a timeout or crash is not "LibreOffice missing"
        why = (r.get("recalc") or {}).get("reason") or "LibreOffice stopped with an error"
        return s("recalc_failed", lang).format(why=why)
    return f'{s("recalc", lang)}{_frtypo.colon(lang)} {s("mismatch", lang)} ' + json.dumps(r["check"])[:300]


def v_confirm(desk, lang, form, csrf) -> bytes:
    """POST /workbook/confirm: the one write. Only a pending WORKBOOK_APPROVAL preview of this desk can be confirmed here."""
    from v9.delta import owner_auth as OA
    e = K.esc; ws = folders(desk)[1]; pend = OA.ACTIONS.pending(ws, form.get("op", ""))
    if pend is None or pend["operation"] != "WORKBOOK_APPROVAL" or pend["request"].get("_instance") != OA.instance_tag(csrf):
        msg = ("No pending workbook-copy confirmation with this id (expired, restarted, never previewed, or a different kind of decision). Preview the copy again."
               if lang != "fr" else "Aucune confirmation de copie en attente avec cet identifiant (expirée, serveur redémarré, jamais prévisualisée ou autre type de décision). Prévisualisez de nouveau la copie.")
        return 403, K.shell(lang, s("title", lang), "thesis", f'<p class="flash" role="alert">{e(msg)} [OWNER_CONFIRMATION_REQUIRED]</p>', {}, None)
    rq = pend["request"]; tkr, tid, name = rq["company"], rq["tid"], rq["wb"]
    try:
        r = confirm_and_write(desk, lambda root, payload: OA.ACTIONS.confirm(root, form.get("op", ""), payload), tkr, tid, name, mapping_id=rq.get("mapping"))
        stt = r["recalc_record"]
        msg = (f'<p class="flash" role="status">{e(s("created", lang))}{_frtypo.colon(lang)} {e(pathlib.Path(r["copy"]).name)}. {e(s("same", lang)) if r["idempotent"] else ""} {e(recalc_text(r, lang))}</p>'
               + ("" if stt["values_verified"] else f'<p class="flash" role="alert">{e(r["recalc_notice"]["fr" if lang == "fr" else "en"])}</p>')
               + f'<p><a href="{e(K.href("/workbook/copy", lang, {"company": tkr, "tid": tid, "f": pathlib.Path(r["copy"]).name}))}">{e(copy_link_label(stt, lang))}</a> · '
               f'<a href="{e(K.href("/workbook/draft", lang, {"company": tkr, "tid": tid, "wb": name}))}">{e(s("ev_diff", lang))}</a> · '
               f'<a href="{e(K.href("/thesis/export", lang, {"company": tkr, "tid": tid, "kind": "package"}))}">{e(s("ev_pkg", lang))}</a></p>'
               + (f'<p class="mut">{e(s("orig_loc", lang))} {e(r["original"])} (sha256 {e(r["original_sha256_after"][:16])}) · {e(s("pv_out", lang))}{_frtypo.colon(lang)} {e(r["copy"])}</p>' if r["original_after"] == "UNCHANGED" else
                  f'<p class="flash" role="alert">{e(s("orig_changed" if r["original_after"] == "CHANGED" else "orig_unobs", lang).format(h=r["original_sha256"][:16], why=r.get("original_after_reason") or ""))} · {e(s("pv_out", lang))}{_frtypo.colon(lang)} {e(r["copy"])}</p>'))
        return 200, v_workbook(desk, lang, tkr, {"tid": [tid], "wb": [name]}, csrf=csrf, flash=msg)
    except DeltaRefusal as exc:
        return (403 if exc.code == "OWNER_CONFIRMATION_REQUIRED" else 409), v_workbook(desk, lang, tkr, {"tid": [tid], "wb": [name]}, csrf=csrf, flash=refusal_html(exc, desk, tkr, tid, lang))

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(S)
