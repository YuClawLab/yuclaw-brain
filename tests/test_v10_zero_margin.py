"""R03-10 reserve: numeric boundary around a displayed zero margin, through the real engine (FICTIONAL fixture of
tests/test_v10_changes.py). Independent arithmetic: P1 end = 100 + 50 − 40 − 10 − 5 = 95; P2 end = 95 + 60 − 80 − 10 − 5 − 40 = 20
(the lowest point). The engine compares at full precision with no tolerance (>=: margin ≥ 0; >: margin > 0); the display
rounds to 3 decimals but never shows a non-zero margin as zero, and never shows a zero as "-0.000"."""
import copy
import importlib.util
import pathlib

import pytest

from v9.delta import desk as K, stress as S, thesis as T

_s = importlib.util.spec_from_file_location("tc", pathlib.Path(__file__).with_name("test_v10_changes.py")); TC = importlib.util.module_from_spec(_s); _s.loader.exec_module(TC)


def _run(threshold, op=">="):
    c, sp = TC.case_spec("I1", principal_p2="40"); sp = copy.deepcopy(sp); sp["threshold"] = threshold; sp["operator"] = op
    sp.pop("spec_digest"); sp["spec_digest"] = T.spec_digest(sp)
    a = T.engine_assumptions(sp); return S.summary(sp, c, T.evaluate(sp, c, a), a)


@pytest.mark.parametrize("threshold,op,status,margin,shown_en,shown_fr", [
    ("20", ">=", T.HOLDS, "0", "0.000", "0,000"),                    # exactly at the threshold: holds under >=
    ("20", ">", T.FAILS, "0", "0.000", "0,000"),                     # ... and fails under the strict operator, same displayed zero
    ("20.0004", ">=", T.FAILS, "-0.0004", "-0.0004", "-0,0004"),    # a 0.0004 shortfall fails and is SHOWN as one (was "-0.000")
    ("19.9996", ">=", T.HOLDS, "0.0004", "0.0004", "0,0004"),
    ("20.0006", ">=", T.FAILS, "-0.0006", "-0.001", "-0,001"),       # ordinary rounding once the value is visible at 3 decimals
])
def test_zero_margin_boundary_engine_and_display(threshold, op, status, margin, shown_en, shown_fr):
    sm = _run(threshold, op)
    assert sm["status"] == status
    low = sm["min_any"]; assert low["id"] == "P2" and T.D(low["margin"]) == T.D(margin)
    assert K.num(low["margin"], "en") == shown_en and K.num(low["margin"], "fr") == shown_fr
