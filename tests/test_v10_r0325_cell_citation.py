"""R03-25 section 5 and the two editor defects found while doing it (worker-authored; not Codex-independent).

ONE fictional research-preparation fixture: an archived fictional filing whose 'Cash and cash equivalents' value sits in two cells
(balance sheet and cash reconciliation) and whose 'Construction costs' value sits in one; a separately labelled SYNTHETIC derivative
with that cell changed; a question citing three facts in the filing and one in a document that is not archived.

  citectx.propose_at  the existing typed states for an explicitly chosen cell (PROPOSED / AMBIGUOUS_CITATION / NO_DOCUMENT / STALE / NO_CELL)
  /project/cite       served proposal, check, save (isolated only), no duplicate on a repeated save, no save for a conflicting check
  /project/doc        a per-cell control and the highlighted cited cell; /thesis/context links back to it and to candidate cells
  R0325-UNIT-01       the funding editor keeps a plan's own money unit (no silent USD thousands -> USD millions)
  R0325-EDIT-02       an unchanged edit keeps item labels, included/omitted uses, next-obligation statement and receipt pools"""
import html, http.client, json, pathlib, re, tempfile, threading, unittest, urllib.parse

from v9.delta import cite_view as CI, citectx as CX, desk as K, fplan as F, funding_view as FV, prep as PRP, research as R, rproject as P, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

DOC = b"""<html><body><p>FICTIONAL FIXTURE FILING (not a real issuer). Zeta Fixture Corp.</p>
<p>Condensed balance sheet (in thousands of U.S. dollars)</p>
<table><tr><td></td><td>September 30, 2026</td><td>December 31, 2025</td></tr>
<tr><td>Cash and cash equivalents</td><td>656,009</td><td>100,000</td></tr>
<tr><td>Restricted cash, current</td><td>1,719,403</td><td>200,000</td></tr></table>
<p>Cash reconciliation (in thousands of U.S. dollars)</p>
<table><tr><td></td><td>September 30, 2026</td></tr>
<tr><td>Cash and cash equivalents</td><td>656,009</td></tr></table>
<p>Accrued liabilities (in thousands of U.S. dollars)</p>
<table><tr><td></td><td>September 30, 2026</td></tr>
<tr><td>Construction costs</td><td>507,066</td></tr></table>
</body></html>"""
DERIVED = DOC.replace(b"<body>", b"<body><p>SYNTHETIC DERIVATIVE FOR TESTING - NOT A FILING</p>").replace(b">507,066<", b">498,000<")
MISSING_SHA = "c" * 64
E_ = "Zeta Fixture Corp."


def build(root):
    o = PRP.init(pathlib.Path(root) / "prep é", label="R03-25 fictional cell-citation fixture"); r = pathlib.Path(o["root"])
    for name, data in (("doc.htm", DOC), ("derived.htm", DERIVED)):
        (r.parent / name).write_bytes(data)
    a = PRP.add_document(r, r.parent / "doc.htm", ticker="ZZCC", name=E_, url="https://example.invalid/zz/doc.htm", published="2026-11-02", retrieved="2026-11-04T00:00:00Z", title="Fictional 10-Q", form="10-Q")
    b = PRP.add_document(r, r.parent / "derived.htm", ticker="ZZCC", name=E_, url="synthetic:r0325/derived", published="2026-11-02", retrieved="2026-11-27T00:00:00Z", title="SYNTHETIC derivative (NOT A FILING)", form="SYNTHETIC")
    d = K.Desk(o["desk"]); sha = a["sha256"]
    facts = {"cash": (sha, "Cash and cash equivalents", "656009"), "restricted": (sha, "Restricted cash, current", "1719403"), "construction": (sha, "Construction costs", "507066"), "elsewhere": (MISSING_SHA, "Construction costs", "507066")}
    obls = []
    for k, (s_, quote, val) in facts.items():
        cit = {"url": "https://example.invalid/zz/doc.htm", "sha256": s_, "quote": quote, "value": val, "unit": "USD_thousand", "fact_id": f"fact:ZZCC:{k}", "date": "2026-09-30", "available_at": "2026-11-02"}
        obls.append({"key": k, "kind": "scheduled", "label": {"en": k, "fr": k}, "opening_principal": val, "schedule": {"2027": val}, "basis": "research preparation (cited)", "evidence": [cit]})
    case = {"schema": w.CASE_SCHEMA, "entity": "ZZCC", "label": "fixture", "as_of": "2026-11-02", "unit": "USD thousands; million shares", "version": 1, "periods": [{"key": "2027", "from": "2027"}], "window_years": ["2027"], "window_choices": ["2027"],
            "currency": {"reporting": "USD"}, "shares": {"observations": [], "baseline": {"value": "1", "what": "placeholder"}}, "obligations": obls, "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "not modelled"}, "cash": {"reported": []},
            "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "cash", "fr": "cash"}, "uses": {"en": "any", "fr": "tout"}, "opening": {"value": "0", "date": "2026-09-30", "evidence": None}}], "long_obligations": [], "limitations": [], "case_digest": None}
    base = {"opening_usable_cash": "0", "operating_cash": {"2027": "0"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}
    spec = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": "ZZCC", "currency": "USD", "unit": "USD thousands", "case": {"entity": "ZZCC", "version": 1, "digest": w.digest(case)}, "from": "2027", "through": "2027", "operator": ">=", "threshold": "0",
            "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base, "origins": [{"path": p_, "origin": "ASSUMPTION", "note": "fixture"} for p_ in base], "label": "fixture question", "version": 1, "status": "DRAFT", "domain": {"axes": [], "max_evaluations": 10}, "alternatives": [], "unknowns": []}
    spec["spec_digest"] = T.spec_digest(spec)
    st = TV.store_for(d); st.save_case(case); q = st.save(spec, thesis_id="ZZCC-P1", note="fixture")
    pid = P.create(d, name="Cell citation fixture (fictional)", question="Is construction paid?", members=[{"kind": "QUESTION", "id": q["thesis_id"], "rev": q["version"]}])["id"]
    plan = {"schema": F.SCHEMA, "semantics": F.SEMANTICS, "fictional": False, "label": "fixture plan", "money_unit": "USD thousands", "currency": "USD", "share_unit": "millions of shares", "share_class": "common", "entity": E_, "opening_shares": "1",
            "horizon_end": "2026-12-31", "next_obligation_beyond_horizon": {"state": "LISTED_ELSEWHERE", "checked": True, "note": "a coupon on 2027-02-15 is outside the horizon"},
            "operating_uses": {"included": ["Q4 operating use (scenario)"], "omitted": ["supplier commitments", "principal due 'within one year', date unknown"]},
            "opening": {"as_of": "2026-09-30", "pools": [{"key": "cash", "label": "Cash and cash equivalents", "amount": "656009", "entity": E_, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
            "obligations": [{"id": "CONACCR", "date": "2026-12-31", "amount": "507066", "use": "construction", "entity": E_, "label": "Accrued construction costs (date ASSUMED)", "origin": "ASSUMPTION"}],
            "receipts": [{"id": "RENT", "date": "2026-12-15", "amount": "0", "entity": E_, "permitted_uses": "ANY", "label": "Rent (forecast; stress 0)", "origin": "ASSUMPTION", "timing": "CONFIRMED"}],
            "facilities": [], "instruments": [], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    fp = F.save(d, plan, F.preview(plan)["token"], project=pid)
    return o, d, sha, b["sha256"], q["thesis_id"], q["version"], pid, fp


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.o, self.d, self.sha, self.syn, self.tid, self.v, self.pid, self.fp = build(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def assocs(self):
        return R.ResearchStore(self.d.root).current("CITATION_CONTEXT")

    def store_bytes(self):
        return sorted((p_.name, p_.read_bytes()) for p_ in pathlib.Path(self.d.root).rglob("*.json") if "CITATION_CONTEXT" in p_.read_text(errors="ignore"))


class ProposeAt(Fixture):
    def test_unique_cell_and_explicit_cell_among_several(self):
        p = CX.propose_at(self.d, self.tid, self.v, "fact:ZZCC:construction", self.sha, 2, 1, 1)
        self.assertEqual(p["state"], "PROPOSED"); self.assertEqual(p["locator_basis"], "EXPLICIT_CELL"); self.assertEqual((p["proposal"]["locator"]["table"], p["proposal"]["value"]["raw"]), (2, "507,066"))
        self.assertEqual(CX.propose(self.d, self.tid, self.v, "fact:ZZCC:cash")["state"], "AMBIGUOUS_PASSAGE")     # the quote alone never picks a first match
        for cell in ((0, 1, 1), (1, 1, 1)):
            p = CX.propose_at(self.d, self.tid, self.v, "fact:ZZCC:cash", self.sha, *cell)
            self.assertEqual(p["state"], "PROPOSED"); self.assertEqual(p["locator_basis"], "EXPLICIT_CELL_AMONG_SEVERAL"); self.assertEqual(p["cells_holding_value"], 2)
            self.assertEqual((p["proposal"]["locator"]["table"], p["proposal"]["locator"]["row"], p["proposal"]["locator"]["col"]), cell)

    def test_abstentions_use_existing_states_and_write_nothing(self):
        before = self.store_bytes()
        cases = {("fact:ZZCC:cash", self.sha, 2, 1, 1): "NO_CELL",              # a cell that does not hold the cited value
                 ("fact:ZZCC:cash", self.sha, 0, 1, 2): "NO_CELL",              # same row, another date column
                 ("fact:ZZCC:guess", self.sha, 2, 1, 1): "AMBIGUOUS_CITATION",  # a guessed fact id
                 ("fact:ZZCC:construction", self.syn, 2, 1, 1): "STALE",        # the synthetic derivative is not the cited document
                 ("fact:ZZCC:elsewhere", MISSING_SHA, 2, 1, 1): "NO_DOCUMENT"}
        for args, state in cases.items():
            p = CX.propose_at(self.d, self.tid, self.v, *args); self.assertEqual(p["state"], state, args); self.assertNotIn("proposal", p)
            with self.assertRaises(DeltaRefusal):
                CX.draft(p, {}, use_source_mapping=False)
        self.assertEqual(self.store_bytes(), before); self.assertEqual(self.assocs(), [])

    def test_draft_records_the_explicit_basis_and_existing_bodies_are_unchanged(self):
        b = CX.draft(CX.propose_at(self.d, self.tid, self.v, "fact:ZZCC:cash", self.sha, 1, 1, 1), {"currency": "USD"}, use_source_mapping=False)
        self.assertEqual(b["locator_basis"], "EXPLICIT_CELL_AMONG_SEVERAL"); self.assertEqual(b["locator"]["table"], 1)
        b2 = CX.draft(CX.propose(self.d, self.tid, self.v, "fact:ZZCC:construction"), {"currency": "USD"}, use_source_mapping=False)
        self.assertNotIn("locator_basis", b2)                                          # the quote-resolved path keeps its R03-15 body


class Served(Fixture):
    def setUp(self):
        super().setUp(); from v9.delta import web
        self.s = web.DeltaServer(str(pathlib.Path(self.o["root"]) / "research/ledger"), str(pathlib.Path(self.o["root"]) / "out"), port=0, desk_dir=str(self.d.root)); threading.Thread(target=self.s.serve_forever, daemon=True).start()

    def tearDown(self):
        self.s.shutdown(); self.s.server_close(); super().tearDown()

    def get(self, path, **q):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_address[1], timeout=60); c.request("GET", path + "?" + urllib.parse.urlencode(q), headers={"Host": "127.0.0.1"})
        r = c.getresponse(); return r.status, html.unescape(r.read().decode())

    def post(self, path, form):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_address[1], timeout=60); body = urllib.parse.urlencode(dict(form, csrf=self.s.csrf))
        c.request("POST", path, body=body, headers={"Host": "127.0.0.1", "Content-Type": "application/x-www-form-urlencoded", "Origin": f"http://127.0.0.1:{self.s.server_address[1]}"})
        r = c.getresponse(); return r.status, r.getheader("Location"), html.unescape(r.read().decode())

    CELL = {"t": "2", "r": "1", "c": "1"}
    REQ = {"cur": "USD", "ptype": "POINT", "pend": "2026-09-30"}

    def form(self, fact="fact:ZZCC:construction", cell=None, **req):
        cell = cell or self.CELL; q = {"pid": self.pid, "sha": self.sha, **cell, "tid": self.tid, "v": str(self.v), "fact": fact, **(req or self.REQ)}
        prop = CI._proposal(self.d, {k: [v] for k, v in q.items()}); body = CX.draft(prop, CI.request_from({k: [v] for k, v in q.items()}), use_source_mapping=False)
        return dict(q, token=CI._token(body))

    def test_doc_page_has_a_control_per_value_cell_and_highlights_the_cited_cell(self):
        for lang in ("en", "fr"):
            st, t = self.get("/project/doc", pid=self.pid, sha=self.sha, t=2, r=1, c=1, lang=lang)
            self.assertEqual(st, 200); self.assertIn('data-cite-cell="2:1:1"', t); self.assertIn('data-cited-cell="2:1:1"', t); self.assertIn('aria-current="true"', t)
            self.assertIn("Proposer une citation" if lang == "fr" else "Propose a citation", t); self.assertIn(PRP.BANNER[lang], t)

    def test_proposal_check_save_reopen_and_no_duplicate(self):
        for lang in ("en", "fr"):
            st, t = self.get("/project/cite", pid=self.pid, sha=self.sha, **self.CELL, tid=self.tid, v=self.v, fact="fact:ZZCC:construction", lang=lang, go="1", **self.REQ)
            self.assertEqual(st, 200); self.assertIn('data-locator-basis="EXPLICIT_CELL"', t); self.assertIn('data-check-state="PARTLY_CHECKED"', t); self.assertIn('data-ctx-field="currency" data-ctx-state="SUPPORTED"', t)   # the fictional table states no period kind
            self.assertIn('data-save-offered="1"', t); self.assertIn("507,066", t)
            self.assertIn('data-limits="', t)                                          # limits are listed, not hidden
        f = self.form(); s1 = self.post("/project/cite/save", f); s2 = self.post("/project/cite/save", f)
        self.assertEqual((s1[0], s2[0]), (303, 303)); self.assertEqual(s1[1], s2[1]); self.assertEqual(len(self.assocs()), 1)
        rec = self.assocs()[0]; self.assertEqual(rec["body"]["locator"]["table"], 2); self.assertEqual(rec["body"]["project"], self.pid); self.assertEqual(rec["body"]["locator_basis"], "EXPLICIT_CELL")
        self.assertEqual(CX.check(self.d, rec)["state"], "PARTLY_CHECKED")
        st, t = self.get(urllib.parse.urlsplit(s1[1]).path, **dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(s1[1]).query)))
        self.assertEqual(st, 200); self.assertIn(f'data-cited-locator="{self.sha}:2:1:1"', t); self.assertIn("/project/doc?", t)

    def test_conflicting_statement_is_not_saved_even_when_forced(self):
        for lang in ("en", "fr"):
            st, t = self.get("/project/cite", pid=self.pid, sha=self.sha, **self.CELL, tid=self.tid, v=self.v, fact="fact:ZZCC:construction", lang=lang, go="1", cur="CAD", ptype="POINT", pend="2026-09-30")
            self.assertIn('data-check-state="CONFLICT"', t); self.assertIn('data-save-offered="0"', t); self.assertNotIn('action="/project/cite/save', t)
        for req in ({"cur": "CAD", "ptype": "POINT", "pend": "2026-09-30"}, {"cur": "USD", "ptype": "POINT", "pend": "2025-12-31"}):
            st, loc, t = self.post("/project/cite/save", self.form(**req)); self.assertEqual(st, 409); self.assertIn("nothing was saved", t)
        self.assertEqual(self.assocs(), [])

    def test_ambiguous_citation_lists_candidates_and_explicit_choice_saves_that_cell(self):
        st, t = self.get("/project/cite", pid=self.pid, tid=self.tid, v=self.v, fact="fact:ZZCC:cash", lang="en")
        self.assertIn('data-abstain="AMBIGUOUS_PASSAGE"', t); self.assertEqual(sorted(re.findall(r'data-cand="([^"]+)"', t)), ["0:1:1", "1:1:1"]); self.assertEqual(self.assocs(), [])
        st, t = self.get("/thesis/context", company="ZZCC", tid=self.tid, v=self.v, fact="fact:ZZCC:cash", lang="fr")
        self.assertIn('data-abstain="AMBIGUOUS_PASSAGE"', t); self.assertIn("/project/cite?", t)
        st, loc, t = self.post("/project/cite/save", self.form(fact="fact:ZZCC:cash", cell={"t": "0", "r": "1", "c": "1"}))
        self.assertEqual(st, 303); self.assertEqual([(a["body"]["locator"]["table"], a["body"]["locator_basis"]) for a in self.assocs()], [(0, "EXPLICIT_CELL_AMONG_SEVERAL")])

    def test_stale_missing_and_wrong_cell_through_the_route(self):
        for q, state in (({"sha": self.syn, **self.CELL, "fact": "fact:ZZCC:construction"}, "STALE"), ({"fact": "fact:ZZCC:elsewhere"}, "NO_DOCUMENT"),
                         ({"sha": self.sha, **self.CELL, "fact": "fact:ZZCC:cash"}, "NO_CELL"), ({"sha": self.sha, **self.CELL, "fact": "fact:ZZCC:nope"}, "AMBIGUOUS_CITATION")):
            for lang in ("en", "fr"):
                st, t = self.get("/project/cite", pid=self.pid, tid=self.tid, v=self.v, lang=lang, **q); self.assertEqual(st, 200); self.assertIn(f'data-abstain="{state}"', t, (q, lang))
        st, t = self.get("/project/cite", pid=self.pid, sha="d" * 64, t=1, r=1, c=1, lang="en"); self.assertIn('data-abstain="NO_DOCUMENT"', t)
        st, loc, t = self.post("/project/cite/save", dict(self.form(), sha=self.syn)); self.assertEqual(st, 409)
        self.assertEqual(self.assocs(), [])


class EditorRoundTrip(Fixture):
    def edit_once(self, plan_rec, lang="en"):
        f = FV.plan_to_form(F.plan_body(plan_rec), lang); q = {k: [v] for k, v in f.items() if v not in (None, "")}
        q.update({"plan": [plan_rec["id"]], "rev": [str(plan_rec["revision"])]})
        return FV.bind_contexts(self.d, FV.carry_base(self.d, FV.plan_from_form(q, lang), q))

    def test_unit_options_always_hold_the_plans_unit(self):
        self.assertEqual(FV.unit_options("USD millions")[:6], ("USD millions", "CAD millions", "EUR millions", "GBP millions", "USD", "CAD"))
        for u in ("USD thousands", "CAD thousands", "EUR", "GBP thousands"):
            self.assertIn(u, FV.unit_options(u)); F.money_unit(u)
        self.assertIn("XYZ", FV.unit_options("XYZ"))                                   # shown as is, so the engine refuses it visibly

    def test_unchanged_edit_keeps_unit_labels_uses_next_obligation_and_pools(self):
        for lang in ("en", "fr"):
            new = self.edit_once(self.fp, lang); old = F.plan_body(self.fp)
            for k in ("money_unit", "operating_uses", "next_obligation_beyond_horizon", "obligations", "receipts", "fictional"):
                self.assertEqual(new.get(k), old.get(k), (k, lang))
            self.assertEqual([p_["label"] for p_ in new["opening"]["pools"]], ["Cash and cash equivalents"])

    def test_served_editor_selects_the_plans_unit(self):
        from v9.delta import web
        s = web.DeltaServer(str(pathlib.Path(self.o["root"]) / "research/ledger"), str(pathlib.Path(self.o["root"]) / "out"), port=0, desk_dir=str(self.d.root)); threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60); c.request("GET", "/project/funding?" + urllib.parse.urlencode({"pid": self.pid, "plan": self.fp["id"], "rev": 1, "fpm": "edit", "lang": "en"}), headers={"Host": "127.0.0.1"})
            t = c.getresponse().read().decode(); sel = re.search(r'<select name="fp_unit">(.*?)</select>', t).group(1)
            self.assertEqual(re.findall(r"<option selected>([^<]+)</option>", sel), ["USD thousands"])
        finally:
            s.shutdown(); s.server_close()

    def test_new_plan_is_not_affected_and_form_fields_still_win(self):
        f = FV.plan_to_form(F.plan_body(self.fp), "en"); q = {k: [v] for k, v in f.items() if v not in (None, "")}
        self.assertEqual(FV.carry_base(self.d, FV.plan_from_form(q, "en"), q)["obligations"][0]["label"], "CONACCR")       # no plan/rev: unchanged behaviour
        q.update({"plan": [self.fp["id"]], "rev": ["1"], "fp_omitted": ["only this"], "fp_next_none": ["1"]})
        p2 = FV.carry_base(self.d, FV.plan_from_form(q, "en"), q)
        self.assertEqual(p2["operating_uses"]["omitted"], ["only this"]); self.assertEqual(p2["next_obligation_beyond_horizon"]["state"], "NONE_LISTED")


if __name__ == "__main__":
    unittest.main()
