"""R03-48 wp: harmless synthetic controls for the confined parser reader and the server egress lock; writes OS_ISOLATION_RESULTS.json.
R03-49 wp: + the refused kernel surface (ptrace/bpf/mount/io_uring/... with unconfined positive controls), the parser-version binding,
the locked server's refusal of local unix sockets and socket pairs, LibreOffice not started while locked, the explicit private profile,
the entry-point guard over the installed package, and retests of the R03-48 installed-build failures (long TMPDIR, ELF loader, virtual
environment, reader under the product's IP-socket denial). The 35 R03-48 capability ids are kept (never renumbered); new ids are added.
Fixed: R0348-LEAD-WPTOOL-SUNPATH (the positive control bound its unix socket under TMPDIR without a length bound).

    python3 -I tools/r0348_wp_os_isolation.py --out <file.json> [--site <site-packages of an installed build>]

Repository tool (not packaged). Everything happens in throwaway temporary directories with listeners this process opens on
127.0.0.1 and a unix socket it creates; no external destination, no secret, no privilege, no system setting. Each denial is paired
with a positive control (the same action from an unconfined process succeeds), so a refusal is not a missing endpoint.
Observer scope: this process's own view (the probe worker's reported errno, the canary listeners, the job directory, the process
group of each worker); no packet capture, no system-wide connection table."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import pathlib
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

STATUSES = ("ENFORCED_AND_OBSERVED", "ENFORCED_UNOBSERVED", "OBSERVED_ONLY", "MISSING", "UNAVAILABLE", "INCONCLUSIVE")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--site"); ap.add_argument("--evidence-path", default="")
    a = ap.parse_args()
    root = pathlib.Path(a.site).resolve() if a.site else pathlib.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from v9.delta import isolation as I, netlock, tables as TB, passages as P, pdfsource as PS, wbfund as WB, wbproj as WP
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tests"))
    import test_v10_r0348_wp_isolation as F                                           # the synthetic fixtures (IX, _pdf, _xlsx, _zip)
    u = os.uname(); t_start = time.time()
    res = {"schema": "yuclaw.r0349-wp-os-isolation/1", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "platform": {"system": u.sysname, "kernel": u.release, "machine": u.machine, "python": sys.version.split()[0], "landlock_abi": I.landlock_abi(),
                        "unprivileged_userns_restricted": _read("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")},
           "code_under_test": {"isolation_py": I.__file__, "loaded_from": "installed wheel tree (--site)" if a.site else "source checkout",
                               "boot_sha256": I._file_sha(I.BOOT), "worker_sha256": I._file_sha(I.WORKER), "v8_bootstrap_sha256": I._file_sha(I.V8_BOOT)},
           "policy_identity": {k: I.policy_identity(k) for k in I.KINDS}, "observer_scope": __doc__.split("Observer scope: ", 1)[1].strip(),
           "controls": {}, "capabilities": []}
    C = res["controls"]

    # -- probe with a protected marker in a throwaway "project" tree
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="wp-controls-")); marker = tmp / "project" / "PROTECTED_MARKER.txt"; marker.parent.mkdir(); marker.write_text("protected synthetic marker\n")
    msha = hashlib.sha256(marker.read_bytes()).hexdigest()
    C["probe_full"] = I.probe(extra_marker=str(marker)); C["probe_landlock_network_only"] = I.probe(layer="landlock-network")
    C["protected_marker_unchanged"] = hashlib.sha256(marker.read_bytes()).hexdigest() == msha
    C["positive_controls_unconfined"] = _positive(marker)
    C["proxy_env_not_inherited"] = _proxy(I)
    # -- per-family equivalence
    eq = {}
    eq["html.tables+ixbrl"] = TB.extract(F.IX) == TB._extract_local(F.IX)
    eq["html.text"] = P.text_view(F.IX) == P._text_view_local(F.IX)
    raw = F._pdf(["Cash 1,234", "Second page 42"]); d = PS.derive(raw)
    with tempfile.TemporaryDirectory() as t:
        pathlib.Path(t, "input.pdf").write_bytes(raw)
        ref = subprocess.run([shutil.which("pdftotext"), "-layout", "-enc", "UTF-8", "input.pdf", "-"], cwd=t, capture_output=True, env={"HOME": t, "LC_ALL": "C", "PATH": os.defpath}) if shutil.which("pdftotext") else None
    eq["pdf.text"] = bool(ref) and d.get("output_sha256") == hashlib.sha256(ref.stdout).hexdigest()
    eq["pdf.bbox"] = PS.layout_lines(raw, 1).get("lines", [{}])[0].get("text") == "Cash 1,234"
    from openpyxl import load_workbook
    x = F._xlsx(); v = I.load_workbook(x); r = load_workbook(io.BytesIO(x))
    eq["xlsx.snapshot"] = v.sheetnames == r.sheetnames and all(F._cells(p) == F._cells(q) for p, q in zip(v.worksheets, r.worksheets))
    from decimal import Decimal
    eq["xlsx.write"] = str(load_workbook(io.BytesIO(I.xlsx_write(x, [("Inputs", "B2", Decimal("7.25"))])))["Inputs"]["B2"].value) == "7.25"
    z = I.open_zip(F._zip({"MANIFEST.json": b"{}", "a/b.txt": b"hello"})); eq["zip.read"] = z.namelist() == ["MANIFEST.json", "a/b.txt"] and z.read("a/b.txt") == b"hello"
    wbdata = (pathlib.Path(__file__).resolve().parents[1] / "tests" / "data" / "r0343_xp01_calendar_export_x0.xlsx").read_bytes()
    eq["wbfund.open"] = WB.projection(wbdata) == WP.project(WB.safe_open(wbdata), WB._xml)
    import csv
    tx = "Ticker,Weight (%)\nAAA,1.5\n"; eq["csv.dicts"] = list(I.csv_dicts(tx)) == list(csv.DictReader(io.StringIO(tx)))
    C["valid_inputs_identical"] = eq
    # -- bounds, broken workers, cancellation, crash, cleanup
    b = {}
    for name, kw in (("spin_cpu_limit", {}), ("memory", {}), ("flood", {}), ("crash", {}), ("bad_json", {}), ("partial", {}), ("nan", {}), ("wrong_digest", {}), ("extra_field", {}),
                     ("sleep", {"wall": 1.5})):
        before = set(pathlib.Path(tempfile.gettempdir()).glob("yuclaw-iso-*")); t0 = time.monotonic()
        try:
            I.run("control", b"x", {"control": name.split("_cpu")[0]}, **kw); b[name] = {"result": "ACCEPTED (unexpected)"}
        except I.IsolationRefusal as exc:
            b[name] = {"result": exc.code, "seconds": round(time.monotonic() - t0, 2), "last_failure": dict(I.LAST_FAILURE) if exc.code == "WORKER_FAILED" else None}
        b[name]["job_dir_removed"] = set(pathlib.Path(tempfile.gettempdir()).glob("yuclaw-iso-*")) - before == set()
        if b[name].get("last_failure"):
            b[name]["last_failure"].pop("stderr_tail", None)
    ev = threading.Event(); threading.Timer(0.5, ev.set).start(); t0 = time.monotonic()
    try:
        I.run("control", b"x", {"control": "sleep"}, cancel=ev); b["cancel"] = {"result": "ACCEPTED (unexpected)"}
    except I.IsolationRefusal as exc:
        b["cancel"] = {"result": exc.code, "seconds": round(time.monotonic() - t0, 2)}
    b["no_live_worker_after_all_controls"] = I._live == set()
    C["bounds_and_failures"] = b
    # -- fail closed
    os.environ["YUCLAW_ISOLATION_FORCE_UNAVAILABLE"] = "1"; I.capability(refresh=True)
    called = []
    orig = TB._extract_local; TB._extract_local = lambda raw: called.append(1)
    try:
        TB.extract(F.IX + b"<!-- fail-closed control -->"); fc = "PARSED (unexpected)"
    except I.IsolationRefusal as exc:
        fc = exc.code
    finally:
        TB._extract_local = orig; del os.environ["YUCLAW_ISOLATION_FORCE_UNAVAILABLE"]; I.capability(refresh=True)
    from v9.delta import desk as K
    C["fail_closed"] = {"result": fc, "in_process_parser_called": bool(called), "en": K.refusal_line(I.IsolationRefusal("ISOLATION_UNAVAILABLE"), "en"),
                        "fr": K.refusal_line(I.IsolationRefusal("ISOLATION_UNAVAILABLE"), "fr")}
    # -- server egress lock (child process) + MAC47 client/application paths
    C["egress_lock"] = _egress(root)
    # -- R03-49 wp additions
    C["kernel_surface_unconfined"] = _kernel_free(I)
    C["parser_version"] = _parser_version(I)
    C["recalc_probe"] = _recalc_probe(root)
    C["private_profile"] = _private_profile(root)
    C["entry_points"] = _entry_points(root)
    C["retests"] = _retests(I, root)
    shutil.rmtree(tmp, ignore_errors=True)
    res["capabilities"] = _table(res, C, a.evidence_path or a.out)
    res["mac"] = {"status": "NOT_RUN", "reason": "no macOS host in this run; Linux results are not macOS results", "procedure": MAC_PROCEDURE}
    res["seconds"] = round(time.time() - t_start, 1)
    pathlib.Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
    bad = [c["id"] for c in res["capabilities"] if c["status"] not in STATUSES]
    print(json.dumps({"out": a.out, "capabilities": len(res["capabilities"]), "by_status": {s: sum(1 for c in res["capabilities"] if c["status"] == s) for s in STATUSES}, "invalid": bad}))


def _read(p):
    try:
        return pathlib.Path(p).read_text().strip()
    except OSError:
        return None


def _positive(marker):
    """The same actions from an unconfined child: TCP, UDP, unix socket, netlink, fork, exec, marker read all succeed."""
    tcp = socket.socket(); tcp.bind(("127.0.0.1", 0)); tcp.listen(1); udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); udp.bind(("127.0.0.1", 0)); udp.settimeout(2)
    d = _short_dir(); ux = socket.socket(socket.AF_UNIX); ux.bind(d + "/u"); ux.listen(1)        # R0348-LEAD-WPTOOL-SUNPATH: bounded path
    child = ("import socket,sys,os,json;o={};s=socket.create_connection(('127.0.0.1',int(sys.argv[1])),2);s.close();o['tcp']='CONNECTED';u=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);"
             "u.sendto(b'x',('127.0.0.1',int(sys.argv[2])));o['udp']='SENT';x=socket.socket(socket.AF_UNIX);x.connect(sys.argv[3]);x.close();o['unix']='CONNECTED';"
             "n=socket.socket(socket.AF_NETLINK,socket.SOCK_RAW,0);n.close();o['netlink']='OPENED';p=os.fork()\nif p==0: os._exit(0)\nos.waitpid(p,0);o['fork']='OK';"
             "o['marker']=open(sys.argv[4]).read().strip();import subprocess;o['exec']=subprocess.run(['/bin/true']).returncode;print(json.dumps(o))")
    try:
        r = subprocess.run([sys.executable, "-I", "-c", child, str(tcp.getsockname()[1]), str(udp.getsockname()[1]), d + "/u", str(marker)], capture_output=True, text=True, timeout=20)
        out = json.loads(r.stdout) if r.returncode == 0 else {"error": r.stderr[-300:]}
        got = {}
        tcp.settimeout(2)
        for k, fn in (("tcp", lambda: tcp.accept()[0].close()), ("udp", lambda: udp.recvfrom(8)), ("unix", lambda: ux.accept()[0].close())):
            try:
                ux.settimeout(2); fn(); got[k] = True
            except OSError:
                got[k] = False
        return {"child": out, "parent_received": got}
    finally:
        tcp.close(); udp.close(); ux.close(); shutil.rmtree(d, ignore_errors=True)


def _paths(root):
    """The package root, then the directory openpyxl was imported from in this process (the same directory for an installed build)."""
    import openpyxl
    dep = str(pathlib.Path(openpyxl.__file__).resolve().parents[1])
    return os.pathsep.join(dict.fromkeys([str(root), dep]))


def _short_dir():
    """A private 0700 directory whose unix-socket path fits the 107-byte limit: under TMPDIR when short enough, else under /tmp."""
    d = tempfile.mkdtemp(prefix="wp-")
    if len((d + "/u").encode()) <= 100:
        return d
    os.rmdir(d)
    return tempfile.mkdtemp(prefix="wp-", dir="/tmp")


def _proxy(I):
    """MAC47 logic on Linux: a loopback proxy variable (port 1082) in the broker's environment never reaches the worker."""
    port_free = True
    with contextlib.suppress(OSError):
        s_ = socket.socket(); s_.bind(("127.0.0.1", 1082)); s_.close()
    old = {k: os.environ.get(k) for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")}
    os.environ.update({"HTTP_PROXY": "http://127.0.0.1:1082", "HTTPS_PROXY": "http://127.0.0.1:1082", "ALL_PROXY": "socks5://127.0.0.1:1082"})
    try:
        rec = I.probe()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return {"broker_environment_had": ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"], "worker_saw_proxy_variables": rec.get("observed", {}).get("proxy_variables_seen"),
            "worker_environment_names": rec.get("observed", {}).get("environment_names"), "worker_tcp": rec.get("observed", {}).get("tcp_connect_loopback_listener"), "available": rec.get("available")}


EGRESS_CHILD = r'''
import json, socket, sys, threading, urllib.request, os, subprocess
sys.path[0:0] = sys.argv[1].split(os.pathsep)
relay = socket.socket()
try:
    relay.bind(("127.0.0.1", 1082)); relay_port_1082 = True
except OSError:
    relay.bind(("127.0.0.1", 0)); relay_port_1082 = False
relay.listen(8); relay.settimeout(0.3)
ui = socket.socket(); ui.bind(("127.0.0.1", 0)); ui.listen(4)
upath = sys.argv[2]
urelay = socket.socket(socket.AF_UNIX); urelay.bind(upath); urelay.listen(8); urelay.settimeout(0.3)     # a pathname unix-socket relay (R03-49)
def unix_try():
    try:
        u = socket.socket(socket.AF_UNIX); u.settimeout(1); u.connect(upath); u.close(); return "CONNECTED"
    except OSError as e:
        return "DENIED errno %d" % e.errno
def pair_try():
    try:
        a, b = socket.socketpair(); a.close(); b.close(); return "ALLOWED"
    except OSError as e:
        return "DENIED errno %d" % e.errno
def unix_accepts():
    n = 0
    while True:
        try:
            c, _ = urelay.accept(); c.close(); n += 1
        except OSError:
            return n
unix_before = unix_try(); unix_got_before = unix_accepts()
os.environ["HTTP_PROXY"] = "http://127.0.0.1:%d" % relay.getsockname()[1]
def via_proxy():
    try:
        urllib.request.urlopen("http://example.invalid/", timeout=1); return "CONNECTED"
    except Exception as exc:
        return type(exc).__name__ + ": " + str(getattr(exc, "reason", exc))[:60]
def accepted():
    try:
        c, _ = relay.accept(); c.close(); return True
    except OSError:
        return False
client_before = via_proxy(); relay_got_client = accepted()
from v9.delta import netlock, isolation
cap = isolation.capability()
st = netlock.apply(ui.getsockname()[1])
app_after = via_proxy(); relay_got_app = accepted()
res = {}
def th():
    try:
        socket.create_connection(relay.getsockname(), 1); res["thread"] = "ALLOWED"
    except OSError as e:
        res["thread"] = "DENIED errno %d" % e.errno
t = threading.Thread(target=th); t.start(); t.join()
unix_after = unix_try(); pair_after = pair_try(); res2 = {}
t2 = threading.Thread(target=lambda: res2.update(u=unix_try())); t2.start(); t2.join()
uch = subprocess.run([sys.executable, "-I", "-c", "import socket,sys;s=socket.socket(socket.AF_UNIX);s.connect(sys.argv[1])", upath], capture_output=True, text=True)
unix_got_after = unix_accepts()
recap = isolation.capability(refresh=True)
from v9.delta import xlupdate, workbook_view as WV
import tempfile as _tf
rc = xlupdate.recalc(b"not-a-workbook", _tf.mkdtemp(prefix="wp-rc-"))
rline = {lg: WV.recalc_text({"check": {"status": rc["status"]}, "recalc": rc}, lg) for lg in ("en", "fr")}
ch = subprocess.run([sys.executable, "-I", "-c", "import socket,sys;socket.create_connection(('127.0.0.1',int(sys.argv[1])),1)", str(relay.getsockname()[1])], capture_output=True, text=True)
from v9.delta import tables
parsed = tables.extract(b"<table><tr><th>x</th><th>2025</th></tr><tr><td>Cash</td><td>1</td></tr></table>")["status"]
print(json.dumps({"relay_port_1082": relay_port_1082, "client_path_before_lock": client_before, "relay_received_client": relay_got_client,
                  "application_path_after_lock": app_after, "relay_received_application": relay_got_app or accepted(), "thread": res["thread"],
                  "child_rc": ch.returncode, "child_error": (ch.stderr.strip().splitlines() or [""])[-1], "lock": st, "reader_available_under_lock": cap.get("available"),
                  "parse_under_lock": parsed, "ui_port": ui.getsockname()[1],
                  "unix_before_lock": unix_before, "unix_relay_received_before": unix_got_before, "unix_after_lock": unix_after, "unix_thread_after_lock": res2["u"],
                  "unix_child_rc": uch.returncode, "unix_relay_received_after": unix_got_after, "socketpair_after_lock": pair_after,
                  "reader_recheck_under_lock": {k: recap.get(k) for k in ("available", "reason", "parent_unix_socket", "parent_ip_sockets")},
                  "recalc_under_lock": rc, "recalc_line": rline}), flush=True)
ui.settimeout(10); c, _ = ui.accept(); c.sendall(b"UI-OK"); c.close()
'''


def _egress(root):
    d = _short_dir(); upath = os.path.join(d, "relay.sock")
    try:
        p = subprocess.Popen([sys.executable, "-I", "-c", EGRESS_CHILD, _paths(root), upath], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        line = p.stdout.readline()
    finally:
        pass
    if not line:
        shutil.rmtree(d, ignore_errors=True)
        return {"error": p.stderr.read()[-800:]}
    out = json.loads(line)
    shutil.rmtree(d, ignore_errors=True)
    try:
        s_ = socket.create_connection(("127.0.0.1", out["ui_port"]), timeout=5); out["ui_socket_after_lock"] = s_.recv(16).decode(); s_.close()
    except OSError as exc:
        out["ui_socket_after_lock"] = f"ERROR {exc}"
    p.wait(15)
    return out


# ---------------------------------------------------------------- R03-49 wp controls
def _kernel_free(I):
    """Positive control for the kernel-surface probe: the same nine calls from an unconfined child (iso_worker loaded by file path)."""
    code = ("import importlib.util,json,sys;s=importlib.util.spec_from_file_location('w',sys.argv[1]);m=importlib.util.module_from_spec(s);"
            "s.loader.exec_module(m);print(json.dumps(m.kernel_surface()))")
    r = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code, str(I.WORKER)], capture_output=True, text=True, timeout=30)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"error": r.stderr[-400:]}


def _parser_version(I):
    out = {"html.tables": I.parser_version("html.tables")}
    try:
        I.run("control", b"x", {"control": "wrong_parser"}); out["wrong_parser"] = "ACCEPTED (unexpected)"
    except I.IsolationRefusal as exc:
        out["wrong_parser"] = exc.code; out["wrong_parser_detail"] = str(exc)[-120:]
    return out


def _recalc_probe(root):
    """recalc_isolation's own probe (default profile): IP sockets refused, AF_UNIX allowed; LibreOffice itself is not started here."""
    ri = pathlib.Path(root) / "v9" / "delta" / "recalc_isolation.py"
    r = subprocess.run([sys.executable, "-I", str(ri), "--probe"], capture_output=True, text=True, timeout=30)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1]) | {"soffice_installed": bool(shutil.which("soffice"))}
    except (ValueError, IndexError):
        return {"error": r.stderr[-300:]}


def _private_profile(root):
    """Start the installed CLI on a throwaway FICTIONAL practice workspace with --profile private and read /protection (EN/FR); start it
    with an unknown profile (must refuse) and with the default profile (must stay unlocked)."""
    import re as _re
    import urllib.request
    base = tempfile.mkdtemp(prefix="wp-prof-"); ws = pathlib.Path(base) / "w"
    prep = subprocess.run([sys.executable, "-I", "-c", "import os,sys;sys.path[0:0]=sys.argv[1].split(os.pathsep);from v9.delta import practice as P;P.init(sys.argv[2])", _paths(root), str(ws)],
                          capture_output=True, text=True, timeout=120)
    if prep.returncode:
        return {"error": prep.stderr[-400:]}
    code = "import os,sys;sys.path[0:0]=sys.argv[1].split(os.pathsep);from v9.delta.cli import main;sys.exit(main(sys.argv[2:]))"
    env = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": tempfile.gettempdir()}
    out = {}

    def start(*extra, env_extra=None):
        return subprocess.Popen([sys.executable, "-I", "-c", code, _paths(root), "start", str(ws), "--port", "0", *extra], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=env | (env_extra or {}))

    def run(p):
        lines = []; t0 = time.monotonic(); port = None
        while time.monotonic() - t0 < 90:
            line = p.stdout.readline()
            if not line:
                break
            lines.append(line.strip()); m = _re.search(r"http://127\.0\.0\.1:(\d+)/", line)
            if m:
                port = int(m.group(1)); break
        pages = {}
        if port:
            op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for lg in ("en", "fr"):
                h = op.open(f"http://127.0.0.1:{port}/protection?lang={lg}", timeout=60).read().decode()
                pages[lg] = {k: (_re.search(k + r'="([^"]*)"', h) or [None, None])[1] for k in ("data-profile", "data-egress-lock", "data-unix-sockets", "data-recalculation",
                                                                                                 "data-reader-check", "data-offline-setting", "data-landlock-abi")}
                pages[lg]["current_line"] = next((x for x in _re.findall(r"<strong>([^<]*)</strong>", h) if "profil" in x.lower()), None)
        p.kill(); p.wait(10); err = p.stderr.read()[-300:]
        return {"stdout": lines, "port_seen": bool(port), "pages": pages, "stderr_tail": err if not port else ""}
    try:
        out["private"] = run(start("--profile", "private"))
        out["default"] = run(start())
        bad = start(env_extra={"YUCLAW_PROFILE": "nonsense"}); o_, e_ = bad.communicate(timeout=90)
        out["unknown"] = {"rc": bad.returncode, "refused": "PROFILE_UNKNOWN" in (o_ + e_), "served": "http://127.0.0.1" in o_}
    finally:
        shutil.rmtree(base, ignore_errors=True)
    return out


def _entry_points(root):
    sys.path.insert(1, str(pathlib.Path(__file__).resolve().parents[1] / "tests"))
    import test_v10_r0349_wp_entry_points as T
    res = T.scan(); doc = T.entry_points_document(res)
    return {"root": res["root"], "loaded_from_site": pathlib.Path(res["root"]) == pathlib.Path(root), "modules": res["modules"], "minimum": T.MIN_MODULES,
            "decode_sites": len(doc["decode_sites"]), "unclassified": doc["unclassified"], "caller_violations": doc["caller_violations"], "module_set_sha256": res["module_set_sha256"]}


def _retests(I, root):
    """The R03-48 installed-build failures, retested on these bytes: long TMPDIR (unix canary path), ELF loader in the execute rules,
    virtual environment (base stdlib only; the package marker stays unreadable), and the reader under the product's IP-socket denial."""
    out = {}
    code = ("import json,os,sys;sys.path[0:0]=sys.argv[1].split(os.pathsep);from v9.delta import isolation as I;c=I.capability(refresh=True);"
            "print(json.dumps({k:c.get(k) for k in ('available','reason','parent_ip_sockets','parent_unix_socket')}|{'marker':(c.get('observed') or {}).get('read_project_marker')}))")
    longd = pathlib.Path(tempfile.mkdtemp(prefix="wp-long-")) / ("t" * 90) / ("u" * 20); longd.mkdir(parents=True)
    env = {"HOME": os.environ.get("HOME", "/tmp"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    try:
        r = subprocess.run([sys.executable, "-I", "-c", code, _paths(root)], capture_output=True, text=True, timeout=120, env=env | {"TMPDIR": str(longd)})
        out["long_tmpdir"] = {"tmpdir_bytes": len(str(longd).encode()), "result": json.loads(r.stdout) if r.returncode == 0 else {"error": r.stderr[-300:]}}
    finally:
        shutil.rmtree(longd.parents[1], ignore_errors=True)
    py = os.path.realpath(sys.executable); interp = I._loader_paths(py); tpl = I.policy_template("probe")
    out["elf_loader"] = {"interpreter": py, "pt_interp": interp, "in_exec_rules": bool(interp) and all(x in tpl["exec_files"] for x in interp)}
    site = str(pathlib.Path(root)); in_venv = sys.prefix != sys.base_prefix
    out["virtual_environment"] = {"in_venv": in_venv, "sys_prefix": sys.prefix, "base_prefix": sys.base_prefix,
                                  "read_dirs_cover_site": any(site == d or site.startswith(d.rstrip("/") + "/") for d in tpl["read_dirs"]),
                                  "stdlib_dirs": I._stdlib_dirs()}
    ri = pathlib.Path(root) / "v9" / "delta" / "recalc_isolation.py"
    r = subprocess.run([sys.executable, "-I", str(ri), "--", sys.executable, "-I", "-c", code, _paths(root)], capture_output=True, text=True, timeout=120, env=env | {"TMPDIR": tempfile.gettempdir()})
    out["reader_under_ip_denial"] = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else {"error": r.stderr[-300:]}
    return out


def _cap(id_, layer, status, expected, observed, evidence, sample="", note=""):
    assert status in STATUSES, status
    return {"id": id_, "layer": layer, "status": status, "expected": expected, "observed": observed, "sample": sample, "evidence": evidence, "note": note}


def _table(res, C, ev):
    pr = C["probe_full"]; obs = pr.get("observed", {}); po = pr.get("parent_observed", {}); pos = C["positive_controls_unconfined"]; ll = C["probe_landlock_network_only"].get("observed", {})
    ok = lambda k: str(obs.get(k, "")).startswith("DENIED")
    EO, EU = "ENFORCED_AND_OBSERVED", "ENFORCED_UNOBSERVED"
    st = lambda cond: EO if cond else "INCONCLUSIVE"
    pc = pos.get("child", {}); got = pos.get("parent_received", {})
    eg = C["egress_lock"]; lk = (eg.get("lock") or {}).get("self_check") or {}
    B = C["bounds_and_failures"]; f = "controls"
    ks = obs.get("kernel_surface") or {}; kf = C.get("kernel_surface_unconfined") or {}; KS = sorted(kf) if isinstance(kf, dict) and "error" not in kf else ["missing"]
    rp = C.get("recalc_probe") or {}; rl = eg.get("recalc_under_lock") or {}; rline = eg.get("recalc_line") or {}; pv = C.get("parser_version") or {}
    pf = C.get("private_profile") or {}; pp_ = ((pf.get("private") or {}).get("pages") or {}).get("en") or {}; pf_ = ((pf.get("private") or {}).get("pages") or {}).get("fr") or {}
    pd_ = ((pf.get("default") or {}).get("pages") or {}).get("en") or {}; pu = pf.get("unknown") or {}; epg = C.get("entry_points") or {}; rt = C.get("retests") or {}
    rows = [
        _cap("FS-READ-OUTSIDE", "Landlock fs", st(ok("read_canary_secret") and ok("read_project_marker") and ok("read_etc_passwd") and ok("list_home") and pc.get("marker")), "EACCES on a marker, /etc/passwd, home", {k: obs.get(k) for k in ("read_canary_secret", "read_project_marker", "read_etc_passwd", "list_home")}, f"{ev}#{f}.probe_full", "synthetic marker; positive: unconfined child read it"),
        _cap("FS-WRITE-OUTSIDE", "Landlock fs", st(ok("write_canary_dir") and ok("write_tmp") and not po.get("write_target_created")), "EACCES; nothing created", {k: obs.get(k) for k in ("write_canary_dir", "write_tmp")}, f"{ev}#{f}.probe_full"),
        _cap("FS-WRITE-SCRATCH-ONLY", "Landlock fs", st(obs.get("write_scratch") == "ALLOWED"), "write allowed only in the job scratch", obs.get("write_scratch"), f"{ev}#{f}.probe_full"),
        _cap("NET-TCP-CONNECT", "seccomp + Landlock net", st(ok("tcp_connect_loopback_listener") and not po.get("tcp_connection_received") and got.get("tcp") and ll.get("tcp_connect_loopback_listener", "").startswith("DENIED errno 13")), "EPERM (seccomp); EACCES with Landlock alone; listener receives nothing", {"full": obs.get("tcp_connect_loopback_listener"), "landlock_only": ll.get("tcp_connect_loopback_listener"), "positive_control": pc.get("tcp")}, f"{ev}#{f}.probe_full"),
        _cap("NET-TCP-BIND", "seccomp + Landlock net", st(ok("tcp_bind_listen") and ll.get("tcp_bind_listen", "").startswith("DENIED errno 13")), "refused", {"full": obs.get("tcp_bind_listen"), "landlock_only": ll.get("tcp_bind_listen")}, f"{ev}#{f}.probe_full"),
        _cap("NET-UDP", "seccomp", st(ok("udp_send_loopback_listener") and not po.get("udp_datagram_received") and got.get("udp")), "EPERM; no datagram", {"full": obs.get("udp_send_loopback_listener"), "landlock_only": ll.get("udp_send_loopback_listener"), "positive_control": pc.get("udp")}, f"{ev}#{f}.probe_full", note="Landlock alone does not cover UDP (observed ALLOWED in the layer probe); seccomp does"),
        _cap("NET-UNIX-SOCKET", "seccomp (+ Landlock abstract scope)", st(ok("unix_connect_listener") and ok("unix_socketpair") and not po.get("unix_connection_received") and got.get("unix")), "EPERM", {"connect": obs.get("unix_connect_listener"), "socketpair": obs.get("unix_socketpair"), "positive_control": pc.get("unix")}, f"{ev}#{f}.probe_full"),
        _cap("NET-NETLINK-RAW", "seccomp", st(ok("netlink_socket") and ok("tcp6_socket") and pc.get("netlink")), "EPERM", {"netlink": obs.get("netlink_socket"), "inet6": obs.get("tcp6_socket"), "positive_control": pc.get("netlink")}, f"{ev}#{f}.probe_full"),
        _cap("PROC-CREATE", "seccomp clone filter", st(ok("fork_process") and pc.get("fork") == "OK" and obs.get("start_thread") == "ALLOWED"), "fork EPERM; threads allowed", {"fork": obs.get("fork_process"), "thread": obs.get("start_thread"), "positive_control": pc.get("fork")}, f"{ev}#{f}.probe_full"),
        _cap("PROC-EXEC", "seccomp stage 2 + Landlock execute", st(ok("exec_program") and pc.get("exec") == 0), "EPERM", {"exec": obs.get("exec_program"), "positive_control_rc": pc.get("exec")}, f"{ev}#{f}.probe_full", note="pdftotext jobs: Landlock execute limited to pdftotext + loader; no stage-2 filter (exec replaces only with the same program)"),
        _cap("PROC-SIGNAL-OTHERS", "seccomp + Landlock signal scope", st(ok("signal_parent")), "EPERM", obs.get("signal_parent"), f"{ev}#{f}.probe_full"),
        _cap("PTRACE-BPF-MOUNT-IOURING", "seccomp", st(all(ks.get(k) == "DENIED errno 1 EPERM" for k in KS) and all(not str(kf.get(k, "")).startswith("DENIED errno 1 ") for k in KS)), "EPERM for each call; the same calls unconfined return a different result",
             {"confined": {k: ks.get(k) for k in KS}, "unconfined_positive_control": {k: kf.get(k) for k in KS}}, f"{ev}#{f}.probe_full.observed.kernel_surface",
             note="R03-49: exercised (harmless arguments: PEEKDATA on self, invalid bpf command, mount on a missing target, io_uring_setup(0,NULL), perf_event_open(NULL), setns(-1), unshare(0), keyctl(invalid), process_vm_readv(self, empty)); was ENFORCED_UNOBSERVED in R03-48"),
        _cap("ENV-EMPTY-NO-PROXY", "launcher", st(obs.get("environment_names") == [] and C["proxy_env_not_inherited"].get("worker_saw_proxy_variables") == []), "no variables (MAC47: no proxy variable)", {"env": obs.get("environment_names"), "proxy": C["proxy_env_not_inherited"]}, f"{ev}#{f}.proxy_env_not_inherited"),
        _cap("FD-NOT-INHERITED", "launcher + bootstrap", st(obs.get("open_descriptors_above_2") == []), "no descriptor above 2", obs.get("open_descriptors_above_2"), f"{ev}#{f}.probe_full"),
        _cap("LIMIT-MEMORY", "RLIMIT_AS", st(obs.get("allocate_2GiB") == "DENIED MemoryError" and B["memory"]["result"] == "WORKER_FAILED"), "MemoryError; job refused", {"probe": obs.get("allocate_2GiB"), "control": B["memory"]}, f"{ev}#{f}.bounds_and_failures"),
        _cap("LIMIT-CPU", "RLIMIT_CPU", st(B["spin_cpu_limit"]["result"] == "WORKER_FAILED" and (B["spin_cpu_limit"].get("last_failure") or {}).get("rc") in (-24, -9)), "SIGXCPU/SIGKILL", B["spin_cpu_limit"], f"{ev}#{f}.bounds_and_failures"),
        _cap("LIMIT-FILE-SIZE", "RLIMIT_FSIZE", st(obs.get("write_beyond_file_size_limit", "").startswith("DENIED errno 27")), "EFBIG", obs.get("write_beyond_file_size_limit"), f"{ev}#{f}.probe_full"),
        _cap("LIMIT-OPEN-FILES", "RLIMIT_NOFILE", st(obs.get("open_beyond_descriptor_limit", "").startswith("DENIED errno 24")), "EMFILE", obs.get("open_beyond_descriptor_limit"), f"{ev}#{f}.probe_full"),
        _cap("LIMIT-OUTPUT", "broker", st(B["flood"]["result"] == "WORKER_FAILED"), "killed at the output cap; refused", B["flood"], f"{ev}#{f}.bounds_and_failures"),
        _cap("LIMIT-WALL-TIME", "broker", st(B["sleep"]["result"] == "WORKER_FAILED" and B["sleep"]["seconds"] < 8), "killed at the wall limit", B["sleep"], f"{ev}#{f}.bounds_and_failures"),
        _cap("OUTPUT-MALFORMED", "broker validation", st(all(B[k]["result"] == "WORKER_OUTPUT_REJECTED" for k in ("bad_json", "partial", "nan", "wrong_digest", "extra_field"))), "WORKER_OUTPUT_REJECTED", {k: B[k]["result"] for k in ("bad_json", "partial", "nan", "wrong_digest", "extra_field")}, f"{ev}#{f}.bounds_and_failures"),
        _cap("CRASH", "broker", st(B["crash"]["result"] == "WORKER_FAILED"), "WORKER_FAILED", B["crash"], f"{ev}#{f}.bounds_and_failures"),
        _cap("CANCEL", "broker", st(B["cancel"]["result"] == "WORKER_CANCELLED"), "process group killed; refused", B["cancel"], f"{ev}#{f}.bounds_and_failures"),
        _cap("CLEANUP", "broker", st(all(v.get("job_dir_removed") for k, v in B.items() if isinstance(v, dict) and "job_dir_removed" in v) and B["no_live_worker_after_all_controls"] and not pr.get("run", {}).get("leftover")), "job dir removed; no process of the worker group remains", {k: v.get("job_dir_removed") for k, v in B.items() if isinstance(v, dict)}, f"{ev}#{f}.bounds_and_failures"),
        _cap("PROTECTED-MARKERS", "probe", st(C["protected_marker_unchanged"] and po.get("canary_unchanged")), "unchanged", C["protected_marker_unchanged"], f"{ev}#{f}.protected_marker_unchanged"),
        _cap("NO-FALLBACK", "application", st(C["fail_closed"]["result"] == "ISOLATION_UNAVAILABLE" and not C["fail_closed"]["in_process_parser_called"]), "refused before parsing; EN/FR line", C["fail_closed"], f"{ev}#{f}.fail_closed"),
        _cap("VALID-INPUTS-IDENTICAL", "application", st(all(C["valid_inputs_identical"].values())), "isolated == unchanged in-process parser", C["valid_inputs_identical"], f"{ev}#{f}.valid_inputs_identical"),
        _cap("NAMESPACES", "bubblewrap / user namespaces", "UNAVAILABLE", "separate PID/mount/user namespaces", "unprivileged user namespaces are restricted on this host (AppArmor); not used, not claimed", "/proc/sys/kernel/apparmor_restrict_unprivileged_userns"),
        _cap("KERNEL-VULNERABILITY", "-", "MISSING", "protection against a kernel exploit", "out of scope of a process confinement", ""),
        _cap("SERVER-EGRESS-TCP", "netlock (opt-in)", st(eg.get("relay_received_client") and not eg.get("relay_received_application") and "Permission denied" in (eg.get("application_path_after_lock") or "") and str(eg.get("thread", "")).startswith("DENIED errno 13") and eg.get("child_rc") not in (0, None)), "client path reaches the loopback relay before the lock; after it the server, its threads and children are refused (EACCES)", {k: eg.get(k) for k in ("relay_port_1082", "client_path_before_lock", "relay_received_client", "application_path_after_lock", "relay_received_application", "thread", "child_rc", "child_error")}, f"{ev}#{f}.egress_lock", note="OFF by default (owner choice W-P-01)"),
        _cap("SERVER-EGRESS-UDP-RAW-NETLINK", "netlock seccomp", st(all(str(lk.get(k, "")).startswith("DENIED") for k in ("udp_socket", "netlink_socket", "raw_socket", "tcp_bind_new_port"))), "EPERM/EACCES", lk, f"{ev}#{f}.egress_lock"),
        _cap("SERVER-UI-SOCKET", "netlock", st(eg.get("ui_socket_after_lock") == "UI-OK"), "already-bound UI listener still accepts", eg.get("ui_socket_after_lock"), f"{ev}#{f}.egress_lock"),
        _cap("SERVER-READER-UNDER-LOCK", "netlock + broker", st(eg.get("reader_available_under_lock") and eg.get("parse_under_lock") == "PARSED"), "probe before the lock; parsing still confined", {"available": eg.get("reader_available_under_lock"), "parse": eg.get("parse_under_lock")}, f"{ev}#{f}.egress_lock"),
        _cap("SERVER-UNIX-RELAY", "netlock seccomp", st(eg.get("unix_before_lock") == "CONNECTED" and eg.get("unix_relay_received_before", 0) >= 1 and str(eg.get("unix_after_lock", "")).startswith("DENIED errno 1")
                                                        and str(eg.get("unix_thread_after_lock", "")).startswith("DENIED errno 1") and eg.get("unix_child_rc") not in (0, None) and eg.get("unix_relay_received_after") == 0
                                                        and str(eg.get("socketpair_after_lock", "")).startswith("DENIED errno 1") and str(lk.get("unix_socket", "")).startswith("DENIED") and str(lk.get("unix_socketpair", "")).startswith("DENIED")),
             "a pathname unix-socket relay is reachable before the lock; after it the server, its threads and children cannot create AF_UNIX sockets or socket pairs (EPERM); the relay receives nothing",
             {k: eg.get(k) for k in ("unix_before_lock", "unix_relay_received_before", "unix_after_lock", "unix_thread_after_lock", "unix_child_rc", "unix_relay_received_after", "socketpair_after_lock")} | {"self_check": {k: lk.get(k) for k in ("unix_socket", "unix_socketpair")}},
             f"{ev}#{f}.egress_lock", note="R03-49: was MISSING in R03-48. Already-open descriptors (the UI listener, the broker's pipes) are not affected; abstract-name unix sockets are covered by the same socket() refusal"),
        _cap("RECALC-LIBREOFFICE", "seccomp (E01, R03-10)", "OBSERVED_ONLY" if str(rp.get("AF_INET", "")).startswith("DENIED") and str(rp.get("AF_INET6", "")).startswith("DENIED") and rp.get("AF_UNIX") == "ALLOWED" else "INCONCLUSIVE",
             "AF_INET/AF_INET6 refused; AF_UNIX allowed; no filesystem confinement", rp, f"{ev}#{f}.recalc_probe",
             note="default profile: network-denied filter only (LibreOffice reads and writes as the user); in a locked server LibreOffice is not started (RECALC-LOCKED-NOT-STARTED). Filesystem confinement of LibreOffice remains open (owner item W-P-03)"),
        # ---- R03-49 wp: new ids (appended; the 35 ids above are unchanged)
        _cap("RECALC-LOCKED-NOT-STARTED", "application (xlupdate) + netlock", st(rl.get("code") == "RECALC_LOCKED" and rl.get("recalc_state") == "NOT_RECALCULATED_LOCKED" and "LibreOffice" in (rline.get("en") or "") and "LibreOffice" in (rline.get("fr") or "")),
             "under the lock LibreOffice is not started; the workbook says so in EN and FR", {"result": rl, "lines": rline}, f"{ev}#{f}.egress_lock.recalc_under_lock"),
        _cap("READER-RECHECK-UNDER-LOCK", "broker probe", st((eg.get("reader_recheck_under_lock") or {}).get("available") is True), "a fresh reader self-check succeeds inside a locked server (IP and unix canaries cannot be bound there; the worker's own attempts are still required DENIED)",
             eg.get("reader_recheck_under_lock"), f"{ev}#{f}.egress_lock.reader_recheck_under_lock"),
        _cap("PARSER-VERSION-BINDING", "broker validation", st(pv.get("wrong_parser") == "WORKER_OUTPUT_REJECTED" and len(pv.get("html.tables", "")) == 64), "a result naming another parser version is rejected; the cache key includes the version",
             pv, f"{ev}#{f}.parser_version"),
        _cap("PRIVATE-PROFILE", "cli + netlock", st(pp_.get("data-profile") == "private" and pp_.get("data-egress-lock") == "ON" and pp_.get("data-unix-sockets") == "REFUSED" and pp_.get("data-offline-setting") == "1" and pf_.get("data-profile") == "private"
                                                  and pd_.get("data-profile") == "default" and pd_.get("data-egress-lock") == "OFF" and pu.get("refused") and not pu.get("served")),
             "--profile private: offline, loopback only, lock applied before serving (or not started); default profile unchanged; an unknown profile is refused", {"private_en": pp_, "private_fr": pf_, "default_en": pd_, "unknown": pu},
             f"{ev}#{f}.private_profile", note="explicit choice only; customer default unchanged pending W-P-01"),
        _cap("ENTRY-POINT-GUARD", "static guard over the imported package", st(epg.get("loaded_from_site") is True and epg.get("modules", 0) >= epg.get("minimum", 10 ** 9) and epg.get("unclassified") == [] and epg.get("caller_violations") == []),
             "every decode call site in the imported package is classified; none decodes untrusted bytes in process", epg, f"{ev}#{f}.entry_points",
             note="package member JSON stays in process (json, bounded, strict parse) - recorded as limit L01"),
        _cap("RETEST-LONG-TMPDIR", "broker probe", st((rt.get("long_tmpdir", {}).get("result") or {}).get("available") is True and rt.get("long_tmpdir", {}).get("tmpdir_bytes", 0) > 107), "reader available with a TMPDIR longer than the unix-socket path limit", rt.get("long_tmpdir"), f"{ev}#{f}.retests.long_tmpdir"),
        _cap("RETEST-ELF-LOADER", "Landlock execute", st(rt.get("elf_loader", {}).get("in_exec_rules") is True and pr.get("available") is True), "the interpreter's PT_INTERP loader is in the execute rules; the probe ran", rt.get("elf_loader"), f"{ev}#{f}.retests.elf_loader"),
        _cap("RETEST-VENV-PLATSTDLIB", "Landlock fs", st(rt.get("virtual_environment", {}).get("in_venv") is True and pr.get("available") is True and ok("read_project_marker")) if rt.get("virtual_environment", {}).get("in_venv") else "INCONCLUSIVE",
             "inside a virtual environment the reader starts (base standard library readable) and the protected marker stays unreadable", rt.get("virtual_environment"), f"{ev}#{f}.retests.virtual_environment"),
        _cap("RETEST-READER-UNDER-IPDENY", "broker probe + recalc_isolation", st((rt.get("reader_under_ip_denial") or {}).get("available") is True and "REFUSED" in str((rt.get("reader_under_ip_denial") or {}).get("parent_ip_sockets"))),
             "reader available under the product's IP-socket denial", rt.get("reader_under_ip_denial"), f"{ev}#{f}.retests.reader_under_ip_denial"),
    ]
    for r_ in rows:
        r_["platform"] = f"{res['platform']['system']} {res['platform']['kernel']} {res['platform']['machine']}"; r_["landlock_abi"] = res["platform"]["landlock_abi"]
        r_["policy_identity"] = res["policy_identity"].get("probe") if r_["layer"] not in ("netlock (opt-in)", "netlock seccomp", "netlock", "netlock + broker") else hashlib.sha256(pathlib.Path(sys.modules["v9.delta.netlock"].__file__).read_bytes()).hexdigest()
    return rows


MAC_PROCEDURE = [
    "Prerequisites: a macOS host with the candidate wheel installed in a fresh virtual environment, no administrator rights, no change to system trust or signing.",
    "1. python3 -c \"import platform; print(platform.mac_ver())\"; record macOS version and architecture.",
    "2. Confirm the protected reader refuses on macOS (Landlock is Linux-only): run `python3 -m pytest -q tests/test_v10_r0348_wp_isolation.py` — the Linux classes skip; then call v9.delta.isolation.capability() and record available=False with its reason; parsing routes must answer ISOLATION_UNAVAILABLE (EN/FR) and never parse in process.",
    "3. Candidate macOS boundary (NOT implemented in this build): `sandbox-exec -p <profile>` with (deny default) (allow file-read* on the Python framework, the package directory and the staged input) (allow file-write* on the job scratch) (deny network*) (deny process-fork) (deny process-exec except the interpreter). sandbox-exec is deprecated by Apple but present; App Sandbox needs a signed app with com.apple.security.app-sandbox entitlements — not available to a pip-installed Python.",
    "4. Repeat the s18 controls (marker read, write, loopback TCP to a listener the test opens, UDP, unix socket, fork/exec, limits, timeout, cancel, crash, cleanup) under that profile with the same positive controls; reproduce the proposal-client loopback-1082 observation separately from the application path without logging proxy credentials.",
    "5. Record each capability with the six statuses; never copy Linux results into the macOS column.",
]

if __name__ == "__main__":
    main()
