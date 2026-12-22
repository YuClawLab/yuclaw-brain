"""R03-11 W8: coverage and overlap uncertainty; the mandatory fixture stated by hand."""
import pathlib

import pytest

from v9.delta import coverage as CV, desk as K, notebook as N, notebook_view as NV, canada_view as CA
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g3 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g3 as YF


def test_mandatory_fixture_lower_bound_upper_and_withdrawal():
    r = CV.fixture_partial()["result"]; assert r["lower_bound"] == "15" and r["upper_bound"] == "95" and r["status"] == "BOUNDS_UNDER_DECLARED_ASSUMPTIONS" and r.get("value") is None
    assert CV.fixture_partial(constrained=False)["result"]["status"] == "NOT_DETERMINED" and CV.fixture_partial(constrained=False)["result"]["lower_bound"] is None


def test_exact_overlap_when_nothing_unobserved():
    a = {"weights": {"X": "60", "Y": "40"}, "unobserved": "0"}; b = {"weights": {"X": "30", "Z": "70"}, "unobserved": "0"}
    r = CV.overlap_bounds(a, b, assumptions={"same_basis_same_date": True, "long_only": True, "total_100": True, "observed_exact": True}); assert r["status"] == "EXACT_ON_DECLARED_MEASURE" and r["value"] == "30"
    assert CV.overlap_bounds(a, b, assumptions={"same_basis_same_date": False})["status"] == "NOT_DETERMINED"


_WS = {}


def _view(name="NB-1"):
    """R03-44 ym: a fictional fund catalog and two notebooks (tests/ym_fx_g3.coverage_desk) replace the real desk's NB-1 / NB-2:
    NB-1 = two complete physical funds on the same date (ZZEA, ZZEB); NB-2 = a swap-reference fund (ZZHX, the HXE stand-in) and a
    fund with a sponsor look-through table (ZZEC, the ENCC stand-in). Built once per test session in a temporary folder."""
    if "d" not in _WS:
        import tempfile
        _WS["tmp"] = tempfile.TemporaryDirectory(prefix="g3cov-"); _WS["d"], _ = YF.coverage_desk(_WS["tmp"].name)
    d = _WS["d"]; st = NV.store_for(d); cat = CA.catalog(d); nb = st.get(name); return d, nb, cat, N.build(nb, cat, N.conditions_from_desk(d.root, cat))


def test_real_decompositions_sum_and_bases_stay_apart():
    d, nb, cat, v = _view("NB-2"); deco = CV.decompose(v)
    assert all(abs(sum(float(x) for x in r["parts"].values()) - 100) < 1e-9 for r in deco)
    assert {(r["fund"], r["basis"]) for r in deco} == {("ZZHX", "SWAP_REFERENCE"), ("ZZEC", "ORDINARY_HOLDINGS"), ("ZZEC", "SPONSOR_LOOK_THROUGH")}
    a = CV.analyse(v, cat); p = a["pairs"][0]; assert p["status"] == "BOUND_OR_ABSTAIN" and p["bounded"]["status"] == "NOT_DETERMINED"        # different bases: not combinable
    assert any(n["request"] == "COLLATERAL_STATEMENT" and n["fund"] == "ZZHX" for n in a["next_source_requests"])


def test_complete_pair_reuses_declared_overlap():
    d, nb, cat, v = _view("NB-1"); a = CV.analyse(v, cat); assert a["pairs"] and all(p["status"] == "EXACT_ON_DECLARED_MEASURE" for p in a["pairs"])
    assert [p["value"] for p in a["pairs"]] == ["40"]                                                          # min(60, 25) + min(40, 15), by hand


def test_section_renders_in_both_languages():
    d, nb, cat, v = _view("NB-1")
    for lang, w_ in (("en", "not a fund return prediction"), ("fr", "rendement du fonds")):
        h = NV.render(d, nb, cat, "x", lang); assert w_ in h
