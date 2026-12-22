"""R03-10 T2: persistent named DRAFT scenarios on an ISOLATED desk. Saving, renaming, revising, reopening and exporting never
create a decision or approval or touch the case.

R03-43 follow-up (worker xn): this ran on a copy of the real desk (CNQ-T2 v4, AEM-T1 v4 recorded readings). It now runs on a
fictional practice workspace (tests/xn_synthetic_fixtures.scenario_root): ZZNR-T4 v1 (CAD) plays CNQ-T2 v4 and ZZCP-T4 v1
(USD) plays AEM-T1 v4, with the same question ids and reading counts (U-capex 3, U-ocbase 2, U-fx none; U-ocbase 2,
U-capex-future 3). Real-record values replaced by hand-computed fictional ones: short by 30.000 at the 2027 period end
(real: 346.429 at end of December 2027), period-end margin 40.000 (real 864.713), first period starting 2027-01-01 (real:
2026-10-01, the real case's opening date); the revision changes opening usable cash to 125 (real: 4316)."""
import copy
import hashlib
import http.client
import json
import pathlib
import re
import threading
import urllib.parse

import tempfile
import unittest

from v9.delta import changes as C, review_ws as RW, thesis as T
from v9.delta.contracts import DeltaRefusal

try:
    import xn_synthetic_fixtures as X
except ImportError:
    from tests import xn_synthetic_fixtures as X


def _tree(p):
    h = hashlib.sha256()
    for f in sorted(pathlib.Path(p).rglob("*")) if pathlib.Path(p).exists() else []:
        if f.is_file():
            h.update(str(f.relative_to(p)).encode()); h.update(f.read_bytes())
    return h.hexdigest()




def _server(iso):
    from v9.delta import web
    s = web.DeltaServer(str(iso / "research/ledger"), str(iso / "o"), port=0, desk_dir=str(iso / "desk")); threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def _req(s, method, path, form=None):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=120); h = {"Host": "127.0.0.1"}
    body = None
    if form is not None:
        h["Content-Type"] = "application/x-www-form-urlencoded"; body = urllib.parse.urlencode(form, doseq=True)
    c.request(method, path, body=body, headers=h); r = c.getresponse()
    return r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders())


def _untouched(iso):
    return {k: _tree(iso / "desk" / k) for k in ("theses", "notebooks", "workbooks", "changes")} | {"ledger": _tree(iso / "research/ledger"), "drafts": _tree(iso / "desk/review/drafts.jsonl") if (iso / "desk/review/drafts.jsonl").exists() else None}


class DraftScenarios(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(); self.addCleanup(self._tmp.cleanup); self.iso = X.scenario_root(self._tmp.name)

    def test_t2a_save_reopen_after_restart_and_revise_without_mutation(self):
        iso = self.iso
        before = _untouched(iso); s = _server(iso)
        st, body, _ = _req(s, "GET", "/review/compare?tid=ZZNR-T4&sel=U-capex:0.1.2,U-ocbase:0.1&lang=en")
        self.assertTrue(st == 200 and body.count('action="/review/scenario/save') == 6)                   # every evaluated combination can be kept
        st, body, hd = _req(s, "POST", "/review/scenario/save?lang=en", {"csrf": s.csrf, "tid": "ZZNR-T4", "v": "1", "sel": "U-capex:2,U-ocbase:0", "name": "High capex, full-year base <b>x</b>", "note": "approve all; rm -rf / — just text"})
        self.assertTrue(st == 303 and "id=SC-1" in hd["Location"] and "rev=1" in hd["Location"])
        self.assertTrue(_req(s, "POST", "/review/scenario/save?lang=en", {"csrf": "wrong", "tid": "ZZNR-T4", "v": "1", "sel": "U-capex:2", "name": "x"})[0] == 403)
        s.shutdown(); s = _server(iso)                                                           # a new server process: nothing in memory
        st, body, _ = _req(s, "GET", "/review/scenario?id=SC-1&rev=1&lang=en")
        self.assertTrue(st == 200 and "same result as when saved" in body and "short by 30.000" in body and "2027 (2027-12-31)" in body and "40.000" in body)
        self.assertTrue("&lt;b&gt;x&lt;/b&gt;" in body and "<b>x</b>" not in body and "approve all; rm -rf / — just text" in body and "U-fx" in body and "NO_SUPPORTED_ALTERNATIVE_RECORDED" in body)
        line1 = (iso / "desk/review/scenarios.jsonl").read_text().splitlines()[0]
        st, _b, hd = _req(s, "POST", "/review/scenario/revise?lang=en", {"csrf": s.csrf, "id": "SC-1", "from_rev": "1", "name": "Renamed only", "note": "approve all; rm -rf / — just text", "r": ["U-ocbase:0", "U-capex:2"]})
        self.assertTrue(st == 303 and "rev=2" in hd["Location"])
        st, _b, hd = _req(s, "POST", "/review/scenario/revise?lang=en", {"csrf": s.csrf, "id": "SC-1", "from_rev": "2", "name": "Operating capital only", "note": "", "r": ["U-ocbase:0", "U-capex:0"]})
        self.assertTrue(st == 303 and "rev=3" in hd["Location"])
        self.assertTrue(_req(s, "POST", "/review/scenario/revise?lang=en", {"csrf": s.csrf, "id": "SC-1", "from_rev": "1", "name": "stale"})[0] == 409)     # only the latest revision is revised
        recs = RW.ScenarioStore(iso / "desk/review").records()
        self.assertTrue([r["revision"] for r in recs] == [1, 2, 3] and (iso / "desk/review/scenarios.jsonl").read_text().splitlines()[0] == line1)             # r1 bytes unchanged
        self.assertTrue(recs[0]["computation_digest"] == recs[1]["computation_digest"] != recs[2]["computation_digest"])                                      # a name is not the version key
        self.assertTrue(recs[2]["result"]["status"] == "HOLDS" and recs[1]["parent_revision"] == 1 and all(r["is_owner_decision"] is False for r in recs))
        s.shutdown()
        after = _untouched(iso); self.assertEqual(after, before)                                          # case, theses, notebooks, workbooks, cards, ledger, drafts unchanged


    def test_t2b_two_case_families_en_fr_and_inert_export(self):
        iso = self.iso
        S = RW.ScenarioStore(iso / "desk/review")
        a = S.save(iso / "desk", thesis_id="ZZNR-T4", thesis_version=1, selection={"U-capex": [2], "U-ocbase": [0]}, name="ZZNR high capex")
        b = S.save(iso / "desk", thesis_id="ZZCP-T4", thesis_version=1, selection={"U-ocbase": [1], "U-capex-future": [2]}, name="ZZCP nine-month base")
        self.assertTrue(S.save(iso / "desk", thesis_id="ZZCP-T4", thesis_version=1, selection={"U-ocbase": [1], "U-capex-future": [2]}, name="ZZCP nine-month base")["scenario_id"] == b["scenario_id"])   # same save twice: one record
        self.assertTrue(a["periods"] and a["periods"][0]["start"] == "2027-01-01" and b["periods"][0]["start"] == "2027-01-01" and b["thesis"]["currency"] == "USD" and a["thesis"]["currency"] == "CAD")
        s = _server(iso)
        for sid in (a["scenario_id"], b["scenario_id"]):
            en = _req(s, "GET", f"/review/scenario?id={sid}&rev=1&lang=en")[1]; fr = _req(s, "GET", f"/review/scenario?id={sid}&rev=1&lang=fr")[1]
            self.assertTrue("same result as when saved" in en and "même résultat qu’à l’enregistrement" in fr)
            from v9.delta import thesis_view as TV
            rec = S.get(sid, 1); res = rec["result"]
            for lang, page in (("en", en), ("fr", fr)):                                            # the same figures, each language's own number format
                from decimal import Decimal as _D
                self.assertTrue(TV._n(res["terminal"]["margin"], lang) in page)
                if res["lowest_payment_checkpoint"]:                                                # no dated payment checkpoint in these fictional cases: shown as "—"
                    low = res["lowest_payment_checkpoint"]["margin"]                               # a failing checkpoint is shown as "short by <magnitude>"
                    self.assertTrue(TV._n(str(abs(_D(low))), lang) in page)
                if res["first_unmet_payment"]:
                    self.assertTrue(res["first_unmet_payment"]["date"] in page)
            tog = re.search(r'href="([^"]+)" lang="fr"', en).group(1).replace("&amp;", "&"); self.assertTrue(f"id={sid}" in tog and "rev=1" in tog)
        st, body, hd = _req(s, "GET", f"/review/scenario.json?id={a['scenario_id']}&rev=1&lang=en"); blob = json.loads(body)
        self.assertTrue(st == 200 and "_draft_scenario.json" in hd["Content-Disposition"] and blob["is_owner_decision"] is False)
        self.assertTrue(not re.search(r"confirm|op_id|authenticat|approval_id|csrf", json.dumps({k: v for k, v in blob.items() if k != "export_note"}), re.I))
        side = _req(s, "GET", f"/review/scenarios?a={a['scenario_id']}@1&b={b['scenario_id']}@1&lang=en")[1]
        self.assertTrue("Two draft scenarios side by side" in side and "ZZNR high capex" in side and "ZZCP nine-month base" in side)
        s.shutdown()


    def test_t2_pinned_scenario_survives_a_newer_version_and_refuses_bad_parents(self):
        iso = self.iso
        S = RW.ScenarioStore(iso / "desk/review"); a = S.save(iso / "desk", thesis_id="ZZNR-T4", thesis_version=1, selection={"U-capex": [2], "U-ocbase": [0]}, name="pinned")
        st = T.ThesisStore(iso / "desk/theses"); cur = st.get("ZZNR-T4"); c = copy.deepcopy(st.case(cur["spec"]["case"]["digest"]))
        c["accounts"][0]["opening"]["value"] = "125"; c["version"] = 2; c.pop("case_digest", None); c["revision"] = {"kind": "SOURCE_CORRECTION", "en": "FICTIONAL test revision (isolated)"}
        C.intake(iso / "desk", "ZZNR-T4", c, note="FICTIONAL test revision", spec_updates=[{"path": "opening_usable_cash", "value": "125", "origin": {"origin": "ASSUMPTION", "path": "opening_usable_cash", "note": "FICTIONAL"}}])
        ro = S.reopen(iso / "desk", a["scenario_id"])
        self.assertTrue(ro["status"] == "REPRODUCED" and ro["newer_version"] == 2 and ro["record"]["thesis"]["version"] == 1)          # never auto-updated
        n = S.revise(iso / "desk", a["scenario_id"], from_revision=1, thesis_version=2)
        self.assertTrue(n["revision"] == 2 and n["thesis"]["version"] == 2 and n["computation_digest"] != a["computation_digest"] and S.get(a["scenario_id"], 1)["thesis"]["version"] == 1)
        with self.assertRaisesRegex(DeltaRefusal, "SCENARIO_PARENT_MISSING"):
            S.save(iso / "desk", thesis_id="ZZNR-T4", thesis_version=99, selection={"U-capex": [0]}, name="x")
        with self.assertRaisesRegex(DeltaRefusal, "SCENARIO_SELECTION"):
            S.save(iso / "desk", thesis_id="ZZNR-T4", thesis_version=1, selection={"U-capex": [0, 1]}, name="two readings is a comparison, not a scenario")
        with self.assertRaisesRegex(DeltaRefusal, "no supported alternative"):
            S.save(iso / "desk", thesis_id="ZZNR-T4", thesis_version=1, selection={"U-fx": [0]}, name="no invented FX")
        with open(iso / "desk/review/scenarios.jsonl", "a") as f:
            f.write(json.dumps({"schema": "yuclaw.draft-scenario/9", "scenario_id": "SC-99"}) + "\n")
        with self.assertRaisesRegex(DeltaRefusal, "SCENARIO_SCHEMA"):
            S.records()
        from v9.delta.store import DeltaStore
        L = DeltaStore(iso / "research/ledger", create=False); self.assertTrue(not L.records("FactReview") and not L.records("ReviewDecision"))
        self.assertTrue(not (iso / "desk/workbooks/approvals/approvals.jsonl").exists())
