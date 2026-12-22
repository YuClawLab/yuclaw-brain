"""R03-52 xw (worker, Claude; developer evidence, not independent, not native): the successor of r0351_wb_fx_handoff.py, bound to EXACT
wheel bytes. R03-52 changes: Result!B1 is the guarded exact formula (ROUND to the plan's step 1/800000000), so the workbook's expected B1 is
EXACT (the nearest double of the exact value) for every amount of the table; per-language rows (file, sheet, cell, start value, text to type,
expected display, expected YUCLAW outcome, no-write assertions); a MANIFEST of original and returned hashes kept OUTSIDE the bundle
(--manifest); no earlier candidate name may survive anywhere in the bundle (exit 6); automated-only French threshold parity actions; the
observation form records OS, language, region, Excel version and build, calculation mode, Calculate Now and "precision as displayed" (ON
stops the action); the checker flags duplicate and unexpected returned files; `cases` runs the validator cases (wrong build, missing file,
duplicate file, missing calculation, wrong currency, altered formula, valid edited input). It writes an EXCEL_HANDOFF folder for one person with Microsoft Excel on a Mac (or Windows), from the INSTALLED build under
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
       r0352_wb_fx_check.py  checker (YUCLAW's answer on each returned file; run with the build's python)
       r0352_wb_fx_validate.py  validator of a filled form (wrong build or hash, missing fields, copied or inferred values, edited expectations)
       BUILD_IDENTITY.json, SHA256SUMS
  5. MANIFEST (--manifest, a path outside OUT) records the wheel, EXPECTED.json, SHA256SUMS and every original file hash; `check` appends
     every returned file's hash and the checker result's hash to it. The validator takes the wheel and EXPECTED.json digests on its
     command line, from that manifest, never from the bundle.

standins: SOFTWARE_STAND_IN returns (openpyxl edits; IEEE-double cached results injected by XML edit) and, with --libreoffice, LIBREOFFICE
returns recalculated through the product's confined path; both run through the bundle's checker. Never Excel evidence.

usage:
  python3 r0352_wb_fx_handoff.py build    --wheel WHEEL --sha256 HEX --python PY --manifest MANIFEST.json OUT_DIR
  python3 r0352_wb_fx_handoff.py standins --wheel WHEEL --sha256 HEX --python PY BUNDLE_DIR STANDIN_DIR [--libreoffice]
  python3 r0352_wb_fx_handoff.py check    --wheel WHEEL --sha256 HEX --python PY --manifest MANIFEST.json BUNDLE_DIR RETURNED_DIR OUT.json [--label L]
  python3 r0352_wb_fx_handoff.py cases    --wheel WHEEL --sha256 HEX --python PY --manifest MANIFEST.json BUNDLE_DIR CASES_DIR [--other-python PY2]"""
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
CHECKER = HERE / "r0352_wb_fx_check.py"; VALIDATOR = HERE / "r0352_wb_fx_validate.py"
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


STEP = F(1, 800000000)                              # the plan's exact step: gcd of 1/160000000 (ops: 0.00001 CAD thousands), 1/10^8 (PAY), 2, 1/2
assert all((bal(x) / STEP).denominator == 1 for x in ("7000", "7199.99999", "7200", "7200.00001", "8000"))


def sheet_value(typed: str) -> dict:
    """What the workbook's own Result!B1 and FX!L11 hold after a recalculation. Result!B1 = ROUND(sum*800000000,0)/800000000: every value
    of the table is a whole number of steps, so B1 is the nearest double of the EXACT value (its text may carry up to 17 digits).
    FX!L11 = one division by the exact literal 1600: exact when the IEEE double is exact, else the exact value with 1E-15 and its sign."""
    b, l_ = bal(typed), ops_usd(typed)
    out = {"Result!B1": {"exact": dec(b), "nearest_double": True, "sign": (b > 0) - (b < 0)}}
    out["FX!L11"] = {"exact": dec(l_)} if F(float(F(typed)) / 1600.0) == l_ else {"approx": dec(l_), "tolerance": "1E-15", "sign": (l_ > 0) - (l_ < 0)}
    return out


def display(v: dict, lang: str) -> str:
    """Excel's General format in a standard-width column (at most 11 characters; scientific with 2 decimals below 1E-4), in the
    language's decimal mark. Indicative for the person; the checker compares the stored value, never this text."""
    x = F(v["exact"] if "exact" in v else v["approx"])
    if x == 0:
        t = "0"
    elif abs(x) < F(1, 10000):
        m, e = f"{float(x):.2E}".split("E"); m = m.rstrip("0").rstrip("."); t = f"{m}E{e[0]}{e[1:].zfill(2)}"
    else:
        ip = len(str(abs(int(x)))); room = 11 - ip - (1 if x < 0 else 0) - 1
        t = f"{float(x):.{max(room, 0)}f}".rstrip("0").rstrip(".") if room > 0 else str(round(x))
    return t if lang == "en" else t.replace(".", ",")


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


NO_WRITE_REFUSED = {"drafts_created": 0, "workspace_files_changed": 0, "bundle_workspace_unchanged": True, "specimen_unchanged": True}
NO_WRITE_DRAFT = {"drafts_created": 1, "drafts_after_repeat": 1, "bundle_workspace_unchanged": True, "specimen_unchanged": True,
                  "note": "the proposed draft is written only in the checker's throw-away COPY of the workspace; the bundle and the specimen are never written"}


def _act(i, kind, lang, cell, frm, to, protected, expected, recalc=False, automated_only=False):
    typed = to if lang == "en" else to.replace(".", ",")
    sheet, ref = cell.split("!")
    a = {"id": i, "kind": kind, "lang": lang, "specimen": f"FX_{lang.upper()}.xlsx", "return_file": i + ".xlsx", "edit": {"cell": cell, "from": frm, "to": to, "protected": protected},
         "row": {"file": f"specimens/FX_{lang.upper()}.xlsx", "sheet": sheet, "cell": ref, "start_value": frm, "type_exactly": typed,
                 "expected_display_after_calculate_now": None, "expected_yuclaw_state": expected["state"],
                 "no_write": NO_WRITE_REFUSED if expected["state"] == "REFUSED" else NO_WRITE_DRAFT},
         "expected_yuclaw": expected, "require_recalculation": recalc, "means": MEANS[kind]}
    if recalc:
        a["expected_workbook_after_calculation"] = sheet_value(to)
        a["row"]["expected_display_after_calculate_now"] = {k: display(v, lang) for k, v in a["expected_workbook_after_calculation"].items()}
    if automated_only:
        a["automated_only"] = "stand-in parity check; not a person's action and not on the observation form"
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
PARITY = [_act("FX-FR-THRESHOLD-BELOW", "CHANGED_EDITABLE_AMOUNT", "fr", "Inputs!F4", "7000", "7199.99999", False, draft("7199.99999"), True, True),
          _act("FX-FR-THRESHOLD-EQUAL", "CHANGED_EDITABLE_AMOUNT", "fr", "Inputs!F4", "7000", "7200", False, draft("7200"), True, True),
          _act("FX-FR-THRESHOLD-ABOVE", "CHANGED_EDITABLE_AMOUNT", "fr", "Inputs!F4", "7000", "7200.00001", False, draft("7200.00001"), True, True)]
EARLIER_NAME = re.compile(rb"R03-(?!52(?!\d))\d\d(?!\d)|[rR]03(?!52)\d\d(?!\d)")
FIRST_DISPLAY = {"Result!B1": {"exact": dec(bal("7000")), "note": "after Calculate Now on an unedited copy; the exported file stores no cached result"}, "FX!L11": {"exact": dec(ops_usd("7000"))}}


# ---------------------------------------------------------------------------------------------------------- runs INSIDE the build
class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def _plan():
    from v9.delta import fplan as FP
    pools = [dict(FP._pool("7000"), currency="CAD", unit="CAD thousands"), FP._pool("2", key="usd", label="USD account")]
    p = FP._base("R03-52 xw FX handoff (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD millions", currency="USD", semantics=V41, horizon_end="2027-12-31")
    p["label"] = "FICTIONAL (R03-52 xw FX handoff): no real company, account, rate or instrument"     # the library fixture label names an earlier run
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
    R.mark_isolated(ws, "R03-52 xw FX native handoff (FICTIONAL)")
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
    (out / "SOURCE_RECORDS.json").write_text(json.dumps({"schema": "r0352-wb-fx-source-records/1", "label": "FICTIONAL: no real company, account, rate or instrument", "plan_record": {"id": rec["id"], "revision": rec["revision"]},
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
    """The IEEE doubles a spreadsheet computes for FX!L11 and the guarded Result!B1 (sum left to right in the exported operand order, times
    800000000, ROUND half away from zero, divided by 800000000)."""
    import math
    l_ = float(F(typed.replace(",", "."))) / 1600.0; x = (l_ + 2.0 - 0.5 - 6.0) * 800000000.0
    r = math.copysign(math.floor(abs(x) + 0.5), x); b = r / 800000000.0
    return {"FX!L11": repr(l_), "Result!B1": repr(b if b != 0 else 0.0)}


def _standins(bundle: pathlib.Path, out: pathlib.Path, libreoffice: bool):
    exp = json.loads((bundle / "EXPECTED.json").read_text()); spec = lambda a: (bundle / "specimens" / a["specimen"]).read_bytes()  # noqa: E731
    good, bad = out / "correct", out / "negative"; good.mkdir(parents=True); bad.mkdir(parents=True); plant = {}
    for a in exp["actions"] + exp["automated_parity"]:
        e = a["edit"]; b = _edited(spec(a), {e["cell"]: a["row"]["type_exactly"]})
        for ref, v in _double(a["row"]["type_exactly"] if e["cell"] == "Inputs!F4" else "7000").items():   # a saved Excel file stores its results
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
            (bad / a["return_file"]).write_bytes(_edited(s_, {"FX!B6": {"FX-FR-RATE": "AUD", "FX-FR-CURRENCY": "GBP"}.get(a["id"], "JPY")})); plant[a["id"]] = "DIFFERENT"   # another protected FX cell changed instead
    for a in exp["automated_parity"]:
        plant[a["id"]] = "NOT_RETURNED"
    meta = {"label": "SOFTWARE_STAND_IN (openpyxl edits; IEEE-double cached results injected by XML edit); never Excel", "negative_expected": plant}
    if libreoffice:                                                                       # LibreOffice through the product's confined path
        lo = out / "libreoffice"; lo.mkdir(); runs = {}
        code = ("import json,pathlib,sys\nfrom v9.delta import xlupdate as X\nw=pathlib.Path(sys.argv[1])\n"
                "r=X.recalc((w/'in.xlsx').read_bytes(), w, read_names=('ARITH_END','FXV_OPS'))\n"
                "print(json.dumps({k:r.get(k) for k in ('status','recalc_state','isolation','reason','values')}, default=str))")
        for a in exp["actions"] + exp["automated_parity"]:
            if not a["require_recalculation"]:
                continue
            loc = "fr_FR.UTF-8" if a["lang"] == "fr" else "C.UTF-8"                    # the region format the workbook is written for
            w = out / "lo_work" / a["id"]; w.mkdir(parents=True); (w / "in.xlsx").write_bytes(_edited(spec(a), {a["edit"]["cell"]: a["row"]["type_exactly"]}))
            env = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": loc, "LC_ALL": loc, "TMPDIR": os.environ.get("TMPDIR", "/tmp")}
            pr = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(w)], env=env, capture_output=True, text=True, timeout=300)
            try:
                runs[a["id"]] = dict(json.loads(pr.stdout.strip().splitlines()[-1]), locale=loc)
            except Exception:                                                     # noqa: BLE001
                runs[a["id"]] = {"status": "HARNESS_ERROR", "locale": loc, "stderr": pr.stderr[-600:]}
            f = w / "recalc" / "book.xlsx"
            if f.exists():
                (lo / a["return_file"]).write_bytes(f.read_bytes())
        meta["libreoffice"] = {"label": "LIBREOFFICE (not Excel): files saved by LibreOffice after recalculation under the network-denied filter, in the workbook's own region format",
                               "runs": runs}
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
    o = {"performed": None, "person": "", "date_utc": "", "os": "", "os_version": "", "ui_language": "", "region_format": "", "excel_version": "", "excel_build": "",
         "calculation_mode_before": "", "calculate_now_pressed": None, "precision_as_displayed_checked": None, "protected_view_banner": None,
         "copy_sha256_before_opening": "", "first_display_result_b1_after_calculate": "", "typing_blocked_before_unprotect": None, "unprotect_needed": None,
         "result_b1_after_edit_before_calculate": "", "result_b1_after_calculate_now": "", "fx_l11_after_calculate_now": "", "fx_l11_formula_bar": "",
         "saved_as": "", "result_b1_after_reopen": "", "fx_l11_after_reopen": "", "returned_file_sha256": "", "warnings_seen": "", "notes": ""}
    return o


def procedure(lang: str, exp: dict) -> str:
    en = lang == "en"; L = []; nb = " "
    t = (lambda e, f: e if en else f)
    L.append("# " + t("FX exports: native Excel return procedure (R03-52)", "Exports FX : procédure de retour dans Excel (R03-52)"))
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
               "c. FIRST, before any change, record: `os` (macOS or Windows) and `os_version`; `ui_language` (Excel's menu language); `region_format` (System Settings › General › Language & Region on a Mac); "
               "`excel_version` and `excel_build` (Excel › About Excel); the calculation mode (Excel › Settings › Calculation on a Mac; File › Options › Formulas on Windows): Automatic, Automatic except tables, or Manual. Do not change it. "
               "In the same place, check that \"Set precision as displayed\" is OFF and record `precision_as_displayed_checked` (false when off). If it is ON: record true and STOP this action; do not turn it off in that copy.\n"
               "d. Press Calculate Now (Formulas › Calculate Now; Cmd+= on a Mac, F9 on Windows) and record `calculate_now_pressed` = true. Record what `Result!B1` shows in `first_display_result_b1_after_calculate`.\n"
               "e. Protection first: click the cell to change and try to type. Record whether Excel blocked you (`typing_blocked_before_unprotect`). For a protected cell, use Review › Unprotect Sheet (no password) and record `unprotect_needed`.\n"
               "f. Type the new value exactly as written, press Return. For an amount action, record `Result!B1` before calculating (`result_b1_after_edit_before_calculate`).\n"
               "g. Press Calculate Now again. Record `Result!B1`, `FX!L11` and the formula bar text of `FX!L11`.\n"
               "h. File › Save As › Excel Workbook (.xlsx) as `returned/<return file>`. Close it. Reopen it and record `Result!B1` and `FX!L11`. Close WITHOUT saving.\n"
               "i. Record the SHA-256 of the returned file. Write what you SAW; never copy a value from EXPECTED.json or from this procedure. Leave a field empty if you did not see it.",
               "a. Copiez le spécimen indiqué dans `work/<ID-ACTION>/` et notez son SHA-256 (`shasum -a 256`) dans `copy_sha256_before_opening` ; il doit être égal à la ligne du spécimen dans SHA256SUMS.\n"
               "b. Ouvrez la copie dans Excel. Notez si un bandeau Mode protégé apparaît. N’activez pas de macros (il n’y en a aucune).\n"
               "c. D’ABORD, avant toute modification, notez : `os` (macOS ou Windows) et `os_version` ; `ui_language` (langue des menus d’Excel) ; `region_format` (Réglages Système › Général › Langue et région sur Mac) ; "
               "`excel_version` et `excel_build` (Excel › À propos d’Excel) ; le mode de calcul (Excel › Réglages › Calcul sur Mac ; Fichier › Options › Formules sous Windows) : Automatique, Automatique sauf les tables, ou Manuel. Ne le changez pas. "
               "Au même endroit, vérifiez que « Définir la précision au format affiché » est DÉSACTIVÉE et notez `precision_as_displayed_checked` (false si désactivée). Si elle est ACTIVÉE : notez true et ARRÊTEZ cette action ; ne la désactivez pas dans cette copie.\n"
               "d. Appuyez sur Calculer maintenant (Formules › Calculer maintenant ; Cmd+= sur Mac, F9 sous Windows) et notez `calculate_now_pressed` = true. Notez ce qu’affiche `Result!B1` dans `first_display_result_b1_after_calculate`.\n"
               "e. La protection d’abord : cliquez sur la cellule à modifier et essayez de taper. Notez si Excel vous en empêche (`typing_blocked_before_unprotect`). Pour une cellule protégée, utilisez Révision › Ôter la protection de la feuille (sans mot de passe) et notez `unprotect_needed`.\n"
               "f. Tapez la nouvelle valeur exactement comme écrit, puis Retour. Pour une action de montant, notez `Result!B1` avant le calcul (`result_b1_after_edit_before_calculate`).\n"
               "g. Appuyez de nouveau sur Calculer maintenant. Notez `Result!B1`, `FX!L11` et le texte de la barre de formule de `FX!L11`.\n"
               "h. Fichier › Enregistrer sous › Classeur Excel (.xlsx) sous `returned/<fichier de retour>`. Fermez-le. Rouvrez-le et notez `Result!B1` et `FX!L11`. Fermez SANS enregistrer.\n"
               "i. Notez le SHA-256 du fichier retourné. Écrivez ce que vous avez VU ; ne recopiez jamais une valeur d’EXPECTED.json ou de cette procédure. Laissez un champ vide si vous ne l’avez pas vu."))
    L.append("")
    L.append("## " + t("Actions", "Actions"))
    for a in exp["actions"]:
        e = a["edit"]; to = a["row"]["type_exactly"]
        L.append(f"### {a['id']} ({a['kind']})")
        L.append(t(f"- Specimen: `specimens/{a['specimen']}`\n- Change `{e['cell']}` from `{e['from']}` to `{to}`" + (" (protected cell: step e)" if e["protected"] else " (editable cell)") +
                   f"\n- Save as: `returned/{a['return_file']}`\n- What YUCLAW must do: {a['means']['en']}",
                   f"- Spécimen : `specimens/{a['specimen']}`\n- Modifiez `{e['cell']}` de `{e['from']}` à `{to}`" + (" (cellule protégée : étape e)" if e["protected"] else " (cellule modifiable)") +
                   f"\n- Enregistrez sous : `returned/{a['return_file']}`\n- Ce que YUCLAW doit faire : {a['means']['fr']}"))
        L.append("")
    L.append("## " + t("Returning the files", "Retour des fichiers"))
    L.append(t("Send back `returned/` and your filled copy of OBSERVATION_FORM.json. Do not run or fill the checker: the lead runs `r0352_wb_fx_check.py` with the build's own python and then "
               "`r0352_wb_fx_validate.py` on your form. A missing file reads NOT_RETURNED; a file never recalculated reads NOT_RECALCULATED; an action you did not do stays `performed: false` with empty fields.",
               "Renvoyez `returned/` et votre copie remplie d’OBSERVATION_FORM.json. Ne lancez pas et ne remplissez pas le vérificateur : le responsable lance `r0352_wb_fx_check.py` avec le python de la version, puis "
               "`r0352_wb_fx_validate.py` sur votre formulaire. Un fichier absent donne NOT_RETURNED ; un fichier jamais recalculé donne NOT_RECALCULATED ; une action non faite reste `performed: false` avec des champs vides."))
    L.append("")
    if not en:
        L.append("En région française, saisissez les décimales avec une virgule (par exemple `7199,99999`) ; YUCLAW lit la cellule modifiée telle qu’Excel l’enregistre.")
        L.append("")
        return re.sub(r" ([:;?!])(?=\s|$)", nb + r"\1", "\n".join(L))
    return "\n".join(L)


def _scan_earlier_names(out: pathlib.Path) -> list:
    """Every earlier run or candidate name (R03-xx / r03xx other than R03-52) anywhere in the bundle, inside xlsx parts included."""
    hits = []
    for p in sorted(x for x in out.rglob("*") if x.is_file()):
        b = p.read_bytes(); parts = [("", b)]
        if b[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                parts = [(n, z.read(n)) for n in z.namelist()]
        for n, data in parts:
            for m in EARLIER_NAME.finditer(data):
                hits.append({"file": p.relative_to(out).as_posix(), "part": n, "text": data[max(0, m.start() - 30):m.end() + 30].decode("utf-8", "replace")})
    return hits


def _manifest_path(m, *inside) -> pathlib.Path:
    m = pathlib.Path(m).resolve()
    for d in inside:
        d = pathlib.Path(d).resolve()
        if m == d or d in m.parents:
            print(json.dumps({"refused": "MANIFEST_INSIDE_BUNDLE_OR_RETURNS", "manifest": str(m), "written": "nothing"})); raise SystemExit(2)
    return m


def rows_md(lang: str, exp: dict) -> str:
    """One line per action in this language: file, sheet, cell, start value, text to type, expected display, YUCLAW's expected state, no-write
    assertions. For the lead and the reviewer; the person records what they SEE, never these values."""
    en = lang == "en"; nb = "\u00a0"
    head = ("# Actions, one row each (R03-52, FICTIONAL)\n\nFor the lead and the reviewer. The person who uses Excel records what they see, never these values.\n\n"
            "| action | file | sheet | cell | start value | type exactly | expected display after Calculate Now | YUCLAW state | no-write assertions |\n|---|---|---|---|---|---|---|---|---|\n") if en else \
           ("# Actions, une ligne chacune (R03-52, FICTIF)\n\nPour le responsable et le relecteur. La personne qui utilise Excel note ce qu’elle voit, jamais ces valeurs.\n\n"
            "| action | fichier | feuille | cellule | valeur de départ | tapez exactement | affichage attendu après Calculer maintenant | état YUCLAW | aucune écriture |\n|---|---|---|---|---|---|---|---|---|\n")
    lines = []
    for a in exp["actions"] + exp["automated_parity"]:
        r = a["row"]
        if a["lang"] != lang:
            continue
        disp = "; ".join(f"{k} {v}" for k, v in (r["expected_display_after_calculate_now"] or {}).items()) or ("—" if en else "—")
        nw = ", ".join(f"{k}={v}" for k, v in r["no_write"].items() if k != "note")
        lines.append(f"| {a['id']}{' (automated only)' if a.get('automated_only') and en else (' (automatique seulement)' if a.get('automated_only') else '')} | `{r['file']}` | {r['sheet']} | {r['cell']} | `{r['start_value']}` | `{r['type_exactly']}` | {disp} | {r['expected_yuclaw_state']} | {nw} |")
    t = head + "\n".join(lines) + "\n"
    return t if en else re.sub(r" ([:;?!])(?=\s|$)", nb + r"\1", t)


def build(wheel, want, py, out: pathlib.Path, manifest) -> dict:
    binding = bind(pathlib.Path(wheel), want, py)
    manifest = _manifest_path(manifest, out)
    if out.exists() or manifest.exists():
        print(json.dumps({"refused": "OUT_OR_MANIFEST_EXISTS", "written": "nothing"})); raise SystemExit(2)
    r = _child(py, "_build", str(out))
    if r.returncode:
        raise SystemExit(f"build failed in the target python:\n{r.stderr[-3000:]}")
    src = json.loads((out / "SOURCE_RECORDS.json").read_text())
    sys.path.insert(0, str(HERE)); import r0352_wb_fx_trace as TR                       # noqa: E402 - the package-XML reader (no product code)
    confirm = []
    for a in ACTIONS + PARITY:                                                          # confirm the intended row in the CURRENT specimen before any edit is published
        book = TR.load((out / "specimens" / a["specimen"]).read_bytes()); sh, ref = a["edit"]["cell"].split("!")
        cell = book["sheets"].get(sh, {}).get(ref) or {}; ok = cell.get("value") == a["edit"]["from"]
        confirm.append({"id": a["id"], "cell": a["edit"]["cell"], "specimen_value": cell.get("value"), "kind": cell.get("kind"), "expected_start": a["edit"]["from"], "confirmed": ok})
    tr = {n: TR.report((out / "specimens" / n).read_bytes()) for n in ("FX_EN.xlsx", "FX_FR.xlsx")}
    graph_ok = all(not t["undefined_or_cyclic"] and any(r["item"] == "ops" and r.get("literal_matches_rate_and_units") and r.get("formula_reads_its_own_input") for r in t["fx_rows"]) for t in tr.values())
    if not all(c["confirmed"] for c in confirm) or not graph_ok:
        (out / "INVALID_BUNDLE").write_text("an action's start value is not in the current specimen, or the formula graph does not trace; do not use\n" + json.dumps(confirm) + "\n"); raise SystemExit(5)
    (out / "SPECIMEN_TRACE.json").write_text(json.dumps({"rows_confirmed": confirm, "formula_graph": tr}, indent=1, ensure_ascii=False) + "\n")
    conv = {c["item"]: c for c in src["engine_conversions"]}
    agree = F(conv["ops"]["plan_amount"]) == ops_usd("7000") and F(conv["RENT"]["plan_amount"]) == RENT_USD and F(str(src["engine_arithmetic"])) == bal("7000")
    live = {n: e["fx_live"] for n, e in src["exports"].items()}
    agree = agree and all(v and v[0]["formula"] == "AMT_POO_OPS/1600" and v[0]["cell"] == "FX!L11" for v in live.values())
    if not agree:
        (out / "INVALID_BUNDLE").write_text("the build's conversions or live formulas disagree with the hand arithmetic; do not use\n"); raise SystemExit(5)
    for p in (CHECKER, VALIDATOR):
        shutil.copy2(p, out / p.name)
    exp = {"schema": "r0352-wb-fx-expected/1", "written": "hand arithmetic in r0352_wb_fx_handoff.py (Fraction) before any return existed", "binding": binding,
           "workspace": src["workspace"], "specimens": src["exports"], "outcomes": ["AS_EXPECTED", "DIFFERENT", "NOT_RECALCULATED", "NOT_RETURNED", "WRONG_BUILD"],
           "first_display": FIRST_DISPLAY, "actions": ACTIONS, "automated_parity": PARITY,
           "excel_cycles": len(ACTIONS), "excel_cycle_note": "one fresh copy per action; the first display is recorded inside each action (no extra cycle)",
           "action_set": {"human_actions": len(ACTIONS), "of_which_protected_cell_refusals": 4, "of_which_amount_edits": 2, "of_which_thresholds": 3,
                          "automated_only": [a["id"] for a in PARITY], "note": "nine Excel actions = six + three thresholds; the French thresholds are checked automatically (stand-ins), not by a person"},
           "recording_rules": {"record_before_any_edit": ["os", "os_version", "ui_language", "region_format", "excel_version", "excel_build", "calculation_mode_before"],
                               "calculate_now": "press Calculate Now after opening and after the edit; record calculate_now_pressed",
                               "precision_as_displayed": "must be OFF; if it is ON, record precision_as_displayed_checked = true and STOP the action (the validator rejects it)"},
           "fields": {"observation_form": "human observation fields only (OBSERVATION_FORM.json)", "checker": "automated fields only (the checker's OUT.json); never copied into the form"}}
    (out / "EXPECTED.json").write_text(json.dumps(exp, indent=1, ensure_ascii=False) + "\n")
    (out / "BUILD_IDENTITY.json").write_text(json.dumps(binding, indent=1) + "\n")
    for lang in ("en", "fr"):
        (out / f"PROCEDURE_{lang.upper()}.md").write_text(procedure(lang, exp))
        (out / f"ROWS_{lang.upper()}.md").write_text(rows_md(lang, exp))
    form = {"schema": "r0352-wb-fx-observations/1", "binding": {"wheel": binding["wheel"], "wheel_sha256": binding["wheel_sha256"]}, "status": "NOTHING_RUN",
            "rule": "filled ONLY by the person who used Excel, with what they saw; empty means not observed. A stand-in is never an observation.",
            "actions": [{"id": a["id"], "return_file": a["return_file"], "observation": _blank_obs(a)} for a in ACTIONS]}
    (out / "OBSERVATION_FORM.json").write_text(json.dumps(form, indent=1, ensure_ascii=False) + "\n")
    hits = _scan_earlier_names(out)
    if hits:
        (out / "INVALID_BUNDLE").write_text("an earlier run or candidate name survives in the bundle; do not use\n" + json.dumps(hits[:20], ensure_ascii=False) + "\n"); raise SystemExit(6)
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (out / "SHA256SUMS").write_text("".join(f"{sha(p.read_bytes())}  {p.relative_to(out).as_posix()}\n" for p in files))
    res = {"bundle": str(out), "wheel": binding["wheel"], "wheel_sha256": binding["wheel_sha256"], "expected_json_sha256": sha((out / "EXPECTED.json").read_bytes()),
           "sha256sums_sha256": sha((out / "SHA256SUMS").read_bytes()), "actions": len(ACTIONS), "automated_parity": len(PARITY), "earlier_names_found": 0}
    manifest.write_text(json.dumps({"schema": "r0352-wb-fx-manifest/1", "kept": "OUTSIDE the bundle; the validator's trusted digests come from here", "build": res,
                                    "originals": {p.relative_to(out).as_posix(): sha(p.read_bytes()) for p in sorted(out.rglob("*")) if p.is_file()}, "returns": []}, indent=1) + "\n")
    return dict(res, manifest=str(manifest), manifest_sha256=sha(manifest.read_bytes()))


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
        verdict["libreoffice_amount_actions_as_expected"] = all(v == "AS_EXPECTED" for k, v in res["libreoffice"].items() if k.split("-")[2] in ("AMOUNT", "THRESHOLD"))
    (out / "STANDIN_VERDICT.json").write_text(json.dumps(verdict, indent=1) + "\n")
    return verdict


def check(wheel, want, py, manifest, bundle: pathlib.Path, returned: pathlib.Path, out: pathlib.Path, label=None) -> dict:
    """Run the bundle's checker with the build's python, then append every returned file's hash (and the checker result's hash) to the
    manifest kept outside the bundle."""
    bind(pathlib.Path(wheel), want, py); manifest = _manifest_path(manifest, bundle, returned)
    env = dict(os.environ); env.pop("PYTHONPATH", None); env.pop("PYTHONHOME", None)
    r = subprocess.run([py, "-I", "-B", str(bundle / CHECKER.name), str(bundle), str(returned), str(out)] + (["--label", label] if label else []), env=env, capture_output=True, text=True, timeout=1800, cwd="/")
    if r.returncode not in (0, 3):
        raise SystemExit(f"checker failed:\n{r.stderr[-3000:]}")
    m = json.loads(manifest.read_text()); res = json.loads(pathlib.Path(out).read_text())
    m["returns"].append({"returned_dir": str(returned), "label": res.get("label"), "files": {p.name: sha(p.read_bytes()) for p in sorted(returned.iterdir()) if p.is_file()} if returned.is_dir() else {},
                         "check_result": str(out), "check_result_sha256": sha(pathlib.Path(out).read_bytes()), "counts": res["counts"]})
    manifest.write_text(json.dumps(m, indent=1) + "\n")
    return res


SYN = {"person": "SYNTHETIC-FORM (Claude worker xw; not a person, not an observation)", "date_utc": "2026-12-21T00:00:00Z", "os": "macOS", "os_version": "SYNTHETIC",
       "ui_language": "SYNTHETIC", "region_format": "SYNTHETIC", "excel_version": "SYNTHETIC", "excel_build": "SYNTHETIC", "calculation_mode_before": "Automatic"}


def _synthetic_form(bundle: pathlib.Path, chk: dict, wheel_sha: str) -> dict:
    """A form filled by software from the returned files the checker read: used ONLY to test the validator; never an observation."""
    exp = json.loads((bundle / "EXPECTED.json").read_text()); res = {r["id"]: r for r in chk["results"]}; rows = []
    for a in exp["actions"]:
        r = res.get(a["id"], {}); wc = r.get("workbook_cached") or {}; b1 = str(wc.get("Result!B1") or ""); l11 = str(wc.get("FX!L11") or "")
        o = dict(SYN, performed=True, precision_as_displayed_checked=False, calculate_now_pressed=True, protected_view_banner=False, typing_blocked_before_unprotect=a["edit"]["protected"],
                 unprotect_needed=a["edit"]["protected"], copy_sha256_before_opening=exp["specimens"][a["specimen"]]["sha256"], first_display_result_b1_after_calculate="-0.125",
                 result_b1_after_edit_before_calculate=b1, result_b1_after_calculate_now=b1, fx_l11_after_calculate_now=l11, fx_l11_formula_bar="=AMT_POO_OPS/1600",
                 saved_as=a["return_file"], result_b1_after_reopen=b1, fx_l11_after_reopen=l11, returned_file_sha256=r.get("sha256") or "", notes="synthetic")
        rows.append({"id": a["id"], "return_file": a["return_file"], "observation": o})
    return {"schema": "r0352-wb-fx-observations/1", "binding": {"wheel_sha256": wheel_sha}, "status": "SYNTHETIC_FORM_NOT_AN_OBSERVATION", "actions": rows}


CASES_EXPECTED = {   # written before any case ran: (target action, checker outcome, validator action status, a reason code the validator must give)
    "valid_edited_input": ("FX-EN-AMOUNT", "AS_EXPECTED", "VALID_OBSERVATION", None),
    "wrong_build": ("FX-EN-AMOUNT", "AS_EXPECTED", "REJECTED", "WRONG_BUILD"),
    "missing_file": ("FX-EN-AMOUNT", "NOT_RETURNED", "REJECTED", "CHECKER_MISMATCH"),
    "duplicate_file": ("FX-EN-AMOUNT", "DUPLICATE", "REJECTED", "CHECKER_MISMATCH"),
    "missing_calculation": ("FX-EN-AMOUNT", "NOT_RECALCULATED", "REJECTED", "MISSING_CALCULATION"),
    "wrong_currency": ("FX-EN-AMOUNT", "DIFFERENT", "VALID_OBSERVATION", None),
    "altered_formula": ("FX-EN-AMOUNT", "DIFFERENT", "VALID_OBSERVATION", None)}


def cases(wheel, want, py, manifest, bundle: pathlib.Path, out: pathlib.Path, other_py=None) -> dict:
    """The validator cases, each on a COPY of the correct stand-in returns with one change; checker and validator run as the lead would."""
    bind(pathlib.Path(wheel), want, py); out.mkdir(parents=True)
    st = out / "standins"; r = _child(py, "_standins", str(bundle), str(st), "0", timeout=1800)
    if r.returncode:
        raise SystemExit(f"stand-ins failed:\n{r.stderr[-3000:]}")
    m = json.loads(pathlib.Path(manifest).read_text()); exp_sha = m["build"]["expected_json_sha256"]; wsha = m["build"]["wheel_sha256"]
    tgt = "FX-EN-AMOUNT.xlsx"; res = {}
    for name, (act, want_chk, want_val, code) in CASES_EXPECTED.items():
        d = out / name; ret = d / "returned"; shutil.copytree(st / "correct", ret)
        if name == "missing_file":
            (ret / tgt).unlink()
        elif name == "duplicate_file":
            shutil.copy2(ret / tgt, ret / "FX-EN-AMOUNT (1).xlsx")
        elif name in ("missing_calculation", "wrong_currency", "altered_formula"):
            cells = {"missing_calculation": {"Inputs!F4": "8000"}, "wrong_currency": {"Inputs!F4": "8000", "Inputs!D4": "USD"},
                     "altered_formula": {"Inputs!F4": "8000", "FX!L11": "=AMT_POO_OPS/1500"}}[name]
            r = _child(py, "_case_file", str(bundle / "specimens" / "FX_EN.xlsx"), str(ret / tgt), json.dumps(cells), "0" if name == "missing_calculation" else "1")
            if r.returncode:
                raise SystemExit(f"case {name} failed:\n{r.stderr[-3000:]}")
        chk_path = d / "CHECK.json"
        check(wheel, want, py, manifest, bundle, ret, chk_path, "SOFTWARE_STAND_IN")
        chk = json.loads(chk_path.read_text())
        form = _synthetic_form(bundle, chk, wsha)
        if name == "missing_calculation":
            o = next(x for x in form["actions"] if x["id"] == act)["observation"]; o["calculate_now_pressed"] = False
            for k in ("result_b1_after_edit_before_calculate", "result_b1_after_calculate_now", "fx_l11_after_calculate_now", "result_b1_after_reopen", "fx_l11_after_reopen"):
                o[k] = "-0.125" if "b1" in k else "4.375"
        (d / "FORM.json").write_text(json.dumps(form, indent=1) + "\n")
        vargs = [sys.executable, "-I", "-B", str(bundle / VALIDATOR.name), str(bundle), str(d / "FORM.json"), str(chk_path), "--wheel-sha256", "0" * 64 if name == "wrong_build" else wsha,
                 "--expected-sha256", exp_sha, str(d / "VALIDATION.json")]
        subprocess.run(vargs, capture_output=True, text=True, timeout=600, cwd="/")
        v = json.loads((d / "VALIDATION.json").read_text()); row = next(x for x in v["actions"] if x["id"] == act)
        got_chk = next(x["outcome"] for x in chk["results"] if x["id"] == act)
        reasons = " ".join(v["global"] + row["reasons"])
        ok = got_chk == want_chk and row["status"] == want_val and (code is None or code in reasons) and (code is not None or not row["reasons"])
        others_ok = all(x["outcome"] == "AS_EXPECTED" for x in chk["results"] if x["id"] != act) if name != "wrong_build" else True
        res[name] = {"target": act, "expected": {"checker": want_chk, "validator": want_val, "reason_code": code}, "got": {"checker": got_chk, "validator": row["status"], "reasons": row["reasons"][:4],
                     "global": v["global"][:3], "product_outcome": row.get("product_outcome")}, "other_actions_as_expected": others_ok, "pass": ok and others_ok}
    if other_py:
        ret = out / "valid_edited_input" / "returned"; o = out / "wrong_build_checker.json"
        env = dict(os.environ); env.pop("PYTHONPATH", None)
        subprocess.run([other_py, "-I", "-B", str(bundle / CHECKER.name), str(bundle), str(ret), str(o)], env=env, capture_output=True, text=True, timeout=1800, cwd="/")
        c = json.loads(o.read_text()) if o.exists() else {"counts": {}}
        res["wrong_build_checker_other_python"] = {"expected": "every action WRONG_BUILD", "got": c.get("counts"),
                                                    "pass": c.get("counts", {}).get("WRONG_BUILD") == len(c.get("results", [])) > 0}
    verdict = {"schema": "r0352-wb-fx-validator-cases/1", "label": "SOFTWARE_STAND_IN returns and SYNTHETIC forms (never Excel, never an observation)", "cases": res,
               "all_pass": all(x["pass"] for x in res.values())}
    (out / "CASES_VERDICT.json").write_text(json.dumps(verdict, indent=1) + "\n")
    return verdict


def _case_file(spec: pathlib.Path, dest: pathlib.Path, cells: dict, with_cache: bool):
    b = _edited(spec.read_bytes(), cells)
    if with_cache:
        for ref, v in _double(cells["Inputs!F4"]).items():
            b = inject_cache(b, ref, v)
    dest.write_bytes(b)


def main(argv):
    if argv and argv[0] == "_case_file":
        _case_file(pathlib.Path(argv[1]), pathlib.Path(argv[2]), json.loads(argv[3]), argv[4] == "1"); return 0
    if argv and argv[0] == "_probe":
        print(json.dumps(_probe())); return 0
    if argv and argv[0] == "_build":
        _build(pathlib.Path(argv[1])); return 0
    if argv and argv[0] == "_standins":
        _standins(pathlib.Path(argv[1]), pathlib.Path(argv[2]), argv[3] == "1"); return 0
    opt = {}; lo = "--libreoffice" in argv
    argv = [a for a in argv if a != "--libreoffice"]
    for k in ("--python", "--wheel", "--sha256", "--manifest", "--label", "--other-python"):
        if k in argv:
            i = argv.index(k); opt[k] = argv[i + 1]; del argv[i:i + 2]
    if not argv or not {"--python", "--wheel", "--sha256"} <= set(opt):
        print(__doc__); return 2
    if argv[0] == "build" and len(argv) == 2 and "--manifest" in opt:
        print(json.dumps(build(opt["--wheel"], opt["--sha256"], opt["--python"], pathlib.Path(argv[1]).resolve(), opt["--manifest"]))); return 0
    if argv[0] == "check" and len(argv) == 4 and "--manifest" in opt:
        r = check(opt["--wheel"], opt["--sha256"], opt["--python"], opt["--manifest"], *(pathlib.Path(x).resolve() for x in argv[1:4]), opt.get("--label")); print(json.dumps(r["counts"]))
        return 3 if r["counts"].get("WRONG_BUILD") else 0
    if argv[0] == "cases" and len(argv) == 3 and "--manifest" in opt:
        v = cases(opt["--wheel"], opt["--sha256"], opt["--python"], opt["--manifest"], pathlib.Path(argv[1]).resolve(), pathlib.Path(argv[2]).resolve(), opt.get("--other-python"))
        print(json.dumps({k: x["pass"] for k, x in v["cases"].items()})); return 0 if v["all_pass"] else 1
    if argv[0] == "standins" and len(argv) == 3:
        v = standins(opt["--wheel"], opt["--sha256"], opt["--python"], pathlib.Path(argv[1]).resolve(), pathlib.Path(argv[2]).resolve(), lo); print(json.dumps(v))
        return 0 if v["correct_all_as_expected"] and v["negative_as_planted"] else 1
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
