"""R03-44 yz: internal review set 2 (Claude, not independent) IR44-S2-12 — the opposite-sign/scale block of /project/cite judges the BOUND cell
(the chosen column), not any value of the quoted row: a 65 citation bound to the cell showing '(65)' is not offered for saving and the save
refuses it even when no period is requested and another column shows 65. Allow-list cite_view.CELL_READS_AS_CITED. Worker check (Claude).
FICTIONAL document and question in a temporary research-preparation workspace. Expected values: evidence_r0344_*/yz/expected/expected_r0344_yz.py.
On 2153a40e the no-period case offers the save and the POST saves it (logs/tests_before_2153a40e_cite.log)."""
import pathlib
import tempfile
import unittest
from unittest import mock

from v9.delta import cite_view as CI, citectx as CX, desk as K, evidence as E, prep as PRP, research as R, rproject as P, srcindex as SI, thesis as T, thesis_view as TV, workspace as w

DOC = (b'<!doctype html><html lang=en><meta charset=utf-8><title>FICTIONAL ZZ</title><body><p>FICTIONAL PRACTICE DOCUMENT (not a real issuer). Zed Fixture Corp.</p>'
       b'<table><caption>(in millions of Canadian dollars)</caption><thead><tr><th>Item</th><th>Nine months ended September 30, 2026</th><th>Nine months ended September 30, 2025</th></tr></thead>'
       b'<tbody><tr><td>Capital expenditures</td><td>(65)</td><td>65</td></tr></tbody></table></body></html>')
COL_2026, COL_2025 = "1", "2"


def build(root):
    o = PRP.init(pathlib.Path(root) / "prep", label="R03-44 yz fictional bound-cell fixture"); r = pathlib.Path(o["root"]); (r.parent / "doc.htm").write_bytes(DOC)
    a = PRP.add_document(r, r.parent / "doc.htm", ticker="ZZCC", name="Zed Fixture Corp.", url="https://example.invalid/zz/doc.htm", published="2026-11-02", retrieved="2026-11-04T00:00:00Z", title="Fictional 10-Q", form="10-Q")
    d = K.Desk(o["desk"]); sha = a["sha256"]; obls = []
    for k, val in (("capex", "65"), ("capexneg", "-65"), ("capex25", "65")):
        cit = {"url": "https://example.invalid/zz/doc.htm", "sha256": sha, "quote": "Capital expenditures", "value": val, "unit": "CAD_million", "fact_id": f"fact:ZZCC:{k}", "date": "2026-09-30", "available_at": "2026-11-02"}
        obls.append({"key": k, "kind": "scheduled", "label": {"en": k, "fr": k}, "opening_principal": "65", "schedule": {"2027": "65"}, "basis": "fixture (cited)", "evidence": [cit]})
    case = {"schema": w.CASE_SCHEMA, "entity": "ZZCC", "label": "fixture", "as_of": "2026-11-02", "unit": "CAD millions; million shares", "version": 1, "periods": [{"key": "2027", "from": "2027"}], "window_years": ["2027"], "window_choices": ["2027"],
            "currency": {"reporting": "CAD"}, "shares": {"observations": [], "baseline": {"value": "1", "what": "placeholder"}}, "obligations": obls, "interest": {"by_period": {"2027": {"reference": "0"}}, "basis": "not modelled"}, "cash": {"reported": []},
            "accounts": [{"key": "operations", "kind": "unrestricted", "label": {"en": "cash", "fr": "cash"}, "uses": {"en": "any", "fr": "tout"}, "opening": {"value": "0", "date": "2026-09-30", "evidence": None}}], "long_obligations": [], "limitations": [], "case_digest": None}
    base = {"opening_usable_cash": "0", "operating_cash": {"2027": "0"}, "capex": {"2027": "0"}, "interest_override": {"2027": "0"}}
    spec = {"schema": T.SPEC_SCHEMA, "template": "funds_cover", "entity": "ZZCC", "currency": "CAD", "unit": "CAD millions", "case": {"entity": "ZZCC", "version": 1, "digest": w.digest(case)}, "from": "2027", "through": "2027", "operator": ">=", "threshold": "0",
            "financing_policy": "NO_NEW_FINANCING_INFLOWS", "base": base, "origins": [{"path": p_, "origin": "ASSUMPTION", "note": "fixture"} for p_ in base], "label": "fixture question", "version": 1, "status": "DRAFT", "domain": {"axes": [], "max_evaluations": 10}, "alternatives": [], "unknowns": []}
    spec["spec_digest"] = T.spec_digest(spec)
    st = TV.store_for(d); st.save_case(case); q = st.save(spec, thesis_id="ZZCC-P1", note="fixture")
    pid = P.create(d, name="Bound cell fixture (fictional)", question="q", members=[{"kind": "QUESTION", "id": q["thesis_id"], "rev": q["version"]}])["id"]
    return d, sha, q["thesis_id"], q["version"], pid


# The question's quantity reconciliation reads a citation under its ledger fact's period (evidence._dims). A fictional ledger fact dates
# fact:ZZCC:capex to the 2026 column, so the proposal accepts the '(65)' cell; the check request below states no period (as the reviewer's case).
FACT_PERIODS = {"fact:ZZCC:capex": {"type": "DURATION", "end": "2026-09-30"}, "fact:ZZCC:capex25": {"type": "DURATION", "end": "2025-09-30"}}
_orig_ledger = SI.ledger_records


def _ledger_with_periods(path):
    d = _orig_ledger(path)
    return dict(d, facts=dict(d.get("facts") or {}, **{k: {"kind": "Fact", "fact_id": k, "period": v} for k, v in FACT_PERIODS.items()}))


class BoundCell(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d, self.sha, self.tid, self.v, self.pid = build(self.tmp.name)
        pt = mock.patch.object(SI, "ledger_records", _ledger_with_periods); pt.start(); self.addCleanup(pt.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def q(self, col, fact="fact:ZZCC:capex", **req):
        return {"pid": self.pid, "sha": self.sha, "t": "0", "r": "1", "c": col, "tid": self.tid, "v": str(self.v), "fact": fact, "cur": "CAD", "ptype": "DURATION", **req}

    def page(self, q, lang):
        b = CI.v_cite(self.d, lang, {k: [v] for k, v in dict(q, go="1").items()}, "csrf-x")
        return b.decode() if isinstance(b, bytes) else b

    def save(self, q, lang="en"):
        prop = CI._proposal(self.d, {k: [v] for k, v in q.items()}); body = CX.draft(prop, CI.request_from({k: [v] for k, v in q.items()}), use_source_mapping=False)
        return CI.post(self.d, dict(q, token=CI._token(body)), lang, "csrf-x")

    def assocs(self):
        return R.ResearchStore(self.d.root).current("CITATION_CONTEXT")

    def test_opposite_sign_bound_cell_is_blocked_without_a_period(self):
        for lang in ("en", "fr"):
            h = self.page(self.q(COL_2026), lang)
            self.assertIn('data-save-offered="0"', h, lang)                    # 2153a40e: data-save-offered="1" (read as COMPATIBLE against the 2025 column)
            self.assertNotIn('data-save-offered="1"', h, lang)
            self.assertIn('data-bound-cell-reading="SIGN_OPPOSITE"', h, lang)
            self.assertIn("signe opposé" if lang == "fr" else "opposite sign", h)
        r_ = self.save(self.q(COL_2026))
        self.assertEqual(r_[0], "html"); self.assertEqual(r_[1], 409); self.assertEqual(self.assocs(), [])

    def test_with_the_period_it_stays_blocked(self):
        h = self.page(self.q(COL_2026, pend="2026-09-30"), "en"); self.assertIn('data-save-offered="0"', h)

    def test_positive_controls_are_still_offered(self):
        for col, fact in ((COL_2025, "fact:ZZCC:capex25"), (COL_2026, "fact:ZZCC:capexneg")):
            h = self.page(self.q(col, fact=fact), "en")
            self.assertIn('data-save-offered="1"', h, (col, fact)); self.assertNotIn("data-bound-cell-reading", h)
        r_ = self.save(self.q(COL_2025, fact="fact:ZZCC:capex25")); self.assertEqual(r_[0], "redirect"); self.assertEqual(len(self.assocs()), 1)

    def test_cell_reading_is_of_the_bound_column(self):
        loc = {"table": 0, "row": 1}
        self.assertEqual(E.quantity_check_cell({"value": "65", "unit": "CAD_million", "quote": "Capital expenditures"}, DOC, dict(loc, col=1))["interpretation"], "SIGN_OPPOSITE")
        self.assertEqual(E.quantity_check_cell({"value": "65", "unit": "CAD_million", "quote": "Capital expenditures"}, DOC, dict(loc, col=2))["interpretation"], "VALUE_SHOWN")
        self.assertEqual(E.quantity_check_cell({"value": "65", "unit": "CAD_million", "quote": "Other row"}, DOC, dict(loc, col=1))["state"], "CELL_NOT_IN_QUOTED_ROW")
        self.assertEqual(E.quantity_check({"value": "65", "unit": "CAD_million", "quote": "Capital expenditures"}, DOC)["state"], "COMPATIBLE")   # the row reading itself is unchanged


if __name__ == "__main__":
    unittest.main()
