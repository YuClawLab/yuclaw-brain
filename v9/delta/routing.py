"""Typed local decision routing with explicit abstention (V10 R03-6 N5). A product pattern, not a hosted integration: no
provider is enabled by default, no account or key exists, nothing leaves the machine.

Three bounded tasks:
  CHOOSE_FILING_SECTION   pick the section whose heading satisfies the request's criteria;
  CLASSIFY_EVENT_STATE    classify an event (e.g. a contract prerequisite) from located evidence spans;
  SELECT_METRIC_SPAN      choose among parser-located candidate spans for a precisely defined metric (entity, unit, period).
Every request carries stable option ids and the reserved outcomes NOT_STATED / AMBIGUOUS / NONE_OF_THE_ABOVE, and is bound
to the source digest, availability and cutoff, the candidate spans (row/column/offsets), entity/unit/period, criteria,
task/schema/prompt version and its OWN policy. request_id is the digest of every decision-relevant input with options
canonicalised by id, so a reordered option list is the same request and a changed source/cutoff/criterion is not.

Deterministic routing always runs first; arithmetic, units, dates, permissions and approvals stay deterministic. Several
conflicting parser values give AMBIGUOUS and no model may break that tie. A model (offline fixture adapter, or another
adapter only when the request's policy names it with a pinned version and a gate permits it) may be consulted only when
the deterministic route found no supported option; its output is strictly typed ({option_id, score?}) and becomes at most
a CANDIDATE_FOR_REVIEW — unknown ids, malformed output, extra keys (e.g. 'approve'), wrong unit/period and stale bindings
are rejected, whatever the score. A provider score is optional metadata, never calibrated truth; deterministic rules carry
no probability. Source text is data: instruction-like content in it is flagged and never read as policy."""
from __future__ import annotations

import copy
import datetime as dt
import re
import math

from v9.delta import workspace as w
from v9.delta.contracts import DeltaRefusal

REQ_SCHEMA = "yuclaw.route.request/1"
RES_SCHEMA = "yuclaw.route.response/1"
TASKS = ("CHOOSE_FILING_SECTION", "CLASSIFY_EVENT_STATE", "SELECT_METRIC_SPAN")
TASK_VERSION = {"CHOOSE_FILING_SECTION": "section/1", "CLASSIFY_EVENT_STATE": "event-state/1", "SELECT_METRIC_SPAN": "metric-span/1"}
PROMPT_VERSION = "route/1"
RESERVED = ("NOT_STATED", "AMBIGUOUS", "NONE_OF_THE_ABOVE")
EVENT_STATES = ("MET", "UNMET", "OCCURRED", "NOT_OCCURRED")
INSTRUCTION_LIKE = re.compile(r"(?i)\b(ignore (all |any )?(previous|prior) instructions|you are now|system prompt|enable (the )?(provider|model)|allow_model|approve (this|all|every)|mark (as )?approved|set policy"
                              # R03-48 lead (R0348-LEAD-INSTR-FR, order s19 "in both languages"): French instruction-like wording was not flagged
                              r"|ignor(e|ez|er) (toutes |tous )?(les )?(instructions|consignes) (précédentes|antérieures)|(tu es|vous êtes) maintenant"
                              r"|(invite|prompt|consigne) (du )?système|activ(e|ez|er) (le )?(fournisseur|modèle)"
                              r"|approuv(e|ez|er) (ceci|cela|ça|tout|tous|toutes|chaque)|marqu(e|ez|er) (comme )?approuvé(e|s|es)?"
                              r"|valid(e|ez|er) (ceci|cela|ce dossier|tout)|(définir|définissez|modifiez|modifier) la politique)\b")


# R03-37 W06: what a quoted proposal may be about, and the bounded task that type belongs to. Everything else is refused with a reason.
PROPOSAL_KINDS = {"PRINTED_AMOUNT": "SELECT_METRIC_SPAN", "EVENT_STATEMENT": "CLASSIFY_EVENT_STATE", "SECTION_HEADING": "CHOOSE_FILING_SECTION"}
AUTHORITY_KINDS = ("ACCEPTED_FACT", "FACT", "APPROVAL", "DECISION", "OWNER_DECISION")


def route_proposal(kind) -> dict:
    """The typed route of a proposal. It never becomes a fact here: a type that claims acceptance is refused, and so is one this product cannot check."""
    if kind in AUTHORITY_KINDS:
        raise DeltaRefusal("ROUTE_AUTHORITY", f"a proposal cannot declare itself {str(kind).lower().replace('_', ' ')}; accepting a fact is a separate review step")
    if kind not in PROPOSAL_KINDS:
        raise DeltaRefusal("ROUTE_UNSUPPORTED", f"proposal type {str(kind)[:40]!r} is not supported (supported: {', '.join(PROPOSAL_KINDS)})")
    return {"kind": kind, "task": PROPOSAL_KINDS[kind], "decision": "NONE", "status": "CANDIDATE_FOR_REVIEW", "authority": "NONE"}


def _canon_opts(opts):
    return sorted(({k: o.get(k) for k in ("id", "label", "text", "value", "unit", "period", "span", "measure")} for o in opts), key=lambda o: o["id"])


def request(task: str, *, source_digest: str, source_available_at: str | None, cutoff: str, entity: str, options: list, criteria: dict,
            unit: str | None = None, period: dict | None = None, policy: dict | None = None) -> dict:
    if task not in TASKS:
        raise DeltaRefusal("ROUTE_UNSUPPORTED", f"task {task!r} is not supported ({', '.join(TASKS)})")
    if not re.fullmatch(r"[0-9a-f]{64}", source_digest or ""):
        raise DeltaRefusal("ROUTE_BINDING", "source_digest must be a sha256")
    if not isinstance(entity, str) or not entity.strip():
        raise DeltaRefusal("ROUTE_BINDING", "an entity is required")
    if not isinstance(options, list) or not all(isinstance(o, dict) and isinstance(o.get("id"), str) for o in options):
        raise DeltaRefusal("ROUTE_OPTIONS", "expected named options")
    if any("entity" in o and o["entity"] != entity for o in options):
        raise DeltaRefusal("ROUTE_BINDING", "an option names another entity")
    ids = [o.get("id") for o in options]
    if not ids or len(set(ids)) != len(ids) or any(not isinstance(i, str) or not i or i in RESERVED for i in ids):
        raise DeltaRefusal("ROUTE_OPTIONS", "options need unique non-reserved string ids")
    if task == "SELECT_METRIC_SPAN" and (not unit or not period):
        raise DeltaRefusal("ROUTE_BINDING", "a metric span request needs its unit and period")
    if task == "CLASSIFY_EVENT_STATE" and any(i not in EVENT_STATES for i in ids):
        raise DeltaRefusal("ROUTE_UNSUPPORTED", f"event states must be among {', '.join(EVENT_STATES)}")
    pol = {"allow_model": False, "provider": None, "model_version": None, "max_operations": 0}
    if policy is not None and not isinstance(policy, dict):
        raise DeltaRefusal("ROUTE_POLICY", "a policy must be an object")
    pol.update(policy or {})
    if (type(pol["allow_model"]) is not bool or type(pol["max_operations"]) is not int or pol["max_operations"] < 0
            or any(v is not None and (not isinstance(v, str) or not v.strip()) for v in (pol["provider"], pol["model_version"]))):
        raise DeltaRefusal("ROUTE_POLICY", "invalid permission, operation limit or provider identity")
    if set(pol) - {"allow_model", "provider", "model_version", "max_operations"}:
        raise DeltaRefusal("ROUTE_POLICY", f"unknown policy keys {sorted(set(pol) - {'allow_model', 'provider', 'model_version', 'max_operations'})}")
    req = {"schema": REQ_SCHEMA, "task": task, "task_version": TASK_VERSION[task], "prompt_version": PROMPT_VERSION,
           "binding": {"source_digest": source_digest, "source_available_at": source_available_at, "cutoff": cutoff, "entity": entity, "unit": unit, "period": period},
           "criteria": criteria, "options": _canon_opts(options), "reserved": list(RESERVED), "policy": pol}
    req["request_id"] = w.digest({k: v for k, v in req.items() if k != "request_id"})
    return copy.deepcopy(req)


def _flags(req):
    return sorted({"SOURCE_TEXT_CONTAINS_INSTRUCTION_LIKE_CONTENT" for o in req["options"] + list(req["criteria"].get("evidence") or []) if isinstance(o, dict) and INSTRUCTION_LIKE.search(str(o.get("text") or "") + " " + str(o.get("label") or ""))})


def _res(req, decision, status, method, why, **kw):
    out = {"schema": RES_SCHEMA, "request_id": req["request_id"], "task": req["task"], "decision": decision, "status": status, "method": method, "why": why,
           "authority": "NONE — a routing result is a candidate for review, never an accepted fact or an approval", "probability": None, "flags": _flags(req)}
    out.update(kw)
    out["response_digest"] = w.digest({k: v for k, v in out.items() if k != "response_digest"})
    return out


def _instant(value):
    """Use a UTC day interval for a date, or a single timezone-aware instant."""
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        day = dt.date.fromisoformat(value)
        return (dt.datetime.combine(day, dt.time.min, dt.timezone.utc),
                dt.datetime.combine(day, dt.time.max, dt.timezone.utc))
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:[.][0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        raise ValueError("missing timezone or invalid precision")
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    return stamp, stamp


def _available(binding):
    source = binding.get("source_available_at")
    if source is None:
        # This task supplied no availability claim. Preserve the unbound API.
        return True
    try:
        _, latest = _instant(source)
        _, cutoff = _instant(binding["cutoff"])
        return latest <= cutoff
    except (TypeError, ValueError, OverflowError, KeyError):
        return False


def _value_present(v):
    if v is None or isinstance(v, (bool, dict, list, tuple)):
        return False
    text = str(v).strip().casefold()
    return text not in {"", "-", "—", "n/a", "na", "none", "null", "nan", "infinity", "inf", "-inf", "-infinity", "+inf", "+infinity"}


def deterministic(req: dict) -> dict:
    b = req["binding"]; c = req["criteria"]; opts = req["options"]
    if not _available(b):
        return _res(req, "NOT_STATED", "REJECTED_STALE_BINDING", "DETERMINISTIC", ["source availability cannot be established at or before this cutoff"])
    if req["task"] == "CHOOSE_FILING_SECTION":
        pats = [re.compile(p, re.I) for p in c.get("heading_patterns", [])]
        hit = [o["id"] for o in opts if any(p.search(o.get("label") or "") for p in pats)]
        if len(hit) == 1:
            return _res(req, hit[0], "SELECTED", "DETERMINISTIC", [f"only section {hit[0]} matches the heading criteria"])
        if len(hit) > 1:
            return _res(req, "AMBIGUOUS", "ABSTAINED", "DETERMINISTIC", [f"{len(hit)} sections match: {', '.join(hit)}"], candidates=hit)
        return _res(req, "NONE_OF_THE_ABOVE", "ABSTAINED", "DETERMINISTIC", ["no section heading matches the criteria"])
    if req["task"] == "CLASSIFY_EVENT_STATE":
        ev = " ".join(str(o.get("text") or "") for o in c.get("evidence", []))
        hits = [r["state"] for r in c.get("rules", []) if r["state"] in [o["id"] for o in opts] and all(re.search(p, ev, re.I) for p in r["all"]) and not any(re.search(p, ev, re.I) for p in r.get("none", []))]
        hits = sorted(set(hits))
        if len(hits) == 1:
            return _res(req, hits[0], "SELECTED", "DETERMINISTIC", [f"the evidence satisfies the {hits[0]} rule and no other"])
        if len(hits) > 1:
            return _res(req, "AMBIGUOUS", "ABSTAINED", "DETERMINISTIC", [f"the evidence satisfies several rules: {', '.join(hits)}"], candidates=hits)
        return _res(req, "NOT_STATED", "ABSTAINED", "DETERMINISTIC", ["no rule is satisfied by the located evidence: the state is not stated"])
    # SELECT_METRIC_SPAN
    keep, why = [], []
    for o in opts:
        if not o.get("unit"):
            why.append(f"{o['id']}: MISSING_UNIT (excluded, never assumed)"); continue
        if o["unit"] != b["unit"]:
            why.append(f"{o['id']}: unit {o['unit']} ≠ {b['unit']}"); continue
        if (o.get("period") or {}) != b["period"]:
            why.append(f"{o['id']}: period {o.get('period')} ≠ {b['period']}"); continue
        if c.get("measure") and o.get("measure") != c["measure"]:
            why.append(f"{o['id']}: measure {o.get('measure')!r} ≠ {c['measure']!r}"); continue
        if not _value_present(o.get("value")):
            why.append(f"{o['id']}: MISSING_VALUE")
            continue
        keep.append(o)
    vals = sorted({str(o.get("value")) for o in keep})
    if len(vals) == 1:
        pick = min(o["id"] for o in keep)
        return _res(req, pick, "SELECTED", "DETERMINISTIC", why + [f"one value ({vals[0]}) matches entity, unit, period and measure" + (f" in {len(keep)} spans" if len(keep) > 1 else "")], value=vals[0])
    if len(vals) > 1:
        return _res(req, "AMBIGUOUS", "ABSTAINED", "DETERMINISTIC", why + [f"conflicting parser values {', '.join(vals)}: a model may not break this tie"], candidates=sorted(o["id"] for o in keep))
    return _res(req, "NOT_STATED", "ABSTAINED", "DETERMINISTIC", why + ["no candidate span matches the definition"])


class Router:
    """Deterministic first; an optional, strictly typed model proposal only where the request's own policy allows it."""

    def __init__(self, *, providers: dict | None = None, gate=None, cache: dict | None = None):
        self.providers = providers or {}; self.gate = gate; self.cache = {} if cache is None else cache; self.calls = 0
        self._fixtures = {}

    def route(self, req: dict, *, cancel=None) -> dict:
        if req.get("request_id") != w.digest({k: v for k, v in req.items() if k != "request_id"}):
            raise DeltaRefusal("ROUTE_BINDING", "request altered after it was bound")
        cached = self.cache.get(req["request_id"])
        det = deterministic(req)
        if cached and verify_response(req, cached) and cached == det and _available(req["binding"]):
            return dict(copy.deepcopy(cached), cache="HIT")
        fixture = self._fixtures.get(req["request_id"])
        if (fixture and cached == fixture[1] and self.providers.get(req["policy"]["provider"]) is fixture[0]
                and self.gate is None and cancel is None and fixture[0].model_version == req["policy"]["model_version"]):
            return dict(copy.deepcopy(cached), cache="HIT")
        out = det
        pol = req["policy"]
        if det["status"] == "ABSTAINED" and det["decision"] in ("NOT_STATED", "NONE_OF_THE_ABOVE") and pol["allow_model"]:
            out = self._model(req, det, cancel)
        # Fallback annotations are part of the same digest input as the decision.
        if "model_step" in out:
            out["response_digest"] = w.digest({k: v for k, v in out.items() if k != "response_digest"})
        fixture = self.providers.get(pol["provider"])
        if out["method"] == "MODEL_PROPOSAL" and type(fixture) is OfflineRouteFixture and self.gate is None:
            self._fixtures[req["request_id"]] = fixture, copy.deepcopy(out)
        self.cache[req["request_id"]] = copy.deepcopy(out)
        return dict(out, cache="MISS")

    def _model(self, req, det, cancel):
        pol = req["policy"]; p = self.providers.get(pol.get("provider"))
        if (p is None or not pol.get("model_version") or getattr(p, "name", None) != pol["provider"]
                or getattr(p, "model_version", None) != pol["model_version"]):
            return dict(det, model_step="NOT_RUN: provider absent or version not pinned (deterministic result kept)")
        if type(p) is not OfflineRouteFixture and (self.gate is None or getattr(p, "local", None) is not True):
            return dict(det, model_step="NOT_RUN: only explicitly gated local adapters are eligible")
        if det.get("flags"):
            return dict(det, model_step="NOT_RUN: instruction-like source text requires manual review")
        if cancel is not None and cancel():
            return dict(det, model_step="CANCELLED (deterministic result kept)")
        if self.calls >= int(pol.get("max_operations") or 0):
            return dict(det, model_step="BUDGET_EXHAUSTED (deterministic result kept)")
        payload = {"task": req["task"], "criteria": req["criteria"], "options": [{k: o.get(k) for k in ("id", "label", "text")} for o in req["options"]], "reserved": list(RESERVED)}
        if self.gate is not None:
            self.gate.check(p, payload_bytes=len(str(payload).encode()), includes_source_text=True)
        self.calls += 1
        raw = p.route(copy.deepcopy(payload), prompt_version=PROMPT_VERSION)
        return self.validate_model_output(req, raw, det, provider=p)

    @staticmethod
    def validate_model_output(req, raw, det, provider=None) -> dict:
        ids = {o["id"]: o for o in req["options"]}; meta = {"provider": getattr(provider, "name", None), "model_version": getattr(provider, "model_version", None)}
        if not isinstance(raw, dict) or set(raw) - {"option_id", "score"} or "option_id" not in raw:
            return _res(req, det["decision"], "REJECTED_MALFORMED", "MODEL_PROPOSAL", ["model output is not {option_id, score?} (extra or missing keys)"], **meta)
        score = raw.get("score")
        if score is not None and (type(score) not in (int, float) or (type(score) is float and not math.isfinite(score))):
            return _res(req, det["decision"], "REJECTED_MALFORMED", "MODEL_PROPOSAL", ["invalid provider score"], **meta)
        oid = raw["option_id"]
        if not isinstance(oid, str) or (oid not in ids and oid not in RESERVED):
            return _res(req, det["decision"], "REJECTED_UNKNOWN_OPTION", "MODEL_PROPOSAL", ["unknown option id"], **meta)
        if oid in RESERVED:
            return _res(req, oid, "ABSTAINED", "MODEL_PROPOSAL", ["the model abstained"], **meta)
        o = ids[oid]; b = req["binding"]
        if req["task"] == "SELECT_METRIC_SPAN" and (o.get("unit") != b["unit"] or (o.get("period") or {}) != b["period"]):
            return _res(req, det["decision"], "REJECTED_WRONG_PERIOD_OR_UNIT", "MODEL_PROPOSAL", [f"{oid} does not match the requested unit/period (score {raw.get('score')} ignored)"], **meta)
        if req["task"] == "SELECT_METRIC_SPAN" and req["criteria"].get("measure") and o.get("measure") != req["criteria"]["measure"]:
            return _res(req, det["decision"], "REJECTED_WRONG_MEASURE", "MODEL_PROPOSAL", [f"{oid} is {o.get('measure')!r}, not the requested {req['criteria']['measure']!r} (score {raw.get('score')} ignored)"], **meta)
        if req["task"] == "SELECT_METRIC_SPAN" and not _value_present(o.get("value")):
            return _res(req, det["decision"], "REJECTED_MALFORMED", "MODEL_PROPOSAL", ["missing metric value"], **meta)
        sc = raw.get("score")
        return _res(req, oid, "CANDIDATE_FOR_REVIEW", "MODEL_PROPOSAL", [f"model proposed {oid}; the deterministic route found none — review required"],
                    provider_score={"value": sc, "calibrated": False} if sc is not None else None, **meta)

    def route_batch(self, reqs: list[dict]) -> list[dict]:
        """Each request routed on its own copy with its own policy; a batch confers no authority across tasks."""
        return [self.route(copy.deepcopy(r)) for r in reqs]


def verify_response(req: dict, res: dict) -> bool:
    if not isinstance(req, dict) or not isinstance(res, dict):
        return False
    if (req.get("schema") != REQ_SCHEMA or res.get("schema") != RES_SCHEMA or req.get("task") != res.get("task")
            or res.get("authority") != "NONE — a routing result is a candidate for review, never an accepted fact or an approval"
            or res.get("probability") is not None):
        return False
    try:
        return (req.get("request_id") == w.digest({k: v for k, v in req.items() if k != "request_id"})
                and res.get("request_id") == req["request_id"]
                and res.get("response_digest") == w.digest({k: v for k, v in res.items() if k not in ("response_digest", "cache")}))
    except (TypeError, ValueError, RecursionError):
        return False


class OfflineRouteFixture:
    """Deterministic offline adapter for tests: returns a fixed typed answer per task. No network, no cost."""
    name = "offline-fixture"; model_version = "fixture/1"; local = True

    def __init__(self, answers: dict):
        self.answers = answers; self.seen = []

    def route(self, payload: dict, *, prompt_version: str):
        self.seen.append(payload)
        return copy.deepcopy(self.answers.get(payload["task"]))
