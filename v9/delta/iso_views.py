"""Read-only views over what the confined parser worker returned (R03-48 wp, A15.06).

Workbook / Worksheet / Cell mirror the part of openpyxl's reading interface the product uses (sheet names and states, cells with
value, type, number format and quote prefix, hidden rows and columns, merged ranges, defined names and their destinations,
iter_rows / values, external-link count). ZipArchive mirrors zipfile.ZipFile's reading interface (namelist, infolist, getinfo,
read, open, testzip) over members the worker already inflated and the broker re-hashed. Nothing here parses a file: the only
input is the broker-validated JSON snapshot. Writing is refused; a change to a workbook goes through isolation.xlsx_write()."""
from __future__ import annotations

import datetime
import io
import re
import zipfile

from v9.delta.contracts import DeltaRefusal

_COORD = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d{1,7})$")


def col_letter(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26); s = chr(65 + r) + s
    return s


def col_index(s: str) -> int:
    n = 0
    for ch in s.upper():
        n = n * 26 + ord(ch) - 64
    return n


def _dec(v):
    t = v[0]
    if t == "n":
        return None
    if t == "b":
        return bool(v[1])
    if t == "i":
        return int(v[1])
    if t == "f":
        return float(v[1])
    if t == "s":
        return v[1]
    if t == "dt":
        return datetime.datetime.fromisoformat(v[1])
    if t == "d":
        return datetime.date.fromisoformat(v[1])
    if t == "t":
        return datetime.time.fromisoformat(v[1])
    if t == "td":
        return datetime.timedelta(days=int(v[1]), seconds=int(v[2]), microseconds=int(v[3]))
    if t == "af":
        from openpyxl.worksheet.formula import ArrayFormula
        return ArrayFormula(v[1], v[2])
    if t == "dtf":
        from openpyxl.worksheet.formula import DataTableFormula
        return DataTableFormula(**{k: x for k, x in v[1].items() if x is not None})
    raise ValueError("unknown cell value type")


class ReadOnlyWorkbookError(TypeError):
    pass


class Cell:
    __slots__ = ("parent", "row", "column", "_value", "data_type", "number_format", "quotePrefix")

    def __init__(self, parent, row, column, value=None, data_type="n", number_format="General", quote=False):
        object.__setattr__(self, "parent", parent); object.__setattr__(self, "row", row); object.__setattr__(self, "column", column)
        object.__setattr__(self, "_value", value); object.__setattr__(self, "data_type", data_type); object.__setattr__(self, "number_format", number_format)
        object.__setattr__(self, "quotePrefix", quote)

    def __setattr__(self, k, v):
        raise ReadOnlyWorkbookError("a workbook read by the protected reader is read-only")

    @property
    def value(self):
        return self._value

    @property
    def internal_value(self):
        return self._value

    @property
    def coordinate(self):
        return f"{col_letter(self.column)}{self.row}"

    @property
    def column_letter(self):
        return col_letter(self.column)

    @property
    def is_date(self):
        from openpyxl.styles.numbers import is_date_format
        return self.data_type == "d" or (self.data_type == "n" and is_date_format(self.number_format))

    def __repr__(self):
        return f"<Cell {self.parent.title!r}.{self.coordinate}>"


class _Dim:
    __slots__ = ("hidden",)

    def __init__(self, hidden=False):
        self.hidden = hidden


class _Dims(dict):
    def __missing__(self, key):
        return _Dim(False)


class _Merged:
    def __init__(self, refs):
        from openpyxl.worksheet.cell_range import CellRange
        self.ranges = [CellRange(r) for r in refs]

    def __contains__(self, coord):
        return any(coord in r for r in self.ranges)

    def __iter__(self):
        return iter(self.ranges)


class DefinedName:
    def __init__(self, d):
        self.name = d["name"]; self.attr_text = d["attr_text"]; self.localSheetId = d.get("local_sheet_id"); self.hidden = d.get("hidden"); self._dest = d.get("destinations")

    @property
    def value(self):
        return self.attr_text

    @property
    def destinations(self):
        if self._dest is None:
            raise AttributeError("the destinations of this defined name could not be read")
        return iter([(s, r) for s, r in self._dest])

    def __repr__(self):
        return f"<DefinedName {self.name!r}>"


class DefinedNames(dict):
    def __init__(self, items):
        super().__init__((d["name"], DefinedName(d)) for d in items)


class Worksheet:
    def __init__(self, wb, s):
        self.parent = wb; self.title = s["title"]; self.sheet_state = s["sheet_state"]; self._cells = {}
        for r, c, v, t, fmt, q in s.get("cells") or []:
            self._cells[(r, c)] = Cell(self, r, c, _dec(v), t, fmt, q)
        self.row_dimensions = _Dims((int(k), _Dim(v)) for k, v in (s.get("rows_hidden") or {}).items())
        self.column_dimensions = _Dims((k, _Dim(v)) for k, v in (s.get("cols_hidden") or {}).items())
        self.merged_cells = _Merged(s.get("merged") or []); self.defined_names = DefinedNames(s.get("names") or [])

    def cell(self, row, column, value=None):
        if value is not None:
            raise ReadOnlyWorkbookError("a workbook read by the protected reader is read-only")
        if row < 1 or column < 1:
            raise ValueError("Row or column values must be at least 1")
        return self._cells.get((row, column)) or Cell(self, row, column)

    def __getitem__(self, key):
        if isinstance(key, str) and ":" in key:
            a, b = key.split(":", 1); (c1, r1), (c2, r2) = self._rc(a), self._rc(b)
            return tuple(tuple(self.cell(r, c) for c in range(min(c1, c2), max(c1, c2) + 1)) for r in range(min(r1, r2), max(r1, r2) + 1))
        if isinstance(key, str):
            c, r = self._rc(key)
            return self.cell(r, c)
        raise TypeError("unsupported cell key")

    @staticmethod
    def _rc(coord):
        m = _COORD.match(coord.strip())
        if not m:
            raise ValueError(f"Invalid cell coordinates ({coord})")
        return col_index(m[1]), int(m[2])

    @property
    def min_row(self):
        return min((r for r, _ in self._cells), default=1)

    @property
    def max_row(self):
        return max((r for r, _ in self._cells), default=1)

    @property
    def min_column(self):
        return min((c for _, c in self._cells), default=1)

    @property
    def max_column(self):
        return max((c for _, c in self._cells), default=1)

    def iter_rows(self, min_row=None, max_row=None, min_col=None, max_col=None, values_only=False):
        if not self._cells and not any([min_col, min_row, max_col, max_row]):
            return iter(())
        r0, r1 = min_row or 1, max_row or self.max_row; c0, c1 = min_col or 1, max_col or self.max_column

        def gen():
            for r in range(r0, r1 + 1):
                row = tuple(self.cell(r, c) for c in range(c0, c1 + 1))
                yield tuple(x.value for x in row) if values_only else row
        return gen()

    @property
    def rows(self):
        return self.iter_rows()

    @property
    def values(self):
        return self.iter_rows(values_only=True)

    def __iter__(self):
        return self.iter_rows()

    def __repr__(self):
        return f"<Worksheet {self.title!r}>"


class Chartsheet:
    def __init__(self, wb, s):
        self.parent = wb; self.title = s["title"]; self.sheet_state = s["sheet_state"]


class Workbook:
    read_only = True

    def __init__(self, snap: dict):
        self._sheets = [Worksheet(self, s) if s["kind"] == "worksheet" else Chartsheet(self, s) for s in snap["sheets"]]
        self.defined_names = DefinedNames(snap["names"]); self._external_links = [None] * int(snap["external_links"])
        self.epoch = datetime.datetime(1904, 1, 1) if snap.get("epoch") == "1904" else datetime.datetime(1899, 12, 30)

    @property
    def sheetnames(self):
        return [s.title for s in self._sheets]

    @property
    def worksheets(self):
        return [s for s in self._sheets if isinstance(s, Worksheet)]

    @property
    def chartsheets(self):
        return [s for s in self._sheets if isinstance(s, Chartsheet)]

    def __getitem__(self, name):
        for s in self._sheets:
            if s.title == name:
                return s
        raise KeyError(f"Worksheet {name} does not exist.")

    def __contains__(self, name):
        return name in self.sheetnames

    def __iter__(self):
        return iter(self.worksheets)

    def save(self, *_a, **_k):
        raise ReadOnlyWorkbookError("a workbook read by the protected reader is read-only; changes go through the protected writer")

    def close(self):
        return None


class ZipArchive:
    """zipfile.ZipFile's reading interface over members inflated by the worker and re-hashed by the broker."""

    def __init__(self, res: dict):
        if "bad_zip" in res:
            raise zipfile.BadZipFile(res["bad_zip"])
        self._members = res["members"]; self._infos = []; self._by_name = {}
        for i, m in enumerate(self._members):
            zi = zipfile.ZipInfo.__new__(zipfile.ZipInfo)
            zipfile.ZipInfo.__init__(zi, "x")
            for k in ("filename", "file_size", "compress_size", "external_attr", "flag_bits", "compress_type", "CRC"):
                setattr(zi, k, m[k])
            zi.orig_filename = m["filename"]; zi.date_time = tuple(m["date_time"])
            self._infos.append(zi); self._by_name[m["filename"]] = i

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def close(self):
        return None

    def namelist(self):
        return [zi.filename for zi in self._infos]

    def infolist(self):
        return list(self._infos)

    def getinfo(self, name):
        if name not in self._by_name:
            raise KeyError(f"There is no item named {name!r} in the archive")
        return self._infos[self._by_name[name]]

    def read(self, name, pwd=None):
        i = self._infos.index(name) if isinstance(name, zipfile.ZipInfo) else self._by_name.get(name)
        if i is None:
            raise KeyError(f"There is no item named {name!r} in the archive")
        m = self._members[i]
        if "bytes" in m:
            return m["bytes"]
        if m.get("withheld"):
            raise DeltaRefusal("ARCHIVE_LIMIT", f"member {m['filename'][:80]!r} is larger than the protected reader returns (refused, not truncated)")
        err = m.get("error")
        if err == "NotImplementedError":
            raise NotImplementedError("That compression method is not supported")
        if err == "RuntimeError":
            raise RuntimeError(f"File {m['filename']!r} is encrypted, password required for extraction")
        raise zipfile.BadZipFile(m.get("message") or f"Bad member {m['filename']!r} ({err})")

    def open(self, name, mode="r", pwd=None):
        if mode != "r":
            raise ValueError("the protected archive view is read-only")
        return io.BytesIO(self.read(name))

    def testzip(self):
        for m in self._members:
            if m.get("error"):
                return m["filename"]
        return None
