"""R03-18 Stage R repairs (F01-F04), each test exercising the changed boundary:
F01 the practice desk home renders (the desk's own label table carries every pool the practice desk declares);
F02 /question/rebase with a version int() cannot read is a typed refusal shown as a readable page, valid rebasing unchanged;
F03 the root fund's own UNKNOWN/OTHER remainder is reported as unresolved, once, beside the nested remainder (15/55/30/85 fixture);
F04 every packaged module compiles on the declared floor interpreter when one is installed (requires-python >= 3.10)."""
import pathlib
import shutil
import subprocess
from decimal import Decimal as D

import re

import pytest

from v9.delta import authoring as A, desk as K, etf_view as EV, etfrel as ER, practice as PR, question_view as QV
from v9.delta.contracts import DeltaRefusal
from tests.test_v10_authoring import d  # noqa: F401  (fixture: a desk with saved question drafts and later cases; R03-44 ym: the synthetic ZZQN desk, tests/ym_fx_g2.py)
from tests.test_v10_authoring import QN

ROOT = pathlib.Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- F01
@pytest.fixture(scope="module")
def practice_desk(tmp_path_factory):
    ws = tmp_path_factory.mktemp("r0318_practice") / "ws"
    PR.init(ws)
    return K.Desk(ws / "desk")


@pytest.mark.parametrize("lang,label", [("en", "Practice (fictional)"), ("fr", "Exercice (fictif)")])
def test_f01_practice_desk_home_renders_with_its_pool_label(practice_desk, lang, label):
    assert list(practice_desk.meta["pools"]) == ["practice"]
    h = K.v_desk(practice_desk, lang, {}).decode()
    assert f'<option value="practice">{label}</option>' in h          # the practice marker is shown, not removed
    # complete page: companies and the filter form. R03-52 xv: since XP-GETFORM-PRG-01 the desk filter form is a read-only PRG form —
    # it POSTs to /form/view with the hidden destination to=/desk (typed values kept server-side) instead of GET action="/desk".
    assert "ZZNR" in h and "ZZCP" in h
    assert re.search(r'<form method="post" action="[^"]*/form/view[^"]*" class="noprint" role="search"><input type="hidden" name="csrf" value="[^"]*">'
                     r'<input type="hidden" name="to" value="/desk">', h), "desk filter form (POST /form/view, to=/desk) missing"
    assert 'action="/desk"' not in h


def test_f01_every_declared_pool_has_a_label_in_both_languages(practice_desk):
    for pool in practice_desk.meta["pools"]:
        assert K.t(pool, "en") and K.t(pool, "fr") and K.t(pool, "en") != K.t(pool, "fr")
    assert K.t("packet", "en") == "Review packet" and K.t("packet", "fr") == "Dossier de revue"   # ordinary labels unchanged


# ---------------------------------------------------------------- F02
@pytest.mark.parametrize("v", ["", "abc", "1.5", None, "1e3"])
def test_f02_unreadable_version_is_a_typed_refusal(d, v):  # noqa: F811
    with pytest.raises(DeltaRefusal) as ei:
        A.rebase_preview(d, "anything", v, "x" * 64)
    assert ei.value.code == "QUESTION_REBASE_VERSION"
    with pytest.raises(DeltaRefusal) as ei:
        A.rebase_save(d, "anything", v, "x" * 64)
    assert ei.value.code == "QUESTION_REBASE_VERSION"


def test_f02_existing_contract_for_readable_versions_is_unchanged(d):  # noqa: F811
    with pytest.raises(DeltaRefusal) as ei:
        A.rebase_preview(d, "no-such-thesis", "1", "x" * 64)
    assert ei.value.code == "THESIS"                                     # existence is still decided by the store


@pytest.mark.parametrize("lang,text", [("en", "does not name a saved draft version"), ("fr", "ne désigne pas une version enregistrée")])
def test_f02_view_shows_a_readable_message_not_a_traceback(d, lang, text):  # noqa: F811
    for q in ({}, {"tid": ["T"], "v": [""]}, {"tid": ["T"], "v": ["abc"]}):
        h = QV.v_rebase(d, lang, q).decode()
        assert text in h and 'role="alert"' in h and "Traceback" not in h and "invalid literal" not in h


def test_f02_valid_rebase_still_previews_and_saves(d):  # noqa: F811
    el = A.eligibility(d, QN, None); first, last = el["eligible"][0], el["eligible"][-1]
    t0 = first["theses"][-1]; sg = A.singles(A.TV.store_for(d).case(first["digest"]))
    f = {"company": QN, "cutoff": first["cutoff"], "case": first["digest"], "base": f'{t0["tid"]}.v{t0["version"]}', "tpl": "FLOOR", "from": sg[0], "through": sg[-1], "op": ">=", "thr": "0"}
    r1 = A.save(d, QN, f)
    for v in (1, "1"):
        assert A.rebase_preview(d, r1["tid"], v, last["digest"])["new_case"]["digest"] == last["digest"]
    h = QV.v_rebase(d, "en", {"tid": [r1["tid"]], "v": ["1"], "to": [last["digest"]], "company": [QN]}).decode()
    assert "does not name a saved draft version" not in h
    assert A.rebase_save(d, r1["tid"], "1", last["digest"])["version"] == 2


# ---------------------------------------------------------------- F03
IDN = {"exchange": "TSX (fictional)", "share_class": "common units", "trading_currency": "CAD"}
SRC = {"doc_sha256": "f" * 64, "bytes_verified": True, "publication": {"date": "2027-01-05", "calendar": "UTC_END_OF_DAY"}}


def _snap(fund, pos):
    return {"schema": ER.SCHEMA, "fund": fund, "as_of": "2026-12-31", "weight_basis": "NAV", "identity": IDN, "coverage": "COMPLETE", "positions": pos, "source": SRC, "fictional": True}


def _d(i, w): return {"type": "DIRECT_EQUITY", "issuer": i, "weight": w}
def _h(f, w): return {"type": "HELD_FUND", "fund": f, "weight": w}
def _u(w, t="UNKNOWN"): return {"type": t, "weight": w}


def _view(parent, child=None, issuer="X"):
    s = {"P3": _snap("P3", parent)}
    if child is not None:
        s["C"] = _snap("C", child)
    return ER.look_through(s, "P3", issuer)


def test_f03_root_and_child_unknown_reported_once_each_15_55_30_85():
    v = _view([_d("X", "0.05"), _h("C", "0.40"), _u("0.55")], [_d("X", "0.25"), _u("0.75")])
    assert D(v["gross_long_known"]) == D("0.15")
    assert D(v["unresolved_total"]) == D("0.85")                                     # behavioural check first (field existed before the repair)
    assert sorted((tuple(u["at"]), u["why"][0], D(u["weight"])) for u in v["unresolved"]) == [(("P3",), "ROOT_POSITION_NOT_IDENTIFIED", D("0.55")), (("P3", "C"), "CHILD_POSITION_NOT_IDENTIFIED", D("0.30"))]
    assert v["net_exposure"] is None and "not a bound" in v["statement"]          # no complete-exposure claim
    assert D(v["unresolved_root_total"]) == D("0.55") and D(v["unresolved_nested_total"]) == D("0.30")


def test_f03_root_only_unknown():
    v = _view([_d("X", "0.05"), _h("C", "0.40"), _u("0.55")], [_d("X", "0.25"), _d("Y", "0.75")])
    assert D(v["unresolved_total"]) == D("0.55") and [u["why"] for u in v["unresolved"]] == [["ROOT_POSITION_NOT_IDENTIFIED"]]
    assert (D(v["unresolved_root_total"]), D(v["unresolved_nested_total"])) == (D("0.55"), D(0))


def test_f03_disclosed_root_with_unknown_child_is_unchanged():
    v = _view([_d("X", "0.05"), _h("C", "0.40"), _d("Y", "0.55")], [_d("X", "0.25"), _u("0.75")])
    assert D(v["unresolved_total"]) == D("0.30") and [u["why"] for u in v["unresolved"]] == [["CHILD_POSITION_NOT_IDENTIFIED"]]   # unchanged by the repair
    assert (D(v.get("unresolved_root_total", "0")), D(v.get("unresolved_nested_total", v["unresolved_total"]))) == (D(0), D("0.30"))


def test_f03_fully_disclosed_layers_have_nothing_unresolved_and_account_exactly():
    root = [_d("X", "0.05"), _h("C", "0.40"), _d("Y", "0.30"), {"type": "CASH", "weight": "0.25"}]; child = [_d("X", "0.25"), _d("Z", "0.75")]
    v = _view(root, child)
    assert v["unresolved"] == [] and D(v["unresolved_total"]) == 0
    known_other = D("0.30") + D("0.25") + D("0.40") * D("0.75")                     # Y + cash at the root, Z through the child
    assert D(v["gross_long_known"]) + known_other + D(v["unresolved_total"]) == D(1)


def test_f03_known_other_company_is_not_unknown_but_root_other_is():
    v = _view([_d("X", "0.05"), _d("Y", "0.50"), _u("0.45", "OTHER")])
    assert D(v["unresolved_total"]) == D("0.45") and D(v["gross_long_known"]) == D("0.05")    # Y (a known company) is never counted as unknown
    assert D(v["gross_long_known"]) + D("0.50") + D(v["unresolved_total"]) == D(1)


def test_f03_existing_states_preserved():
    w = ER.look_through(ER.fixture("F12_wrong_date"), "PARENT", "Q"); assert any(x.startswith("HOLDINGS_DATE_DIFFERS") for u in w["unresolved"] for x in u["why"])
    s = ER.look_through(ER.fixture("F12_swap_child"), "PARENT", "Q"); assert [g["kind"] for g in s["structural_gaps"]] == ["SWAP_BASED_CHILD"]
    o = ER.look_through(ER.fixture("F12"), "OPT", "Q"); assert o["overlays"] and D(o["gross_long_known"]) == D("0.20")
    c = ER.look_through(ER.fixture("cycle"), "A", "Q"); assert c["cycles"]
    base = ER.look_through(ER.fixture("F12"), "PARENT", "Q")                           # no root UNKNOWN: identical list as before the repair
    assert [u["why"] for u in base["unresolved"]] == [["CHILD_POSITION_NOT_IDENTIFIED"]] and D(base.get("unresolved_root_total", "0")) == 0


@pytest.mark.parametrize("lang,words", [("en", ("this fund's own other positions are not identified", "Not attributed from these documents")),
                                        ("fr", ("les autres positions de ce fonds ne sont pas identifiées", "Non attribué d’après ces documents"))])
def test_f03_served_view_lists_the_root_layer_and_the_split_total(lang, words):
    v = _view([_d("X", "0.05"), _h("C", "0.40"), _u("0.55")], [_d("X", "0.25"), _u("0.75")])
    h = EV.view_html(lang, v)
    assert 'data-unresolved-w="0.55"' in h and 'data-unresolved-w="0.3000"' in h
    assert 'data-unresolved-total="0.85' in h and 'data-unresolved-root="0.55"' in h and 'data-unresolved-nested="0.30' in h
    for w_ in words:
        assert K.esc(w_) in h


# ---------------------------------------------------------------- F04
def _packaged_modules():
    """R03-52 xv: the modules of the IMPORTED product, located beside the imported v9 - the checkout's package folders in the developer
    suite (sdk/yuclaw_py there), the installed site-packages copies in the installed suite (an installed run's test root holds no package;
    R03-51 counted 17 support files). Never another copy found elsewhere on sys.path (the user site holds an unrelated yuclaw_py 3.0.0)."""
    import v9
    root = pathlib.Path(v9.__file__).resolve().parents[1]
    dirs = [root / d_ for d_ in ("v3", "v4", "v8", "v9", "tools")] + [d_ for d_ in (root / "yuclaw_py", root / "sdk" / "yuclaw_py") if d_.is_dir()]
    return sorted(str(p) for d in dirs for p in d.rglob("*.py"))


def test_f04_every_packaged_module_compiles_on_the_declared_floor():
    py = shutil.which("python3.10")
    if not py:
        pytest.skip("no python3.10 interpreter on this host (declared floor not checkable here)")
    files = _packaged_modules()
    r = subprocess.run([py, "-I", "-c", "import sys\nbad=[]\nfor f in sys.argv[1:]:\n    try: compile(open(f,'rb').read(), f, 'exec', dont_inherit=True)\n    except SyntaxError as e: bad.append(f'{f}:{e.lineno}')\nprint('\\n'.join(bad)); sys.exit(1 if bad else 0)", *files],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:]
    assert len(files) > 300
