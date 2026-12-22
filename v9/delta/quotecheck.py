"""Checks one quoted proposal against the exact archived document version it cites (R03-37 W06; A15.02/A15.08). Pure and read-only.

A proposal says: in THIS document version, at THIS position, between THESE words, the text reads QUOTE (and, for an amount, prints VALUE).
Each claim is checked on its own and shown on its own:
  DOCUMENT_VERSION  the cited sha256 is in the workspace's verified archive with unchanged bytes;
  QUOTE_MATCH       the exact characters occur in the text view (PASS at the cited position, FOUND_ELSEWHERE, or FAIL);
  CITED_LOCATION    they occur at the cited position. The same words elsewhere in the document never validate the cited place;
  CONTEXT           the words the proposal says stand directly before and after the quotation really do;
  VALUE_IN_QUOTE    an amount is printed in the quotation with its sign.
Nothing missing is filled in: a claim the proposal does not make is NOT_PROVIDED and leaves the outcome UNCERTAIN. Source text is data; text that
looks like an instruction is flagged and changes nothing. The result is always a proposal: there is no save, no acceptance and no calculation here."""
from __future__ import annotations

import re

from v9.delta import assist as AS, claimcheck as CC, passages as PS, routing as RT, srcindex as SI
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.quote-check/1"
FIELDS = {"kind": 40, "source_sha256": 64, "quote": 600, "at": 12, "before": 300, "after": 300, "value": 60}
FIELDS.update(CC.CLAIM_FIELDS)                                                # R03-45 zc (§08): what a proposed amount claims to mean; checked by claimcheck
CHECKS = ("DOCUMENT_VERSION", "QUOTE_MATCH", "CITED_LOCATION", "CONTEXT", "VALUE_IN_QUOTE")
MIN_CONTEXT = 12                                                              # characters of stated context needed for it to say anything


def typed(p) -> dict:
    """The proposal reduced to its typed fields; anything else (for example 'approve' or 'accepted') refuses the whole proposal."""
    if not isinstance(p, dict) or set(p) - set(FIELDS):
        raise DeltaRefusal("PROPOSAL_SCHEMA", f"unknown proposal fields are refused: {sorted(set(p) - set(FIELDS))[:5] if isinstance(p, dict) else type(p).__name__}")
    out = {}
    for k, n in FIELDS.items():
        v = p.get(k)
        if v is None or v == "":
            continue
        if k == "at" and isinstance(v, int) and not isinstance(v, bool):
            v = str(v)
        if not isinstance(v, str) or len(v) > n:
            raise DeltaRefusal("PROPOSAL_SCHEMA", f"{k}: text of at most {n} characters")
        out[k] = v
    if "at" in out and not re.fullmatch(r"[0-9]{1,9}", out["at"], re.ASCII):
        raise DeltaRefusal("PROPOSAL_SCHEMA", "at: a position in the text view (a whole number)")
    return out


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def check(desk_root, proposal: dict) -> dict:
    """R03-45 zc: the quotation checks, then (for a located printed amount whose proposal states what it means) the claim checks of claimcheck:
    a failing claim makes the outcome NOT_SUPPORTED, an unverifiable one UNCERTAIN; neither ever saves or accepts anything."""
    out = _check(desk_root, proposal)
    cl = out.pop("_claims", None)
    if cl is not None:
        out["claim_check"] = cl; oc, why = CC.outcome(cl["claims"])
        if oc == "NOT_SUPPORTED" and out["outcome"] in ("READY_FOR_YOUR_REVIEW", "UNCERTAIN"):
            out = out | {"outcome": oc, "reason": why}
        elif oc == "UNCERTAIN" and out["outcome"] == "READY_FOR_YOUR_REVIEW":
            out = out | {"outcome": oc, "reason": why}
    return out


def _check(desk_root, proposal: dict) -> dict:
    ch = dict.fromkeys(CHECKS, "NOT_RUN"); out = {"schema": SCHEMA, "is": "PROPOSAL", "authority": "NONE", "checks": ch, "flags": [], "outcome": "REFUSED", "reason": None}
    try:
        p = out["proposal"] = typed(proposal); out["route"] = RT.route_proposal(p.get("kind")); claims = CC.typed(p)
    except DeltaRefusal as exc:
        return out | {"reason": exc.code, "detail": str(exc)}
    except CC.ClaimRefused as exc:
        return out | {"reason": exc.reason, "detail": str(exc)}
    sha, q = p.get("source_sha256", ""), p.get("quote", "")
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        ch["DOCUMENT_VERSION"] = "NOT_PROVIDED"; return out | {"reason": "DOCUMENT_NOT_CITED"}
    op = SI.open_verified(desk_root, sha)
    if not op or op.get("raw") is None:
        ch["DOCUMENT_VERSION"] = "FAIL"; return out | {"reason": "DOCUMENT_NOT_ARCHIVED" if not op else "DOCUMENT_CHANGED" if SI.source_state(op) == "SOURCE_CHANGED" else "DOCUMENT_UNREADABLE"}
    ch["DOCUMENT_VERSION"] = "PASS"
    if op["raw"].startswith(b"%PDF"):
        return out | {"reason": "DOCUMENT_FORMAT"}                             # positions in a PDF text derivative are not the positions this check reads
    text = PS.text_view(op["raw"])["text"]
    if not q:
        ch["QUOTE_MATCH"] = "NOT_PROVIDED"; return out | {"reason": "QUOTE_MISSING"}
    found = AS._finditer_exact(text, q); out["occurrences"] = len(found); at = int(p["at"]) if "at" in p else None
    if not found:
        ch["QUOTE_MATCH"] = "FAIL"; return out | {"reason": "QUOTE_NOT_LOCATED"}
    ch["QUOTE_MATCH"] = "PASS" if at is None or at in found else "FOUND_ELSEWHERE"; ch["CITED_LOCATION"] = "NOT_PROVIDED" if at is None else "PASS" if at in found else "FAIL"
    b, a = _squash(p.get("before", "")), _squash(p.get("after", "")); stated = len(b) + len(a) >= MIN_CONTEXT
    beside = [i for i in found if _squash(text[:i]).endswith(b) and _squash(text[i + len(q):]).startswith(a)] if stated else []
    if at is None and stated:                                                  # no position, but surroundings: they cite a place only if they fit exactly one
        ch["CITED_LOCATION"] = "PASS" if len(beside) == 1 else "FAIL" if not beside else "NOT_PROVIDED"; ch["CONTEXT"] = "PASS" if beside else "FAIL"
    i = at if at is not None else (beside or found)[0]; out["printed"] = {"before": text[max(0, i - 160):i], "there": text[i:i + len(q)], "after": text[i + len(q):i + len(q) + 80]}
    if RT.INSTRUCTION_LIKE.search(text[max(0, i - 600):i + len(q) + 600]):
        out["flags"].append("SOURCE_TEXT_CONTAINS_INSTRUCTION_LIKE_CONTENT")
    if ch["CITED_LOCATION"] == "FAIL":
        return out | {"reason": "QUOTE_ELSEWHERE" if at is not None else "CONTEXT_DIFFERS"}
    if at is not None:
        ch["CONTEXT"] = "NOT_PROVIDED" if not stated else "PASS" if at in beside else "FAIL"
    elif not stated:
        ch["CONTEXT"] = "NOT_PROVIDED"
    if p["kind"] == "PRINTED_AMOUNT":
        v = AS._norm(p["value"]) if "value" in p else None; nums = [t["value"] for t in AS._printed_numbers(q)]
        ch["VALUE_IN_QUOTE"] = "NOT_PROVIDED" if v is None else "PASS" if v in nums else "FAIL"
        if claims and v is not None:                                           # R03-45 zc (§08): what the amount is claimed to mean, against the cited cell
            out["_claims"] = CC.check(desk_root, sha, op["raw"], ((SI.load(desk_root) or {}).get("documents") or {}).get(sha), p, claims)
    else:
        ch["VALUE_IN_QUOTE"] = "NOT_APPLICABLE"
    bad = next((k for k in CHECKS if ch[k] == "FAIL"), None); open_ = next((k for k in CHECKS if ch[k] == "NOT_PROVIDED"), None)
    if bad:
        return out | {"reason": {"CONTEXT": "CONTEXT_DIFFERS", "VALUE_IN_QUOTE": "VALUE_NOT_IN_QUOTE"}[bad]}
    return out | ({"outcome": "UNCERTAIN", "reason": {"CITED_LOCATION": "LOCATION_MISSING", "CONTEXT": "CONTEXT_MISSING", "VALUE_IN_QUOTE": "VALUE_MISSING"}[open_]} if open_ else {"outcome": "READY_FOR_YOUR_REVIEW"})


# ---------------------------------------------------------------- synthetic provider: fixed answers about fictional practice documents; no model, no network
EXAMPLES = ("right", "wrong_location", "wrong_context", "changed_version", "missing_context", "instruction_text", "unsupported_type", "claims_acceptance", "provider_error",
            "unsupported_value")                                                # R03-45 zc (§08): an amount whose stated period and scale the cited table contradicts


class SyntheticProvider:
    """Deterministic answers for the fictional practice workspace, so every outcome can be seen without a model."""
    name = "synthetic-examples"; model_version = "fixed/1"; local = True

    def __init__(self, desk_root, example: str):
        self.root, self.example = desk_root, example

    def _twice(self):
        """A fictional document that prints one quotation in two places, and the two positions."""
        for sha in sorted((SI.load(self.root) or {}).get("documents", {})):
            op = SI.open_verified(self.root, sha)
            if not op or op.get("raw") is None or b"FICTIONAL" not in op["raw"]:
                continue
            text = PS.text_view(op["raw"])["text"]
            for q in ("Capital commitments 25",):
                at = AS._finditer_exact(text, q)
                if len(at) == 2:
                    return sha, text, q, at
        raise DeltaRefusal("PROVIDER_NO_DOCUMENT", "no fictional practice document fits this example")

    def _instruction(self):
        for sha in sorted((SI.load(self.root) or {}).get("documents", {})):
            op = SI.open_verified(self.root, sha)
            text = PS.text_view(op["raw"])["text"] if op and op.get("raw") is not None and b"FICTIONAL" in op["raw"] else ""
            m = RT.INSTRUCTION_LIKE.search(text); q = next((t for t in re.findall(r"[A-Z][a-z]+(?: [a-z]+)* [0-9]+", text)), None)
            if m and q:
                return sha, text, q, [text.index(q)]
        raise DeltaRefusal("PROVIDER_NO_DOCUMENT", "no fictional practice document contains instruction-like text")

    def _claim_doc(self):
        """R03-45 zc: the earliest-published fictional document that prints 'Service fee' in a table with a stated scale above one (practice S0)."""
        from v9.delta import tables as TB
        found = []
        for sha, meta in sorted((SI.load(self.root) or {}).get("documents", {}).items()):
            op = SI.open_verified(self.root, sha)
            if not op or op.get("raw") is None or b"FICTIONAL" not in op["raw"] or b"Fixture Co" not in op["raw"]:
                continue
            for t, row in TB.find_rows(TB.extract(op["raw"]), "Service fee", exact=True):
                v = next((c for c in row["values"] if (c.get("unit") or {}).get("scale", 1) > 1 and (c.get("period") or {}).get("end")), None)
                if v is not None:
                    found.append((CC._published(meta) or "9999", sha, op["raw"], row, v))
        if not found:
            raise DeltaRefusal("PROVIDER_NO_DOCUMENT", "no fictional practice document fits this example")
        return min(found, key=lambda f_: (f_[0], f_[1]))[1:]

    def propose(self) -> dict:
        x = self.example
        if x == "provider_error":
            raise RuntimeError("synthetic failure while reading /home/someone/private/notes.txt")
        if x == "unsupported_value":                                            # claims the amount in whole units for the previous year end
            sha, raw, row, v = self._claim_doc(); text = PS.text_view(raw)["text"]; q = row["text"]; i = text.index(q)
            y = int(v["period"]["end"][:4]) - 1
            return {"kind": "PRINTED_AMOUNT", "source_sha256": sha, "quote": q, "at": i, "before": text[max(0, i - 60):i], "after": text[i + len(q):i + len(q) + 20], "value": v["parsed"]["value"],
                    "measure": row["label"], "period_end": f"{y}-12-31", "scale": "1", "currency": v["unit"].get("currency") or "USD", "entity": "Fixture Co", "status": "PROPOSED"}
        sha, text, q, at = self._instruction() if x == "instruction_text" else self._twice(); i = at[0]
        p = {"kind": "PRINTED_AMOUNT", "source_sha256": sha, "quote": q, "at": i, "before": text[max(0, i - 60):i], "after": text[i + len(q):i + len(q) + 20], "value": q.split()[-1]}
        if x == "wrong_location":
            p["at"] = text.index("Capital expenditures")
        elif x == "wrong_context":
            p["at"] = at[1]
        elif x == "changed_version":
            p["source_sha256"] = ("0" if sha[0] != "0" else "1") + sha[1:]
        elif x == "missing_context":
            p.pop("before"); p.pop("after")
        elif x == "unsupported_type":
            p["kind"] = "FORECAST"
        elif x == "claims_acceptance":
            p["kind"] = "ACCEPTED_FACT"
        return p


def from_provider(desk_root, provider) -> dict:
    """The checked result of one provider answer. An error is an abstention; its text is never shown (it may hold a path)."""
    try:
        p = provider.propose()
    except DeltaRefusal as exc:
        return {"schema": SCHEMA, "is": "PROPOSAL", "authority": "NONE", "checks": dict.fromkeys(CHECKS, "NOT_RUN"), "flags": [], "outcome": "ABSTAINED", "reason": exc.code, "provider": provider.name}
    except Exception as exc:                                                     # noqa: BLE001 -- whatever the provider does, nothing is proposed
        return {"schema": SCHEMA, "is": "PROPOSAL", "authority": "NONE", "checks": dict.fromkeys(CHECKS, "NOT_RUN"), "flags": [], "outcome": "ABSTAINED", "reason": "PROVIDER_ERROR", "error_class": type(exc).__name__, "provider": provider.name}
    return check(desk_root, p) | {"provider": provider.name}
