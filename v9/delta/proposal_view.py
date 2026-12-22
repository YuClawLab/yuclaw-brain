"""Read-only review of an inert proposal (V10 R03-30 W04; A15.02/A15.08). NOT the AI Protection view and not provider configuration.

The page shows the typed result of the existing producer (assist.assist) for one archived document and one printed label: the proposed value
and its type, who produced it (deterministic parser, or a provider adapter's own report of itself — never a verified identity), the exact
proposed quotation and its text-view locator, each per-dimension check, missing or ambiguous support and the reason for an abstention or a
refusal. Nothing is stored: the result exists only for this page view and is recomputed on every request.

Inert by construction: the served route always calls the producer WITHOUT a provider (the optional model step stays off; query parameters
cannot enable it), the page has no form and no button, it writes nothing, imports nothing, accepts nothing and saves no binding. Its links
carry identifiers only (open the archived source at the quotation). A provider adapter can reach the renderer only in-process (`provider=`),
which is how the wiring is checked with a synthetic test adapter. There is no export of proposals: none is part of the product contract."""
from __future__ import annotations

import re

from v9.delta import assist as AS, desk as K, passages as PS, source_view as SV, srcindex as SI
from v9.delta.contracts import DeltaRefusal

e = K.esc
LIFETIME = {"en": "Lifetime: this result exists only for this page view. It is recomputed on every request and is not stored anywhere.",
            "fr": "Durée de vie : ce résultat n'existe que pour cet affichage. Il est recalculé à chaque requête et n'est enregistré nulle part."}
X = {"en": {"title": "Proposal review (read only)", "lead": "What was proposed for one printed label in one archived document, and which checks it passed or failed. This page saves nothing, accepts nothing and enables nothing; a proposal is never a fact.",
            "req": "Request", "doc": "Archived document", "label": "Printed label searched", "ccy": "Requested currency", "prod": "Producer", "status": "Outcome", "value": "Proposed value", "type": "Type", "quote": "Proposed quotation (exact characters)",
            "loc": "Locator (text view of the archived bytes)", "checks": "Checks", "check": "Check", "res": "Result", "why": "Why it abstained or was refused", "cands": "Distinct candidates found (none is chosen)",
            "support": "Financial support", "open": "Open the archived source at this quotation (inspection only)", "bind": "To use a number in a question, cite the cell through Projects › document › cell; that route keeps its own checks and confirmation. Nothing here pre-fills or authorises it.",
            "live": "Live-provider behaviour was not tested; the optional provider stays off on this page.", "none": "—", "nodoc": "That document is not in this workspace's verified archive; nothing was read.", "nolabel": "Give the printed label to look for (for example: Cash and cash equivalents).",
            "det": "deterministic parser (a stated pattern over the text view)", "synthetic": "SYNTHETIC TEST ADAPTER — not a model", "reported": "provider adapter, as it reports itself (identity NOT verified): {p}, model {m}", "unknown_prod": "not stated",
            "EXTRACTED": "one value found by the parser — support review pending", "PROPOSED": "a model proposal — a candidate for your review, never a fact", "ABSTAIN": "abstained — nothing is proposed", "REFUSED": "refused",
            "PASS": "passed", "FAIL": "failed", "AMBIGUOUS": "ambiguous", "UNCHECKED": "not checked (no deterministic relation on this path)", "NOT_RUN": "not run", "CONFLICT": "conflict",
            "det_support": "not established — a parser match locates printed characters; what they mean is for your review",
            "QUOTE_LOCATED": "quotation located once in the text sent", "VALUE_IN_QUOTE": "number printed in that quotation (with its sign)", "ENTITY": "entity", "MEASURE": "measure (flow or balance)", "PERIOD": "period", "CURRENCY": "currency", "UNIT": "unit and scale",
            "R_AMBIGUOUS": "several distinct values match the label; the parser does not choose between passages", "R_NO_DETERMINISTIC_MATCH": "no value follows the label in the text; the optional model step is off",
            "R_VALUE_SIGN_MISMATCH": "the number is printed with the opposite sign", "R_VALUE_NOT_IN_QUOTE": "the proposed number is not printed in the proposed quotation", "R_QUOTE_NOT_LOCATED": "the proposed quotation does not occur in the text that was sent",
            "R_QUOTE_AMBIGUOUS": "the proposed quotation occurs more than once", "R_MODEL_OUTPUT_REFUSED": "the output is not the typed schema (unknown fields or types are refused, never acted on)", "R_MODEL_OUTPUT_UNPARSED": "the output could not be read",
            "R_MODEL_FOUND_NOTHING": "the provider proposed nothing", "R_AMBIGUOUS_MODEL_OUTPUT": "several different proposals; none is chosen", "R_VALUE_NOT_A_NUMBER": "the proposed value is not an ASCII decimal number", "R_QUOTE_MISSING": "no quotation was proposed",
            "R_CURRENCY_CONFLICT": "a printed currency contradicts the requested currency", "R_NO_SUPPORTING_PASSAGE": "no anchor in the document; nothing was sent", "R_PROVIDER_REFUSED": "the provider adapter refused the request"},
     "fr": {"title": "Revue d'une proposition (lecture seule)", "lead": "Ce qui a été proposé pour un libellé imprimé d'un document archivé, et les contrôles réussis ou échoués. Cette page n'enregistre rien, n'accepte rien et n'active rien ; une proposition n'est jamais un fait.",
            "req": "Demande", "doc": "Document archivé", "label": "Libellé imprimé recherché", "ccy": "Devise demandée", "prod": "Producteur", "status": "Issue", "value": "Valeur proposée", "type": "Type", "quote": "Citation proposée (caractères exacts)",
            "loc": "Localisation (vue texte des octets archivés)", "checks": "Contrôles", "check": "Contrôle", "res": "Résultat", "why": "Pourquoi il s'est abstenu ou a été refusé", "cands": "Candidats distincts trouvés (aucun n'est choisi)",
            "support": "Appui financier", "open": "Ouvrir la source archivée à cette citation (consultation seulement)", "bind": "Pour utiliser un nombre dans une question, citez la cellule par Projets › document › cellule ; cette voie garde ses propres contrôles et sa confirmation. Rien ici ne la préremplit ni ne l'autorise.",
            "live": "Le comportement d'un fournisseur réel n'a pas été testé ; le fournisseur facultatif reste désactivé sur cette page.", "none": "—", "nodoc": "Ce document n'est pas dans l'archive vérifiée de cet espace ; rien n'a été lu.", "nolabel": "Indiquez le libellé imprimé à chercher (par exemple : Cash and cash equivalents).",
            "det": "analyseur déterministe (un motif déclaré sur la vue texte)", "synthetic": "ADAPTATEUR DE TEST SYNTHÉTIQUE — pas un modèle", "reported": "adaptateur de fournisseur, tel qu'il se déclare (identité NON vérifiée) : {p}, modèle {m}", "unknown_prod": "non indiqué",
            "EXTRACTED": "une valeur trouvée par l'analyseur — revue de l'appui en attente", "PROPOSED": "une proposition de modèle — un candidat à revoir, jamais un fait", "ABSTAIN": "abstention — rien n'est proposé", "REFUSED": "refusé",
            "PASS": "réussi", "FAIL": "échoué", "AMBIGUOUS": "ambigu", "UNCHECKED": "non vérifié (aucune relation déterministe sur ce chemin)", "NOT_RUN": "non exécuté", "CONFLICT": "conflit",
            "det_support": "non établi — une correspondance de l'analyseur localise des caractères imprimés ; leur sens relève de votre revue",
            "QUOTE_LOCATED": "citation localisée une seule fois dans le texte envoyé", "VALUE_IN_QUOTE": "nombre imprimé dans cette citation (avec son signe)", "ENTITY": "entité", "MEASURE": "mesure (flux ou solde)", "PERIOD": "période", "CURRENCY": "devise", "UNIT": "unité et échelle",
            "R_AMBIGUOUS": "plusieurs valeurs distinctes suivent le libellé ; l'analyseur ne choisit pas entre les passages", "R_NO_DETERMINISTIC_MATCH": "aucune valeur ne suit le libellé dans le texte ; l'étape de modèle facultative est désactivée",
            "R_VALUE_SIGN_MISMATCH": "le nombre est imprimé avec le signe opposé", "R_VALUE_NOT_IN_QUOTE": "le nombre proposé n'est pas imprimé dans la citation proposée", "R_QUOTE_NOT_LOCATED": "la citation proposée ne figure pas dans le texte envoyé",
            "R_QUOTE_AMBIGUOUS": "la citation proposée figure plus d'une fois", "R_MODEL_OUTPUT_REFUSED": "la sortie n'est pas le schéma typé (champs ou types inconnus refusés, jamais exécutés)", "R_MODEL_OUTPUT_UNPARSED": "la sortie n'a pas pu être lue",
            "R_MODEL_FOUND_NOTHING": "le fournisseur n'a rien proposé", "R_AMBIGUOUS_MODEL_OUTPUT": "plusieurs propositions différentes ; aucune n'est choisie", "R_VALUE_NOT_A_NUMBER": "la valeur proposée n'est pas un nombre décimal ASCII", "R_QUOTE_MISSING": "aucune citation n'a été proposée",
            "R_CURRENCY_CONFLICT": "une devise imprimée contredit la devise demandée", "R_NO_SUPPORTING_PASSAGE": "aucun repère dans le document ; rien n'a été envoyé", "R_PROVIDER_REFUSED": "l'adaptateur de fournisseur a refusé la demande"}}


def x(k, lang):
    return X["fr" if lang == "fr" else "en"].get(k, k)


def _q(q, k):
    v = q.get(k) if isinstance(q, dict) else None
    return ((v[0] if isinstance(v, list) else v) or "").strip()


def request_for(label: str, currency: str | None) -> dict:
    """A bounded request: the printed label (escaped, never a user regex) followed by at most 40 non-digit characters and one number."""
    lab = re.sub(r"\s+", " ", label)[:120]
    return {"metric": lab, "question": f"{lab} (as printed)", "patterns": [re.escape(lab) + r"[^0-9\n]{0,40}?\(?\$?\s*([0-9][0-9,]*(?:\.[0-9]+)?)"], "anchors": [lab], "currency": currency or None, "unit": currency or None}


class _Gate:                                       # only reached in-process with an explicit adapter; the served route passes no provider
    def check(self, provider, payload_bytes=0, includes_source_text=False):
        return True


class _Meter:
    def operation(self, name, op_id):
        import contextlib

        @contextlib.contextmanager
        def cm():
            class A_:
                cost_usd = None; bytes_egressed = 0
            yield A_()
        return cm()


def _view(desk, sha: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{64}", sha or ""):
        raise DeltaRefusal("PROPOSAL_DOCUMENT", "not a document sha256")
    op = SI.open_verified(desk.root, sha)
    if not op or op.get("raw") is None:
        raise DeltaRefusal("PROPOSAL_DOCUMENT", "the document is not in this workspace's verified archive")
    view = PS.text_view(op["raw"]); view.setdefault("source_sha256", sha); return view


def served_result(desk, sha: str, request: dict) -> dict:
    """What the served page runs: the parser step alone. No provider, meter or store is reachable from here."""
    return AS.deterministic(_view(desk, sha), request)


def produce(desk, sha: str, request: dict, *, provider=None) -> dict:
    """The producer's typed result for one archived document; a provider is only ever given in-process (tests, diagnostics)."""
    view = _view(desk, sha)
    if provider is None:
        return AS.assist(view, request)
    return AS.assist(view, request, provider=provider, gate=_Gate(), meter=_Meter(), op_id=f"review-{sha[:12]}", allow_model=True)


def _producer(res, lang) -> str:
    if res.get("method") == "DETERMINISTIC":
        return x("det", lang)
    p = res.get("provider") or ""
    if "synthetic" in p.lower():
        return x("synthetic", lang) + f" ({p})"
    return x("reported", lang).format(p=p or x("unknown_prod", lang), m=res.get("model_version") or x("unknown_prod", lang))


def render(res: dict, request: dict, sha: str, lang: str) -> str:
    """The typed result as read-only HTML (no form, no button)."""
    st = res.get("status") or "REFUSED"; ch = res.get("checks") or {}; cl = _frtypo.colon(lang)                  # R03-45 zc: no-break space before the French colon
    rows = [[e(x("doc", lang)), f'<code>{e(sha[:16])}…</code>'], [e(x("label", lang)), e(request.get("metric") or "")], [e(x("ccy", lang)), e(request.get("currency") or x("none", lang))], [e(x("prod", lang)), f'<span data-producer="{e(res.get("method") or "")}">{e(_producer(res, lang))}</span>']]
    out = [f'<p class="banner">{e(x("lead", lang))}</p>', K.table(x("req", lang), ["", ""], rows, numeric_from=9),
           f'<p data-proposal-status="{e(st)}"><strong>{e(x("status", lang))}{cl}</strong> <b>{e(x(st, lang))}</b></p>']
    if res.get("value") is not None or res.get("proposed") is not None:
        v = res.get("value") if res.get("value") is not None else res.get("proposed")
        out.append(f'<p data-proposal-value="{e(v)}"><strong>{e(x("value", lang))}{cl}</strong> {e(v)} · <strong>{e(x("type", lang))}{cl}</strong> {e(res.get("metric") or request.get("metric") or "")} · {e(res.get("unit") or request.get("unit") or x("none", lang))}</p>')
    q_ = res.get("quote") or (res.get("locator") or {}).get("quote")
    if q_:
        out.append(f'<p><strong>{e(x("quote", lang))}{cl}</strong> <q data-proposal-quote="1">{e(q_)}</q></p>')
    loc = res.get("locator") or res.get("sent_location")
    if loc:
        out.append(f'<p class="mut" data-proposal-locator="1"><strong>{e(x("loc", lang))}{cl}</strong> {e(", ".join(f"{k}={v}" for k, v in sorted(loc.items()) if not isinstance(v, (dict, list))))}</p>')
    if ch:
        out.append(K.table(x("checks", lang), [x("check", lang), x("res", lang)], [[e(x(k, lang)), f'<span data-check="{e(k)}" data-check-state="{e(v)}">{e(x(v, lang))}</span>'] for k, v in ch.items()], numeric_from=9))
    if st in ("ABSTAIN", "REFUSED"):
        out.append(f'<p class="flash" role="status" data-proposal-reason="{e(res.get("reason") or res.get("code") or "")}"><strong>{e(x("why", lang))}{cl}</strong> {e(x("R_" + str(res.get("reason") or res.get("code")), lang))}</p>')
    if res.get("candidates"):
        out.append(f'<p data-proposal-candidates="{len(res["candidates"])}"><strong>{e(x("cands", lang))}{cl}</strong> {e(", ".join(res["candidates"]))}</p>')
    if st == "PROPOSED":
        out.append(f'<p data-financial-support="NOT_ESTABLISHED"><strong>{e(x("support", lang))}{cl}</strong> {e(res.get("financial_support") or "")}</p>')
    elif st == "EXTRACTED":
        out.append(f'<p data-financial-support="NOT_ESTABLISHED"><strong>{e(x("support", lang))}{cl}</strong> {e(x("det_support", lang))}</p>')
    if q_:
        out.append("<p>" + SV.open_html(lang, x("open", lang), "", q_, sha=sha, attrs=' data-inspect-link="1"') + "</p>")          # R03-50 wf (C)
    out.append(f'<p class="mut">{e(x("bind", lang))}</p><p class="mut" data-lifetime="PAGE_VIEW_ONLY">{e(LIFETIME["fr" if lang == "fr" else "en"])}</p><p class="mut" data-live-provider="NOT_TESTED">{e(x("live", lang))}</p>')
    return "".join(out)


def served(desk, lang, q) -> bytes:
    """GET /review/proposal?sha=<document sha256>&label=<printed label>[&ccy=USD]: the parser step alone."""
    return _page(desk, lang, q, None, served_result)


def v_proposal(desk, lang, q, *, provider=None, request=None) -> bytes:
    """The same page in-process, where a test or diagnostic may hand in a provider adapter. The HTTP route uses served()."""
    return _page(desk, lang, q, request, lambda d_, s_, r_: produce(d_, s_, r_, provider=provider))


def _page(desk, lang, q, request, run) -> bytes:
    sha, label, ccy = _q(q, "sha"), _q(q, "label"), _q(q, "ccy").upper()[:3] or None
    if not label and request is None:
        return K.shell(lang, x("title", lang), "thesis", f'<p class="banner">{e(x("lead", lang))}</p><p class="flash" role="status">{e(x("nolabel", lang))}</p>', {"sha": sha}, None)
    req = request or request_for(label, ccy)
    try:
        res = run(desk, sha, req)
    except DeltaRefusal as exc:
        return K.shell(lang, x("title", lang), "thesis", f'<p class="banner">{e(x("lead", lang))}</p><p class="flash" role="alert" data-proposal-status="REFUSED" data-proposal-reason="{e(exc.code)}">{e(x("nodoc", lang))}</p>', {"sha": sha, "label": label}, None)
    link = f'<p><a href="{e(K.href("/review/proposal/check", lang, {"sha": sha}))}">{e("Vérifier une citation proposée dans ce document" if lang == "fr" else "Check a proposed quotation in this document")}</a></p>'
    return K.shell(lang, x("title", lang), "thesis", render(res, req, sha, lang) + link, {"sha": sha, "label": label, "ccy": ccy or ""}, None)

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(LIFETIME, X)
