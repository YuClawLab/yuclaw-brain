"""Dated events and listing lines (V10 R03-37 W04). Projects → a project → "Dated events and listings" / "Événements datés et inscriptions".

A statement is a quotation found in a document archived in this workspace; its publication date comes from the source index, never from the
user. A preview writes nothing. Saving makes a draft NOTE (schema yuclaw.dated-evidence/1) in an isolated workspace. Reopening rechecks every
quotation on the current bytes and recomputes the states."""
from __future__ import annotations

from v9.delta import context_view as CXV, dated_evidence as DE, desk as K, etfcmp_view as EC, funding_view as FV, project_view as V, research as R, rproject as P, workspace as w
from v9.delta.contracts import DeltaRefusal

e = K.esc
ROWS = 6
FIELDS = ("role", "value", "doc", "date", "quote", "rep")
T = {"en": {"h": "Dated events and listings", "lead": "Quote the documents archived in this workspace. The page keeps four dates apart: when the document was published, when the event happened, the proposed date and this project's cutoff. A date that has passed does not prove that the event happened.",
            "type": "What is it?", "EVENT": "A corporate event", "LISTING": "A listing line", "subject": "Company or fund", "title": "Short name", "stmt": "Statement", "role": "What the document says", "value": "Value, as written in the quotation",
            "doc": "Document", "date": "Date in the quotation", "quote": "Exact quotation", "rep": "Replaced document", "preview": "Show the result", "show": "Update the form", "save": "Save this draft", "saved": "Saved records", "none": "Nothing saved yet.", "at": "At the cutoff", "all": "All documents on file",
            "nocut": "This project has no cutoff date, so only the view over all documents is shown.", "outcome": "Outcome", "actual": "Event date", "ndate": "not stated in the quotation", "prop": "Proposed date", "passed": "passed; this is not completion", "ann": "Announced (document date)", "dim": "Dimension", "st": "Status",
            "cit": "Document and quotation", "docd": "Published", "unk": "not recorded", "use": "Can it be used here?", "req": "Ask for the missing source", "repro": "Recomputed from the saved statements: same result.", "norepro": "The result differs from the saved one, because a source changed or is missing. The saved record is kept as it was.",
            "hist": "Saved result (kept as recorded)", "edit": "Add a statement or revise", "rule": "Rule", "fict": "fictional", "new": "Start a new record"},
     "fr": {"h": "Événements datés et inscriptions", "lead": "Citez les documents archivés dans cet espace. La page sépare quatre dates : la publication du document, l’événement lui-même, la date proposée et la date limite du projet. Une date passée ne prouve pas que l’événement a eu lieu.",
            "type": "De quoi s’agit-il ?", "EVENT": "Un événement de société", "LISTING": "Une inscription boursière", "subject": "Société ou fonds", "title": "Nom court", "stmt": "Énoncé", "role": "Ce que dit le document", "value": "Valeur, telle qu’écrite dans la citation",
            "doc": "Document", "date": "Date dans la citation", "quote": "Citation exacte", "rep": "Document remplacé", "preview": "Afficher le résultat", "show": "Mettre à jour le formulaire", "save": "Enregistrer ce brouillon", "saved": "Enregistrements", "none": "Rien n’est encore enregistré.", "at": "À la date limite", "all": "Tous les documents au dossier",
            "nocut": "Ce projet n’a pas de date limite ; seule la vue sur tous les documents est affichée.", "outcome": "Issue", "actual": "Date de l’événement", "ndate": "non indiquée dans la citation", "prop": "Date proposée", "passed": "passée ; ce n’est pas une réalisation", "ann": "Annonce (date du document)", "dim": "Élément", "st": "État",
            "cit": "Document et citation", "docd": "Publié", "unk": "non consigné", "use": "Utilisable ici ?", "req": "Demander la source manquante", "repro": "Recalculé à partir des énoncés enregistrés : même résultat.", "norepro": "Le résultat diffère de celui enregistré, car une source a changé ou manque. L’enregistrement reste tel quel.",
            "hist": "Résultat enregistré (conservé tel quel)", "edit": "Ajouter un énoncé ou réviser", "rule": "Règle", "fict": "fictif", "new": "Nouvel enregistrement"}}
WD = {"en": {"ANNOUNCED": "announced", "PROPOSED_DATE": "proposed or expected date", "PRICED": "priced", "COMPLETED": "completed or closed", "EXERCISED": "exercised", "EXPIRED": "expired", "TERMINATED": "terminated or withdrawn", "DOCUMENT_REPLACED": "replaces or withdraws another document",
             "issuer_identity": "issuer", "class": "share or unit class", "exchange": "exchange", "symbol": "symbol", "trading_currency": "trading currency", "effective_interval": "listed through (date)",
             "OBSERVED": "Evidenced", "NOT_EVIDENCED": "Not evidenced", "PUBLISHED_AFTER_CUTOFF": "Not established at the cutoff: the document came later", "CONFLICTING": "Documents disagree", "AVAILABILITY_UNKNOWN": "Publication date unknown: nothing established", "SOURCE_NO_LONGER_SUPPORTS": "Its source was replaced or is missing",
             "LISTING_ESTABLISHED": "Listing established: all six elements are supported", "PARTIAL": "Not established: some elements are missing", "ISSUER_ONLY": "Not established: the issuer alone is not a listing", "NOTHING_SUPPORTED": "Nothing established", "SUPPORTED": "supported", "UNKNOWN": "unknown", "NOT_ESTABLISHED": "not established",
             "ELIGIBLE": "yes", "NOT_YET_PUBLIC": "no, published after the cutoff", "SOURCE_REPLACED": "no, replaced by a later document", "SOURCE_UNAVAILABLE": "no, the document or quotation is missing", "DATE_AFTER_THE_DOCUMENT": "no, it speaks about a future date", "NO_DOCUMENT_STATES_IT": "no document states it",
             "DOCUMENTS_DISAGREE": "the documents give different values", "DOES_NOT_REACH_THE_CUTOFF": "the stated date does not reach the cutoff", "NO_DATE_IN_THE_QUOTATION": "no date in the quotation", "THE_DOCUMENTS_DISAGREE": "the documents disagree", "LATER_DOCUMENT": "a later document exists", "NO_PUBLICATION_DATE": "no publication date", "NO_OUTCOME_DOCUMENT": "no document reports it", "ONE_DATE_ONLY": "observed on one date only", "NUMBER_WITHOUT_A_CITED_DOCUMENT": "a filer number is recorded, without a cited document",
             "period": "period", "currency": "currency", "return_basis": "return basis (price or net asset value)", "distribution_treatment": "distributions", "fee_basis": "fees", "SAME": "same", "DIFFERENT": "different", "NOT_STATED": "not stated"},
      "fr": {"ANNOUNCED": "annoncé", "PROPOSED_DATE": "date proposée ou attendue", "PRICED": "prix fixé", "COMPLETED": "réalisé ou clôturé", "EXERCISED": "exercé", "EXPIRED": "expiré", "TERMINATED": "résilié ou retiré", "DOCUMENT_REPLACED": "remplace ou retire un autre document",
             "issuer_identity": "émetteur", "class": "catégorie d’actions ou de parts", "exchange": "bourse", "symbol": "symbole", "trading_currency": "monnaie de négociation", "effective_interval": "inscrit jusqu’au (date)",
             "OBSERVED": "Établi par un document", "NOT_EVIDENCED": "Non établi", "PUBLISHED_AFTER_CUTOFF": "Non établi à la date limite\u00a0: le document est postérieur", "CONFLICTING": "Les documents se contredisent", "AVAILABILITY_UNKNOWN": "Date de publication inconnue\u00a0: rien n’est établi", "SOURCE_NO_LONGER_SUPPORTS": "Sa source a été remplacée ou manque",
             "LISTING_ESTABLISHED": "Inscription établie\u00a0: les six éléments sont appuyés", "PARTIAL": "Non établie\u00a0: des éléments manquent", "ISSUER_ONLY": "Non établie\u00a0: l’émetteur seul n’est pas une inscription", "NOTHING_SUPPORTED": "Rien n’est établi", "SUPPORTED": "appuyé", "UNKNOWN": "inconnu", "NOT_ESTABLISHED": "non établi",
             "ELIGIBLE": "oui", "NOT_YET_PUBLIC": "non, publié après la date limite", "SOURCE_REPLACED": "non, remplacé par un document ultérieur", "SOURCE_UNAVAILABLE": "non, le document ou la citation manque", "DATE_AFTER_THE_DOCUMENT": "non, il parle d’une date future", "NO_DOCUMENT_STATES_IT": "aucun document ne l’indique",
             "DOCUMENTS_DISAGREE": "les documents donnent des valeurs différentes", "DOES_NOT_REACH_THE_CUTOFF": "la date indiquée n’atteint pas la date limite", "NO_DATE_IN_THE_QUOTATION": "aucune date dans la citation", "THE_DOCUMENTS_DISAGREE": "les documents se contredisent", "LATER_DOCUMENT": "un document ultérieur existe", "NO_PUBLICATION_DATE": "aucune date de publication", "NO_OUTCOME_DOCUMENT": "aucun document ne le rapporte", "ONE_DATE_ONLY": "observé à une seule date", "NUMBER_WITHOUT_A_CITED_DOCUMENT": "un numéro de déposant est consigné, sans document cité",
             "period": "période", "currency": "monnaie", "return_basis": "base du rendement (prix ou valeur liquidative)", "distribution_treatment": "distributions", "fee_basis": "frais", "SAME": "identique", "DIFFERENT": "différent", "NOT_STATED": "non indiqué"}}
REF = {"en": {"QUOTE_NOT_IN_SOURCE": "A quotation is not in its document. Nothing was saved.", "NO_DOCUMENT": "A chosen document is not on file. Nothing was saved.", "DATE_NOT_IN_QUOTE": "The date you entered is not the date in the quotation. Nothing was saved.", "VALUE_NOT_IN_QUOTE": "The value must appear in the quotation exactly as written. Nothing was saved.",
              "DATED_EVIDENCE": "Give a name and at least one complete statement: what it says, its document and its exact quotation. Nothing was saved.", "PREVIEW_STALE": "The result changed since it was shown. Nothing was saved.", "NOT_AN_ISOLATED_WORKSPACE": "Drafts are saved only in an isolated workspace. Nothing was saved.",
              "EDIT_NOT_FROM_LATEST": "A newer version of this record was saved after you started this change. Nothing was saved. Open the latest version in the list of saved records below, then make your change again."},
       "fr": {"QUOTE_NOT_IN_SOURCE": "Une citation est introuvable dans son document. Rien n’a été enregistré.", "NO_DOCUMENT": "Un document choisi est introuvable. Rien n’a été enregistré.", "DATE_NOT_IN_QUOTE": "La date saisie n’est pas celle de la citation. Rien n’a été enregistré.", "VALUE_NOT_IN_QUOTE": "La valeur doit figurer dans la citation telle qu’écrite. Rien n’a été enregistré.",
              "DATED_EVIDENCE": "Donnez un nom et au moins un énoncé complet : ce qu’il dit, son document et sa citation exacte. Rien n’a été enregistré.", "PREVIEW_STALE": "Le résultat a changé depuis son affichage. Rien n’a été enregistré.", "NOT_AN_ISOLATED_WORKSPACE": "Les brouillons sont enregistrés seulement dans un espace isolé. Rien n’a été enregistré.",
              "EDIT_NOT_FROM_LATEST": "Une version plus récente de cet enregistrement a été enregistrée après le début de votre modification. Rien n’a été enregistré. Ouvrez la dernière version dans la liste des enregistrements ci-dessous, puis refaites votre modification."}}


def _l(lang):
    return "fr" if lang == "fr" else "en"


def t(k, lang):
    return T[_l(lang)][k]


def wd(k, lang):
    return WD[_l(lang)].get(str(k), str(k))


def refusal(exc, lang):
    return REF[_l(lang)].get(exc.code) or FV.refusal(exc, lang)


def _recorded_times(desk, sha) -> list:
    """R03-42 wc: the distinct recorded publication times of one document (OBSERVED entries; the revision rule's own predicate)."""
    from v9.delta import srcindex as SI, srcrev as SR
    return SR.rule_times(((((SI.load(desk.root) or {}).get("documents") or {}).get(sha) or {}).get("publication") or []))


def build(desk, q, cutoff) -> dict:
    """The record from the page's fields. Publication dates come from the source index; a quotation must be in its document."""
    g = lambda k: EC._g(q, k).strip()                                             # noqa: E731
    D_ = EC.docs(desk); ss = []; kind = g("kind") or "EVENT"
    for i in range(1, DE.MAX_STATEMENTS + 1):
        f = {k: g(f"{k}_{i}") for k in FIELDS}
        if not any(f[k] for k in ("role", "doc", "quote")):
            continue
        raw = EC._open(desk, f["doc"]) if f["doc"] else None
        if raw is None:
            raise DeltaRefusal("NO_DOCUMENT", f"statement {i}: the document is not on file")
        if not f["quote"] or not EC.quote_found(desk, raw, f["quote"]):
            raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", f"statement {i}")
        quote = EC._norm(f["quote"]); found = EC._date_in(quote)
        if f["date"] and f["date"] != found:
            raise DeltaRefusal("DATE_NOT_IN_QUOTE", f"statement {i}: {f['date']} is not {found}")
        if kind == "LISTING" and f["role"] in DE.DIMENSIONS and f["role"] != "effective_interval" and (not f["value"] or EC._norm(f["value"]) not in quote):
            raise DeltaRefusal("VALUE_NOT_IN_QUOTE", f"statement {i}")
        d = D_.get(f["doc"], {}); times = _recorded_times(desk, f["doc"])
        src = {"doc_sha256": f["doc"], "url": d.get("url"), "title": d.get("title"), "form": d.get("form"), "published": d.get("published"), "fictional": bool(d.get("fictional"))}
        if len(times) > 1:                                                    # R03-42 wc (R0342-WC-EVENTS-02): every recorded time, none chosen by order
            src["published"] = None; src["publications_recorded"] = times
        ss.append({"role": f["role"], "value": EC._norm(f["value"]) or None, "event_date": f["date"] or (found if f["role"] == "effective_interval" else None), "quote": quote, "replaces": f["rep"] or None,
                   "source": src})
    if not g("subject") or not g("title"):
        raise DeltaRefusal("DATED_EVIDENCE", "name the company or fund and the record")
    return DE.check({"schema": DE.SCHEMA, "type": kind, "subject": R.clean_text(g("subject"), 80), "title": R.clean_text(g("title"), 120), "cutoff": cutoff or None, "statements": ss})


def recheck(desk, body) -> dict:
    out = {}
    for i, s in enumerate(body["statements"]):
        raw = EC._open(desk, s["source"]["doc_sha256"])
        out[i] = "NO_DOCUMENT" if raw is None else "CURRENT" if EC.quote_found(desk, raw, s["quote"]) else "QUOTE_MISSING"
    return out


def saved(desk, pid) -> list:
    return [r for r in R.ResearchStore(desk.root).current("NOTE") if (r["body"] or {}).get("schema") == DE.SCHEMA and r["body"].get("project") == pid]


def _token(body, res) -> str:
    return w.digest({"body": body, "result": res["result_digest"], "route": "/project/events"})


def _cites(lang, body, ns) -> str:
    out = []
    for n in ns:
        s = body["statements"][n]; src = s["source"]; fict = f' <span class="tag">{e(t("fict", lang))}</span>' if src.get("fictional") else ""
        q = f'« {e(s["quote"])} »' if lang == "fr" else f'“{e(s["quote"])}”'
        out.append(f'<p data-cite="{n}">{e(src.get("title") or src["doc_sha256"][:12])}{fict} · {e(t("docd", lang))} {e(src.get("published") or ", ".join(src.get("publications_recorded") or []) or t("unk", lang))}<br>{q}</p>')
    return "".join(out) or "—"


# R03-45 zf (order s22, ZF-D07): a document whose publication IS recorded but only overlaps the cutoff (12:00 to the minute against
# 12:00:30; a bare date on an instant cutoff's day; several recorded times on both sides) read 'Publication date unknown' beside its own
# recorded date. Read-time wording only; the stored result (outcome, why, digest) is unchanged.
UNKNOWN_WHY = {"en": {"OVERLAP": "its recorded time {p} (to the {prec}: {lo} to {hi} UTC) overlaps the cutoff {c}; which came first is not known",
                      "DATE_ONLY": "it is recorded as a date only ({p}), on the cutoff’s day ({c}); which came first is not known",
                      "DATE_ONLY_CUTOFF_DAY": "it is recorded as a date only ({p}), the cutoff’s own day ({c}); with its time unknown it is not established at the cutoff. Read as a whole UTC calendar day it would count as known at the cutoff. Which reading applies is owner rule G6.SAME-DAY-SOURCE, not decided",
                      "DISAGREE": "its recorded publication times disagree ({p}): some are before the cutoff {c} and some are not; none is chosen",
                      "UNREADABLE": "its recorded time ({p}) cannot be read as a date or an instant",
                      "head": "A publication time is recorded, but it is not established at or before the cutoff (see each document below).",
                      "minute": "minute", "second": "second"},
               "fr": {"OVERLAP": "son heure enregistrée {p} (à la {prec}\u00a0: de {lo} à {hi} UTC) chevauche la date limite {c}\u00a0; on ne sait pas laquelle vient en premier",
                      "DATE_ONLY": "elle n’est enregistrée que comme une date ({p}), le jour de la date limite ({c})\u00a0; on ne sait pas laquelle vient en premier",
                      "DATE_ONLY_CUTOFF_DAY": "elle n’est enregistrée que comme une date ({p}), le jour même de la date limite ({c})\u00a0; son heure étant inconnue, elle n’est pas établie à la date limite. Lue comme un jour civil UTC entier, elle compterait comme connue à la date limite. La lecture applicable relève de la règle du propriétaire G6.SAME-DAY-SOURCE, non tranchée",
                      "DISAGREE": "ses heures de publication enregistrées divergent ({p})\u00a0: certaines précèdent la date limite {c}, d’autres non\u00a0; aucune n’est choisie",
                      "UNREADABLE": "son heure enregistrée ({p}) ne peut être lue ni comme une date ni comme un instant",
                      "head": "Une heure de publication est enregistrée, mais il n’est pas établi qu’elle soit au plus tard à la date limite (voir chaque document ci-dessous).",
                      "minute": "minute", "second": "seconde"}}


def _unknown_why(r, cutoff, lang) -> tuple:
    """(code, text) for a statement whose document is AVAILABILITY_UNKNOWN although a publication is recorded; ("", "") otherwise."""
    from v9.delta import source_chrono as SC
    if r.get("use") != "AVAILABILITY_UNKNOWN" or not cutoff:
        return "", ""
    U = UNKNOWN_WHY[_l(lang)]; many = r.get("document_dates_recorded") or []
    if len(many) > 1 and len({SC.eligibility(cutoff=cutoff, published=x_)["state"] for x_ in many}) > 1:
        return "DISAGREE", U["DISAGREE"].format(p=", ".join(many), c=cutoff)
    pub = r.get("document_date") or (many[0] if many else None)
    if not pub:
        return "", ""
    el_ = SC.eligibility(cutoff=cutoff, published=pub); why = el_["reason"]
    if why == "SAME_DAY_WITHOUT_TIME_PRECISION" and el_.get("readings"):              # R03-52 xr: depends on the open owner rule: both readings
        return "DATE_ONLY_CUTOFF_DAY", U["DATE_ONLY_CUTOFF_DAY"].format(p=pub, c=cutoff)
    if why == "PUBLICATION_TIME_OVERLAPS_THE_CUTOFF":
        b = SC.instant_bounds(pub)
        if b:
            f = lambda x: x.strftime("%Y-%m-%dT%H:%M:%S")                                                  # noqa: E731
            return "OVERLAP", U["OVERLAP"].format(p=pub, prec=U["minute" if b[1] != b[0] else "second"], lo=f(b[0]), hi=f(b[1]), c=cutoff)
    if why == "SAME_DAY_WITHOUT_TIME_PRECISION":
        return "DATE_ONLY", U["DATE_ONLY"].format(p=pub, c=cutoff)
    if why in ("UNREADABLE_PUBLICATION_TIME", "UNREADABLE_CUTOFF"):
        return "UNREADABLE", U["UNREADABLE"].format(p=pub)
    return "", ""


STG = {"en": {"h": "Stages", "ANNOUNCED": "announced", "PRICED": "priced", "OUTCOME": "completed, exercised or expired", "none": "no document", "undated": "date not stated",
              "stop": "the evidence stops here", "TERMINATED": "terminated or withdrawn"},
       "fr": {"h": "Étapes", "ANNOUNCED": "annoncé", "PRICED": "prix fixé", "OUTCOME": "réalisé, exercé ou expiré", "none": "aucun document", "undated": "date non indiquée",
              "stop": "la preuve s’arrête ici", "TERMINATED": "résilié ou retiré"}}


def _stages_html(at, lang) -> str:
    """'announced 2026-11-16 · priced 2026-11-18 · completed…: no document — the evidence stops here' (read-time, EN/FR)."""
    S = STG[_l(lang)]; st = DE.stages(at); parts = []; c = "\u00a0: " if _l(lang) == "fr" else ": "
    for x in st["stages"]:
        name = S["TERMINATED"] if x["stage"] == "OUTCOME" and x.get("outcome") == "TERMINATED" else S[x["stage"]]
        if x["state"] == "EVIDENCED":
            parts.append(f'{name} {", ".join(x["dates"]) or S["undated"]}')
        else:
            parts.append(f'{name}{c}{S["none"]}' + (f' — {S["stop"]}' if st["first_missing"] == x["stage"] else ""))
    return f'<span data-stages="{e(",".join(x["stage"] + "=" + x["state"] for x in st["stages"]))}" data-first-missing="{e(st["first_missing"] or "")}">{e(" · ".join(parts))}</span>'


def view_html(lang, body, at, head) -> str:
    """One view (at the cutoff, or over all documents) of a record."""
    cap = head + (f' ({at["cutoff"]})' if at["cutoff"] else "")
    if body["type"] == "EVENT":
        prop = ", ".join(at["proposed_dates"]) or "—"
        rows = [[e(t("outcome", lang)), f'<strong data-outcome="{e(at["outcome"])}">{e(wd(at["outcome"], lang))}</strong>' + (f' — {e(wd(at["kind"], lang))}' if at["kind"] else "") + (f'<br><span class="mut">{e(wd(at["why"], lang))}</span>' if at["why"] and at["why"] not in ("LATER_DOCUMENT", "THE_DOCUMENTS_DISAGREE", "NO_PUBLICATION_DATE") else "")],
                [e(t("actual", lang)), f'<span data-event-date="{e(at["event_date"] or "")}">{e(at["event_date"] or (t("ndate", lang) if at["outcome"] == "OBSERVED" else "—"))}</span>'],
                [e(t("prop", lang)), f'<span data-proposed="{e(prop)}" data-passed="{int(at["proposed_date_passed"])}">{e(prop)}</span>' + (f' ({e(t("passed", lang))})' if at["proposed_date_passed"] and at["outcome"] != "OBSERVED" else "")],
                [e(t("ann", lang)), e(", ".join(x or t("unk", lang) for x in at["announced"]) or "—")],
                [e(STG[_l(lang)]["h"]), _stages_html(at, lang)]]                    # R03-48 wr (R0348-WR-CHRONO-STAGE-01): read-time, not stored
        uw = {r["n"]: _unknown_why(r, at["cutoff"], lang) for r in at["statements"]}
        if at["outcome"] == "AVAILABILITY_UNKNOWN" and any(c_ for c_, _t in uw.values()):
            rows[0][1] += f'<br><span class="mut" data-why-read="RECORDED_NOT_ESTABLISHED">{e(UNKNOWN_WHY[_l(lang)]["head"])}</span>'
        out = K.table(cap, ["", ""], rows, numeric_from=9)
        sr = [[e(wd(r["role"], lang)) + (f' · {e(r["event_date"])}' if r["event_date"] else "") + f'<br><span class="mut" data-use="{e(r["use"])}">{e(t("use", lang))} {e(wd(r["use"], lang))}</span>'
               + (f'<br><span class="mut" data-use-why="{e(uw[r["n"]][0])}">{e(uw[r["n"]][1])}</span>' if uw[r["n"]][0] else ""), _cites(lang, body, [r["n"]])] for r in at["statements"]]
        return out + K.table(t("cit", lang), [t("role", lang), t("cit", lang)], sr, numeric_from=9)
    rows = [[e(wd(d, lang)) + f'<br><span class="mut" data-dimension="{e(d)}" data-state="{e(x["state"])}">{e(wd(x["state"], lang))}</span>' + (f' <span class="mut">— {e(wd(x["why"], lang))}</span>' if x["why"] else ""), e(", ".join(x["values"]) if d != "effective_interval" else "") + _cites(lang, body, x["statements"])] for d, x in at["dimensions"].items()]
    return f'<p><strong data-listing="{e(at["state"])}">{e(wd(at["state"], lang))}</strong></p>' + K.table(cap, [t("dim", lang), t("cit", lang)], rows, numeric_from=9)


def _cite(cite, lang, cc) -> str:
    """R03-40 we (DEF-WE-01): the citation under a listing element, in the page language. A sponsor holdings file is named in French on French
    pages; an issuer quotation stays in its original words and is labelled as an original English excerpt, as elsewhere on the card. English unchanged."""
    if _l(lang) != "fr":
        return cite
    for ev in (cc.get("listing") or {}).get("evidence") or []:
        if ev.get("exchange") and ev.get("trading_currency") and cite == f'{ev.get("fund")} holdings file, {ev.get("as_of")}':
            return f'fichier des positions du FNB {ev.get("fund")}, {ev.get("as_of")}'
        if ev.get("quote") and cite == ev["quote"]:
            return f"extrait original (anglais)\u00a0: «\u00a0{cite}\u00a0»"          # R03-42 wf (WF-01): French no-break spaces
    return cite


def card_listing_html(lang, cc) -> str:
    """The same six elements for a catalog company card."""
    r = DE.card_listing(cc)
    rows = [[e(wd(d, lang)) + f'<br><span class="mut" data-dimension="{e(d)}" data-state="{e(x["state"])}">{e(wd(x["state"], lang))}</span>' + (f' <span class="mut">— {e(wd(x["why"], lang))}</span>' if x["why"] else ""), e(", ".join(x["values"])) + (f'<br><span class="mut">{e(_cite(x["cite"], lang, cc))}</span>' if x["cite"] else "")] for d, x in r["dimensions"].items()]
    return f'<p><strong data-listing="{e(r["state"])}">{e(wd(r["state"], lang))}</strong></p>' + K.table(t("dim", lang), [t("dim", lang), t("cit", lang)], rows, numeric_from=9)


CB = {"en": {"h": "Can these returns be compared?", "SAME_BASIS": "Yes: the five elements are stated and equal, and so is the currency-hedging policy stated on each card. The figures are past returns, not a ranking.", "INCOMPATIBLE": "No: at least one element differs.", "NOT_ESTABLISHED": "No: at least one element is not stated on these cards.",
             "NO_FIGURES": "No: no published return is on file for {f}.", "side": "Published figures, each with its own date (not comparable unless stated above)", "tool": "To compare two returns from archived documents, open a project, then Compare ETF returns.",
             "HEDGE_NOT_STATED": "Not established: the five elements are stated and equal, but at least one card does not state its currency-hedging policy, so a difference may include a hedge result.",
             "HEDGE_DIFFERENT": "No: the five elements are stated and equal, but the currency-hedging policies stated on the cards are not worded identically. This page compares their words, not their meaning, so they are not treated as one basis; read both policies.", "hedging": "currency hedging (policy as stated on the card)"},
      "fr": {"h": "Ces rendements sont-ils comparables ?", "SAME_BASIS": "Oui : les cinq éléments sont indiqués et identiques, tout comme la politique de couverture de change indiquée sur chaque fiche. Ce sont des rendements passés, pas un classement.", "INCOMPATIBLE": "Non : au moins un élément diffère.", "NOT_ESTABLISHED": "Non : au moins un élément n’est pas indiqué sur ces fiches.",
             "NO_FIGURES": "Non : aucun rendement publié au dossier pour {f}.", "side": "Chiffres publiés, chacun avec sa date (non comparables, sauf indication ci-dessus)", "tool": "Pour comparer deux rendements tirés de documents archivés, ouvrez un projet, puis Comparer des rendements de FNB.",
             "HEDGE_NOT_STATED": "Non établi\u00a0: les cinq éléments sont indiqués et identiques, mais au moins une fiche n’indique pas sa politique de couverture de change\u00a0; un écart peut donc inclure un résultat de couverture.",
             "HEDGE_DIFFERENT": "Non\u00a0: les cinq éléments sont indiqués et identiques, mais les politiques de couverture de change indiquées sur les fiches ne sont pas formulées de façon identique. Cette page compare leurs mots, pas leur sens\u00a0; elles ne sont donc pas traitées comme une même base. Lisez les deux politiques.", "hedging": "couverture de change (politique indiquée sur la fiche)"}}


def basis_html(lang, cards) -> str:
    """Why published ETF returns can or cannot be put side by side as a comparison."""
    if len(cards) < 2:
        return ""
    c = CB[_l(lang)]; r = DE.comparison_basis(cards); rows = [[e(wd(d, lang)), f'<span data-basis="{e(d)}" data-state="{e(x["state"])}">{e(wd(x["state"], lang))}</span>'] + [e(str(v) if v else wd("NOT_STATED", lang)) for v in x["values"]] for d, x in r["dimensions"].items()]
    hg = r["hedging"]                                                                   # R03-43 xk (WF-06): hedging is its own row and qualifies the answer; R03-45 lead (ZH-D6): words compared, not meaning
    rows.append([e(c["hedging"]), f'<span data-basis="hedging" data-state="{e(hg["state"])}">{e(wd(hg["state"], lang))}</span>'] + [e(v) if v else e(wd("NOT_STATED", lang)) for v in hg["values"]])
    head = c[{"SAME": "SAME_BASIS", "DIFFERENT": "HEDGE_DIFFERENT", "NOT_STATED": "HEDGE_NOT_STATED"}[hg["state"]]] if r["state"] == "SAME_BASIS" else c[r["state"]].format(f=", ".join(r["no_figures"]))
    facts = []
    for k in cards:
        p = k.get("performance") or {}
        for row in (p.get("rows") or [])[:1]:
            facts.append([e(k["ticker"]), e(str(p.get("as_of") or wd("NOT_STATED", lang))), e("; ".join(f"{a} {b} %" for a, b in row["values"].items() if b not in ("-", "")))])
    return (f'<section data-comparison="{e(r["overall"])}" data-five-elements="{e(r["state"])}" data-hedging="{e(hg["state"])}"><h2>{e(c["h"])}</h2><p><strong>{e(head)}</strong></p>' + K.table(c["h"], ["", t("st", lang)] + r["funds"], rows, numeric_from=9)
            + (K.table(c["side"], ["ETF", "Date", "%"], facts, numeric_from=9) if facts else "") + f'<p class="mut">{e(c["tool"])}</p></section>')


def result_html(lang, body, res) -> str:
    out = [view_html(lang, body, res["at_cutoff"], t("at", lang)) if res["at_cutoff"] else f'<p class="banner">{e(t("nocut", lang))}</p>']
    out.append(f'<details{"" if res["at_cutoff"] else " open"}><summary>{e(t("all", lang))}</summary>{view_html(lang, body, res["all_documents"], t("all", lang))}</details>')
    return "".join(out)


def missing(body, res, lang="en") -> str | None:
    """What an open record still needs, as the metric of a source request."""
    at = res["at_cutoff"] or res["all_documents"]
    if body["type"] == "EVENT":
        return None if at["outcome"] in ("OBSERVED", "TERMINATED") else ("avis de réalisation\u00a0: " if lang == "fr" else "completion notice: ") + body["title"]
    return None if at["state"] == "LISTING_ESTABLISHED" else ("inscription\u00a0: " if lang == "fr" else "listing: ") + ", ".join(wd(d, lang) for d in at["open"])


def request_html(lang, pid, body, res, csrf) -> str:
    m = missing(body, res, lang)
    if not m:
        return ""
    tt = CXV.RQ_T[_l(lang)]; inp = lambda n, v: f'<label>{e(tt[n])}<input name="{n}" value="{K.esc_exact(v)}" maxlength="120" autocomplete="off"></label>'      # noqa: E731
    return (f'<section data-request-form="1"><h3>{e(t("req", lang))}</h3><form method="post" action="{e(K.href("/project/request/save", lang, {}))}">{V.hid("csrf", csrf)}{V.hid("pid", pid)}<div class="grid">' + inp("entity", body["subject"]) + inp("metric", m[:120]) + inp("period", body["cutoff"] or "—")
            + f'<label>{e(tt["cls"])}<select name="source_class">' + "".join(f'<option value="{c}">{e(tt[c])}</option>' for c in CXV.SOURCE_CLASSES) + f'</select></label></div><button class="sec">{e(tt["save"])}</button></form></section>')


def received_html(lang, rows) -> str:
    """What a recipient recomputed from the carried dated records (nothing is accepted)."""
    if not rows:
        return ""
    fr = lang == "fr"; h = "Événements datés et inscriptions recalculés ici (non revus)" if fr else "Dated events and listings recomputed here (unreviewed)"
    qs = {"FOUND": ("citation retrouvée dans le document fourni", "quotation found in the supplied document"), "NOT_FOUND": ("citation ABSENTE du document fourni", "quotation NOT in the supplied document"), "AUTHOR_ASSERTED": ("citation non vérifiée\u00a0: document non fourni", "quotation not checked: document not supplied")}
    ok = {"REPRODUCED": ("même résultat", "same result"), "NOT_REPRODUCED": ("résultat différent", "different result")}; items = []
    for x in rows:
        ds = [f'{t("at", lang)} {x["cutoff"] or "—"}', f'{t("docd", lang)} ' + ", ".join(d or t("unk", lang) for d in x["document_dates"])] + ([f'{t("actual", lang)} {x["event_date"]}'] if x.get("event_date") else []) + ([f'{t("prop", lang)} ' + ", ".join(x["proposed_dates"])] if x.get("proposed_dates") else [])
        ds += [t("dim", lang) + ": " + ", ".join(wd(d, lang) for d in x["open"]) + f' ({wd("NOT_ESTABLISHED", lang)})'] if x.get("open") else []
        items.append(f'<li data-received-record="{e(x["record"])}"><b>{e(x["subject"])} — {e(x["title"])}</b>: <span data-received-state="{e(x["state"])}">{e(ok[x["state"]][0 if fr else 1])}</span> · <span data-received-result="{e(x["result"])}">{e(wd(x["result"], lang))}</span><br>'
                     f'<span class="mut">{e(" · ".join(ds))}</span><br>' + "; ".join(f'<span data-quotation="{e(q)}">{e(qs[q][0 if fr else 1])}</span>' for q in dict.fromkeys(x["quotations"])) + "</li>")
    return f'<section data-received-dated="{len(rows)}"><h2>{e(h)}</h2><ul class=c>{"".join(items)}</ul></section>'


def _form(desk, lang, q, pid, rid) -> str:
    g = lambda k: EC._g(q, k); D_ = EC.docs(desk); kind = g("kind") or "EVENT"                # noqa: E731
    roles = (DE.ROLES if kind == "EVENT" else DE.DIMENSIONS + ("DOCUMENT_REPLACED",))
    opt = lambda cur, vals: '<option value="">—</option>' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(lb)}</option>' for v, lb in vals)      # noqa: E731
    dl = [(s_, f'{(d_["title"] or s_)[:70]} · {d_.get("published") or t("unk", lang)}') for s_, d_ in sorted(D_.items(), key=lambda kv: kv[1]["title"] or "")]
    filled = [i for i in range(1, DE.MAX_STATEMENTS + 1) if g(f"doc_{i}") or g(f"quote_{i}")]; n = min(DE.MAX_STATEMENTS, max(ROWS, (max(filled) + 1) if filled else 0))
    rrev = g("rrev") if rid and g("rrev").isdecimal() else ""                 # R03-42 wc: the version this change started from
    out = [V.hid("pid", pid) + (V.hid("rid", rid) if rid else "") + (V.hid("rrev", rrev) if rrev else ""), f'<div class="grid"><label>{e(t("type", lang))}<select name="kind">' + "".join(f'<option value="{k}"{" selected" if k == kind else ""}>{e(t(k, lang))}</option>' for k in DE.TYPES) + "</select></label>",
           "".join(f'<label>{e(t(k, lang))}<input name="{k}" value="{K.esc_exact(g(k))}" maxlength="120"></label>' for k in ("subject", "title")) + "</div>"]
    for i in range(1, n + 1):
        inp = lambda k, typ="text": f'<label>{e(t(k, lang))}<input name="{k}_{i}" type="{typ}" value="{K.esc_exact(g(f"{k}_{i}"))}"></label>'      # noqa: E731,B023
        body = f'<div class="grid"><label>{e(t("role", lang))}<select name="role_{i}">{opt(g(f"role_{i}"), [(r, wd(r, lang)) for r in roles])}</select></label><label>{e(t("doc", lang))}<select name="doc_{i}">{opt(g(f"doc_{i}"), dl)}</select></label>' + inp("quote") + inp("date", "date")
        body += (inp("value") if kind == "LISTING" else "") + f'<label>{e(t("rep", lang))}<select name="rep_{i}">{opt(g(f"rep_{i}"), dl)}</select></label></div>'
        out.append(f'<details{" open" if i == 1 or i in filled else ""}><summary>{e(t("stmt", lang))} {i}</summary>{body}</details>')
    return "".join(out) + f'<p><button name="go" value="1">{e(t("preview", lang))}</button> <button class="sec" name="go" value="">{e(t("show", lang))}</button></p>'


def prefill(body) -> dict:
    q = {"kind": body["type"], "subject": body["subject"], "title": body["title"]}
    for i, s in enumerate(body["statements"], 1):
        q.update({f"role_{i}": s["role"], f"value_{i}": s.get("value") or "", f"doc_{i}": s["source"]["doc_sha256"], f"date_{i}": s.get("event_date") or "", f"quote_{i}": s["quote"], f"rep_{i}": s.get("replaces") or ""})
    return q


def v_events(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]; cut = rec["body"].get("cutoff"); st = R.ResearchStore(desk.root)
    out = [f'<p>{e(t("lead", lang))}</p>']
    if EC._g(q, "id"):
        r_ = st.get(EC._g(q, "id"), int(EC._g(q, "rev")) if EC._g(q, "rev").isdecimal() else None); b = r_["body"]
        if b.get("schema") != DE.SCHEMA or b.get("project") != pid:
            raise DeltaRefusal("DATED_EVIDENCE", "not a dated record of this project")
        now = DE.evaluate(b, recheck(desk, b)); same = now["result_digest"] == DE.evaluate(b, {i: "CURRENT" for i in range(len(b["statements"]))})["result_digest"] and DE.evaluate(b)["result_digest"] == b["result"]["result_digest"]
        out.append(f'<section data-reopened="{e(r_["id"])}" data-reproduced="{int(same)}"><h2>{e(b["subject"])} — {e(b["title"])} ({e(r_["id"])} v{r_["revision"]})</h2><p{"" if same else " class=flash role=alert"}>{e(t("repro" if same else "norepro", lang))}</p>' + result_html(lang, b, now))
        if not same:
            out.append(f'<details><summary>{e(t("hist", lang))}</summary>{result_html(lang, b, b["result"])}</details>')
        link = K.href("/project/events", lang, dict(prefill(b), pid=pid, rid=r_["id"], rrev=str(r_["revision"])))   # R03-42 wc: an edit names the version it starts from
        out.append(f'<p><a href="{e(link)}">{e(t("edit", lang))}</a> · {V.a("/project/events", lang, t("new", lang), pid=pid)}</p></section>' + request_html(lang, pid, b, now, csrf))
    else:
        rid = EC._g(q, "rid")
        if EC._g(q, "go"):
            try:
                b = build(desk, q, cut); res = DE.evaluate(b); keep = "".join(V.hid(k, EC._g(q, k)) for k in sorted(q) if k not in ("lang", "csrf", "go", "token", "pid") and EC._g(q, k))
                out.append(f'<section data-preview="1"><h2>{e(b["subject"])} — {e(b["title"])}</h2>{result_html(lang, b, res)}<form method="post" action="{e(K.href("/project/events/save", lang, {}))}" data-save-offered="1">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{keep}{V.hid("token", _token(b, res))}<button>{e(t("save", lang))}</button></form></section>')
            except DeltaRefusal as exc:
                out.append(f'<p class="flash" role="alert" data-refused="{e(exc.code)}">{e(refusal(exc, lang))}</p>')
        out.append(f'{K.prg_open("/project/events", lang)}<input type="hidden" name="lang" value="{K.esc_exact(lang)}">{_form(desk, lang, q, pid, rid)}</form>')
    rows = []
    for r_ in saved(desk, pid):
        b = r_["body"]; now = DE.evaluate(b, recheck(desk, b)); at = now["at_cutoff"] or now["all_documents"]; s_ = at.get("outcome") or at.get("state")
        rows.append([f'<a data-saved="{e(r_["id"])}" href="{e(K.href("/project/events", lang, {"pid": pid, "id": r_["id"]}))}">{e(b["subject"])} — {e(b["title"])}</a>', e(t(b["type"], lang)), f'<span data-saved-state="{e(s_)}">{e(wd(s_, lang))}</span>'])
    out.append(K.table(t("saved", lang), ["", t("type", lang), t("st", lang)], rows, numeric_from=9) if rows else f'<h2>{e(t("saved", lang))}</h2><p>{e(t("none", lang))}</p>')
    return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


def post(desk, path, form, multi, lang, csrf):
    q = {k: [v] for k, v in form.items() if k not in ("csrf", "token")}
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]
        if path != "/project/events/save":
            return ("html", 404, b"not found")
        if not R.is_isolated(desk.root):
            raise DeltaRefusal("NOT_AN_ISOLATED_WORKSPACE", "drafts are saved only in an isolated workspace")
        b = build(desk, q, rec["body"].get("cutoff")); res = DE.evaluate(b)
        if _token(b, res) != form.get("token"):
            raise DeltaRefusal("PREVIEW_STALE", "the result changed since it was shown; nothing was saved")
        st = R.ResearchStore(desk.root); body = dict(b, project=pid, result=res, not_claimed=["owner acceptance", "that a passed date was a completion", "anything the quoted documents do not state"]); parent = None
        if form.get("rid"):
            parent = st.history(form["rid"])[-1]
            if parent["body"].get("schema") != DE.SCHEMA or parent["body"].get("project") != pid:
                raise DeltaRefusal("DATED_EVIDENCE", "not a dated record of this project")
            if parent["body"] == body:                                             # an unchanged repeat writes nothing
                return ("redirect", K.href("/project/events", lang, {"pid": pid, "id": parent["id"]}))
            if str(form.get("rrev") or "").isdecimal() and int(form["rrev"]) != parent["revision"]:
                # R03-42 wc (R0342-WC-EVENTS-01): an edit started from an older version replaced the newer one without a word (the newer
                # statements were dropped from the current view). A change is saved only on the version it started from.
                raise DeltaRefusal("EDIT_NOT_FROM_LATEST", f"this change started from version {form['rrev']}; version {parent['revision']} is the latest; nothing was saved")
        r_ = st.save("NOTE", body, parent=parent, name=f'{b["subject"]}: {b["title"]}')
        return ("redirect", K.href("/project/events", lang, {"pid": pid, "id": r_["id"]}))
    except (DeltaRefusal, KeyError, IndexError) as exc:
        msg = refusal(exc, lang) if isinstance(exc, DeltaRefusal) else str(exc)
        if not form.get("pid"):
            return ("html", 409, FV.shell(lang, t("h", lang), f'<p class="flash" role="alert">{e(msg)}</p>', {}))
        return ("html", 409, v_events(desk, lang, {k: v for k, v in q.items() if k != "go"}, csrf, flash=msg))

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T)
