"""R03-51 xp (MASTER s06 "Reader, server and launcher"; A15.06; CLEANUP, CANCEL, CRASH, LIMIT-*): with the REAL confined reader on Linux,
every induced failure (malformed output, crash, CPU, memory, output flood, wall time, cancel) releases the parent's descriptors, the job
directory and the worker's process group, and a successful job follows each one; small fixtures hit the archive and workbook limits
(file count, decoded size, compression ratio) and nested archives are read through the reader again.

New coverage of existing behaviour (passes on ae3b93ab; no product change in this file). Expected outcomes written by hand."""
import io
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest
import zipfile

LINUX = sys.platform == "linux"


def _fds():
    return len(os.listdir("/proc/self/fd"))


def _zip(members, method=zipfile.ZIP_DEFLATED):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", method) as z:
        for k, v in members.items():
            z.writestr(k, v)
    return b.getvalue()


@unittest.skipUnless(LINUX, "the confined reader is exercised for real on Linux only")
class FailureThenSuccess(unittest.TestCase):
    def setUp(self):
        from v9.delta import isolation as I
        self.I = I
        self._td = tempfile.TemporaryDirectory(); self._old = tempfile.tempdir; tempfile.tempdir = self._td.name
        self.assertTrue(I.capability(refresh=True)["available"])

    def tearDown(self):
        tempfile.tempdir = self._old; self._td.cleanup()

    def _clean(self, fds0):
        self.assertEqual(list(pathlib.Path(self._td.name).glob("yuclaw-iso-*")), [], "job directory left")
        self.assertEqual(self.I._live, set(), "worker process group still tracked")
        self.assertLessEqual(_fds(), fds0, "a descriptor of the parent was not released")

    def test_each_failure_releases_everything_and_the_next_job_succeeds(self):
        I = self.I
        I.csv_dicts("warm,up\n1,2\n"); fds0 = _fds()
        cases = (("bad_json", {}, "WORKER_OUTPUT_REJECTED"), ("partial", {}, "WORKER_OUTPUT_REJECTED"), ("nan", {}, "WORKER_OUTPUT_REJECTED"),
                 ("wrong_digest", {}, "WORKER_OUTPUT_REJECTED"), ("crash", {}, "WORKER_FAILED"), ("spin", {}, "WORKER_FAILED"),
                 ("memory", {}, "WORKER_FAILED"), ("flood", {}, "WORKER_FAILED"), ("sleep", {"wall": 1.5}, "WORKER_FAILED"))
        for n, (ctl, kw, code) in enumerate(cases):
            with self.subTest(ctl):
                t0 = time.monotonic()
                with self.assertRaises(I.IsolationRefusal) as cm:
                    I.run("control", b"x", {"control": ctl}, **kw)
                self.assertEqual(cm.exception.code, code); self.assertLess(time.monotonic() - t0, 30)
                self._clean(fds0)
                rows = I.csv_dicts(f"after,{ctl}\n{n},ok\n")                                    # success after the failure (new bytes: no cache)
                self.assertEqual(rows[0][ctl], "ok")
                self._clean(fds0)
        ev = threading.Event(); threading.Timer(0.5, ev.set).start()
        with self.assertRaises(I.IsolationRefusal) as cm:
            I.run("control", b"x", {"control": "sleep"}, cancel=ev)
        self.assertEqual(cm.exception.code, "WORKER_CANCELLED"); self._clean(fds0)
        self.assertEqual(I.csv_dicts("after,cancel\n1,ok\n")[0]["cancel"], "ok"); self._clean(fds0)
        I.capability(refresh=True)                                                              # restart of the capability (a new live probe)
        self.assertEqual(I.html_text(b"<p>after restart</p>").strip(), "after restart"); self._clean(fds0)


@unittest.skipUnless(LINUX, "the confined reader is exercised for real on Linux only")
class SmallFixtureLimits(unittest.TestCase):
    def setUp(self):
        from v9.delta import isolation as I
        self.I = I

    def test_archive_file_count_and_decoded_size(self):
        I = self.I
        lim = {"max_members": 2, "max_member_bytes": 1000, "max_total_bytes": 1500}
        with self.assertRaises(Exception) as cm:
            I.run("zip.read", _zip({"a": b"1", "b": b"2", "c": b"3"}), dict(lim))
        self.assertEqual(getattr(cm.exception, "code", None), "ARCHIVE_LIMIT")                  # three members over a limit of two: refused, not truncated
        bomb = _zip({"zeros.bin": b"\0" * 200_000})                                              # ~200 bytes compressed, 200 kB decoded
        self.assertLess(len(bomb), 2000)
        res = I.run("zip.read", bomb, dict(lim))
        m = res["members"][0]
        self.assertTrue(m.get("withheld")); self.assertNotIn("bytes", m)                         # over the decoded limit: never inflated into the result
        both = I.run("zip.read", _zip({"a.bin": b"a" * 900, "b.bin": b"b" * 900}), dict(lim))
        self.assertEqual([("bytes" in x, bool(x.get("withheld"))) for x in both["members"]], [(True, False), (False, True)])   # total limit 1500

    def test_workbook_parts_ratio_and_macros(self):
        from openpyxl import Workbook
        from v9.delta import xlupdate as XU
        wb = Workbook(); wb.active["A1"] = 1; b = io.BytesIO(); wb.save(b); x = b.getvalue()
        small = dict(XU.LIMITS, parts=3)
        with self.assertRaises(Exception) as cm:
            self.I.xlsx_inspect(x, "fictional.xlsx", small, XU.MACRO_PARTS)
        self.assertEqual(getattr(cm.exception, "code", None), "WORKBOOK_LIMIT")
        inflated = _zip({"[Content_Types].xml": b"<Types/>", "xl/big.xml": b"<a>" + b" " * 300_000 + b"</a>"})
        with self.assertRaises(Exception) as cm:
            self.I.xlsx_inspect(inflated, "fictional.xlsx", dict(XU.LIMITS, ratio=10, ratio_floor_bytes=1000), XU.MACRO_PARTS)
        self.assertEqual(getattr(cm.exception, "code", None), "WORKBOOK_LIMIT")
        macro = _zip({"[Content_Types].xml": b"<Types/>", "xl/vbaProject.bin": b"\0" * 10})
        with self.assertRaises(Exception) as cm:
            self.I.xlsx_inspect(macro, "fictional.xlsx", XU.LIMITS, XU.MACRO_PARTS)
        self.assertEqual(getattr(cm.exception, "code", None), "MACROS_REFUSED")
        with self.assertRaises(Exception) as cm:
            self.I.xlsx_inspect(x, "fictional.xlsm", XU.LIMITS, XU.MACRO_PARTS)
        self.assertEqual(getattr(cm.exception, "code", None), "WORKBOOK_TYPE")

    def test_nested_archive_is_read_through_the_reader_again(self):
        from unittest import mock
        I = self.I
        inner = _zip({"inner.txt": b"fictional inner"}); outer = _zip({"inner.zip": inner, "MANIFEST.json": b"{}"})
        real = I._confined; kinds = []

        def spy(kind, *a, **k):
            kinds.append(kind); return real(kind, *a, **k)
        with mock.patch.object(I, "_confined", side_effect=spy):
            z = I.open_zip(outer); z2 = I.open_zip(z.read("inner.zip"))
        self.assertEqual(z2.read("inner.txt"), b"fictional inner")
        self.assertEqual(kinds, ["zip.read", "zip.read"])                                        # both levels parsed by the confined worker


if __name__ == "__main__":
    unittest.main()
