"""R03-49 wp (R0348-LEAD-WPTOOL-SUNPATH): the OS-isolation evidence tool's positive control bound its unix socket at mkdtemp()+'/u'
without a length bound, so with a long TMPDIR the whole tool stopped (OSError: AF_UNIX path too long) and no capability was recorded.
Now the positive control uses a short private directory. Also: the tool keeps the 35 R03-48 capability ids in their order and only adds
new ids. Synthetic marker in a throwaway directory; no network beyond loopback. worker check (Claude)."""
import importlib.util
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "r0348_wp_os_isolation.py"
R48_IDS = ["FS-READ-OUTSIDE", "FS-WRITE-OUTSIDE", "FS-WRITE-SCRATCH-ONLY", "NET-TCP-CONNECT", "NET-TCP-BIND", "NET-UDP", "NET-UNIX-SOCKET", "NET-NETLINK-RAW",
           "PROC-CREATE", "PROC-EXEC", "PROC-SIGNAL-OTHERS", "PTRACE-BPF-MOUNT-IOURING", "ENV-EMPTY-NO-PROXY", "FD-NOT-INHERITED", "LIMIT-MEMORY", "LIMIT-CPU",
           "LIMIT-FILE-SIZE", "LIMIT-OPEN-FILES", "LIMIT-OUTPUT", "LIMIT-WALL-TIME", "OUTPUT-MALFORMED", "CRASH", "CANCEL", "CLEANUP", "PROTECTED-MARKERS",
           "NO-FALLBACK", "VALID-INPUTS-IDENTICAL", "NAMESPACES", "KERNEL-VULNERABILITY", "SERVER-EGRESS-TCP", "SERVER-EGRESS-UDP-RAW-NETLINK", "SERVER-UI-SOCKET",
           "SERVER-READER-UNDER-LOCK", "SERVER-UNIX-RELAY", "RECALC-LIBREOFFICE"]


def _tool():
    spec = importlib.util.spec_from_file_location("r0348_wp_os_isolation_t", TOOL); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


@unittest.skipUnless(sys.platform == "linux", "Linux")
class PositiveControlLongTmpdir(unittest.TestCase):
    def test_positive_control_runs_with_a_long_tmpdir(self):
        T = _tool(); base = tempfile.mkdtemp(prefix="wp-")
        try:
            longd = pathlib.Path(base) / ("t" * 90) / ("u" * 20); longd.mkdir(parents=True); marker = pathlib.Path(base) / "m.txt"; marker.write_text("synthetic marker\n")
            self.assertGreater(len(str(longd).encode()), 107)
            with mock.patch.dict(os.environ, {"TMPDIR": str(longd)}), mock.patch.object(tempfile, "tempdir", None):
                r = T._positive(marker)
            self.assertEqual(r["parent_received"], {"tcp": True, "udp": True, "unix": True}, r)
            self.assertEqual(r["child"].get("unix"), "CONNECTED"); self.assertEqual(r["child"].get("marker"), "synthetic marker")
        finally:
            shutil.rmtree(base, ignore_errors=True)


class CapabilityIdsStable(unittest.TestCase):
    def test_first_35_ids_unchanged_and_new_ids_appended(self):
        src = TOOL.read_text(); import re
        ids = re.findall(r'_cap\("([A-Z0-9-]+)"', src)
        self.assertEqual(ids[:35], R48_IDS); self.assertEqual(len(ids), len(set(ids)))
        for new in ("RECALC-LOCKED-NOT-STARTED", "PARSER-VERSION-BINDING", "PRIVATE-PROFILE", "ENTRY-POINT-GUARD", "RETEST-LONG-TMPDIR", "RETEST-ELF-LOADER",
                    "RETEST-VENV-PLATSTDLIB", "RETEST-READER-UNDER-IPDENY", "READER-RECHECK-UNDER-LOCK"):
            self.assertIn(new, ids[35:])
        self.assertNotIn('"PTRACE-BPF-MOUNT-IOURING", "seccomp", EU', src)                  # no longer asserted without a probe


if __name__ == "__main__":
    unittest.main()
