"""R03-40 worker wc — second internal review (FINDINGS.json in review_r0340_fixes_20261211). FICTIONAL data in temp dirs. Worker check.

FX-04  a later build's version kept in a journal of its own (scenarios_v4.jsonl) was not seen by the IR40-02 guard: save-version wrote a
       second v2 and duplicate copied v1 (both 200). Every journal of the scenario now counts: 409 UNSUPPORTED_VERSION, nothing written.
FX-05  package import refused a typed thesis problem mid-loop after earlier scenarios were written. Every pinned version is now read before
       anything is written: a refusal imports nothing.
FORK   when an interrupted fork's project was saved by a later build, /project/fork offered a retry form that posted name=''. It now names
       the project as UNSUPPORTED_VERSION and offers no retry."""
import copy
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0315_fork as TF  # noqa: E402
from test_v10_r0340_wc_unsupported_listing import Base, later  # noqa: E402
from v9.delta import fork_view as FKV, package as PK, pfork as PF, practice as PR, review_ws as RW, thesis_view as TV, desk as K  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def files(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(d).rglob("*")) if p.is_file() and not p.name.startswith(".")}


class FX04LaterVersionOwnJournal(Base):
    def setUp(self):
        super().setUp(); sd = self.dd / "scenarios"; ex = [json.loads(x) for x in (sd / "scenarios_exact.jsonl").read_text().splitlines() if x.strip()]; base = ex[-1]
        (sd / "scenarios_v4.jsonl").write_text(json.dumps(later(base, self.sid, ver=base["version"] + 1), sort_keys=True) + "\n"); self.before = files(sd)

    def post(self, path, data):
        self.get("/desk?x=1", "en"); port = self.srv.server_address[1]
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=urllib.parse.urlencode(dict(data, csrf=self.srv.csrf)).encode(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read().decode(errors="replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")

    def test_save_version_and_duplicate_refuse_and_write_nothing_en_fr(self):
        dg = self.d.store.history(self.sid)[-1]["digest"]
        for lang in ("en", "fr"):
            for path, data in (("/workspace/save", {"company": "TSTCO", "sid": self.sid, "v": "1", "mode": "version", "base": dg, "name": "on top", "a": "{}", "lang": lang}),
                               ("/workspace/duplicate", {"company": "TSTCO", "sid": self.sid, "name": "dup no v", "lang": lang}),
                               ("/workspace/duplicate", {"company": "TSTCO", "sid": self.sid, "v": "1", "name": "dup v1", "lang": lang})):
                s, h = self.post(f"{path}?lang={lang}", data)
                self.assertEqual(s, 409, (path, data)); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h); self.no_leak(h)
        self.assertEqual(files(self.dd / "scenarios"), self.before)

    def test_store_counts_every_journal(self):
        case = self.d.case("TSTCO")
        for fn in (lambda: self.d.store.get(self.sid), lambda: self.d.store.duplicate(case, self.sid, "dup"), lambda: self.d.store.save(case, "on top", {}, scenario_id=self.sid)):
            with self.assertRaises(DeltaRefusal) as c:
                fn()
            self.assertEqual(c.exception.code, "UNSUPPORTED_VERSION"); self.assertIn("scenarios_v4.jsonl", str(c.exception))
        self.assertEqual(self.d.store.get(self.sid, 1)["version"], 1); self.assertEqual(self.get(f"/workspace?company=TSTCO&sid={self.sid}&v=1", "en")[0], 200)
        self.assertEqual(files(self.dd / "scenarios"), self.before)


class FX05ImportAllOrNothing(unittest.TestCase):
    """Package verification/opening stubbed (as in the reviewer's p06); the import itself runs unmodified on FICTIONAL practice theses."""
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0340wcFX5_")); ws = self.tmp / "ws"; PR.init(ws); self.d = K.Desk(ws / "desk"); st = TV.store_for(self.d)
        a, b = st.get("ZZNR-T1"), st.get("ZZCP-T1")
        out = []
        for l in st.path.read_text().splitlines():
            r = json.loads(l)
            if r["thesis_id"] == "ZZCP-T1":
                r["spec"]["note_fictional"] = "altered"
            out.append(json.dumps(r, sort_keys=True))
        st.path.write_text("\n".join(out) + "\n")
        sc = lambda i, rec: {"scenario_id": f"SC-{i}", "schema": RW.SCENARIO_SCHEMA, "revision": 1, "parent_revision": None, "name": f"fictional {i}", "record_digest": f"fict-{i}",
                             "created_at": "2026-12-01T00:00:00Z", "thesis": {"id": rec["thesis_id"], "version": rec["version"], "spec_digest": rec["spec_digest"]}}
        parts = {"research.json": {"scenarios": [sc(1, a), sc(2, b)]}}
        self._v, self._o = PK.verify, PK.open_package
        PK.verify = lambda data, **k: {"result": "REPRODUCED"}; PK.open_package = lambda data: ({}, parts)

    def tearDown(self):
        PK.verify, PK.open_package = self._v, self._o; shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_typed_refusal_imports_nothing(self):
        before = files(self.d.root)
        with self.assertRaises(DeltaRefusal) as c:
            PK.import_research(b"fictional", self.d.root)
        self.assertEqual(c.exception.code, "THESIS"); self.assertIn("stored digest mismatch", str(c.exception))
        self.assertFalse((self.d.root / "review/scenarios.jsonl").exists()); self.assertEqual(files(self.d.root), before)


class ForkLaterProject(TF.ForkK10):
    def test_incomplete_fork_with_a_later_project_is_named_without_retry(self):
        pv = PF.preview(self.d, self.ck, name="Fork C")
        with self.assertRaises(DeltaRefusal):
            PF.fork(self.d, self.ck, name="Fork C", token=pv["token"], _interrupt_after=2)
        fp = next(r for r in self.st.current("PROJECT") if (r["body"].get("forked_from") or {}).get("fork_state") == "IN_PROGRESS")
        b = copy.deepcopy(fp["body"]); b["schema"] = "yuclaw.research-project/2"; lp = self.st.save("PROJECT", b, parent=fp, name=fp["name"])
        for lang, words in (("en", "This fork cannot be resumed here and nothing was written"), ("fr", "Cette bifurcation ne peut pas être reprise ici et rien n’a été écrit")):
            h = FKV.v_fork(self.d, lang, {"pid": [self.proj["id"]]}, "x"); h = h.decode() if isinstance(h, bytes) else h
            item = h.split("data-incomplete=", 1)[1].split("</li>", 1)[0]
            self.assertIn('data-fork-project-state="UNSUPPORTED_VERSION"', item); self.assertIn(f'{lp["id"]} r{lp["revision"]}', item); self.assertIn("yuclaw.research-project/2", item)
            self.assertIn(words, item); self.assertNotIn("/project/fork/save", item); self.assertNotIn('name="name" value=""', item)


if __name__ == "__main__":
    unittest.main()
