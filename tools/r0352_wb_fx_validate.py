"""R03-52 xw (worker, Claude; developer evidence, not independent): validator of a FILLED R03-52 FX Excel observation form. Standard
library only; it imports no build and runs with any python 3.10+. It never fills, completes or corrects a form.

Inputs: the bundle, the filled form, the checker's result for the returned files, and TWO values taken from trusted records OUTSIDE the
bundle: the wheel sha256 and the sha256 of EXPECTED.json as recorded when the bundle was built.
Rejects (per action, with reasons; the overall status is never better than its worst action):
  WRONG_BUILD          the form, the bundle or the checker result names another wheel or build
  EXPECTED_EDITED      EXPECTED.json (or any bundle file in SHA256SUMS) differs from the trusted digests
  MISSING_FIELDS       a performed action lacks a required field (person, date, versions, calculation mode, protection, values, hash ...)
  COPIED_OR_INFERRED   an observed value is not a plain reading (words such as expected/should/same/assume/N/A), or contradicts the returned
                       file the checker read (sha256 or the cached Result!B1 / FX!L11 the file stores), or a NOT-performed action carries values
  PRECISION_AS_DISPLAYED  the person recorded "Set precision as displayed" on (the observation cannot stand)
  MISSING_CALCULATION  a recalculation action without calculate_now_pressed = true, or whose returned file the checker reads NOT_RECALCULATED
  CHECKER_MISMATCH     the action is marked performed but the checker says NOT_RETURNED, DUPLICATE or WRONG_BUILD
R03-52: the form records os, os_version, ui_language, region_format, excel_version, excel_build, calculation mode and Calculate Now; the
checker's automated fields stay in the checker's file and are never part of the form. Each action also reports the checker's outcome
(product_outcome) separately from the observation status: VALID_OBSERVATION with product_outcome DIFFERENT means "the person recorded
faithfully a result that is not the expected one".
Status words: VALID_OBSERVATION (the form is internally consistent with the returned file; it is NOT a pass of the product and NOT an
acceptance), NOT_PERFORMED, REJECTED.

usage: python3 r0352_wb_fx_validate.py BUNDLE_DIR FILLED_FORM.json CHECK_RESULT.json --wheel-sha256 HEX --expected-sha256 HEX [OUT.json]"""
import hashlib
import json
import pathlib
import re
import sys
from fractions import Fraction as F

sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
COMMON = ("person", "date_utc", "os", "os_version", "ui_language", "excel_version", "excel_build", "region_format", "calculation_mode_before", "copy_sha256_before_opening",
          "first_display_result_b1_after_calculate", "result_b1_after_calculate_now", "saved_as", "result_b1_after_reopen", "returned_file_sha256")
BOOLS = ("precision_as_displayed_checked", "calculate_now_pressed", "typing_blocked_before_unprotect", "unprotect_needed")
AMOUNT = ("result_b1_after_edit_before_calculate", "fx_l11_after_calculate_now", "fx_l11_formula_bar", "fx_l11_after_reopen")
SUSPECT = re.compile(r"(?i)\b(expected|should|same as|assum|presum|probably|n/?a|see above|as before|ditto|copied|inferred|tbd|unknown)\b")
NUMERIC = ("first_display_result_b1_after_calculate", "result_b1_after_edit_before_calculate", "result_b1_after_calculate_now", "fx_l11_after_calculate_now",
           "result_b1_after_reopen", "fx_l11_after_reopen")


def _num(s: str):
    """A number as displayed in either region format (1,234.5 / 1 234,5 / -0,125 / -6,25E-09); None if it is not one."""
    t = re.sub(r"[ \u00a0\u202f]", "", (s or "").strip()).replace("\u2212", "-")
    if "," in t and "." not in t:
        t = t.replace(",", ".")                                                  # a French decimal comma
    elif "," in t:
        t = t.replace(",", "")                                                   # English grouping
    if not re.fullmatch(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?", t):
        return None
    return F(t)


def validate(bundle, form_path, check_path, wheel_sha, expected_sha) -> dict:
    bundle = pathlib.Path(bundle); form = json.loads(pathlib.Path(form_path).read_text()); chk = json.loads(pathlib.Path(check_path).read_text())
    exp_bytes = (bundle / "EXPECTED.json").read_bytes(); exp = json.loads(exp_bytes); ident = json.loads((bundle / "BUILD_IDENTITY.json").read_text())
    glob = []
    if sha(exp_bytes) != expected_sha.lower():
        glob.append("EXPECTED_EDITED: EXPECTED.json does not match the trusted digest")
    for line in (bundle / "SHA256SUMS").read_text().splitlines():
        h, _, rel = line.partition("  ")
        p = bundle / rel
        if not p.is_file() or sha(p.read_bytes()) != h:
            glob.append(f"EXPECTED_EDITED: bundle file {rel} differs from SHA256SUMS")
    for who, w in (("form", (form.get("binding") or {}).get("wheel_sha256")), ("bundle", ident.get("wheel_sha256")), ("expected", exp["binding"]["wheel_sha256"]),
                   ("checker", (chk.get("bundle_binding") or {}).get("wheel_sha256"))):
        if (w or "").lower() != wheel_sha.lower():
            glob.append(f"WRONG_BUILD: the {who} names wheel {w}, not {wheel_sha}")
    if chk.get("build_under_check", {}).get("v9_tree_sha256") != ident["probe"]["v9_tree_sha256"]:
        glob.append("WRONG_BUILD: the checker ran on another build")
    acts = {a["id"]: a for a in exp["actions"]}; res = {r["id"]: r for r in chk.get("results", [])}; rows = []
    seen = [x.get("id") for x in form.get("actions", [])]
    if sorted(seen) != sorted(acts):
        glob.append(f"MISSING_FIELDS: the form's actions {sorted(seen)} are not the bundle's {sorted(acts)}")
    for x in form.get("actions", []):
        a = acts.get(x.get("id")); o = x.get("observation") or {}; why = []
        if a is None:
            rows.append({"id": x.get("id"), "status": "REJECTED", "reasons": ["unknown action id"]}); continue
        r = res.get(a["id"], {})
        if o.get("performed") is not True:
            filled = [k for k, v in o.items() if k != "performed" and v not in ("", None)]
            if filled:
                why.append(f"COPIED_OR_INFERRED: not performed but carries {filled[:5]}")
            rows.append({"id": a["id"], "status": "REJECTED" if why else "NOT_PERFORMED", "reasons": why, "product_outcome": r.get("outcome")}); continue
        need = COMMON + (AMOUNT if a["require_recalculation"] else ())
        miss = [k for k in need if not str(o.get(k) or "").strip()] + [k for k in BOOLS if o.get(k) not in (True, False)]
        if miss:
            why.append(f"MISSING_FIELDS: {miss}")
        if o.get("precision_as_displayed_checked") is True:
            why.append("PRECISION_AS_DISPLAYED: the observation was made with precision as displayed on")
        if a["require_recalculation"] and o.get("calculate_now_pressed") is False:
            why.append("MISSING_CALCULATION: Calculate Now was not pressed")
        if a["require_recalculation"] and r.get("outcome") == "NOT_RECALCULATED":
            why.append("MISSING_CALCULATION: the returned file holds no calculated result")
        for k, v in o.items():
            if isinstance(v, str) and k not in ("notes", "person", "saved_as") and SUSPECT.search(v):
                why.append(f"COPIED_OR_INFERRED: {k} = {v!r} is not a plain reading")
        if r.get("outcome") in (None, "NOT_RETURNED", "DUPLICATE", "WRONG_BUILD"):
            why.append(f"CHECKER_MISMATCH: performed, but the checker reports {r.get('outcome')}")
        else:
            if (o.get("returned_file_sha256") or "").lower() != r.get("sha256"):
                why.append("COPIED_OR_INFERRED: returned_file_sha256 is not the hash of the returned file")
            spec_sha = exp["specimens"][a["specimen"]]["sha256"]
            if o.get("copy_sha256_before_opening") and o["copy_sha256_before_opening"].lower() != spec_sha:
                why.append("COPIED_OR_INFERRED: copy_sha256_before_opening is not the specimen's hash")
            wc = r.get("workbook_cached") or {}
            for k, ref in (("result_b1_after_reopen", "Result!B1"), ("fx_l11_after_reopen", "FX!L11")):
                if k in need and o.get(k):
                    seen_v, file_v = _num(o[k]), wc.get(ref)
                    if seen_v is None:
                        why.append(f"COPIED_OR_INFERRED: {k} = {o[k]!r} is not a number as displayed")
                    elif file_v is None:
                        why.append(f"COPIED_OR_INFERRED: {k} reports {o[k]!r} but the returned file stores no calculated {ref}")
                    elif abs(seen_v - F(str(file_v))) > F(1, 10 ** 9) * max(1, abs(seen_v)):
                        why.append(f"COPIED_OR_INFERRED: {k} = {o[k]!r} but the returned file stores {file_v}")
            for k in NUMERIC:
                if k in need and o.get(k) and _num(o[k]) is None:
                    why.append(f"COPIED_OR_INFERRED: {k} = {o[k]!r} is not a number as displayed")
        rows.append({"id": a["id"], "status": "REJECTED" if why else "VALID_OBSERVATION", "reasons": why, "checker_outcome": r.get("outcome"), "product_outcome": r.get("outcome")})
    if glob:
        for row in rows:
            row["status"] = "REJECTED"; row["reasons"] = glob + row["reasons"]
    worst = "REJECTED" if any(r["status"] == "REJECTED" for r in rows) or glob else ("NOT_PERFORMED" if all(r["status"] == "NOT_PERFORMED" for r in rows) else "VALID_OBSERVATION")
    return {"schema": "r0352-wb-fx-observation-validation/1", "status": worst, "global": glob, "actions": rows,
            "meaning": "VALID_OBSERVATION = the form is consistent with the returned files and this build; it is not a product pass, not an acceptance, not a release decision"}


def main(argv):
    opt = {}
    for k in ("--wheel-sha256", "--expected-sha256"):
        if k in argv:
            i = argv.index(k); opt[k] = argv[i + 1]; del argv[i:i + 2]
    if len(argv) not in (3, 4) or len(opt) != 2:
        print(__doc__); return 2
    v = validate(argv[0], argv[1], argv[2], opt["--wheel-sha256"], opt["--expected-sha256"])
    if len(argv) == 4:
        pathlib.Path(argv[3]).write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"status": v["status"], "actions": {r["id"]: r["status"] for r in v["actions"]}}))
    return 0 if v["status"] != "REJECTED" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
