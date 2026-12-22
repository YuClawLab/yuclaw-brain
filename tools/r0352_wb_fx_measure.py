"""R03-52 xw (worker, Claude; developer evidence, not independent, NOT Excel, not native): measure the FX funding-workbook decision on an
INSTALLED build against the independent oracle (r0352_wb_fx_oracle.py, stdlib only) -- the application's answer on a returned copy and the
workbook's own value after a LibreOffice recalculation through the product's confined path (labelled LIBREOFFICE; never Excel).

Cases (fictional): the MASTER s5 table (7000, 7199.99999, 7200, 7200.00001, 8000) in the EN workbook and in the FR workbook (FR typed with a
decimal comma, as a French-region person types into the text cell; LibreOffice run once with LANG=C.UTF-8 and once with LANG=fr_FR.UTF-8),
plus two adversarial plans that stress the workbook's own double arithmetic:
  MAGNITUDE  usd pool 1000000002 and PAY 1000000006 USD millions (net obligation still 4.5): the exact boundary is unchanged, but a double
             near 1E9 cannot hold 6.25E-9 (cancellation);
  NONDYADIC  ops 7360, usd pool 0.1, PAY 4.2 (net 0 exactly at 7360): decimal terms with no exact binary form.
Every value is compared with exact Fraction arithmetic written here (never with product output).

usage: <installed python> -I -B r0352_wb_fx_measure.py SCRATCH OUT.json [--no-libreoffice]"""
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import zipfile
from decimal import Decimal as D
from fractions import Fraction as F

HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True


def _load_oracle():
    import importlib.util
    sp = importlib.util.spec_from_file_location("r0352_wb_fx_oracle", HERE / "r0352_wb_fx_oracle.py"); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m


O = _load_oracle()
RATES = [{"unit_ccy": "CAD", "per_ccy": "USD", "rate": "1.6", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"},
         {"unit_ccy": "EUR", "per_ccy": "USD", "rate": "0.8", "date": "2027-01-01", "source": "FICTIONAL rate sheet A"}]
VARIANTS = {"BASE": {"ops": "7000", "usd": "2", "pay": "6", "amounts": list(O.AMOUNTS)},
            "MAGNITUDE": {"ops": "7000", "usd": "1000000002", "pay": "1000000006", "amounts": ["7199.99999", "7200", "7200.00001"]},
            "NONDYADIC": {"ops": "7000", "usd": "0.1", "pay": "4.2", "amounts": ["7359.99999", "7360", "7360.00001"]}}


def exact_net(v: dict, typed: str) -> F:
    return F(D(typed)) / 1600 + F(D(v["usd"])) - F(1, 2) - F(D(v["pay"]))


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def plan(v):
    from v9.delta import fplan as FP
    pools = [dict(FP._pool(v["ops"]), currency="CAD", unit="CAD thousands"), FP._pool(v["usd"], key="usd", label="USD account")]
    p = FP._base("R03-52 xw FX oracle (FICTIONAL)", opening={"as_of": "2027-01-01", "pools": pools})
    p.update(money_unit="USD millions", currency="USD", semantics="yuclaw.fplan-semantics/4.1", horizon_end="2027-12-31")
    p["obligations"] = [dict(FP._ob("RENT", 1, "400", label="Rent (FICTIONAL, EUR)"), date="2027-02-15", currency="EUR", unit="EUR thousands"),
                        dict(FP._ob("PAY", 2, v["pay"], label="Note payment (FICTIONAL, USD)"), date="2027-03-31")]
    p["fx"] = {"schema": "yuclaw.fplan-fx/1", "rates": [dict(r) for r in RATES]}
    return p


def edited(data: bytes, ref: str, value: str) -> bytes:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data)); sh, c = ref.split("!"); wb[sh][c].value = value
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def raw_cell(data: bytes, sheet: str, cell: str) -> dict:
    """The stored <c> of one cell in a saved file, read from the XML (formula text, cached value text, type)."""
    z = zipfile.ZipFile(io.BytesIO(data)); wbx = z.read("xl/workbook.xml").decode(); rels = z.read("xl/_rels/workbook.xml.rels").decode()
    rid = re.search(rf'<sheet [^>]*name="{re.escape(sheet)}"[^>]*r:id="([^"]+)"', wbx).group(1)
    tgt = (re.search(rf'<Relationship [^>]*Id="{rid}"[^>]*Target="([^"]+)"', rels) or re.search(rf'<Relationship [^>]*Target="([^"]+)"[^>]*Id="{rid}"', rels)).group(1).lstrip("/")
    x = z.read(tgt if tgt.startswith("xl/") else "xl/" + tgt).decode()
    m = re.search(rf'<c r="{cell}"([^>]*)(?:/>|>(.*?)</c>)', x, re.S)
    if not m:
        return {"present": False}
    inner = m.group(2) or ""; f_ = re.search(r"<f[^>]*>(.*?)</f>", inner, re.S); v_ = re.search(r"<v>(.*?)</v>", inner, re.S); t_ = re.search(r'\bt="([^"]+)"', m.group(1))
    return {"present": True, "formula": f_.group(1) if f_ else None, "cached": v_.group(1) if v_ else None, "type": t_.group(1) if t_ else "n"}


def lo_recalc(data: bytes, work: pathlib.Path, lang_env: str) -> dict:
    """LibreOffice through the product's own confined path (xlupdate.recalc), in a child with LANG set (the locale LibreOffice uses for
    text-to-number conversion of a typed text cell). Returns the raw cached texts of Result!B1 and FX!L11 in LibreOffice's saved file."""
    work.mkdir(parents=True, exist_ok=True); (work / "in.xlsx").write_bytes(data)
    code = ("import json,pathlib,sys\nfrom v9.delta import xlupdate as X\nw=pathlib.Path(sys.argv[1])\n"
            "r=X.recalc((w/'in.xlsx').read_bytes(), w/'lo', read_names=('ARITH_END','FXV_OPS'))\n"
            "print(json.dumps({k:r.get(k) for k in ('status','recalc_state','isolation','reason','values')}, default=str))")
    env = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": lang_env, "LC_ALL": lang_env, "TMPDIR": os.environ.get("TMPDIR", "/tmp")}
    p = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(work)], env=env, capture_output=True, text=True, timeout=300)
    try:
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:                                                     # noqa: BLE001
        return {"status": "HARNESS_ERROR", "stderr": p.stderr[-600:]}
    f = work / "lo" / "recalc" / "book.xlsx"
    if f.exists():
        b = f.read_bytes(); r["raw"] = {"Result!B1": raw_cell(b, "Result", "B1"), "FX!L11": raw_cell(b, "FX", "L11")}
    return r


def judge(exact: F, cached) -> dict:
    """The declared tolerance of the oracle: magnitude within 1E-15, sign equal, exact zero measured as exactly 0. A text or missing cache
    is NOT_A_NUMBER (never a pass)."""
    try:
        got = F(D(cached))
    except Exception:                                                     # noqa: BLE001
        return {"verdict": "NOT_A_NUMBER", "got": cached}
    sign_ok = (got > 0) - (got < 0) == (exact > 0) - (exact < 0)
    within = abs(got - exact) <= O.TOLERANCE
    return {"verdict": "AS_ORACLE" if sign_ok and within else ("WRONG_SIGN" if not sign_ok else "OUT_OF_TOLERANCE"), "got": cached, "sign_ok": sign_ok, "within_tolerance": within,
            "error": str(abs(got - exact))}


def main(argv):
    scratch, out = pathlib.Path(argv[0]).resolve(), pathlib.Path(argv[1]).resolve(); use_lo = "--no-libreoffice" not in argv
    from v9.delta import fplan as FP, research as R, rproject as P, wbfund as WB
    import v9
    res = {"schema": "r0352-xw-fx-measure/1", "label": "developer evidence (Claude); application = installed build; workbook = LIBREOFFICE recalculation (not Excel)",
           "python": sys.executable, "v9": str(pathlib.Path(v9.__file__).resolve().parent), "oracle": "tools/r0352_wb_fx_oracle.py (stdlib only)", "cases": []}
    for vname, v in VARIANTS.items():
        ws = scratch / vname; ws.mkdir(parents=True, exist_ok=False); d = Desk(ws); R.mark_isolated(ws, "R03-52 xw FX measure (FICTIONAL)")
        proj = P.create(d, name="xw FX measure (FICTIONAL)", question="q"); p = plan(v); rec = FP.save(d, p, FP.preview(p)["token"], project=proj["id"])
        for lang in ("en", "fr"):
            ex = WB.export(d, rec, project=proj["id"], editable=["ops", "PAY"], lang=lang, folder=ws / "exports"); data = (ws / "exports" / ex["body"]["file"]).read_bytes()
            spec = {"Result!B1": raw_cell(data, "Result", "B1"), "FX!L11": raw_cell(data, "FX", "L11"), "fx_live": ex["body"]["fx"].get("live"), "fx_suppressed": ex["body"]["fx"].get("suppressed")}
            for typed in v["amounts"]:
                typed_cell = typed.replace(".", ",") if lang == "fr" else typed
                ex_net = exact_net(v, typed); b = edited(data, "Inputs!F4", typed_cell)
                ins = WB.inspect(d, b, "returned.xlsx", project=proj["id"])
                app = {"state": ins.get("state"), "independent_arithmetic": ins.get("independent_arithmetic"), "new_states": ((ins.get("result") or {}).get("new") or {}).get("states"),
                       "edits": [[e["cell"], e["raw"], e["normalized"]] for e in ins.get("edits") or []], "problems": ins.get("problems"), "refusals": ins.get("refusals")}
                unchanged = F(D(typed)) == F(D(v["ops"]))
                if unchanged:                                                 # an unchanged copy: accepted, nothing written; the answer is the plan's own
                    run = FP.run(p); base = F(D(str(run["scenarios"][0]["outcomes"]["arithmetic_balance"])))
                    app_ok = ins.get("state") == "NO_EDIT" and base == ex_net
                    ins = dict(ins, independent_arithmetic=str(run["scenarios"][0]["outcomes"]["arithmetic_balance"]), result={"new": {"states": run.get("obligation_states")}})
                else:
                    app_ok = ins.get("state") == "PREVIEW" and ins.get("independent_arithmetic") is not None and F(D(str(ins["independent_arithmetic"]))) == ex_net
                case = {"variant": vname, "lang": lang, "typed": typed_cell, "exact_net": O.dec(ex_net), "exact_outcome": O.outcome(ex_net), "exact_pay_state": "PAID" if ex_net >= 0 else "SHORT_WHEN_DUE",
                        "export": spec, "app": app, "app_matches_oracle": app_ok and (unchanged or (app["new_states"] or {}).get("PAY") == ("PAID" if ex_net >= 0 else "SHORT_WHEN_DUE")), "libreoffice": {}}
                if use_lo:
                    for env in (("C.UTF-8", "fr_FR.UTF-8") if lang == "fr" else ("C.UTF-8",)):
                        r = lo_recalc(b, scratch / "lo" / f"{vname}_{lang}_{typed}_{env.split('.')[0]}", env)
                        raw = (r.get("raw") or {}).get("Result!B1") or {}
                        if r.get("status") != "RECALCULATED":
                            jb = {"verdict": f"NOT_RECALCULATED ({r.get('status')})", "got": None}            # never a pass, never a number
                        elif raw.get("type") in (None, "n"):
                            jb = judge(ex_net, raw.get("cached"))
                        else:
                            jb = {"verdict": "NOT_A_NUMBER", "got": raw.get("cached"), "type": raw.get("type")}
                        case["libreoffice"][env] = {"status": r.get("status"), "recalc_state": r.get("recalc_state"), "isolation": r.get("isolation"), "reason": r.get("reason"),
                                                    "stderr": r.get("stderr"), "raw": r.get("raw"), "result_b1": jb}
                        lof = scratch / "lo" / f"{vname}_{lang}_{typed}_{env.split('.')[0]}" / "lo" / "recalc" / "book.xlsx"
                        if lof.exists():                                       # the LibreOffice-saved copy returned to the application
                            i2 = WB.inspect(d, lof.read_bytes(), "libreoffice_saved.xlsx", project=proj["id"])
                            case["libreoffice"][env]["app_on_saved_copy"] = {"state": i2.get("state"), "independent_arithmetic": i2.get("independent_arithmetic"),
                                                                             "problems": [x["code"] for x in i2.get("problems") or []], "cache_check": i2.get("cache_check")}
                res["cases"].append(case)
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str) + "\n")
    summ = [[c["variant"], c["lang"], c["typed"], c["exact_outcome"], c["app_matches_oracle"], {k: (x["result_b1"]["verdict"], x["result_b1"].get("got")) for k, x in c["libreoffice"].items()}] for c in res["cases"]]
    print(json.dumps(summ, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
