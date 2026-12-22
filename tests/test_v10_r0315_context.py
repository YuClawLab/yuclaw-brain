"""R03-15 S4: typed source context (K11) and citation associations (R15-E02..E06) on fictional documents."""
import copy
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from v9.delta import citectx as CX, ctxbind as CB, fplan as F, research as R

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0315/FIXTURE_CONTRACT_R03_15_v1.json").read_text())["fixtures"]
F6 = CB.FIXTURE_HTML.encode(); K11 = CB.FIXTURE_K11_HTML.encode()


def chk(raw, t, r, c, req, emap=None, **kw):
    return CB.check(CB.draft(CB.propose(raw, t, r, c), entity_map=emap or {}), req, raw, **kw)


class K11Context(unittest.TestCase):
    def test_subsidiary_usd_duration_cannot_validate_parent_cad_instant(self):
        e = C["K11"]["expected"]
        r1 = chk(F6, 0, 1, 1, {"entity": {"name": "Parent A", "consolidation": "CONSOLIDATED"}, "currency": "CAD", "period": {"type": "POINT", "end": "2026-09-30"}}, {"zz:SubsidiaryBMember": "Subsidiary B"})
        self.assertEqual(r1["state"], "CONFLICT"); self.assertEqual(r1["fields"]["currency"]["state"], "CONFLICT"); self.assertEqual(r1["fields"]["entity"]["state"], "CONFLICT")
        r2 = chk(F6, 1, 1, 1, {"period": {"type": "POINT", "end": "2026-09-30"}})                     # a nine-month duration vs an instant with the same end date
        self.assertEqual(r2["fields"]["period"]["state"], "CONFLICT"); self.assertFalse(e["validates"])

    def test_missing_mapping_is_not_checked(self):
        r = chk(F6, 0, 2, 1, {"entity": {"name": "Parent A", "consolidation": "CONSOLIDATED"}})
        self.assertEqual(r["fields"]["entity"]["state"], "MAPPING_REQUIRED"); self.assertIn("ENTITY_NOT_CHECKED", r["gaps"]); self.assertEqual(C["K11"]["expected"]["missing_entity_mapping"], "NOT_CHECKED")

    def test_principal_plus_interest_is_not_principal_only(self):
        r = chk(K11, 1, 1, 1, {"measure": "PRINCIPAL_ONLY"}); self.assertEqual(r["fields"]["measure"]["state"], "CONFLICT")
        ok = chk(K11, 2, 1, 3, {"measure": "PRINCIPAL_ONLY"}); self.assertEqual(ok["fields"]["measure"]["state"], "SUPPORTED")       # no false contradiction

    def test_52_53_week_period(self):
        bad = chk(K11, 0, 1, 1, {"period": {"type": "DURATION", "start": "2026-01-01", "end": "2026-12-31"}})
        self.assertEqual(bad["fields"]["period"]["state"], "CONFLICT")                                  # a stated Saturday is not 31 December
        good = chk(K11, 0, 1, 1, {"period": {"type": "DURATION", "start": "2025-12-28", "end": "2026-12-26"}})
        self.assertEqual(good["fields"]["period"]["state"], "SUPPORTED")
        self.assertFalse(C["K11"]["expected"]["fiscal_period_ending_stated_saturday_becomes_dec_31"])

    def test_as_of_is_not_the_maturity_bucket(self):
        r = chk(K11, 2, 1, 3, {"period": {"type": "POINT", "end": "2027-12-31"}, "payment_bucket": "Thereafter"})
        self.assertEqual(r["fields"]["period"]["state"], "CONFLICT"); self.assertEqual(r["fields"]["payment_bucket"]["state"], "SUPPORTED")
        r2 = chk(K11, 1, 1, 1, {"period": {"type": "POINT", "end": "2026-12-26"}, "payment_bucket": "2027"})
        self.assertEqual((r2["fields"]["period"]["state"], r2["fields"]["payment_bucket"]["state"]), ("NOT_CHECKED", "SUPPORTED"))   # the lead-in date matches; point vs period is not stated, so not claimed
        r3 = chk(K11, 1, 1, 1, {"payment_bucket": "2028"}); self.assertEqual(r3["fields"]["payment_bucket"]["state"], "CONFLICT")

    def test_untagged_dash_with_matching_total_is_not_zero(self):
        p = CB.propose(F6, 4, 2, 1); self.assertEqual(p["value"]["state"], "DASH_NO_VALUE")
        r = CB.check(CB.draft(p), {"period": {"type": "POINT", "end": "2026-09-30"}}, F6, cite_value="0", cite_unit="USD_million", quote="Leases")
        self.assertNotEqual((r.get("quantity") or {}).get("state"), "COMPATIBLE"); self.assertFalse(C["K11"]["expected"]["untagged_dash_with_matching_row_total_is_zero"])


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root)


class AssociationStale(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Desk(self.tmp.name); R.mark_isolated(self.d.root, "test"); self.st = R.ResearchStore(self.d.root)
        pr = CB.propose(F6, 0, 2, 1)
        self.prop = {"state": "PROPOSED", "question": {"tid": "ZZ-T1", "version": 1}, "citation": {"fact_id": "fact:ZZ:cash", "sha256": pr["locator"]["doc_sha256"], "value": "10", "unit": "USD_million", "quote": "Parent A cash"}, "proposal": pr, "dei_mapping": {}}
        self.patch = mock.patch.object(CX, "_raw", lambda desk, sha, budget=None: F6); self.patch.start(); self.patch_open = mock.patch.object(CX, "_open", lambda desk, sha, budget=None: (F6, "VERIFIED")); self.patch_open.start(); self.addCleanup(self.patch_open.stop)   # R03-17a: check() reads through _open

    def tearDown(self):
        self.patch.stop(); self.tmp.cleanup()

    def test_save_reopen_stale_and_dependents(self):
        req = {"currency": "USD", "period": {"type": "POINT", "end": "2026-09-30"}}
        cc = CX.save(self.d, CX.draft(self.prop, req, use_source_mapping=False))
        res = CX.check(self.d, self.st.get(cc["id"])); self.assertEqual(res["state"], "PARTLY_CHECKED" if res["not_checked"] else "SUPPORTED")
        self.assertEqual(res["field_origins"]["currency"], "CELL_TAG"); self.assertEqual(res["request_origin"], "USER_ASSUMPTION")
        plan = F.fixture("K03"); plan["obligations"][0]["context_ref"] = {"id": cc["id"], "rev": cc["revision"], "recorded_state": res["state"]}
        prec = F.save(self.d, plan, F.preview(plan)["token"])
        other = F.save(self.d, F.fixture("K01"), F.preview(F.fixture("K01"))["token"])
        self.assertEqual([x["state"] for x in CX.dependents(self.d, cc)], ["CURRENT"])
        # the binding is revised: the association becomes STALE and exactly its recorded dependent is stale
        b = self.st.get(cc["body"]["binding"]["id"]); nb = copy.deepcopy(b["body"]); nb["assumptions"] = {"note": "revised"}
        self.st.save("CONTEXT_BINDING", nb, parent=b, name=b["name"])
        res2 = CX.check(self.d, self.st.get(cc["id"])); self.assertEqual(res2["state"], "STALE"); self.assertIn("CONTEXT_STALE", res2["gaps"])
        deps = CX.dependents(self.d, cc); self.assertEqual([(x["id"], x["state"]) for x in deps], [(prec["id"], "STALE")]); self.assertNotIn(other["id"], [x["id"] for x in deps])
        states = CX.plan_context_states(self.d, plan); r_ = F.run(plan, context_states=states)
        self.assertEqual(r_["claim"]["state"], "NOT_SHOWN"); self.assertTrue(any(x.startswith("SOURCE_CONTEXT_STALE") for x in r_["claim"]["reasons"]))
        self.assertEqual(F.run(plan)["claim"]["state"], "LISTED_OBLIGATIONS_COVERED")                 # the old favourable state never survives where the context is read
        # a revised association (incompatible request) replaces the old one; the old version still replays as it was
        cc2 = CX.save(self.d, CX.draft(self.prop, {"currency": "CAD"}, use_source_mapping=False), parent=self.st.get(cc["id"]))
        self.assertEqual(CX.check(self.d, self.st.get(cc2["id"], 2))["state_if_current"], "CONFLICT")
        self.assertEqual(CX.check(self.d, self.st.get(cc["id"], 1))["state"], "STALE")

    def test_abstentions(self):
        p = dict(self.prop, state="NO_DOCUMENT")
        with self.assertRaises(Exception):
            CX.draft(p, {}, use_source_mapping=False)
        self.assertEqual(CX.dei_mapping(F6), {})                                                         # no cover tags: no mapping inferred

    def test_real_desk_refuses_save(self):
        t2 = tempfile.TemporaryDirectory(); d2 = Desk(t2.name)
        with self.assertRaises(Exception) as cm:
            CX.save(d2, CX.draft(self.prop, {}, use_source_mapping=False))
        self.assertEqual(getattr(cm.exception, "code", ""), "NOT_AN_ISOLATED_WORKSPACE"); t2.cleanup()


if __name__ == "__main__":
    unittest.main()
