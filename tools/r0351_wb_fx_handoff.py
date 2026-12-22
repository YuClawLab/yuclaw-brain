"""R03-51 xw (worker, Claude; developer evidence, not independent, not native): the successor of r0350_wb_fx_handoff.py, bound to EXACT
wheel bytes. It writes an EXCEL_HANDOFF folder for one person with Microsoft Excel on a Mac (or Windows), from the INSTALLED build under
test. The R03-50 tool and bundle are unchanged (history).

Order of operations (each step refuses before the next one starts; nothing is written before step 4):
  1. sha256(WHEEL) must equal --sha256 (a value the caller takes from a trusted record OUTSIDE the folder under test): else exit 3.
  2. PY must import v9 from an installed site (run with -I; no source tree on the import path): else exit 4.
  3. every file the wheel installs (its RECORD, *.dist-info excluded) must be byte-identical in that site: else exit 4.
  4. OUT must not exist; the bundle is written by PY (-I -B) from the installed build:
       workspace/            a fictional research workspace: one project, one funding plan (semantics/4.1, foreign pools and obligations,
                             dated rates) and the two trusted export records the returns are checked against
       specimens/FX_EN.xlsx, FX_FR.xlsx   the exported workbooks exactly as the build wrote them
       EXPECTED.json         every action: the edit, YUCLAW's answer and the workbook's own recalculated values, written from the hand
                             arithmetic below (Fraction) BEFORE any return exists; the engine's conversions must agree or the build exits 5
       PROCEDURE_EN.md / PROCEDURE_FR.md  literal steps (fresh copy per action; record calculation mode and protection first; Calculate Now;
                             never "Set precision as displayed"; save, reopen, hash)
       OBSERVATION_FORM.json one blank row per action, filled only by the person who used Excel
       r0351_wb_fx_check.py  checker (YUCLAW's answer on each returned file; run with the build's python)
       r0351_wb_fx_validate.py  validator of a filled form (wrong build or hash, missing fields, copied or inferred values, edited expectations)
       BUILD_IDENTITY.json, SHA256SUMS
  5. the caller records the printed EXPECTED.json and SHA256SUMS digests OUTSIDE the folder (the validator takes them on its command line).

standins: SOFTWARE_STAND_IN returns (openpyxl edits; IEEE-double cached results injected by XML edit) and, with --libreoffice, LIBREOFFICE
returns recalculated through the product's confined path; both run through the bundle's checker. Never Excel evidence.

usage:
  python3 r0351_wb_fx_handoff.py build    --wheel WHEEL --sha256 HEX --python PY OUT_DIR
  python3 r0351_wb_fx_handoff.py standins --wheel WHEEL --sha256 HEX --python PY BUNDLE_DIR STANDIN_DIR [--libreoffice]"""
import base64
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile
from fractions import Fraction as F

HERE = pathlib.Path(__file__).resolve().parent
CHECKER = HERE / "r0351_wb_fx_check.py"; VALIDATOR = HERE / "r0351_wb_fx_validate.py"
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
V41 = "yuclaw.fplan-semantics/4.1"
RATES = [{"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"},
         {"unit_ccy": "EUR", "per_ccy": "USD", "rate": "0.8", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"}]

# ---- hand arithmetic (Fraction), written before any return exists --------------------------------------------------------------
M = F(10 ** 6)
def ops_usd(cad_thousands: str) -> F:                # CAD thousands -> CAD -> USD at 1.6 CAD per USD -> USD millions
    return F(cad_thousands) * 1000 / F("1.6") / M
RENT_USD = F(400 * 1000) / F("0.8") / M             # 400 EUR thousands / 0.8 EUR per USD = 0.5 USD millions
USD_POOL, PAY = F(2), F(6)
bal = lambda x: ops_usd(x) + USD_POOL - RENT_USD - PAY  # noqa: E731
assert (ops_usd("7000"), bal("7000"), ops_usd("8000"), bal("8000"), bal("7200")) == (F(35, 8), F(-1, 8), F(5), F(1, 2), F(0))
assert (bal("7199.99999"), bal("7200.00001")) == (F(-1, 160000000), F(1, 160000000))     # one accepted step (0.00001 CAD thousands) either side


def dec(x: F) -> str:
    """Exact decimal text of a Fraction whose denominator divides a power of ten."""
    s = "-" if x < 0 else ""; x = abs(x); n = 0
    while (x * 10 ** n).denominator != 1:
        n += 1
    v = str((x * 10 ** n).numerator).rjust(n + 1, "0")
    return s + (v[:-n] + "." + v[-n:] if n else v)


def sheet_value(typed: str) -> dict:
    """What the workbook's own Result!B1 and FX!L11 hold after a recalculation: exact when the IEEE double result is exact, else the
    exact value with a tolerance of 1E-15 and its sign (one division by the exact literal 1600, then three exact additions)."""
    b, l_ = bal(typed), ops_usd(typed)
    out = {}
    for k, v in (("Result!B1", b), ("FX!L11", l_)):
        exact = F(float(F(typed)) / 1600.0) == l_ and (k == "FX!L11" or F(float(F(typed)) / 1600.0 + 2.0 - 0.5 - 6.0) == b)
        out[k] = {"exact": dec(v)} if exact else {"approx": dec(v), "tolerance": "1E-15", "sign": (v > 0) - (v < 0)}
    return out


REFUSE = lambda cell: {"state": "REFUSED", "first_code": "WB_FX_OR_CURRENCY_CHANGED", "named_cells": [cell], "drafts_created": 0, "workspace_files_changed": 0}  # noqa: E731


def draft(typed: str) -> dict:
    b = bal(typed)
    return {"state": "PREVIEW", "edits": [["Inputs!F4", dec(F(typed))]], "new_arithmetic": dec(b), "new_states": {"RENT": "PAID", "PAY": "PAID" if b >= 0 else "SHORT_WHEN_DUE"},
            "old_states": {"RENT": "PAID", "PAY": "SHORT_WHEN_DUE"}, "old_unpaid_total": dec(-bal("7000")), "new_unpaid_total": dec(max(F(0), -b)),
            "child_pool": {"key": "ops", "amount": dec(F(typed)), "currency": "CAD", "unit": "CAD thousands"}, "drafts_created": 1, "drafts_after_repeat": 1}


MEANS = {"CHANGED_RATE": {"en": "a changed exchange rate is refused and nothing is created; a rate changes only on the plan (preview, then confirm)",
                          "fr": "un taux de change modifié est refusé et rien n’est créé ; un taux ne change que dans le plan (aperçu, puis confirmation)"},
         "CHANGED_UNIT": {"en": "a changed unit of a foreign row is refused (never rescaled) and nothing is created",
                          "fr": "une unité modifiée d’une ligne en devise étrangère est refusée (jamais remise à l’échelle) et rien n’est créé"},
         "CHANGED_CURRENCY": {"en": "a changed currency is refused (never converted) and nothing is created",
                              "fr": "une devise modifiée est refusée (jamais convertie) et rien n’est créé"},
         "CHANGED_EDITABLE_AMOUNT": {"en": "one proposed draft, recomputed by YUCLAW from the edited amount at the stated rate; saving the same file again adds nothing; the workbook's own Result!B1 now follows the edit",
                                     "fr": "un brouillon proposé, recalculé par YUCLAW à partir du montant modifié au taux indiqué ; enregistrer de nouveau le même fichier n’ajoute rien ; le Result!B1 du classeur suit maintenant la modification"}}


def _act(i, kind, lang, cell, frm, to, protected, expected, recalc=False):
    a = {"id": i, "kind": kind, "lang": lang, "specimen": f"FX_{lang.upper()}.xlsx", "return_file": i + ".xlsx", "edit": {"cell": cell, "from": frm, "to": to, "protected": protected},
         "expected_yuclaw": expected, "require_recalculation": recalc, "means": MEANS[kind]}
    if recalc:
        a["expected_workbook_after_calculation"] = sheet_value(to)
    return a


ACTIONS = [_act("FX-EN-RATE", "CHANGED_RATE", "en", "FX!A6", "1.6", "1.5", True, REFUSE("FX!A6")),
           _act("FX-FR-RATE", "CHANGED_RATE", "fr", "FX!A7", "0.8", "0.75", True, REFUSE("FX!A7")),
           _act("FX-EN-UNIT", "CHANGED_UNIT", "en", "Inputs!E4", "CAD thousands", "CAD millions", True, REFUSE("Inputs!E4")),
           _act("FX-FR-CURRENCY", "CHANGED_CURRENCY", "fr", "Inputs!D4", "CAD", "USD", True, REFUSE("Inputs!D4")),
           _act("FX-EN-AMOUNT", "CHANGED_EDITABLE_AMOUNT", "en", "Inputs!F4", "7000", "8000", False, draft("8000"), True),
           _act("FX-FR-AMOUNT", "CHANGED_EDITABLE_AMOUNT", "fr", "Inputs!F4", "7000", "8000", False, draft("8000"), True),
           _act("FX-EN-THRESHOLD-BELOW", "CHANGED_EDITABLE_AMOUNT", "en", "Inputs!F4", "7000", "7199.99999", False, draft("7199.99999"), True),
           _act("FX-EN-THRESHOLD-EQUAL", "CHANGED_EDITABLE_AMOUNT", "en", "Inputs!F4", "7000", "7200", False, draft("7200"), True),
           _act("FX-EN-THRESHOLD-ABOVE", "CHANGED_EDITABLE_AMOUNT", "en", "Inputs!F4", "7000", "7200.00001", False, draft("7200.00001"), True)]
FIRST_DISPLAY = {"Result!B1": {"exact": dec(bal("7000")), "note": "after Calculate Now on an unedited copy; the exported file stores no cached result"}, "FX!L11": {"exact": dec(ops_usd("7000"))}}


# ---------------------------------------------------------------------------------------------------------- runs INSIDE the build
class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def _plan():
    from v9.delta import fplan as FP
    pools = [dict(FP._pool("7000"), currency="CAD", unit="CAD thousands"), FP._pool("2", key="usd", label="USD account")]
    p = FP._base("R03-51 xw FX handoff (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD millions", currency="USD", semantics=V41, horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("RENT", 1, "400", label="Rent (FICTIONAL, EUR)"), date="2027-02-15", currency="EUR", unit="EUR thousands"),
                        dict(FP._ob("PAY", 2, "6", label="Note payment (FICTIONAL, USD)"), date="2027-03-31")]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in RATES]}
    return p


def tree_digest(root: pathlib.Path) -> str:
    h = hashlib.sha256()
    for p in sorted(x for x in root.rglob("*") if x.is_file() and "__pycache__" not in x.parts):
        h.update(p.relative_to(root).as_posix().encode() + b"\0" + sha(p.read_bytes()).encode() + b"\n")
    return h.hexdigest()


def _probe() -> dict:
    import v9
    from importlib import metadata as md
    root = pathlib.Path(v9.__file__).resolve().parent; site = root.parent; ver = None
    for n in ("yuclaw", "yuclaw-private"):
        try:
            ver = {"distribution": n, "version": md.version(n)}; break
        except md.PackageNotFoundError:
            continue
    return {"python": sys.executable, "python_version": sys.version.split()[0], "v9_package": str(root), "site": str(site), "sys_path": sys.path, "flags_isolated": bool(sys.flags.isolated),
            "v9_tree_sha256": tree_digest(root), "distribution": ver}


def _build(out: pathlib.Path):
    from v9.delta import fplan as FP, research as R, rproject as P, wbfund as WB
    ws = out / "workspace"; ws.mkdir(parents=True); d = Desk(ws)
    R.mark_isolated(ws, "R03-51 xw FX native handoff (FICTIONAL)")
    proj = P.create(d, name="FX handoff (FICTIONAL)", question="Do the listed payments get paid when foreign amounts are converted at the stated rates? (FICTIONAL)")
    plan = _plan(); rec = FP.save(d, plan, FP.preview(plan)["token"], project=proj["id"])
    (out / "specimens").mkdir(); exports = {}
    for lang in ("en", "fr"):
        ex = WB.export(d, rec, project=proj["id"], editable=["ops", "PAY"], lang=lang, folder=ws / "exports")
        b = ex["body"]; data = (ws / "exports" / b["file"]).read_bytes(); name = f"FX_{lang.upper()}.xlsx"
        (out / "specimens" / name).write_bytes(data)
        exports[name] = {"export_id": b["export_id"], "record": ex["id"], "template": b["template"], "sha256": sha(data), "editable": [[a["cell"], a["item"], a["unit"], a["precision"]] for a in b["allowlist"]],
                         "fx_schema": b["fx"]["schema"], "fx_live": b["fx"].get("live"), "fx_suppressed": b["fx"].get("suppressed"), "fx_protected_cells": b["fx"]["protected_cells"],
                         "conversions": b["fx"]["conversions"], "formulas": b["formulas"]}
    run = FP.run(plan)
    (out / "SOURCE_RECORDS.json").write_text(json.dumps({"schema": "r0351-wb-fx-source-records/1", "label": "FICTIONAL: no real company, account, rate or instrument", "plan_record": {"id": rec["id"], "revision": rec["revision"]},
                                                         "plan": plan, "rates_stated": RATES, "engine_conversions": run.get("fx_conversions"), "engine_claim": run.get("claim"),
                                                         "engine_arithmetic": run["scenarios"][0]["outcomes"]["arithmetic_balance"], "workspace": {"project": proj["id"], "plan": rec["id"]}, "exports": exports},
                                                        indent=1, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------------------------------------- stand-ins (inside)
def _sheet_part(data: bytes, title: str) -> str:
    z = zipfile.ZipFile(io.BytesIO(data)); wbx = z.read("xl/workbook.xml").decode(); rels = z.read("xl/_rels/workbook.xml.rels").decode()
    rid = re.search(rf'<sheet [^>]*name="{re.escape(title)}"[^>]*r:id="([^"]+)"', wbx).group(1)
    tgt = re.search(rf'<Relationship [^>]*Id="{rid}"[^>]*Target="([^"]+)"', rels) or re.search(rf'<Relationship [^>]*Target="([^"]+)"[^>]*Id="{rid}"', rels)
    t = tgt.group(1).lstrip("/"); return t if t.startswith("xl/") else "xl/" + t


def _rezip(data: bytes, part: str, fn) -> bytes:
    z = zipfile.ZipFile(io.BytesIO(data)); bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as o:
        for i in z.infolist():
            b = z.read(i.filename); o.writestr(i.filename, fn(b.decode()).encode() if i.filename == part else b)
    return bio.getvalue()


def inject_cache(data: bytes, ref: str, value: str) -> bytes:
    """SOFTWARE_STAND_IN for a spreadsheet's stored formula result: write <v>value</v> into a formula cell (openpyxl cannot)."""
    sheet, cell = ref.split("!")
    def fn(x):
        new, n = re.subn(rf'(<c r="{cell}"[^>]*>)(<f>[^<]*</f>)(?:<v\s*/>|<v>[^<]*</v>)?(</c>)', lambda m: m.group(1) + m.group(2) + f"<v>{value}</v>" + m.group(3), x, count=1)
        assert n == 1, ref; return new
    return _rezip(data, _sheet_part(data, sheet), fn)


def _edited(data: bytes, cells: dict) -> bytes:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data))
    for ref, v in cells.items():
        sh, c = ref.split("!"); wb[sh][c].value = v
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def _double(typed: str) -> dict:
    """The IEEE double a spreadsheet computes for FX!L11 and Result!B1 (left to right; the operand order of the exported formulas)."""
    l_ = float(F(typed)) / 1600.0; b = l_ + 2.0 - 0.5 - 6.0
    return {"FX!L11": repr(l_), "Result!B1": repr(b)}


def _standins(bundle: pathlib.Path, out: pathlib.Path, libreoffice: bool):
    exp = json.loads((bundle / "EXPECTED.json").read_text()); spec = lambda a: (bundle / "specimens" / a["specimen"]).read_bytes()  # noqa: E731
    good, bad = out / "correct", out / "negative"; good.mkdir(parents=True); bad.mkdir(parents=True); plant = {}
    for a in exp["actions"]:
        e = a["edit"]; b = _edited(spec(a), {e["cell"]: e["to"]})
        if a["require_recalculation"]:
            for ref, v in _double(e["to"]).items():
                b = inject_cache(b, ref, v)
        (good / a["return_file"]).write_bytes(b)
    for a in exp["actions"]:
        s_ = spec(a)
        if a["id"] == "FX-EN-AMOUNT":                                                      # the R03-50 stale cache: -0.125 after an edit to 8000
            (bad / a["return_file"]).write_bytes(inject_cache(inject_cache(_edited(s_, {"Inputs!F4": "8000"}), "Result!B1", "-0.125"), "FX!L11", "4.375")); plant[a["id"]] = "DIFFERENT"
        elif a["id"] == "FX-FR-AMOUNT":
            (bad / a["return_file"]).write_bytes(_edited(s_, {"Inputs!F4": "8000"})); plant[a["id"]] = "NOT_RECALCULATED"     # saved by software that does not calculate
        elif a["id"] == "FX-EN-THRESHOLD-EQUAL":
            (bad / a["return_file"]).write_bytes(s_); plant[a["id"]] = "NOT_RECALCULATED"                                       # never opened and saved
        elif a["id"] == "FX-EN-THRESHOLD-ABOVE":
            (bad / a["return_file"]).write_bytes(_edited(s_, {"Inputs!F4": "7200.00001", "FX!L11": "=AMT_POO_OPS/1500"})); plant[a["id"]] = "DIFFERENT"   # a live formula changed
        elif a["id"] == "FX-EN-UNIT":
            plant[a["id"]] = "NOT_RETURNED"
        elif a["id"] == "FX-EN-RATE":
            (bad / a["return_file"]).write_bytes(_edited(s_, {"Inputs!F4": "8000"})); plant[a["id"]] = "DIFFERENT"              # the amount edited instead of the rate
        else:
            (bad / a["return_file"]).write_bytes(_edited(s_, {"FX!B6": "AUD"})); plant[a["id"]] = "DIFFERENT"                   # another protected FX cell changed instead
    meta = {"label": "SOFTWARE_STAND_IN (openpyxl edits; IEEE-double cached results injected by XML edit); never Excel", "negative_expected": plant}
    if libreoffice:                                                                       # LibreOffice through the product's confined path
        from v9.delta import xlupdate as X
        lo = out / "libreoffice"; lo.mkdir(); runs = {}
        for a in exp["actions"]:
            if not a["require_recalculation"]:
                continue
            w = out / "lo_work" / a["id"]; rc = X.recalc(_edited(spec(a), {a["edit"]["cell"]: a["edit"]["to"]}), w, read_names=("ARITH_END", "FXV_OPS"))
            runs[a["id"]] = {k: rc.get(k) for k in ("status", "recalc_state", "isolation", "reason", "values")}
            f = w / "recalc" / "book.xlsx"
            if f.exists():
                (lo / a["return_file"]).write_bytes(f.read_bytes())
        meta["libreoffice"] = {"label": "LIBREOFFICE (not Excel): files saved by LibreOffice after recalculation under the network-denied filter", "runs": runs}
    (out / "PLANTED.json").write_text(json.dumps(meta, indent=1, default=str) + "\n")


# ------------------------------------------------------------------------------------------------------------ outer (any python)
def _child(py, *args, timeout=900):
    env = dict(os.environ); env.pop("PYTHONPATH", None); env.pop("PYTHONHOME", None)
    return subprocess.run([py, "-I", "-B", str(pathlib.Path(__file__).resolve()), *args], env=env, capture_output=True, text=True, timeout=timeout, cwd="/")


def bind(wheel: pathlib.Path, want: str, py: str) -> dict:
    """Steps 1-3. Returns the binding; raises SystemExit(3|4) before anything is written."""
    got = sha(wheel.read_bytes())
    if got != want.lower():
        print(json.dumps({"refused": "WHEEL_SHA256_MISMATCH", "given": want, "actual": got, "written": "nothing"})); raise SystemExit(3)
    r = _child(py, "_probe")
    if r.returncode:
        print(json.dumps({"refused": "BUILD_PYTHON_UNUSABLE", "stderr": r.stderr[-800:], "written": "nothing"})); raise SystemExit(4)
    probe = json.loads(r.stdout.strip().splitlines()[-1]); site = pathlib.Path(probe["site"])
    if not probe["flags_isolated"] or not any(part in ("site-packages", "dist-packages") for part in site.parts):
        print(json.dumps({"refused": "NOT_AN_INSTALLED_BUILD", "v9_package": probe["v9_package"], "written": "nothing"})); raise SystemExit(4)
    bad, n = [], 0
    with zipfile.ZipFile(wheel) as z:
        for name in z.namelist():
            if name.endswith("/") or ".dist-info/" in name:
                continue
            n += 1
            if not (site / name).is_file() or (site / name).read_bytes() != z.read(name):
                bad.append(name)
    if bad or n == 0:
        print(json.dumps({"refused": "INSTALLED_RUNTIME_NOT_FROM_WHEEL", "differing_files": bad[:20], "count": len(bad), "written": "nothing"})); raise SystemExit(4)
    return {"wheel": wheel.name, "wheel_sha256": got, "wheel_sha256_given": want.lower(), "installed_files_compared": n, "installed_files_identical": True, "probe": probe,
            "note": "bound to these bytes: rebuild this bundle for any other wheel; results never transfer to changed bytes"}


def _blank_obs(a: dict) -> dict:
    o = {"performed": None, "person": "", "date_utc": "", "mac_model": "", "macos_version": "", "excel_version": "", "excel_build": "", "region_format": "",
         "calculation_mode_before": "", "precision_as_displayed_checked": None, "protected_view_banner": None,
         "copy_sha256_before_opening": "", "first_display_result_b1_after_calculate": "", "typing_blocked_before_unprotect": None, "unprotect_needed": None,
         "result_b1_after_edit_before_calculate": "", "result_b1_after_calculate_now": "", "fx_l11_after_calculate_now": "", "fx_l11_formula_bar": "",
         "saved_as": "", "result_b1_after_reopen": "", "fx_l11_after_reopen": "", "returned_file_sha256": "", "notes": ""}
    return o


def procedure(lang: str, exp: dict) -> str:
    en = lang == "en"; L = []; nb = " "
    t = (lambda e, f: e if en else f)
    L.append("# " + t("FX exports: native Excel return procedure (R03-51)", "Exports FX : procédure de retour dans Excel (R03-51)"))
    L.append("")
    L.append(t(f"FICTIONAL figures only. This folder is bound to the wheel `{exp['binding']['wheel']}` with SHA-256 `{exp['binding']['wheel_sha256']}`; do not use it with another build. "
               "Every action stays NOT_RUN until a person performs it. Software or LibreOffice stand-ins made on Linux are not Excel evidence.",
               f"Chiffres FICTIFS uniquement. Ce dossier est lié à la roue `{exp['binding']['wheel']}` dont le SHA-256 est `{exp['binding']['wheel_sha256']}` ; ne l’utilisez pas avec une autre version. "
               "Chaque action reste NOT_RUN tant qu’une personne ne l’a pas faite. Les substituts logiciels ou LibreOffice produits sous Linux ne sont pas des preuves Excel."))
    L.append("")
    L.append("## " + t("Before you start (once)", "Avant de commencer (une fois)"))
    L.append(t("1. In Terminal: `cd` into this folder and run `shasum -a 256 -c SHA256SUMS`. Every line must say OK; otherwise stop.\n"
               "2. Compare the SHA-256 of `EXPECTED.json` with the value the lead gave you separately (not from this folder). If it differs, stop.\n"
               "3. Use only these fictional specimens and a new empty folder `work/`. No personal documents, no cloud save, no sign-in change, no macros, no add-ins.\n"
               "4. Microsoft documents how Excel recalculates (support.microsoft.com, \"Change formula recalculation, iteration, or precision in Excel\"). Do NOT turn on \"Set precision as displayed\". "
               "If it is already on in a test copy, write that down and stop that action.",
               "1. Dans Terminal : placez-vous dans ce dossier (`cd`) et lancez `shasum -a 256 -c SHA256SUMS`. Chaque ligne doit indiquer OK ; sinon, arrêtez.\n"
               "2. Comparez le SHA-256 de `EXPECTED.json` avec la valeur que le responsable vous a donnée séparément (pas depuis ce dossier). S’il diffère, arrêtez.\n"
               "3. Utilisez uniquement ces spécimens fictifs et un nouveau dossier vide `work/`. Aucun document personnel, aucun enregistrement dans le nuage, aucun changement de connexion, aucune macro, aucun complément.\n"
               "4. Microsoft documente le recalcul d’Excel (support.microsoft.com, « Modifier le recalcul, l’itération ou la précision des formules dans Excel »). N’activez PAS « Définir la précision au format affiché ». "
               "Si elle est déjà activée dans une copie de test, notez-le et arrêtez cette action."))
    L.append("")
    L.append("## " + t("For EVERY action (a fresh copy each time)", "Pour CHAQUE action (une nouvelle copie à chaque fois)"))
    L.append(t("a. Copy the specimen named in the action to `work/<ACTION-ID>/` and record its SHA-256 (`shasum -a 256`) in `copy_sha256_before_opening`; it must equal the specimen's line in SHA256SUMS.\n"
               "b. Open the copy in Excel. Record whether a Protected View banner appears. Do not enable macros (there are none).\n"
               "c. FIRST, before any change, record the calculation mode (Excel › Settings › Calculation on a Mac; File › Options › Formulas on Windows): Automatic, Automatic except tables, or Manual. Do not change it.\n"
               "d. Press Calculate Now (Formulas › Calculate Now; Cmd+= on a Mac, F9 on Windows). Record what `Result!B1` shows in `first_display_result_b1_after_calculate`.\n"
               "e. Protection first: click the cell to change and try to type. Record whether Excel blocked you (`typing_blocked_before_unprotect`). For a protected cell, use Review › Unprotect Sheet (no password) and record `unprotect_needed`.\n"
               "f. Type the new value exactly as written, press Return. For an amount action, record `Result!B1` before calculating (`result_b1_after_edit_before_calculate`).\n"
               "g. Press Calculate Now again. Record `Result!B1`, `FX!L11` and the formula bar text of `FX!L11`.\n"
               "h. File › Save As › Excel Workbook (.xlsx) as `returned/<return file>`. Close it. Reopen it and record `Result!B1` and `FX!L11`. Close WITHOUT saving.\n"
               "i. Record the SHA-256 of the returned file. Write what you SAW; never copy a value from EXPECTED.json or from this procedure. Leave a field empty if you did not see it.",
               "a. Copiez le spécimen indiqué dans `work/<ID-ACTION>/` et notez son SHA-256 (`shasum -a 256`) dans `copy_sha256_before_opening` ; il doit être égal à la ligne du spécimen dans SHA256SUMS.\n"
               "b. Ouvrez la copie dans Excel. Notez si un bandeau Mode protégé apparaît. N’activez pas de macros (il n’y en a aucune).\n"
               "c. D’ABORD, avant toute modification, notez le mode de calcul (Excel › Réglages › Calcul sur Mac ; Fichier › Options › Formules sous Windows) : Automatique, Automatique sauf les tables, ou Manuel. Ne le changez pas.\n"
               "d. Appuyez sur Calculer maintenant (Formules › Calculer maintenant ; Cmd+= sur Mac, F9 sous Windows). Notez ce qu’affiche `Result!B1` dans `first_display_result_b1_after_calculate`.\n"
               "e. La protection d’abord : cliquez sur la cellule à modifier et essayez de taper. Notez si Excel vous en empêche (`typing_blocked_before_unprotect`). Pour une cellule protégée, utilisez Révision › Ôter la protection de la feuille (sans mot de passe) et notez `unprotect_needed`.\n"
               "f. Tapez la nouvelle valeur exactement comme écrit, puis Retour. Pour une action de montant, notez `Result!B1` avant le calcul (`result_b1_after_edit_before_calculate`).\n"
               "g. Appuyez de nouveau sur Calculer maintenant. Notez `Result!B1`, `FX!L11` et le texte de la barre de formule de `FX!L11`.\n"
               "h. Fichier › Enregistrer sous › Classeur Excel (.xlsx) sous `returned/<fichier de retour>`. Fermez-le. Rouvrez-le et notez `Result!B1` et `FX!L11`. Fermez SANS enregistrer.\n"
               "i. Notez le SHA-256 du fichier retourné. Écrivez ce que vous avez VU ; ne recopiez jamais une valeur d’EXPECTED.json ou de cette procédure. Laissez un champ vide si vous ne l’avez pas vu."))
    L.append("")
    L.append("## " + t("Actions", "Actions"))
    for a in exp["actions"]:
        e = a["edit"]; to = e["to"] if en else e["to"].replace(".", ",")
        L.append(f"### {a['id']} ({a['kind']})")
        L.append(t(f"- Specimen: `specimens/{a['specimen']}`\n- Change `{e['cell']}` from `{e['from']}` to `{to}`" + (" (protected cell: step e)" if e["protected"] else " (editable cell)") +
                   f"\n- Save as: `returned/{a['return_file']}`\n- What YUCLAW must do: {a['means']['en']}",
                   f"- Spécimen : `specimens/{a['specimen']}`\n- Modifiez `{e['cell']}` de `{e['from']}` à `{to}`" + (" (cellule protégée : étape e)" if e["protected"] else " (cellule modifiable)") +
                   f"\n- Enregistrez sous : `returned/{a['return_file']}`\n- Ce que YUCLAW doit faire : {a['means']['fr']}"))
        L.append("")
    L.append("## " + t("Returning the files", "Retour des fichiers"))
    L.append(t("Send back `returned/` and your filled copy of OBSERVATION_FORM.json. Do not run or fill the checker: the lead runs `r0351_wb_fx_check.py` with the build's own python and then "
               "`r0351_wb_fx_validate.py` on your form. A missing file reads NOT_RETURNED; a file never recalculated reads NOT_RECALCULATED; an action you did not do stays `performed: false` with empty fields.",
               "Renvoyez `returned/` et votre copie remplie d’OBSERVATION_FORM.json. Ne lancez pas et ne remplissez pas le vérificateur : le responsable lance `r0351_wb_fx_check.py` avec le python de la version, puis "
               "`r0351_wb_fx_validate.py` sur votre formulaire. Un fichier absent donne NOT_RETURNED ; un fichier jamais recalculé donne NOT_RECALCULATED ; une action non faite reste `performed: false` avec des champs vides."))
    L.append("")
    if not en:
        L.append("En région française, saisissez les décimales avec une virgule (par exemple `7199,99999`) ; YUCLAW lit la cellule modifiée telle qu’Excel l’enregistre.")
        L.append("")
        return re.sub(r" ([:;?!])(?=\s|$)", nb + r"\1", "\n".join(L))
    return "\n".join(L)


def build(wheel, want, py, out: pathlib.Path) -> dict:
    binding = bind(pathlib.Path(wheel), want, py)
    if out.exists():
        print(json.dumps({"refused": "OUT_EXISTS", "written": "nothing"})); raise SystemExit(2)
    r = _child(py, "_build", str(out))
    if r.returncode:
        raise SystemExit(f"build failed in the target python:\n{r.stderr[-3000:]}")
    src = json.loads((out / "SOURCE_RECORDS.json").read_text())
    conv = {c["item"]: c for c in src["engine_conversions"]}
    agree = F(conv["ops"]["plan_amount"]) == ops_usd("7000") and F(conv["RENT"]["plan_amount"]) == RENT_USD and F(str(src["engine_arithmetic"])) == bal("7000")
    live = {n: e["fx_live"] for n, e in src["exports"].items()}
    agree = agree and all(v and v[0]["formula"] == "AMT_POO_OPS/1600" and v[0]["cell"] == "FX!L11" for v in live.values())
    if not agree:
        (out / "INVALID_BUNDLE").write_text("the build's conversions or live formulas disagree with the hand arithmetic; do not use\n"); raise SystemExit(5)
    for p in (CHECKER, VALIDATOR):
        shutil.copy2(p, out / p.name)
    exp = {"schema": "r0351-wb-fx-expected/1", "written": "hand arithmetic in r0351_wb_fx_handoff.py (Fraction) before any return existed", "binding": binding,
           "workspace": src["workspace"], "specimens": src["exports"], "outcomes": ["AS_EXPECTED", "DIFFERENT", "NOT_RECALCULATED", "NOT_RETURNED", "WRONG_BUILD"],
           "first_display": FIRST_DISPLAY, "actions": ACTIONS,
           "excel_cycles": len(ACTIONS), "excel_cycle_note": "one fresh copy per action; the first display is recorded inside each action (no extra cycle)"}
    (out / "EXPECTED.json").write_text(json.dumps(exp, indent=1, ensure_ascii=False) + "\n")
    (out / "BUILD_IDENTITY.json").write_text(json.dumps(binding, indent=1) + "\n")
    for lang in ("en", "fr"):
        (out / f"PROCEDURE_{lang.upper()}.md").write_text(procedure(lang, exp))
    form = {"schema": "r0351-wb-fx-observations/1", "binding": {"wheel": binding["wheel"], "wheel_sha256": binding["wheel_sha256"]}, "status": "NOTHING_RUN",
            "rule": "filled ONLY by the person who used Excel, with what they saw; empty means not observed. A stand-in is never an observation.",
            "actions": [{"id": a["id"], "return_file": a["return_file"], "observation": _blank_obs(a)} for a in ACTIONS]}
    (out / "OBSERVATION_FORM.json").write_text(json.dumps(form, indent=1, ensure_ascii=False) + "\n")
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (out / "SHA256SUMS").write_text("".join(f"{sha(p.read_bytes())}  {p.relative_to(out).as_posix()}\n" for p in files))
    return {"bundle": str(out), "wheel_sha256": binding["wheel_sha256"], "expected_json_sha256": sha((out / "EXPECTED.json").read_bytes()),
            "sha256sums_sha256": sha((out / "SHA256SUMS").read_bytes()), "actions": len(ACTIONS), "record_these_digests_outside_the_bundle": True}


def standins(wheel, want, py, bundle: pathlib.Path, out: pathlib.Path, libreoffice: bool) -> dict:
    bind(pathlib.Path(wheel), want, py)
    r = _child(py, "_standins", str(bundle), str(out), "1" if libreoffice else "0", timeout=1800)
    if r.returncode:
        raise SystemExit(f"stand-ins failed:\n{r.stderr[-3000:]}")
    res = {}
    sets = ["correct", "negative"] + (["libreoffice"] if libreoffice else [])
    env = dict(os.environ); env.pop("PYTHONPATH", None)
    for s_ in sets:
        o = out / f"CHECK_{s_}.json"; label = "LIBREOFFICE_STAND_IN" if s_ == "libreoffice" else "SOFTWARE_STAND_IN"
        r = subprocess.run([py, "-I", "-B", str(bundle / CHECKER.name), str(bundle), str(out / s_), str(o), "--label", label], env=env, capture_output=True, text=True, timeout=1800, cwd="/")
        if r.returncode not in (0, 1):
            raise SystemExit(f"checker failed on {s_}:\n{r.stderr[-3000:]}")
        res[s_] = {x["id"]: x["outcome"] for x in json.loads(o.read_text())["results"]}
    plant = json.loads((out / "PLANTED.json").read_text())["negative_expected"]
    verdict = {"label": "SOFTWARE_STAND_IN / LIBREOFFICE_STAND_IN (never Excel)", "results": res, "negative_planted": plant,
               "correct_all_as_expected": all(v == "AS_EXPECTED" for v in res["correct"].values()), "negative_as_planted": res["negative"] == plant}
    if libreoffice:
        verdict["libreoffice_amount_actions"] = res["libreoffice"]
    (out / "STANDIN_VERDICT.json").write_text(json.dumps(verdict, indent=1) + "\n")
    return verdict


def main(argv):
    if argv and argv[0] == "_probe":
        print(json.dumps(_probe())); return 0
    if argv and argv[0] == "_build":
        _build(pathlib.Path(argv[1])); return 0
    if argv and argv[0] == "_standins":
        _standins(pathlib.Path(argv[1]), pathlib.Path(argv[2]), argv[3] == "1"); return 0
    opt = {}; lo = "--libreoffice" in argv
    argv = [a for a in argv if a != "--libreoffice"]
    for k in ("--python", "--wheel", "--sha256"):
        if k in argv:
            i = argv.index(k); opt[k] = argv[i + 1]; del argv[i:i + 2]
    if not argv or set(opt) != {"--python", "--wheel", "--sha256"}:
        print(__doc__); return 2
    if argv[0] == "build" and len(argv) == 2:
        print(json.dumps(build(opt["--wheel"], opt["--sha256"], opt["--python"], pathlib.Path(argv[1]).resolve()))); return 0
    if argv[0] == "standins" and len(argv) == 3:
        v = standins(opt["--wheel"], opt["--sha256"], opt["--python"], pathlib.Path(argv[1]).resolve(), pathlib.Path(argv[2]).resolve(), lo); print(json.dumps(v))
        return 0 if v["correct_all_as_expected"] and v["negative_as_planted"] else 1
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
