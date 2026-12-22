"""R03-51 xp: the default server, the explicit outbound lock, the confined reader and the private profile, observed SEPARATELY and
TOGETHER against listeners this tool owns (TCP on 127.0.0.1 standing in for a local relay/proxy, UDP on 127.0.0.1, a unix-socket relay in
its own folder). Linux only. Writes one JSON file.

    python3 -I tools/r0351_xp_server_modes.py --out <file.json> [--site <site-packages of an installed build>]

Each mode runs in its own child process (the lock is per process and irreversible). The page listener (UI) is recorded SEPARATELY from
outbound behaviour: a surviving localhost UI never counts as outbound isolation. Observer scope: the child's reported errno and what each
owned listener received; no packet capture, no system-wide connection table. Nothing outside this tool's temporary folder is touched.
Repository tool (not packaged); developer evidence by Claude, never a macOS or independent result."""
import argparse
import json
import os
import pathlib
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time

CHILD = r'''
import json, os, socket, subprocess, sys, threading
sys.path.insert(0, sys.argv[1]); mode = sys.argv[2]; L = json.loads(sys.argv[3])
from v9.delta import isolation as I, netlock as NL
out = {"mode": mode, "pid": os.getpid()}
def tr(fn):
    try:
        fn(); return "ALLOWED"
    except OSError as e:
        return "DENIED errno %d" % e.errno
def tcp(): socket.create_connection(("127.0.0.1", L["tcp"]), timeout=2).close()
def udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.sendto(b"x", ("127.0.0.1", L["udp"]))
    finally: s.close()
def unix():
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(2)
    try: s.connect(L["unix"])
    finally: s.close()
def bind():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1); s.close()
def proxy():
    import urllib.request
    os.environ["HTTP_PROXY"] = "http://127.0.0.1:%d" % L["tcp"]
    try:
        urllib.request.urlopen("http://example.invalid/", timeout=2)
    except Exception as e:
        r = getattr(e, "reason", e)
        if isinstance(r, OSError) and r.errno in (1, 13): raise r
        return
ui = socket.socket(); ui.bind(("127.0.0.1", 0)); ui.listen(4); out["ui_port"] = ui.getsockname()[1]
if mode in ("egress_lock", "private"):
    st = NL.apply(out["ui_port"], profile="private" if mode == "private" else "default")
    out["lock"] = {"applied": st.get("applied"), "self_check_passed": st.get("self_check_passed"), "profile": st.get("profile"), "unix_sockets": st.get("unix_sockets"),
                   "recalculation": st.get("recalculation")}
if mode in ("reader_only", "private"):
    cap = I.capability(refresh=True)
    out["reader"] = {"available": cap.get("available"), "reason": cap.get("reason"), "failed": cap.get("failed_requirements")}
    try:
        rows = I.csv_dicts("item,amount\nFictional,80\n"); out["reader"]["parse"] = "PARSED" if rows[0]["amount"] == "80" else "WRONG"
    except Exception as e:
        out["reader"]["parse"] = "REFUSED " + getattr(e, "code", type(e).__name__)
probes = {"tcp_to_owned_relay": tcp, "udp_to_owned_listener": udp, "unix_relay_to_owned_listener": unix, "new_listener": bind, "http_via_owned_proxy": proxy}
out["outbound_main_thread"] = {k: tr(f) for k, f in probes.items()}
th = {}
t = threading.Thread(target=lambda: th.update({k: tr(f) for k, f in probes.items() if k != "http_via_owned_proxy"})); t.start(); t.join()
out["outbound_thread"] = th
g = subprocess.run([sys.executable, "-I", "-c", "import socket,sys; socket.create_connection(('127.0.0.1', int(sys.argv[1])), 2).close()", str(L["tcp"])],
                   capture_output=True, text=True)
out["outbound_grandchild_tcp"] = "ALLOWED" if g.returncode == 0 else "DENIED (" + (g.stderr.strip().splitlines() or ["?"])[-1][:80] + ")"
print(json.dumps(out), flush=True)
ui.settimeout(20)
try:
    c, _ = ui.accept(); c.sendall(b"UI-OK"); c.close()
except OSError:
    pass
'''

EXPECT = {   # written by hand: what each mode must show (ALLOWED in the default server is the honest, unconfined baseline)
    "default": {"outbound": "ALLOWED", "reader": None, "ui": "UI-OK"},
    "egress_lock": {"outbound": "DENIED", "reader": None, "ui": "UI-OK"},
    "reader_only": {"outbound": "ALLOWED", "reader": True, "ui": "UI-OK"},
    "private": {"outbound": "DENIED", "reader": True, "ui": "UI-OK"},
}


def listeners(d, mode):
    tcp = socket.socket(); tcp.bind(("127.0.0.1", 0)); tcp.listen(16); tcp.setblocking(False)
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); udp.bind(("127.0.0.1", 0)); udp.setblocking(False)
    ux = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); p = os.path.join(d, mode + ".sock"); ux.bind(p); ux.listen(16); ux.setblocking(False)
    return tcp, udp, ux, {"tcp": tcp.getsockname()[1], "udp": udp.getsockname()[1], "unix": p}


def drain(tcp, udp, ux):
    got = {"tcp": 0, "udp": 0, "unix": 0}
    for k, s in (("tcp", tcp), ("unix", ux)):
        while True:
            try:
                c, _ = s.accept(); c.close(); got[k] += 1
            except (BlockingIOError, OSError):
                break
    while True:
        try:
            udp.recvfrom(64); got["udp"] += 1
        except (BlockingIOError, OSError):
            break
    return got


def run_mode(root, mode, d):
    tcp, udp, ux, L = listeners(d, mode)
    try:
        p = subprocess.Popen([sys.executable, "-I", "-B", "-c", CHILD, str(root), mode, json.dumps(L)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": d, "TMPDIR": d}, start_new_session=True)
        line = p.stdout.readline(); rec = json.loads(line) if line.strip() else {"error": p.stderr.read()[-2000:]}
        ui = "NO_PORT"
        if "ui_port" in rec:
            try:
                with socket.create_connection(("127.0.0.1", rec["ui_port"]), timeout=10) as c:
                    ui = c.recv(16).decode()
            except OSError as e:
                ui = "UI-FAILED errno %s" % e.errno
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait(10)
        time.sleep(0.1)
        rec["inbound_ui"] = ui; rec["owned_listeners_received"] = drain(tcp, udp, ux); rec["child_rc"] = p.returncode
    finally:
        for s in (tcp, udp, ux):
            s.close()
    return rec


def verdict(mode, rec):
    e = EXPECT[mode]; prob = []
    vals = list((rec.get("outbound_main_thread") or {}).values()) + list((rec.get("outbound_thread") or {}).values())
    if not vals:
        prob.append("no outbound observation")
    if e["outbound"] == "DENIED":
        prob += [f"outbound {k}" for k, v in {**rec.get("outbound_main_thread", {}), **{"thread." + a: b for a, b in rec.get("outbound_thread", {}).items()}}.items()
                 if not str(v).startswith("DENIED")]
        if not str(rec.get("outbound_grandchild_tcp", "")).startswith("DENIED"):
            prob.append("grandchild tcp")
        if any((rec.get("owned_listeners_received") or {}).values()):
            prob.append("an owned listener received something")
    else:
        if (rec.get("outbound_main_thread") or {}).get("tcp_to_owned_relay") != "ALLOWED":
            prob.append("baseline: an unconfined process should reach the owned relay (positive control)")
    if e["reader"] is not None and not ((rec.get("reader") or {}).get("available") is True and (rec.get("reader") or {}).get("parse") == "PARSED"):
        prob.append("reader")
    if rec.get("inbound_ui") != e["ui"]:
        prob.append("inbound UI")
    return {"status": "AS_EXPECTED" if not prob else "NOT_AS_EXPECTED", "problems": prob, "expected": e}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--site")
    a = ap.parse_args()
    root = pathlib.Path(a.site).resolve() if a.site else pathlib.Path(__file__).resolve().parents[1]
    if sys.platform != "linux":
        print(json.dumps({"status": "NOT_RUN", "reason": "Linux only"})); return 2
    d = tempfile.mkdtemp(prefix="r51sm-", dir="/tmp")
    u = os.uname(); t0 = time.time()
    res = {"schema": "yuclaw.r0351-xp-server-modes/1", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "code_root": str(root),
           "loaded_from": "installed site (--site)" if a.site else "source checkout", "platform": {"system": u.sysname, "kernel": u.release, "machine": u.machine,
           "python": platform.python_version()}, "observer_scope": __doc__.split("Observer scope: ", 1)[1].split(" Nothing outside")[0], "modes": {}}
    try:
        for mode in EXPECT:
            rec = run_mode(root, mode, d); rec["verdict"] = verdict(mode, rec); res["modes"][mode] = rec
    finally:
        shutil.rmtree(d, ignore_errors=True)
    res["seconds"] = round(time.time() - t0, 1)
    pathlib.Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v["verdict"]["status"] for k, v in res["modes"].items()}))
    return 0 if all(v["verdict"]["status"] == "AS_EXPECTED" for v in res["modes"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
