"""What each local operation can do (R03-37 W05), derived from the source code of the installed package by syntax analysis — not written by hand.

Every GET and POST route the server compares its path with is found in web.py and in the modules it hands the path to. From the code of that
route the analysis follows references to other functions of this package and collects the effects it meets:

  WRITES_LOCAL   a file or folder of this computer is created, changed or removed
  DOWNLOAD       the answer is a file handed to your browser
  SUBPROCESS     another program is started
  NETWORK_CODE   code that can open an outbound connection

Limits, stated on the page too: this is a reading of the code, not an observation and not an enforced boundary. Where the analysis cannot tell which
store a method belongs to it assumes the one that writes, so a route can be listed with an effect it does not use; calls into the standard library and
openpyxl are judged by name. Temporary files are not counted as writes. Reading files is not listed: every route reads the workspace.

The result is stored in resources/operation_map.json with the digest of the analysed source. After adding or moving a route run
    python3 -m v9.delta.opmap --write
tests/test_v10_r0337_w05_protection.py fails while the stored map and the source disagree."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import pathlib
import sys

SCHEMA = "yuclaw.operation-map/1"
EFFECTS = ("WRITES_LOCAL", "DOWNLOAD", "SUBPROCESS", "NETWORK_CODE")
HERE = pathlib.Path(__file__).resolve().parent
STORED = ("resources", "operation_map.json")
ENTRY = ("web", "DeltaServer handler")
WRITE_ATTR = {"write_text", "write_bytes", "mkdir", "unlink", "rmdir", "touch", "symlink_to"}
WRITE_CALL = {("os", x) for x in ("replace", "rename", "remove", "unlink", "mkdir", "makedirs", "rmdir", "link", "symlink", "truncate")} | {("shutil", x) for x in ("copy", "copy2", "copyfile", "copytree", "move", "rmtree")}
NET = {("urllib.request", None), ("http.client", None), ("socket", "create_connection"), ("ftplib", None), ("smtplib", None)}
GENERIC = {"get", "items", "keys", "values", "append", "read", "write", "close", "split", "join", "strip", "format", "encode", "decode", "replace", "pop", "update", "add", "extend", "sort", "index", "count", "copy", "check", "name", "find", "text", "match",
           "search", "sub", "group", "load", "loads", "dump", "dumps", "digest", "hexdigest", "open", "run", "send", "start", "stop", "label", "cell"}
PARAMS = {"store": ("store", "DeltaStore"), "desk": ("desk", "Desk")}        # what these parameter names always hold in this package


def sources(root: pathlib.Path = HERE) -> dict:
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(root.glob("*.py")) if p.stem != "opmap"}



def _unparse(n) -> str:
    """ast.unparse, except that Python 3.10's unparse refuses an f-string whose expression part holds an escaped character
    (ValueError "Unable to avoid backslash"); then the dotted names and string constants of the node are returned instead, which is
    all the callers below look for ("tempfile.", "O_CREAT", "'bytes'"). R03-42: found by the Python 3.10 floor run of the R03-42 candidate."""
    try:
        return ast.unparse(n)
    except ValueError:
        parts = []
        for x in ast.walk(n):
            if isinstance(x, ast.Attribute):
                v = x.value; chain = [x.attr]
                while isinstance(v, ast.Attribute):
                    chain.append(v.attr); v = v.value
                if isinstance(v, ast.Name):
                    parts.append(".".join([v.id] + chain[::-1]))
            elif isinstance(x, ast.Constant) and isinstance(x.value, str):
                parts.append(repr(x.value))
        return " ".join(parts)


def source_digest(src: dict) -> str:
    h = hashlib.sha256()
    for k in sorted(src):
        h.update(k.encode() + b"\0" + hashlib.sha256(src[k].encode("utf-8")).digest())
    return h.hexdigest()


def _imports(node, mods) -> dict:
    """alias -> ('module', name) | ('symbol', module, name) | ('external', dotted)."""
    out = {}
    for n in ast.walk(node):
        if isinstance(n, ast.Import):
            for a in n.names:
                top = a.name.split(".")
                out[a.asname or top[0]] = ("module", top[2]) if a.name.startswith("v9.delta.") and len(top) == 3 and a.asname else ("external", a.name if a.asname else top[0])
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                nm = a.asname or a.name
                if n.module == "v9.delta" and a.name in mods:
                    out[nm] = ("module", a.name)
                elif n.module and n.module.startswith("v9.delta."):
                    out[nm] = ("symbol", n.module.split(".")[2], a.name)
                else:
                    out[nm] = ("external", f"{n.module}.{a.name}")
    return out


def _direct_imports(body, mods) -> dict:
    m = ast.Module(body=[s for s in body if isinstance(s, (ast.Import, ast.ImportFrom))], type_ignores=[])
    return _imports(m, mods)


class Code:
    """Functions, classes and references of the package."""

    def __init__(self, src: dict):
        self.mods = set(src); self.fn = {}; self.cls = {}; self.top = {}; self.methods = {}; self.trees = {}; self._local = {}; self.consts = {}
        for m, text in src.items():
            t = self.trees[m] = ast.parse(text); self.top[m] = _direct_imports(t.body, self.mods)
            for n in t.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.fn[m, n.name] = n
                elif isinstance(n, ast.ClassDef):
                    self.cls[m, n.name] = n
                    for k in n.body:
                        if isinstance(k, ast.FunctionDef):
                            self.fn[m, f"{n.name}.{k.name}"] = k; self.methods.setdefault(k.name, set()).add((m, f"{n.name}.{k.name}"))
        self.ret = {}
        for _ in range(3):                                                   # functions that return an instance of a package class (store_for, ...)
            for key, n in self.fn.items():
                for r in ast.walk(n):
                    if isinstance(r, ast.Return) and isinstance(r.value, ast.Call):
                        c = self.cls_of(r.value, key, {})
                        if c:
                            self.ret[key] = c
        self.memo = {}; self.made = {t for key, n in self.fn.items() for c in ast.walk(n) if isinstance(c, ast.Call) for t in self.target(c.func, key, {}) if t[0] != "ext" and t[1].endswith(".__init__")}

    def local(self, key) -> dict:
        if key not in self._local:
            self._local[key] = _imports(self.fn[key], self.mods) if key in self.fn else {}
        return self._local[key]

    def lookup(self, name, key, extra=None):
        """What a bare name means inside function `key`."""
        m = key[0]; a = (extra or {}).get(name) or self.local(key).get(name) or self.top[m].get(name)
        if a:
            return ("sym", a[1], a[2]) if a[0] == "symbol" else a
        return ("sym", m, name) if (m, name) in self.fn or (m, name) in self.cls else None

    def target(self, f, key, env, extra=None):
        """Function keys a reference may stand for; 'external' results are ('ext', dotted)."""
        if isinstance(f, ast.Name):
            r = self.lookup(f.id, key, extra)
            if r is None:
                return []
            if r[0] == "external":
                return [("ext", r[1])]
            if r[0] == "sym":
                k = (r[1], r[2]); return [k] if k in self.fn else [(r[1], r[2] + ".__init__")] if k in self.cls else []
            return []
        if isinstance(f, ast.Attribute):
            v = f.value
            if isinstance(v, ast.Name):
                if v.id in ("self", "cls") and "." in key[1]:
                    k = (key[0], key[1].split(".")[0] + "." + f.attr); return [k] if k in self.fn else []
                r = self.lookup(v.id, key, extra)
                if r and r[0] == "module":
                    k = (r[1], f.attr); return [k] if k in self.fn else [(r[1], f.attr + ".__init__")] if k in self.cls else []
                if r and r[0] == "external":
                    return [("ext", r[1] + "." + f.attr)]
                if v.id in env:
                    c = env[v.id]
                    return [] if c in ("ext", "temp") else [(c[0], f"{c[1]}.{f.attr}")] if (c[0], f"{c[1]}.{f.attr}") in self.fn else []
            elif isinstance(v, ast.Call):
                c = self.cls_of(v, key, env, extra)
                if c == "ext":
                    return []
                if c:
                    k = (c[0], f"{c[1]}.{f.attr}"); return [k] if k in self.fn else []
            elif isinstance(v, ast.Attribute):
                base = self.target(v, key, env, extra)
                if base and base[0][0] == "ext":
                    return [("ext", base[0][1] + "." + f.attr)]
            if f.attr in GENERIC or f.attr.startswith("__"):
                return []
            made = getattr(self, "made", None)                              # unknown receiver: every class with this method that the package itself ever creates
            return sorted(t for t in self.methods.get(f.attr, ()) if made is None or (t[0], t[1].split(".")[0] + ".__init__") in made)
        return []

    def cls_of(self, call, key, env, extra=None):
        for t in self.target(call.func, key, env, extra):
            if t[0] == "ext":
                return "ext"
            if t[1].endswith(".__init__"):
                return (t[0], t[1][:-9])
            if t in self.ret:
                return self.ret[t]
        return None

    def env(self, body, key, extra=None) -> dict:
        e = {a.arg: PARAMS[a.arg] for a in (self.fn[key].args.args if key in self.fn else ()) if a.arg in PARAMS}
        for s in body:
            for n in ast.walk(s):
                if isinstance(n, ast.With):
                    for i in n.items:
                        if isinstance(i.optional_vars, ast.Name) and "tempfile." in _unparse(i.context_expr):
                            e[i.optional_vars.id] = "temp"
                if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and ("tempfile." in _unparse(n.value) or any(isinstance(x, ast.Name) and e.get(x.id) == "temp" for x in ast.walk(n.value))):
                    e[n.targets[0].id] = "temp"; continue
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    c = self.cls_of(n.value, key, e, extra)
                    if c:
                        e[n.targets[0].id] = c
        return e

    def own_effects(self, body, key, env, extra=None):
        eff = {}; refs = set(); skip = set()
        if key in self.fn:                                                  # `if create:` with create=False by default runs only for a caller that asks for it
            a = self.fn[key].args; names = [x.arg for x in a.kwonlyargs] + [x.arg for x in a.args[len(a.args) - len(a.defaults):]]; off = dict(zip(names, list(a.kw_defaults) + list(a.defaults)))
            if isinstance(off.get("create"), ast.Constant) and off["create"].value is False:
                skip.update(id(y) for x in ast.walk(self.fn[key]) if isinstance(x, ast.If) and isinstance(x.test, ast.Name) and x.test.id == "create" for b in x.body for y in ast.walk(b))
        for s in body:
            for n in ast.walk(s):
                if isinstance(n, ast.Call) and id(n) not in skip:
                    if any(k.arg == "create" and isinstance(k.value, ast.Constant) and k.value.value is True for k in n.keywords):
                        eff.setdefault("WRITES_LOCAL", f"{key[0]}.{key[1]}")
                    f = n.func; where = f"{key[0]}.{key[1]}"; temp = any(isinstance(x, ast.Name) and env.get(x.id) == "temp" for x in ast.walk(n))
                    tgt = self.target(f, key, env, extra); ext = next((t[1] for t in tgt if t[0] == "ext"), None)
                    if isinstance(f, ast.Attribute) and f.attr in WRITE_ATTR and not temp:
                        eff.setdefault("WRITES_LOCAL", where)
                    if ext:
                        a, _, b = ext.rpartition(".")
                        if (a, b) in WRITE_CALL and not temp:
                            eff.setdefault("WRITES_LOCAL", where)
                        if ext == "os.open" and not temp and any(x in _unparse(n) for x in ("O_CREAT", "O_WRONLY", "O_RDWR")):
                            eff.setdefault("WRITES_LOCAL", where)
                        if a == "subprocess" or ext in ("os.system", "os.execv", "os.execve", "os.posix_spawn", "os.fork"):
                            eff.setdefault("SUBPROCESS", where)
                        if any((a == x and (y is None or y == b)) or ext.startswith(x + ".") and y is None for x, y in NET):
                            eff.setdefault("NETWORK_CODE", where)
                    if isinstance(f, ast.Name) and f.id == "open" or ext in ("os.fdopen",):
                        mode = next((a.value for a in n.args[1:2] if isinstance(a, ast.Constant)), next((k.value.value for k in n.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)), "r"))
                        if isinstance(mode, str) and set(mode) & set("wax+") and not temp:
                            eff.setdefault("WRITES_LOCAL", where)
                    if isinstance(f, ast.Attribute) and f.attr == "_bytes":
                        eff.setdefault("DOWNLOAD", where)
                    if any(k.arg == "create" and isinstance(k.value, ast.Constant) and k.value.value is False for k in n.keywords):
                        skip.add(id(f))                                      # a store opened with create=False creates nothing
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith("attachment; filename"):
                    eff.setdefault("DOWNLOAD", f"{key[0]}.{key[1]}")
                if isinstance(n, (ast.Name, ast.Attribute)) and isinstance(getattr(n, "ctx", None), ast.Load) and id(n) not in skip:
                    refs.update(t for t in self.target(n, key, env, extra) if t[0] != "ext")
        return eff, refs

    def direct(self, key):
        if key not in self.memo:
            n = self.fn.get(key)
            self.memo[key] = ({}, set()) if n is None else self.own_effects(n.body, key, self.env(n.body, key))
        return self.memo[key]

    def reach(self, eff, refs) -> dict:
        eff = dict(eff); seen = set(); todo = sorted(refs)
        while todo:
            k = todo.pop(0)
            if k in seen:
                continue
            seen.add(k); e, r = self.direct(k)
            for a, b in e.items():
                eff.setdefault(a, b)
            todo.extend(sorted(x for x in r if x not in seen))
        eff["_functions"] = seen
        return eff


# ---------------------------------------------------------------- routes: the server's own comparisons with `path`, followed for one concrete path
class Routes:
    def __init__(self, code: Code):
        self.c = code; self.cls = next(k[1] for k, n in code.cls.items() if k[0] == "web" and any(isinstance(x, ast.FunctionDef) and x.name == "do_POST" for x in n.body))

    def const(self, node, key):
        """A literal value (strings, tuples, sums of tuples, names of module constants), else None."""
        try:
            return ast.literal_eval(node)
        except (ValueError, TypeError, SyntaxError):
            pass
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a, b = self.const(node.left, key), self.const(node.right, key); return None if a is None or b is None else a + b
        mod, nm = key[0], None
        if isinstance(node, ast.Name):
            nm = node.id
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            r = self.c.lookup(node.value.id, key); mod, nm = (r[1], node.attr) if r and r[0] == "module" else (None, None)
        if not nm or mod not in self.c.trees:
            return None
        if (mod, nm) not in self.c.consts:
            self.c.consts[mod, nm] = None
            for n in self.c.trees[mod].body:
                if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == nm for t in n.targets):
                    self.c.consts[mod, nm] = self.const(n.value, (mod, ""))
        return self.c.consts[mod, nm]

    @staticmethod
    def is_path(n):
        return isinstance(n, ast.Name) and n.id == "path"

    def truth(self, t, r, key):
        if isinstance(t, ast.BoolOp):
            vs = [self.truth(v, r, key) for v in t.values]
            if isinstance(t.op, ast.And):
                return False if False in vs else (True if all(v is True for v in vs) else None)
            return True if True in vs else (False if all(v is False for v in vs) else None)
        if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not):
            v = self.truth(t.operand, r, key); return None if v is None else not v
        if isinstance(t, ast.Compare) and len(t.ops) == 1 and self.is_path(t.left):
            v = self.const(t.comparators[0], key)
            if v is None:
                return None
            o = t.ops[0]
            return r == v if isinstance(o, ast.Eq) else r != v if isinstance(o, ast.NotEq) else r in v if isinstance(o, ast.In) else r not in v if isinstance(o, ast.NotIn) else None
        if isinstance(t, ast.Call) and isinstance(t.func, ast.Attribute) and self.is_path(t.func.value) and t.func.attr in ("startswith", "endswith") and t.args:
            v = self.const(t.args[0], key); return None if v is None else getattr(r, t.func.attr)(v)
        return None

    def found(self, key, seen=None) -> set:
        """Every path the function (and the functions it hands `path` to) compares with."""
        seen = set() if seen is None else seen
        if key in seen or key not in self.c.fn:
            return set()
        seen.add(key); out = set()
        for n in ast.walk(self.c.fn[key]):
            vals = []
            if isinstance(n, ast.Compare) and self.is_path(n.left):
                vals = [self.const(n.comparators[0], key)]
            elif isinstance(n, ast.Dict):
                vals = [self.const(k, key) for k in n.keys if k is not None]
            elif isinstance(n, ast.Call):
                if isinstance(n.func, ast.Attribute) and self.is_path(n.func.value) and n.func.attr == "startswith":
                    vals = [v + "*" for v in ([self.const(n.args[0], key)] if isinstance(self.const(n.args[0], key), str) else []) if v.endswith("/")]
                if any(self.is_path(a) for a in n.args):
                    for t in self.c.target(n.func, key, {}):
                        if t[0] != "ext":
                            out |= self.found(t, seen)
            for v in vals:
                out |= {x for x in ([v] if isinstance(v, str) else v or ()) if isinstance(x, str) and x.startswith("/") and " " not in x}
        return out

    def follow(self, stmts, r, key, extra, acc) -> bool:
        """Collect (key, extra, node) that run for path r; True when the code has certainly returned."""
        for s in stmts:
            if isinstance(s, (ast.Import, ast.ImportFrom)):
                extra.update(_direct_imports([s], self.c.mods)); continue
            if isinstance(s, ast.If):
                t = self.truth(s.test, r, key); acc.append((key, dict(extra), ast.Expr(s.test)))
                if t is None and "'bytes'" in _unparse(s.test):             # the page function may hand back a file: counted only if it does
                    acc.append((key, dict(extra), "bytes")); continue
                if t is not False:
                    done = self.follow(s.body, r, key, extra if t else dict(extra), acc)
                    if t and done:
                        return True
                if t is not True and self.follow(s.orelse, r, key, dict(extra), acc) and t is False:
                    return True
                continue
            if isinstance(s, ast.Try):
                done = self.follow(s.body, r, key, extra, acc); self.follow(s.finalbody, r, key, extra, acc)
                for h in s.handlers:
                    self.follow(h.body, r, key, dict(extra), acc)
                if done:
                    return True
                continue
            if isinstance(s, (ast.With, ast.For, ast.While)):
                for e in ([i.context_expr for i in s.items] if isinstance(s, ast.With) else [s.iter] if isinstance(s, ast.For) else [s.test]):
                    acc.append((key, dict(extra), ast.Expr(e)))
                if self.follow(s.body, r, key, extra, acc) and isinstance(s, ast.With):
                    return True
                continue
            try:
                fresh = ast.parse(ast.unparse(s)).body[0]
            except ValueError:                                                     # Python 3.10 (see _unparse): an independent copy instead
                fresh = copy.deepcopy(s)
            s2 = _Pick(self, r, key).visit(fresh)          # only the branch or table entry of this path
            acc.append((key, dict(extra), s2))
            for n in ast.walk(s2):
                if isinstance(n, ast.Call) and any(self.is_path(a) for a in n.args):
                    for t in self.c.target(n.func, key, {}, extra):
                        if t[0] != "ext" and t in self.c.fn and any(a.arg == "path" for a in self.c.fn[t].args.args):
                            self.follow(self.c.fn[t].body, r, t, {}, acc); n.func = ast.Name("_followed", ast.Load())
            if isinstance(s, (ast.Return, ast.Raise)):
                return True
        return False

    def effects(self, method: str, r: str) -> tuple:
        key = ("web", f"{self.cls}.do_{method}"); acc = []; p = r.replace("*", "x")
        self.follow(self.c.fn[key].body, p, key, {}, acc); eff, refs = {}, set(); envs = {}
        maybe = any(n == "bytes" for _, _, n in acc)
        for k, extra, node in acc:
            if node == "bytes":
                continue
            if k not in envs:
                envs[k] = self.c.env(self.c.fn[k].body, k, extra)
            e, f = self.c.own_effects([node], k, envs[k], extra)
            for a, b in e.items():
                eff.setdefault(a, b)
            refs |= f
        out = self.c.reach(eff, {x for x in refs if x[1].rpartition(".")[2] not in ("_send", "_q", "_host_ok", "_redirect", "_prep", "_bytes")})
        fs = out.pop("_functions")
        if maybe and any(isinstance(n, ast.Return) and isinstance(n.value, ast.Tuple) and n.value.elts and isinstance(n.value.elts[0], ast.Constant) and n.value.elts[0].value == "bytes" for f in fs if f in self.c.fn for n in ast.walk(self.c.fn[f])):
            out.setdefault("DOWNLOAD", "web.Handler._bytes")
        return out, sorted({x[0] for x in fs})

    def all(self) -> list:
        rows = []
        for method in ("GET", "POST"):
            for r in sorted(x for x in self.found(("web", f"{self.cls}.do_{method}")) if method == "GET" or not x.endswith("*")):
                eff, mods = self.effects(method, r); rows.append({"method": method, "route": r, "effects": {k: eff[k] for k in EFFECTS if k in eff}, "modules": mods})
        return rows


class _Pick(ast.NodeTransformer):
    def __init__(self, routes, r, key):
        self.x = (routes, r, key)

    def visit_IfExp(self, n):
        t = self.x[0].truth(n.test, self.x[1], self.x[2]); self.generic_visit(n)
        return n.body if t is True else n.orelse if t is False else n

    def visit_Dict(self, n):
        ks = [self.x[0].const(k, self.x[2]) if k is not None else None for k in n.keys]
        if any(isinstance(k, str) and k.startswith("/") for k in ks):
            keep = [i for i, k in enumerate(ks) if k == self.x[1] or not (isinstance(k, str) and k.startswith("/"))]
            n.keys = [n.keys[i] for i in keep]; n.values = [n.values[i] for i in keep]
        return self.generic_visit(n)


def derive(root: pathlib.Path = HERE) -> dict:
    src = sources(root); rows = Routes(Code(src)).all()
    return {"schema": SCHEMA, "source_digest": source_digest(src), "effects": list(EFFECTS), "routes": rows}


def stored(root: pathlib.Path = HERE) -> dict | None:
    p = root.joinpath(*STORED)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("schema") == SCHEMA else None
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    doc = derive()
    if "--write" in sys.argv:
        HERE.joinpath(*STORED).write_text(json.dumps(doc, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"routes": len(doc["routes"]), "source_digest": doc["source_digest"][:16], "written": "--write" in sys.argv}))
