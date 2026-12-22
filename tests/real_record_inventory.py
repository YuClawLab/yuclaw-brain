"""R03-44 (worker ym, order §24): static inventory of test code that names the real desk/research (pytest-free).

A general allow-list rule replaces per-file exceptions: a test file may name the real desk/research ONLY inside a test that runs
under explicit authority and is skipped otherwise — an "opt-in REAL_RECORD_PROPERTY test": its skip decorator (pytest.mark.skipif /
unittest.skipUnless, written inline or through a module-level marker variable) both names YUCLAW_TESTS_PRIVATE_DATA and gives a reason
starting with "REAL_RECORD_PROPERTY". A module-level helper function referenced ONLY by such tests (never by other tests, fixtures or
module code) is part of them. Every other mention is an ordinary use (a test that would read or copy real records by default).
Static reading of the test sources only; nothing is imported or executed."""
from __future__ import annotations

import ast
import pathlib
import re

DESK_USE = re.compile(r"""(RUN|RT\.RUN|run)\s*/\s*["'](desk|research)|run/desk|run/research|industry_watch_inbox|CATALOG_v7""")
PROJECT_MARK = "yuclaw_test_archive"
OPT_IN_ENV = "YUCLAW_TESTS_PRIVATE_DATA"
REASON = "REAL_RECORD_PROPERTY"


def _is_marker_text(src: str) -> bool:
    return OPT_IN_ENV in src and REASON in src and ("skipif" in src or "skipUnless" in src or "skipIf" in src)


def scan_source(src: str) -> dict:
    """{"opt_in": [qualified function names], "other_lines": [line numbers of ordinary real-record mentions], "marker_names": [...]}.
    Files that never name the private project are reported empty (the DESK_USE pattern alone is not a real-record use)."""
    out = {"opt_in": [], "other_lines": [], "marker_names": []}
    if PROJECT_MARK not in src:
        return out
    tree = ast.parse(src); seg = lambda n: ast.get_source_segment(src, n) or ""
    allowed = []                                                          # (first line, last line) spans where a mention is allowed
    markers = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and _is_marker_text(seg(node.value)):
            markers |= {t.id for t in node.targets if isinstance(t, ast.Name)}; allowed.append((node.lineno, node.end_lineno))
    out["marker_names"] = sorted(markers)

    def opt_in(fn) -> bool:
        for d in fn.decorator_list:
            if _is_marker_text(seg(d)):
                return True
            base = d.func if isinstance(d, ast.Call) else d
            if isinstance(base, ast.Name) and base.id in markers:
                return True
        return False

    opt_classes = []

    def walk(nodes, prefix=""):
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if opt_in(n):
                    out["opt_in"].append(prefix + n.name)
                    allowed.append((min([n.lineno] + [d.lineno for d in n.decorator_list]), n.end_lineno))
            elif isinstance(n, ast.ClassDef):
                if opt_in(n):                                             # a class-level opt-in decorator covers every test in it
                    out["opt_in"] += [prefix + n.name + "." + m.name for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name.startswith("test")]
                    allowed.append((min([n.lineno] + [d.lineno for d in n.decorator_list]), n.end_lineno)); opt_classes.append(n)
                else:
                    walk(n.body, prefix + n.name + ".")
    walk(tree.body)
    opt_nodes = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in {q.split(".")[-1] for q in out["opt_in"]} and opt_in(n)] + opt_classes
    names_in = lambda n: {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}
    used_by_opt = set().union(*[names_in(n) for n in opt_nodes]) if opt_nodes else set()
    helpers = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not opt_in(n)]
    for h in helpers:
        others = set()
        for n in tree.body:
            if n is h or n in opt_nodes:
                continue
            if isinstance(n, ast.ClassDef):
                for m in n.body:
                    if m not in opt_nodes:
                        others |= names_in(m)
            else:
                others |= names_in(n)
        if h.name in used_by_opt and h.name not in others:
            out.setdefault("opt_in_helpers", []).append(h.name); allowed.append((h.lineno, h.end_lineno))
    for i, line in enumerate(src.splitlines(), 1):
        if DESK_USE.search(line) and not any(a <= i <= b for a, b in allowed):
            out["other_lines"].append(i)
    return out


def scan_file(path) -> dict:
    return scan_source(pathlib.Path(path).read_text(encoding="utf-8"))


def inventory(tests_dir, *, exclude=()) -> dict:
    """{file name: scan} for every tests/test_*.py that names the private project."""
    res = {}
    for f in sorted(pathlib.Path(tests_dir).glob("test_*.py")):
        if f.name in exclude:
            continue
        s = scan_file(f)
        if s["opt_in"] or s["other_lines"]:
            res[f.name] = s
    return res
