"""R03-50 wb (worker, Claude; developer evidence, not independent, not native): the FX-export part of the exact-build native handoff
(NEXT.md step 3). R03-49 wx added a protected FX sheet to the funding-workbook export (rates ASSUMPTION, conversions DERIVED, FXV_*
names, a changed rate or currency in a return refused). This tool writes, FROM THE BUILD UNDER TEST (its python imports that build):

  workspace/             a fictional research workspace: one project, one funding plan (/4.1) with foreign pools and obligations and
                         dated rates, and the two trusted export records the returns are checked against
  specimens/FX_EN.xlsx, FX_FR.xlsx   the exported workbooks (bytes as the build wrote them)
  SOURCE_RECORDS.json    the synthetic source records (plan, pools, obligations, rates) - FICTIONAL
  EXPECTED.json          per return action: the edit a person makes, YUCLAW's expected answer (hand arithmetic with Fraction, written
                         here before any return exists) and whether a recalculation is needed
  PROCEDURE_EN.md / PROCEDURE_FR.md   what the person does in Excel and how the files come back
  RESULT_TEMPLATE.json   one row per action: checker outcome AND a separate, blank excel_observation for the person
  r0350_wb_fx_check.py   the checker (AS_EXPECTED / DIFFERENT / NOT_RECALCULATED / NOT_RETURNED)
  BUILD_IDENTITY.json, SHA256SUMS

Three kinds of return are distinguished (current product rules, verified on the build by the self-check below, never assumed):
  changed rate          (FX sheet, protected)          -> refused WB_FX_OR_CURRENCY_CHANGED naming the FX cell; nothing created
  changed unit/currency (Inputs D/E, protected)        -> refused WB_FX_OR_CURRENCY_CHANGED naming the Inputs cell; nothing created
  changed editable amount (Inputs F, foreign pool)     -> one proposed draft, re-converted at the stated rate; a repeat adds nothing

Before the bundle is accepted the tool makes SOFTWARE_STAND_IN returns (openpyxl edits; a cached result injected by XML edit where a
recalculation is required) and runs the checker on them: the correct set must read AS_EXPECTED everywhere and the negative set must
read DIFFERENT / NOT_RECALCULATED / NOT_RETURNED where planted. Software stand-ins are never Excel evidence.

usage:
  python3 r0350_wb_fx_handoff.py build    --python PY OUT_DIR [--source-checkout REPO]
  python3 r0350_wb_fx_handoff.py standins --python PY BUNDLE_DIR STANDIN_DIR [--source-checkout REPO]
PY is the python of the build under test (an installed candidate: run with -I). --source-checkout REPO runs PY on a source tree instead
(PYTHONPATH=REPO, no -I) and the bundle says SOURCE_CHECKOUT, not an installed build. OUT_DIR must not exist."""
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
CHECKER = HERE / "r0350_wb_fx_check.py"
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
V41 = "yuclaw.fplan-semantics/4.1"
RATES = [{"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"},
         {"unit_ccy": "EUR", "per_ccy": "USD", "rate": "0.8", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"}]

# ---- hand arithmetic (Fraction), written before any return exists --------------------------------------------------------------
M = F(10 ** 6)
OPS_USD = F(7000 * 1000) / F("1.6") / M            # 7,000,000 CAD / 1.6 CAD per USD = 4,375,000 USD = 4.375 USD millions
RENT_USD = F(400 * 1000) / F("0.8") / M            # 400,000 EUR / 0.8 EUR per USD = 500,000 USD = 0.5 USD millions
USD_POOL, PAY = F(2), F(6)
BEFORE = OPS_USD + USD_POOL - RENT_USD - PAY       # 4.375 + 2 - 0.5 - 6 = -0.125: RENT paid, PAY short 0.125
OPS_EDIT_USD = F(8000 * 1000) / F("1.6") / M       # 8,000,000 CAD / 1.6 = 5,000,000 USD = 5 USD millions
AFTER = OPS_EDIT_USD + USD_POOL - RENT_USD - PAY   # 5 + 2 - 0.5 - 6 = 0.5: PAY paid
EXCEL_RESULT_AFTER_EDIT = OPS_USD + USD_POOL - RENT_USD - PAY   # the workbook's Result!B1 = FXV_OPS (the protected DERIVED 4.375) + ... = -0.125
assert (OPS_USD, RENT_USD, BEFORE, OPS_EDIT_USD, AFTER, EXCEL_RESULT_AFTER_EDIT) == (F(35, 8), F(1, 2), F(-1, 8), F(5), F(1, 2), F(-1, 8))


def fx(x: F) -> str:
    """Exact decimal text of a Fraction whose denominator divides a power of ten."""
    s = "-" if x < 0 else ""; x = abs(x); n = 0
    while (x * 10 ** n).denominator != 1:
        n += 1
    v = str((x * 10 ** n).numerator).rjust(n + 1, "0")
    return s + (v[:-n] + "." + v[-n:] if n else v)


REFUSE = lambda cell: {"state": "REFUSED", "first_code": "WB_FX_OR_CURRENCY_CHANGED", "codes_include": ["WB_FX_OR_CURRENCY_CHANGED"], "named_cells": [cell], "drafts_created": 0, "workspace_files_changed": 0}  # noqa: E731
DRAFT = {"state": "PREVIEW", "edits": [["Inputs!F4", "8000"]], "new_states": {"RENT": "PAID", "PAY": "PAID"}, "new_claim": "LISTED_OBLIGATIONS_COVERED", "new_arithmetic": fx(AFTER),
         "old_states": {"RENT": "PAID", "PAY": "SHORT_WHEN_DUE"}, "old_unpaid_total": fx(-BEFORE), "child_pool": {"key": "ops", "amount": "8000", "currency": "CAD", "unit": "CAD thousands"},
         "drafts_created": 1, "drafts_after_repeat": 1}
ACTIONS = [
    {"id": "FX-EN-RATE", "kind": "CHANGED_RATE", "lang": "en", "specimen": "FX_EN.xlsx", "edit": {"cell": "FX!A6", "from": "1.6", "to": "1.5", "protected": True},
     "expected_yuclaw": REFUSE("FX!A6"), "require_recalculation": False,
     "means": {"en": "a changed exchange rate is refused and nothing is created; a rate changes only on the plan (preview, then confirm)",
               "fr": "un taux de change modifié est refusé et rien n’est créé ; un taux ne change que dans le plan (aperçu, puis confirmation)"}},
    {"id": "FX-EN-UNIT", "kind": "CHANGED_UNIT", "lang": "en", "specimen": "FX_EN.xlsx", "edit": {"cell": "Inputs!E4", "from": "CAD thousands", "to": "CAD millions", "protected": True},
     "expected_yuclaw": REFUSE("Inputs!E4"), "require_recalculation": False,
     "means": {"en": "a changed unit of a foreign row is refused (never rescaled or converted) and nothing is created",
               "fr": "une unité modifiée d’une ligne en devise étrangère est refusée (jamais remise à l’échelle ni convertie) et rien n’est créé"}},
    {"id": "FX-EN-AMOUNT", "kind": "CHANGED_EDITABLE_AMOUNT", "lang": "en", "specimen": "FX_EN.xlsx", "edit": {"cell": "Inputs!F4", "from": "7000", "to": "8000", "protected": False},
     "expected_yuclaw": DRAFT, "require_recalculation": True, "expected_workbook_cache": {"Result!B1": fx(EXCEL_RESULT_AFTER_EDIT)},
     "means": {"en": "one proposed draft: 8000 CAD thousands re-converted at the stated 1.6 = 5 USD millions; PAY becomes paid (0.5 left); saving the same file again adds nothing. "
                     "The workbook's own Result!B1 stays -0.125 because it reads the protected converted value 4.375 (FX!L11), not the edited amount: YUCLAW ignores that cached figure and recomputes",
               "fr": "un brouillon proposé : 8000 milliers de CAD reconvertis au taux indiqué de 1,6 = 5 millions d’USD ; PAY devient payé (reste 0,5) ; enregistrer de nouveau le même fichier n’ajoute rien. "
                     "Le Result!B1 du classeur reste à -0,125 car il lit la valeur convertie protégée 4,375 (FX!L11), pas le montant modifié : YUCLAW ignore ce chiffre en cache et recalcule"}},
    {"id": "FX-FR-RATE", "kind": "CHANGED_RATE", "lang": "fr", "specimen": "FX_FR.xlsx", "edit": {"cell": "FX!A7", "from": "0.8", "to": "0.75", "protected": True},
     "expected_yuclaw": REFUSE("FX!A7"), "require_recalculation": False, "means": None},
    {"id": "FX-FR-CURRENCY", "kind": "CHANGED_CURRENCY", "lang": "fr", "specimen": "FX_FR.xlsx", "edit": {"cell": "Inputs!D4", "from": "CAD", "to": "USD", "protected": True},
     "expected_yuclaw": REFUSE("Inputs!D4"), "require_recalculation": False,
     "means": {"en": "a changed currency is refused (never read as the plan currency) and nothing is created",
               "fr": "une devise modifiée est refusée (jamais lue comme la devise du plan) et rien n’est créé"}},
    {"id": "FX-FR-AMOUNT", "kind": "CHANGED_EDITABLE_AMOUNT", "lang": "fr", "specimen": "FX_FR.xlsx", "edit": {"cell": "Inputs!F4", "from": "7000", "to": "8000", "protected": False},
     "expected_yuclaw": DRAFT, "require_recalculation": True, "expected_workbook_cache": {"Result!B1": fx(EXCEL_RESULT_AFTER_EDIT)}, "means": None}]
for a_ in ACTIONS:
    a_["return_file"] = a_["id"] + ".xlsx"
    if a_["means"] is None:
        a_["means"] = next(b["means"] for b in ACTIONS if b["kind"] == a_["kind"] and b["means"])


# ---------------------------------------------------------------------------------------------------------- runs INSIDE the build
class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def _plan():
    from v9.delta import fplan as FP
    pools = [dict(FP._pool("7000"), currency="CAD", unit="CAD thousands"), FP._pool("2", key="usd", label="USD account")]
    p = FP._base("R03-50 wb FX handoff (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD millions", currency="USD", semantics=V41, horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("RENT", 1, "400", label="Rent (FICTIONAL, EUR)"), date="2027-02-15", currency="EUR", unit="EUR thousands"),
                        dict(FP._ob("PAY", 2, "6", label="Note payment (FICTIONAL, USD)"), date="2027-03-31")]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in RATES]}
    return p


def _tree_digest(root: pathlib.Path) -> str:
    h = hashlib.sha256()
    for p in sorted(x for x in root.rglob("*") if x.is_file() and "__pycache__" not in x.parts):
        h.update(p.relative_to(root).as_posix().encode() + b"\0" + sha(p.read_bytes()).encode() + b"\n")
    return h.hexdigest()


def _identity(mode: str) -> dict:
    import v9
    root = pathlib.Path(v9.__file__).resolve().parent; ver = None
    try:
        from importlib import metadata as md
        for n in ("yuclaw", "yuclaw-private", "yuclaw_private"):
            try:
                ver = {"distribution": n, "version": md.version(n)}; break
            except md.PackageNotFoundError:
                continue
    except Exception:                                                             # noqa: BLE001
        pass
    return {"mode": mode, "python": sys.executable, "python_version": sys.version.split()[0], "v9_package": str(root), "v9_tree_sha256": _tree_digest(root), "distribution": ver,
            "note": "the bundle is bound to these bytes: rebuild it for any other build; results never transfer to changed bytes"}


def _build(out: pathlib.Path, mode: str):
    from v9.delta import fplan as FP, research as R, rproject as P, wbfund as WB
    ws = out / "workspace"; ws.mkdir(parents=True); d = Desk(ws)
    R.mark_isolated(ws, "R03-50 wb FX native handoff (FICTIONAL)")
    proj = P.create(d, name="FX handoff (FICTIONAL)", question="Do the listed payments get paid when foreign amounts are converted at the stated rates? (FICTIONAL)")
    plan = _plan(); rec = FP.save(d, plan, FP.preview(plan)["token"], project=proj["id"])
    (out / "specimens").mkdir(); exports = {}
    for lang in ("en", "fr"):
        ex = WB.export(d, rec, project=proj["id"], editable=["ops", "PAY"], lang=lang, folder=ws / "exports")
        b = ex["body"]; data = (ws / "exports" / b["file"]).read_bytes(); name = f"FX_{lang.upper()}.xlsx"
        (out / "specimens" / name).write_bytes(data)
        exports[name] = {"export_id": b["export_id"], "record": ex["id"], "template": b["template"], "sha256": sha(data), "editable": [[a["cell"], a["item"], a["unit"]] for a in b["allowlist"]],
                         "fx_protected_cells": b["fx"]["protected_cells"], "rates": b["fx"]["rates"], "conversions": b["fx"]["conversions"], "names": {k: v for k, v in b["names"].items() if k.startswith("FXV")}, "formulas": b["formulas"]}
    run = FP.run(plan)
    src = {"schema": "r0350-wb-fx-source-records/1", "label": "FICTIONAL: no real company, account, rate or instrument", "plan_record": {"id": rec["id"], "revision": rec["revision"]}, "plan": plan,
           "rates_stated": RATES, "engine_conversions": run.get("fx_conversions"), "engine_claim": run.get("claim"),
           "hand_arithmetic": {"ops_usd_millions": fx(OPS_USD), "rent_usd_millions": fx(RENT_USD), "before_balance": fx(BEFORE), "ops_after_edit_usd_millions": fx(OPS_EDIT_USD), "after_balance": fx(AFTER)}}
    (out / "SOURCE_RECORDS.json").write_text(json.dumps(src, indent=1, ensure_ascii=False) + "\n")
    ident = _identity(mode); (out / "BUILD_IDENTITY.json").write_text(json.dumps(ident, indent=1) + "\n")
    exp = {"schema": "r0350-wb-fx-expected/1", "written": "before any return existed (hand arithmetic in r0350_wb_fx_handoff.py, Fraction)", "build": ident,
           "workspace": {"project": proj["id"], "plan": rec["id"]}, "specimens": exports, "outcomes": ["AS_EXPECTED", "DIFFERENT", "NOT_RECALCULATED", "NOT_RETURNED"], "actions": ACTIONS,
           "finding_for_lead": "FXV_* names point at PROTECTED literal converted values (FX!L11, FX!L12): after a person edits the foreign amount Inputs!F4, the workbook's own Result!B1 "
                               "does not follow the edit (stays -0.125) while YUCLAW recomputes 0.5 from the edited amount at the stated rate. YUCLAW ignores the cache (IGNORED_UNTRUSTED). "
                               "Recorded as owner/lead item WB-FX-STALE-RESULT; not changed by this tool."}
    (out / "EXPECTED.json").write_text(json.dumps(exp, indent=1, ensure_ascii=False) + "\n")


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


def _standins(bundle: pathlib.Path, out: pathlib.Path):
    """Two SOFTWARE_STAND_IN sets: 'correct' (each action done as the procedure says; a cached result injected where a recalculation is
    required) and 'negative' (planted: a RATE file with the amount edited instead, an AMOUNT file with no cached result, an unchanged
    specimen, one action not returned)."""
    exp = json.loads((bundle / "EXPECTED.json").read_text())
    good, bad = out / "correct", out / "negative"; good.mkdir(parents=True); bad.mkdir(parents=True); plant = {}
    for a in exp["actions"]:
        spec = (bundle / "specimens" / a["specimen"]).read_bytes(); e = a["edit"]
        b = _edited(spec, {e["cell"]: e["to"]})
        if a["require_recalculation"]:
            b = inject_cache(b, "Result!B1", a["expected_workbook_cache"]["Result!B1"])
        (good / a["return_file"]).write_bytes(b)
    for a in exp["actions"]:
        spec = (bundle / "specimens" / a["specimen"]).read_bytes()
        if a["id"] == "FX-EN-RATE":
            (bad / a["return_file"]).write_bytes(_edited(spec, {"Inputs!F4": "8000"})); plant[a["id"]] = "DIFFERENT"          # the amount edited instead of the rate
        elif a["id"] == "FX-EN-AMOUNT":
            (bad / a["return_file"]).write_bytes(_edited(spec, {"Inputs!F4": "8000"})); plant[a["id"]] = "NOT_RECALCULATED"   # saved by software that does not calculate
        elif a["id"] == "FX-FR-AMOUNT":
            (bad / a["return_file"]).write_bytes(spec); plant[a["id"]] = "NOT_RECALCULATED"                                      # never opened and saved
        elif a["id"] == "FX-EN-UNIT":
            plant[a["id"]] = "NOT_RETURNED"
        elif a["id"] == "FX-FR-CURRENCY":
            (bad / a["return_file"]).write_bytes(_edited(spec, {"Inputs!E4": "CAD millions"})); plant[a["id"]] = "DIFFERENT"     # the unit changed instead of the currency: refused, but naming Inputs!E4
        else:
            (bad / a["return_file"]).write_bytes(_edited(spec, {"FX!B6": "AUD"})); plant[a["id"]] = "DIFFERENT"                 # the currency of another rate changed instead (refused, naming FX!B6)
    (out / "PLANTED.json").write_text(json.dumps({"label": "SOFTWARE_STAND_IN (openpyxl edits; cached results injected by XML edit); never Excel", "negative_expected": plant}, indent=1) + "\n")


# ------------------------------------------------------------------------------------------------------------ outer (any python)
def _runner(py, repo):
    env = dict(os.environ)
    if repo:
        env["PYTHONPATH"] = str(pathlib.Path(repo).resolve()); cmd, mode = [py, "-B"], "SOURCE_CHECKOUT"
    else:
        env.pop("PYTHONPATH", None); cmd, mode = [py, "-I", "-B"], "INSTALLED"
    _preflight(cmd, env, mode, repo)
    return cmd, env, mode


_PROBE = ("import importlib, json, sys\nout = {}\nfor m in ('v9.delta', 'openpyxl'):\n    try:\n        out[m] = importlib.import_module(m).__file__\n"
          "    except ImportError as exc:\n        out[m] = None; out[m + ':missing'] = exc.name\nprint(json.dumps(out))\n")


def _preflight(cmd, env, mode, repo):
    """R03-52 xv (XV-FXH-MODE-01): before anything is written, the target interpreter must provide the build the bundle will name:
    v9 and openpyxl importable (else TARGET_PYTHON_MISSING_MODULE), and in SOURCE_CHECKOUT mode v9 imported from inside that source tree
    (else SOURCE_CHECKOUT_WITHOUT_PRODUCT: a PYTHONPATH without the product lets the interpreter fall back to its own installed copy,
    which would be labelled SOURCE_CHECKOUT). Exit 2, one plain line, no traceback."""
    r = subprocess.run(cmd + ["-c", _PROBE], env=env, capture_output=True, text=True, timeout=300, cwd="/")
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        print(f"TARGET_PYTHON_UNUSABLE: {cmd[0]} did not answer the module check (exit {r.returncode}). Nothing was written.", file=sys.stderr); raise SystemExit(2)
    for m in ("v9.delta", "openpyxl"):
        if not got.get(m):
            print(f"TARGET_PYTHON_MISSING_MODULE: {cmd[0]} cannot import {got.get(m + ':missing') or m} (needed: {m}). Install the candidate into this "
                  f"interpreter (install.sh), or pass --source-checkout with a source tree that holds the product. Nothing was written.", file=sys.stderr)
            raise SystemExit(2)
    if mode == "SOURCE_CHECKOUT":
        tree = pathlib.Path(repo).resolve(); v9 = pathlib.Path(got["v9.delta"]).resolve()
        if tree not in v9.parents:
            print(f"SOURCE_CHECKOUT_WITHOUT_PRODUCT: --source-checkout {tree} does not hold the product; {cmd[0]} imports v9 from {v9.parents[1]}. "
                  f"Run without --source-checkout to build from that installed copy (mode INSTALLED). Nothing was written.", file=sys.stderr)
            raise SystemExit(2)


def procedure(lang: str, exp: dict) -> str:
    en = lang == "en"; L = []
    L.append("# " + ("FX exports: native Excel return procedure (R03-50)" if en else "Exports FX : procédure de retour dans Excel (R03-50)"))
    L.append("")
    L.append(("FICTIONAL figures only. Bound to the build in BUILD_IDENTITY.json; do not use these files with another build. "
              "Every action is NOT_RUN until a person performs it. Software stand-ins made on Linux are not Excel evidence.") if en else
             ("Chiffres FICTIFS uniquement. Lié à la version décrite dans BUILD_IDENTITY.json ; n’utilisez pas ces fichiers avec une autre version. "
              "Chaque action reste NOT_RUN tant qu’une personne ne l’a pas faite. Les substituts logiciels produits sous Linux ne sont pas des preuves Excel."))
    L.append("")
    L.append("## " + ("Before you start" if en else "Avant de commencer"))
    L.append(("1. Check every file against SHA256SUMS (`shasum -a 256 -c SHA256SUMS` on a Mac).\n2. Open a COPY of the specimen, never the shipped file; save each return under the exact name given below, in one folder `returned/`.\n"
              "3. The sheets are protected without a password. When a step changes a protected cell, first type into it and note whether Excel blocks you; then use Review › Unprotect Sheet, make the change, and save.\n"
              "4. In every action: press Calculate Now (Formulas › Calculate Now, or Cmd+=) before saving, then File › Save As › Excel Workbook (.xlsx).") if en else
             ("1. Vérifiez chaque fichier avec SHA256SUMS (`shasum -a 256 -c SHA256SUMS` sur Mac).\n2. Ouvrez une COPIE du spécimen, jamais le fichier livré ; enregistrez chaque retour sous le nom exact indiqué ci-dessous, dans un dossier `returned/`.\n"
              "3. Les feuilles sont protégées sans mot de passe. Quand une étape modifie une cellule protégée, essayez d’abord de taper dedans et notez si Excel vous en empêche ; puis utilisez Révision › Ôter la protection de la feuille, faites la modification et enregistrez.\n"
              "4. Pour chaque action : appuyez sur Calculer maintenant (Formules › Calculer maintenant, ou Cmd+=) avant d’enregistrer, puis Fichier › Enregistrer sous › Classeur Excel (.xlsx)."))
    L.append("")
    L.append("## " + ("Actions" if en else "Actions"))
    for a in exp["actions"]:
        e = a["edit"]
        L.append(f"### {a['id']} ({a['kind']})")
        L.append((f"- Specimen: `specimens/{a['specimen']}`\n- Change `{e['cell']}` from `{e['from']}` to `{e['to']}`" + (" (protected cell: see step 3)" if e["protected"] else " (editable cell)") +
                  f"\n- Save as: `returned/{a['return_file']}`\n- What YUCLAW must do: {a['means']['en']}") if en else
                 (f"- Spécimen : `specimens/{a['specimen']}`\n- Modifiez `{e['cell']}` de `{e['from']}` à `{e['to']}`" + (" (cellule protégée : voir l’étape 3)" if e["protected"] else " (cellule modifiable)") +
                  f"\n- Enregistrez sous : `returned/{a['return_file']}`\n- Ce que YUCLAW doit faire : {a['means']['fr']}"))
        if a["require_recalculation"]:
            v = a["expected_workbook_cache"]["Result!B1"]
            L.append((f"- After Calculate Now, write down what Excel shows in `Result!B1` (expected by the workbook's own arithmetic: {v})." if en else
                      f"- Après Calculer maintenant, notez ce qu’Excel affiche dans `Result!B1` (attendu par l’arithmétique propre du classeur : {v.replace('.', ',')} en région française)."))
        L.append("")
    L.append("## " + ("Returning the files" if en else "Retour des fichiers"))
    L.append(("Send back the folder `returned/` and RESULT_TEMPLATE.json with the `excel_observation` of each action filled in by you (what Excel showed, whether it blocked a protected cell, Excel version, macOS version, region). "
              "Do not fill `checker_outcome`: it is written by `r0350_wb_fx_check.py BUNDLE returned/ OUT.json` run with the build's own python. A missing file reads NOT_RETURNED; a file that was never recalculated reads NOT_RECALCULATED.") if en else
             ("Renvoyez le dossier `returned/` et RESULT_TEMPLATE.json avec, pour chaque action, le champ `excel_observation` rempli par vous (ce qu’Excel a affiché, s’il a bloqué une cellule protégée, version d’Excel, version de macOS, région). "
              "Ne remplissez pas `checker_outcome` : il est écrit par `r0350_wb_fx_check.py BUNDLE returned/ OUT.json` lancé avec le python de la version. Un fichier absent donne NOT_RETURNED ; un fichier jamais recalculé donne NOT_RECALCULATED."))
    L.append("")
    if not en:                                                                    # French typography: a no-break space before : ; ? !
        L.append("En région française, saisissez les décimales avec une virgule (par exemple `0,75` pour `0.75`) ; YUCLAW lit la cellule modifiée telle qu’Excel l’enregistre.")
        L.append("")
        return re.sub(r" ([:;?!])(?=\s|$)", "\u00a0\\1", "\n".join(L))
    return "\n".join(L)


def build(py, out: pathlib.Path, repo=None) -> dict:
    if out.exists():
        raise SystemExit(f"{out} exists; nothing written")
    cmd, env, mode = _runner(py, repo)
    r = subprocess.run(cmd + [str(pathlib.Path(__file__).resolve()), "_build", str(out), mode], env=env, capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise SystemExit(f"build failed in the target python:\n{r.stderr[-3000:]}")
    shutil.copy2(CHECKER, out / CHECKER.name)
    exp = json.loads((out / "EXPECTED.json").read_text())
    for lang in ("en", "fr"):
        (out / f"PROCEDURE_{lang.upper()}.md").write_text(procedure(lang, exp))
    tmpl = {"schema": "r0350-wb-fx-results/1", "build": exp["build"], "status": "NOTHING_RUN",
            "rule": "checker_outcome is written only by the checker; excel_observation only by the person who used Excel. A software stand-in is never an excel_observation.",
            "actions": [{"id": a["id"], "return_file": a["return_file"], "status": "NOT_RUN", "checker_outcome": None,
                         "excel_observation": {"person": "", "date": "", "excel_version": "", "macos_version": "", "region_format": "", "blocked_protected_cell": None, "result_b1_shown": "", "what_excel_showed": ""}} for a in exp["actions"]]}
    (out / "RESULT_TEMPLATE.json").write_text(json.dumps(tmpl, indent=1, ensure_ascii=False) + "\n")
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (out / "SHA256SUMS").write_text("".join(f"{sha(p.read_bytes())}  {p.relative_to(out).as_posix()}\n" for p in files))
    return exp


def standins(py, bundle: pathlib.Path, out: pathlib.Path, repo=None) -> dict:
    """Make the SOFTWARE_STAND_IN sets in the target python, run the bundle's checker on both, and compare with what was planted."""
    cmd, env, _mode = _runner(py, repo)
    r = subprocess.run(cmd + [str(pathlib.Path(__file__).resolve()), "_standins", str(bundle), str(out)], env=env, capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise SystemExit(f"stand-ins failed:\n{r.stderr[-3000:]}")
    res = {}
    for s_ in ("correct", "negative"):
        o = out / f"CHECK_{s_}.json"
        r = subprocess.run(cmd + [str(bundle / CHECKER.name), str(bundle), str(out / s_), str(o), "--label", "SOFTWARE_STAND_IN"], env=env, capture_output=True, text=True, timeout=900)
        if r.returncode:
            raise SystemExit(f"checker failed on {s_}:\n{r.stderr[-3000:]}")
        res[s_] = {x["id"]: x["outcome"] for x in json.loads(o.read_text())["results"]}
    plant = json.loads((out / "PLANTED.json").read_text())["negative_expected"]
    verdict = {"label": "SOFTWARE_STAND_IN (never Excel)", "correct": res["correct"], "negative": res["negative"], "negative_planted": plant,
               "correct_all_as_expected": all(v == "AS_EXPECTED" for v in res["correct"].values()), "negative_as_planted": res["negative"] == plant}
    (out / "STANDIN_VERDICT.json").write_text(json.dumps(verdict, indent=1) + "\n")
    return verdict


def main(argv):
    if argv and argv[0] == "_build":
        _build(pathlib.Path(argv[1]), argv[2]); return 0
    if argv and argv[0] == "_standins":
        _standins(pathlib.Path(argv[1]), pathlib.Path(argv[2])); return 0
    opt = {}
    for k in ("--python", "--source-checkout"):
        if k in argv:
            i = argv.index(k); opt[k] = argv[i + 1]; del argv[i:i + 2]
    if not argv or "--python" not in opt:
        print(__doc__); return 2
    if argv[0] == "build" and len(argv) == 2:
        exp = build(opt["--python"], pathlib.Path(argv[1]).resolve(), opt.get("--source-checkout")); print(json.dumps({"bundle": argv[1], "actions": len(exp["actions"]), "mode": exp["build"]["mode"]})); return 0
    if argv[0] == "standins" and len(argv) == 3:
        v = standins(opt["--python"], pathlib.Path(argv[1]).resolve(), pathlib.Path(argv[2]).resolve(), opt.get("--source-checkout")); print(json.dumps(v))
        return 0 if v["correct_all_as_expected"] and v["negative_as_planted"] else 1
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
