"""R03-51 xv (worker, Claude; developer evidence, not independent): INSTALLED-mode behaviour coverage for the four R03-50 FX-handoff tests
(MASTER §07 C3 step 4). tests/test_v10_r0350_wb_fx_handoff.py runs the tool with --source-checkout ROOT by design; in the installed-package
run (R03-50 D2) its test root holds no package, so the four cases ended INSTALLED_FAILURE (ModuleNotFoundError). Those four stay as they are
(checkout tests, and their old installed failures stay in the record). This module runs the SAME tool in INSTALLED mode (`PY -I`, no
PYTHONPATH) with the interpreter of the installed build that this test process imports, and checks the same hand values (Fraction).

Mode: when v9 is imported from inside this checkout there is no installed build to exercise, so every case here SKIPS with the reason
NOT_AN_INSTALLED_RUN (an unexecuted test stays unexecuted; it is not counted as a pass). The returns are SOFTWARE_STAND_IN files, never Excel."""
import hashlib
import json
import pathlib
import subprocess
import sys
from fractions import Fraction as Fr

import pytest

import v9

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "r0350_wb_fx_handoff.py"
try:
    import test_v10_r0350_wb_fx_handoff as ORIG
except ImportError:                                                     # imported as tests.<module>
    from tests import test_v10_r0350_wb_fx_handoff as ORIG


def installed_python():
    """(python, site) of the installed build this process imports, or (None, reason). The candidate interpreter is the venv's own python
    (`<venv>/bin/python` above `<venv>/lib/pythonX.Y/site-packages/v9`), and it must import that same v9 under -I (no PYTHONPATH)."""
    v9_dir = pathlib.Path(v9.__file__).resolve().parent
    if ROOT == v9_dir.parent or ROOT in v9_dir.parents:
        return None, "NOT_AN_INSTALLED_RUN: v9 is imported from this checkout"
    site = v9_dir.parent
    if site.name != "site-packages" or site.parent.parent.name != "lib":
        return None, f"NOT_A_VENV_SITE: {site.name}"
    py = site.parents[2] / "bin" / "python"
    if not py.exists():
        return None, "NO_VENV_PYTHON"
    r = subprocess.run([str(py), "-I", "-B", "-c", "import v9, pathlib; print(pathlib.Path(v9.__file__).resolve().parent)"], capture_output=True, text=True, timeout=120, cwd="/")
    if r.returncode != 0 or pathlib.Path(r.stdout.strip()) != v9_dir:
        return None, "VENV_PYTHON_IMPORTS_ANOTHER_V9"
    return str(py), str(site)


PY, WHY = installed_python()
pytestmark = pytest.mark.skipif(PY is None, reason=str(WHY))


def _run(*args):
    return subprocess.run([sys.executable, "-B", str(TOOL), *args, "--python", PY], capture_output=True, text=True, timeout=900, cwd="/")


@pytest.fixture(scope="module")
def made_installed(tmp_path_factory):
    t = tmp_path_factory.mktemp("fxi"); b, s = t / "bundle", t / "standins"
    r = _run("build", str(b)); assert r.returncode == 0, r.stderr[-2000:]
    snap = {p.relative_to(b).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in b.rglob("*") if p.is_file()}
    r2 = _run("standins", str(b), str(s))
    return b, s, snap, r2


def test_installed_bundle_contents_and_hand_values(made_installed):
    b = made_installed[0]
    names = {p.name for p in b.iterdir()}                                                            # R03-52 xv: one-to-one with the original (A1, A2)
    assert {"workspace", "specimens", "SOURCE_RECORDS.json", "EXPECTED.json", "PROCEDURE_EN.md", "PROCEDURE_FR.md", "RESULT_TEMPLATE.json", "r0350_wb_fx_check.py", "BUILD_IDENTITY.json", "SHA256SUMS"} <= names
    assert sorted(p.name for p in (b / "specimens").iterdir()) == ["FX_EN.xlsx", "FX_FR.xlsx"]
    exp = json.loads((b / "EXPECTED.json").read_text()); src = json.loads((b / "SOURCE_RECORDS.json").read_text())
    assert exp["build"]["mode"] == "INSTALLED" and "FICTIONAL" in src["label"]                      # the installed build, not a checkout (A3 with the mode inverted)
    ident = json.loads((b / "BUILD_IDENTITY.json").read_text())
    assert ident.get("mode") == "INSTALLED" and ident.get("python") == PY
    conv = {c["item"]: c for c in src["engine_conversions"]}
    assert Fr(conv["ops"]["plan_amount"]) == Fr(7000 * 1000) / Fr(16, 10) / 10 ** 6 == Fr(35, 8)  # 7,000 CAD thousands / 1.6 = 4.375 USD millions
    assert Fr(conv["RENT"]["plan_amount"]) == Fr(400 * 1000) / Fr(8, 10) / 10 ** 6 == Fr(1, 2)
    acts = {a["id"]: a for a in exp["actions"]}
    assert sorted(a["kind"] for a in exp["actions"]) == sorted(["CHANGED_RATE", "CHANGED_RATE", "CHANGED_UNIT", "CHANGED_CURRENCY", "CHANGED_EDITABLE_AMOUNT", "CHANGED_EDITABLE_AMOUNT"])
    for i in ("FX-EN-RATE", "FX-FR-RATE", "FX-EN-UNIT", "FX-FR-CURRENCY"):
        e = acts[i]["expected_yuclaw"]; assert (e["state"], e["first_code"], e["drafts_created"], e["named_cells"]) == ("REFUSED", "WB_FX_OR_CURRENCY_CHANGED", 0, [acts[i]["edit"]["cell"]])
    for i in ("FX-EN-AMOUNT", "FX-FR-AMOUNT"):
        e = acts[i]["expected_yuclaw"]
        assert (e["state"], e["drafts_created"], e["drafts_after_repeat"], e["new_states"]["PAY"], e["old_states"]["PAY"]) == ("PREVIEW", 1, 1, "PAID", "SHORT_WHEN_DUE")
        assert Fr(e["new_arithmetic"]) == Fr(8000 * 1000) / Fr(16, 10) / 10 ** 6 + 2 - Fr(1, 2) - 6 == Fr(1, 2)
        assert Fr(e["old_unpaid_total"]) == 6 - (Fr(35, 8) + 2 - Fr(1, 2)) == Fr(1, 8)
        assert acts[i]["require_recalculation"] is True and Fr(acts[i]["expected_workbook_cache"]["Result!B1"]) == Fr(35, 8) + 2 - Fr(1, 2) - 6
    for line in (b / "SHA256SUMS").read_text().splitlines():
        h, n = line.split("  ", 1); assert hashlib.sha256((b / n).read_bytes()).hexdigest() == h, n


def test_installed_result_template_keeps_excel_observation_separate_and_blank(made_installed):
    ORIG.test_result_template_keeps_excel_observation_separate_and_blank(made_installed)


def test_installed_procedures_en_fr(made_installed):
    ORIG.test_procedures_en_fr(made_installed)


def test_installed_software_stand_ins_classify_as_planted(made_installed):
    ORIG.test_software_stand_ins_classify_as_planted(made_installed)
