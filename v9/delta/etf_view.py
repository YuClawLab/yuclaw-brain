"""Browser pages for dated ETF relationships and the coverage register (V10 R03-16 S4). Projects → a project → "ETF relationships" /
"Relations avec les FNB" and "Coverage register" / "Registre de couverture". Draft research only; no loss %, no forecast, no ranking."""
from __future__ import annotations

import json

from v9.delta import desk as K, etfrel as ER, fplan as F, funding_view as FV, project_view as V, research as R, rproject as P
from v9.delta.contracts import DeltaRefusal

e = K.esc
T = {"en": {"h": "ETF relationships", "lead": "Follow a company condition to the dated holdings of a fund: direct equity, held funds looked through only when dates, weight basis, identity, source bytes and availability agree, swaps as reference relationships, written options as a separate overlay. Known gross-long attribution only; no net exposure, ETF loss or price forecast.",
            "fund": "Fund", "company": "Company (issuer key)", "plan": "Company condition (funding plan)", "cutoff": "Research cutoff (date, UTC end of day)", "show": "Show the relationships", "save": "Save this link (draft)", "direct": "Direct", "indirect": "Through held funds",
            "unres": "Unresolved layers (not computed)", "unres_total": "Not attributed from these documents", "unres_root": "this fund", "unres_nested": "through held funds", "unres_note": "an unknown share, not a measure of exposure", "gaps": "Structural gaps", "overlay": "Separate overlays (no delta, never netted)", "gross": "Known gross-long attribution", "identity": "Identity level (weakest contributor)", "cond": "Company condition",
            "rel": "Relationship", "why": "Why the link exists", "saved": "Saved links", "cond_h": "Company condition", "stale": "stale: the condition or a holdings snapshot changed since it was saved", "current": "current", "none": "None.", "holdings": "Dated holdings snapshots in this project",
            "ch": "Coverage register", "clead": "Fixed inventories: seven briefs, sixteen company cards, ten ETFs and the 26-claim sample. Implementation, source evidence, date coverage, platform and owner acceptance are separate; owner acceptance is pending throughout.",
            "inv": "Inventory", "item": "Item", "impl": "Implementation", "src": "Source evidence", "dates": "Date coverage", "plat": "Platform", "own": "Owner acceptance", "next": "Next", "draft": "Draft only. No ETF loss percentage, price prediction or net derivative exposure is shown.",
            "cond_kind": "Company condition from", "PLAN": "a funding plan", "STATEMENT": "a quoted statement in a document", "cdoc": "Document holding the statement", "cq": "Quotation (must be in the document)", "cdate": "Date the statement refers to (read by you)",
            "cov_h": "Coverage of each snapshot", "ov_h": "Overlap of two snapshots", "ov_btn": "Compute the overlap", "ov_ok": "Overlap on {d} ({b}): {p} — sum over common issuers or listing lines of the smaller weight", "ov_no": "Not computed: {r}", "lines_h": "The fund's dated lines for this company",
            "ref_h": "Reference relationship (swap index constituent)", "ref_w": "index weight {w} in the reference index — a reference, not owned shares", "econ": "Economic exposure through the swap: unknown (not computed). It is not zero.",
            "assume": "Assumptions", "HOLDING_AT_CONDITION_DATE_UNKNOWN": "the fund's holding on {c} is not known: the holdings are dated {h}", "ISSUER_MAPPING_DECLARED": "the issuer mapping of the holding line is your declaration", "NO_CONDITION_DATE": "the statement's date is not given",
            "nclaim": "Not shown by this link", "nc": ["an ETF cash distribution", "a payment on the same day to the fund or its holders", "an ETF return", "an ETF loss percentage", "a price prediction", "net derivative exposure"], "shares": "shares", "stmt": "Statement"},
     "fr": {"h": "Relations avec les FNB", "lead": "Suivre une situation d'entreprise jusqu'aux avoirs datés d'un fonds : actions directes, fonds détenus examinés seulement si dates, base de pondération, identité, octets source et disponibilité concordent, swaps comme relations de référence, options vendues comme superposition séparée. Attribution brute longue connue seulement ; ni exposition nette, ni perte du FNB, ni prévision de prix.",
            "fund": "Fonds", "company": "Entreprise (clé d'émetteur)", "plan": "Situation de l'entreprise (plan de financement)", "cutoff": "Date limite de recherche (date, fin de journée UTC)", "show": "Afficher les relations", "save": "Enregistrer ce lien (brouillon)", "direct": "Directe", "indirect": "Par des fonds détenus",
            "unres": "Couches non résolues (non calculées)", "unres_total": "Non attribué d'après ces documents", "unres_root": "ce fonds", "unres_nested": "via les fonds détenus", "unres_note": "une part inconnue, pas une mesure d'exposition", "gaps": "Lacunes structurelles", "overlay": "Superpositions séparées (sans delta, jamais compensées)", "gross": "Attribution brute longue connue", "identity": "Niveau d'identité (le plus faible)", "cond": "Situation de l'entreprise",
            "rel": "Relation", "why": "Pourquoi le lien existe", "saved": "Liens enregistrés", "cond_h": "Situation de l’entreprise", "stale": "périmé : la situation ou un relevé d’avoirs a changé depuis l’enregistrement", "current": "à jour", "none": "Aucun.", "holdings": "Relevés d’avoirs datés de ce projet",
            "ch": "Registre de couverture", "clead": "Inventaires fixes : sept notes, seize fiches d'entreprise, dix FNB et l'échantillon de 26 affirmations. Mise en œuvre, preuve source, couverture des dates, plateforme et acceptation du propriétaire sont distinctes ; l'acceptation reste en attente partout.",
            "inv": "Inventaire", "item": "Élément", "impl": "Mise en œuvre", "src": "Preuve source", "dates": "Couverture des dates", "plat": "Plateforme", "own": "Acceptation du propriétaire", "next": "Suite", "draft": "Provisoire uniquement. Aucun pourcentage de perte de FNB, aucune prévision de prix ni exposition nette aux dérivés n'est affiché.",
            "cond_kind": "Situation de l'entreprise tirée", "PLAN": "d'un plan de financement", "STATEMENT": "d'un énoncé cité d'un document", "cdoc": "Document contenant l'énoncé", "cq": "Citation (doit figurer dans le document)", "cdate": "Date visée par l'énoncé (lue par vous)",
            "cov_h": "Couverture de chaque relevé", "ov_h": "Chevauchement de deux relevés", "ov_btn": "Calculer le chevauchement", "ov_ok": "Chevauchement au {d} ({b}) : {p} — somme, sur les émetteurs ou lignes communs, de la plus petite pondération", "ov_no": "Non calculé : {r}", "lines_h": "Lignes datées du fonds pour cette entreprise",
            "ref_h": "Relation de référence (constituant d'indice d'un swap)", "ref_w": "pondération {w} dans l'indice de référence — une référence, pas des actions détenues", "econ": "Exposition économique par le swap : inconnue (non calculée). Elle n'est pas nulle.",
            "assume": "Hypothèses", "HOLDING_AT_CONDITION_DATE_UNKNOWN": "la détention du fonds au {c} n'est pas connue : les avoirs sont datés du {h}", "ISSUER_MAPPING_DECLARED": "la correspondance d'émetteur de la ligne est votre déclaration", "NO_CONDITION_DATE": "la date de l'énoncé n'est pas indiquée",
            "nclaim": "Ce lien ne montre pas", "nc": ["une distribution en espèces du FNB", "un paiement le même jour au fonds ou à ses porteurs", "un rendement du FNB", "un pourcentage de perte du FNB", "une prévision de prix", "une exposition nette aux dérivés"], "shares": "actions", "stmt": "Énoncé"}}
WORDS = {"en": {"DIRECT": "direct holding", "INDIRECT": "through a verified held fund", "REFERENCE_ONLY": "reference only (swap index constituent)", "NO_TRACED_LINK": "no traced link (a gap, not 'no exposure')", "SWAP_BASED_CHILD": "the held fund is swap-based: numeric look-through stops",
                "SWAP_REFERENCE": "swap: index constituents are references, not owned shares", "ISSUER": "issuer", "SHARE_CLASS": "share class", "UNMATCHED": "unmatched"},
         "fr": {"DIRECT": "détention directe", "INDIRECT": "par un fonds détenu vérifié", "REFERENCE_ONLY": "référence seulement (constituant d'indice d'un swap)", "NO_TRACED_LINK": "aucun lien retracé (une lacune, pas une absence d'exposition)", "SWAP_BASED_CHILD": "le fonds détenu repose sur un swap : l'examen chiffré s'arrête",
                "SWAP_REFERENCE": "swap : les constituants d'indice sont des références, pas des actions détenues", "ISSUER": "émetteur", "SHARE_CLASS": "catégorie de parts", "UNMATCHED": "non apparié"}}


WHY = {"en": {"CHILD_POSITION_NOT_IDENTIFIED": "the held fund's other positions are not identified", "ROOT_POSITION_NOT_IDENTIFIED": "this fund's own other positions are not identified", "HOLDINGS_DATE_DIFFERS": "the held fund's holdings date differs", "WEIGHT_BASIS_DIFFERS": "the weight basis differs",
               "FUND_SHARE_CLASS_DIFFERS": "the held fund's share class differs", "CHILD_SOURCE_BYTES_NOT_SUPPLIED": "the held fund's source document was not supplied", "CHILD_HOLDINGS_NOT_SUPPLIED": "the held fund's holdings were not supplied",
               "DEPTH_CAP": "look-through depth limit reached", "NOT_AVAILABLE_BY_CUTOFF": "a document was not available by the research cutoff"},
       "fr": {"CHILD_POSITION_NOT_IDENTIFIED": "les autres positions du fonds détenu ne sont pas identifiées", "ROOT_POSITION_NOT_IDENTIFIED": "les autres positions de ce fonds ne sont pas identifiées", "HOLDINGS_DATE_DIFFERS": "la date des avoirs du fonds détenu diffère", "WEIGHT_BASIS_DIFFERS": "la base de pondération diffère",
               "FUND_SHARE_CLASS_DIFFERS": "la catégorie de parts du fonds détenu diffère", "CHILD_SOURCE_BYTES_NOT_SUPPLIED": "le document source du fonds détenu n'a pas été fourni", "CHILD_HOLDINGS_NOT_SUPPLIED": "les avoirs du fonds détenu n'ont pas été fournis",
               "DEPTH_CAP": "limite de profondeur atteinte", "NOT_AVAILABLE_BY_CUTOFF": "un document n'était pas disponible à la date limite"}}


NB = "\u00a0"


def _frnb(v):
    """R03-42 wf (WF-04): French typography for this page's own phrase tables: a no-break space before ; : ! ? (English untouched)."""
    import re as _re
    if isinstance(v, str):
        return _re.sub(r"(?<=\S) ([:;!?])(?=\s|$)", NB + r"\1", v)
    if isinstance(v, list):
        return [_frnb(x) for x in v]
    return v


for _tbl in (T, WORDS, WHY):
    _tbl["fr"] = {k: _frnb(v) for k, v in _tbl["fr"].items()}


def _col(lang) -> str:
    return NB + ":" if lang == "fr" else ":"


def _semi(lang) -> str:
    return NB + ";" if lang == "fr" else ";"


def why_rel(rel, lang):
    en = {"DIRECT": "the fund's dated holdings list the company's equity directly", "INDIRECT": "a verified held fund lists the company's equity", "REFERENCE_ONLY": "the company is an index constituent referenced by a swap (not owned shares)", "NO_TRACED_LINK": "no link is traced in the supplied dated documents: a gap, not 'no exposure'"}
    fr = {"DIRECT": "les avoirs datés du fonds listent directement les actions de l’entreprise", "INDIRECT": "un fonds détenu vérifié liste les actions de l’entreprise", "REFERENCE_ONLY": "l’entreprise est un constituant d’indice référencé par un swap (pas des actions détenues)", "NO_TRACED_LINK": "aucun lien retracé dans les documents datés fournis\u00a0: une lacune, pas une absence d’exposition"}
    return _frnb(fr.get(rel, rel)) if lang == "fr" else en.get(rel, rel)


def why_txt(code, lang):
    import re as _re
    W = WHY["fr" if lang == "fr" else "en"]; head, _, rest = code.partition(" ")
    if head.endswith("_NOT_AVAILABLE_BY_CUTOFF"):
        return f'{W["NOT_AVAILABLE_BY_CUTOFF"]} ({head.split("_NOT_AVAILABLE")[0]})'
    return W.get(head, head.lower().replace("_", " ")) + (f" {rest}" if rest else "")


INV = {"en": {"BRIEF": "brief", "COMPANY_CARD": "company card", "ETF": "ETF", "DEEP_CASE": "deep case", "CLAIM_SAMPLE_26": "26-claim sample"},
       "fr": {"BRIEF": "note", "COMPANY_CARD": "fiche d'entreprise", "ETF": "FNB", "DEEP_CASE": "cas approfondi", "CLAIM_SAMPLE_26": "échantillon de 26 affirmations"}}
CODEWORDS = {"en": {"NOT_IN_THIS_WORKSPACE": "not in this workspace", "NOT_RECONCILED": "not reconciled", "SEE_CATALOG": "see the catalog", "INCOMPLETE": "incomplete", "NOT_AUDITED": "not audited", "NOT_STATED": "not stated", "MISSING": "missing", "PARTIAL": "partial",
                     "MAC_NOT_VERIFIED": "Mac not verified", "AS_RECORDED": "as recorded", "SAMPLE": "sample", "IDENTITY_ONLY": "identity only", "MATCHED": "matched", "UNRESOLVED": "unresolved", "PENDING": "pending"},
             "fr": {"NOT_IN_THIS_WORKSPACE": "absent de cet espace", "NOT_RECONCILED": "non rapproché", "SEE_CATALOG": "voir le catalogue", "INCOMPLETE": "incomplet", "NOT_AUDITED": "non audité", "NOT_STATED": "non indiqué", "MISSING": "manquant", "PARTIAL": "partiel",
                     "MAC_NOT_VERIFIED": "Mac non vérifié", "AS_RECORDED": "tel qu'enregistré", "SAMPLE": "échantillon", "IDENTITY_ONLY": "identité seulement", "MATCHED": "concordant", "UNRESOLVED": "non résolu", "PENDING": "en attente"}}


# R03-44 yj (YJ-COVERAGE-EN-01): the coverage register's fixed English phrases (etfrel.coverage, built at each request) were shown in English
# on the French page; codes keep going through human(), the stored/JSON rows are unchanged
COV_FR = {"Linux only; MAC_NOT_VERIFIED": "Linux seulement ; Mac non vérifié", "Linux only": "Linux seulement",
          "IMPLEMENTED (brief and evidence pages exist)": "MIS EN ŒUVRE (les pages de note et de preuves existent)", "IMPLEMENTED (card)": "MIS EN ŒUVRE (fiche)",
          "IMPLEMENTED (typed positions and bounded look-through, R03-16)": "MIS EN ŒUVRE (positions typées et transparence bornée, R03-16)", "IMPLEMENTED (case pages)": "MIS EN ŒUVRE (pages de cas)",
          "machine-assisted checker (not a human review)": "vérificateur assisté par machine (pas une revue humaine)",
          "CATALOG_SNAPSHOT (historical, not replaced by today's observations)": "instantané du catalogue (historique, non remplacé par les observations d'aujourd'hui)",
          "a complete source-backed brief (not promised by R03-16's bounded reading)": "une note complète fondée sur les sources (non promise par la lecture bornée de R03-16)",
          "open the real desk's catalog (read-only) to see this card": "ouvrir le catalogue du bureau réel (lecture seule) pour voir cette fiche",
          "a full card audit (not promised by R03-16's bounded reading)": "un audit complet de la fiche (non promis par la lecture bornée de R03-16)",
          "load the dated holdings statement into typed positions (held funds, swaps and options typed) and verify identity":
              "charger le relevé daté des positions en positions typées (fonds détenus, swaps et options typés) et vérifier l'identité",
          "owner decisions on the pending drafts": "décisions du propriétaire sur les brouillons en attente", "owner decisions listed in the handoff": "décisions du propriétaire énumérées dans la passation"}


def cov_txt(v, lang):
    return COV_FR[v] if lang == "fr" and isinstance(v, str) and v in COV_FR else human(v, lang)


def human(v, lang):
    """Plain words for a stored code (the code itself stays in data attributes)."""
    import re as _re
    v = str(v); L = "fr" if lang == "fr" else "en"
    return _re.sub(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b", lambda m: CODEWORDS[L].get(m.group(0), FV.wd(m.group(0), lang) if FV.wd(m.group(0), lang) != m.group(0) else m.group(0).lower().replace("_", " ")), v)


def t(k, lang):
    return T["fr" if lang == "fr" else "en"][k]


def wd(k, lang):
    return WORDS["fr" if lang == "fr" else "en"].get(str(k), FV.wd(k, lang))


def _snaps(desk, pid):
    st = R.ResearchStore(desk.root)
    return {r["body"]["fund"]: r for r in st.current("ETF_HOLDINGS") if r["body"].get("project") == pid}


def _pct(v, lang):
    from decimal import Decimal as D
    s_ = format((D(v) * 100).normalize(), "f")
    return (s_.replace(".", ",") if lang == "fr" else s_) + (" %" if lang == "fr" else "%")


def ov_limit(lang) -> str:
    """R03-42 wf (WF-03): the overlap's standing limitation in the page language (English text unchanged)."""
    return ("les lignes connues seulement par leur ligne de cotation ne sont pas regroupées entre bourses\u00a0; le chevauchement via des doubles inscriptions non appariées peut être sous-estimé"
            if lang == "fr" else "lines keyed only by listing line are not merged across exchanges; overlap through unmapped dual listings may be understated")


def ov_reasons(ov, lang) -> str:
    """R03-42 wf (WF-03): why an overlap is not computed, in the page language; the stored English reasons are used when no codes exist."""
    if lang != "fr" or not ov.get("reason_codes"):
        return "; ".join(ov["reasons"])
    cov = {"PARTIAL": "partiel", "UNSTATED": "non indiqué", "COMPLETE": "complet"}
    fr = {"NOT_COMPLETE": lambda c: f'{c["fund"]}\u00a0: relevé {cov.get(c["coverage"], c["coverage"])} ({c["as_of"]})',
          "NOT_ORDINARY_HOLDINGS": lambda c: f'{c["fund"]}\u00a0: détient {", ".join(c["types"])} (une exposition économique n’est pas une position ordinaire)',
          "DATES_DIFFER": lambda c: f'dates de relevé différentes {c["a"]} et {c["b"]}', "BASES_DIFFER": lambda c: f'bases de pondération différentes {c["a"]} et {c["b"]}'}
    from v9.delta.etfrel import WEIGHT_REASONS
    for key, (_, message) in WEIGHT_REASONS.items():
        fr[key] = lambda c, msg=message: f'{c["fund"]} — {msg}'
    return "\u00a0; ".join(fr[c["code"]](c) if c.get("code") in fr else r for c, r in zip(ov["reason_codes"], ov["reasons"]))


def ov_unattributed(ov, lang) -> str:
    """R03-42 wf (WF-02): weight a document leaves unattributed is shown beside the overlap, with the most it can hide."""
    u = ov.get("unattributed")
    if not u:
        return ""
    parts = ", ".join(f"{f} {_pct(v, lang)}" for f, v in sorted(u.items())); m = _pct(ov["understated_by_at_most"], lang)
    txt = (f"Non attribué par le document\u00a0: {parts}. Le chevauchement ne compte que les lignes attribuées\u00a0; il peut être sous-estimé d’au plus {m}."
           if lang == "fr" else f"Not attributed by the document: {parts}. The overlap counts attributed lines only; it can be understated by at most {m}.")
    return f'<p class="flash" data-overlap-unattributed="{e(ov["understated_by_at_most"])}">{e(txt)}</p>'


def view_html(lang, v, link=None) -> str:
    swap_only = not v["direct"] and not v["indirect"] and any(g["kind"] in ("SWAP_REFERENCE", "SWAP_BASED_CHILD") for g in v["structural_gaps"])   # R03-26 W02: never shown as a zero exposure
    gtxt = (("aucune détention tracée dans ces documents\u00a0; l’exposition par swap est inconnue (pas nulle)" if lang == "fr" else "none traced in these documents; exposure through swaps is unknown (not zero)") if swap_only
            else f'{_pct(v["gross_long_known"], lang)} ({t("direct", lang)} {_pct(v["direct_total"], lang)}, {t("indirect", lang)} {_pct(v["indirect_total"], lang)})')
    out = [f'<p data-gross="{e(v["gross_long_known"])}"{" data-gross-unknown-swap=1" if swap_only else ""}><strong>{e(t("gross", lang))}{_col(lang)}</strong> {e(_frnb(gtxt) if lang == "fr" else gtxt)} — {e(v["weight_basis"])}, {e(v["as_of"])}</p>',
           f'<p data-identity="{e(v["identity_level"] or "")}">{e(t("identity", lang))}{_col(lang)} {e(wd(v["identity_level"], lang) if v["identity_level"] else "—")}</p>']
    out.append(f'<section><h3>{e(t("unres", lang))}</h3><ul class=c>' + ("".join(f'<li data-unresolved-w="{e(u["weight"])}">{e(" → ".join(u["at"]))}{_col(lang)} {_pct(u["weight"], lang)} — {e("; ".join(why_txt(x, lang) for x in u["why"]))}</li>' for u in v["unresolved"]) or f'<li>{e(t("none", lang))}</li>') + "</ul>"
               + (f'<p data-unresolved-total="{e(v["unresolved_total"])}" data-unresolved-root="{e(v.get("unresolved_root_total", ""))}" data-unresolved-nested="{e(v.get("unresolved_nested_total", ""))}">{e(t("unres_total", lang))}{_col(lang)} {_pct(v["unresolved_total"], lang)} ({e(t("unres_root", lang))} {_pct(v.get("unresolved_root_total", "0"), lang)}, {e(t("unres_nested", lang))} {_pct(v.get("unresolved_nested_total", "0"), lang)}) — {e(t("unres_note", lang))}</p>' if v["unresolved"] else "")   # R03-18 F03
               + "</section>")
    out.append(f'<section><h3>{e(t("gaps", lang))}</h3><ul class=c>' + ("".join(f'<li data-gap="{e(g["kind"])}">{e(" → ".join(g["at"]))}{_col(lang)} {e(wd(g["kind"], lang))}</li>' for g in v["structural_gaps"]) or f'<li>{e(t("none", lang))}</li>') + "</ul></section>")
    if v["overlays"]:
        out.append(f'<section><h3>{e(t("overlay", lang))}</h3><ul class=c>' + "".join(f'<li data-overlay="{e(o["market_value_weight"])}">{e(" → ".join(o["at"]))}{_col(lang)} {_pct(o["market_value_weight"], lang)}</li>' for o in v["overlays"]) + "</ul></section>")
    if link:
        c = link["condition"] or {}
        if c.get("kind") == "DOCUMENT_STATEMENT":                              # R03-26 W02: a quoted statement (its date is the user's reading)
            st_ = c["statement"]; qq = f'«{NB}{st_["quote"]}{NB}»' if lang == "fr" else f'“{st_["quote"]}”'
            ctext = f'{t("stmt", lang)}{_col(lang)} {qq} — {st_.get("title") or ""} ({st_.get("published") or ""})' + (f'{_semi(lang)} {t("cdate", lang)}{_col(lang)} {c["event_date"]}' if c.get("event_date") else "")
        else:
            ctext = (f'{(c.get("plan") or {}).get("id", "")} v{(c.get("plan") or {}).get("revision", "")} — {FV.wd(c.get("claim"), lang)}; ' + "; ".join(f"{k}: {FV.wd(v, lang)}" for k, v in (c.get("states") or {}).items())) if c else "—"
        out.append(f'<section data-link="{e(link["relationship"])}"><h3>{e(t("rel", lang))}{_col(lang)} {e(wd(link["relationship"], lang))}</h3><p>{e(t("why", lang))}{_col(lang)} {e(why_rel(link["relationship"], lang))}</p><p data-condition-claim="{e(c.get("claim") or "")}">{e(t("cond", lang))}{_col(lang)} {e(ctext)}</p></section>')
    return "".join(out)


def _condition(desk, plan_id):
    """The company condition: the plan's latest version, its result and claim under the CURRENT source-context states."""
    from v9.delta import workspace as w
    st = R.ResearchStore(desk.root); r_ = st.history(plan_id)[-1]; body = F.plan_body(r_); ctx = FV._ctx(desk, body); res = F.run(body, context_states=ctx)
    c = {"plan": {"id": r_["id"], "revision": r_["revision"]}, "claim": res["claim"]["state"], "states": res["obligation_states"], "result_digest": res["result_digest"], "currency": res.get("currency"),
         "source_contexts": [{"item": x["item"], "state": x["state"]} for x in ctx]}
    c["condition_digest"] = w.digest({k: c[k] for k in ("claim", "states", "result_digest", "source_contexts")})          # record ids are references, not content
    return c


def _stmt_condition(desk, sha, quote, cdate, company):
    """R03-26 W02: a company condition quoted from a document pinned in this workspace (the quotation must be found in its bytes)."""
    from v9.delta import etfcmp_view as EC
    from v9.delta import workspace as w
    raw = EC._open(desk, sha)
    if raw is None:
        raise DeltaRefusal("NO_DOCUMENT", "the statement's document is not on file")
    if not quote or not EC.quote_found(desk, raw, quote):
        raise DeltaRefusal("QUOTE_NOT_IN_SOURCE", "the statement's quotation is not in the document")
    d_ = EC.docs(desk).get(sha, {})
    c = {"kind": "DOCUMENT_STATEMENT", "issuer": company, "claim": "STATEMENT_QUOTED", "states": {}, "statement": {"doc_sha256": sha, "quote": EC._norm(quote), "found": True, "title": d_.get("title"), "url": d_.get("url"), "published": d_.get("published")},
         "event_date": cdate or None, "event_date_basis": "READ_BY_USER" if cdate else None}
    c["condition_digest"] = w.digest({k: c[k] for k in ("kind", "issuer", "statement", "event_date")})
    return c


def _cond_from(desk, q):
    if V.q1(q, "cond") == "STATEMENT":
        return _stmt_condition(desk, V.q1(q, "csha"), V.q1(q, "cq"), V.q1(q, "cdate"), V.q1(q, "company"))
    return _condition(desk, V.q1(q, "plan")) if V.q1(q, "plan") else {}


def _current_condition(desk, c):
    try:
        if (c or {}).get("kind") == "DOCUMENT_STATEMENT":
            return _stmt_condition(desk, c["statement"]["doc_sha256"], c["statement"]["quote"], c.get("event_date"), c.get("issuer"))
        return _condition(desk, c["plan"]["id"]) if (c or {}).get("plan") else None
    except DeltaRefusal:
        return {"condition_digest": "UNAVAILABLE"}


def deps(snaps: dict, fund: str) -> set:
    """R03-26 W03 (R0326-STALE-02): the snapshots a link's view depends on — its fund and the held funds a look-through can traverse
    (depth <= etfrel.MAX_DEPTH). A change to any other snapshot of the project does not make the link stale."""
    out, todo = set(), [(fund, 0)]
    while todo:
        f, dep = todo.pop()
        if f in out or f not in snaps:
            continue
        out.add(f)
        if dep < ER.MAX_DEPTH:
            todo += [(p["fund"], dep + 1) for p in (snaps[f].get("positions") or []) if p.get("type") == "HELD_FUND" and p.get("fund")]
    return out


def details(snaps: dict, fund: str, company: str, cond: dict | None) -> dict:
    """The dated lines behind a link and the assumptions it carries. Reads the stored snapshot only; nothing is computed beyond it."""
    s = snaps.get(fund) or {}; lines = []; refs = []; assume = []
    for p in s.get("positions") or []:
        if p["type"] == "DIRECT_EQUITY" and p.get("issuer") == company:
            lines.append({k: p.get(k) for k in ("weight", "shares", "market_value", "line", "name", "ticker", "issuer_mapping")})
            if p.get("issuer_mapping") == "USER_DECLARED" and "ISSUER_MAPPING_DECLARED" not in assume:
                assume.append("ISSUER_MAPPING_DECLARED")
        if p["type"] == "SWAP":
            for c in p.get("index_constituents") or []:
                if c.get("issuer") == company:
                    refs.append({"swap": p.get("name"), "swap_weight": p.get("weight"), "index_weight": c.get("weight"), "relationship": "REFERENCE_INDEX_CONSTITUENT"})
                    if c.get("issuer_mapping") == "USER_DECLARED" and "ISSUER_MAPPING_DECLARED" not in assume:
                        assume.append("ISSUER_MAPPING_DECLARED")
    ed = (cond or {}).get("event_date")
    if cond and (cond.get("kind") == "DOCUMENT_STATEMENT"):
        if not ed:
            assume.append("NO_CONDITION_DATE")
        elif ed != s.get("as_of"):
            assume.append("HOLDING_AT_CONDITION_DATE_UNKNOWN")
    return {"holdings_as_of": s.get("as_of"), "condition_date": ed, "lines": lines, "references": refs, "economic_exposure_through_swaps": "UNKNOWN" if any(p["type"] == "SWAP" for p in s.get("positions") or []) else None, "assumptions": assume,
            "not_claimed": ["an ETF cash distribution", "a same-day payment to the fund or its holders", "an ETF return", "an ETF loss percentage", "a price prediction", "net derivative exposure"]}


def details_html(lang, dt) -> str:
    pc = lambda v: K.num(str(__import__("decimal").Decimal(v) * 100), lang, 2) + (" %" if lang == "fr" else "%")
    out = []
    if dt["lines"]:
        out.append(f'<h3>{e(t("lines_h", lang))} ({e(dt["holdings_as_of"])})</h3><ul class=c>' + "".join(f'<li data-line-weight="{e(l_["weight"])}" data-line-shares="{e(l_.get("shares") or "")}">{e(l_.get("name") or "")} · {e(l_.get("line") or "")} · {pc(l_["weight"])}' + (f' · {e(l_["shares"])} {e(t("shares", lang))}' if l_.get("shares") else "") + "</li>" for l_ in dt["lines"]) + "</ul>")
    if dt["references"]:
        out.append(f'<h3>{e(t("ref_h", lang))}</h3><ul class=c>' + "".join(f'<li data-ref-index-weight="{e(r_["index_weight"])}">{e(r_.get("swap") or "")}{_col(lang)} {e(t("ref_w", lang).format(w=pc(r_["index_weight"])))}</li>' for r_ in dt["references"]) + "</ul>")
    if dt["economic_exposure_through_swaps"]:
        out.append(f'<p data-economic-exposure="UNKNOWN"><strong>{e(t("econ", lang))}</strong></p>')
    if dt["assumptions"]:
        out.append(f'<p>{e(t("assume", lang))}{_col(lang)}</p><ul class=c>' + "".join(f'<li data-assumption="{e(a_)}">{e(t(a_, lang).format(c=dt["condition_date"], h=dt["holdings_as_of"]))}</li>' for a_ in dt["assumptions"]) + "</ul>")
    out.append(f'<p>{e(t("nclaim", lang))}{_col(lang)}</p><ul class=c data-not-claimed="1">' + "".join(f"<li>{e(x_)}</li>" for x_ in T["fr" if lang == "fr" else "en"]["nc"]) + "</ul>")
    return "".join(out)


def v_etf(desk, lang, q, csrf, flash=None):
    if V.q1(q, "act") == "recheck":                                           # R03-39 wc (T10): recheck a stale link, save a new version
        return v_recheck(desk, lang, q, csrf, flash)
    rec = V._pid(desk, q); pid = rec["id"]; st = R.ResearchStore(desk.root); snaps = _snaps(desk, pid)
    out = [f'<h1>{e(t("h", lang))}</h1><p>{e(t("lead", lang))}</p>', f'<p class="banner">{e(t("draft", lang))}</p>', f'<nav>{V.a("/project/coverage", lang, t("ch", lang), pid=pid)}</nav>']
    if not snaps:                                                             # R03-49 wj (R0349-WJ-ETFEMPTY-01): the empty state says what to do
        fr_ = lang == "fr"
        out.append(f'<p data-etf-empty="1">{e("Aucun relevé d’avoirs daté dans ce projet pour l’instant. Lisez d’abord le relevé d’avoirs d’un fonds à partir d’un document archivé, puis revenez ici pour le rapprocher d’une situation d’entreprise." if fr_ else "No dated holdings snapshot in this project yet. First read a fund’s holdings statement from an archived document, then come back here to relate it to a company condition.")}</p>'
                   f'<p>{V.a("/project/holdings", lang, "Lire un relevé d’avoirs" if fr_ else "Read a holdings statement", pid=pid)}</p>')
        return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    out.append(f'<p>{e(t("holdings", lang))}{_col(lang)} ' + ", ".join(e(f'{f} ({r["body"]["as_of"]}, {r["body"]["weight_basis"]})') for f, r in sorted(snaps.items())) + "</p>")
    from v9.delta import etfcmp_view as EC, holdings_view as HV                       # R03-26 W03: coverage of each snapshot and an overlap of two
    out.append(f'<section data-coverage="1"><h2>{e(t("cov_h", lang))}</h2>' + "".join(HV.coverage_html(lang, ER.coverage_summary(r["body"]), r["body"]) for f, r in sorted(snaps.items())) + "</section>")
    fl = sorted(snaps); ova, ovb = V.q1(q, "ova") or (fl[0] if fl else ""), V.q1(q, "ovb") or (fl[1] if len(fl) > 1 else "")
    osel = lambda name, cur: f'<select name="{name}">' + "".join(f'<option value="{K.esc_exact(f)}"{" selected" if f == cur else ""}>{e(f)}</option>' for f in fl) + "</select>"
    ov_html = ""
    if V.q1(q, "ov") and ova in snaps and ovb in snaps and ova != ovb:
        ov = ER.overlap(snaps[ova]["body"], snaps[ovb]["body"])
        ov_html = (f'<p data-overlap="{e(ov["overlap"])}" data-overlap-state="COMPUTED">{e(t("ov_ok", lang).format(d=ov["as_of"], b=ov["weight_basis"], p=_pct(ov["overlap"], lang)))}</p><p class="mut">{e(ov_limit(lang) if lang == "fr" else ov["limitation"])}</p>' + ov_unattributed(ov, lang) if ov["status"] == "COMPUTED"
                   else f'<p data-overlap-state="REFUSED">{e(t("ov_no", lang).format(r=ov_reasons(ov, lang)))}</p>')
    out.append(f'<section><h2>{e(t("ov_h", lang))}</h2>' + V.fm("/project/etf", lang, V.hid("pid", pid) + V.hid("ov", "1") + f'<label>A{osel("ova", ova)}</label><label>B{osel("ovb", ovb)}</label>', csrf, button=t("ov_btn", lang), method="prg") + ov_html + "</section>")
    plans = [r_ for r_ in st.current("FUNDING_PLAN") if r_["body"].get("project") == pid]
    fund = V.q1(q, "fund") or sorted(snaps)[0]; comp = V.q1(q, "company") or "Q"; plan_id = V.q1(q, "plan") or (plans[0]["id"] if plans else "")
    sel = lambda name, vals, cur: f'<select name="{name}">' + "".join(f'<option value="{K.esc_exact(v)}"{" selected" if v == cur else ""}>{e(lb)}</option>' for v, lb in vals) + "</select>"
    out.append(V.fm("/project/etf", lang, V.hid("pid", pid) + V.hid("go", "1") + f'<label>{e(t("fund", lang))}{sel("fund", [(f, f) for f in sorted(snaps)], fund)}</label><label>{e(t("company", lang))}<input name="company" value="{K.esc_exact(comp)}"></label>'
                    + f'<label>{e(t("cond_kind", lang))}{sel("cond", [("PLAN", t("PLAN", lang)), ("STATEMENT", t("STATEMENT", lang))], V.q1(q, "cond") or "PLAN")}</label>'
                    + f'<label>{e(t("plan", lang))}{sel("plan", [("", "—")] + [(r_["id"], r_["name"]) for r_ in plans], plan_id)}</label><label>{e(t("cutoff", lang))}<input type="date" name="cutoff" value="{K.esc_exact(V.q1(q, "cutoff"))}"></label>'
                    + f'<label>{e(t("cdoc", lang))}{sel("csha", [("", "—")] + [(s_, (d_["title"] or s_)[:80]) for s_, d_ in sorted(EC.docs(desk).items(), key=lambda kv: kv[1]["title"] or "")], V.q1(q, "csha"))}</label><label>{e(t("cq", lang))}<input name="cq" value="{K.esc_exact(V.q1(q, "cq"))}"></label><label>{e(t("cdate", lang))}<input type="date" name="cdate" value="{K.esc_exact(V.q1(q, "cdate"))}"></label>', csrf, button=t("show", lang), method="prg"))
    if V.q1(q, "go"):
        cut = {"date": V.q1(q, "cutoff"), "calendar": "UTC_END_OF_DAY"} if V.q1(q, "cutoff") else None
        v = ER.look_through({f: r["body"] for f, r in snaps.items()}, fund, comp, cutoff=cut)
        try:
            cond = _cond_from(desk, q)
        except DeltaRefusal as exc:
            cond = None; out.append(f'<p class="flash" role="alert" data-refused="{e(exc.code)}">{e(FV.refusal(exc, lang) if exc.code not in ("QUOTE_NOT_IN_SOURCE", "NO_DOCUMENT") else ("Citation introuvable dans le document : rien n’a été enregistré." if lang == "fr" else "The quotation is not in the document: nothing was saved."))}</p>')
        link = ER.company_link(v, cond) if cond else (ER.company_link(v, {}) if V.q1(q, "cond") == "STATEMENT" else None)
        dt = details({f: r["body"] for f, r in snaps.items()}, fund, comp, cond)
        keep = "".join(V.hid(k, V.q1(q, k)) for k in ("fund", "company", "plan", "cutoff", "cond", "csha", "cq", "cdate") if V.q1(q, k))
        out.append(f'<section data-view="1" data-relationship="{e((link or ER.company_link(v, {}))["relationship"])}"><h2>{e(fund)} — {e(comp)}</h2>{view_html(lang, v, link)}{details_html(lang, dt)}'
                   + (f'<form method="post" action="{e(K.href("/project/etf/save", lang, {}))}" data-save-offered="1">{V.hid("csrf", csrf)}{V.hid("pid", pid)}{keep}<button>{e(t("save", lang))}</button></form>' if cond is not None else "") + "</section>")
    links = [r_ for r_ in st.current("COMPANY_LINK") if r_["body"].get("project") == pid]
    if links:
        rows = []
        from v9.delta.contracts import later_version
        for r_ in links:
            b = r_["body"]
            if later_version("company-etf-link", b.get("schema")):             # R03-40 wc: saved by a later build: named, not read as /1, no state computed
                fr_ = lang == "fr"
                msg = (f"enregistré au format {b.get('schema')}, une version plus récente que celle que cette version lit (yuclaw.company-etf-link/1). Rien n’en a été lu ni calculé. Ouvrez-le avec la version de YUCLAW qui l’a enregistré, ou une plus récente."
                       if fr_ else f"saved as {b.get('schema')}, a later version than this build reads (yuclaw.company-etf-link/1). Nothing was read or calculated from it. Open it with the version of YUCLAW that saved it, or a later one.")
                rows.append([e(r_["id"]), f'<span data-link-state="UNSUPPORTED_VERSION">{e(msg)}</span>', "", "", ""]); continue
            ls = link_state(desk, b, snaps)
            rows.append([e(r_["id"]), e(f'{b["fund"]} — {b["company"]}'), e(wd(b["relationship"], lang)), condition_link_html(lang, pid, b),
                         f'<span data-link-state="{ls["state"]}">{e(t("stale", lang) if ls["state"] == "STALE" else t("current", lang))}</span>' + reasons_html(lang, ls, pid=pid, rid=r_["id"], statement=(b.get("condition") or {}).get("kind") == "DOCUMENT_STATEMENT")])
        out.append(K.table(t("saved", lang), ["Id", t("fund", lang), t("rel", lang), t("cond_h", lang), ""], rows, numeric_from=9))
    return FV.shell(lang, t("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


# ---------------------------------------------------------------- R03-38 W07: why a saved company-to-fund link is stale, and where its condition lives
LSW = {"en": {"CONDITION_CHANGED": "the company condition changed (a new plan version, or a source context of the plan changed state)", "CONDITION_UNAVAILABLE": "the condition can no longer be rechecked (its plan or document is not on file)",
              "NEWER_COMPANY_DOCUMENT": "a newer copy of the statement's document arrived from the same address ({sha}, published {pub}): the quoted company evidence may have changed",
              "HOLDINGS_CHANGED": "the dated holdings of {fund} changed (v{old} saved, v{new} now)", "HOLDINGS_REMOVED": "the holdings snapshot of {fund} is no longer in this project",
              "open_plan": "open the funding plan", "open_doc": "open the quoted document", "no_cond": "no company condition saved"},
       "fr": {"CONDITION_CHANGED": "la situation de l’entreprise a changé (nouvelle version du plan, ou un contexte source du plan a changé d’état)", "CONDITION_UNAVAILABLE": "la situation ne peut plus être revérifiée (son plan ou son document n’est pas au dossier)",
              "NEWER_COMPANY_DOCUMENT": "une copie plus récente du document de l’énoncé est arrivée à la même adresse ({sha}, publiée le {pub})\u00a0: la preuve citée sur l’entreprise a pu changer",
              "HOLDINGS_CHANGED": "les avoirs datés de {fund} ont changé (v{old} enregistrée, v{new} maintenant)", "HOLDINGS_REMOVED": "le relevé d’avoirs de {fund} n’est plus dans ce projet",
              "open_plan": "ouvrir le plan de financement", "open_doc": "ouvrir le document cité", "no_cond": "aucune situation d’entreprise enregistrée"}}
LSW["fr"] = {k: _frnb(v) for k, v in LSW["fr"].items()}                       # R03-42 wf (WF-04)


def newer_copies(desk, sha: str) -> list:
    """Other archived documents retrieved from the same address as `sha` whose recorded publication (or, failing that, retrieval) is later.
    A copy with identical bytes is the same document and never counts."""
    from v9.delta import srcindex as SI
    idx = SI.load(desk.root) or {"documents": {}}; dd = idx["documents"].get(sha) or {}
    mine = SI.snapshots(desk.root, next((ev["url"] for ev in dd.get("events") or [] if ev.get("url")), "")) if dd.get("events") else []
    me = next((x for x in mine if x["sha256"] == sha), None)
    if me is None:
        return []
    key = lambda x: (x.get("available_at") or "", x.get("retrieved_at") or "")
    return [x for x in mine if x["sha256"] != sha and key(x) > key(me)]


def link_state(desk, b: dict, snaps: dict) -> dict:
    """CURRENT or STALE for one saved company-to-fund link, with every reason: the condition recomputed now (plan) or rechecked on its pinned
    bytes (statement), a newer copy of the statement's document, and the dated holdings the link's view used. Read-only."""
    reasons = []; c = b.get("condition") or {}
    if c:
        cur = _current_condition(desk, c)
        if cur is None or cur.get("condition_digest") == "UNAVAILABLE":
            reasons.append({"code": "CONDITION_UNAVAILABLE"})
        elif cur.get("condition_digest") != c.get("condition_digest"):
            reasons.append({"code": "CONDITION_CHANGED"})
        if c.get("kind") == "DOCUMENT_STATEMENT":
            for x in newer_copies(desk, (c.get("statement") or {}).get("doc_sha256") or ""):
                reasons.append({"code": "NEWER_COMPANY_DOCUMENT", "sha": x["sha256"], "pub": x.get("available_at") or "—"})
    snap_now = {f: (r["id"], r["revision"]) for f, r in snaps.items()}
    dep = deps({f: r["body"] for f, r in snaps.items()}, b["fund"]) | {b["fund"]}
    for f, v_ in sorted((b.get("snapshots") or {}).items()):
        if f not in dep and f in snap_now:
            continue
        if f not in snap_now:
            reasons.append({"code": "HOLDINGS_REMOVED", "fund": f})
        elif (v_["id"], v_["rev"]) != snap_now[f]:
            reasons.append({"code": "HOLDINGS_CHANGED", "fund": f, "old": v_["rev"], "new": snap_now[f][1]})
    return {"state": "STALE" if reasons else "CURRENT", "reasons": reasons}


WKCA_T = {"en": {"other": "check the quotation in another document", "current_doc": "Nothing this link depends on changed: the same holdings, and no newer copy at the quoted document's own address. A newer report published at ANOTHER address is never matched automatically: choose it below to check the quotation in it.",
                 "choose_h": "Check against another document on file", "choose_lead": "Any archived document can be chosen; YUCLAW never decides by itself that a document at another address replaces the quoted one.", "choose": "Document", "go": "Check in this document", "none": "— choose —"},
           "fr": {"other": "vérifier la citation dans un autre document", "current_doc": "Rien de ce dont dépend ce lien n’a changé\u00a0: mêmes avoirs, et aucune copie plus récente à l’adresse du document cité. Un rapport plus récent publié à une AUTRE adresse n’est jamais rapproché automatiquement\u00a0: choisissez-le ci-dessous pour y vérifier la citation.",
                  "choose_h": "Vérifier dans un autre document conservé", "choose_lead": "Tout document archivé peut être choisi\u00a0; YUCLAW ne décide jamais de lui-même qu’un document à une autre adresse remplace le document cité.", "choose": "Document", "go": "Vérifier dans ce document", "none": "— choisir —"}}


def reasons_html(lang, ls, pid=None, rid=None, statement=False) -> str:
    if not ls["reasons"]:                                                   # R03-44 yf (R0342-WK-CA-01 UX): a CURRENT statement link still offers the check against
        if statement and pid and rid:                                       # another document (a newer report at another address is never detected automatically)
            return f'<ul class=c><li data-recheck-other="{e(rid)}">{V.a("/project/etf", lang, WKCA_T["fr" if lang == "fr" else "en"]["other"], pid=pid, act="recheck", rec=rid)}</li></ul>'
        return ""
    W_ = LSW["fr" if lang == "fr" else "en"]
    act = f'<li data-recheck-link="{e(rid)}">{V.a("/project/etf", lang, rc("recheck", lang), pid=pid, act="recheck", rec=rid)}</li>' if pid and rid else ""      # R03-39 wc (T10): the next step
    return "<ul class=c>" + "".join(f'<li data-stale-reason="{e(r_["code"])}">{e(W_[r_["code"]].format(**{k: (str(v)[:12] if k == "sha" else v) for k, v in r_.items() if k != "code"}))}</li>' for r_ in ls["reasons"]) + act + "</ul>"


def condition_link_html(lang, pid, b) -> str:
    """Where the saved company condition can be opened: the funding plan version, or the quoted document at the quotation."""
    W_ = LSW["fr" if lang == "fr" else "en"]; c = b.get("condition") or {}
    if (c.get("plan") or {}).get("id"):
        lbl = "%s %s v%s" % (W_["open_plan"], c["plan"]["id"], c["plan"].get("revision"))
        return '<span data-condition="PLAN">' + V.a("/project/funding", lang, lbl, pid=pid, plan=c["plan"]["id"], rev=c["plan"].get("revision")) + "</span>"
    if c.get("kind") == "DOCUMENT_STATEMENT":
        st_ = c.get("statement") or {}
        from v9.delta import source_view as SV
        return f'<span data-condition="STATEMENT">{SV.open_html(lang, W_["open_doc"], st_.get("url") or "", st_.get("quote"), sha=st_.get("doc_sha256"))} — {e((st_.get("title") or "")[:60])}</span>'     # R03-50 wf (C)
    return f'<span data-condition="NONE">{e(W_["no_cond"])}</span>'


def links_for(desk, *, fund: str | None = None, company: str | None = None) -> list:
    """R03-38 W07: saved company-to-fund links of every project for one fund or one company (read-only), each with its state."""
    st = R.ResearchStore(desk.root); out = []
    from v9.delta.contracts import later_version
    for r_ in st.current("COMPANY_LINK"):
        b = r_["body"]
        if (fund and b.get("fund") != fund) or (company and b.get("company") != company):
            continue
        if later_version("company-etf-link", b.get("schema")):                   # R03-40 wc: a later link: named with its version, no relationship or state read
            out.append({"id": r_["id"], "project": b.get("project"), "later": b.get("schema"), "state": {"state": "UNSUPPORTED_VERSION", "reasons": []}}); continue
        out.append({"id": r_["id"], "project": b.get("project"), "fund": b.get("fund"), "company": b.get("company"), "relationship": b.get("relationship"), "body": b,
                    "state": link_state(desk, b, _snaps(desk, b.get("project")))})
    return out


def links_section(desk, lang, *, fund: str | None = None, company: str | None = None) -> str:
    """For the catalog ETF and company cards: the saved company conditions linked to this fund or company, with state and a link to the project."""
    rows = links_for(desk, fund=fund, company=company)
    if not rows:
        return ""
    h = ("Conditions d’entreprise enregistrées liées à ce fonds" if fund else "Liens enregistrés de cette entreprise vers des fonds") if lang == "fr" else ("Saved company conditions linked to this fund" if fund else "Saved links from this company to funds")
    note = ("Brouillons de projet\u00a0: ni perte de FNB, ni prévision, ni exposition nette. « Périmé » indique ce qui a changé depuis l’enregistrement." if lang == "fr" else
            "Project drafts: no ETF loss, forecast or net exposure. 'Stale' says what changed since the link was saved.")
    def _later_li(x):
        msg = (f"{x['id']} — enregistré au format {x['later']}, une version plus récente que celle que cette version lit (yuclaw.company-etf-link/1). Rien n’en a été lu ni calculé. Ouvrez-le avec la version de YUCLAW qui l’a enregistré, ou une plus récente."
               if lang == "fr" else f"{x['id']} — saved as {x['later']}, a later version than this build reads (yuclaw.company-etf-link/1). Nothing was read or calculated from it. Open it with the version of YUCLAW that saved it, or a later one.")
        return f'<li data-catalog-link="{e(x["id"])}" data-link-state="UNSUPPORTED_VERSION">{e(msg)}</li>'
    items = "".join(_later_li(x) if x.get("later") else (f'<li data-catalog-link="{e(x["id"])}" data-link-state="{x["state"]["state"]}">{V.a("/project/etf", lang, str(x["fund"]) + " — " + str(x["company"]), pid=x["project"])} · {e(wd(x["relationship"], lang))} · '
                    f'{condition_link_html(lang, x["project"], x["body"])} · {e(t("stale", lang) if x["state"]["state"] == "STALE" else t("current", lang))}{reasons_html(lang, x["state"], pid=x["project"], rid=x["id"], statement=((x.get("body") or {}).get("condition") or {}).get("kind") == "DOCUMENT_STATEMENT")}</li>') for x in rows)
    return f'<section data-saved-links="{len(rows)}"><h2>{e(h)}</h2><p class="mut">{e(note)}</p><ul class=c>{items}</ul></section>'


def _catalog(desk):
    import pathlib
    root = pathlib.Path(desk.root)
    for base in (root / "canada", root.parent / "desk/canada"):
        cur = base / "CURRENT.txt"
        if cur.exists():
            try:
                c = json.loads((base / cur.read_text().strip()).read_text())
            except (OSError, ValueError):                                       # R03-38 W10: typed, and the message names no folder
                c = None
            if not isinstance(c, dict):
                raise DeltaRefusal("DESK", "the company catalog of this workspace is unreadable or malformed; nothing was changed")
            return c
    return None


def v_coverage(desk, lang, q, csrf, flash=None):
    rec = V._pid(desk, q); pid = rec["id"]
    out = [f'<h1>{e(t("ch", lang))}</h1><p>{e(t("clead", lang))}</p>']
    cat = _catalog(desk)
    if cat is None:
        cat = {"etfs": {x: {} for x in ER.ETFS}, "companies": {}}
        out.append(f'<p class="flash">{e("No company catalog in this workspace: the sixteen company cards are listed as missing." if lang != "fr" else "Aucun catalogue d entreprises dans cet espace : les seize fiches sont listées comme manquantes.".replace(" d ", " d’"))}</p>')
        cat["companies"] = {f"CARD-{n + 1} (missing)": {} for n in range(16)}
    st26 = None
    import pathlib
    for p in sorted(pathlib.Path(desk.root).parent.glob("v10/evidence_r031*/STATUS_26_*.json")):
        st26 = json.loads(p.read_text())
    cov = ER.coverage(cat, status26=st26)
    L = "fr" if lang == "fr" else "en"
    rows = [[f'<span data-inv="{e(r["inventory"])}">{e(INV[L].get(r["inventory"], r["inventory"]))}</span>', e(r["item"] if r["inventory"] != "CLAIM_SAMPLE_26" else human(r["item"], lang)), e(cov_txt(r["implementation"], lang)), f'<span data-src="{e(str(r["source_evidence"]))}">{e(cov_txt(r["source_evidence"], lang))}</span>', e(human(r["date_coverage"], lang)), e(cov_txt(r["platform"], lang)),
             f'<span data-owner="{e(r["owner_acceptance"])}">{e(human(r["owner_acceptance"], lang))}</span>', e(cov_txt(r.get("next"), lang) if r.get("next") else "—")] for r in cov["rows"]]
    out.append(f'<p data-denominators="{e(json.dumps(cov["denominators"], sort_keys=True))}">' + " · ".join(f"{INV[L].get(k, k)}{_col(L)} {v}" for k, v in cov["denominators"].items()) + "</p>")
    if st26:                                                                 # R03-37 W04: why the numerator moved, or did not; the denominator is fixed
        from v9.delta import dated_evidence as DE
        nm = DE.numerator(st26); ch_ = ", ".join(nm["changed_claims"]) or "—"
        tx = (f'{nm["matched"]} affirmations concordantes sur {nm["denominator"]}. ' + ("Aucun changement depuis la vérification précédente. " if nm["reason"] == "UNCHANGED" else f'Avant\u00a0: {nm["prior_matched"]}. Affirmations modifiées\u00a0: {ch_}. ') + "Non résolues\u00a0: ") if L == "fr" else (f'{nm["matched"]} of {nm["denominator"]} claims matched. ' + ("No change since the previous check. " if nm["reason"] == "UNCHANGED" else f'Before: {nm["prior_matched"]}. Changed claims: {ch_}. ') + "Unresolved: ")
        out.append(f'<p data-numerator="{nm["matched"]}" data-numerator-reason="{nm["reason"]}">{e(tx)}' + e("; ".join(f'{u["claim"]} ({human(u["why"] or "", lang)})' for u in nm["unresolved"]) or "—") + "</p>")
    out.append(K.table(t("ch", lang), [t("inv", lang), t("item", lang), t("impl", lang), t("src", lang), t("dates", lang), t("plat", lang), t("own", lang), t("next", lang)], rows, numeric_from=99))
    return FV.shell(lang, t("ch", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


def post(desk, path, form, multi, lang, csrf):
    try:
        rec = P.get(desk, form["pid"]); pid = rec["id"]
        if path == "/project/etf/save":
            if "relationship" in form:                                          # R03-26 W02: a relationship type is computed from the documents, never chosen
                raise DeltaRefusal("ETF_INPUT", "the relationship type is computed from the dated documents; a submitted type is refused")
            snaps = _snaps(desk, pid); cut = {"date": form["cutoff"], "calendar": "UTC_END_OF_DAY"} if form.get("cutoff") else None
            v = ER.look_through({f: r["body"] for f, r in snaps.items()}, form["fund"], form["company"], cutoff=cut)
            if v.get("root_not_available_by_cutoff"):                           # R0339-IR-01: no link dated at a cutoff rests on holdings published after it
                raise DeltaRefusal("ETF_NOT_AVAILABLE_AT_CUTOFF", f'the {form["fund"]} holdings now on file are not shown to be published by the research cutoff ({v["root_not_available_by_cutoff"]}); nothing was saved')
            q_ = {k: [v_] for k, v_ in form.items()}
            link = ER.company_link(v, _cond_from(desk, q_) or {})
            body = link | {"project": pid, "fund": form["fund"], "company": form["company"], "cutoff": cut, "view_digest": v["view_digest"], "snapshots": {f: {"id": r["id"], "rev": r["revision"]} for f, r in snaps.items() if f in deps({f_: r_["body"] for f_, r_ in snaps.items()}, form["fund"])},
                           "details": details({f: r["body"] for f, r in snaps.items()}, form["fund"], form["company"], link.get("condition"))}
            R.ResearchStore(desk.root).save("COMPANY_LINK", body, name=f'{form["company"]} in {form["fund"]}')
            return ("redirect", K.href("/project/etf", lang, {"pid": pid}))
        if path == "/project/etf/recheck":                                     # R03-39 wc (T10)
            try:
                return post_recheck(desk, form, lang)
            except DeltaRefusal as exc:
                return ("html", 409, v_recheck(desk, lang, {k: [v] for k, v in form.items() if k not in ("csrf", "token", "rev", "ack")} | {"act": ["recheck"]}, csrf, flash=rc_refusal(exc, lang)))
        return ("html", 404, b"not found")
    except (DeltaRefusal, ValueError, KeyError) as exc:
        msg = FV.refusal(exc, lang) if isinstance(exc, DeltaRefusal) else str(exc)
        return ("html", 409, v_etf(desk, lang, {k: [v] for k, v in form.items() if k != "csrf"}, csrf, flash=msg))


# ---------------------------------------------------------------- R03-39 wc (T10): recheck a stale link and save a NEW version of it
# A stale link (a newer copy of the quoted document, changed holdings or a changed plan) leads here. For a quoted statement the user opens the
# chosen document, the quotation is located in its exact bytes (or reported not found), its date and surrounding text are shown beside the
# saved ones, and only then — with the date read again by the user and an explicit confirmation — a new version of the link is saved, bound to
# that document and to the current holdings. The saved version is never changed and the old quotation is never treated as checked in the new bytes.
RC = {"en": {"h": "Recheck a saved company link", "lead": "See what changed since this link was saved, read the quotation again in the document you choose, and save a new version only if it still holds. The saved version stays as it is.",
             "saved": "Saved version", "why": "Why it is stale", "current_ok": "Nothing changed since this link was saved.", "doc_h": "Document for the quotation", "old_doc": "Quoted document (saved)", "new_doc": "Document to check now",
             "title": "Title", "url": "Address", "pub": "Published (recorded)", "bytes": "Archived bytes", "sha": "Exact bytes (sha256)", "newer": "Newer copies from the same address", "use": "check in this document", "several": "Several newer copies exist and they differ: choose one explicitly; none is chosen for you.",
             "q": "Quotation (edit it if the new document words it differently)", "occ": "Occurrence", "cdate": "Date the statement refers to, as read in this document", "check": "Locate the quotation", "open": "open the document at the quotation",
             "loc_h": "Where the quotation is", "FOUND": "found once in the document", "FOUND_MULTIPLE": "found {n} times: choose the occurrence you read", "NOT_FOUND": "not found in this document: the saved quotation is not supported by these bytes",
             "DOCUMENT_NOT_ON_FILE": "the document's bytes are not in this workspace's archive: it cannot be checked", "ctx_saved": "Context in the saved document", "ctx_new": "Context in this document", "offset": "position {o} of {n} characters",
             "SAME_CONTEXT": "same surrounding text as in the saved document", "MOVED": "same surrounding text, at another position", "CONTEXT_CHANGED": "the surrounding text changed: read it before saving", "OLD_CONTEXT_UNAVAILABLE": "the saved document cannot be read here: no comparison",
             "dates_h": "Dates", "d_saved": "date saved with the link", "d_quote": "date stated in the quotation", "d_doc": "publication of this document", "d_need": "Enter the date the statement refers to, as you read it in this document (it is never carried over).",
             "deps_h": "What the link depends on", "hold": "holdings of {f}: v{o} saved, v{n} now", "hold_same": "holdings of {f}: v{o} (unchanged)", "w": "weight of {c}: {o} saved → {n} now", "rel": "relationship: {o} → {n}",
             "plan": "funding plan {p}: v{o} saved, v{n} now; result {c}", "new_h": "The new version (preview; nothing is written)", "ack": "I read the quotation in its context in this document and the date above is my reading.",
             "save": "Save a new version of this link", "cancel": "Cancel (nothing is written)", "NOT_CHOSEN": "no document chosen yet", "draft": "Draft only. A new version never validates the old quotation; the saved version stays as it was.", "recheck": "recheck and save a new version"},
      "fr": {"h": "Revérifier un lien d’entreprise enregistré", "lead": "Voir ce qui a changé depuis l’enregistrement de ce lien, relire la citation dans le document choisi et n’enregistrer une nouvelle version que si elle tient toujours. La version enregistrée reste telle quelle.",
             "saved": "Version enregistrée", "why": "Pourquoi il est périmé", "current_ok": "Rien n’a changé depuis l’enregistrement de ce lien.", "doc_h": "Document de la citation", "old_doc": "Document cité (enregistré)", "new_doc": "Document à vérifier maintenant",
             "title": "Titre", "url": "Adresse", "pub": "Publié (enregistré)", "bytes": "Octets archivés", "sha": "Octets exacts (sha256)", "newer": "Copies plus récentes à la même adresse", "use": "vérifier dans ce document", "several": "Plusieurs copies plus récentes existent et diffèrent : choisissez-en une explicitement ; aucune n’est choisie à votre place.",
             "q": "Citation (modifiez-la si le nouveau document la formule autrement)", "occ": "Occurrence", "cdate": "Date visée par l’énoncé, telle que lue dans ce document", "check": "Localiser la citation", "open": "ouvrir le document à la citation",
             "loc_h": "Où se trouve la citation", "FOUND": "trouvée une fois dans le document", "FOUND_MULTIPLE": "trouvée {n} fois : choisissez l’occurrence que vous avez lue", "NOT_FOUND": "introuvable dans ce document : la citation enregistrée n’est pas étayée par ces octets",
             "DOCUMENT_NOT_ON_FILE": "les octets du document ne sont pas dans l’archive de cet espace : il ne peut pas être vérifié", "ctx_saved": "Contexte dans le document enregistré", "ctx_new": "Contexte dans ce document", "offset": "position {o} sur {n} caractères",
             "SAME_CONTEXT": "même texte autour que dans le document enregistré", "MOVED": "même texte autour, à une autre position", "CONTEXT_CHANGED": "le texte autour a changé : lisez-le avant d’enregistrer", "OLD_CONTEXT_UNAVAILABLE": "le document enregistré ne peut pas être lu ici : aucune comparaison",
             "dates_h": "Dates", "d_saved": "date enregistrée avec le lien", "d_quote": "date indiquée dans la citation", "d_doc": "publication de ce document", "d_need": "Saisissez la date visée par l’énoncé, telle que vous la lisez dans ce document (elle n’est jamais reprise).",
             "deps_h": "Ce dont dépend le lien", "hold": "avoirs de {f} : v{o} enregistrée, v{n} maintenant", "hold_same": "avoirs de {f} : v{o} (inchangée)", "w": "pondération de {c} : {o} enregistrée → {n} maintenant", "rel": "relation : {o} → {n}",
             "plan": "plan de financement {p} : v{o} enregistrée, v{n} maintenant ; résultat {c}", "new_h": "La nouvelle version (aperçu ; rien n’est écrit)", "ack": "J’ai lu la citation dans son contexte dans ce document et la date ci-dessus est ma lecture.",
             "save": "Enregistrer une nouvelle version de ce lien", "cancel": "Annuler (rien n’est écrit)", "NOT_CHOSEN": "aucun document choisi pour l’instant", "draft": "Provisoire uniquement. Une nouvelle version ne valide jamais l’ancienne citation ; la version enregistrée reste telle quelle.", "recheck": "revérifier et enregistrer une nouvelle version"}}
RC_REFUSALS = {"en": {"RECHECK_UNKNOWN": "That company link is not in this project. Nothing was written.", "RECHECK_NOT_LOCATED": "The quotation is not located in the chosen document. Nothing was written.",
                      "RECHECK_OCCURRENCE": "The quotation appears more than once: choose the occurrence you read. Nothing was written.", "RECHECK_DATE": "Enter the date the statement refers to, as read in the chosen document. Nothing was written.",
                      "RECHECK_DATE_DIFFERS": "The date you entered differs from the date stated in the quotation. Nothing was written.", "RECHECK_NOT_AVAILABLE_AT_CUTOFF": "This link is dated at a research cutoff, and the document, the date you entered or the holdings now on file are not shown to be available by that cutoff. A link at that cutoff cannot rest on them; save a new link without a cutoff or with a later one. Nothing was written.", "RECHECK_NOT_CONFIRMED": "Confirm that you read the quotation in its context. Nothing was written.",
                      "PREVIEW_STALE": "The link, the document or the holdings changed since the preview. Nothing was written; check again.", "NOT_AN_ISOLATED_WORKSPACE": "Drafts are saved only in an isolated workspace. Nothing was written."},
               "fr": {"RECHECK_UNKNOWN": "Ce lien d’entreprise n’est pas dans ce projet. Rien n’a été écrit.", "RECHECK_NOT_LOCATED": "La citation n’est pas localisée dans le document choisi. Rien n’a été écrit.",
                      "RECHECK_OCCURRENCE": "La citation apparaît plusieurs fois : choisissez l’occurrence que vous avez lue. Rien n’a été écrit.", "RECHECK_DATE": "Saisissez la date visée par l’énoncé, telle que lue dans le document choisi. Rien n’a été écrit.",
                      "RECHECK_DATE_DIFFERS": "La date saisie diffère de la date indiquée dans la citation. Rien n’a été écrit.", "RECHECK_NOT_AVAILABLE_AT_CUTOFF": "Ce lien est daté à une date limite de recherche, et le document, la date saisie ou les avoirs maintenant enregistrés ne sont pas établis comme disponibles à cette date. Un lien à cette date ne peut pas s’appuyer sur eux ; enregistrez un nouveau lien sans date limite ou avec une date plus tardive. Rien n’a été écrit.", "RECHECK_NOT_CONFIRMED": "Confirmez avoir lu la citation dans son contexte. Rien n’a été écrit.",
                      "PREVIEW_STALE": "Le lien, le document ou les avoirs ont changé depuis l’aperçu. Rien n’a été écrit ; vérifiez de nouveau.", "NOT_AN_ISOLATED_WORKSPACE": "Les brouillons ne sont enregistrés que dans un espace isolé. Rien n’a été écrit."}}
CTX = 80


def _col(lang) -> str:
    return "\u00a0: " if lang == "fr" else ": "


def rc(k, lang):
    return RC["fr" if lang == "fr" else "en"][k]


def rc_refusal(exc, lang):
    return RC_REFUSALS["fr" if lang == "fr" else "en"].get(getattr(exc, "code", None)) or FV.refusal(exc, lang)


def _link(desk, pid, rid) -> dict:
    h = R.ResearchStore(desk.root).history(rid or "")
    if not h or h[-1]["kind"] != "COMPANY_LINK" or h[-1]["body"].get("project") != pid:
        raise DeltaRefusal("RECHECK_UNKNOWN", f"{rid!r} is not a company link of this project")
    from v9.delta.contracts import require_supported
    require_supported("company-etf-link", h[-1]["body"].get("schema"), f"company link {rid} revision {h[-1]['revision']}")     # R03-40 wc: a later link is never rechecked as /1
    return h[-1]


def _text(desk, sha):
    """The canonical text of exact archived bytes, with the archive state; None text when the bytes are not on file."""
    from v9.delta import etfcmp_view as EC, source_view as SV, srcindex as SI
    op = SI.open_verified(desk.root, sha) if isinstance(sha, str) and len(sha) == 64 else None
    if not op or op.get("raw") is None:
        return None, SI.source_state(op)
    return EC._norm(SV.text_view_for(op["raw"], desk)["text"]), "VERIFIED"


def locate(text: str | None, quote: str) -> dict:
    """Every occurrence of the normalized quotation in a normalized text, with the surrounding text (CTX characters each side)."""
    from v9.delta import etfcmp_view as EC
    qn = EC._norm(quote)
    if text is None:
        return {"state": "DOCUMENT_NOT_ON_FILE", "occurrences": []}
    occ, i = [], text.find(qn) if qn else -1
    while i >= 0 and len(occ) < 50:
        occ.append({"offset": i, "before": text[max(0, i - CTX):i], "after": text[i + len(qn):i + len(qn) + CTX]}); i = text.find(qn, i + 1)
    return {"state": "NOT_FOUND" if not occ else ("FOUND" if len(occ) == 1 else "FOUND_MULTIPLE"), "occurrences": occ, "length": len(text), "quote": qn}


def _context_state(old_loc: dict, new_occ: dict | None) -> str:
    if new_occ is None:
        return ""
    if old_loc["state"] not in ("FOUND", "FOUND_MULTIPLE"):
        return "OLD_CONTEXT_UNAVAILABLE"
    same = [o for o in old_loc["occurrences"] if (o["before"], o["after"]) == (new_occ["before"], new_occ["after"])]
    if not same:
        return "CONTEXT_CHANGED"
    return "SAME_CONTEXT" if any(o["offset"] == new_occ["offset"] for o in same) else "MOVED"


def recheck(desk, pid, rid, q) -> dict:
    """Everything the recheck page shows and the save binds to, computed without writing."""
    from v9.delta import etfcmp_view as EC
    lk = _link(desk, pid, rid); b = lk["body"]; c = b.get("condition") or {}; snaps = _snaps(desk, pid); g = lambda k: V.q1(q, k)
    out = {"link": lk, "state": link_state(desk, b, snaps), "kind": "STATEMENT" if c.get("kind") == "DOCUMENT_STATEMENT" else ("PLAN" if (c.get("plan") or {}).get("id") else "NONE")}
    cur_snaps = {f: r_["body"] for f, r_ in snaps.items()}
    v = ER.look_through(cur_snaps, b["fund"], b["company"], cutoff=b.get("cutoff"))
    out["view"] = v; out["snapshots_now"] = {f: {"id": r_["id"], "rev": r_["revision"]} for f, r_ in snaps.items() if f in deps(cur_snaps, b["fund"])}
    if out["kind"] == "STATEMENT":
        st_ = c.get("statement") or {}; old_sha = st_.get("doc_sha256") or ""; newer = newer_copies(desk, old_sha)
        sha = g("sha") or (newer[0]["sha256"] if len(newer) == 1 else ("" if newer else old_sha))
        quote = g("cq") or st_.get("quote") or ""
        old_text, old_bytes = _text(desk, old_sha); old_loc = locate(old_text, st_.get("quote") or "")
        new_text, new_bytes = _text(desk, sha) if sha else (None, "NOT_CHOSEN")
        loc = locate(new_text, quote) if sha else {"state": "NOT_CHOSEN", "occurrences": []}
        n = len(loc["occurrences"]); occ = int(g("occ")) if g("occ").isdecimal() else (1 if n == 1 else 0)
        chosen = loc["occurrences"][occ - 1] if 1 <= occ <= n else None
        D_ = EC.docs(desk)
        out.update({"old_sha": old_sha, "sha": sha, "newer": newer, "quote": quote, "quote_changed": EC._norm(quote) != EC._norm(st_.get("quote") or ""), "old_bytes": old_bytes, "new_bytes": new_bytes, "old_loc": old_loc, "loc": loc,
                    "occ": occ, "chosen": chosen, "context_state": _context_state(old_loc, chosen), "quote_date": EC._date_in(quote), "cdate": g("cdate"), "doc_old": D_.get(old_sha, {}), "doc_new": D_.get(sha, {}) if sha else {}})
        blocked = None
        doc_av = _doc_availability(desk, sha, b.get("cutoff")) if sha and sha != old_sha else "AVAILABLE"
        out["doc_availability"] = doc_av
        if doc_av != "AVAILABLE":                                              # R0339-IR-01: a newer document published after the link's cutoff cannot support it
            blocked = "RECHECK_NOT_AVAILABLE_AT_CUTOFF"
        elif loc["state"] in ("NOT_FOUND", "DOCUMENT_NOT_ON_FILE", "NOT_CHOSEN"):
            blocked = "RECHECK_NOT_LOCATED"
        elif chosen is None:
            blocked = "RECHECK_OCCURRENCE"
        elif not out["cdate"]:
            blocked = "RECHECK_DATE"
        elif out["quote_date"] and out["quote_date"] != out["cdate"]:
            blocked = "RECHECK_DATE_DIFFERS"
        elif b.get("cutoff") and (b["cutoff"].get("date") or "") and out["cdate"] > b["cutoff"]["date"]:
            blocked = "RECHECK_NOT_AVAILABLE_AT_CUTOFF"                      # an event dated after the cutoff is not known at it
        out["blocked"] = blocked
        out["condition"] = None if blocked else _stmt_condition(desk, sha, quote, out["cdate"], b["company"])
    elif out["kind"] == "PLAN":
        out["condition"] = _condition(desk, c["plan"]["id"]); out["blocked"] = None
    else:
        out["condition"] = {}; out["blocked"] = None
    if v.get("root_not_available_by_cutoff") and not out.get("blocked"):
        out["blocked"] = "RECHECK_NOT_AVAILABLE_AT_CUTOFF"; out["condition"] = None       # R0339-IR-01: the holdings now on file were published after the link's cutoff
    if out["condition"] is not None:
        out["new_details"] = details(cur_snaps, b["fund"], b["company"], out["condition"])
        out["token"] = w_digest({"link": {"id": lk["id"], "revision": lk["revision"], "record_digest": lk.get("record_digest")}, "condition": (out["condition"] or {}).get("condition_digest"), "view": v["view_digest"],
                                 "snapshots": out["snapshots_now"], "occurrence": [out.get("occ"), len(out.get("loc", {}).get("occurrences") or [])], "route": "/project/etf/recheck"})
    return out


def _doc_availability(desk, sha, cutoff) -> str:
    """R0339-IR-01: the recorded publication of a document against a link's research cutoff (every recorded time; disagreement is UNKNOWN)."""
    if not cutoff:
        return "AVAILABLE"
    from v9.delta import srcrev as SRV
    try:
        return ((SRV.document_identity(desk, sha, cutoff) or {}).get("availability") or {}).get("state") or "UNKNOWN"
    except DeltaRefusal:
        return "UNKNOWN"


def w_digest(o) -> str:
    from v9.delta import workspace as w
    return w.digest(o)


def recheck_body(desk, pid, rc_: dict) -> dict:
    """The new link version: the ordinary link body (relationship computed from the current holdings) plus where it came from."""
    lk = rc_["link"]; b = lk["body"]; cond = rc_["condition"] or {}
    link = ER.company_link(rc_["view"], cond)
    body = link | {"project": pid, "fund": b["fund"], "company": b["company"], "cutoff": b.get("cutoff"), "view_digest": rc_["view"]["view_digest"], "snapshots": rc_["snapshots_now"], "details": rc_["new_details"]}
    rk = {"of": {"id": lk["id"], "revision": lk["revision"]}, "stale_reasons": [r_["code"] for r_ in rc_["state"]["reasons"]]}
    if rc_["kind"] == "STATEMENT":
        ch = rc_["chosen"] or {}
        rk |= {"document": {"saved": rc_["old_sha"], "now": rc_["sha"]}, "quotation": {"state": rc_["loc"]["state"], "occurrence": rc_["occ"], "occurrences": len(rc_["loc"]["occurrences"]), "offset": ch.get("offset"),
               "context": rc_["context_state"], "changed_from_saved": rc_["quote_changed"]}, "event_date_basis": "READ_BY_USER_IN_THIS_DOCUMENT", "read_in_context": "DECLARED_BY_USER"}
    body["recheck"] = rk
    return body


def _doc_rows(lang, rc_):
    def col(d_, sha, state):
        from v9.delta import revision_view as RV
        word = rc("NOT_CHOSEN", lang) if state == "NOT_CHOSEN" else RV.dc(state, lang)
        return [e((d_.get("title") or "—")[:90]), e(d_.get("url") or "—"), e(d_.get("published") or "—"), f'<span data-bytes="{e(state)}">{e(word)}</span>', f'<code>{e((sha or "")[:16])}</code>']
    o, n = col(rc_["doc_old"], rc_["old_sha"], rc_["old_bytes"]), col(rc_["doc_new"], rc_["sha"], rc_["new_bytes"])
    return [[e(rc(h, lang)), o[i], n[i]] for i, h in enumerate(("title", "url", "pub", "bytes", "sha"))]


def v_recheck(desk, lang, q, csrf, flash=None):
    from v9.delta import source_view as SV
    rec = V._pid(desk, q); pid = rec["id"]; g = lambda k: V.q1(q, k)
    out = [f'<h1>{e(rc("h", lang))}</h1><p>{e(rc("lead", lang))}</p>', f'<p class="banner">{e(rc("draft", lang))}</p>']
    try:
        x = recheck(desk, pid, g("rec"), q)
    except DeltaRefusal as exc:
        out.append(f'<p class="flash" role="alert" data-refused="{e(exc.code)}">{e(rc_refusal(exc, lang))}</p>')
        return FV.shell(lang, rc("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)
    lk = x["link"]; b = lk["body"]; pc = lambda v: _pct(v, lang)
    out.append(f'<section data-recheck="{e(lk["id"])}@{lk["revision"]}" data-recheck-kind="{x["kind"]}"><h2>{e(rc("saved", lang))}{_col(lang)}{e(lk["id"])} v{lk["revision"]} — {e(b["fund"])} — {e(b["company"])}</h2>'
               f'<p>{e(t("cond", lang))}{_col(lang)}{condition_link_html(lang, pid, b)}</p>'
               + (f'<p>{e(rc("why", lang))}{_frtypo.colon(lang)}</p>{reasons_html(lang, x["state"])}' if x["state"]["reasons"] else f'<p data-link-state="CURRENT">{e(WKCA_T["fr" if lang == "fr" else "en"]["current_doc"] if x["kind"] == "STATEMENT" else rc("current_ok", lang))}</p>') + "</section>")
    keep = V.hid("pid", pid) + V.hid("act", "recheck") + V.hid("rec", lk["id"])
    if x["kind"] == "STATEMENT":
        if x["newer"]:
            out.append(f'<section data-newer-copies="{len(x["newer"])}"><h3>{e(rc("newer", lang))}</h3>' + (f'<p class="flash" data-conflicting-copies="{len(x["newer"])}">{e(rc("several", lang))}</p>' if len(x["newer"]) > 1 else "") + "<ul class=c>"
                       + "".join(f'<li data-newer="{e(n_["sha256"])}"{" data-chosen=1" if n_["sha256"] == x["sha"] else ""}>{e(n_.get("available_at") or "—")} · {e(n_.get("retrieved_at") or "—")} · <code>{e(n_["sha256"][:12])}</code> — {V.a("/project/etf", lang, rc("use", lang), pid=pid, act="recheck", rec=lk["id"], sha=n_["sha256"])}</li>' for n_ in x["newer"]) + "</ul></section>")
        W4 = WKCA_T["fr" if lang == "fr" else "en"]; from v9.delta import etfcmp_view as _EC      # R03-44 yf (R0342-WK-CA-01 UX): an explicit document choice
        dl = sorted(((s_, d_) for s_, d_ in _EC.docs(desk).items() if s_ != x["old_sha"]), key=lambda kv: (str(kv[1].get("published") or ""), kv[0]), reverse=True)[:60]
        opts = f'<option value="">{e(W4["none"])}</option>' + "".join(f'<option value="{K.esc_exact(s_)}"{" selected" if s_ == x["sha"] else ""}>{e(str(d_.get("published") or "—")[:10])} · {e(str(d_.get("title") or s_[:12])[:60])} · {e(str(d_.get("url") or "")[-50:])} · {e(s_[:12])}</option>' for s_, d_ in dl)
        out.append(f'<section data-document-choice="{len(dl)}"><h3>{e(W4["choose_h"])}</h3><p class="mut">{e(W4["choose_lead"])}</p>' + V.fm("/project/etf", lang, keep + f'<label>{e(W4["choose"])}<select name="sha">{opts}</select></label>', csrf, button=W4["go"], method="prg") + "</section>")
        out.append(f'<section data-documents="1"><h3>{e(rc("doc_h", lang))}</h3>' + K.table(rc("doc_h", lang), ["", rc("old_doc", lang), rc("new_doc", lang)], _doc_rows(lang, x), numeric_from=9) + "</section>")
        loc = x["loc"]; n = len(loc["occurrences"])
        occ_sel = (f'<label>{e(rc("occ", lang))}<select name="occ">' + "".join(f'<option value="{i}"{" selected" if i == x["occ"] else ""}>{i}</option>' for i in range(1, n + 1)) + "</select></label>") if n > 1 else ""
        out.append(V.fm("/project/etf", lang, keep + V.hid("sha", x["sha"]) + f'<label>{e(rc("q", lang))}<input name="cq" value="{K.esc_exact(x["quote"])}"></label>' + occ_sel
                        + f'<label>{e(rc("cdate", lang))}<input type="date" name="cdate" value="{K.esc_exact(x["cdate"])}"></label>', csrf, button=rc("check", lang), method="prg"))
        msg = rc(loc["state"], lang).format(n=n) if loc["state"] in ("FOUND", "FOUND_MULTIPLE", "NOT_FOUND", "DOCUMENT_NOT_ON_FILE") else ""
        lo = [f'<section data-locate="{e(loc["state"])}" data-occurrences="{n}"><h3>{e(rc("loc_h", lang))}</h3>' + (f'<p>{e(msg)}</p>' if msg else "")]
        if x["chosen"]:
            ch = x["chosen"]; opn = SV.open_html(lang, rc("open", lang), x["doc_new"].get("url") or "", x["quote"], sha=x["sha"], occ=x["occ"] if n > 1 else None)     # R03-50 wf (C)
            lo.append(f'<p data-context-state="{e(x["context_state"])}"><strong>{e(rc(x["context_state"], lang))}</strong> — {opn}</p>')
            ctx = lambda o_: f'…{e(o_["before"])}<mark>{e(x["quote"] if o_ is ch else (x["old_loc"].get("quote") or ""))}</mark>{e(o_["after"])}… <span class="mut">({e(rc("offset", lang).format(o=o_["offset"], n=(loc if o_ is ch else x["old_loc"]).get("length")))})</span>'
            olds = x["old_loc"]["occurrences"]
            lo.append(f'<p data-ctx="saved"><strong>{e(rc("ctx_saved", lang))}{_col(lang).rstrip()}</strong> ' + ("<br>".join(ctx(o_) for o_ in olds) if olds else e(rc("OLD_CONTEXT_UNAVAILABLE", lang))) + "</p>")
            lo.append(f'<p data-ctx="new"><strong>{e(rc("ctx_new", lang))}{_col(lang).rstrip()}</strong> {ctx(ch)}</p>')
        out.append("".join(lo) + "</section>")
        st_ = (b.get("condition") or {}).get("statement") or {}
        out.append(f'<section data-dates="1"><h3>{e(rc("dates_h", lang))}</h3><ul class=c><li data-date-saved="{e((b.get("condition") or {}).get("event_date") or "")}">{e(rc("d_saved", lang))}{_col(lang)}{e((b.get("condition") or {}).get("event_date") or "—")} ({e(st_.get("published") or "—")})</li>'
                   f'<li data-date-quote="{e(x["quote_date"] or "")}">{e(rc("d_quote", lang))}{_col(lang)}{e(x["quote_date"] or "—")}</li><li data-date-doc="{e(x["doc_new"].get("published") or "")}">{e(rc("d_doc", lang))}{_col(lang)}{e(x["doc_new"].get("published") or "—")}</li></ul>'
                   + ("" if x["cdate"] else f'<p class="mut">{e(rc("d_need", lang))}</p>') + "</section>")
    dep = []
    for f_, v_ in sorted((b.get("snapshots") or {}).items()):
        now = x["snapshots_now"].get(f_)
        dep.append(f'<li data-dep-holdings="{e(f_)}" data-dep-rev="{e(v_["rev"])}→{e(now["rev"] if now else "")}">' + e(rc("hold", lang).format(f=f_, o=v_["rev"], n=now["rev"] if now else "—") if not now or now["rev"] != v_["rev"] or now["id"] != v_["id"] else rc("hold_same", lang).format(f=f_, o=v_["rev"])) + "</li>")
    wsum = lambda ls: str(sum((__import__("decimal").Decimal(l_["weight"]) for l_ in ls), __import__("decimal").Decimal(0)))
    if x.get("new_details") is not None:
        ow, nw = wsum((b.get("details") or {}).get("lines") or []), wsum(x["new_details"]["lines"])
        dep.append(f'<li data-dep-weight="{e(ow)}→{e(nw)}">{e(rc("w", lang).format(c=b["company"], o=pc(ow), n=pc(nw)))}</li>')
        dep.append(f'<li data-dep-rel="{e(b.get("relationship") or "")}→{e(ER.company_link(x["view"], {})["relationship"])}">{e(rc("rel", lang).format(o=wd(b.get("relationship"), lang), n=wd(ER.company_link(x["view"], {})["relationship"], lang)))}</li>')
    if x["kind"] == "PLAN" and x["condition"]:
        cp = (b.get("condition") or {}).get("plan") or {}
        dep.append(f'<li data-dep-plan="{e(cp.get("revision"))}→{e(x["condition"]["plan"]["revision"])}">{e(rc("plan", lang).format(p=cp.get("id"), o=cp.get("revision"), n=x["condition"]["plan"]["revision"], c=FV.wd(x["condition"]["claim"], lang)))}</li>')
    out.append(f'<section data-deps="1"><h3>{e(rc("deps_h", lang))}</h3><ul class=c>{"".join(dep)}</ul></section>')
    if x["blocked"]:
        out.append(f'<p class="flash" role="alert" data-save-offered="0" data-blocked="{e(x["blocked"])}">{e(rc_refusal(DeltaRefusal(x["blocked"], ""), lang))}</p>')
    else:
        hidden = keep + V.hid("rev", str(lk["revision"])) + "".join(V.hid(k_, g(k_)) for k_ in ("sha", "cq", "cdate", "occ") if g(k_)) + (V.hid("sha", x["sha"]) if x["kind"] == "STATEMENT" and not g("sha") else "") + V.hid("token", x["token"])
        out.append(f'<section data-preview="1"><h3>{e(rc("new_h", lang))}</h3>{view_html(lang, x["view"], ER.company_link(x["view"], x["condition"] or {}) if x["condition"] else None)}{details_html(lang, x["new_details"])}'
                   f'<form method="post" action="{e(K.href("/project/etf/recheck", lang, {}))}" data-save-offered="1">{V.hid("csrf", csrf)}{hidden}<label><input type="checkbox" name="ack" value="1" required> {e(rc("ack", lang))}</label> '
                   f'<button>{e(rc("save", lang))}</button> {V.a("/project/etf", lang, rc("cancel", lang), pid=pid)}</form></section>')
    return FV.shell(lang, rc("h", lang), "".join(out) + FV._back(lang, pid), q, flash=flash)


def post_recheck(desk, form, lang):
    rec = P.get(desk, form["pid"]); pid = rec["id"]
    R.require_isolated(desk.root, "a company-link recheck")
    lk = _link(desk, pid, form.get("rec"))
    if str(lk["revision"]) != str(form.get("rev")):
        raise DeltaRefusal("PREVIEW_STALE", f'{lk["id"]} is now at revision {lk["revision"]}')
    x = recheck(desk, pid, lk["id"], {k: [v] for k, v in form.items()})
    if x["blocked"]:
        raise DeltaRefusal(x["blocked"], "the recheck is not complete")
    if x["token"] != form.get("token"):
        raise DeltaRefusal("PREVIEW_STALE", "the link, the document or the holdings changed since the preview")
    if form.get("ack") != "1":
        raise DeltaRefusal("RECHECK_NOT_CONFIRMED", "the reading in context was not confirmed")
    R.ResearchStore(desk.root).save("COMPANY_LINK", recheck_body(desk, pid, x), parent=lk, name=f'{lk["body"]["company"]} in {lk["body"]["fund"]}')
    return ("redirect", K.href("/project/etf", lang, {"pid": pid}))

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(T, WORDS, WHY, _tbl, INV, CODEWORDS)
_frtypo.fr_values(COV_FR)                                                  # R03-44 yj
