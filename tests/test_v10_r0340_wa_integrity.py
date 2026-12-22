"""R03-40 worker wa — order item 7 regressions (worker check, not Codex). FICTIONAL data in temp dirs only.

R0340-INT-01: DeltaStore.events()/records() stopped replaying at the first record that broke the digest chain and returned the records before
it with no refusal, so one altered, removed or reordered ledger record made every later fact, review and decision vanish silently from every
reader (3d5ea69a: tamper harness SILENT_PREFIX). Now a typed E_CHAIN refusal (503); nothing is read.
R0340-INT-02: srcindex.ledger_records() read the same chained ledger without checking the chain, so an altered fact was shown as current
(3d5ea69a: UNDETECTED). Now the chain is checked as the store checks it.
What a chain still cannot show (a deleted last record, a cut inside the last record, a ledger rewritten as a whole) is asserted as such, so a
later claim of more is caught. Expected outcomes: run/v10/evidence_r0340_20261211T011000Z/wa/EXPECTED_TAMPER.json (written before running)."""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v9.delta import desk as K, fixtures, srcindex as SI  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402
from v9.delta.store import DeltaStore  # noqa: E402


class Ledger(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.st = DeltaStore(pathlib.Path(t.name) / "ledger")
        for i in range(3):
            self.st.put("Source", fixtures._source(f"src:t{i}", f"fictional source {i}", f"text {i}"), op_id=f"t:r0340:{i:04d}")
        self.lines = [x for x in self.st.log.read_bytes().split(b"\n") if x]; SI._cache.clear()

    def write(self, ls, torn=b""):
        self.st.log.write_bytes(b"".join(x + b"\n" for x in ls) + torn); SI._cache.clear()

    def altered(self):
        r = json.loads(self.lines[1]); r["payload"]["title"] = "ALTERED (fictional)"; return [self.lines[0], json.dumps(r, sort_keys=True).encode(), self.lines[2]]

    def test_altered_record_is_refused_not_a_silent_prefix(self):
        self.write(self.altered())
        for fn in (lambda: DeltaStore(self.st.root).events(), lambda: DeltaStore(self.st.root).records("Source"), lambda: DeltaStore(self.st.root).get("Source", "src:t2")):
            with self.assertRaises(DeltaRefusal) as cm:
                fn()
            self.assertEqual(cm.exception.code, "E_CHAIN"); self.assertIn("record 2 does not continue the digest chain", str(cm.exception))
        self.assertEqual(K.refusal_status(cm.exception), 503)

    def test_reordered_and_damaged_lines_are_refused(self):
        self.write([self.lines[1], self.lines[0], self.lines[2]])
        with self.assertRaises(DeltaRefusal):
            DeltaStore(self.st.root).events()
        self.write([self.lines[0], b"{not a record", self.lines[2]])
        with self.assertRaises(DeltaRefusal) as cm:
            DeltaStore(self.st.root).events()
        self.assertIn("is not a whole record", str(cm.exception))

    def test_srcindex_reads_the_ledger_as_a_chain(self):
        self.assertEqual(sorted(SI.ledger_records(self.st.log)["sources"]), ["src:t0", "src:t1", "src:t2"])
        self.write(self.altered())
        with self.assertRaises(DeltaRefusal) as cm:
            SI.ledger_records(self.st.log)
        self.assertEqual(cm.exception.code, "E_CHAIN")

    def test_what_a_chain_alone_cannot_show(self):
        """No anchor outside the file: a deleted last record and a cut inside the last record read as a shorter valid ledger (stated limit,
        INTEGRITY_MAP.json). Asserted so that a later change of behaviour or of the claim is noticed."""
        self.write(self.lines[:2]); self.assertEqual(len(DeltaStore(self.st.root).events()), 2)
        self.write(self.lines[:2], torn=self.lines[2][:40]); self.assertEqual(len(DeltaStore(self.st.root).events()), 2)

    def test_refusal_in_french(self):
        self.write(self.altered())
        with self.assertRaises(DeltaRefusal) as cm:
            DeltaStore(self.st.root).events()
        p = K.refusal_parts(cm.exception, "fr"); self.assertIn("ne suit pas la chaîne d’empreintes", p["text"]); self.assertIsNone(p["technical"])
        h = K.refusal_html(cm.exception, "fr"); self.assertIn('data-next-action="E_CHAIN"', h); self.assertNotIn(" ;", h); self.assertNotIn(" :", h)
        self.assertIn('data-next-action="E_CHAIN"', K.refusal_html(cm.exception, "en"))


class SharedStoreThreads(unittest.TestCase):
    """R0340-INT-03 (found by R0340-INT-01): the web server shares ONE DeltaStore between request threads, and its lock was re-entrant by a
    shared attribute (self._fd): a second thread saw the first thread's lock as its own and appended with the same prev_hash, forking the
    chain. Before INT-01 every record after the fork vanished silently from every reader (test_v10_owner_auth concurrent-confirm passed only
    because of that). Now one writer at a time per object as well as per process."""

    def test_threads_sharing_one_store_keep_one_chain(self):
        import threading
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); st = DeltaStore(pathlib.Path(t.name) / "ledger"); errs = []

        def work(k):
            try:
                for i in range(6):
                    st.put("Source", fixtures._source(f"src:th{k}:{i}", f"fictional {k}.{i}", f"text {k}.{i}"), op_id=f"t:r0340th:{k}:{i:03d}")
            except Exception as e:                                                       # noqa: BLE001
                errs.append(repr(e))
        ths = [threading.Thread(target=work, args=(k,), daemon=True) for k in range(8)]
        [x.start() for x in ths]; [x.join(timeout=60) for x in ths]
        self.assertFalse([x for x in ths if x.is_alive()], "writers still blocked after 60 s"); self.assertEqual(errs, []); ld = DeltaStore(st.root).load(); self.assertEqual(ld["problems"], []); self.assertEqual(len(ld["events"]), 48)


if __name__ == "__main__":
    unittest.main()
