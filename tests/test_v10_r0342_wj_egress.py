"""R03-42 wj (R0342-WJ-EGRESS-01): starting the server made a reverse name lookup of 127.0.0.1 (http.server.HTTPServer.server_bind calls
socket.getfqdn), seen under strace as two connects to the local name-service socket and by a Python audit hook as socket.gethostbyaddr.
Whether that service then asked DNS was not observed. The server binds a literal loopback address and never uses the name, so it now binds
without the lookup. Also checked here: a non-loopback host is refused before any socket exists; serving pages, exporting and offline
verification raise no socket.connect / getaddrinfo / gethostby* / urllib / http.client audit event. FICTIONAL practice data; worker
check (Claude); an observation of this process, not an operating-system guarantee.
Before: test_start_makes_no_name_lookup fails on 3dee21eb (one socket.gethostbyaddr('127.0.0.1'))."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

PROBE = r'''
import json, sys, threading, urllib.request, pathlib
ev = []
NET = ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto", "urllib.Request", "http.client.connect")
from v9.delta import practice as PR
o = PR.init(pathlib.Path(sys.argv[1]) / "p")
from v9.delta.web import DeltaServer
sys.addaudithook(lambda e, a: ev.append([e, repr(a[1] if e == "socket.connect" and len(a) > 1 else a)[:200]]) if e in NET else None)   # the address itself (3.10 socket reprs are longer)
s = DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"])
start = list(ev)
t = threading.Thread(target=s.serve_forever, daemon=True); t.start()
mark = len(ev)
bundle = None
for p in ("/desk?lang=en", "/thesis?company=ZZNR&tid=ZZNR-T1&v=1&lang=fr", "/thesis/export?company=ZZNR&tid=ZZNR-T1&v=1&kind=bundle&lang=en", "/protection?lang=en"):
    with urllib.request.urlopen(f"http://127.0.0.1:{s.server_address[1]}{p}", timeout=60) as r_:
        data = r_.read()
        if "kind=bundle" in p:
            bundle = (r_.headers.get("Content-Type"), data)
client = ev[mark:]                                   # the test's own client connects to loopback; these are excluded below
s.shutdown(); s.server_close()
ev2 = len(ev)
from v9.delta import thesis_export                   # IR42-213: offline verification of the exported bundle, under the same hook
v = thesis_export.verify_bundle(bundle[1]) if bundle and bundle[0] and "zip" in bundle[0] else None
print(json.dumps({"bundle_type": bundle[0] if bundle else None, "verified": (v or {}).get("integrity"),"start": start, "client_connects": [e for e in client if e[0] == "socket.connect"],
                  "server_other": [e for e in client if e[0] != "socket.connect" and "127.0.0.1" not in e[1]], "after": ev[ev2:]}))
'''


class Egress(unittest.TestCase):
    def probe(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, "-c", PROBE, d], capture_output=True, text=True, env=dict(os.environ, YUCLAW_OFFLINE="1"), timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            return json.loads(r.stdout.strip().splitlines()[-1])

    def test_start_makes_no_name_lookup(self):
        self.assertEqual(self.probe()["start"], [])

    def test_pages_raise_no_network_event_but_loopback_client(self):
        o = self.probe()
        self.assertTrue(all("127.0.0.1" in e[1] for e in o["client_connects"]))
        self.assertEqual(o["server_other"], [])

    def test_offline_verification_raises_no_network_event(self):                # IR42-213: the docstring's claim, asserted
        o = self.probe()
        self.assertIn("zip", o["bundle_type"] or ""); self.assertEqual(o["verified"], "PASS"); self.assertEqual(o["after"], [])

    def test_non_loopback_host_refused_before_binding(self):
        from v9.delta.web import DeltaServer
        for host in ("0.0.0.0", "192.168.1.5", "example.invalid", ""):
            with self.assertRaises(ValueError):
                DeltaServer("/nonexistent", "/nonexistent", host=host, port=0)


if __name__ == "__main__":
    unittest.main()
