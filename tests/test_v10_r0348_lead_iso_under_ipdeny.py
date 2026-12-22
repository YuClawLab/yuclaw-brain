"""R03-48 lead (R0348-LEAD-ISO-IPDENY-01, found by the post-seal rollback rehearsal of R03-48C_81b076f67faf): the shipped recovery check
(tools/candidate_handoff/recovery_check.py, in the candidate's mac_handoff/) replays a package with the product's own IP-socket denial
(v9.delta.recalc_isolation: every AF_INET/AF_INET6 socket refused with EPERM). The confined reader's self-check bound its own TCP/UDP
canary listeners in that process, got EPERM, reported 'probe error' and the reader unavailable, so every replay was refused
(ISOLATION_UNAVAILABLE). When the OS already refuses IP sockets to this process, the worker inherits that refusal: the probe now skips
the parent's IP listeners and still requires the worker's own attempts to be observed DENIED. A Python-level stand-in (a replaced
socket.socket raising something other than OSError) still fails closed."""
import json
import os
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
import v9.delta as _v9d  # noqa: E402
PKG = pathlib.Path(_v9d.__file__).resolve().parents[2]
from v9.delta import recalc_isolation as RI  # noqa: E402

CHILD = ("import json,sys; sys.path.insert(0, sys.argv[1]); from v9.delta import isolation as I; c = I.capability(refresh=True); "
         "print(json.dumps({k: c.get(k) for k in ('available', 'reason', 'failed_requirements', 'observed', 'parent_observed', 'parent_ip_sockets')}))")


@unittest.skipUnless(sys.platform == "linux" and RI.supported(), "Linux seccomp")
class ReaderUnderIpDenial(unittest.TestCase):
    def run_child(self, code, *wrap):
        env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8", "TMPDIR": os.environ.get("TMPDIR", "/tmp")}
        r = subprocess.run([*wrap, sys.executable, "-I", "-c", code, str(PKG)], capture_output=True, text=True, timeout=120, env=env)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:]); return json.loads(r.stdout.strip().splitlines()[-1])

    def test_reader_available_and_denials_observed_under_the_products_ip_denial(self):
        c = self.run_child(CHILD, sys.executable, "-I", RI.__file__, "--")
        self.assertTrue(c["available"], c)
        for k in ("tcp_connect_loopback_listener", "udp_send_loopback_listener", "tcp_bind_listen", "tcp6_socket", "netlink_socket", "unix_connect_listener", "read_canary_secret", "exec_program"):
            self.assertTrue(str(c["observed"][k]).startswith("DENIED"), (k, c["observed"][k]))
        self.assertIn("REFUSED", c["parent_ip_sockets"])

    def test_without_the_denial_the_parent_canaries_are_used(self):
        c = self.run_child(CHILD)
        self.assertTrue(c["available"], c); self.assertEqual(c["parent_ip_sockets"], "CANARIES_BOUND")

    def test_python_level_stand_in_still_fails_closed(self):
        code = "import socket; socket.socket = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('network disabled in harness'))\n" + CHILD.replace("; ", "\n")
        c = self.run_child(code)
        self.assertFalse(c["available"], c); self.assertIn("probe error", c["reason"])


@unittest.skipUnless(sys.platform == "linux", "Linux")
class NoListenerIsNotADenial(unittest.TestCase):
    def test_connection_refused_by_a_missing_listener_does_not_count(self):
        from unittest import mock
        from v9.delta import isolation as I
        real = I._validate_envelope

        def tamper(r, kind):
            doc = real(r, kind); doc["result"]["tcp_connect_loopback_listener"] = "DENIED errno 111 ECONNREFUSED"; return doc
        with mock.patch.object(I, "_ip_socket", return_value=None), mock.patch.object(I, "_validate_envelope", side_effect=tamper):
            rec = I.probe()
        self.assertFalse(rec["available"], rec); self.assertIn("tcp_connect_loopback_listener", rec["failed_requirements"])
        with mock.patch.object(I, "_ip_socket", return_value=None):
            self.assertTrue(I.probe()["available"])                                 # the worker's own EPERM is a denial


if __name__ == "__main__":
    unittest.main()
