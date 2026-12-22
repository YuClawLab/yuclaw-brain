"""Declared funding prerequisites (V10 R03-14 W3): AND/OR groups over named conditions whose states are TRUE, FALSE or UNKNOWN.

Three-valued (Kleene) logic: AND is FALSE if any argument is FALSE, TRUE if all are TRUE, otherwise UNKNOWN; OR is the mirror.
A TRUE condition is a modeled or source-backed statement, not a legal funding opinion. Exploration is finite and stated: the
unknown conditions that appear are enumerated TRUE/FALSE up to a branch cap, and every evaluated branch keeps its exact
assignment. Structures are bounded (depth, arguments per group, named-gate references); a reference cycle, an undeclared
condition or an unsupported operator is refused, never guessed. Nothing here assigns a probability to a branch."""
from __future__ import annotations

import itertools

from v9.delta.contracts import DeltaRefusal

STATES = ("TRUE", "FALSE", "UNKNOWN")
OPS = ("AND", "OR")
MAX_DEPTH, MAX_ARGS, MAX_GATES, MAX_UNKNOWN, MAX_BRANCHES = 4, 8, 16, 8, 64
BASES = ("SOURCE", "ASSUMPTION", "NOT_STATED")


def _atom_state(atoms: dict, aid: str) -> str:
    a = atoms.get(aid)
    if a is None:
        raise DeltaRefusal("GATE_UNDECLARED", f"condition {aid!r} is used but not declared; declare it with a state (TRUE, FALSE or UNKNOWN)")
    st = a.get("state")
    if st not in STATES:
        raise DeltaRefusal("GATE_INPUT", f"condition {aid!r}: state must be TRUE, FALSE or UNKNOWN, not {st!r}")
    return st


def validate(expr, atoms: dict, gates: dict | None = None) -> dict:
    """Structure check. Returns {'atoms': [...used...], 'depth': n, 'refs': [...]}. Refuses cycles, depth or width beyond the limits, and unknown operators."""
    gates = gates or {}
    if len(gates) > MAX_GATES:
        raise DeltaRefusal("GATE_LIMIT", f"at most {MAX_GATES} named gates")
    for aid, a in atoms.items():
        _atom_state(atoms, aid)
        if a.get("basis", "ASSUMPTION") not in BASES:
            raise DeltaRefusal("GATE_INPUT", f"condition {aid!r}: basis must be one of {', '.join(BASES)}")
    used, refs = [], []

    def walk(e, depth, stack):
        if isinstance(e, dict) and "ref" in e and e["ref"] in stack:
            raise DeltaRefusal("GATE_CYCLE", f"gate {e['ref']!r} refers back to itself through {' -> '.join(stack + [e['ref']])}; nothing was evaluated")
        if depth > MAX_DEPTH:
            raise DeltaRefusal("GATE_LIMIT", f"gate nesting deeper than {MAX_DEPTH}; nothing was evaluated")
        if isinstance(e, str):
            _atom_state(atoms, e)
            if e not in used:
                used.append(e)
            return depth
        if not isinstance(e, dict):
            raise DeltaRefusal("GATE_INPUT", f"unsupported gate element {e!r}")
        if "ref" in e:
            name = e["ref"]
            if name in stack:
                raise DeltaRefusal("GATE_CYCLE", f"gate {name!r} refers back to itself through {' -> '.join(stack + [name])}; nothing was evaluated")
            if name not in gates:
                raise DeltaRefusal("GATE_UNDECLARED", f"named gate {name!r} is not declared")
            refs.append(name)
            return walk(gates[name], depth + 1, stack + [name])
        op = e.get("op"); args = e.get("args")
        if op not in OPS:
            raise DeltaRefusal("GATE_UNSUPPORTED", f"operator {op!r} is not supported (AND, OR only); nothing was evaluated")
        if not isinstance(args, list) or not args:
            raise DeltaRefusal("GATE_INPUT", f"{op} needs at least one argument")
        if len(args) > MAX_ARGS:
            raise DeltaRefusal("GATE_LIMIT", f"{op} has {len(args)} arguments; at most {MAX_ARGS}")
        return max(walk(a, depth + 1, stack) for a in args)
    depth = walk(expr, 1, [])
    return {"atoms": used, "depth": depth, "refs": refs}


def evaluate(expr, atoms: dict, gates: dict | None = None, assignment: dict | None = None) -> str:
    """Kleene value of the expression; `assignment` overrides the declared state of listed conditions (used for branches)."""
    gates = gates or {}; asg = assignment or {}

    def val(e):
        if isinstance(e, str):
            return asg.get(e) or _atom_state(atoms, e)
        if "ref" in e:
            return val(gates[e["ref"]])
        vs = [val(a) for a in e["args"]]
        if e["op"] == "AND":
            return "FALSE" if "FALSE" in vs else ("TRUE" if all(v == "TRUE" for v in vs) else "UNKNOWN")
        return "TRUE" if "TRUE" in vs else ("FALSE" if all(v == "FALSE" for v in vs) else "UNKNOWN")
    return val(expr)


def explore(expr, atoms: dict, gates: dict | None = None, *, max_branches: int = MAX_BRANCHES) -> dict:
    """The declared value plus every TRUE/FALSE assignment of the unknown conditions that appear, up to the cap. A truncated
    exploration says so; untested assignments are not summarized as if tested."""
    if expr is None:
        return {"value": "TRUE", "declared": "NO_PREREQUISITE", "unknown": [], "branches": [{"assignment": {}, "value": "TRUE"}], "complete": True, "tested": 1, "total": 1, "limit": max_branches}
    st = validate(expr, atoms, gates); value = evaluate(expr, atoms, gates)
    unknown = [a for a in st["atoms"] if atoms[a]["state"] == "UNKNOWN"]
    if len(unknown) > MAX_UNKNOWN:
        raise DeltaRefusal("GATE_LIMIT", f"{len(unknown)} unknown conditions; at most {MAX_UNKNOWN} can be explored")
    if max_branches < 1 or max_branches > MAX_BRANCHES:
        raise DeltaRefusal("GATE_LIMIT", f"branch cap must be between 1 and {MAX_BRANCHES}")
    total = 2 ** len(unknown); out = []
    for combo in itertools.islice(itertools.product(("TRUE", "FALSE"), repeat=len(unknown)), max_branches):
        asg = dict(zip(unknown, combo)); out.append({"assignment": asg, "value": evaluate(expr, atoms, gates, asg)})
    return {"value": value, "declared": "DECLARED", "unknown": unknown, "branches": out, "complete": len(out) == total, "tested": len(out), "total": total, "limit": max_branches,
            "atoms": {a: {k: atoms[a].get(k) for k in ("state", "basis", "ref", "label")} for a in st["atoms"]}, "depth": st["depth"],
            "statement": "every listed branch is a tested assignment of the unknown conditions; none is more likely than another"}


def text(expr, gates: dict | None = None) -> str:
    """A plain rendering, e.g. (permit AND draw_acceptance)."""
    gates = gates or {}
    if expr is None:
        return "—"
    if isinstance(expr, str):
        return expr
    if "ref" in expr:
        return expr["ref"]
    return "(" + f" {expr['op']} ".join(text(a, gates) for a in expr["args"]) + ")"


def parse(s: str) -> dict | str | None:
    """A small, bounded parser for the form field: names joined by AND / OR with parentheses. Mixed operators need parentheses."""
    import re
    s = (s or "").strip()
    if not s:
        return None
    if len(s) > 400:
        raise DeltaRefusal("GATE_LIMIT", "gate text longer than 400 characters")
    toks = re.findall(r"\(|\)|[A-Za-z_][A-Za-z0-9_\-]*", s)
    if "".join(toks).replace(" ", "") != re.sub(r"\s+", "", s):
        raise DeltaRefusal("GATE_INPUT", "use condition names, AND, OR and parentheses only")
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def term():
        t = peek()
        if t is None:
            raise DeltaRefusal("GATE_INPUT", "incomplete gate expression")
        pos[0] += 1
        if t == "(":
            e = group()
            if peek() != ")":
                raise DeltaRefusal("GATE_INPUT", "missing closing parenthesis")
            pos[0] += 1
            return e
        if t.upper() in OPS or t == ")":
            raise DeltaRefusal("GATE_INPUT", f"unexpected {t!r}")
        return t

    def group():
        args = [term()]; op = None
        while peek() and peek().upper() in OPS:
            o = peek().upper(); pos[0] += 1
            if op and o != op:
                raise DeltaRefusal("GATE_INPUT", "mixing AND and OR needs parentheses")
            op = o; args.append(term())
        return args[0] if op is None else {"op": op, "args": args}
    e = group()
    if pos[0] != len(toks):
        raise DeltaRefusal("GATE_INPUT", "unexpected text after the gate expression")
    return e
