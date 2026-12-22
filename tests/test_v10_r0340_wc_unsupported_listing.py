"""R03-40 worker wc — order item 4 (records written by a later build). FICTIONAL practice workspaces in temp dirs. Worker check, not independent.

Before (3d5ea69a): a scenario a later build saved in a NEW journal file was invisible in every listing and opening it answered 404 "unknown
scenario" (R0339-LIM-03); a later version appended to a known journal was listed as an ordinary row and /review/scenarios showed the later
payload's money (777.77) as if this build understood it; a research project saved by a later build was listed and opened as /1; a funding
brief saved by a later build vanished from its plan's brief page.
After: each is named by id with UNSUPPORTED_VERSION (which version, nothing calculated, open it with the build that wrote it) in EN and FR; a
damaged line is named DAMAGED by file and line; an absent id stays 404; nothing of the later payload is shown; reading changes no file."""
import copy
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v9_delta_desk import BRIEF  # noqa: E402
from test_v9_delta_workspace import CIFR  # noqa: E402
from v9.delta import desk as K, practice as PR, research as R, workspace as w  # noqa: E402


def files(d):
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file() and not p.name.startswith(".")}


def later(base, sid, ver=1, prev="0" * 64, seq=1, chain=True):
    r = dict(base, schema="yuclaw.delta.scenario/4", scenario_id=sid, version=ver, name="Later build scenario", assumptions={"opening_usable_cash": "777.77"}, prev=prev, seq=seq); r.pop("digest", None)
    if chain:
        r["digest"] = w.digest(r)
    else:
        r.pop("prev"); r.pop("seq")
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="r0340wc4_")); self.ws = self.tmp / "ws"; PR.init(self.ws); PR.seed_funding(self.ws); d = self.ws / "desk"; self.dd = d
        (d / "c/TSTCO").mkdir(parents=True, exist_ok=True); (d / "c/TSTCO/case.json").write_text(json.dumps(CIFR)); (d / "c/TSTCO/brief.json").write_text(json.dumps(BRIEF))
        meta = json.loads((d / "DESK.json").read_text()); meta["pools"]["practice"].append("TSTCO")
        meta["companies"]["TSTCO"] = {"name": "TestCo (fictional)", "pool": "practice", "case": "c/TSTCO/case.json", "brief": "c/TSTCO/brief.json", "files_dir": "c/TSTCO", "files": [],
                                      "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}}, "freshness": {"label": {"en": "checked", "fr": "vérifié"}}, "latest_filing": {"form": "10-Q", "filing_date": "2026-08-04"}}
        (d / "DESK.json").write_text(json.dumps(meta, ensure_ascii=False)); self.d = K.Desk(d); self.sid = self.d.store.save(self.d.case("TSTCO"), "Readable scenario", {})["scenario_id"]
        self.srv = None

    def tearDown(self):
        if self.srv:
            self.srv.shutdown(); self.srv.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def get(self, path, lang):
        if not self.srv:
            from v9.delta.web import DeltaServer
            self.srv = DeltaServer(self.ws / "research/ledger", self.ws / "out", port=0, desk_dir=self.dd); threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.srv.server_address[1]}{path}&lang={lang}", timeout=120) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def no_leak(self, h):
        self.assertNotIn("777.77", h); self.assertNotIn("777,77", h); self.assertNotIn(str(self.tmp), h); self.assertNotIn("Traceback", h)


class Scenarios(Base):
    def setUp(self):
        super().setUp(); sd = self.dd / "scenarios"; ex = [json.loads(x) for x in (sd / "scenarios_exact.jsonl").read_text().splitlines() if x.strip()]; base = ex[-1]
        (sd / "scenarios_later.jsonl").write_text(json.dumps(later(base, "scn-aaaaaaaaaaaa"), sort_keys=True) + "\n")
        (sd / "scenarios_v4b.jsonl").write_text(json.dumps(later(base, "scn-bbbbbbbbbbbb", chain=False), sort_keys=True) + "\n")
        with open(sd / "scenarios_exact.jsonl", "a") as f:
            f.write(json.dumps(later(base, self.sid, ver=base["version"] + 1, prev=base["digest"], seq=len(ex) + 1), sort_keys=True) + "\n")
        (sd / "scenarios_broken.jsonl").write_bytes(b'{"schema": "yuclaw.delta.scenario/4", "scenario_id": "scn-cccc\n')
        t_ = later(base, "scn-dddddddddddd"); t_["assumptions"] = {"opening_usable_cash": "1"}; (sd / "scenarios_tampered.jsonl").write_text(json.dumps(t_, sort_keys=True) + "\n")
        self.before = files(self.dd)

    def test_store_states_are_distinct(self):
        nr = self.d.store.not_readable(); st = {(x.get("scenario_id") or x.get("journal")): x["state"] for x in nr}
        self.assertEqual(st.get("scn-aaaaaaaaaaaa"), "UNSUPPORTED_VERSION"); self.assertEqual(st.get("scn-bbbbbbbbbbbb"), "UNSUPPORTED_VERSION"); self.assertEqual(st.get(self.sid), "UNSUPPORTED_VERSION")
        self.assertEqual(sorted(x["reason"] for x in nr if x["state"] == "DAMAGED"), ["CHAIN_BROKEN", "NOT_A_WHOLE_RECORD"])
        self.assertNotIn("scn-dddddddddddd", [x.get("scenario_id") for x in nr if x["state"] == "UNSUPPORTED_VERSION"])
        self.assertEqual(files(self.dd), self.before)

    def test_listings_name_later_and_damaged_records_en_fr(self):
        for lang, words in (("en", "a later version than this build reads"), ("fr", "une version plus récente que celles que cette version lit")):
            for path in ("/workspace?company=TSTCO", "/review/scenarios?x=1"):
                s, h = self.get(path, lang); self.assertEqual(s, 200, path); self.no_leak(h)
                for sid in ("scn-aaaaaaaaaaaa", "scn-bbbbbbbbbbbb", self.sid):
                    self.assertIn(sid, h)
                self.assertIn('data-scenario-state="UNSUPPORTED_VERSION"', h); self.assertIn('data-scenario-state="DAMAGED"', h); self.assertIn(words, h); self.assertIn("yuclaw.delta.scenario/4", h)
                if lang == "fr":
                    self.assertIn("Rien n’en a été ouvert ni calculé", h); self.assertNotIn("Rien n'en", h)
        self.assertEqual(files(self.dd), self.before)

    def test_opening_later_is_409_tampered_and_absent_stay_404(self):
        for lang in ("en", "fr"):
            s, h = self.get("/workspace?company=TSTCO&sid=scn-aaaaaaaaaaaa", lang); self.assertEqual(s, 409); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h); self.no_leak(h)
            self.assertEqual(self.get("/workspace?company=TSTCO&sid=scn-dddddddddddd", lang)[0], 404)
            self.assertEqual(self.get("/workspace?company=TSTCO&sid=scn-eeeeeeeeeeee", lang)[0], 404)
            s, h = self.get(f"/workspace?company=TSTCO&sid={self.sid}&v=1", lang); self.assertEqual(s, 200); self.no_leak(h)   # its readable version still opens
        self.assertEqual(files(self.dd), self.before)


class OtherFamilies(Base):
    def later_research(self, kind, schema, pick=lambda r: True):
        st = R.ResearchStore(self.dd); r = next(x for x in st.current(kind) if pick(x)); b = copy.deepcopy(r["body"]); b["schema"] = schema
        return r, st.save(kind, b, parent=r, name=r["name"])

    def test_later_project_is_named_and_refused_not_opened_as_v1(self):
        r, n = self.later_research("PROJECT", "yuclaw.research-project/2"); before = files(self.dd)
        for lang, words in (("en", "Projects this version cannot open"), ("fr", "Projets que cette version ne peut pas ouvrir")):
            s, h = self.get("/projects?x=1", lang); self.assertEqual(s, 200); self.assertIn(words, h); self.assertIn(f'data-project-state="UNSUPPORTED_VERSION" data-project-id="{n["id"]}"', h); self.assertIn("yuclaw.research-project/2", h)
            s, h = self.get(f'/project?pid={n["id"]}', lang); self.assertEqual(s, 409); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h)
        self.assertEqual(files(self.dd), before)

    def test_later_funding_brief_is_named_on_its_plan(self):
        r, n = self.later_research("NOTE", "yuclaw.funding-brief/2", lambda x: (x["body"] or {}).get("schema") == "yuclaw.funding-brief/1"); pl = n["body"]["plan"]; before = files(self.dd)
        for lang, words in (("en", "Saved briefs this version cannot open"), ("fr", "Notes enregistrées que cette version ne peut pas ouvrir")):
            s, h = self.get(f'/project/funding?pid={n["body"]["project"]}&plan={pl["id"]}&rev={pl["rev"]}&fpm=brief', lang)
            self.assertEqual(s, 200); self.assertIn(words, h); self.assertIn(f'data-brief-state="UNSUPPORTED_VERSION" data-brief="{n["id"]}"', h); self.assertIn("yuclaw.funding-brief/2", h)
        self.assertEqual(files(self.dd), before)

    def test_later_holdings_snapshot_is_named_not_read_as_v1(self):
        r, n = self.later_research("ETF_HOLDINGS", "yuclaw.etf-holdings/2"); before = files(self.dd)
        for lang, words in (("en", "a later version than this build reads (yuclaw.etf-holdings/1)"), ("fr", "une version plus récente que celle que cette version lit (yuclaw.etf-holdings/1)")):
            s, h = self.get(f'/project/holdings?pid={n["body"]["project"]}', lang); self.assertEqual(s, 200)
            row = h.split(f'{n["id"]} v{n["revision"]}', 1)[1].split("</tr>", 1)[0]
            self.assertIn('data-holdings-state="UNSUPPORTED_VERSION"', row); self.assertIn(words, row); self.assertNotIn(n["body"]["as_of"], row); self.assertNotIn(n["body"]["weight_basis"], row)
        self.assertEqual(files(self.dd), before)


class Links(unittest.TestCase):
    """A company-to-fund link saved by a later build (R03-39 wc fixture): named on the project ETF page, never shown as a current /1 relationship."""
    def test_later_link_is_named_and_not_rechecked(self):
        import test_v10_r0339_wc_transitions as TW
        from v9.delta import etf_view as EV
        from v9.delta.contracts import DeltaRefusal
        out = {}
        class M(TW.Base):
            def runTest(self_):
                r = self_.st.current("COMPANY_LINK")[0]; b = copy.deepcopy(r["body"]); b["schema"] = "yuclaw.company-etf-link/9"; b["relationship"] = "LATER_MEANING"; self_.st.save("COMPANY_LINK", b, parent=r, name=r["name"])
                before = files(self_.ws)
                for lang in ("en", "fr"):
                    out[lang] = TW.page(EV.v_etf(self_.d, lang, {"pid": [self_.pid]}, "x"))
                out["catalog"] = EV.links_section(self_.d, "en", fund="ZZEF")
                try:
                    EV.recheck(self_.d, self_.pid, self_.cl, {}); out["recheck"] = "ANSWERED"
                except DeltaRefusal as e:
                    out["recheck"] = e.code
                out["unchanged"] = files(self_.ws) == before
        self.assertTrue(unittest.TextTestRunner(stream=open("/dev/null", "w")).run(M()).wasSuccessful())
        for lang, words in (("en", "a later version than this build reads (yuclaw.company-etf-link/1)"), ("fr", "une version plus récente que celle que cette version lit (yuclaw.company-etf-link/1)")):
            h = out[lang]; self.assertIn('data-link-state="UNSUPPORTED_VERSION"', h); self.assertIn(words, h); self.assertNotIn("LATER_MEANING", h)
        self.assertIn('data-link-state="UNSUPPORTED_VERSION"', out["catalog"]); self.assertNotIn("LATER_MEANING", out["catalog"])
        self.assertEqual(out["recheck"], "UNSUPPORTED_VERSION"); self.assertTrue(out["unchanged"])


if __name__ == "__main__":
    unittest.main()
