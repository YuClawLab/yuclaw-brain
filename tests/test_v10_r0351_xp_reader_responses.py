"""R03-51 xp (MASTER s06 "Reader, server and launcher"; A15.06, LIM-02, OUTPUT-MALFORMED, NO-FALLBACK): the application validates
every protected-reader response before use or caching. Missing, malformed, late, duplicated and mismatched responses are refused
without altering earlier work (a cached result stays, the next valid job succeeds); the archive and table shapes are checked in full
so a malformed response is a typed refusal, never a crash; cached results are never reused across workspaces / server instances.

The worker is replaced by a FAKE `_confined` that returns crafted stdout (the broker's validation is what is under test; the real
confined worker is exercised by tests/test_v10_r0348_wp_isolation.py and the OS-isolation tool). Expected outcomes written by hand.

Fails on ae3b93ab:
  * ArchiveMemberShape (XP-ISO-ZIP-SCHEMA-01): a member without compress_size / with a non-list date_time / a 5000-character error
    message passed validation and then raised KeyError/TypeError inside the application (or carried the long text into a refusal).
  * TableDocumentShape (XP-ISO-TABLES-SCHEMA-01): facts=[1], an unknown status and an extra field were accepted.
  * CacheScope (XP-ISO-CACHE-SCOPE-01): isolation.cache_scope did not exist; two workspaces shared one process-wide cache."""
import base64
import contextlib
import hashlib
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from unittest import mock

from v9.delta import isolation as I


def _envelope(kind, data, result, *, job="job-1", parser="pv-1", **over):
    doc = {"schema": I.SCHEMA_RESULT, "job_id": job, "kind": kind, "input_sha256": hashlib.sha256(data).hexdigest(), "parser": parser, "result": result}
    doc.update(over)
    return doc


class _Fake:
    """FAKE worker: each call pops the next (status, rc, stdout) and returns it bound to job-1 / pv-1 unless the stdout says otherwise."""

    def __init__(self, outputs):
        self.outputs = list(outputs); self.calls = 0

    def __call__(self, kind, data, params, **kw):
        self.calls += 1
        status, rc, out = self.outputs.pop(0)
        return {"rc": rc, "status": status, "stdout": out, "stderr": b"", "seconds": 0.01, "job_id": "job-1", "input_sha256": hashlib.sha256(data).hexdigest(),
                "leftover": False, "scratch_removed": True, "parser": kw.get("parser")}


def _ok_text(data, text="plain text"):
    return ("OK", 0, json.dumps(_envelope("html.text", data, {"text": text})).encode())


class Base(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.stack.enter_context(mock.patch.object(I, "_require", return_value={"available": True}))
        self.stack.enter_context(mock.patch.object(I, "parser_version", return_value="pv-1"))
        self.saved = dict(I._cache); I._cache.clear()

    def tearDown(self):
        self.stack.close(); I._cache.clear(); I._cache.update(self.saved)

    def fake(self, outputs):
        f = _Fake(outputs); self.stack.enter_context(mock.patch.object(I, "_confined", side_effect=f)); return f


class ResponseMatrix(Base):
    """Each bad response is refused with a typed code, the earlier cached result is untouched and the next valid job succeeds."""

    def test_missing_malformed_late_duplicated_mismatched(self):
        good = b"<p>earlier document</p>"
        data = b"<p>new document</p>"
        env = _envelope("html.text", data, {"text": "x"})
        bad = {
            "missing (no output)": ("OK", 0, b""),
            "malformed (not JSON)": ("OK", 0, b"{not json"),
            "truncated": ("OK", 0, json.dumps(env).encode()[:-3]),
            "duplicated (two documents)": ("OK", 0, json.dumps(env).encode() * 2),
            "duplicate key": ("OK", 0, b'{"schema":"a","schema":"b"}'),
            "non-finite number": ("OK", 0, json.dumps(env).encode().replace(b'"x"', b"NaN")),
            "other job": ("OK", 0, json.dumps(_envelope("html.text", data, {"text": "x"}, job="job-2")).encode()),
            "other kind": ("OK", 0, json.dumps(_envelope("csv.dicts", data, {"text": "x"})).encode()),
            "other input digest": ("OK", 0, json.dumps(_envelope("html.text", b"other bytes", {"text": "x"})).encode()),
            "other parser version": ("OK", 0, json.dumps(_envelope("html.text", data, {"text": "x"}, parser="pv-OLD")).encode()),
            "extra top-level field": ("OK", 0, json.dumps(dict(env, path="/etc/passwd")).encode()),
            "result names a program": ("OK", 0, json.dumps(_envelope("html.text", data, {"text": "x", "run": "/bin/sh"})).encode()),
            "late (valid bytes after the time limit)": ("WALL_TIME_EXCEEDED", None, json.dumps(env).encode()),
            "over the output limit": ("OUTPUT_LIMIT_EXCEEDED", None, json.dumps(env).encode()),
            "crash after a valid document": ("OK", -9, json.dumps(env).encode()),
            "text larger than the input allows": ("OK", 0, json.dumps(_envelope("html.text", data, {"text": "y" * 10_000})).encode()),
        }
        f = self.fake([_ok_text(good, "earlier")])
        self.assertEqual(I.run("html.text", good)["text"], "earlier")
        cached = dict(I._cache)
        self.assertEqual(len(cached), 1)
        for name, out in bad.items():
            with self.subTest(name):
                f.outputs[:] = [out]
                with self.assertRaises(I.IsolationRefusal) as cm:
                    I.run("html.text", data)
                self.assertIn(cm.exception.code, ("WORKER_OUTPUT_REJECTED", "WORKER_FAILED"))
                self.assertEqual(I._cache, cached, "a refused response changed the cache")
                f.outputs[:] = []                                                   # the earlier result is served from the cache, no new job
                self.assertEqual(I.run("html.text", good)["text"], "earlier")
                f.outputs[:] = [_ok_text(data + name.encode(), "recovered")]        # a successful operation after the failure
                self.assertEqual(I.run("html.text", data + name.encode())["text"], "recovered")
                I._cache.clear(); I._cache.update(cached)

    def test_cancel_is_its_own_refusal(self):
        self.fake([("CANCELLED", None, b"")])
        with self.assertRaises(I.IsolationRefusal) as cm:
            I.run("html.text", b"<p>c</p>")
        self.assertEqual(cm.exception.code, "WORKER_CANCELLED"); self.assertEqual(I._cache, {})

    def test_worker_refusal_is_checked_and_typed(self):
        data = b"a,b\n"
        for rf, code in ((["ARCHIVE_LIMIT", "too many"], "ARCHIVE_LIMIT"), (["lower", "x"], "WORKER_OUTPUT_REJECTED"), (["A" * 65, "x"], "WORKER_OUTPUT_REJECTED"),
                         (["X", "y" * 2001], "WORKER_OUTPUT_REJECTED"), ("ARCHIVE_LIMIT", "WORKER_OUTPUT_REJECTED")):
            with self.subTest(rf=str(rf)[:40]):
                self.fake([("OK", 0, json.dumps(_envelope("csv.dicts", data, {"refusal": rf})).encode())])
                with self.assertRaises(Exception) as cm:
                    I.run("csv.dicts", data)
                self.assertEqual(getattr(cm.exception, "code", None), code)
                self.assertEqual(I._cache, {})


def _member(name="a.txt", body=b"1", **over):
    m = {"filename": name, "file_size": len(body), "compress_size": len(body), "external_attr": 0, "flag_bits": 0, "compress_type": 8, "CRC": 0,
         "date_time": [2026, 12, 21, 0, 0, 0], "is_dir": False, "b64": base64.b64encode(body).decode(), "sha256": hashlib.sha256(body).hexdigest()}
    m.update(over)
    return {k: v for k, v in m.items() if v is not _DROP}


_DROP = object()


class ArchiveMemberShape(Base):
    def _open(self, members):
        data = b"PK fake archive " + json.dumps(members, default=str).encode()[:40]
        self.fake([("OK", 0, json.dumps(_envelope("zip.read", data, {"members": members})).encode())])
        return I.open_zip(data)

    def test_well_formed_members_read(self):
        z = self._open([_member("a.txt", b"hello"), _member("big.bin", b"", withheld=True, b64=_DROP, sha256=_DROP, file_size=10)])
        self.assertEqual(z.read("a.txt"), b"hello"); self.assertEqual(z.namelist(), ["a.txt", "big.bin"])

    def test_malformed_members_are_typed_refusals(self):
        bad = {
            "no compress_size": _member(compress_size=_DROP),
            "date_time not a list": _member(date_time=5),
            "date_time out of range": _member(date_time=[1900, 13, 1, 0, 0, 0]),
            "negative CRC": _member(CRC=-1),
            "bool as size": _member(compress_size=True),
            "is_dir not bool": _member(is_dir="no"),
            "unknown field": _member(extract_to="/tmp/x"),
            "long error message": _member(b64=_DROP, sha256=_DROP, error="BAD_ZIP", message="m" * 5000),
            "message without BAD_ZIP": _member(b64=_DROP, sha256=_DROP, error="RuntimeError", message="x"),
            "error code with spaces": _member(b64=_DROP, sha256=_DROP, error="run /bin/sh"),
            "body and error together": _member(error="BAD_ZIP"),
            "withheld with a body": _member(withheld=True),
            "body over the member limit": _member(file_size=I.ZIP_LIMITS["max_member_bytes"] + 1),
            "directory with a body": _member(is_dir=True),
        }
        for name, m in bad.items():
            with self.subTest(name):
                with self.assertRaises(I.IsolationRefusal) as cm:
                    self._open([m])
                self.assertEqual(cm.exception.code, "WORKER_OUTPUT_REJECTED")
                self.assertLess(len(str(cm.exception)), 600)
        with self.assertRaises(I.IsolationRefusal):
            data = b"PK bad"
            self.fake([("OK", 0, json.dumps(_envelope("zip.read", data, {"bad_zip": "b" * 5000})).encode())])
            I.open_zip(data)

    def test_member_names_are_never_used_as_destinations(self):
        """Static guard: no module writes a file whose path is built from an archive member name returned by the reader."""
        import re
        root = pathlib.Path(I.__file__).resolve().parent
        hits = []
        for p in sorted(root.glob("*.py")):
            src = p.read_text(encoding="utf-8")
            if "open_zip(" not in src:
                continue
            for ln in src.splitlines():
                if re.search(r"(namelist\(\)|infolist\(\)|\.filename).*(write_bytes|write_text|open\([^)]*['\"]w)", ln) or re.search(r"extractall|\.extract\(", ln):
                    hits.append(f"{p.name}: {ln.strip()[:120]}")
        self.assertEqual(hits, [])


class TableDocumentShape(Base):
    def _doc(self, data, **over):
        d = {"parser": "htmltable/1", "doc_sha256": hashlib.sha256(data).hexdigest(), "status": "PARSED", "tables": [{"index": 0}], "contexts": {}, "units": {},
             "facts": [{"name": "x"}], "doc_unit_statements": [], "text": "t"}
        d.update(over)
        return {k: v for k, v in d.items() if v is not _DROP}

    def test_valid_and_malformed(self):
        data = b"<table><tr><td>1</td></tr></table>"
        self.fake([("OK", 0, json.dumps(_envelope("html.tables", data, self._doc(data))).encode())])
        self.assertEqual(I.html_tables(data)["status"], "PARSED")
        bad = {"fact not an object": self._doc(data, facts=[1]), "unknown status": self._doc(data, status="APPROVED"), "extra field": self._doc(data, fetch="https://example.invalid/"),
               "other parser label": self._doc(data, parser="other/9"), "contexts a list": self._doc(data, contexts=[]), "bool index": self._doc(data, tables=[{"index": True}]),
               "missing units": self._doc(data, units=_DROP), "text too long": self._doc(data, text="t" * 400_001)}
        for name, doc in bad.items():
            with self.subTest(name):
                d2 = data + name.encode()
                doc = dict(doc, doc_sha256=hashlib.sha256(d2).hexdigest())
                self.fake([("OK", 0, json.dumps(_envelope("html.tables", d2, doc)).encode())])
                with self.assertRaises(I.IsolationRefusal) as cm:
                    I.html_tables(d2)
                self.assertEqual(cm.exception.code, "WORKER_OUTPUT_REJECTED")


class CacheScope(Base):
    def test_same_bytes_in_two_scopes_run_two_jobs(self):
        data = b"<p>same document</p>"
        f = self.fake([_ok_text(data, "A"), _ok_text(data, "B")])
        with I.cache_scope("workspace-A"):
            self.assertEqual(I.html_text(data), "A"); self.assertEqual(I.html_text(data), "A")
        self.assertEqual(f.calls, 1)
        with I.cache_scope("workspace-B"):
            self.assertEqual(I.html_text(data), "B")
        self.assertEqual(f.calls, 2, "workspace B reused workspace A's result")
        with I.cache_scope("workspace-A"):
            self.assertEqual(I.html_text(data), "A")
        self.assertEqual(f.calls, 2)
        self.assertEqual(I.current_scope(), "unscoped")
        with self.assertRaises(ValueError):
            with I.cache_scope(""):
                pass

    def test_each_server_sets_its_own_scope_for_its_requests(self):
        from v9.delta import practice as PR, web
        seen = []
        real = web.Handler.do_GET

        def spy(h):
            seen.append((h.server.instance, I.current_scope())); return real(h)
        with tempfile.TemporaryDirectory() as td, mock.patch.object(web.Handler, "do_GET", spy):
            servers = []
            try:
                for n in ("a", "b"):
                    o = PR.init(pathlib.Path(td) / n)
                    s = web.DeltaServer(o["workspace"], o["out"], port=0, desk_dir=o["desk"]); servers.append(s)
                    threading.Thread(target=s.serve_forever, daemon=True).start()
                    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{s.server_address[1]}/healthz", timeout=30) as r:
                        r.read()
            finally:
                for s in servers:
                    s.shutdown(); s.server_close()
        self.assertEqual(len(seen), 2)
        (i1, s1), (i2, s2) = seen
        self.assertTrue(s1.startswith("server:" + i1)); self.assertTrue(s2.startswith("server:" + i2)); self.assertNotEqual(s1, s2)
        self.assertNotIn(td, s1)                                                            # no path in the scope token (it is a digest)


if __name__ == "__main__":
    unittest.main()
