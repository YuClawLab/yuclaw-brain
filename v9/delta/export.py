"""Review view, changes.xlsx and the portable evidence packet, plus an independent verifier.

changes.xlsx: a NEW workbook of literal values (Decimal-exact text for money, no formulas, no macros, no external links).
Formula-calculation support: NONE — every number was computed by v9.delta.model and is written as a value; there are no
cached formula results to pass off as recalculated. Untrusted text never becomes a formula: every string cell is forced
to the string type with a quote prefix when it starts with = + - @ or a control character.

Packet: a zip with fixed member names, a manifest of sha256+length per member, the proposal, baseline, facts, sources
(text only where the rights class allows), review decision and the xlsx. verify_packet() recomputes digests AND re-runs
the model from baseline+changes; it reports integrity and arithmetic separately from source entailment (NOT_VERIFIED)
and reviewer identity (NOT_AUTHENTICATED)."""
from __future__ import annotations

import io
import json
import pathlib
import re
import zipfile
from decimal import Decimal

from openpyxl import Workbook, load_workbook

from v3.receipts.contracts import canonical_json, digest
from v9.delta import contracts, model, proposal as prop
from v9.delta.contracts import DeltaRefusal, TEXT_RIGHTS
from v9.delta.store import DeltaStore, now_ts, public_tree_root

FORMAT = "yuclaw.delta-packet/1"
MANIFEST = "PACKET_MANIFEST.json"
MEMBERS = ("proposal.json", "baseline_revision.json", "facts.json", "sources.json", "obligations.json", "review.json", "task.json", "view.json", "changes.xlsx", "VERIFY.md")
MAX_MEMBER = 16 << 20
_DANGEROUS = re.compile(r"^[\s\u00a0]*[=+\-@]|^[\t\r]|[\x00-\x08\x0b\x0c\x0e-\x1f]")   # R03-17a: whitespace before =,+,-,@ too
_NUM = re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$")                 # R03-17a: canonical decimals only; '0012' or '-007' is an identifier (text)
LIMITS = ["Integrity (hashes) and arithmetic (recomputation) are checked here. Source entailment — whether the cited text supports each value — is NOT checked and is marked NOT_VERIFIED.",
          "The reviewer label is not an authenticated identity, a signature or a trust decision (NOT_AUTHENTICATED).",
          "Figures are model sensitivities to typed inputs: not a valuation, not a forecast, not a probability, not investment advice.",
          "Missing or unparsed values are UNKNOWN, never zero. A funding gap is reported, never filled by implied financing."]

# R03-49 lead (R0349-LEAD-FR-WORKBENCH-01): French display of LIMITS on the French /export page. LIMITS itself (written into manifests) is unchanged.
LIMITS_FR = ["L’intégrité (empreintes) et l’arithmétique (recalcul) sont vérifiées ici. L’appui par la source — si le texte cité soutient chaque valeur — n’est PAS vérifié et est marqué non vérifié (NOT_VERIFIED).",
             "L’étiquette de l’examinateur n’est ni une identité authentifiée, ni une signature, ni une décision de confiance (NOT_AUTHENTICATED).",
             "Les chiffres sont des sensibilités du modèle aux données saisies : ni une évaluation, ni une prévision, ni une probabilité, ni un conseil en placement.",
             "Une valeur absente ou non lue est INCONNUE, jamais zéro. Un manque de financement est signalé, jamais comblé par un financement supposé."]


def limits_display(lang) -> list:
    return [x.replace(" :", "\u00a0:") for x in LIMITS_FR] if lang == "fr" else list(LIMITS)


_T = {"en": {"summary": "Summary", "changes": "Changes", "outputs": "Outputs", "unknowns": "Unknowns", "counter": "Counterevidence", "prov": "Provenance",
             "assumption": "Assumption", "slot": "Model slot", "before": "Before", "after": "After", "unit": "Unit", "currency": "Currency", "period": "Period",
             "epistemic": "Status", "facts": "Facts", "sources": "Sources", "rationale": "Rationale", "year": "Year", "output": "Output", "delta": "Delta",
             "relative": "Relative change (%)", "code": "Code", "severity": "Severity", "detail": "Detail", "state": "Review state", "decision": "Decision",
             "reviewer": "Reviewer label (not authenticated)", "nocalc": "Formula calculation support: NONE — all values are literals computed by v9.delta.model; this workbook contains no formulas.",
             "fictional": "FICTIONAL DATA — synthetic fixture, not a company observation or valuation.", "item": "Item", "value": "Value"},
      "fr": {"summary": "Résumé", "changes": "Changements", "outputs": "Résultats", "unknowns": "Inconnues", "counter": "Contre-preuves", "prov": "Provenance",
             "assumption": "Hypothèse", "slot": "Case du modèle", "before": "Avant", "after": "Après", "unit": "Unité", "currency": "Devise", "period": "Période",
             "epistemic": "Statut", "facts": "Faits", "sources": "Sources", "rationale": "Justification", "year": "Année", "output": "Résultat", "delta": "Écart",
             "relative": "Variation relative (%)", "code": "Code", "severity": "Gravité", "detail": "Détail", "state": "État de revue", "decision": "Décision",
             "reviewer": "Libellé du réviseur (non authentifié)", "nocalc": "Prise en charge du calcul de formules : AUCUNE — toutes les valeurs sont des littéraux calculés par v9.delta.model ; ce classeur ne contient aucune formule.",
             "fictional": "DONNÉES FICTIVES — jeu synthétique, ni observation d'entreprise ni valorisation.", "item": "Élément", "value": "Valeur"}}


def t(key: str, lang: str) -> str:
    return _T.get(lang, _T["en"])[key]


# ------------------------------------------------------------------ view
def proposal_view(store: DeltaStore, proposal_id: str, lang: str = "en") -> dict:
    p = store.get("ChangeProposal", proposal_id)
    if p is None:
        raise DeltaRefusal("UNKNOWN_PROPOSAL", proposal_id)
    baseline = store.get("ModelRevision", p["baseline_revision_id"]); task = store.get("TaskSetup", p["task_id"])
    st = prop.state(store, proposal_id)
    fact_ids = sorted({f for c in p["changes"] for f in c["fact_ids"]})
    facts = [store.get("Fact", f) for f in fact_ids]
    source_ids = sorted({f["source_id"] for f in facts if f} | {s for c in p["changes"] for s in c["after"]["source_ids"]})
    sources = [v for sid in source_ids for v in store.source_versions(sid)]
    fictional = any(s["fictional"] for s in sources) or any((store.get("Source", sid) or {}).get("fictional") for sid in source_ids)
    return {"format": "yuclaw.delta-view/1", "lang": lang, "generated_at": now_ts(), "task": task, "proposal": p, "baseline": baseline, "state": st,
            "facts": facts, "sources": sources, "obligations": [o for o in store.records("Obligation") if o["entity"] == baseline["entity"]],
            "fictional": fictional, "limits": LIMITS}


# ------------------------------------------------------------------ xlsx
MAX_EXCEL_DIGITS = 15     # an Excel number is an IEEE double; longer exact decimals are written as text to stay exact


def put_text(ws, row: int, col: int, v):
    """R03-17a shared typed writer for untrusted text (labels, ids, explanations, URLs, owner/source/package/model text): an explicit
    string cell holding the exact text, never a formula, never a number, never a hyperlink. Characters a worksheet cannot hold or that
    would change silently (C0 controls; CR becomes LF in XML) and invisible/bidi characters are written as visible code points
    ([U+000D]); a text starting (after optional whitespace) with =, +, -, @ or a tab also carries quotePrefix, so editing the cell in a
    spreadsheet application keeps it text. No apostrophe is added to the value itself."""
    from v9.delta.textsafe import reveal
    c = ws.cell(row=row, column=col)
    v = "" if v is None else str(v)
    v = reveal(v)
    c.value = v; c.data_type = "s"
    if _DANGEROUS.search(v):
        c.quotePrefix = True
    return c


def put_number(ws, row: int, col: int, v):
    """A declared numeric cell: an exact Decimal (canonical decimal text, int or Decimal), or text when it would lose digits."""
    c = ws.cell(row=row, column=col)
    if v is None:
        c.value = None; return c
    t = format(v, "f") if isinstance(v, Decimal) else str(v)
    if not _NUM.match(t):
        raise DeltaRefusal("EXPORT_NUMBER", f"{t[:40]!r} is not a canonical decimal for a numeric column")
    if len(t.replace("-", "").replace(".", "").lstrip("0") or "0") <= MAX_EXCEL_DIGITS:
        c.value = Decimal(t); return c
    return put_text(ws, row, col, t)


FORMULA_FUNCTIONS = {"MIN", "MAX", "IF", "SUM", "ROUND", "ABS"}


def put_formula(ws, row: int, col: int, formula: str):
    """Only application-owned, fixed-template formulas (built by YUCLAW from sanitised defined names, cell references and constants),
    never from data: arithmetic over names/references and an allowlist of functions; no strings, concatenation, sheet or external
    references, brackets or other functions (so no HYPERLINK, WEBSERVICE, DDE, …)."""
    c = ws.cell(row=row, column=col)
    body = formula[1:] if isinstance(formula, str) and formula.startswith("=") else None
    funcs = {f.upper() for f in re.findall(r"([A-Za-z_][A-Za-z0-9_.]*)\s*\(", body or "")}
    if body is None or funcs - FORMULA_FUNCTIONS or not re.fullmatch(r"[A-Za-z0-9_.+\-*/(), <>=$]*", body):
        raise DeltaRefusal("EXPORT_FORMULA", "not an application formula (defined names, cell references, arithmetic and MIN/MAX/IF/SUM/ROUND/ABS only)")
    c.value = formula
    return c


def _put(ws, row: int, col: int, v):
    """Untyped legacy writer: canonical decimals become numbers, everything else is text through put_text()."""
    c = ws.cell(row=row, column=col)
    if v is None:
        c.value = None; return c                  # blank: not applicable. UNKNOWN values are written as the literal word by the caller
    if isinstance(v, bool):
        c.value = "true" if v else "false"; c.data_type = "s"; return c
    if isinstance(v, (int, Decimal)):
        v = format(v, "f") if isinstance(v, Decimal) else str(v)
    if isinstance(v, str) and _NUM.match(v):
        if len(v.replace("-", "").replace(".", "").lstrip("0") or "0") <= MAX_EXCEL_DIGITS:
            c.value = Decimal(v); return c      # exact decimal written as a number literal
        return put_text(ws, row, col, v)        # too many digits for a double: exact text
    if not isinstance(v, str):
        v = json.dumps(v, ensure_ascii=False, sort_keys=True)
    return put_text(ws, row, col, v)            # never a formula, whatever the text starts with


def _header(ws, cols):
    for i, h in enumerate(cols, 1):
        _put(ws, 1, i, h)


def changes_xlsx(view: dict) -> bytes:
    lang = view["lang"]; p = view["proposal"]; b = view["baseline"]
    wb = Workbook(); ws = wb.active; ws.title = t("summary", lang)
    rows = [(t("item", lang), t("value", lang)), ("proposal_id", p["proposal_id"]), ("task_id", p["task_id"]), ("entity", b["entity"]), ("baseline_revision_id", b["revision_id"]),
            ("baseline_digest", p["baseline_digest"]), ("proposal_digest", p["proposal_digest"]), ("arithmetic_digest", p["arithmetic_digest"]), ("as_of", p["as_of"]),
            (t("state", lang), view["state"]["state"]), (t("decision", lang), (view["state"]["decision"] or {}).get("decision")), (t("reviewer", lang), (view["state"]["decision"] or {}).get("reviewer_label")),
            ("support_assessment", p["counterevidence"]["support_assessment"]), ("cash_measure", p["after_outputs"]["cash_measure"]), ("note", t("nocalc", lang))]
    if view["fictional"]:
        rows.append(("warning", t("fictional", lang)))
    for lim in view["limits"]:
        rows.append(("limit", lim))
    for r, (k, v) in enumerate(rows, 1):
        _put(ws, r, 1, k); _put(ws, r, 2, v)
    ws2 = wb.create_sheet(t("changes", lang))
    _header(ws2, [t("assumption", lang), t("slot", lang), t("period", lang), t("before", lang), t("after", lang), t("unit", lang), t("currency", lang), t("epistemic", lang), t("facts", lang), t("sources", lang), t("rationale", lang)])
    for r, c in enumerate(p["changes"], 2):
        a = c["after"]; bf = c["before"] or {}
        for col, v in enumerate([c["assumption_id"], a["slot"], a["period"], ("UNKNOWN" if bf.get("value") is None else bf["value"]) if bf else "(new)", "UNKNOWN" if a["value"] is None else a["value"], a["unit"], a["currency"], a["epistemic"], ", ".join(c["fact_ids"]), ", ".join(a["source_ids"]), c["rationale"] or ""], 1):
            _put(ws2, r, col, v)
    ws3 = wb.create_sheet(t("outputs", lang))
    _header(ws3, [t("year", lang), t("output", lang), t("before", lang), t("after", lang), t("delta", lang), t("unit", lang), t("relative", lang), t("epistemic", lang)])
    r = 2
    for y in model.YEARS:
        for k in model.OUTPUTS:
            e = p["effects"]["years"][y][k]
            unk = lambda x: "UNKNOWN" if (x is None and e["status"] == "UNKNOWN") else x
            for col, v in enumerate([y, k, unk(e["before"]), unk(e["after"]), unk(e["delta"]), e["unit"], (e.get("relative") or {}).get("value_percent"), e["status"]], 1):
                _put(ws3, r, col, v)
            r += 1
    ws4 = wb.create_sheet(t("unknowns", lang)); _header(ws4, [t("item", lang)])
    for r, u in enumerate(p["unknowns"] or ["—"], 2):
        _put(ws4, r, 1, u)
    ws5 = wb.create_sheet(t("counter", lang)); _header(ws5, [t("code", lang), t("severity", lang), t("detail", lang), t("assumption", lang)])
    for r, f in enumerate(p["counterevidence"]["findings"], 2):
        for col, v in enumerate([f["code"], f["severity"], f["detail"], f.get("assumption_id")], 1):
            _put(ws5, r, col, v)
    r0 = len(p["counterevidence"]["findings"]) + 3
    _put(ws5, r0, 1, "what_would_reverse")
    for i, w in enumerate(p["counterevidence"]["what_would_reverse"], r0 + 1):
        _put(ws5, i, 1, w["assumption_id"]); _put(ws5, i, 2, w["would_reverse"])
    ws6 = wb.create_sheet(t("prov", lang)); _header(ws6, [t("item", lang), t("value", lang)])
    prov = [("calculator", p["after_outputs"]["calculator"]), ("precision", p["after_outputs"]["precision_note"]), ("baseline_input_digest", p["baseline_input_digest"]),
            ("input_digest", p["input_digest"]), ("output_digest", p["output_digest"]), ("generated_at", view["generated_at"]), ("formula_calculation_support", "NONE"),
            ("number_precision", f"numbers with up to {MAX_EXCEL_DIGITS} significant digits are Excel numbers; longer exact decimals are written as text so no digit is lost")]
    for s in view["sources"]:
        prov.append((f"source {s['source_id']} v{s['version']}", f"{s['title']} | rights={s['rights']} | sha256={s['sha256']} | published_at={s['published_at'] or 'UNKNOWN'} | available_as_of={s['available_as_of']}"))
    for f in view["facts"]:
        if f:
            prov.append((f"fact {f['fact_id']}", f"{f['metric']} {f['period']['label']} = {f['value']} {f['unit']} | {f['epistemic']} | {f['support_review_status']} | locator={json.dumps(f['locator'], sort_keys=True)}"))
    for r, (k, v) in enumerate(prov, 2):
        _put(ws6, r, 1, k); _put(ws6, r, 2, v)
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()


def xlsx_has_no_formulas(data: bytes) -> bool:
    from v9.delta import isolation as _ISO                                # R03-48 wp: a packet's workbook may come from elsewhere: protected reader
    wb = _ISO.load_workbook(data)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.data_type == "f" or (isinstance(c.value, str) and c.value.startswith("=") and not c.quotePrefix):
                    return False
    return True


# ------------------------------------------------------------------ packet
def _safe_out(path) -> pathlib.Path:
    p = pathlib.Path(path)
    if not p.is_absolute() or ".." in p.parts:
        raise DeltaRefusal("EXPORT_PATH", "absolute path without traversal segments required")
    rp = p.resolve()
    if not rp.parent.is_dir():
        raise DeltaRefusal("EXPORT_PATH", f"directory {rp.parent} does not exist")
    pub = public_tree_root(rp.parent)
    if pub is not None and "internal" not in rp.parent.relative_to(pub).parts[:1]:
        raise DeltaRefusal("EXPORT_IN_PUBLIC_TREE", f"{rp} lies inside the public repository {pub}")
    return rp


def _public_source(s: dict) -> dict:
    out = {k: v for k, v in s.items() if k != "text"}
    out["text"] = s["text"] if s["rights"] in TEXT_RIGHTS else None
    out["text_included"] = s["text"] is not None and s["rights"] in TEXT_RIGHTS
    return out


def build_packet(store: DeltaStore, proposal_id: str, out_path, *, lang: str = "en", op_id: str, actor: str = "owner") -> dict:
    view = proposal_view(store, proposal_id, lang)
    p = view["proposal"]; xlsx = changes_xlsx(view)
    if not xlsx_has_no_formulas(xlsx):
        raise DeltaRefusal("XLSX_FORMULA", "generated workbook unexpectedly contains a formula")
    members = {"proposal.json": canonical_json(p), "baseline_revision.json": canonical_json(view["baseline"]), "facts.json": canonical_json(view["facts"]),
               "sources.json": canonical_json([_public_source(s) for s in view["sources"]]), "obligations.json": canonical_json(view["obligations"]),
               "review.json": canonical_json(view["state"]["decision"]), "task.json": canonical_json(view["task"]), "view.json": canonical_json({k: v for k, v in view.items() if k not in ("proposal", "baseline", "facts", "sources", "obligations", "task")}),
               "changes.xlsx": xlsx}
    import hashlib
    man = {"format": FORMAT, "packet_id": f"dpk-{p['proposal_digest'][:16]}", "created_at": now_ts(), "lang": lang, "proposal_id": proposal_id,
           "proposal_digest": p["proposal_digest"], "arithmetic_digest": p["arithmetic_digest"], "baseline_digest": p["baseline_digest"],
           "review_state": view["state"]["state"], "fictional": view["fictional"], "limits": LIMITS,
           "files": {n: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in members.items()}}
    members["VERIFY.md"] = _verify_md(man).encode("utf-8")
    man["files"]["VERIFY.md"] = {"sha256": hashlib.sha256(members["VERIFY.md"]).hexdigest(), "bytes": len(members["VERIFY.md"])}
    man_bytes = canonical_json(man)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in [(MANIFEST, man_bytes)] + sorted(members.items()):
            zi = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = (0o100600 << 16)
            z.writestr(zi, data)
    data = buf.getvalue(); out = _safe_out(out_path)
    tmp = out.with_name(out.name + ".tmp"); tmp.write_bytes(data); tmp.replace(out)
    xlsx_path = out.with_name(out.stem + "_changes.xlsx"); xlsx_path.write_bytes(xlsx)
    rec = {"export_id": f"exp:{op_id}", "proposal_id": proposal_id, "proposal_digest": p["proposal_digest"], "packet_sha256": hashlib.sha256(data).hexdigest(),
           "packet_bytes": len(data), "packet_path": str(out), "xlsx_path": str(xlsx_path), "xlsx_sha256": hashlib.sha256(xlsx).hexdigest(), "lang": lang, "created_at": man["created_at"]}
    store.put("ExportRecord", rec, op_id=op_id, actor=actor)
    return rec


def _verify_md(man: dict) -> str:
    lines = [f"# YUCLAW delta packet {man['packet_id']}", "", "Verify with:  python3 -m v9.delta verify <this.zip>", "",
             "The verifier recomputes every member hash, re-derives the proposal identity, re-runs the three-year cash bridge from the baseline assumptions plus the proposed changes, and checks that any review decision binds this exact proposal and baseline.", "",
             "What it does NOT establish:"] + [f"- {x}" for x in man["limits"]] + ["", f"proposal_digest: {man['proposal_digest']}", f"arithmetic_digest: {man['arithmetic_digest']}", f"baseline_digest: {man['baseline_digest']}", f"review_state at export: {man['review_state']}"]
    if man["fictional"]:
        lines += ["", "FICTIONAL: this packet carries synthetic fixture data only."]
    return "\n".join(lines) + "\n"


def read_packet(path) -> dict:
    raw = pathlib.Path(path).read_bytes()
    from v9.delta import isolation as _ISO                                # R03-48 wp: the archive is opened only by the protected reader
    try:
        zz = _ISO.open_zip(raw)
    except zipfile.BadZipFile:
        raise DeltaRefusal("NOT_A_ZIP", str(path)) from None
    members = {}
    with zz as z:
        for zi in z.infolist():
            if zi.filename not in MEMBERS and zi.filename != MANIFEST:
                raise DeltaRefusal("UNEXPECTED_MEMBER", zi.filename)
            if zi.file_size > MAX_MEMBER:
                raise DeltaRefusal("MEMBER_TOO_LARGE", zi.filename)
            members[zi.filename] = z.read(zi)
    import hashlib
    return {"zip_sha256": hashlib.sha256(raw).hexdigest(), "members": members}


def verify_packet(path) -> dict:
    checks = []; result = {"integrity": "FAIL", "arithmetic": "NOT_RUN", "approval": "NONE", "source_entailment": "NOT_VERIFIED", "reviewer_identity": "NOT_AUTHENTICATED", "checks": checks}
    try:
        pk = read_packet(path)
    except DeltaRefusal as exc:
        checks.append({"check": "read", "outcome": "FAILED", "detail": str(exc)}); return result
    m = pk["members"]
    if MANIFEST not in m:
        checks.append({"check": "manifest", "outcome": "FAILED", "detail": "missing"}); return result
    try:
        man = json.loads(m[MANIFEST])
    except ValueError:
        checks.append({"check": "manifest", "outcome": "FAILED", "detail": "unparseable"}); return result
    import hashlib
    ok = True
    for name, meta in man.get("files", {}).items():
        if name not in m:
            checks.append({"check": f"member:{name}", "outcome": "FAILED", "detail": "missing"}); ok = False; continue
        h = hashlib.sha256(m[name]).hexdigest()
        good = h == meta.get("sha256") and len(m[name]) == meta.get("bytes")
        checks.append({"check": f"member:{name}", "outcome": "VERIFIED" if good else "FAILED", "detail": None if good else "hash or length differs"}); ok = ok and good
    extra = [n for n in m if n != MANIFEST and n not in man.get("files", {})]
    if extra:
        checks.append({"check": "extra-members", "outcome": "FAILED", "detail": ", ".join(extra)}); ok = False
    if not ok:
        return result
    p = json.loads(m["proposal.json"]); b = json.loads(m["baseline_revision.json"]); d = json.loads(m["review.json"])
    # proposal identity re-derivation
    pid_ok = contracts.identity({k: v for k, v in p.items() if k != "proposal_digest"}) == p["record_id"] == p["proposal_digest"] == man["proposal_digest"]
    checks.append({"check": "proposal-identity", "outcome": "VERIFIED" if pid_ok else "FAILED", "detail": None if pid_ok else "record_id does not match canonical content"})
    bid_ok = contracts.identity(b) == b["record_id"] == p["baseline_digest"] == man["baseline_digest"]
    checks.append({"check": "baseline-identity", "outcome": "VERIFIED" if bid_ok else "FAILED", "detail": None if bid_ok else "baseline digest mismatch"})
    bin_ok = digest({aid: contracts.assumption_core(a) for aid, a in sorted(b["assumptions"].items())}) == b["input_digest"] == p["baseline_input_digest"]
    checks.append({"check": "baseline-inputs", "outcome": "VERIFIED" if bin_ok else "FAILED", "detail": None})
    result["integrity"] = "PASS" if (pid_ok and bid_ok and bin_ok) else "FAIL"
    # arithmetic: recompute baseline outputs and after outputs
    try:
        base_out = model.compute({aid: dict(a, assumption_id=aid) for aid, a in b["assumptions"].items()})
        a_ok = digest(base_out) == b["output_digest"] == digest(b["outputs"])
        merged = {aid: dict(a, assumption_id=aid) for aid, a in b["assumptions"].items()}
        for c in p["changes"]:
            merged[c["assumption_id"]] = dict(c["after"], assumption_id=c["assumption_id"])
        after_out = model.compute(merged)
        b_ok = digest(after_out) == p["output_digest"] == digest(p["after_outputs"])
        e_ok = model.compare(base_out, after_out) == p["effects"]
        ar_ok = digest({"baseline": p["baseline_input_digest"], "inputs": digest([{"assumption_id": c["assumption_id"], "after": c["after"]} for c in p["changes"]]), "outputs": p["output_digest"]}) == p["arithmetic_digest"]
        for name, good in (("baseline-recompute", a_ok), ("after-recompute", b_ok), ("effects-recompute", e_ok), ("arithmetic-digest", ar_ok)):
            checks.append({"check": name, "outcome": "VERIFIED" if good else "FAILED", "detail": None})
        result["arithmetic"] = "PASS" if (a_ok and b_ok and e_ok and ar_ok) else "FAIL"
    except (DeltaRefusal, KeyError, TypeError) as exc:
        checks.append({"check": "recompute", "outcome": "FAILED", "detail": str(exc)}); result["arithmetic"] = "FAIL"
    # approval binding
    if d is None:
        result["approval"] = "NONE"
    elif d.get("proposal_digest") == p["proposal_digest"] and d.get("baseline_digest") == p["baseline_digest"] and contracts.identity(d) == d.get("record_id"):
        result["approval"] = "BOUND_APPROVE" if d["decision"] == "approve" else f"BOUND_{d['decision'].upper()}"
    else:
        result["approval"] = "STALE_OR_TAMPERED"
    checks.append({"check": "approval-binding", "outcome": "REPORT_ONLY", "detail": result["approval"]})
    # source bytes where text is included
    for s in json.loads(m["sources.json"]):
        if s.get("text_included") and s.get("text") is not None:
            good = hashlib.sha256(s["text"].encode("utf-8")).hexdigest() == s["sha256"]
            checks.append({"check": f"source-bytes:{s['source_id']}", "outcome": "VERIFIED" if good else "FAILED", "detail": None if good else "SOURCE_BYTES_CHANGED"})
            if not good:
                result["integrity"] = "FAIL"
    try:
        xl_ok = xlsx_has_no_formulas(m["changes.xlsx"])
    except Exception:          # noqa: BLE001
        xl_ok = False
    checks.append({"check": "xlsx-no-formulas", "outcome": "VERIFIED" if xl_ok else "FAILED", "detail": None})
    if not xl_ok:
        result["integrity"] = "FAIL"
    result["zip_sha256"] = pk["zip_sha256"]; result["fictional"] = man.get("fictional"); result["limits"] = LIMITS
    return result
