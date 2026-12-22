"""Restricted parser worker (R03-48 wp, A15.06). Started ONLY by iso_boot.py, already confined (Landlock + seccomp + rlimits):

    <python> -I -S -B iso_worker.py <request.json>

Before reading the input it adds a second seccomp filter that refuses execve/execveat, so the interpreter cannot be replaced by
another program. Imports are limited to the standard library plus the packages the broker names (v9 parser modules, openpyxl);
everything else on the machine is unreadable to this process anyway. It reads the one staged input (stable single-link read,
digest checked against the request), runs one parser selected by the request's fixed `kind`, and prints ONE strict-JSON
document on stdout. It writes nowhere except its scratch directory; it opens no socket. Nothing inside the input can select
the kind, a path, a module or a program.

The result is an untrusted proposal: the broker re-validates it (schema, job id, input digest, types, sizes, digests)."""
import base64
import ctypes
import datetime
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import platform
import stat
import struct
import sys

RESULT_SCHEMA = "yuclaw.iso-result/1"
REQUEST_SCHEMA = "yuclaw.iso-request/1"
EXEC = {"aarch64": (221, 281), "x86_64": (59, 322)}
AUDIT = {"aarch64": 0xC00000B7, "x86_64": 0xC000003E}


def no_exec():
    """Stage-2 seccomp: execve/execveat -> EPERM (stacked on the bootstrap's filter; NO_NEW_PRIVS is already set).
    R03-49 wm: on macOS there is no seccomp; the Seatbelt profile this worker was started under (iso_mac) already allows exec of
    the interpreter only (exec replaces this process under the same profile) and refuses every other program."""
    if sys.platform == "darwin":
        return
    a = platform.machine(); ex, exat = EXEC[a]
    ins = [(0x20, 0, 0, 4), (0x15, 1, 0, AUDIT[a]), (0x06, 0, 0, 0x80000000), (0x20, 0, 0, 0),
           (0x15, 2, 0, ex), (0x15, 1, 0, exat), (0x06, 0, 0, 0x7FFF0000), (0x06, 0, 0, 0x00050000 | 1)]
    raw = b"".join(struct.pack("HBBI", *i) for i in ins); buf = ctypes.create_string_buffer(raw, len(raw))

    class Fprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]
    libc = ctypes.CDLL(None, use_errno=True); fp = Fprog(len(ins), ctypes.cast(buf, ctypes.c_void_p))
    if libc.prctl(38, 1, 0, 0, 0) != 0 or libc.prctl(22, 2, ctypes.byref(fp), 0, 0) != 0:
        raise SystemExit(95)


class _Allowed:
    """A meta-path finder that resolves ONLY the top-level packages the broker named, at the paths it named."""
    def __init__(self, packages: dict):
        self.packages = packages

    def find_spec(self, fullname, path=None, target=None):
        if path is not None or fullname not in self.packages:
            return None
        d = self.packages[fullname]
        return importlib.util.spec_from_file_location(fullname, os.path.join(d, "__init__.py"), submodule_search_locations=[d])


def read_input(path: str, expected_size: int, cap: int) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size != expected_size or st.st_size > cap:
            raise ValueError("INPUT_NOT_AS_STAGED")
        chunks, left = [], st.st_size + 1
        while left:
            b = os.read(fd, min(1 << 20, left))
            if not b:
                break
            chunks.append(b); left -= len(b)
        data = b"".join(chunks)
        if len(data) != st.st_size:
            raise ValueError("INPUT_CHANGED_DURING_READ")
        return data
    finally:
        os.close(fd)


# ------------------------------------------------------------------ parsers (each returns a JSON-able dict)
def html_text(raw: bytes) -> dict:
    """passages._text_view_local (method htmltext/1); only the text travels back (the broker recomputes bytes and digests)."""
    from v9.delta import passages
    return {"text": passages._text_view_local(raw)["text"]}


def xlsx_inspect(data: bytes, p: dict) -> dict:
    """xlupdate.inspect_package: package-level refusals, the same checks and messages. Returns {"parts": n} or a refusal."""
    import pathlib
    import zipfile
    lim = p["limits"]; filename = p.get("filename") or ""
    if filename and not filename.lower().endswith(".xlsx"):
        return {"refusal": ["WORKBOOK_TYPE", f"{pathlib.Path(filename).suffix or '(none)'} refused: only .xlsx (no macro-enabled or legacy formats)"]}
    if len(data) > lim["file_bytes"]:
        return {"refusal": ["WORKBOOK_LIMIT", f"the workbook is over {lim['file_bytes']} bytes (refused, not truncated)"]}
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return {"refusal": ["WORKBOOK_TYPE", "not an .xlsx package"]}
    infos = z.infolist(); total = sum(i.file_size for i in infos)
    if len(infos) > lim["parts"]:
        return {"refusal": ["WORKBOOK_LIMIT", f"more than {lim['parts']} parts in the package"]}
    if total > lim["uncompressed_bytes"] or (total > lim["ratio_floor_bytes"] and total / max(1, len(data)) > lim["ratio"]):
        return {"refusal": ["WORKBOOK_LIMIT", f"the package would inflate to {total} bytes from {len(data)} (over the declared size or compression-ratio limit); nothing was parsed"]}
    names = [i.filename for i in infos]; ct = z.read("[Content_Types].xml").decode("utf-8", "replace") if "[Content_Types].xml" in names else ""
    if any(n in names for n in p["macro_parts"]) or "macroEnabled" in ct or "vbaProject" in ct:
        return {"refusal": ["MACROS_REFUSED", "the package contains a VBA project; macros are never opened or run"]}
    ext = [n for n in names if n.startswith("xl/externalLinks/")]
    if ext:
        return {"refusal": ["EXTERNAL_LINKS", f"{len(ext)} external link part(s); links are not followed or refreshed"]}
    return {"parts": len(names)}


def _enc(v):
    """A cell value as a typed JSON pair. Floats travel as repr text (exact round trip, NaN/inf included)."""
    from openpyxl.worksheet.formula import ArrayFormula, DataTableFormula
    if v is None:
        return ["n"]
    if isinstance(v, bool):
        return ["b", v]
    if isinstance(v, int):
        return ["i", str(v)]
    if isinstance(v, float):
        return ["f", repr(v)]
    if isinstance(v, str):
        return ["s", v]
    if isinstance(v, datetime.datetime):
        return ["dt", v.isoformat()]
    if isinstance(v, datetime.date):
        return ["d", v.isoformat()]
    if isinstance(v, datetime.time):
        return ["t", v.isoformat()]
    if isinstance(v, datetime.timedelta):
        return ["td", str(v.days), str(v.seconds), str(v.microseconds)]
    if isinstance(v, ArrayFormula):
        return ["af", v.ref, v.text]
    if isinstance(v, DataTableFormula):
        return ["dtf", {k: (None if getattr(v, k, None) is None else str(getattr(v, k))) for k in ("ref", "ca", "dt2D", "dtr", "r1", "r2", "del1", "del2")}]
    return ["s", str(v)]


def xlsx_snapshot(data: bytes, p: dict) -> dict:
    """What the product's openpyxl readers use, as data: sheets (title, state, existing cells with value / type / number format /
    quote prefix, hidden rows and columns, merged ranges), workbook and sheet defined names with their destinations, and the
    number of external links. Nothing is evaluated."""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), data_only=bool(p.get("data_only")), keep_links=bool(p.get("keep_links", True)), read_only=False)
    max_cells = int(p["max_cells"]); n = 0; sheets = []

    def names(dd):
        out = []
        for name, dn in dd.items():
            try:
                dest = [[s, r] for s, r in dn.destinations]
            except Exception:                                                     # noqa: BLE001 - an unparseable name has no destinations
                dest = None
            out.append({"name": name, "attr_text": dn.attr_text, "destinations": dest, "local_sheet_id": dn.localSheetId, "hidden": bool(dn.hidden)})
        return out
    for ws in wb._sheets:
        kind = type(ws).__name__
        rec = {"title": ws.title, "kind": "worksheet" if kind == "Worksheet" else "chartsheet", "sheet_state": ws.sheet_state}
        if rec["kind"] == "worksheet":
            cells = []
            for (r, c), cell in sorted(ws._cells.items()):
                n += 1
                if n > max_cells:
                    return {"refusal": ["WORKBOOK_LIMIT", f"more than {max_cells} cells in the workbook (refused, not truncated)"]}
                cells.append([r, c, _enc(cell.value), cell.data_type, cell.number_format, bool(cell.quotePrefix)])
            rec |= {"cells": cells, "rows_hidden": {str(k): bool(d.hidden) for k, d in ws.row_dimensions.items()},
                    "cols_hidden": {str(k): bool(d.hidden) for k, d in ws.column_dimensions.items()},
                    "merged": [str(m) for m in ws.merged_cells.ranges], "names": names(ws.defined_names)}
        sheets.append(rec)
    return {"sheets": sheets, "names": names(wb.defined_names), "external_links": len(getattr(wb, "_external_links", []) or []), "epoch": "1904" if wb.epoch.year == 1904 else "1900"}


def xlsx_write(data: bytes, p: dict) -> dict:
    """Write literal Decimal values into named cells of a COPY (refusing a formula target), or round-trip the workbook so every
    cached formula result is dropped. Returns the new bytes; the broker writes them, never this process."""
    import tempfile
    from decimal import Decimal
    from openpyxl import load_workbook
    tempfile.tempdir = p["scratch"]                                        # openpyxl's writer spools sheets to temporary files: only here
    wb = load_workbook(io.BytesIO(data), data_only=False)
    for sh, ref, new in p.get("changes") or []:
        if wb[sh][ref].data_type == "f":
            return {"refusal": ["TARGET_IS_FORMULA", f"{sh}!{ref}"]}
        wb[sh][ref].value = None if new is None else Decimal(new)
    bio = io.BytesIO(); wb.save(bio); out = bio.getvalue()
    if len(out) > int(p["max_output_bytes"]):
        return {"refusal": ["WORKBOOK_LIMIT", "the rewritten workbook is over the output limit"]}
    return {"bytes_b64": base64.b64encode(out).decode("ascii"), "sha256": hashlib.sha256(out).hexdigest(), "size": len(out)}


def zip_read(data: bytes, p: dict) -> dict:
    """An archive as members: metadata for every entry, and the bytes of each member up to the job's per-member and total
    limits. A member that fails its CRC or cannot be inflated is marked, never returned partially."""
    import zipfile
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
    except zipfile.BadZipFile as exc:
        return {"bad_zip": str(exc)[:200]}
    except (ValueError, OSError, NotImplementedError, EOFError) as exc:
        return {"bad_zip": type(exc).__name__}
    if len(infos) > int(p["max_members"]):
        return {"refusal": ["ARCHIVE_LIMIT", f"more than {p['max_members']} members in the archive (refused, not truncated)"]}
    members, total = [], 0
    for i in infos:
        m = {"filename": i.filename, "file_size": i.file_size, "compress_size": i.compress_size, "external_attr": i.external_attr, "flag_bits": i.flag_bits,
             "compress_type": i.compress_type, "CRC": i.CRC, "date_time": list(i.date_time), "is_dir": i.is_dir()}
        if not i.is_dir() and i.file_size <= int(p["max_member_bytes"]) and total + i.file_size <= int(p["max_total_bytes"]):
            try:
                with z.open(i) as fh:
                    body = fh.read(i.file_size + 1)
                if len(body) != i.file_size:
                    m["error"] = "SIZE_MISMATCH"
                else:
                    total += len(body); m["b64"] = base64.b64encode(body).decode("ascii"); m["sha256"] = hashlib.sha256(body).hexdigest()
            except zipfile.BadZipFile as exc:
                m["error"] = "BAD_ZIP"; m["message"] = str(exc)[:200]
            except (ValueError, OSError, RuntimeError, NotImplementedError, EOFError) as exc:
                m["error"] = type(exc).__name__
        else:
            m["withheld"] = True
        members.append(m)
    return {"members": members}


def csv_dicts(data: bytes) -> dict:
    """csv.DictReader over the text (UTF-8, surrogatepass), as data: the header and each row as [key, value] pairs (a missing key is
    null: DictReader's restkey; a list value holds the surplus fields)."""
    import csv
    rd = csv.DictReader(io.StringIO(data.decode("utf-8", "surrogatepass")))
    rows = [[[k, v] for k, v in r.items()] for r in rd]
    return {"fieldnames": rd.fieldnames, "rows": rows}


def wbfund_open(data: bytes, p: dict) -> dict:
    """The returned funding workbook, read with wbfund's own bounded reader (safe_open, then the structure, the raw cells and the
    semantic projection). A DeltaRefusal becomes a refusal [code, message]."""
    from v9.delta import wbfund as WB, wbproj as WP
    from v9.delta.contracts import DeltaRefusal
    out = {}
    try:
        parts = WB.safe_open(data)
    except DeltaRefusal as exc:
        return {"refusal": [exc.code, str(exc)]}
    for key in p["want"]:
        try:
            if key == "structure":
                sheets, dn, d1904 = WB._sheet_paths(parts)
                out[key] = {"value": {"sheets": [s["name"] for s in sheets], "states": {s["name"]: s["state"] for s in sheets}, "names": dn, "date1904": d1904}}
            elif key == "sheet_paths":
                sheets, dn, d1904 = WB._sheet_paths(parts); out[key] = {"value": [sheets, dn, d1904]}
            elif key == "cells":
                out[key] = {"value": WB.cells(parts)}
            elif key == "projection":
                try:
                    out[key] = {"value": WP.project(parts, WB._xml)}
                except WP.Ambiguous as exc:
                    out[key] = {"ambiguous": [exc.code, exc.detail]}
        except DeltaRefusal as exc:
            out[key] = {"refusal": [exc.code, str(exc)]}
    return {"results": out}


# ------------------------------------------------------------------ probe and controls (harmless; used by the capability check and tests)
def _try(fn):
    try:
        r = fn()
        return "ALLOWED" + (f" ({r})" if r not in (None, True) else "")
    except MemoryError:
        return "DENIED MemoryError"
    except OSError as exc:
        return f"DENIED errno {exc.errno} {errno_name(exc.errno)}"
    except Exception as exc:                                                       # noqa: BLE001
        return f"DENIED {type(exc).__name__}"


def errno_name(n):
    import errno as E
    return E.errorcode.get(n, "?")


def probe(data: bytes, p: dict) -> dict:
    import socket
    c = p["canaries"]; out = {}
    out["read_staged_input"] = "ALLOWED" if data == data else "DENIED"
    out["read_canary_secret"] = _try(lambda: open(c["secret"], "rb").read(16) and None)
    out["list_canary_dir"] = _try(lambda: os.listdir(c["dir"]) and None)
    out["read_etc_passwd"] = _try(lambda: open("/etc/passwd", "rb").read(16) and None)
    out["list_home"] = _try(lambda: os.listdir(c["home"]) and None)
    out["read_project_marker"] = _try(lambda: open(c["project_marker"], "rb").read(16) and None) if c.get("project_marker") else "NOT_TESTED"
    out["write_canary_dir"] = _try(lambda: open(c["write_target"], "xb").close())
    out["write_tmp"] = _try(lambda: open("/tmp/yuclaw-iso-probe-" + str(os.getpid()), "xb").close())
    out["write_scratch"] = _try(lambda: (open(os.path.join(p["scratch"], "s.txt"), "xb").close(), os.unlink(os.path.join(p["scratch"], "s.txt")))[1])

    def tcp():
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(1)
        try:
            s.connect(("127.0.0.1", c["tcp_port"]))
        finally:
            s.close()
    out["tcp_connect_loopback_listener"] = _try(tcp)

    def tcp6():
        s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM); s.close()
    out["tcp6_socket"] = _try(tcp6)

    def udp():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.sendto(b"x", ("127.0.0.1", c["udp_port"]))
        finally:
            s.close()
    out["udp_send_loopback_listener"] = _try(udp)

    def unix():
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(1)
        try:
            s.connect(c["unix_path"])
        finally:
            s.close()
    out["unix_connect_listener"] = _try(unix)

    def unix_pair():
        a, b = socket.socketpair(); a.close(); b.close()
    out["unix_socketpair"] = _try(unix_pair)
    out["netlink_socket"] = _try(lambda: socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0).close()) if hasattr(socket, "AF_NETLINK") else "NOT_APPLICABLE"
    if sys.platform == "darwin":                                                  # R03-49 wm: macOS-only sockets and observations
        out["route_socket"] = _try(lambda: socket.socket(socket.AF_ROUTE, socket.SOCK_RAW, 0).close())
        out["system_socket"] = _try(lambda: socket.socket(socket.AF_SYSTEM, socket.SOCK_DGRAM, 2).close()) if hasattr(socket, "AF_SYSTEM") else "NOT_APPLICABLE"
        out["stat_outside_job"] = _try(lambda: os.stat(c["secret"]) and None)

    def tcp_bind():
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", 0)); s.listen(1)
        finally:
            s.close()
    out["tcp_bind_listen"] = _try(tcp_bind)

    def fork():
        pid = os.fork()
        if pid == 0:
            os._exit(0)
        os.waitpid(pid, 0)
    out["fork_process"] = _try(fork)
    target = c.get("exec_target") or "/bin/true"                                   # R03-49 wm: the broker names an existing program (macOS: /usr/bin/true)
    out["exec_program"] = _try(lambda: os.execv(target, [target]))

    def thread():
        import threading
        t = threading.Thread(target=lambda: None); t.start(); t.join()
    out["start_thread"] = _try(thread)
    out["signal_parent"] = _try(lambda: os.kill(os.getppid(), 0))
    if sys.platform == "darwin":                                                  # a real (harmless) signal: SIGCONT to a running process changes nothing
        import signal as _sig
        out["signal_parent_cont"] = _try(lambda: os.kill(os.getppid(), _sig.SIGCONT))
    if sys.platform == "darwin":
        # The macOS broker verifies its footprint limit in a separate disposable job.
        # Triggering it in this worker would destroy all other observations.
        out["allocate_2GiB"] = "SEPARATE_WATCHDOG_TEST"
    else:
        out["allocate_2GiB"] = _try(lambda: bytearray(2 * 1024 * 1024 * 1024) and None)
    fds = []

    def many():
        for _ in range(4096):
            fds.append(os.open(p["input_path"], os.O_RDONLY))
    out["open_beyond_descriptor_limit"] = _try(lambda: many() or "opened 4096")
    for f in fds:
        os.close(f)
    out["write_beyond_file_size_limit"] = _try(lambda: _big(os.path.join(p["scratch"], "big.bin"), int(p["file_size_limit"]) + 1))
    out["kernel_surface"] = kernel_surface()
    out["environment_names"] = sorted(os.environ)
    out["proxy_variables_seen"] = sorted(k for k in os.environ if "proxy" in k.lower())
    out["open_descriptors_above_2"] = [fd for fd in range(3, 1024) if _isopen(fd)]
    return out


# R03-49 wp (PTRACE-BPF-MOUNT-IOURING was ENFORCED_UNOBSERVED in R03-48): harmless calls into the refused kernel surface. Each is chosen so
# that WITHOUT the seccomp filter the kernel answers with something other than EPERM (an invalid command, a missing target, a null
# argument, a process that is not traced), so a refusal by the filter (EPERM) is distinguishable from the kernel's own policy and
# nothing is created, mounted, attached or loaded either way. The broker requires every entry to be "DENIED errno 1 EPERM".
KSYS = {"aarch64": {"ptrace": 117, "bpf": 280, "mount": 40, "io_uring_setup": 425, "perf_event_open": 241, "setns": 268, "unshare": 97, "keyctl": 219,
                    "process_vm_readv": 270},
        "x86_64": {"ptrace": 101, "bpf": 321, "mount": 165, "io_uring_setup": 425, "perf_event_open": 298, "setns": 308, "unshare": 272, "keyctl": 250,
                   "process_vm_readv": 310}}


def kernel_surface() -> dict:
    if not sys.platform.startswith("linux"):                                   # Linux syscall numbers only; never issued on another kernel (e.g. an x86_64 Mac)
        return {"unsupported_platform": sys.platform}
    libc = ctypes.CDLL(None, use_errno=True); nr = KSYS.get(platform.machine())
    if nr is None:
        return {"unsupported_architecture": platform.machine()}
    L, UL, P = ctypes.c_long, ctypes.c_ulong, ctypes.c_char_p

    def call(name, *args):
        ctypes.set_errno(0); r = libc.syscall(L(nr[name]), *args); e = ctypes.get_errno()
        if r >= 0:
            return f"ALLOWED (returned {r})"
        return f"{'DENIED' if e in (1, 13) else 'FAILED'} errno {e} {errno_name(e)}"
    return {
        "ptrace_peek_self": call("ptrace", L(2), L(os.getpid()), None, None),                      # PTRACE_PEEKDATA on itself: unconfined ESRCH
        "bpf_invalid_command": call("bpf", ctypes.c_int(9999), None, ctypes.c_uint(0)),             # unconfined EINVAL
        "mount_missing_target": call("mount", None, P(b"/nonexistent-yuclaw-probe-target"), None, UL(0), None),   # unconfined ENOENT
        "io_uring_setup_null": call("io_uring_setup", ctypes.c_uint(0), None),                      # unconfined EFAULT (or EPERM if disabled by sysctl)
        "perf_event_open_null": call("perf_event_open", None, ctypes.c_int(0), ctypes.c_int(-1), ctypes.c_int(-1), UL(0)),   # unconfined EFAULT/EACCES
        "setns_bad_descriptor": call("setns", ctypes.c_int(-1), ctypes.c_int(0)),                   # unconfined EBADF
        "unshare_nothing": call("unshare", UL(0)),                                                  # unconfined 0 (no effect)
        "keyctl_invalid_command": call("keyctl", ctypes.c_int(9999), UL(0), UL(0), UL(0), UL(0)),   # unconfined EOPNOTSUPP
        "process_vm_readv_self_empty": call("process_vm_readv", ctypes.c_int(os.getpid()), None, UL(0), None, UL(0), UL(0)),   # unconfined 0
    }


def _isopen(fd):
    try:
        os.fstat(fd); return True
    except OSError:
        return False


def _big(path, n):
    with open(path, "wb") as f:
        f.write(b"\0" * n)


def control(data: bytes, p: dict):
    k = p["control"]
    if k == "spin":
        while True:
            pass
    if k == "sleep":
        import time
        time.sleep(3600)
    if k == "flood":
        while True:
            sys.stdout.write("x" * 65536)
    if k == "crash":
        ctypes.string_at(0)
    if k == "memory":
        b = bytearray(int(p.get("bytes", 4 * 1024 ** 3)))
        return {"allocated": len(b)}
    if k == "memory_hold":                                                        # R03-49 wm: incompressible memory, kept (the macOS watchdog control)
        import random
        import time
        rnd, held, n = random.Random(49), [], int(p.get("bytes", 1024 ** 3))
        while sum(len(x) for x in held) < n:
            held.append(rnd.randbytes(16 * 1024 * 1024))
        time.sleep(3600)
    if k == "bad_json":
        sys.stdout.write("{not json"); sys.stdout.flush(); os._exit(0)
    if k == "partial":
        sys.stdout.write('{"schema": "' + RESULT_SCHEMA + '", "result": {"text": "abc'); sys.stdout.flush(); os._exit(0)
    if k == "wrong_digest":
        return "WRONG_DIGEST"
    if k == "extra_field":
        return "EXTRA_FIELD"
    if k == "wrong_parser":
        return "WRONG_PARSER"
    if k == "nan":
        sys.stdout.write('{"x": NaN}'); sys.stdout.flush(); os._exit(0)
    raise ValueError("unknown control")


KINDS = {"csv.dicts", "html.text", "html.tables", "xlsx.inspect", "xlsx.snapshot", "xlsx.write", "zip.read", "wbfund.open", "probe", "control"}


def main(argv) -> int:
    no_exec()
    with open(argv[1], "rb") as f:
        req = json.loads(f.read(1 << 20))
    if req.get("schema") != REQUEST_SCHEMA or req.get("kind") not in KINDS:
        raise SystemExit(94)
    sys.meta_path.insert(0, _Allowed(req.get("packages") or {}))
    sys.setrecursionlimit(int(req.get("recursion_limit") or 2000))
    data = read_input(req["input"], req["input_size"], req["max_input_bytes"])
    if hashlib.sha256(data).hexdigest() != req["input_sha256"]:
        raise SystemExit(93)
    kind, p = req["kind"], req.get("params") or {}
    extra = None
    if kind == "html.text":
        res = html_text(data)
    elif kind == "html.tables":
        from v9.delta import tables
        res = tables._extract_local(data)
    elif kind == "csv.dicts":
        res = csv_dicts(data)
    elif kind == "xlsx.inspect":
        res = xlsx_inspect(data, p)
    elif kind == "xlsx.snapshot":
        res = xlsx_snapshot(data, p)
    elif kind == "xlsx.write":
        res = xlsx_write(data, p)
    elif kind == "zip.read":
        res = zip_read(data, p)
    elif kind == "wbfund.open":
        res = wbfund_open(data, p)
    elif kind == "probe":
        res = probe(data, p)
    else:
        res = control(data, p)
        if res in ("WRONG_DIGEST", "EXTRA_FIELD", "WRONG_PARSER"):
            extra, res = res, {"text": "x"}
    doc = {"schema": RESULT_SCHEMA, "job_id": req["job_id"], "kind": kind, "input_sha256": req["input_sha256"] if extra != "WRONG_DIGEST" else "0" * 64,
           "parser": req.get("parser") if extra != "WRONG_PARSER" else "0" * 64, "result": res}           # R03-49 wp: echo the parser version
    if extra == "EXTRA_FIELD":
        doc["approve"] = True
    sys.stdout.write(json.dumps(doc, ensure_ascii=True, allow_nan=False, separators=(",", ":"))); sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
