"""Counterevidence and abstention. For every fact a change rests on: conflicting values for the same entity/metric/period,
differing period definitions, amended or superseded sources, unknown values, unreviewed support, future evidence.
Another model agreeing is not verification: MODEL_EXTRACTED facts stay unreviewed however many agree. The report
never says VERIFIED — it says REVIEW_REQUIRED or ABSTAIN and lists what would reverse each change."""
from __future__ import annotations

from v9.delta.contracts import DeltaRefusal

HIGH, MEDIUM, INFO = "HIGH", "MEDIUM", "INFO"
_NOTE_STAGE = (("stage=ANNOUNCED", "ANNOUNCED"), ("stage=CONTRACT (priced", "PRICED"), ("ESTIMATE", "ESTIMATE"), ("CONDITIONAL", "CONDITIONAL"), ("CONTRACT VALUE", "CONTRACT_VALUE"))


def _cd_point_ok(metric: str) -> bool:
    """A balance that is by definition the amount payable in the next year (current portion of debt) may feed that year's
    principal slot; the mapping is still listed for review (DUE_WITHIN_ONE_YEAR_MAPPING)."""
    from v9.delta import cashdef
    return cashdef.classify(metric) == "PRINCIPAL_DUE_WITHIN_ONE_YEAR_BALANCE"


def fact_stage(fact: dict) -> tuple[str | None, str]:
    """(stage, basis). The structured `stage` field wins; otherwise explicit upper-case markers written into the notes by the
    extraction scripts are read (basis NOTES_MARKER — a heuristic, shown as such)."""
    if fact.get("stage"):
        return fact["stage"], "STRUCTURED"
    notes = fact.get("notes") or ""
    for marker, stage in _NOTE_STAGE:
        if marker in notes:
            return stage, "NOTES_MARKER"
    return None, "NONE"


def _f(code, severity, detail, **kw):
    return dict(code=code, severity=severity, detail=detail, **kw)


def evaluate(store, baseline: dict, changes: list[dict], as_of: str) -> dict:
    """Return a CounterevidenceReport body (stored inside the proposal and in the packet)."""
    findings = []; unknowns = []; reversal = []
    facts = store.records("Fact"); sources = store.records("Source")
    latest_version = {}
    for s in sources:
        latest_version[s["source_id"]] = max(latest_version.get(s["source_id"], 0), s["version"])
    superseded = {s["supersedes"]: s["source_id"] for s in sources if s.get("supersedes")}
    from v9.delta import chronology
    _by_id = {x["fact_id"]: x for x in facts}; _srcs = {s["source_id"]: s for s in sources}
    _avail = lambda fid: chronology.effective(_by_id, fid, _srcs)["available"]
    for ch in changes:
        aid = ch["assumption_id"]; after = ch["after"]
        if after["value"] is None:
            unknowns.append(f"{aid}: value UNKNOWN ({after['slot']})")
        if after["epistemic"] == "ASSUMED":
            findings.append(_f("ASSUMPTION_NOT_EVIDENCE", INFO, f"{aid} is a scenario assumption; it is not an observation about the company", assumption_id=aid))
        if not ch["fact_ids"] and after["epistemic"] in ("OBSERVED", "DERIVED"):
            findings.append(_f("NO_SUPPORT", HIGH, f"{aid} claims {after['epistemic']} status without any fact", assumption_id=aid))
        for fid in ch["fact_ids"]:
            fact = next((x for x in facts if x["fact_id"] == fid), None)
            if fact is None:
                findings.append(_f("MISSING_FACT", HIGH, f"{aid}: fact {fid} is not in the ledger", assumption_id=aid, fact_id=fid)); continue
            avail = _avail(fid)                                # one availability rule (v9.delta.chronology): own + inputs, with precision
            if avail is None or avail > as_of:
                raise DeltaRefusal("FUTURE_EVIDENCE", f"fact {fid} became available {avail or 'UNKNOWN (missing input)'}, after the task cutoff {as_of}")
            if fact["entity"] != baseline["entity"]:
                findings.append(_f("ENTITY_MISMATCH", HIGH, f"{fid} is about {fact['entity']}, the model is about {baseline['entity']}", assumption_id=aid, fact_id=fid))
            if fact["unit"] != after["unit"]:
                findings.append(_f("UNIT_MISMATCH", HIGH, f"{fid} is in {fact['unit']}, the slot takes {after['unit']}", assumption_id=aid, fact_id=fid))
            if fact.get("currency") and after.get("currency") and fact["currency"] != after["currency"]:
                findings.append(_f("CURRENCY_MISMATCH", HIGH, f"{fid} is in {fact['currency']}, the slot takes {after['currency']}", assumption_id=aid, fact_id=fid))
            if fact["period"]["label"] != after["period"]:
                findings.append(_f("PERIOD_MISMATCH", MEDIUM, f"{fid} covers {fact['period']['label']} ({fact['period']['type']}), the slot is {after['period']}", assumption_id=aid, fact_id=fid))
            stage, basis = fact_stage(fact)
            from v9.delta.contracts import NON_OBSERVATION_STAGES
            if stage in NON_OBSERVATION_STAGES and after["epistemic"] in ("OBSERVED", "DERIVED"):
                findings.append(_f("STAGE_MISUSE", HIGH, f"{fid} is a {stage} value (basis {basis}) but {aid} treats it as {after['epistemic']}: an announcement, estimate, conditional term or contract value is not an observed amount", assumption_id=aid, fact_id=fid))
            elif stage in NON_OBSERVATION_STAGES:
                findings.append(_f("STAGE_NOTE", INFO, f"{fid} is a {stage} value (basis {basis}); acceptable only as an explicit scenario assumption", assumption_id=aid, fact_id=fid))
            point_ok = fact["period"]["type"] == "POINT" and _cd_point_ok(fact["metric"])
            if fact["period"]["type"] in ("H", "Q", "CUSTOM", "POINT") and not point_ok and ".".join(after["slot"].split(".")[1:]) not in ("shares_diluted_period_end", "minimum_liquidity") and after["slot"] != "opening_cash":
                findings.append(_f("PERIOD_TYPE_MISUSE", HIGH, f"{fid} covers a {fact['period']['type']} period ({fact['period']['label']}); slot {after['slot']} is an annual flow — year-to-date, quarterly, bucketed or point values are not annual amounts", assumption_id=aid, fact_id=fid))
            from v9.delta import cashdef as _cd
            slot_name = after["slot"].split(".", 1)[1] if "." in after["slot"] else after["slot"]
            cls = _cd.classify(fact["metric"])
            if slot_name in _cd.ACCEPTS and cls != "UNCLASSIFIED" and cls not in _cd.ACCEPTS[slot_name]:
                findings.append(_f("CLASSIFICATION_MISMATCH", HIGH, f"{fid} ({fact['metric']}) is {cls}; slot {slot_name} accepts {sorted(_cd.ACCEPTS[slot_name])}" + (f" — {_cd.WHY_NOT[cls]}" if cls in _cd.WHY_NOT else ""), assumption_id=aid, fact_id=fid))
            if _cd_point_ok(fact["metric"]):
                findings.append(_f("DUE_WITHIN_ONE_YEAR_MAPPING", MEDIUM, f"{fid} is the current portion of debt at {fact['period']['end']}; using it as next-year mandatory principal assumes no refinancing or early repayment, and excludes commercial paper", assumption_id=aid, fact_id=fid))
            if "rounded" in (fact.get("notes") or "").lower():
                findings.append(_f("ROUNDED_SOURCE_VALUE", INFO, f"{fid}: the source rounds this figure (see notes)", assumption_id=aid, fact_id=fid))
            if "approximately" in (fact.get("notes") or "").lower():
                findings.append(_f("APPROXIMATE_SOURCE_VALUE", INFO, f"{fid}: the source states the figure as approximate", assumption_id=aid, fact_id=fid))
            from v9.delta import identity as _identity
            regs = _identity.registrants_for(store, fact["entity"])
            if regs:
                chk = _identity.check_fact_entity(fact, regs, _identity.succession_for(store, fact["entity"]))
                if chk["model_use"] == "REFUSED":
                    findings.append(_f("WRONG_REPORTING_ENTITY", HIGH, "; ".join(chk["reasons"]), assumption_id=aid, fact_id=fid))
                elif chk["model_use"] == "REVIEW_REQUIRED":
                    findings.append(_f("REPORTING_ENTITY_REVIEW", MEDIUM, "; ".join(chk["reasons"]), assumption_id=aid, fact_id=fid))
            if fact["value"] is None:
                findings.append(_f("UNKNOWN_VALUE", MEDIUM, f"{fid} records an UNKNOWN value", assumption_id=aid, fact_id=fid))
            lv = latest_version.get(fact["source_id"], 0)
            if lv > fact["source_version"]:
                findings.append(_f("AMENDED_SOURCE", HIGH, f"{fid} rests on {fact['source_id']} v{fact['source_version']}; v{lv} exists — re-check the value against the amendment", assumption_id=aid, fact_id=fid, source_id=fact["source_id"]))
            if fact["source_id"] in superseded:
                findings.append(_f("SUPERSEDED_SOURCE", HIGH, f"{fact['source_id']} was superseded by {superseded[fact['source_id']]}", assumption_id=aid, fact_id=fid))
            from v9.delta import review as _review
            eff = _review.effective(store, fact)
            if eff["status"] in ("UNREVIEWED", "MODEL_EXTRACTED", "PARSER_EXTRACTED"):
                findings.append(_f("UNREVIEWED_SUPPORT", MEDIUM, f"{fid} support status {eff['status']}: extraction (by a parser or any number of models) is not reviewer confirmation", assumption_id=aid, fact_id=fid))
            if eff["status"] == "DISPUTED":
                findings.append(_f("DISPUTED_FACT", HIGH, f"{fid} was rejected in review {eff['review_id']}", assumption_id=aid, fact_id=fid))
            if eff["status"] == "UNRESOLVABLE":
                findings.append(_f("UNRESOLVABLE_FACT", HIGH, f"{fid} was marked unresolvable in review {eff['review_id']}", assumption_id=aid, fact_id=fid))
            if eff["status"] == "OWNER_CORRECTED" and eff["value"] != after["value"]:
                findings.append(_f("CORRECTED_FACT_DIFFERS", HIGH, f"{fid} was corrected to {eff['value']} in review {eff['review_id']}; the proposal uses {after['value']}", assumption_id=aid, fact_id=fid))
            same = [x for x in facts if x["fact_id"] != fid and x["entity"] == fact["entity"] and x["metric"] == fact["metric"] and (_avail(x["fact_id"]) or "~") <= as_of]
            for other in same:
                if other["period"]["label"] == fact["period"]["label"] and other["period"]["type"] == fact["period"]["type"]:
                    if other["value"] != fact["value"]:
                        findings.append(_f("CONFLICTING_VALUE", HIGH, f"{fid}={fact['value']} vs {other['fact_id']}={other['value']} for {fact['metric']} {fact['period']['label']} (sources {fact['source_id']} / {other['source_id']})",
                                          assumption_id=aid, fact_id=fid, other_fact_id=other["fact_id"], locators=[fact["locator"], other["locator"]]))
                elif other["period"]["type"] != fact["period"]["type"]:
                    findings.append(_f("PERIOD_DEFINITION_DIFFERS", INFO, f"{other['fact_id']} measures {fact['metric']} over a {other['period']['type']} period, {fid} over {fact['period']['type']} — not directly comparable", assumption_id=aid, fact_id=fid))
            reversal.append({"assumption_id": aid, "would_reverse": f"a reviewed fact for {fact['metric']} {fact['period']['label']} with a different value from a later or amended source, or a change in {after['slot']} unit/period definition"})
        if not ch["fact_ids"]:
            reversal.append({"assumption_id": aid, "would_reverse": f"any observed fact for slot {after['slot']} in {after['period']} (none is bound today)"})
    high = [f for f in findings if f["severity"] == HIGH]
    assessment = "ABSTAIN" if high else "REVIEW_REQUIRED"
    return {"as_of": as_of, "findings": findings, "unknowns": unknowns, "what_would_reverse": reversal,
            "support_assessment": assessment, "counts": {"HIGH": len(high), "MEDIUM": sum(f["severity"] == MEDIUM for f in findings), "INFO": sum(f["severity"] == INFO for f in findings)},
            "verification_note": "model agreement, hashes and signatures establish neither source entailment nor truth; a reviewer decides"}
