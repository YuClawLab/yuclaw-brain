"""R03-43 xf2 item 8 (XQ-OBS-01, row A01.03): after a same-address revision, the refreshed binding preview names the revision's bytes and the
availability time and chronology verdict the save will use. Preview and save never disagree.

Expected outcomes were written first (evidence_r0343_*/xf2/EXPECTED/EXPECTED_XF2_ITEM8.json). FICTIONAL practice workspace: zznr_q3 (100) is
delivered first; the revision zznr_q3_rev (116, published 2026-11-20T12:00:00Z) arrives later at the same address through a delivery log.
Served over HTTP on a random port. Worker check (Claude)."""
import html
import json
import pathlib
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from v9.delta import desk as K, practice as PR, thesis_view as TV, watch_adapter as WA

URL = "https://fictional.invalid/zznr/q3.htm"
P = {"entity": "ZZNR", "source_url": URL, "document_class": "FICTIONAL quarterly report", "metric": "FICTIONAL mapping of a reported figure", "unit": "CAD millions", "scale": "1",
     "currency": "CAD", "observation": "2026-09-30", "measure": "DURATION", "available_at": "2026-11-05T12:00:00Z", "target_thesis": "ZZNR-T1", "target_path": "obligations.0.schedule.2027",
     "case_as_of": "2026-12-31", "pattern": r"Cash flows from operating activities\s+(\d+)"}
REV_SHA = "8ab0cd8105cb857ce1b1c1b760936d2c117615cc7e2f565b8aaf202c340ab472"
Q3_SHA = "7ff3868372a1adedadffa265204532a93accc4f51e6bfc843add200302daf7bc"


def attrs(raw, name):
    return [html.unescape(v) for v in re.findall(rf'{name}="([^"]*)"', raw)]


def text(raw):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<(style|script)[^>]*>.*?</\1>|<[^>]+>", " ", raw, flags=re.S)))


class RefreshedPreview(unittest.TestCase):
    def setUp(self):
        from v9.delta.web import DeltaServer
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0343xf2_bind_")); o = PR.init(self.tmp / "w"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"])
        src = self.root / PR.SRC; self.hold = self.tmp / "held"; self.hold.mkdir()
        fetch = json.loads((src / "FETCH.json").read_text()); self.rev = next(x for x in fetch["documents"] if x["name"] == "zznr_q3_rev.htm")
        fetch["documents"] = [x for x in fetch["documents"] if x["name"] != "zznr_q3_rev.htm"]; (src / "FETCH.json").write_text(json.dumps(fetch, indent=1))
        shutil.move(str(src / "zznr_q3_rev.htm"), self.hold / "zznr_q3_rev.htm")
        self.srv = DeltaServer(pathlib.Path(o["workspace"]), pathlib.Path(o["out"]), port=0, desk_dir=pathlib.Path(o["desk"])); threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); shutil.rmtree(self.tmp, ignore_errors=True)

    def post(self, path, data, lang="en"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}{path}?lang={lang}", data=urllib.parse.urlencode(dict(data, csrf=self.srv.csrf)).encode())
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=120) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def deliver(self):
        dd = self.root / "v10/sources/xf2_delivery_rev"; dd.mkdir(parents=True); shutil.copy(self.hold / "zznr_q3_rev.htm", dd / "zznr_q3_rev.htm")
        (dd / "FETCH.json").write_text(json.dumps({"documents": [dict(self.rev, url=URL, final_url=URL)]}, indent=1))

    def test_refreshed_preview_names_the_revision_and_its_time_and_the_save_agrees(self):
        st, raw = self.post("/review/binding/preview", P); self.assertEqual(st, 200)
        self.assertEqual(attrs(raw, "data-preview-sha256"), [Q3_SHA]); self.assertEqual(attrs(raw, "data-preview-available"), ["2026-11-05T12:00:00Z"])
        self.deliver()
        pages = {}
        for lang in ("en", "fr"):
            st, raw = self.post("/review/binding/preview", P, lang); self.assertEqual(st, 200); pages[lang] = raw
            self.assertEqual((attrs(raw, "data-changed-old"), attrs(raw, "data-changed-new")), (["100"], ["116"]))
            self.assertEqual(attrs(raw, "data-preview-sha256"), [REV_SHA]); self.assertEqual(attrs(raw, "data-preview-available"), ["2026-11-20T12:00:00Z"])
            self.assertEqual(attrs(raw, "data-chronology"), ["WITHIN_CUTOFF"]); self.assertNotIn("Traceback", raw)
        t = text(pages["en"]); self.assertIn("available 2026-11-20T12:00:00Z; the current case cutoff is 2026-12-31", t); self.assertNotIn("available 2026-11-05T12:00:00Z", t)
        self.assertIn("Document previewed: bytes 8ab0cd8105cb", t); self.assertIn("Document simul\u00e9\u00a0: octets 8ab0cd8105cb", html.unescape(pages["fr"]))
        token = re.search(r'name="token" value="([0-9a-f]+)"', pages["en"]).group(1)
        st, raw = self.post("/review/binding/apply", dict(P, token=token)); self.assertEqual(st, 200); self.assertIn("Matches the preview: yes", text(raw))   # R03-52 xj (R0352-XJ-NAMES-02): words, not 'True'
        s_ = TV.store_for(self.d); cur = s_.get("ZZNR-T1"); case = s_.case(cur["spec"]["case"]["digest"])
        saved = next(x for x in case.get("sources") or [] if x.get("sha256") == REV_SHA)
        self.assertEqual((cur["version"], str(WA._get(case, "obligations.0.schedule.2027"))), (2, "116"))
        self.assertEqual(saved["available_at"], attrs(pages["en"], "data-preview-available")[0])                       # preview time == saved time
        self.assertEqual(WA.cutoff_relation(saved["available_at"], case.get("information_cutoff")), attrs(pages["en"], "data-chronology")[0])   # same verdict


if __name__ == "__main__":
    unittest.main()
