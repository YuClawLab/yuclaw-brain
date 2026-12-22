"""Publication evidence of one exact document (V10 R03-40 wd, order item 6; R0339-LIM-05).

Source pages showed only the first recorded publication time while the historical-cutoff rule checks all of them. This module lists every
recorded observation about one document's dates, each labelled as what it is, and never merges, reorders into one value or rewrites them:

  publication   every publication entry the source index holds for these exact bytes, in recorded order, with its status (an OBSERVED
                time, or UNKNOWN), the source record that states it (id and version: a later version is a correction recorded beside the
                earlier one, which stays shown), and — when this workspace's research ledger holds that record — who recorded it and when
  retrieval     every retrieval event (when YUCLAW fetched the bytes, and which log says so). Never a publication time.
  supersession  later source records that state they supersede this one (they concern other bytes; listed, not used by the rule)
  rule          which recorded times the historical-cutoff rule uses for this document and, at a cutoff, the state each gives and the
                decision. The decision and its basis are srcrev.document_identity()'s own output (srcrev._decide), never recomputed here.

Read-only: nothing is written, fetched or repaired. All recorded text is escaped data."""
from __future__ import annotations

import datetime
import pathlib

from v9.delta import desk as K, srcindex as SI
from v9.delta.contracts import DeltaRefusal

e = K.esc

W = {"en": {"pub_h": "Recorded publication times", "ret_h": "Retrievals (when the file was fetched; never a publication time)", "rule_h": "Historical-cutoff rule for this document",
            "none": "No publication time is recorded for these exact bytes: the publication date is unknown.", "unknown": "unknown (the record states no publication time)",
            "OBSERVED": "recorded publication time", "UNKNOWN": "publication time unknown", "by": "stated by source record {sid}, version {v}",
            "later": "a later version of that source record (a correction or amendment recorded beside the earlier version, which is still shown)",
            "led_yes": "entered in this workspace’s research ledger by {actor} at {at}", "led_obs": "source observed (retrieved) at {t} — not a publication time",
            "led_no": "not found in this workspace’s research ledger: when this observation was recorded is not kept",
            "led_bad": "this workspace’s research ledger cannot be read: when this observation was recorded is not shown",
            "asof": "ledger availability date {t} (not used by this rule)", "used": "used by the cutoff rule", "notused": "not used by the cutoff rule",
            "supersedes": "this record states that it supersedes source record {sid}",
            "conflict": "The recorded publication times of this document differ ({n}). Each is shown as recorded; none is chosen or merged.",
            "sup_by": "Source record {sid} (version {v}, entered {at}) states that it supersedes this document’s record{pub}. It is a separate record; the rule for these bytes does not use it.",
            "sup_pub": " and states publication {t}", "ret_by_log": "recorded by fetch log {n}", "ret_unindexed": " (this document is not in the source index yet; the bytes were checked against the digest the fetch log records)", "ret_by_led": "recorded by research ledger record {sid}, version {v}", "recon": "reconstructed log entry",
            "ret_none": "No retrieval is recorded.", "ret_before": "A retrieval is recorded before the earliest recorded publication time. The rule still uses the publication time, never the retrieval time.",
            "uses": "Date the rule uses", "uses_none": "none (no publication time is recorded; the retrieval time is never used)",
            "uses_req": "the publication time stated in this revision request", "at_cut": "At the research cutoff {c} (end of day, UTC)", "nocut": "No research cutoff is applied on this page.",
            "result": "Result", "AVAILABLE": "available", "UNAVAILABLE": "not available", "UNKNOWN_S": "not shown to be available (unknown)",
            "why_av1": "the recorded publication is on or before the cutoff.", "why_avn": "every recorded publication time is on or before the cutoff.",
            "why_un1": "the recorded publication is after the cutoff.", "why_unn": "every recorded publication time is after the cutoff.",
            "why_none": "no publication time is recorded, and the retrieval time is never availability.",
            "why_overlap": "the recorded time has no time zone or clock precision, so it may fall on either side of the cutoff.",
            "why_conflict": "the recorded publication times disagree about the cutoff; none is chosen.",
            "why_unread": "the recorded text is not a date or time the rule can read.",
            "req": "This revision request states the new document’s publication itself; that stated time decided, not the recorded ones listed above.",
            "dec_h": "Saving at this cutoff", "ALLOWED": "allowed: the new document is available at the cutoff", "REFUSED": "refused",
            "assoc": "Publication stated by the replacement association", "assoc_none": "none stated (its pinned document decides)",
            "period": "Event or period date of the cited values (what the value is about; not a publication time; not used by the cutoff rule)",
            "per_head": "column heading as written", "per_read": "read as", "fetch_av": "Availability time noted in the fetch log (not a publication record; not used by the cutoff rule)",
            "check": "Check at a research cutoff", "go": "Check (nothing is saved)", "cutoff": "Research cutoff (date, UTC end of day)",
            "saved_h": "Availability recorded when this proposal was saved", "saved_new": "new document", "saved_old": "document cited before", "saved_assoc": "replacement association",
            "evid": "publication evidence", "differ": "recorded times differ", "pub_label": "published:", "same_instant": "the same instant as another recorded time, written differently (not a conflict)", "per_unmatched": "a column of the same row in the new document; the cited cell was not located there, so it is not matched to the cited column"},
     "fr": {"pub_h": "Dates de publication enregistrées", "ret_h": "Récupérations (moment où le fichier a été téléchargé ; jamais une date de publication)", "rule_h": "Règle de date limite historique pour ce document",
            "none": "Aucune date de publication n’est enregistrée pour ces octets exacts : la date de publication est inconnue.", "unknown": "inconnue (l’enregistrement n’indique aucune date de publication)",
            "OBSERVED": "date de publication enregistrée", "UNKNOWN": "date de publication inconnue", "by": "indiquée par l’enregistrement source {sid}, version {v}",
            "later": "une version ultérieure de cet enregistrement source (une correction ou modification enregistrée à côté de la version antérieure, qui reste affichée)",
            "led_yes": "inscrite dans le registre de recherche de cet espace par {actor} le {at}", "led_obs": "source observée (récupérée) le {t} — ce n’est pas une date de publication",
            "led_no": "absente du registre de recherche de cet espace : le moment où cette observation a été enregistrée n’est pas conservé",
            "led_bad": "le registre de recherche de cet espace est illisible : le moment où cette observation a été enregistrée n’est pas affiché",
            "asof": "date de disponibilité du registre {t} (non utilisée par cette règle)", "used": "utilisée par la règle de date limite", "notused": "non utilisée par la règle de date limite",
            "supersedes": "cet enregistrement indique qu’il remplace l’enregistrement source {sid}",
            "conflict": "Les dates de publication enregistrées de ce document diffèrent ({n}). Chacune est affichée telle qu’enregistrée ; aucune n’est choisie ni fusionnée.",
            "sup_by": "L’enregistrement source {sid} (version {v}, inscrit le {at}) indique qu’il remplace l’enregistrement de ce document{pub}. C’est un enregistrement distinct ; la règle pour ces octets ne l’utilise pas.",
            "sup_pub": " et indique la publication {t}", "ret_by_log": "enregistrée par le journal de récupération {n}", "ret_unindexed": " (ce document n’est pas encore dans l’index des sources\u00a0; les octets ont été vérifiés avec l’empreinte que le journal de récupération enregistre)", "ret_by_led": "enregistrée par l’enregistrement du registre {sid}, version {v}", "recon": "entrée de journal reconstituée",
            "ret_none": "Aucune récupération n’est enregistrée.", "ret_before": "Une récupération est enregistrée avant la plus ancienne date de publication enregistrée. La règle utilise toujours la date de publication, jamais la date de récupération.",
            "uses": "Date utilisée par la règle", "uses_none": "aucune (aucune date de publication n’est enregistrée ; la date de récupération n’est jamais utilisée)",
            "uses_req": "la date de publication indiquée dans cette demande de révision", "at_cut": "À la date limite de recherche {c} (fin de journée, UTC)", "nocut": "Aucune date limite de recherche n’est appliquée sur cette page.",
            "result": "Résultat", "AVAILABLE": "disponible", "UNAVAILABLE": "non disponible", "UNKNOWN_S": "disponibilité non démontrée (inconnue)",
            "why_av1": "la publication enregistrée est antérieure ou égale à la date limite.", "why_avn": "toutes les dates de publication enregistrées sont antérieures ou égales à la date limite.",
            "why_un1": "la publication enregistrée est postérieure à la date limite.", "why_unn": "toutes les dates de publication enregistrées sont postérieures à la date limite.",
            "why_none": "aucune date de publication n’est enregistrée, et la date de récupération n’est jamais une disponibilité.",
            "why_overlap": "la date enregistrée n’indique ni fuseau horaire ni précision horaire : elle peut tomber d’un côté ou de l’autre de la date limite.",
            "why_conflict": "les dates de publication enregistrées ne concordent pas par rapport à la date limite ; aucune n’est choisie.",
            "why_unread": "le texte enregistré n’est pas une date ou une heure que la règle peut lire.",
            "req": "Cette demande de révision indique elle-même la publication du nouveau document ; c’est cette date indiquée qui décide, pas les dates enregistrées listées ci-dessus.",
            "dec_h": "Enregistrement à cette date limite", "ALLOWED": "autorisé : le nouveau document est disponible à la date limite", "REFUSED": "refusé",
            "assoc": "Publication indiquée par l’association de remplacement", "assoc_none": "aucune (son document épinglé décide)",
            "period": "Date d’événement ou de période des valeurs citées (ce sur quoi porte la valeur ; ce n’est pas une date de publication ; non utilisée par la règle de date limite)",
            "per_head": "intitulé de colonne tel qu’écrit", "per_read": "lu comme", "fetch_av": "Date de disponibilité notée dans le journal de récupération (ce n’est pas un enregistrement de publication ; non utilisée par la règle de date limite)",
            "check": "Vérifier à une date limite de recherche", "go": "Vérifier (rien n’est enregistré)", "cutoff": "Date limite de recherche (date, fin de journée UTC)",
            "saved_h": "Disponibilité enregistrée avec cette proposition", "saved_new": "nouveau document", "saved_old": "document cité auparavant", "saved_assoc": "association de remplacement",
            "evid": "preuves de publication", "differ": "dates enregistrées divergentes", "pub_label": "publication\u00a0:", "same_instant": "le même instant qu’une autre date enregistrée, écrit autrement (ce n’est pas un conflit)", "per_unmatched": "une colonne de la même ligne dans le nouveau document\u00a0; la cellule citée n’y a pas été localisée, elle n’est donc pas associée à la colonne citée"}}


def colon(lang) -> str:
    return "\u00a0: " if lang == "fr" else ": "


def w(k, lang, **kw):
    s = W["fr" if lang == "fr" else "en"][k]
    return s.format(**kw) if kw else s


def _instant(t):
    try:
        return datetime.datetime.fromisoformat(str(t).replace("Z", "+00:00")).astimezone(datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def unindexed_fetch_events(desk_root, sha: str) -> list:
    """R03-52 xk (XK-FN50-RETRIEVAL-01): the retrievals that the archive's own fetch logs record for exactly these bytes, for a document the
    derived source index does not hold yet (a delivery after the index was built). Only the fetch logs one level below the index's default
    roots (the layout of the archive and of a watch delivery); a log entry counts only when its file stays inside that root, is a regular file
    within the index's size limit and its bytes hash to `sha`. Read-only; nothing is indexed, copied or rewritten."""
    import hashlib
    run = pathlib.Path(desk_root).resolve().parent; out = []
    for r in SI.DEFAULT_ROOTS:
        base = (run / r).resolve()
        if not base.is_dir() or (run not in base.parents and base != run):
            continue
        for log in sorted(base.glob("*/FETCH.json")) + sorted(base.glob("*/SEC_FETCH.json")):
            for x in SI.log_entries(log):
                if x.get("sha256") != sha or not x.get("name"):
                    continue
                f = (log.parent / x["name"])
                try:
                    f = f.resolve(); f.relative_to(base)
                    if f.is_symlink() or not f.is_file() or f.stat().st_size > SI.MAX_FILE_BYTES or hashlib.sha256(f.read_bytes()).hexdigest() != sha:
                        continue
                except (OSError, ValueError):
                    continue
                ev = {"url": x["url"], "retrieved_at": x.get("retrieved_at"), "log": str(log.relative_to(run)), "reconstructed": bool(x.get("reconstructed")), "unindexed": True}
                if ev not in out:
                    out.append(ev)
    return out


def evidence(desk, sha: str) -> dict:
    """Every recorded date observation of the exact bytes `sha` (read-only). The rule inputs are srcrev.rule_times() of the same entries."""
    from v9.delta import srcrev as SR
    idx = SI.load(desk.root) or {"documents": {}}; dd = (idx.get("documents") or {}).get(sha) or {}
    led = SI.ledger_source_events(SI.ledger_file_for(desk.root)); pubs = dd.get("publication") or []
    obs, sids = [], set()
    for i, p in enumerate(pubs):                                                    # recorded order; nothing dropped, merged or rewritten
        sid = p.get("source_id"); v = int(p.get("version") or 1); sids.add(sid)
        le = led["events"].get((sid, v))
        le = le if le and le.get("sha256") in (None, sha) else None
        obs.append({"n": i + 1, "text": p.get("published_at"), "status": p.get("published_at_status") or "UNKNOWN", "used_by_rule": SR.counts_for_rule(p),
                    "source_id": sid, "version": v, "later_version": v > 1, "title": p.get("title"), "form": p.get("form"), "issuer": p.get("issuer"), "accession": p.get("accession"),
                    "available_as_of": p.get("available_as_of"), "ledger": ({k: le.get(k) for k in ("recorded_at", "actor", "observed_at", "supersedes", "seq")} if le else None)})
    sup = sorted(({"source_id": s_, "version": v_, "recorded_at": le.get("recorded_at"), "published_at": le.get("published_at"), "supersedes": le.get("supersedes")}
                  for (s_, v_), le in led["events"].items() if le.get("supersedes") in sids and s_ not in sids), key=lambda x: (str(x["recorded_at"]), x["source_id"], x["version"]))
    rets = []
    evs = dd.get("events") or ([] if dd else unindexed_fetch_events(desk.root, sha))   # R03-52 xk (XK-FN50-RETRIEVAL-01)
    for ev in sorted(evs, key=lambda x: (str(x.get("retrieved_at")), str(x.get("url")), str(x.get("log")))):
        log = str(ev.get("log") or "")
        if log.startswith("ledger:"):
            s_, _, v_ = log[len("ledger:"):].rpartition("#v"); by = {"kind": "LEDGER", "source_id": s_, "version": v_}
        elif ev.get("unindexed"):
            by = {"kind": "FETCH_LOG_UNINDEXED", "name": pathlib.PurePosixPath(log).name or log}
        else:
            by = {"kind": "FETCH_LOG", "name": pathlib.PurePosixPath(log).name or log}
        rets.append({"url": ev.get("url"), "retrieved_at": ev.get("retrieved_at"), "by": by, "reconstructed": bool(ev.get("reconstructed"))})
    times = SR.rule_times(pubs); groups = SR.instant_groups(times); lows = []
    for t in times:
        try:
            iv = SR._interval(SR._publication_of(t))
        except (ValueError, DeltaRefusal):
            iv = None
        if iv:
            lows.append(iv[0])
    early = min(lows) if lows else None
    before = bool(early) and any((_instant(r_["retrieved_at"]) or early) < early for r_ in rets if r_.get("retrieved_at"))
    return {"sha256": sha, "indexed": bool(dd), "observations": obs, "rule_times": times, "conflict": len(groups) > 1, "instant_groups": groups, "retrievals": rets,
            "retrieval_before_publication": before, "superseded_by": sup, "ledger_state": led["state"]}


def publications_html(lang, ev) -> str:
    """Every recorded publication observation with its provenance; a conflict is stated, never collapsed."""
    items = []
    for o in ev["observations"]:
        txt = o["text"] if o["text"] else w("unknown", lang)
        bits = [w("OBSERVED" if o["status"] == "OBSERVED" and o["text"] else "UNKNOWN", lang), w("by", lang, sid=o["source_id"] or "—", v=o["version"])]
        if o["later_version"]:
            bits.append(w("later", lang))
        le = o["ledger"]
        if le:
            bits.append(w("led_yes", lang, actor=le.get("actor") or "—", at=le.get("recorded_at") or "—"))
            if le.get("observed_at"):
                bits.append(w("led_obs", lang, t=le["observed_at"]))
            if le.get("supersedes"):
                bits.append(w("supersedes", lang, sid=le["supersedes"]))
        else:
            bits.append(w("led_bad" if ev["ledger_state"] == "UNREADABLE" else "led_no", lang))
        if o.get("available_as_of"):
            bits.append(w("asof", lang, t=o["available_as_of"]))
        bits.append(w("used" if o["used_by_rule"] else "notused", lang))
        same = any(len(g) > 1 and o["text"] in g for g in ev.get("instant_groups") or [])
        if same:
            bits.append(w("same_instant", lang))
        items.append(f'<li data-pub-same-instant="{int(same)}" data-pub-obs="{e(o["text"] or "")}" data-pub-status="{e(o["status"])}" data-pub-source="{e(str(o["source_id"]))}#v{o["version"]}" data-pub-role="{"LATER_VERSION" if o["later_version"] else "FIRST_VERSION"}"'
                     f' data-pub-used="{int(o["used_by_rule"])}"><strong><time>{e(txt)}</time></strong>' + (f' — <span lang="en">{e(o["title"])}</span>' if o.get("title") else "") + " — " + e(" · ".join(bits)) + "</li>")
    if not items:
        items.append(f'<li data-pub-obs="" data-pub-status="NOT_RECORDED">{e(w("none", lang))}</li>')
    out = [f'<section data-pub-evidence="{e(ev["sha256"])}"><h3>{e(w("pub_h", lang))}</h3><ul class=c>{"".join(items)}</ul>']
    if ev["conflict"]:
        out.append(f'<p class="flash" role="status" data-pub-conflict="1">{e(w("conflict", lang, n=len(ev["instant_groups"])))}</p>')
    for s_ in ev["superseded_by"]:
        out.append(f'<p data-superseded-by="{e(str(s_["source_id"]))}">{e(w("sup_by", lang, sid=s_["source_id"], v=s_["version"], at=s_.get("recorded_at") or "—", pub=w("sup_pub", lang, t=s_["published_at"]) if s_.get("published_at") else ""))}</p>')
    return "".join(out) + "</section>"


def retrievals_html(lang, ev) -> str:
    items = []
    for r_ in ev["retrievals"]:
        by = r_["by"]; who = w("ret_by_led", lang, sid=by["source_id"], v=by["version"]) if by["kind"] == "LEDGER" else w("ret_by_log", lang, n=by["name"])
        if by["kind"] == "FETCH_LOG_UNINDEXED":                                     # R03-52 xk (XK-FN50-RETRIEVAL-01)
            who += w("ret_unindexed", lang)
        items.append(f'<li data-retrieval="{e(str(r_.get("retrieved_at") or ""))}"><time>{e(str(r_.get("retrieved_at") or "—"))}</time> — {e(r_.get("url") or "—")} — {e(who)}' + (f' ({e(w("recon", lang))})' if r_["reconstructed"] else "") + "</li>")
    body = f'<ul class=c>{"".join(items)}</ul>' if items else f'<p>{e(w("ret_none", lang))}</p>'
    flag = f'<p class="mut" data-retrieval-before-publication="1">{e(w("ret_before", lang))}</p>' if ev["retrieval_before_publication"] else ""
    return f'<section data-retrievals="{len(items)}"><h3>{e(w("ret_h", lang))}</h3>{body}{flag}</section>'


def _why(basis, lang) -> str:
    st = basis["state"]; n = len(basis["times"])
    if basis.get("conflict"):
        return w("why_conflict", lang)
    if not n:
        return w("why_none", lang)
    if st == "AVAILABLE":
        return w("why_av1" if n == 1 else "why_avn", lang)
    if st == "UNAVAILABLE":
        return w("why_un1" if n == 1 else "why_unn", lang)
    whys = [x.get("why") or "" for x in basis["each"].values()]
    return w("why_unread", lang) if any(x.startswith("no publication time") for x in whys) else w("why_overlap", lang)


def state_word(st, lang) -> str:
    return w("UNKNOWN_S" if st not in ("AVAILABLE", "UNAVAILABLE") else st, lang)


def rule_html(lang, times: list, basis: dict | None) -> str:
    """Which date the rule uses and, with a cutoff, the decision. `basis` is document_identity()'s cutoff_basis (the engine's own); without a
    cutoff `times` are srcrev.rule_times() of the same entries."""
    times = basis["times"] if basis else times; kind = basis["kind"] if basis else ("RECORDED_PUBLICATION" if times else "NO_PUBLICATION_RECORDED")
    uses = (w("uses_req", lang) + colon(lang) if kind == "PUBLICATION_STATED_IN_REQUEST" else "") + ("; ".join(times) if times else w("uses_none", lang))
    attrs = f'data-rule-basis="{e(kind)}" data-rule-times="{e("|".join(times))}"'
    out = [f'<p><strong>{e(w("uses", lang))}</strong>{colon(lang)}<span data-rule-uses="1">{e(uses)}</span></p>']
    if basis:
        c = basis["cutoff"]; attrs += f' data-cutoff-state="{e(basis["state"])}" data-cutoff="{e(c.get("date") or c.get("utc") or "")}"'
        if kind == "PUBLICATION_STATED_IN_REQUEST":
            out.append(f'<p class="mut">{e(w("req", lang))}</p>')
        if basis["each"]:
            out.append("<ul class=c>" + "".join(f'<li data-rule-time="{e(t_)}" data-rule-time-state="{e(x["state"])}"><time>{e(t_)}</time> — {e(state_word(x["state"], lang))}</li>' for t_, x in basis["each"].items()) + "</ul>")
        out.append(f'<p role="status"><strong>{e(w("at_cut", lang, c=c.get("date") or c.get("utc") or ""))}</strong> — {e(w("result", lang))}{colon(lang)}<strong>{e(state_word(basis["state"], lang))}</strong> — {e(_why(basis, lang))}</p>')
    else:
        out.append(f'<p class="mut">{e(w("nocut", lang))}</p>')
    return f'<section {attrs}><h3>{e(w("rule_h", lang))}</h3>{"".join(out)}</section>'


def document_html(lang, ev, basis=None) -> str:
    return publications_html(lang, ev) + retrievals_html(lang, ev) + rule_html(lang, ev["rule_times"], basis)


def decision_html(lang, pv) -> str:
    """The save decision the engine made for this preview (pv['save_blocked'], set by availability_block/association_block), with the
    association's own stated publication in association mode. Shown as computed; nothing is recomputed."""
    docs = pv.get("documents") or {}; c = docs.get("cutoff")
    if not c:
        return ""
    blk = pv.get("save_blocked"); out = []
    if (pv.get("root") or {}).get("mode") == "ASSOCIATION":
        own = ((pv.get("diff") or {}).get("availability") or {}).get("new") or {}; stated = ((pv.get("content") or {}).get("new_snapshot") or {}).get("publication") or {}
        t_ = stated.get("original") or stated.get("date") or stated.get("utc")
        out.append(f'<p data-assoc-publication="{e(t_ or "")}" data-assoc-state="{e(own.get("state") or "")}"><strong>{e(w("assoc", lang))}</strong>{colon(lang)}'
                   + (f'<time>{e(t_)}</time> — {e(state_word(own.get("state"), lang))}' if t_ else e(w("assoc_none", lang))) + "</p>")
    dec = "REFUSED" if blk else "ALLOWED"
    out.append(f'<p role="status" data-save-decision="{dec}" data-save-decision-code="{e((blk or {}).get("code") or "")}"><strong>{e(w("dec_h", lang))}</strong>{colon(lang)}{e(w(dec, lang))}</p>')
    return '<section data-cutoff-decision="1">' + "".join(out) + "</section>"


def saved_html(lang, body: dict) -> str:
    """What a saved proposal recorded about availability when it was saved (its own stored values, not recomputed now)."""
    av = body.get("availability"); c = (body.get("content") or {}).get("cutoff") or {}
    if not isinstance(av, dict) or not c:
        return ""
    rows = []
    for k, lab in (("new", "saved_new"), ("old", "saved_old"), ("association", "saved_assoc")):
        st = (av.get(k) or {}).get("state") if isinstance(av.get(k), dict) else None
        if st:
            rows.append(f'<li data-saved-avail-{k}="{e(st)}">{e(w(lab, lang))}{colon(lang)}{e(state_word(st, lang))}</li>')
    return (f'<section data-saved-availability="1" data-saved-cutoff="{e(c.get("date") or c.get("utc") or "")}"><h3>{e(w("saved_h", lang))}</h3>'
            f'<p>{e(w("at_cut", lang, c=c.get("date") or c.get("utc") or ""))}</p><ul class=c>{"".join(rows)}</ul></section>') if rows else ""


def times_label(desk, sha, lang) -> str:
    """Short text for a document choice or an arrival line: every recorded publication time (not the first one only)."""
    from v9.delta import srcrev as SR
    idx = SI.load(desk.root) or {"documents": {}}; pubs = ((idx.get("documents") or {}).get(sha) or {}).get("publication") or []
    t_ = SR.rule_times(pubs)
    if not t_:
        return w("unknown", lang)
    return " / ".join(t_) + (f' ({w("differ", lang)})' if len(SR.instant_groups(t_)) > 1 else "")
