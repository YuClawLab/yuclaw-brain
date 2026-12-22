"""R03-42 lead: fixes for findings of the post-seal installed checks of the unsealed R03-42C_e5e9f269c192 (author tests, not independent).
R0342-LEAD-PY310-OPMAP: on Python 3.10 (the declared floor) building the operation map crashed: ast.unparse refuses an f-string whose
expression part holds an escaped character (new R03-42 page code has such f-strings). The /protection page reads the stored map, so pages
were not affected; `python -m v9.delta.opmap` and its tests were. Here 3.10's refusal is simulated on any interpreter. Fails on e5e9f269."""
import ast
import unittest
from unittest import mock

from v9.delta import opmap as OM

_REAL = ast.unparse


def _like_310(n):
    """Refuse as Python 3.10 does: any f-string expression part containing a string constant whose repr needs a backslash."""
    for j in ast.walk(n):
        if isinstance(j, ast.FormattedValue):
            for c in ast.walk(j.value):
                if isinstance(c, ast.Constant) and isinstance(c.value, str) and "\\" in repr(c.value):
                    raise ValueError("Unable to avoid backslash in f-string expression part")
    return _REAL(n)


class OpmapOnTheFloor(unittest.TestCase):
    def test_the_product_has_such_f_strings(self):                          # otherwise this test proves nothing
        hits = 0
        for text in OM.sources().values():
            for n in ast.walk(ast.parse(text)):
                if isinstance(n, ast.JoinedStr):
                    try:
                        _like_310(n)
                    except ValueError:
                        hits += 1
        self.assertGreater(hits, 0)

    def test_map_is_built_and_equals_the_stored_map_under_the_310_rule(self):
        with mock.patch.object(OM.ast, "unparse", _like_310):
            rows = OM.Routes(OM.Code(OM.sources())).all()
        st = OM.stored()
        self.assertEqual([(r["method"], r["route"], r["effects"]) for r in rows], [(r["method"], r["route"], r["effects"]) for r in st["routes"]])

    def test_fallback_keeps_what_the_callers_look_for(self):
        n = ast.parse("x = tempfile.mkdtemp(prefix='a')").body[0].value
        with mock.patch.object(OM.ast, "unparse", side_effect=ValueError("x")):
            self.assertIn("tempfile.mkdtemp", OM._unparse(n))


if __name__ == "__main__":
    unittest.main()
