"""Thesis exports (R03 C3-3 / F5): a values workbook of the condition, domain, result, minimal sets and research queue;
the selected scenario's FORMULA workbook (existing finbook, recalculated independently); and an offline replay bundle.

verify_bundle() reports four separate outcomes and never merges them:
  integrity   every file matches its SHA-256 in the manifest;
  arithmetic  the engine, run offline on the bundled case + spec, reproduces the stored result digest and witness;
  chronology  no bundled source is dated after the case's information cutoff (resolutions included);
  semantic    NOT_VERIFIED — a hash cannot show that a passage supports an interpretation (owner review)."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

from v9.delta import isolation as _ISO                 # R03-48 wp: archives are opened only by the protected reader
from v9.delta import thesis as T, workspace as w
from v9.delta.contracts import DeltaRefusal

BUNDLE_SCHEMA = "yuclaw.thesis.bundle/1"
FILES = ("spec.json", "case.json", "result.json")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def build_bundle(spec: dict, case: dict, result: dict | None = None) -> bytes:
    result = result or T.run_thesis(spec, case)
    parts = {"spec.json": T.dumps(spec).encode(), "case.json": json.dumps(case, sort_keys=True, indent=1, ensure_ascii=False).encode(),
             "result.json": json.dumps(result, sort_keys=True, indent=1, ensure_ascii=False).encode()}
    man = {"schema": BUNDLE_SCHEMA, "entity": spec["entity"], "spec_digest": spec.get("spec_digest"), "case_version": case.get("version"),
           "result_digest": result["result_digest"], "files": {k: _sha(v) for k, v in parts.items()},
           "replay": "python3 -m v9.delta thesis-verify <this zip>   (offline; no network, no model)",
           "rights": "SEC public filings quoted as short passages with their URLs; fictional fixtures labelled", "status": "DRAFT — not owner-approved"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k in sorted(parts):
            zi = zipfile.ZipInfo(k, date_time=(2026, 1, 1, 0, 0, 0)); z.writestr(zi, parts[k])
        z.writestr(zipfile.ZipInfo("MANIFEST.json", date_time=(2026, 1, 1, 0, 0, 0)), json.dumps(man, sort_keys=True, indent=1))
    return buf.getvalue()


def _dates(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("available_at",) and isinstance(v, str):
                yield v
            else:
                yield from _dates(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _dates(v)


def verify_bundle(data: bytes) -> dict:
    out = {"integrity": "FAIL", "arithmetic": "NOT_RUN", "chronology": "NOT_RUN", "semantic": "NOT_VERIFIED", "details": {}}
    try:
        z = _ISO.open_zip(data)
        man = json.loads(z.read("MANIFEST.json")); parts = {k: z.read(k) for k in FILES}
    except (KeyError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        out["details"]["integrity"] = f"unreadable bundle: {exc}"; return out
    bad = [k for k in FILES if _sha(parts[k]) != man["files"].get(k)]
    if bad or set(z.namelist()) != set(FILES) | {"MANIFEST.json"}:
        out["details"]["integrity"] = f"hash mismatch or unexpected files: {bad or sorted(set(z.namelist()) - set(FILES) - {'MANIFEST.json'})}"; return out
    out["integrity"] = "PASS"
    spec = T.loads(parts["spec.json"].decode()); case = json.loads(parts["case.json"]); stored = json.loads(parts["result.json"])
    try:
        again = T.run_thesis(spec, case, solve=[{k: v for k, v in s_.items() if k in ("label", "path", "lo", "hi")} for s_ in (stored.get("solve") or []) if s_.get("path") and "lo" in s_] or None)
    except DeltaRefusal as exc:
        out["arithmetic"] = "FAIL"; out["details"]["arithmetic"] = str(exc); return out
    same_base = again["base"]["result_digest"] == stored["base"]["result_digest"] and again["base"]["binding_margin"] == stored["base"]["binding_margin"]
    wit = (stored.get("search") or {}).get("witness")
    rep = T.replay(spec, case, wit["first"])["status"] if wit else "NO_WITNESS"
    same_search = {k: again["search"].get(k) for k in ("status", "tested", "passing", "failing")} == {k: stored["search"].get(k) for k in ("status", "tested", "passing", "failing")}
    out["arithmetic"] = "PASS" if same_base and same_search and rep in ("REPRODUCED", "NO_WITNESS") else "FAIL"
    out["details"]["arithmetic"] = {"base": same_base, "search": same_search, "witness": rep}
    cutoff = case.get("information_cutoff") or (case.get("as_of") + "T23:59:59Z" if case.get("as_of") and len(case["as_of"]) == 10 else None)
    from v9.delta import source_chrono as SC                              # R03-42 wc (R0342-WC-CHRONO-01): instants, not text order
    raw_cut = case.get("information_cutoff") or case.get("as_of")
    late = sorted({d for d in list(_dates(case)) + list(_dates(spec)) if cutoff and (SC.may_be_after(d, raw_cut) if SC.may_be_after(d, raw_cut) is not None else d > cutoff)})
    out["chronology"] = "PASS" if cutoff and not late else ("FAIL" if late else "UNKNOWN_CUTOFF")
    out["details"]["chronology"] = {"cutoff": cutoff, "after_cutoff": late, "of_which_overlapping_the_cutoff": [d for d in late if SC.after(d, raw_cut) is False],   # IR42-214
                                    "rule": "R03-42 (IR42-02): a date not established at or before the cutoff fails chronology; earlier builds compared the text"}
    out["details"]["semantic"] = "passages are quoted with URLs; whether each supports its reading is an owner review, not a hash check"
    return out


RECEIPTS_SHEET = {"en": "Dated receipts", "fr": "Encaissements datés"}       # X-EXPORT-01 (owner-approved 2026-12-02): written in the export language, skipped by fr_workbook
RX = {"en": {"notice": "Notice", "notice_v": "Research draft: AI-drafted, unreviewed, contains assumed inputs; DRAFT — not owner-approved; not a recommendation.", "question": "Question (id and version)", "unit": "Unit / currency",
             "check": "Payment-date check", "due": "Payment due (date / amount)", "start": "Cash at the start of the period (stated allocation of the period's other flows; an assumption)", "result": "Result when due",
             "paid": "paid on the due date", "unpaid": "unpaid then", "range": "unpaid, depending on the same-day order", "first": "first unpaid (date / amount)", "row": "Row in 'Result by year'", "explain": "How the result follows",
             "explain_v": "{start} at the start + receipts counted by the due date {counted} = {avail} available for {due} due → {paid} paid, {unpaid} unpaid when due (a later receipt does not make the payment on time)",
             "av_title": "Cash available when the payment was processed, by tested order (from the dated engine's order outcomes)", "h_av": ["Tested order", "Payment-day sequence", "Cash available when the payment was processed", "Cash at the start", "Receipts counted before the payment", "Paid", "Unpaid"],
             "av_RECEIPTS_FIRST": "receipts first", "av_PAYMENTS_FIRST": "payment first", "av_edge": "edge-consistent order", "av_nd": "not derivable from the engine output (no figure shown)",
             "av_same": "In every tested order {a} was available when the payment was processed → {p} paid, {u} unpaid when due.", "av_diff": "The cash available when the payment was processed differs by tested order ({lo} to {hi}); each row shows its own figure and result.",
             "av_untested": "{n} edge-consistent order(s) were not tested: no figure is shown for them and the answer stays unresolved.", "av_none": "none",
             "order": "Same-day order", "order_basis": "basis", "order_ref": "source context", "order_note": "note", "edges": "stated edges", "tested": "orders tested", "resolves": "resolves when",
             "h_rc": ["Receipt", "Label", "Amount", "Unit", "Assumed receipt date", "Date status", "Occurrence", "Amount from", "Reference", "Note (as entered)", "In this check", "Support now"],
             "h_dv": ["Receipt", "Bridge (version)", "Exact subtraction", "Source flow period (historical, not the receipt date)", "Operand", "Value", "As printed", "Operand period", "Document (sha256)", "Cell (table/row/col)", "Published", "Source URL (text)"],
             "dv_title": "Derived receipts: computed from two pinned source cells (DERIVED); using the past flow as this receipt is an ASSUMPTION", "rc_title": "Receipts used by this result",
             "LONGER": "longer cumulative period", "SHORTER": "shorter cumulative period", "none": "—", "dv_support": "DERIVED — exact arithmetic on located cells; meaning not reviewed",
             "PAID_WHEN_DUE": "paid in full when due", "SHORT_WHEN_DUE": "not paid in full when due", "UNRESOLVED_SAME_DAY_ORDER": "unresolved: depends on the same-day order", "UNRESOLVED_TIMING": "unresolved: a receipt date is unknown",
             "UNRESOLVED_INCOMPLETE_ORDERS": "unresolved: not every edge-consistent order was tested", "NOT_RUN": "not computed",
             "RECEIVED": "received", "ASSUMED": "assumed to occur", "PLANNED": "planned (not cash)", "CAPACITY": "capacity (not a receipt)", "CUSTOMER_INPUT": "customer input", "ASSUMPTION": "ASSUMPTION", "SOURCE": "SOURCE (cited context)", "DERIVED": "DERIVED (period bridge)",
             "BEFORE_DUE_DATE": "counted before the due date", "SAME_DAY_AS_PAYMENT": "same day as the payment", "AFTER_DUE_DATE": "after the due date (later cash only)", "NOT_COUNTED_UNKNOWN_DATE": "not counted: date unknown",
             "NOT_COUNTED_PLANNED": "not counted: planned", "NOT_A_RECEIPT_CAPACITY": "not counted: capacity", "KNOWN": "known", "UNKNOWN": "unknown", "SUPPORTED": "supported", "STALE": "stale (newer context revision exists)",
             "MISSING": "missing source context", "NOT_SUPPORTED": "not currently supported", "RECEIPTS_FIRST": "receipts before the payment", "PAYMENTS_FIRST": "the payment before receipts", "UNKNOWN_ORDER": "not stated — both orders tested"},
      "fr": {"notice": "Avis", "notice_v": "Brouillon de recherche : rédigé par IA, non revu, contient des données supposées ; BROUILLON — non approuvé par le propriétaire ; pas une recommandation.", "question": "Question (identifiant et version)", "unit": "Unité / devise",
             "check": "Contrôle à la date de paiement", "due": "Paiement exigible (date / montant)", "start": "Trésorerie au début de la période (répartition déclarée des autres flux de la période ; une hypothèse)", "result": "Résultat à l'échéance",
             "paid": "payé à l'échéance", "unpaid": "impayé à cette date", "range": "impayé, selon l'ordre du jour", "first": "premier impayé (date / montant)", "row": "Ligne de « Result by year »", "explain": "Comment le résultat s'obtient",
             "explain_v": "{start} au début + encaissements comptés à l'échéance {counted} = {avail} disponibles pour {due} dus → {paid} payés, {unpaid} impayés à l'échéance (un encaissement postérieur ne rend pas le paiement ponctuel)",
             "av_title": "Trésorerie disponible au moment du paiement, par ordre testé (d'après les résultats par ordre du moteur daté)", "h_av": ["Ordre testé", "Séquence du jour de paiement", "Trésorerie disponible au moment du paiement", "Trésorerie au début", "Encaissements comptés avant le paiement", "Payé", "Impayé"],
             "av_RECEIPTS_FIRST": "encaissements d'abord", "av_PAYMENTS_FIRST": "paiement d'abord", "av_edge": "ordre compatible avec les ordres indiqués", "av_nd": "non dérivable du résultat du moteur (aucun chiffre affiché)",
             "av_same": "Dans chaque ordre testé, {a} étaient disponibles au moment du paiement → {p} payés, {u} impayés à l'échéance.", "av_diff": "La trésorerie disponible au moment du paiement diffère selon l'ordre testé ({lo} à {hi}) ; chaque ligne montre son propre chiffre et son résultat.",
             "av_untested": "{n} ordre(s) compatible(s) n'ont pas été testés : aucun chiffre n'est affiché pour eux et la réponse reste non résolue.", "av_none": "aucun",
             "order": "Ordre du jour", "order_basis": "base", "order_ref": "contexte source", "order_note": "note", "edges": "ordres indiqués", "tested": "ordres testés", "resolves": "se résout quand",
             "h_rc": ["Encaissement", "Libellé", "Montant", "Unité", "Date d'encaissement supposée", "Statut de la date", "Réalisation", "Montant tiré de", "Référence", "Note (telle que saisie)", "Dans ce contrôle", "Appui actuel"],
             "h_dv": ["Encaissement", "Pont (version)", "Soustraction exacte", "Période du flux source (historique, pas la date d'encaissement)", "Opérande", "Valeur", "Tel qu'imprimé", "Période de l'opérande", "Document (sha256)", "Cellule (tableau/ligne/colonne)", "Publié", "URL de la source (texte)"],
             "dv_title": "Encaissements dérivés : calculés à partir de deux cellules sources épinglées (DÉRIVÉ) ; utiliser ce flux passé comme encaissement est une HYPOTHÈSE", "rc_title": "Encaissements utilisés par ce résultat",
             "LONGER": "période cumulée la plus longue", "SHORTER": "période cumulée la plus courte", "none": "—", "dv_support": "DÉRIVÉ — arithmétique exacte sur des cellules localisées ; sens non revu",
             "PAID_WHEN_DUE": "intégralement payé à l'échéance", "SHORT_WHEN_DUE": "non intégralement payé à l'échéance", "UNRESOLVED_SAME_DAY_ORDER": "non résolu : dépend de l'ordre du jour", "UNRESOLVED_TIMING": "non résolu : une date d'encaissement est inconnue",
             "UNRESOLVED_INCOMPLETE_ORDERS": "non résolu : tous les ordres compatibles n'ont pas été testés", "NOT_RUN": "non calculé",
             "RECEIVED": "reçu", "ASSUMED": "supposé se réaliser", "PLANNED": "prévu (pas de trésorerie)", "CAPACITY": "capacité (pas un encaissement)", "CUSTOMER_INPUT": "saisie du client", "ASSUMPTION": "HYPOTHÈSE", "SOURCE": "SOURCE (contexte cité)", "DERIVED": "DÉRIVÉ (pont entre périodes)",
             "BEFORE_DUE_DATE": "compté avant l'échéance", "SAME_DAY_AS_PAYMENT": "le jour du paiement", "AFTER_DUE_DATE": "après l'échéance (trésorerie ultérieure seulement)", "NOT_COUNTED_UNKNOWN_DATE": "non compté : date inconnue",
             "NOT_COUNTED_PLANNED": "non compté : prévu", "NOT_A_RECEIPT_CAPACITY": "non compté : capacité", "KNOWN": "connue", "UNKNOWN": "inconnue", "SUPPORTED": "étayé", "STALE": "périmé (une révision plus récente existe)",
             "MISSING": "contexte source introuvable", "NOT_SUPPORTED": "non étayé actuellement", "RECEIPTS_FIRST": "encaissements avant le paiement", "PAYMENTS_FIRST": "le paiement avant les encaissements", "UNKNOWN_ORDER": "non indiqué — les deux ordres testés"}}


class _N(str):
    """A value the receipts sheet writes as a number under the existing exact-decimal contract (export._put); everything else is text."""


def _availability(d: dict) -> dict:
    """CODEX-XEXPORT-ORDER-01: cash available when the payment was processed, per TESTED order, from the dated engine's own order outcomes.
    Named orders come from the check's scenarios (engine: paid + cash right after the payment); edge-consistent orders from the engine's
    interleavings of the payment day (rerun of the check's own plan; its result digest must match). Available = cash at the start + receipts
    counted before the due date + same-day receipts that precede the payment in THAT order. A figure is shown only when it agrees with the
    engine (named: paid + cash after the payment; interleaved: paid = min(available, due) for the single any-use pool of this check)."""
    from decimal import Decimal as D_
    from v9.delta import fplan as F
    full = d.get("precision") == w.PRECISION_FULL; k_ = int((d.get("scale") or {}).get("factor") or 1)      # R03-33: spec/3 values are exact (maybe 'p/q');
    NUM = (lambda v: w.q(v)) if full else (lambda v: D_(str(v)))                                            # a scaled plan's rerun is divided back by k_
    UN = (lambda v: w.xs(w.q(v) / k_)) if full and k_ != 1 else (lambda v: v)
    rcs = d.get("receipts") or []; amt = {x["id"]: NUM(x["amount"]) for x in rcs if _isnum(str(x.get("amount")))}
    earlier = [x["id"] for x in rcs if x.get("status") == "BEFORE_DUE_DATE"]; same = [x["id"] for x in rcs if x.get("status") == "SAME_DAY_AS_PAYMENT"]
    try:
        start = NUM(d["opening"]); due = NUM(d["due"])
    except Exception:
        return {"rows": [], "untested": 0, "ok": False}
    base = start + sum((amt[i] for i in earlier), NUM(0)); rows = []
    def add(label, seq, before_ids, paid, unpaid, check):
        avail = base + sum((amt[i] for i in before_ids), NUM(0)); key = "→".join(seq)
        ok_ = check(avail)
        prev = next((r for r in rows if r["seq"] == key), None)
        if prev is not None:
            if label not in prev["labels"]:
                prev["labels"].append(label)
            return
        rows.append({"labels": [label], "seq": key, "avail": avail if ok_ else None, "paid": paid, "unpaid": unpaid, "before": earlier + before_ids})
    for sc in d.get("scenarios") or []:
        o = sc.get("order"); first = o == "RECEIPTS_FIRST"
        seq = (same + ["PAY"]) if first else (["PAY"] + same)
        after = NUM(sc.get("cash_after_payment") or "0"); paid = NUM(sc["paid"])
        add(o or sc.get("name"), seq, same if first else [], sc["paid"], sc["unpaid"], lambda a, paid=paid, after=after: a == paid + after)
    untested = 0
    if same and d.get("plan"):
        try:
            res = F.run(d["plan"])
        except Exception:
            res = {}
        if res.get("result_digest") == d.get("result_digest"):
            for it in res.get("interleavings") or []:
                if it.get("date") != d.get("due_date"):
                    continue
                untested += int(it.get("untested_edge_consistent") or 0)
                for o in it.get("orders") or []:
                    seq = list(o.get("order") or []); pp = (o.get("per_payment") or {}).get("PAY")
                    if "PAY" not in seq or pp is None:
                        continue
                    before_ids = [e for e in seq[:seq.index("PAY")] if e in amt and e in same]
                    paid = NUM(UN(pp["paid"]))
                    add("EDGE", [e for e in seq if e == "PAY" or e in same], before_ids, UN(pp["paid"]), UN(pp["unpaid"]), lambda a, paid=paid: min(a, due) == paid)
    return {"rows": rows, "untested": untested, "ok": all(r["avail"] is not None for r in rows)}


def _receipts_sheet(wb, put, spec: dict, result: dict, lang: str, question: dict | None, support: dict | None, notice_extra: str | None):
    """X-EXPORT-01: the evidence behind each payment-date result in the workbook — every receipt of that check (counted or not), its amount,
    assumed date, occurrence, origin, reference and the note as entered; for a DERIVED receipt both pinned operands, the exact subtraction and
    the source flow period (kept apart from the assumed receipt date); the same-day order and the cash available when the payment was processed
    in each tested order (X-EXPORT-01b, CODEX-XEXPORT-ORDER-01); the research-draft notice. Text cells go through export.put_text (exact text,
    formula-like text literal, controls/bidi visible); only amounts marked _N go through the exact-decimal writer (CODEX-XEXPORT-TEXT-02).
    No formula, hyperlink, external link or private path. Nothing is read from the workspace here."""
    from decimal import Decimal as D_
    from openpyxl.styles import Alignment, Border, Font, Side
    from v9.delta import export as EX
    L = RX["fr" if lang == "fr" else "en"]; lab = lambda k: L.get(str(k), str(k)) if k is not None else L["none"]; cl = " : " if lang == "fr" else ": "
    cps = [c for c in (result.get("base") or {}).get("checkpoints") or [] if c.get("dated")]
    if not cps:
        return None
    ws = wb.create_sheet(RECEIPTS_SHEET["fr" if lang == "fr" else "en"]); r = [1]
    # R03-31 W04: a right-aligned number and the left-aligned text in the next column no longer touch ("30aucun"): numbers keep
    # right alignment with an indent, text keeps left alignment with an indent, and table rows get a light cell border. Presentation
    # only: values, types and text are unchanged (no padding is written into any value).
    num_al = Alignment(horizontal="right", vertical="top", wrap_text=True, indent=1); txt_al = Alignment(horizontal="left", vertical="top", wrap_text=True, indent=1)
    hair = Side(style="thin", color="BFBFBF"); grid = Border(left=hair, right=hair, top=hair, bottom=hair)
    def line(*vals, bold=False):
        table_row = sum(v is not None for v in vals) >= 3
        for j, v in enumerate(vals, 1):
            if v is None:
                continue
            c = EX._put(ws, r[0], j, str(v)) if isinstance(v, _N) else EX.put_text(ws, r[0], j, v)
            c.alignment = num_al if isinstance(v, _N) else txt_al
            if table_row:
                c.border = grid
            if bold:
                c.font = Font(bold=True)
        r[0] += 1
    num = lambda v: _N(str(v)) if v is not None and _isnum(str(v)) else (None if v is None else str(v))
    q = question or {}
    line(L["notice"], L["notice_v"] + (f" {notice_extra}" if notice_extra else ""), bold=True)
    line(L["question"], f'{q.get("tid") or (spec.get("question") or {}).get("en") or ""} v{q.get("version") or spec.get("version")} (spec {str(spec.get("spec_digest") or "")[:16]})')
    line(L["unit"], f'{spec.get("unit")} / {spec.get("currency")}')
    for c in cps:
        d = c["dated"]; od = d.get("order") or {}; r[0] += 1
        line(L["check"], f'{c.get("id")}', bold=True)
        line(L["due"], d.get("due_date"), num(d.get("due")))
        line(L["start"], num(d.get("opening")))
        if d.get("state") == "NOT_RUN":
            line(L["result"], lab("NOT_RUN"), d.get("reason") or "", d.get("detail") or "")
        else:
            line(L["result"], lab(d.get("state")), f'{L["paid"]}{cl}{d.get("paid_at_due")}', f'{L["unpaid"]}{cl}{d.get("unpaid_at_due")}')
            if d.get("unpaid_depends_on_order"):
                line(L["range"], f'{(d.get("unpaid_range") or [None, None])[0]} – {(d.get("unpaid_range") or [None, None])[1]}')
            if d.get("first_unpaid"):
                line(L["first"], d["first_unpaid"].get("date"), num(d["first_unpaid"].get("amount")))
            line(L["row"], c.get("id"), num(c.get("margin")), f'{c.get("holds")}')
            av = _availability(d)
            if av["rows"]:
                r[0] += 1; line(L["av_title"], bold=True); line(*L["h_av"], bold=True)
                for a in av["rows"]:
                    name = "; ".join(L["av_edge"] if x_ == "EDGE" else L.get(f"av_{x_}", str(x_)) for x_ in a["labels"])
                    line(name, a["seq"], num(a["avail"]) if a["avail"] is not None else L["av_nd"], num(d.get("opening")), ", ".join(a["before"]) or L["av_none"], num(a["paid"]), num(a["unpaid"]))
                vals = [a["avail"] for a in av["rows"] if a["avail"] is not None]
                if vals and av["ok"] and len({(a["avail"], a["paid"], a["unpaid"]) for a in av["rows"]}) == 1:
                    a0 = av["rows"][0]; line(L["explain"], L["av_same"].format(a=(w.xs(a0["avail"]) if not isinstance(a0["avail"], D_) else format(a0["avail"], "f")), p=a0["paid"], u=a0["unpaid"]))
                elif vals:
                    line(L["explain"], L["av_diff"].format(lo=format(min(vals), "f"), hi=format(max(vals), "f")))
                if av["untested"]:
                    line(L["explain"], L["av_untested"].format(n=av["untested"]))
        stated = od.get("stated") or "UNKNOWN"
        line(L["order"], lab("UNKNOWN_ORDER" if stated == "UNKNOWN" else stated), f'{L["order_basis"]}{cl}{lab(od.get("basis")) if od.get("basis") else L["none"]}', f'{L["order_ref"]}{cl}{od.get("ref") or L["none"]}', f'{L["order_note"]}{cl}{od.get("note") or L["none"]}')
        for e in od.get("edges") or []:
            line(L["edges"], f'{e.get("earlier")} → {e.get("later")}', f'{L["order_basis"]}{cl}{lab(e.get("basis"))}', f'{L["order_ref"]}{cl}{e.get("ref") or L["none"]}', f'{L["order_note"]}{cl}{e.get("note") or L["none"]}')
        line(L["tested"], ", ".join(od.get("orders_tested") or []) or L["none"], (f'{L["resolves"]}{cl}{od["resolves_when"]}' if od.get("resolves_when") else ""))
        r[0] += 1; line(L["rc_title"], bold=True); line(*L["h_rc"], bold=True)
        for x in d.get("receipts") or []:
            sup = (support or {}).get(x.get("id"))
            line(x.get("id"), x.get("label") or "", num(x.get("amount")), f'{spec.get("unit")}', x.get("date") or lab("UNKNOWN"), lab(x.get("date_status")), lab(x.get("occurrence")), lab(x.get("origin")), x.get("ref") or L["none"],
                 x.get("note") or "", lab(x.get("status")), (lab(sup) if sup else (L["dv_support"] if x.get("origin") == "DERIVED" else L["none"])))
        dvs = [x for x in d.get("receipts") or [] if x.get("derived")]
        if dvs:
            r[0] += 1; line(L["dv_title"], bold=True); line(*L["h_dv"], bold=True)
            for x in dvs:
                dv = x["derived"]; res_ = dv.get("result") or {}; per = res_.get("period") or {}; br = dv.get("bridge") or {}
                for o in dv.get("operands") or []:
                    op = o.get("period") or {}; loc = o.get("locator") or {}
                    line(x.get("id"), f'{br.get("id")}@{br.get("revision")}', dv.get("equation"), f'{per.get("start")} – {per.get("end")}', lab(o.get("role")), num(o.get("value")), o.get("raw") or "", f'{op.get("start")} – {op.get("end")}',
                         o.get("doc_sha256"), f'{loc.get("table")}/{loc.get("row")}/{loc.get("col")}', (o.get("published_at") or o.get("retrieved_at") or "")[:10], o.get("url") or "")
    for col, wdt in zip("ABCDEFGHIJKL", (30, 36, 22, 16, 22, 16, 18, 22, 22, 40, 26, 24)):          # X-EXPORT-01b: readable widths; text wraps
        ws.column_dimensions[col].width = wdt
    return ws


# R03-42 wi (R0342-WI-05): the values workbook's own labels in the export language (sheet names stay as they are: they are references)
VL = {"en": {}, "fr": {"Field": "Champ", "Value": "Valeur", "Question": "Question", "Entity": "Entité", "Currency / unit": "Devise / unité", "Template": "Modèle", "Period": "Période",
                       "Condition": "Condition", "Formula": "Formule", "Financing policy": "Politique de financement", "Case": "Cas", "Spec": "Spécification", "Base result": "Résultat de base",
                       "Binding period / margin": "Période déterminante / marge", "Status": "Statut", "DRAFT — not owner-approved": "BROUILLON — non approuvé par le propriétaire", "Limit": "Limite",
                       "Path": "Chemin", "Origin": "Origine", "Note / source": "Note / source", "As of": "Date de référence", "Cash available for operations": "Trésorerie disponible pour l’exploitation",
                       "Margin vs condition": "Marge par rapport à la condition", "Holds": "Tient", "Binding period": "Période déterminante", "Binding margin": "Marge déterminante", "Set": "Ensemble",
                       "Note": "Note", "Rank": "Rang", "Switches condition": "Inverse la condition", "Modeled swing": "Écart modélisé", "Source to seek": "Source à rechercher", "Queue state": "État de la file",
                       "Point": "Point", "Margin": "Marge", "Engine result digest": "Empreinte du résultat du moteur", "Replay": "Rejouer"}}
STATUS_FR = {"HOLDS": "TIENT (HOLDS)", "FAILS": "ÉCHOUE (FAILS)"}


def _vl(k: str, lang: str) -> str:
    return VL["fr" if lang == "fr" else "en"].get(k, k)


def _st(v, lang: str):
    return STATUS_FR.get(v, v) if lang == "fr" and isinstance(v, str) else v


def _exact_format(c) -> None:
    """R03-42 wi (R0342-WI-04): a recorded number is DISPLAYED with every recorded decimal. A spreadsheet's General format shows at most
    11 characters, so 109.99999999 would read 110 (and two tested points 109.99999998 / 110 would both read 110). Value and type unchanged."""
    from decimal import Decimal, InvalidOperation
    v = c.value
    if isinstance(v, bool) or not isinstance(v, (int, float, Decimal)) or c.number_format not in ("General",):
        return
    try:
        d = Decimal(repr(v)) if isinstance(v, float) else Decimal(v)
    except (InvalidOperation, ValueError):
        return
    if not d.is_finite():
        return
    k = max(0, -d.normalize().as_tuple().exponent)
    if k:
        c.number_format = "0." + "0" * k
    elif len(str(abs(int(d)))) > 11:
        c.number_format = "0"


def _values_layout(wb, lang: str) -> None:
    """R03-42 wi (R0342-WI-04/06): readable at 100 % and printable. Column widths from the content (capped; longer text wraps with a row
    tall enough), exact number display, landscape one-page-wide printing. Presentation only: no value, type, formula or sheet changes."""
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.properties import PageSetupProperties
    from v9.delta.finbook import _lines
    rc = set(RECEIPTS_SHEET.values())
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    _exact_format(c)
        ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        if ws.title in rc:                                                    # the receipts sheet keeps its own widths (X-EXPORT-01)
            continue
        cap = 70 if ws.max_column <= 2 else 48
        width = {}
        for row in ws.iter_rows():
            for c in row:
                if c.value is None:
                    continue
                n = len(str(c.value)) if not isinstance(c.value, (int, float)) or isinstance(c.value, bool) else len(format(c.value, "f") if not isinstance(c.value, float) else repr(c.value)) + 1
                width[c.column] = max(width.get(c.column, 0), n)
        for j, n in width.items():
            ws.column_dimensions[get_column_letter(j)].width = max(10, min(cap, n + 2))
        for row in ws.iter_rows():
            lines = 1
            for c in row:
                if isinstance(c.value, str) and len(c.value) + 2 > ws.column_dimensions[get_column_letter(c.column)].width:
                    c.alignment = Alignment(wrap_text=True, vertical="top"); lines = max(lines, _lines(c.value, ws.column_dimensions[get_column_letter(c.column)].width))
            if lines > 1:
                ws.row_dimensions[row[0].row].height = 15 * lines


def thesis_workbook(spec: dict, result: dict, lang: str = "en", *, question: dict | None = None, receipt_support: dict | None = None, notice_extra: str | None = None, case: dict | None = None) -> bytes:
    """Values-only workbook (no formulas, no macros, no external links). The arithmetic workbook is witness_workbook().
    X-EXPORT-01: a question with a dated payment-date check also gets the sheet RECEIPTS_SHEET (other questions are unchanged).
    R03-42 wi: labels in the export language, the case's as-of date (from `case` when the spec's case reference does not carry it),
    exact number display and a readable, printable layout."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from decimal import Decimal
    from v9.delta import export as EX
    wb = Workbook(); b = Font(bold=True)
    def sheet(title, header, rows, first=False):
        ws = wb.active if first else wb.create_sheet(); ws.title = title
        for j, h in enumerate(header, 1):
            EX.put_text(ws, 1, j, _vl(h, lang)).font = b
        for i, r in enumerate(rows, 2):
            for j, v in enumerate(r, 1):                                # R03-17a: shared typed writer; no apostrophe added to the value, '0012' stays text
                EX._put(ws, i, j, v) if isinstance(v, (str, int, Decimal)) and not isinstance(v, bool) else ws.cell(row=i, column=j, value=v)
        return ws
    from v9.delta.thesis_view import tr
    q = spec.get("question") or {}
    fr_ = lang == "fr"; as_of = spec["case"].get("as_of") or (case or {}).get("as_of")
    as_of_t = (f"(au {as_of})" if fr_ else f"(as of {as_of})") if as_of else ("(date de référence non enregistrée)" if fr_ else "(as of: not recorded)")
    L_ = lambda rows: [[_vl(r[0], lang)] + list(r[1:]) for r in rows]
    sheet("Condition", ["Field", "Value"], L_([["Question", q.get(lang) or q.get("en") or ""], ["Entity", spec["entity"]], ["Currency / unit", spec["unit"]], ["Template", spec["template"]],
          ["Period", f"{spec['from']}–{spec['through']} " + ("(fins de période)" if fr_ else "(year-ends)")], ["Condition", f"{spec['operator']} {spec['threshold']}"], ["Formula", T.formula(spec, lang)],
          ["Financing policy", spec["financing_policy"]], ["Case", f"v{spec['case'].get('version')} {spec['case'].get('digest', '')[:16]} {as_of_t}"],
          ["Spec", f"v{spec.get('version')} {spec.get('spec_digest', '')[:16]}"], ["Base result", _st(result["base"]["status"], lang)],
          ["Binding period / margin", f"{result['base']['binding_period']} / {result['base']['binding_margin']}"], ["Status", _vl("DRAFT — not owner-approved", lang)]] + [["Limit", x] for x in T.LIMITS]), first=True)
    sheet("Assumptions", ["Path", "Value", "Origin", "Note / source", "As of"],
          [[p, json.dumps(v) if isinstance(v, (list, dict, bool)) else v, (T._origin_for(spec, p) or {}).get("origin"), (T._origin_for(spec, p) or {}).get("note") or (T._origin_for(spec, p) or {}).get("ref"),
            (T._origin_for(spec, p) or {}).get("as_of")] for p, v in T._leaves(spec["base"])])
    sheet("Result by year", ["Period", "Cash available for operations", "Margin vs condition", "Holds"], [[r["period"], r["value"], r["margin"], r["holds"]] for r in result["base"]["periods"]])
    s = result.get("search") or {}
    axes = [a["name"] for a in s.get("axes", [])]
    sheet("Tested domain", [tr(a["label"], lang, page=False) for a in s.get("axes", [])] + ["Status", "Binding period", "Binding margin"], [[r["point"].get(a) for a in axes] + [_st(r["status"], lang), r.get("binding_period"), r.get("binding_margin")] for r in s.get("rows", [])])
    ms = result.get("minimal_sets") or {}
    sheet("Minimal change sets", ["Set", "Status", "Binding margin"], [[" + ".join(e["set"]), _st(e["status"], lang), e["binding_margin"]] for e in ms.get("evaluated", [])] + [[_vl("Note", lang), ms.get("note") or ms.get("refused"), None]])
    sheet("Next evidence", ["Rank", "Question", "Switches condition", "Modeled swing", "Source to seek", "Queue state"],
          [[r.get("rank"), tr(r["question"], lang, page=False), r.get("can_switch_condition"), r.get("modeled_swing"), tr(r.get("source_to_seek"), lang, page=False), r.get("queue")] for r in result["queue"]["queue"]])
    if s.get("witness"):
        wi = s["witness"]["first"]
        sheet("Counterexample", ["Field", "Value"], L_([["Point", json.dumps(wi["point"])], ["Binding period", wi["binding_period"]], ["Margin", wi["binding_margin"]],
              ["Engine result digest", wi["result_digest"]], ["Replay", "python3 -m v9.delta thesis-verify <bundle>"]]))
    _receipts_sheet(wb, lambda ws_, i, j, v: (EX._put(ws_, i, j, v) if isinstance(v, (str, int, Decimal)) and not isinstance(v, bool) else ws_.cell(row=i, column=j, value=v)), spec, result, lang, question, receipt_support, notice_extra)
    _values_layout(wb, lang)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


def _isnum(v) -> bool:
    if not isinstance(v, str):
        return False
    try:
        float(v); return v.strip() != "" and v.lower() not in ("nan", "inf", "-inf", "infinity")
    except ValueError:
        return False


def witness_workbook(spec: dict, case: dict, assumptions: dict, name: str, lang: str = "en") -> tuple[bytes, dict]:
    """Formula workbook of exactly the selected scenario (the witness or base), through the existing finbook writer."""
    from v9.delta import finbook
    res = w.run(case, assumptions)
    ov = ()
    if res.get("precision") == w.PRECISION_FULL:                                     # R03-33: what is exact and what the spreadsheet recomputes
        ov = (("YUCLAW values (column C) are the full exact result (thesis spec/3): an exact fraction or a value longer than 15 digits is written as exact text. "
               "Spreadsheet formulas recompute in binary floating point (about 15 significant digits) and are a recomputation aid, not the decision.") if lang != "fr" else
              ("Les valeurs YUCLAW (colonne C) sont le résultat exact complet (thesis spec/3) : une fraction exacte ou une valeur de plus de 15 chiffres est écrite en texte exact. "
               "Les formules du tableur recalculent en virgule flottante binaire (environ 15 chiffres significatifs) ; elles aident à recalculer, elles ne décident pas."),)
    return finbook.financing_workbook(w.effective_case(case, assumptions), res, scenario_name=name, lang=lang, overview_lines=ov), res


def fr_workbook(data: bytes, skip_sheets=("Sources", RECEIPTS_SHEET["fr"])) -> bytes:
    """French pass over an exported workbook: literal explanation text is shown in French where a translation exists;
    formulas, numbers, identifiers and the source-excerpt sheet (original-language passages) are left unchanged."""
    from openpyxl import load_workbook
    from v9.delta.i18n_fr import fr
    from v9.delta.thesis_view import tr
    wb = load_workbook(io.BytesIO(data))
    for ws in wb:
        if ws.title in skip_sheets:
            continue
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.data_type != "f" and not c.value.startswith("="):
                    t = tr(c.value, "fr", page=False)
                    if t == c.value:
                        t = fr(c.value)
                    if t != c.value:
                        c.value = t
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()
