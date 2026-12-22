"""R03-50 wb (NEXT.md step 3, second half): the FX-export native handoff tool (tools/r0350_wb_fx_handoff.py + r0350_wb_fx_check.py),
run here on the source checkout (SOURCE_CHECKOUT, not an installed build). The returns are SOFTWARE_STAND_IN files (openpyxl edits; a
cached formula result injected by XML edit) - never Excel. Worker check (Claude), developer evidence, not independent.

Independent expectations (Fraction, written here): 7000 CAD thousands / 1.6 CAD per USD = 4,375,000 USD = 4.375 USD millions;
400 EUR thousands / 0.8 EUR per USD = 0.5 USD millions; before: 4.375 + 2 - 0.5 - 6 = -0.125 (PAY short 0.125); the edited amount
8000 CAD thousands / 1.6 = 5 USD millions; after: 5 + 2 - 0.5 - 6 = 0.5 (PAY paid). The workbook's own Result!B1 after the edit reads the
protected converted value 4.375, so it stays -0.125."""
import hashlib
import json
import pathlib
import subprocess
import sys
from fractions import Fraction as Fr

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "r0350_wb_fx_handoff.py"


def _run(*args):
    r = subprocess.run([sys.executable, "-B", str(TOOL), *args, "--python", sys.executable, "--source-checkout", str(ROOT)], capture_output=True, text=True, timeout=900)
    return r


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    t = tmp_path_factory.mktemp("fxh"); b, s = t / "bundle", t / "standins"
    r = _run("build", str(b)); assert r.returncode == 0, r.stderr[-2000:]
    snap = {p.relative_to(b).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in b.rglob("*") if p.is_file()}
    r = _run("standins", str(b), str(s))
    return b, s, snap, r


def test_bundle_contents_and_hand_values(made):
    b, _s, _snap, _r = made
    names = {p.name for p in b.iterdir()}
    assert {"workspace", "specimens", "SOURCE_RECORDS.json", "EXPECTED.json", "PROCEDURE_EN.md", "PROCEDURE_FR.md", "RESULT_TEMPLATE.json", "r0350_wb_fx_check.py", "BUILD_IDENTITY.json", "SHA256SUMS"} <= names
    assert sorted(p.name for p in (b / "specimens").iterdir()) == ["FX_EN.xlsx", "FX_FR.xlsx"]
    exp = json.loads((b / "EXPECTED.json").read_text()); src = json.loads((b / "SOURCE_RECORDS.json").read_text())
    assert exp["build"]["mode"] == "SOURCE_CHECKOUT" and "FICTIONAL" in src["label"]
    conv = {c["item"]: c for c in src["engine_conversions"]}                                        # the build's own conversions vs hand values
    assert Fr(conv["ops"]["plan_amount"]) == Fr(7000 * 1000) / Fr(16, 10) / 10 ** 6 == Fr(35, 8)
    assert Fr(conv["RENT"]["plan_amount"]) == Fr(400 * 1000) / Fr(8, 10) / 10 ** 6 == Fr(1, 2)
    acts = {a["id"]: a for a in exp["actions"]}
    assert sorted(a["kind"] for a in exp["actions"]) == sorted(["CHANGED_RATE", "CHANGED_RATE", "CHANGED_UNIT", "CHANGED_CURRENCY", "CHANGED_EDITABLE_AMOUNT", "CHANGED_EDITABLE_AMOUNT"])
    for i in ("FX-EN-RATE", "FX-FR-RATE", "FX-EN-UNIT", "FX-FR-CURRENCY"):                          # refuse / refuse, naming the changed cell
        e = acts[i]["expected_yuclaw"]; assert (e["state"], e["first_code"], e["drafts_created"], e["named_cells"]) == ("REFUSED", "WB_FX_OR_CURRENCY_CHANGED", 0, [acts[i]["edit"]["cell"]])
    for i in ("FX-EN-AMOUNT", "FX-FR-AMOUNT"):                                                      # one proposed draft
        e = acts[i]["expected_yuclaw"]
        assert (e["state"], e["drafts_created"], e["drafts_after_repeat"], e["new_states"]["PAY"], e["old_states"]["PAY"]) == ("PREVIEW", 1, 1, "PAID", "SHORT_WHEN_DUE")
        assert Fr(e["new_arithmetic"]) == Fr(8000 * 1000) / Fr(16, 10) / 10 ** 6 + 2 - Fr(1, 2) - 6 == Fr(1, 2)
        assert Fr(e["old_unpaid_total"]) == 6 - (Fr(35, 8) + 2 - Fr(1, 2)) == Fr(1, 8)
        assert acts[i]["require_recalculation"] is True and Fr(acts[i]["expected_workbook_cache"]["Result!B1"]) == Fr(35, 8) + 2 - Fr(1, 2) - 6
    for line in (b / "SHA256SUMS").read_text().splitlines():
        h, n = line.split("  ", 1); assert hashlib.sha256((b / n).read_bytes()).hexdigest() == h, n


def test_result_template_keeps_excel_observation_separate_and_blank(made):
    t = json.loads((made[0] / "RESULT_TEMPLATE.json").read_text())
    assert t["status"] == "NOTHING_RUN" and len(t["actions"]) == 6
    for a in t["actions"]:
        assert a["status"] == "NOT_RUN" and a["checker_outcome"] is None
        assert all(v in ("", None) for v in a["excel_observation"].values()) and {"excel_version", "blocked_protected_cell", "result_b1_shown"} <= set(a["excel_observation"])


def test_procedures_en_fr(made):
    en = (made[0] / "PROCEDURE_EN.md").read_text(); fr = (made[0] / "PROCEDURE_FR.md").read_text()
    for i in ("FX-EN-RATE", "FX-EN-UNIT", "FX-EN-AMOUNT", "FX-FR-RATE", "FX-FR-CURRENCY", "FX-FR-AMOUNT"):
        assert f"returned/{i}.xlsx" in en and f"returned/{i}.xlsx" in fr
    assert "Calculate Now" in en and "Unprotect Sheet" in en and "Calculer maintenant" in fr and "-0,125" in fr
    assert " :" not in fr and " ;" not in fr and " :" in fr and "'" not in fr.replace("`", "")          # French typography (’ and no-break spaces)


def test_software_stand_ins_classify_as_planted(made):
    b, s, snap, r = made
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    v = json.loads((s / "STANDIN_VERDICT.json").read_text())
    assert v["label"].startswith("SOFTWARE_STAND_IN") and v["correct_all_as_expected"] and v["negative_as_planted"]
    assert set(v["correct"].values()) == {"AS_EXPECTED"}
    assert v["negative"] == {"FX-EN-RATE": "DIFFERENT", "FX-EN-UNIT": "NOT_RETURNED", "FX-EN-AMOUNT": "NOT_RECALCULATED", "FX-FR-RATE": "DIFFERENT", "FX-FR-CURRENCY": "DIFFERENT", "FX-FR-AMOUNT": "NOT_RECALCULATED"}
    for n in ("CHECK_correct.json", "CHECK_negative.json"):
        assert json.loads((s / n).read_text())["label"] == "SOFTWARE_STAND_IN"
    neg = {x["id"]: x for x in json.loads((s / "CHECK_negative.json").read_text())["results"]}
    assert neg["FX-FR-CURRENCY"]["got"]["named_cells"] == ["Inputs!E4"]                              # a unit change is told apart from a currency change
    good = {x["id"]: x for x in json.loads((s / "CHECK_correct.json").read_text())["results"]}
    assert good["FX-EN-AMOUNT"]["got"]["drafts_created"] == 1 and good["FX-EN-AMOUNT"]["got"]["drafts_after_repeat"] == 1
    assert good["FX-EN-RATE"]["got"]["workspace_files_changed"] == 0 and good["FX-EN-UNIT"]["got"]["workspace_files_changed"] == 0
    after = {p.relative_to(b).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in b.rglob("*") if p.is_file()}
    assert after == snap                                                                             # the checker never changes the bundle
