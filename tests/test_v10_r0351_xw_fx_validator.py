"""R03-51 xw P3: the separate validator of a filled Excel observation form (tools/r0351_wb_fx_validate.py) and the handoff tool's wheel
binding (tools/r0351_wb_fx_handoff.py). Synthetic, minimal bundles built here; no Excel, no build. The validator must reject: a wrong
wheel, edited expectations, a changed bundle file, missing fields, values that are not plain readings or contradict the returned file,
values on an action marked not performed, precision as displayed, and a performed action the checker never received. A consistent form
reads VALID_OBSERVATION, which is not a product pass. Worker check (Claude), developer evidence."""
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import r0351_wb_fx_handoff as H  # noqa: E402
import r0351_wb_fx_validate as V  # noqa: E402

sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
WHEEL = "a" * 64; TREE = "b" * 64; SPEC = b"specimen bytes (synthetic)"; RET = b"returned bytes (synthetic)"


def bundle(tmp: pathlib.Path):
    b = tmp / "bundle"; (b / "specimens").mkdir(parents=True)
    (b / "specimens" / "FX_EN.xlsx").write_bytes(SPEC)
    acts = [a for a in H.ACTIONS if a["id"] in ("FX-EN-RATE", "FX-EN-AMOUNT")]
    exp = {"binding": {"wheel_sha256": WHEEL}, "specimens": {"FX_EN.xlsx": {"sha256": sha(SPEC)}}, "actions": acts}
    (b / "EXPECTED.json").write_text(json.dumps(exp)); (b / "BUILD_IDENTITY.json").write_text(json.dumps({"wheel_sha256": WHEEL, "probe": {"v9_tree_sha256": TREE}}))
    files = sorted(p for p in b.rglob("*") if p.is_file())
    (b / "SHA256SUMS").write_text("".join(f"{sha(p.read_bytes())}  {p.relative_to(b).as_posix()}\n" for p in files))
    chk = {"bundle_binding": {"wheel_sha256": WHEEL}, "build_under_check": {"v9_tree_sha256": TREE},
           "results": [{"id": "FX-EN-RATE", "outcome": "AS_EXPECTED", "sha256": sha(RET), "workbook_cached": {"Result!B1": None, "FX!L11": None}},
                       {"id": "FX-EN-AMOUNT", "outcome": "AS_EXPECTED", "sha256": sha(RET), "workbook_cached": {"Result!B1": "0.5", "FX!L11": "5"}}]}
    (tmp / "check.json").write_text(json.dumps(chk))
    return b, sha((b / "EXPECTED.json").read_bytes())


def filled(amount_overrides=None, rate_performed=False):
    base = {"performed": True, "person": "SYNTHETIC VALIDATOR FIXTURE (not a person)", "date_utc": "2026-12-21T05:00Z", "mac_model": "x", "macos_version": "26.5.1", "excel_version": "16.x",
            "excel_build": "x", "region_format": "English (Canada)", "calculation_mode_before": "Automatic", "precision_as_displayed_checked": False, "protected_view_banner": False,
            "copy_sha256_before_opening": sha(SPEC), "first_display_result_b1_after_calculate": "-0.125", "typing_blocked_before_unprotect": False, "unprotect_needed": False,
            "result_b1_after_edit_before_calculate": "0.5", "result_b1_after_calculate_now": "0.5", "fx_l11_after_calculate_now": "5", "fx_l11_formula_bar": "=AMT_POO_OPS/1600",
            "saved_as": "FX-EN-AMOUNT.xlsx", "result_b1_after_reopen": "0.5", "fx_l11_after_reopen": "5", "returned_file_sha256": sha(RET), "notes": ""}
    base.update(amount_overrides or {})
    rate = {k: ("" if not isinstance(v, bool) else None) for k, v in base.items()}; rate["performed"] = False
    return {"binding": {"wheel_sha256": WHEEL}, "actions": [{"id": "FX-EN-RATE", "observation": rate}, {"id": "FX-EN-AMOUNT", "observation": base}]}


def run(tmp, form, wheel=WHEEL, exp_sha=None, b=None):
    b2, e = bundle(tmp) if b is None else (b, exp_sha)
    (tmp / "form.json").write_text(json.dumps(form))
    return V.validate(b2, tmp / "form.json", tmp / "check.json", wheel, exp_sha or e)


def test_consistent_form_is_valid_observation_only(tmp_path):
    v = run(tmp_path, filled())
    assert v["status"] == "VALID_OBSERVATION", v
    assert {r["id"]: r["status"] for r in v["actions"]} == {"FX-EN-RATE": "NOT_PERFORMED", "FX-EN-AMOUNT": "VALID_OBSERVATION"}
    assert "not a product pass" in v["meaning"]


def test_french_display_reading_accepted(tmp_path):
    v = run(tmp_path, filled({"result_b1_after_reopen": "0,5", "first_display_result_b1_after_calculate": "-0,125"}))
    assert v["status"] == "VALID_OBSERVATION", v


def test_rejections(tmp_path):
    cases = {
        "wrong wheel": (dict(), {"wheel": "c" * 64}),
        "missing field": ({"excel_version": ""}, {}),
        "copied wording": ({"result_b1_after_calculate_now": "0.5 as expected"}, {}),
        "contradicts the file": ({"result_b1_after_reopen": "-0.125"}, {}),
        "not a number": ({"fx_l11_after_reopen": "five"}, {}),
        "wrong returned hash": ({"returned_file_sha256": "d" * 64}, {}),
        "precision as displayed": ({"precision_as_displayed_checked": True}, {}),
        "edited expectations": (dict(), {"exp": "e" * 64}),
    }
    for name, (over, kw) in cases.items():
        t = tmp_path / name.replace(" ", "_"); t.mkdir()
        v = run(t, filled(over), wheel=kw.get("wheel", WHEEL), exp_sha=kw.get("exp"))
        assert v["status"] == "REJECTED", name


def test_not_performed_with_values_and_checker_mismatch(tmp_path):
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    f = filled(); f["actions"][0]["observation"]["result_b1_after_reopen"] = "-0.125"           # values on an action marked not performed
    assert run(tmp_path / "a", f)["status"] == "REJECTED"
    b, e = bundle(tmp_path / "b")
    chk = json.loads((tmp_path / "b" / "check.json").read_text()); chk["results"][1]["outcome"] = "NOT_RETURNED"
    (tmp_path / "b" / "check.json").write_text(json.dumps(chk))
    assert run(tmp_path / "b", filled(), b=b, exp_sha=e)["status"] == "REJECTED"


def test_changed_bundle_file_rejected(tmp_path):
    b, e = bundle(tmp_path)
    (b / "specimens" / "FX_EN.xlsx").write_bytes(b"changed")
    assert run(tmp_path, filled(), b=b, exp_sha=e)["status"] == "REJECTED"


def test_handoff_refuses_wrong_wheel_before_writing(tmp_path):
    w = tmp_path / "x.whl"; w.write_bytes(b"not the wheel"); out = tmp_path / "out"
    r = subprocess.run([sys.executable, "-B", str(ROOT / "tools" / "r0351_wb_fx_handoff.py"), "build", "--wheel", str(w), "--sha256", "0" * 64, "--python", sys.executable, str(out)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 3 and "WHEEL_SHA256_MISMATCH" in r.stdout and not out.exists()


def test_hand_expectations():
    from fractions import Fraction as Fr
    acts = {a["id"]: a for a in H.ACTIONS}
    assert acts["FX-EN-AMOUNT"]["expected_yuclaw"]["new_arithmetic"] == "0.5"
    assert acts["FX-EN-AMOUNT"]["expected_workbook_after_calculation"] == {"Result!B1": {"exact": "0.5"}, "FX!L11": {"exact": "5"}}
    b = acts["FX-EN-THRESHOLD-BELOW"]["expected_workbook_after_calculation"]["Result!B1"]
    assert Fr(b.get("exact", b.get("approx"))) == Fr(719999999, 100000) / 1600 + 2 - Fr(1, 2) - 6 == Fr(-1, 160000000)
    assert acts["FX-EN-THRESHOLD-EQUAL"]["expected_workbook_after_calculation"]["Result!B1"] == {"exact": "0"}
    assert [a["id"] for a in H.ACTIONS][:6] == ["FX-EN-RATE", "FX-FR-RATE", "FX-EN-UNIT", "FX-FR-CURRENCY", "FX-EN-AMOUNT", "FX-FR-AMOUNT"]
