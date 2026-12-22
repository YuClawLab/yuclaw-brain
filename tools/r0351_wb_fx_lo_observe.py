"""R03-51 xw (worker, Claude; developer evidence, not independent, NOT Excel): observe what a funding-workbook FX export shows before
and after a recalculation by LibreOffice through the PRODUCT's own confined path (xlupdate.recalc: caches dropped by the protected
reader, LibreOffice under the network-denied seccomp filter, output read back by the protected reader). LibreOffice is a different
engine from Microsoft Excel; every value here is labelled LIBREOFFICE and never stands in for an Excel observation.

For each case: the edited copy is made with openpyxl as TEXT in the editable cell (what a person typing into a text-formatted '@' cell
stores), then
  first_display  the cached value stored in the file for each read name (None = the file carries no cached result)
  pre_calc       the same, after the copy was written (openpyxl never calculates)
  post_calc      the values LibreOffice computed (xlupdate.recalc, read_names)
  reopen         the values read again from LibreOffice's saved output (a second protected-reader load, data_only)

usage: python3 -B tools/r0351_wb_fx_lo_observe.py WORKBOOK.xlsx OUT.json [CELL=TEXT ...]   (run with PYTHONPATH at the build under test)"""
import hashlib
import io
import json
import pathlib
import sys
import tempfile

READ = ("ARITH_END", "FXV_OPS", "FXV_RENT")


def _cached(data: bytes, names=READ) -> dict:
    from v9.delta import isolation as ISO
    wb = ISO.load_workbook(data, data_only=True); out = {}
    for n in names:
        if n in wb.defined_names:
            sh, ref = list(wb.defined_names[n].destinations)[0]; out[n] = wb[sh][ref.replace("$", "")].value
    return out


def edited(data: bytes, cells: dict) -> bytes:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data))
    for ref, v in cells.items():
        sh, c = ref.split("!"); wb[sh][c].value = v                              # a str stays a text cell (as typed into an '@' cell)
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


def observe(data: bytes, cells: dict, workdir) -> dict:
    from v9.delta import xlupdate as X
    first = _cached(data)
    copy_ = edited(data, cells) if cells else data
    pre = _cached(copy_)
    rc = X.recalc(copy_, workdir, read_names=READ)
    out = {"engine": "LIBREOFFICE (not Microsoft Excel)", "path": "v9.delta.xlupdate.recalc (protected-reader cache drop; network-denied filter; protected-reader read)",
           "edits": cells, "copy_sha256": hashlib.sha256(copy_).hexdigest(), "first_display": first, "pre_calc": pre,
           "recalc_status": rc.get("status"), "recalc_state": rc.get("recalc_state"), "isolation": rc.get("isolation"), "reason": rc.get("reason"),
           "post_calc": {k: v for k, v in (rc.get("values") or {}).items() if k in READ}}
    lo_out = pathlib.Path(workdir) / "recalc" / "book.xlsx"
    out["reopen"] = _cached(lo_out.read_bytes()) if lo_out.exists() else None
    return out


def main(argv):
    if len(argv) < 2:
        print(__doc__); return 2
    data = pathlib.Path(argv[0]).read_bytes(); cells = dict(a.split("=", 1) for a in argv[2:])
    with tempfile.TemporaryDirectory(prefix="xwlo") as t:
        res = observe(data, cells, t)
    res["workbook"] = {"path_name": pathlib.Path(argv[0]).name, "sha256": hashlib.sha256(data).hexdigest()}
    pathlib.Path(argv[1]).write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ("recalc_status", "pre_calc", "post_calc", "reopen")}, default=str)); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
