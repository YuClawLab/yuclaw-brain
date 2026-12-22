"""Saved research projects (V10 R03-13 W3): a grouping of records that already exist. A project names a question, pins member records by version, keeps a shelf of pinned source
observations and a short list of next actions. It stores references, not copies of facts, and it is draft research: never an approval, a fact review or a buy list.

Limits are explicit and a refused addition says what stayed. Removing a member removes the reference only."""
from __future__ import annotations

import datetime as _dt
import re

from v9.delta import observation as O, research as R, tables as TB, srcindex as SI
from v9.delta.contracts import DeltaRefusal

SCHEMA = "yuclaw.research-project/1"
MAX_QUESTIONS, MAX_REFS, MAX_ACTIONS = 20, 100, 30
MEMBER_KINDS = ("QUESTION", "BOARD", "SCENARIO", "SOURCE_REQUEST", "BRIEF", "RECON", "BRIDGE", "SCHEDULE", "FRONTIER", "ETF", "COMPANY", "WORKPLAN", "WB_RETURN")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_date(s: str) -> bool:
    """R03-48 wj (R0348-WJ-CUTOFF-01): a cutoff is a real calendar date, not only the YYYY-MM-DD shape (2026-02-30 was saved as a cutoff)."""
    if not _DATE.match(s):
        return False
    try:
        _dt.date.fromisoformat(s)
    except ValueError:
        return False
    return True
RESEARCH_KIND = {"BOARD": "BOARD", "SOURCE_REQUEST": "SOURCE_REQUEST", "RECON": "RECONCILIATION", "BRIDGE": "BRIDGE", "SCHEDULE": "SCHEDULE", "FRONTIER": "FRONTIER", "WORKPLAN": "WORKPLAN", "WB_RETURN": "WB_RETURN"}


def store(desk) -> R.ResearchStore:
    return R.ResearchStore(desk.root)


def create(desk, *, name: str, question: str, cutoff: str = "", notes: str = "", members: list | None = None, actions: list | None = None, forked_from: dict | None = None) -> dict:
    name = R.clean_text(name, 160); question = R.clean_text(question, 600)
    if not name or not question:
        raise DeltaRefusal("PROJECT_INPUT", "a project needs a name and a research question")
    cutoff = (cutoff or "").strip()
    if cutoff and not _is_date(cutoff):
        raise DeltaRefusal("PROJECT_INPUT", f"cutoff must be a date in YYYY-MM-DD form, not {cutoff!r}")
    body = {"schema": SCHEMA, "question": question, "cutoff": cutoff or None, "cutoff_policy": "FIXED_DATE" if cutoff else "NOT_SET", "members": [], "shelf": [], "notes": R.clean_text(notes, 4000), "actions": list(actions or []), "forked_from": forked_from, "checkpoints": []}
    for m in members or []:
        _add(body, m)
    return store(desk).save("PROJECT", body, name=name)


def get(desk, pid: str, rev: int | None = None) -> dict:
    r = store(desk).get(pid, rev)
    if r["kind"] != "PROJECT":
        raise DeltaRefusal("PROJECT_UNKNOWN", f"{pid} is not a project")
    from v9.delta.contracts import require_supported
    require_supported("research-project", (r.get("body") or {}).get("schema"), f"project {pid} revision {r['revision']}")      # R03-40 wc: never opened as /1
    return r


def is_later(r) -> bool:
    """R03-40 wc: a project revision saved by a later build (its body names a later research-project version)."""
    from v9.delta.contracts import later_version
    return later_version("research-project", (r.get("body") or {}).get("schema"))


def current(desk) -> list:
    """The projects this build can read. R03-40 wc (IR40-05): a project saved by a later build is never returned here (so no caller reads it
    as /1); it is listed by name through later_projects()."""
    return [r for r in store(desk).current("PROJECT") if not is_later(r)]


def later_projects(desk) -> list:
    """R03-40 wc: the projects saved by a later build (named on /projects; nothing else read)."""
    return [r for r in store(desk).current("PROJECT") if is_later(r)]


def revise(desk, rec: dict, body: dict, *, name: str | None = None) -> dict:
    """A later edit is a new revision; an older one keeps its meaning."""
    return store(desk).save("PROJECT", body, parent=rec, name=rec["name"] if name is None else name)


def _clone(rec):
    import copy
    return copy.deepcopy(rec["body"])


def _ref_count(b) -> int:
    return len(b["members"]) + len(b["shelf"])


def _add(b, m):
    if m.get("kind") not in MEMBER_KINDS or not m.get("id"):
        raise DeltaRefusal("PROJECT_MEMBER", f"unknown member kind or missing id: {m.get('kind')!r}")
    m = {"kind": m["kind"], "id": str(m["id"]), "rev": m.get("rev"), "label": R.clean_text(m.get("label") or m["id"], 200)}
    if any(x["kind"] == m["kind"] and x["id"] == m["id"] and x.get("rev") == m["rev"] for x in b["members"]):
        raise DeltaRefusal("PROJECT_MEMBER_DUPLICATE", f"{m['kind']} {m['id']} is already in this project")
    if m["kind"] == "QUESTION" and sum(1 for x in b["members"] if x["kind"] == "QUESTION") >= MAX_QUESTIONS:
        raise DeltaRefusal("PROJECT_LIMIT", f"a project holds at most {MAX_QUESTIONS} questions; {m['id']} was not added and the project is unchanged")
    if _ref_count(b) >= MAX_REFS:
        raise DeltaRefusal("PROJECT_LIMIT", f"a project holds at most {MAX_REFS} references; {m['id']} was not added and the project is unchanged")
    b["members"].append(m)
    return m


def add_member(desk, rec, member: dict) -> dict:
    b = _clone(rec); _add(b, member)
    return revise(desk, rec, b)


def remove_member(desk, rec, kind: str, mid: str, mrev=None) -> dict:
    """Drops one reference. The underlying question or source is not touched."""
    b = _clone(rec); keep = [m for m in b["members"] if not (m["kind"] == kind and m["id"] == mid and (mrev is None or m.get("rev") == mrev))]
    if len(keep) == len(b["members"]):
        raise DeltaRefusal("PROJECT_MEMBER", f"{kind} {mid} is not in this project")
    b["members"] = keep
    return revise(desk, rec, b)


def set_meta(desk, rec, *, question=None, notes=None, cutoff=None, name=None) -> dict:
    b = _clone(rec)
    if question is not None:
        b["question"] = R.clean_text(question, 600)
        if not b["question"]:
            raise DeltaRefusal("PROJECT_INPUT", "the research question cannot be empty")
    if notes is not None:
        b["notes"] = R.clean_text(notes, 4000)
    if cutoff is not None:
        c = cutoff.strip()
        if c and not _is_date(c):
            raise DeltaRefusal("PROJECT_INPUT", f"cutoff must be a date in YYYY-MM-DD form, not {c!r}")
        b["cutoff"] = c or None; b["cutoff_policy"] = "FIXED_DATE" if c else "NOT_SET"
    return revise(desk, rec, b, name=R.clean_text(name, 160) if name else None)


def actions_edit(desk, rec, *, add: str = "", done: str = "", up: str = "", remove: str = "") -> dict:
    b = _clone(rec); acts = b["actions"]
    if add.strip():
        if len(acts) >= MAX_ACTIONS:
            raise DeltaRefusal("PROJECT_LIMIT", f"at most {MAX_ACTIONS} next actions; nothing was added")
        n = 1 + max([int(a["id"][1:]) for a in acts] or [0]); acts.append({"id": f"a{n}", "text": R.clean_text(add, 400), "done": False})
    for a in acts:
        if a["id"] == done:
            a["done"] = not a["done"]
    if up:
        i = next((i for i, a in enumerate(acts) if a["id"] == up), None)
        if i:
            acts[i - 1], acts[i] = acts[i], acts[i - 1]
    if remove:
        b["actions"] = [a for a in acts if a["id"] != remove]
    return revise(desk, rec, b)


def member_state(desk, m: dict) -> dict:
    """Resolves one reference at its pinned version. A broken reference stays visible with its identity and a repair route."""
    k = m["kind"]
    try:
        if k == "QUESTION":
            from v9.delta import thesis_view as TV
            r = TV.store_for(desk).get(m["id"], int(m["rev"]) if m.get("rev") else None); return {"state": "OK", "rev": r["version"], "entity": r["spec"]["entity"]}
        if k in RESEARCH_KIND:
            r = store(desk).get(m["id"], int(m["rev"]) if m.get("rev") else None)
            if r["kind"] != RESEARCH_KIND[k]:
                return {"state": "BROKEN", "reason": f"this id holds a {r['kind']}"}
            return {"state": "OK", "rev": r["revision"]}
        if k == "ETF":
            from v9.delta import canada_view as CV
            return {"state": "OK"} if m["id"] in CV.catalog(desk)["etfs"] else {"state": "BROKEN", "reason": "no such ETF in the current catalog"}
        if k == "COMPANY":
            from v9.delta import canada_view as CV
            known = m["id"] in (desk.meta.get("companies") or {})
            if not known:
                try:
                    known = m["id"] in CV.catalog(desk)["companies"]
                except (OSError, DeltaRefusal, ValueError, KeyError):
                    known = False
            return {"state": "OK"} if known else {"state": "BROKEN", "reason": "no such company in the desk"}
        if k == "SCENARIO":
            from v9.delta import review_view as RV
            return {"state": "OK", "rev": RV.scenario_store(desk).get(m["id"]).get("revision")} if hasattr(RV, "scenario_store") else {"state": "OK"}
        return {"state": "OK"}
    except (DeltaRefusal, KeyError, ValueError, OSError) as exc:
        return {"state": "BROKEN", "reason": str(exc)}


# ---------------------------------------------------------------- the observation shelf
def oid(sha: str, table: int, row: int, col: int) -> str:
    return f"{sha}:{int(table)}:{int(row)}:{int(col)}"


def parse_oid(o: str) -> tuple:
    p = (o or "").split(":")
    if len(p) != 4 or not re.fullmatch(r"[0-9a-f]{64}", p[0]) or not all(x.isdecimal() for x in p[1:]):
        raise DeltaRefusal("OBSERVATION_ID", f"not an observation reference: {o!r}")
    return p[0], int(p[1]), int(p[2]), int(p[3])


def _doc(desk, sha):
    op = SI.open_verified(desk.root, sha)
    if not op or op.get("raw") is None:
        return None
    return TB.extract(op["raw"])


def _cell(doc, table, row, col):
    t = next((x for x in doc["tables"] if x["index"] == table), None)
    if t is None:
        return None, None, None
    for r in t.get("rows") or []:
        for v in r.get("values") or []:
            if v["row"] == row and v["col"] == col:
                return t, r, v
    return t, None, None


def metric_of(label: str) -> str:
    return re.sub(r"\s+", " ", (label or "").strip()).casefold()


def observe(desk, o: str, overrides: dict | None = None) -> dict:
    """The observation at one pinned cell, read now from those exact bytes. Returns {state: OK, observation, ...} or a state naming why it cannot be read."""
    sha, t_, r_, c_ = parse_oid(o); ov = overrides or {}
    doc = _doc(desk, sha)
    if doc is None:
        return {"state": "SOURCE_MISSING", "oid": o, "sha": sha}
    t, row, v = _cell(doc, t_, r_, c_)
    if v is None:
        return {"state": "LOCATOR_MISSING", "oid": o, "sha": sha}
    ob = O.from_cell(doc, t, row, v, entity=ov.get("entity"), metric=ov.get("metric") or metric_of(row.get("label")), basis=ov.get("basis"))
    kw = {k: ob[k] for k in ("scale", "currency", "unit", "measure", "entity", "metric", "period", "scenario", "segment", "basis", "source", "origin", "epistemic", "notes", "footnote")}
    per = ob["period"]
    if ov.get("measure") in ("FLOW", "BALANCE"):
        kw["measure"] = ov["measure"]
        if ov["measure"] == "BALANCE" and O.interval(per)["kind"] == "DATE_ONLY":
            kw["period"] = {"type": "INSTANT", "end": per["end"], "text": per.get("text")}
    if ov.get("currency") and not ob.get("currency") and ob["unit"] == "money":
        kw["currency"] = ov["currency"]
    kw["notes"] = dict(ob.get("notes") or {}, researcher_labels=sorted(k for k in ov if ov.get(k)) or None, table_context={"label": row.get("label"), "headers": v.get("headers")})
    ob = O.make(ob["raw"], state=ob["state"], value=ob["value"], low=ob["low"], high=ob["high"], **kw)
    pub = (SI.load(desk.root) or {}).get("documents", {}).get(sha) or {}
    dates = sorted(x.get("published_at") for x in pub.get("publication") or [] if x.get("published_at"))
    events = pub.get("events") or []
    return {"state": "OK", "oid": o, "sha": sha, "observation": ob, "label": row.get("label"), "headers": v.get("headers"), "url": (events[0]["url"] if events else None), "published_at": dates[0] if dates else None, "retrieved_at": min([e["retrieved_at"] for e in events if e.get("retrieved_at")] or [None]) if any(e.get("retrieved_at") for e in events) else None, "availability_basis": "PUBLICATION_DATE" if dates else ("RETRIEVAL_ONLY" if events else "UNKNOWN")}


def availability(obs_row: dict) -> str | None:
    return obs_row.get("published_at") or obs_row.get("retrieved_at")


def shelf_add(desk, rec, o: str, *, label: str = "", overrides: dict | None = None) -> dict:
    b = _clone(rec); ov = {k: R.clean_text(v, 200) for k, v in (overrides or {}).items() if v}
    if any(x["oid"] == o for x in b["shelf"]):
        raise DeltaRefusal("PROJECT_MEMBER_DUPLICATE", "that cell is already on this project's shelf")
    if _ref_count(b) >= MAX_REFS:
        raise DeltaRefusal("PROJECT_LIMIT", f"a project holds at most {MAX_REFS} references; the cell was not added")
    got = observe(desk, o, ov)
    if got["state"] != "OK":
        raise DeltaRefusal("SOURCE_UNAVAILABLE", f"that cell cannot be read ({got['state']}); the project is unchanged")
    b["shelf"].append({"oid": o, "label": R.clean_text(label or got.get("label") or "", 200), "overrides": ov, "digest": got["observation"]["digest"]})
    return revise(desk, rec, b)


def shelf_remove(desk, rec, o: str) -> dict:
    b = _clone(rec); b["shelf"] = [x for x in b["shelf"] if x["oid"] != o]
    return revise(desk, rec, b)


def shelf_rows(desk, rec) -> list:
    """Every shelf entry, read at its pinned cell. A digest that no longer matches is reported as changed, not refreshed."""
    out = []
    for s in rec["body"]["shelf"]:
        g = observe(desk, s["oid"], s.get("overrides"))
        if g["state"] == "OK" and g["observation"]["digest"] != s["digest"]:
            g = g | {"state": "CHANGED_SINCE_ADDED"}
        out.append(g | {"shelf": s})
    return out


# ---------------------------------------------------------------- company and ETF links
def exposure_rows(desk, rec) -> list:
    """Typed links from the project's ETFs to its companies. One issuer across listings is one company; holdings, swap-reference exposure and sponsor look-through stay separate; each row keeps its snapshot date. Research organization only."""
    from v9.delta import canada_view as CV, etf as ETF
    try:
        cat = CV.catalog(desk)
    except (OSError, DeltaRefusal, ValueError):
        return []
    out = []; keys = cat.get("issuer_keys") or {}
    etfs = [m["id"] for m in rec["body"]["members"] if m["kind"] == "ETF"]; cos = [m["id"] for m in rec["body"]["members"] if m["kind"] == "COMPANY"]
    for q in rec["body"]["members"]:
        if q["kind"] == "QUESTION":
            e = member_state(desk, q).get("entity")
            if e and e not in cos:
                cos.append(e)
    for t in etfs:
        card = cat["etfs"].get(t)
        if not card:
            continue
        for tk in cos:
            ik = keys.get(tk) or (cat.get("companies", {}).get(tk) or {}).get("issuer_key")
            if card.get("structure") == "synthetic_total_return_swap":
                out.append({"etf": t, "ticker": tk, "issuer_key": ik, "basis": "SWAP_REFERENCE_EXPOSURE", "as_of": None, "weight": None, "status": "NOT_A_HOLDING", "note": card.get("exposure")}); continue
            if not ik:
                out.append({"etf": t, "ticker": tk, "issuer_key": None, "basis": "HOLDINGS", "as_of": (card.get("holdings") or {}).get("as_of"), "weight": None, "status": "ISSUER_NOT_IDENTIFIED"}); continue
            lt = ETF.look_through(card, ik, keys, set())
            out.append({"etf": t, "ticker": tk, "issuer_key": ik, "basis": "HOLDINGS" if card.get("holdings") else "SPONSOR_LOOK_THROUGH", "as_of": lt.get("as_of"), "weight": lt.get("weight"), "status": lt.get("status"), "completeness": lt.get("completeness"),
                        **{k_: lt[k_] for k_ in ("weight_state", "weight_upper_bound") if k_ in lt}})        # R03-49 wr: rounded-to-zero lines keep their bound
    return out
