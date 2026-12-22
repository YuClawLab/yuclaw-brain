"""R03-40 wa (lead order, closes the "refused forever without a backup" limit of R0340-HIST-01): an EXPLICIT, confirmed restart of a history
that surviving records show was lost.

GET  /history/restart?file=<folder/file>   preview: what is lost (the file and every piece of evidence) and what a restart writes; nothing is written.
POST /history/restart/confirm              csrf + the evidence digest shown on the preview + the file name retyped by the customer.

The restart writes ONE new file beside the journal, `<journal>.history-restart-<n>.json` (yuclaw.history-restart/1, declared in contracts.FORMATS),
exclusive create, never overwritten. The journal and the evidence are never deleted, moved or rewritten. Afterwards the store accepts reads and
saves again for the recorded evidence (history_presence._decide) while the journal continues the whole lines it held at the restart;
evidence of further loss refuses again; a put-back original (a record the evidence named is in the file again) always wins and the
acknowledgement is then shown as SUPERSEDED; a journal deleted or replaced after the restart is REPLACED, and the acknowledgement is then
itself evidence of that loss when the journal held saved records at the restart (internal review, question 1). The state is decided by the
recorded bytes and record identities, never by record times (IR40-01). A restart is reported only once it has taken effect: if the store
would still refuse, the acknowledgement just written is removed and the refusal says so. Every HTML page of the workspace shows the restart
(web.py, notice_html). Builds before R03-40 never read the acknowledgement: they read the journal exactly as they did before."""
from __future__ import annotations

import datetime
import json
import os
import pathlib

from v9.delta import history_presence as HP
from v9.delta.contracts import DeltaRefusal

REL = ("theses/theses.jsonl", "review/research.jsonl", "scenarios/scenarios*.jsonl",          # RS-01: the three scenario journals are ONE history
       "notebooks/notebooks.jsonl", "changes/cards.jsonl", "theses/stress/requests.jsonl", "review/drafts.jsonl", "review/scenarios.jsonl", "review/content_decisions.jsonl",
       "review/ops/operations.jsonl", "changes/watch_events.jsonl", "changes/watch_imports.jsonl", "workbooks/approvals/approvals.jsonl", "workbooks/approvals/applications.jsonl",
       "workbooks/approvals/attempts.jsonl", "protection_receipts.jsonl",
       "workbooks/approvals/recalculations.jsonl")                     # R03-50 wb: recalculation events of written copies (xlupdate.RECALC_SCHEMA)


def _labels(desk_root) -> dict:
    root = pathlib.Path(desk_root); return {HP.label(root / r): r for r in REL}


def _path(desk_root, file_label: str) -> pathlib.Path:
    rel = _labels(desk_root).get(file_label or "")
    if rel is None:
        raise DeltaRefusal("HISTORY_RESTART_UNKNOWN", "this is not a saved history of this workspace; nothing was written")
    return pathlib.Path(desk_root) / rel


def _journals(p: pathlib.Path) -> list:
    return HP.family(p)["journals"]


def _read(desk_root, p: pathlib.Path, scenarios=None):
    """The store's own read of this history (it refuses exactly as its pages do)."""
    root = pathlib.Path(desk_root); rel = p.relative_to(root).as_posix()
    if rel == "theses/theses.jsonl":
        from v9.delta import thesis as T
        return T.ThesisStore(root / "theses").records()
    if rel == "review/research.jsonl":
        from v9.delta import research as R
        return R.ResearchStore(root).records()
    if rel.startswith("scenarios/"):                                      # the desk's own store (constructing one creates its folder, so a read
        if scenarios is None:                                             # never builds one here)
            raise DeltaRefusal("HISTORY_RESTART_UNKNOWN", "this is not a saved history of this workspace; nothing was written")
        return scenarios.records()
    HP.check(p)
    return None


def assess(desk_root, file_label: str, scenarios=None) -> dict:
    """{file, path, state: LOST|RESTARTED|SUPERSEDED|REPLACED|INTACT, refusal, history, acknowledgements}. Reads only. The state is the ONE
    decision the store read uses (history_presence.evaluate over the whole history); the store's own read is run too, so that any other
    failure (a damaged line, an unreadable file) is shown as it is."""
    p = _path(desk_root, file_label)
    try:
        _read(desk_root, p, scenarios); exc = None
    except DeltaRefusal as e:
        exc = e
    h = getattr(exc, "history", None) if exc is not None else None
    if exc is not None and not (h and h.get("journal") == file_label):
        raise exc                                                         # another failure (damaged line, another history): shown as it is
    r = HP.evaluate(p); a = r["acknowledgements"]
    if r["evidence"] and r["covered_by"] is None:
        state = "LOST"; h = HP.history_of(r)
        if exc is None:                                                   # cannot differ (the read calls the same decision); never claim otherwise
            exc = DeltaRefusal(r["code"], f"{file_label}: history refused")
    elif any(x["state"] == "RECORDED" for x in a):
        state = "RESTARTED"
    elif any(x["state"] == "SUPERSEDED" for x in a):
        state = "SUPERSEDED"
    elif any(x["state"] == "REPLACED" for x in a):
        state = "REPLACED"
    else:
        state = "INTACT"
    return {"file": file_label, "path": p, "state": state, "refusal": exc, "history": h if state == "LOST" else None, "acknowledgements": a}


def _present(p: pathlib.Path) -> dict:
    return HP.present(p)


def _would_be(file_label: str, p: pathlib.Path, h: dict) -> dict:
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"schema": HP.RESTART_SCHEMA, "journal": file_label, "state_at_restart": h["state"], "evidence": h["evidence_keys"], "evidence_digest": h["evidence_digest"],
            "evidence_described": [{k: e.get(k) for k in ("kind", "file", "bytes", "records")} for e in h["evidence"]], "present_at_restart": _present(p), "restarted_at": now,
            "earlier_records": "UNAVAILABLE", "confirmation": {"method": "CSRF form + file name retyped on this computer", "authenticated": False},
            "note": "The journal and the evidence were not changed. Records saved before this date are unavailable unless the original file is put back."}


def dry_run(desk_root, file_label: str, a: dict, scenarios=None):
    """RS-01..03: the store's own read, with the would-be acknowledgement in memory only. None when it would read; else the refusal it would
    still raise (then no confirm form is offered and nothing is written)."""
    rec = _would_be(file_label, a["path"], a["history"])
    try:
        with HP.dry_run(rec):
            _read(desk_root, a["path"], scenarios)
            r = HP.evaluate(a["path"])
            if r["evidence"] and r["covered_by"] is None:
                raise DeltaRefusal(r["code"], "still refused")
    except DeltaRefusal as exc:
        return exc
    return None


def _impossible(file_label: str, exc) -> DeltaRefusal:
    return DeltaRefusal("HISTORY_RESTART_IMPOSSIBLE", f"{file_label} cannot be restarted here: even with a restart recorded, reading it would still be refused ({exc.code}); "
                        "put the complete file back from a copy or backup instead; nothing was written")


def restart(desk_root, file_label: str, *, typed: str, digest: str, scenarios=None) -> dict:
    """Write the acknowledgement. Refuses (nothing written) unless the history is lost now, the evidence is exactly what the preview showed,
    the customer retyped the file name, and a dry run of the store's own read with the acknowledgement in memory reads (RS-01..03: never
    write-then-remove). FX-06: the whole check-and-write holds an exclusive lock on the journal's folder (flock on the folder itself, so no
    lock file is created): a second confirmation waits, then finds the history RESTARTED and answers ALREADY."""
    import fcntl
    p = _path(desk_root, file_label)
    try:
        dfd = os.open(p.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError:
        return _restart_locked(desk_root, file_label, typed=typed, digest=digest, scenarios=scenarios)     # no folder: nothing to lock, assess refuses
    try:
        fcntl.flock(dfd, fcntl.LOCK_EX)
        return _restart_locked(desk_root, file_label, typed=typed, digest=digest, scenarios=scenarios)
    finally:
        try:
            fcntl.flock(dfd, fcntl.LOCK_UN)
        finally:
            os.close(dfd)


def _restart_locked(desk_root, file_label: str, *, typed: str, digest: str, scenarios=None) -> dict:
    a = assess(desk_root, file_label, scenarios); p = a["path"]
    if a["state"] != "LOST":
        if a["state"] in ("RESTARTED", "SUPERSEDED"):                       # a restart in effect: never a second acknowledgement
            raise DeltaRefusal("HISTORY_RESTART_ALREADY", f"{file_label} was already restarted for this evidence; nothing more was written")
        raise DeltaRefusal("HISTORY_RESTART_NOT_NEEDED", f"{file_label} is not missing any saved record now; nothing was written")
    if (typed or "").strip() != file_label:
        raise DeltaRefusal("HISTORY_RESTART_NAME", f"the file name was not retyped exactly as {file_label}; nothing was written")
    h = a["history"]
    if digest != h["evidence_digest"]:
        raise DeltaRefusal("HISTORY_RESTART_STALE", f"the evidence for {file_label} changed after the preview was opened; open the preview again; nothing was written")
    still = dry_run(desk_root, file_label, a, scenarios)
    if still is not None:
        raise _impossible(file_label, still)
    rec = _would_be(file_label, p, h)
    files = HP.ack_files(p); n = 1 + max([int(f.name.rsplit("-", 1)[1][:-5]) for f in files] or [0])
    f = p.parent / f"{HP.ack_base(p)}.history-restart-{n}.json"; fd = None
    try:
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, (json.dumps(rec, sort_keys=True, ensure_ascii=False, indent=1) + "\n").encode("utf-8")); os.fsync(fd)
    except FileExistsError:
        raise DeltaRefusal("HISTORY_RESTART_ALREADY", f"{file_label}: a restart was being recorded at the same time; open the preview again; nothing more was written") from None
    except OSError:
        if fd is not None:
            try:
                os.close(fd); fd = None; f.unlink()                       # a partial file of this request only (the write itself failed)
            except OSError:
                pass
        raise DeltaRefusal("HISTORY_RESTART_NOT_WRITTEN", f"the restart of {file_label} could not be recorded (the folder cannot be written); nothing was restarted and the history is still refused") from None
    finally:
        if fd is not None:
            os.close(fd)
    try:                                                                  # IR40-01: "recorded" is said only when the store now reads the history
        after = assess(desk_root, file_label, scenarios)["state"]
    except DeltaRefusal:
        after = None
    if after not in ("RESTARTED", "SUPERSEDED"):                          # only if the files changed between the dry run and now (another program):
        raise DeltaRefusal("HISTORY_RESTART_CHANGED", f"the restart of {file_label} was recorded in {f.name}, but the history changed meanwhile and is still refused; "
                           "open the preview again")                       # the acknowledgement stays: it covers exactly what it recorded
    return dict(rec, file=f.name)


def notices(desk_root, scenarios=None) -> list[dict]:
    """Every restart acknowledgement in this workspace with its state (RECORDED, SUPERSEDED, REPLACED; unreadable ones too), from the same
    decision the store read uses. Reads only."""
    root = pathlib.Path(desk_root); out = []
    for rel in REL:
        p = root / rel
        if not HP.ack_files(p):
            continue
        for a in HP.evaluate(p)["acknowledgements"]:
            out.append(dict(a, journal=a.get("journal") or HP.label(p)))
    uniq = {}
    for a in out:
        uniq[(a["journal"], a.get("file"))] = a
    return list(uniq.values())


# ---------------------------------------------------------------- pages
X = {"en": {"title": "Restart a lost history", "lost": "What is lost", "file": "History file", "ev": "What shows it held saved records", "what": "What a restart does",
            "w": ["It writes one new file beside the history: {ack}. It records the file, the evidence above, what is present now and today’s date.",
                  "It does not delete, move or change the history file or any of the evidence.",
                  "Records saved before today in this history stay unavailable. New records can be saved again.",
                  "Every page of this workspace then shows that this history was restarted after a loss, and on which date.",
                  "If you later put the original file back, it replaces the file in use: records saved after the restart are then no longer read (and if other records cite them, the history is refused again). Keep a copy of the file in use before putting the original back.",
                  "If more evidence of lost records appears later, the history is refused again. If the history file is absent now, a later loss of the new file is noticed only when another record or an interrupted-save copy shows it.",
                  "YUCLAW builds before R03-40 do not read this file: they read the history file exactly as they did before (an absent file as an empty history)."],
            "first": "Only if no copy or backup exists. If you have one, put the file back instead and open the page again; nothing needs restarting.",
            "type": "To confirm, type the file name exactly", "go": "Restart this history (earlier records stay unavailable)", "copy_ev": "interrupted-save copy {f} (after {n} bytes of saved records)",
            "ref_ev": "{n} record(s) in {f} refer to records it held", "self_ev": "records in {f} continue {n} scenario version(s) it no longer holds",
            "restart_ev": "the restart acknowledgement {f} records {n} bytes of saved records the file held when it was restarted; the file no longer holds them", "back": "Back to the research desk",
            "head_ev": "the research head {f} records {n} bytes of saved records; the file no longer holds them",
            "marker_ev": "{f}, which binds the {n} bytes of saved records of this history to this workspace, is missing: those records can no longer be shown to be complete. A restart keeps them in the file unchanged and unread, and saves new records after them",
            "INTACT": "Nothing to restart: this history is not missing any saved record now.", "RESTARTED": "This history was restarted on {d}. Records saved before that date are unavailable.",
            "SUPERSEDED": "This history was restarted on {d}. The evidence of that loss is no longer seen (the file grew past it, or the original file was put back); records saved before that date may still be missing.",
            "done": "Restart recorded on {d} in {f}. Nothing else was changed.", "notice_h": "History restarted after a loss",
            "n_rec": "{j} was restarted on {d} after a loss. Records saved before that date are unavailable unless the original file is put back.",
            "n_sup": "{j} was restarted on {d} after a loss. The evidence of that loss is no longer seen (the file grew past it, or the original file was put back); records saved before that date may still be missing.",
            "n_rep": "{j}: the restart of {d} no longer applies: the file no longer holds what it held at that restart (it was deleted or replaced afterwards).",
            "REPLACED": "This history was restarted on {d}, but the file no longer holds what it held then: the restart no longer applies.", "n_bad": "{j}: a restart acknowledgement ({f}) cannot be read; it is not used.",
            "present": "Present now", "absent": "absent", "bytes": "{n} bytes"},
     "fr": {"title": "Reprendre un historique perdu", "lost": "Ce qui est perdu", "file": "Fichier d’historique", "ev": "Ce qui montre qu’il contenait des enregistrements", "what": "Ce que fait la reprise",
            "w": ["Elle écrit un seul nouveau fichier à côté de l’historique : {ack}. Il enregistre le fichier, les preuves ci-dessus, ce qui est présent maintenant et la date du jour.",
                  "Elle ne supprime, ne déplace et ne modifie ni le fichier d’historique ni aucune preuve.",
                  "Les enregistrements faits avant aujourd’hui dans cet historique restent indisponibles. De nouveaux enregistrements sont de nouveau possibles.",
                  "Chaque page de cet espace indique ensuite que cet historique a été repris après une perte, et à quelle date.",
                  "Si vous remettez plus tard le fichier d’origine en place, il remplace le fichier en usage : les enregistrements faits après la reprise ne sont alors plus lus (et si d’autres enregistrements les citent, l’historique est de nouveau refusé). Gardez une copie du fichier en usage avant de remettre l’original.",
                  "Si d’autres preuves d’enregistrements perdus apparaissent plus tard, l’historique est de nouveau refusé. Si le fichier d’historique est absent maintenant, une perte ultérieure du nouveau fichier n’est remarquée que si un autre enregistrement ou une copie d’enregistrement interrompu la montre.",
                  "Les versions de YUCLAW antérieures à R03-40 ne lisent pas ce fichier : elles lisent le fichier d’historique exactement comme avant (un fichier absent comme un historique vide)."],
            "first": "Seulement s’il n’existe aucune copie ni sauvegarde. Si vous en avez une, remettez plutôt le fichier en place et rouvrez la page ; aucune reprise n’est nécessaire.",
            "type": "Pour confirmer, saisissez exactement le nom du fichier", "go": "Reprendre cet historique (les enregistrements antérieurs restent indisponibles)",
            "copy_ev": "copie d’enregistrement interrompu {f} (après {n} octets d’enregistrements)", "ref_ev": "{n} enregistrement(s) de {f} renvoient à des enregistrements qu’il contenait",
            "self_ev": "des enregistrements de {f} prolongent {n} version(s) de scénario qu’il ne contient plus",
            "restart_ev": "l’accusé de reprise {f} indique {n} octets d’enregistrements que le fichier contenait lors de la reprise ; le fichier ne les contient plus", "back": "Retour au bureau de recherche",
            "head_ev": "l’en-tête de recherche {f} indique {n} octets d’enregistrements ; le fichier ne les contient plus",
            "marker_ev": "{f}, qui rattache les {n} octets d’enregistrements de cet historique à cet espace, est absent : ces enregistrements ne peuvent plus être montrés complets. Une reprise les garde dans le fichier, inchangés et non lus, et enregistre les nouveaux à leur suite",
            "INTACT": "Rien à reprendre : il ne manque actuellement aucun enregistrement à cet historique.", "RESTARTED": "Cet historique a été repris le {d}. Les enregistrements antérieurs à cette date sont indisponibles.",
            "SUPERSEDED": "Cet historique a été repris le {d}. La preuve de cette perte n’est plus visible (le fichier l’a dépassée, ou le fichier d’origine a été remis en place) ; des enregistrements antérieurs à cette date peuvent encore manquer.",
            "done": "Reprise enregistrée le {d} dans {f}. Rien d’autre n’a été modifié.", "notice_h": "Historique repris après une perte",
            "n_rec": "{j} a été repris le {d} après une perte. Les enregistrements antérieurs à cette date sont indisponibles, sauf si le fichier d’origine est remis en place.",
            "n_sup": "{j} a été repris le {d} après une perte. La preuve de cette perte n’est plus visible (le fichier l’a dépassée, ou le fichier d’origine a été remis en place) ; des enregistrements antérieurs à cette date peuvent encore manquer.",
            "n_rep": "{j} : la reprise du {d} ne s’applique plus : le fichier ne contient plus ce qu’il contenait lors de cette reprise (il a été supprimé ou remplacé ensuite).",
            "REPLACED": "Cet historique a été repris le {d}, mais le fichier ne contient plus ce qu’il contenait alors : la reprise ne s’applique plus.", "n_bad": "{j} : un accusé de reprise ({f}) ne peut pas être lu ; il n’est pas utilisé.",
            "present": "Présent maintenant", "absent": "absent", "bytes": "{n} octets"}}


def _x(k, lang):
    return X["fr" if lang == "fr" else "en"][k]


# R03-52 xr: what notices a LATER loss differs by history kind. The research history (research-record/2) also has its head, which every
# save rewrites with the bytes saved, so the general sentence ("noticed only when another record or an interrupted-save copy shows it")
# understated it there. The sentence is chosen per history; the other histories keep theirs unchanged.
LATER_LOSS = {"en": {"review/research.jsonl": "If more evidence of lost records appears later, the history is refused again. For this research history, a later loss of records saved after the restart is also noticed from review/research.head.json, which every save rewrites with the bytes saved; until the first save after the restart, a loss is noticed only when another record or an interrupted-save copy shows it."},
              "fr": {"review/research.jsonl": "Si d’autres preuves d’enregistrements perdus apparaissent plus tard, l’historique est de nouveau refusé. Pour cet historique de recherche, une perte ultérieure des enregistrements faits après la reprise est aussi remarquée grâce à review/research.head.json, que chaque enregistrement réécrit avec les octets enregistrés\u00a0; jusqu’au premier enregistrement après la reprise, une perte n’est remarquée que si un autre enregistrement ou une copie d’enregistrement interrompu la montre."}}


def effects(file_label: str, lang: str) -> list:
    """What a restart does, as listed on the preview, for this history (R03-52 xr: the later-loss sentence per history kind)."""
    w = list(_x("w", lang)); alt = LATER_LOSS["fr" if lang == "fr" else "en"].get(file_label)
    if alt:
        w = [alt if x.startswith(("If more evidence of lost records", "Si d’autres preuves d’enregistrements perdus")) else x for x in w]
    return w


def _ev_text(e, lang):
    if e["kind"] == "INTERRUPTED_COPY":
        return _x("copy_ev", lang).format(f=e["file"], n=e["bytes"])
    if e["kind"] == "SELF":
        return _x("self_ev", lang).format(f=e["file"], n=e["records"])
    if e["kind"] == "MARKER":                                             # R03-52 xr: a lost research.head.json / research.identity.json
        return _x("marker_ev", lang).format(f=e["file"], n=e["bytes"])
    if e["kind"] == "HEAD":                                               # R03-52 xr: the research head (research-record/2)
        return _x("head_ev", lang).format(f=e["file"], n=e["bytes"])
    if e["kind"] == "RESTART":                                            # FX-01: the second-loss evidence (question 1)
        return _x("restart_ev", lang).format(f=e["file"], n=e["bytes"])
    return _x("ref_ev", lang).format(f=e["file"], n=e["records"])


def notice_html(desk_root, lang, scenarios=None) -> str:
    """The workspace-wide notice (EN/FR) for every restart acknowledgement; empty when there is none."""
    from v9.delta.desk import esc
    ns = notices(desk_root, scenarios)
    if not ns:
        return ""
    li = []
    for a in ns:
        d = (a.get("restarted_at") or "")[:10]
        k = {"RECORDED": "n_rec", "SUPERSEDED": "n_sup", "REPLACED": "n_rep"}.get(a["state"], "n_bad")
        li.append(f'<li data-restart-state="{esc(a["state"])}">{esc(_x(k, lang).format(j=a["journal"], d=d, f=a.get("file", "")))}</li>')
    return f'<section class="banner" role="note" data-history-restart="{len(ns)}"><b>{esc(_x("notice_h", lang))}</b><ul>{"".join(li)}</ul></section>'


def v_restart(d, lang, q, csrf) -> bytes:
    from v9.delta import desk as K
    f = (q.get("file") or [""])[0] if isinstance(q.get("file"), list) else (q.get("file") or "")
    back = f'<p><a href="{K.esc(K.href("/desk", lang, {}))}">{K.esc(_x("back", lang))}</a></p>'
    try:
        a = assess(d.root, f, d.store)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, _x("title", lang), "desk", K.refusal_html(exc, lang, ("/desk", _x("back", lang)))), exc)
    c = " :" if lang == "fr" else ":"
    out = [f'<section data-restart-preview="{K.esc(a["state"])}"><p><b>{K.esc(_x("file", lang))}{c}</b> <code>{K.esc(f)}</code></p>']
    if a["state"] != "LOST":
        want = {"RESTARTED": "RECORDED"}.get(a["state"], a["state"])
        ack = next((x for x in reversed(a["acknowledgements"]) if x["state"] == want), None)
        key = a["state"]
        out.append(f'<p>{K.esc(_x(key, lang).format(d=((ack or {}).get("restarted_at") or "")[:10]))}</p></section>{back}')
        return K.shell(lang, _x("title", lang), "desk", "".join(out))
    h = a["history"]; p = a["path"]
    still = dry_run(d.root, f, a, d.store)
    if still is not None:                                                 # RS-01..03: no confirm form for a restart that could not take effect
        exc = _impossible(f, still)
        return K.refused(K.shell(lang, _x("title", lang), "desk", K.refusal_html(exc, lang, ("/desk", _x("back", lang)))), exc)
    out.append(f'<h2>{K.esc(_x("lost", lang))}</h2><p>{K.esc(K.refusal_parts(a["refusal"], lang)["text"])}</p>')
    out.append(f'<h3>{K.esc(_x("ev", lang))}</h3><ul>' + "".join(f"<li>{K.esc(_ev_text(e, lang))}</li>" for e in h["evidence"]) + "</ul>")
    pr = _present(p)
    if "journals" not in pr:
        out.append(f'<p><b>{K.esc(_x("present", lang))}{c}</b> ' + (K.esc(_x("bytes", lang).format(n=pr["bytes"])) if pr["exists"] else K.esc(_x("absent", lang))) + "</p>")
    n = 1 + len(HP.ack_files(p)); ack = f"{HP.ack_base(p)}.history-restart-{n}.json"
    out.append(f'<h3>{K.esc(_x("what", lang))}</h3><p class="una">{K.esc(_x("first", lang))}</p><ul>' + "".join(f"<li>{K.esc(x.format(ack=ack))}</li>" for x in effects(f, lang)) + "</ul>")
    out.append(f'<form method="post" action="{K.esc(K.href("/history/restart/confirm", lang, {}))}"><input type="hidden" name="csrf" value="{K.esc(csrf)}">'
               f'<input type="hidden" name="file" value="{K.esc(f)}"><input type="hidden" name="digest" value="{K.esc(h["evidence_digest"])}"><input type="hidden" name="lang" value="{K.esc(lang)}">'
               f'<label>{K.esc(_x("type", lang))}{c} <code>{K.esc(f)}</code><input name="typed" autocomplete="off" spellcheck="false"></label>'
               f'<button>{K.esc(_x("go", lang))}</button></form></section>{back}')
    return K.shell(lang, _x("title", lang), "desk", "".join(out))


def post(d, form, lang) -> bytes:
    from v9.delta import desk as K
    try:
        rec = restart(d.root, form.get("file", ""), typed=form.get("typed", ""), digest=form.get("digest", ""), scenarios=d.store)
    except DeltaRefusal as exc:
        return K.refused(K.shell(lang, _x("title", lang), "desk", K.refusal_html(exc, lang, ("/history/restart", _x("title", lang), {"file": form.get("file", "")}))), exc)
    body = (f'<section data-restart-done="{K.esc(rec["file"])}"><p role="status">{K.esc(_x("done", lang).format(d=rec["restarted_at"][:10], f=rec["file"]))}</p>'
            f'<p>{K.esc(_x("RESTARTED", lang).format(d=rec["restarted_at"][:10]))}</p></section><p><a href="{K.esc(K.href("/desk", lang, {}))}">{K.esc(_x("back", lang))}</a></p>')
    return K.shell(lang, _x("title", lang), "desk", body)
