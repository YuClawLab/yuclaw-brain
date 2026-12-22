"""R03-19 W04 (A15.04): the ACTUAL archived bytes of a cited source are changed, deleted or made unreadable, then restored, and
the funding, plan-list, brief, evidence, package and workbook-return callers are checked. Current support must be withdrawn
(typed reason), historical replay must still reproduce, and restoring the original bytes restores support. Found and fixed here:
the plan list claimed coverage from recorded states; the evidence route crashed on unreadable bytes; the workbook-return
preview claimed coverage and a save after the bytes changed was accepted."""
import io
import json
import os
import pathlib
import tempfile
import unittest

from v9.delta import citectx as CX, desk as K, evidence as EV, fplan as F, funding_view as FV, ppackage as PP, practice as PR, rproject as P, srcindex as SI, wbfund as WB
from v9.delta.contracts import DeltaRefusal

ROOT_UID0 = hasattr(os, "geteuid") and os.geteuid() == 0


class Integrity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); o = PR.init(pathlib.Path(self.tmp.name) / "w", f15_whole_units=True); self.d = K.Desk(o["desk"])
        f = PR.seed_f15(self.d, o["root"], with_question=True, whole_units=True); self.f = f; self.Q = f["Q"]; self.pid = f["project"]; cc = {}
        for k in ("due", "fee"):
            p = CX.propose(self.d, self.Q["question"]["tid"], 1, self.Q["facts"][k]); cc[k] = CX.save(self.d, CX.draft(p, {"currency": "USD"}, use_source_mapping=False), project=self.pid)
        self.cc = cc; self.q = self.form("30")
        plan = FV.bind_contexts(self.d, FV.plan_from_form(self.q, "en")); self.pq = F.save(self.d, plan, F.preview(plan)["token"], project=self.pid)
        self.digest = F.run(F.plan_body(self.pq))["result_digest"]
        idx = SI.load(self.d.root); self.src = pathlib.Path(o["root"]) / idx["documents"][f["documents"]["s0"]]["paths"][0]; self.orig = self.src.read_bytes()

    def tearDown(self):
        if self.src.exists():
            os.chmod(self.src, 0o644)
        self.tmp.cleanup()

    def form(self, due, lang="en", label="PQ"):
        q = {"pid": [self.pid], "fp_label": [label], "fp_unit": ["USD"], "fp_entity": ["ZZ Fixture Co"], "fp_share_unit": ["shares"], "fp_opening_shares": ["1000"], "fp_asof": ["2027-01-01"],
             "fp_horizon": ["2027-02-28"], "fp_next_none": ["1"], "fp_pl_1_key": ["ops"], "fp_pl_1_amount": ["40"], "fp_pl_1_uses": ["ANY"]}
        for n, (oid, amt, k) in enumerate((("DUE", due, "due"), ("FEE", "4", "fee")), 1):
            q |= {f"fp_ob_{n}_id": [oid], f"fp_ob_{n}_date": ["2027-01-03"], f"fp_ob_{n}_amount": [amt], f"fp_ob_{n}_use": ["debt"], f"fp_ob_{n}_ctx": [f'{self.cc[k]["id"]}@1'], f"fp_ob_{n}_ctxsrc": ["1"]}
        return q

    def observe(self):
        q = {"pid": [self.pid], "plan": [self.pq["id"]]}
        js = json.loads(FV.funding_json(self.d, q)[0])
        listing = FV.v_funding(self.d, "en", {"pid": [self.pid]}, "x").decode()
        row = next(r_ for r_ in listing.split("<tr>") if f'plan={self.pq["id"]}' in r_)
        brief = FV.v_funding(self.d, "en", q | {"rev": ["1"], "fpm": ["brief"]}, "x").decode()
        ev = {d_["citation"]["fact_id"]: [x["state"] for x in d_.get("context_check") or []] for r_ in EV.completeness(self.d, self.Q["question"]["tid"], 1)["inputs"] for d_ in r_["citations"]}
        pk = PP.verify3(PP.export3(self.d, P.get(self.d, self.pid)))
        return {"claim": js["result"]["claim"]["state"], "reasons": [x for x in js["result"]["claim"].get("reasons", []) if x.startswith("SOURCE_CONTEXT")], "list_covered": "listed obligations covered" in row,
                "brief": brief, "evidence": ev, "package": pk["arithmetic"]["state"], "replay": F.replay(self.d, self.pq, self.digest)["status"]}

    def check_withdrawn(self, word, code):
        o = self.observe()
        self.assertEqual(o["claim"], "NOT_SHOWN"); self.assertEqual(sorted(o["reasons"]), [f"SOURCE_CONTEXT_DOCUMENT_{word}:DUE", f"SOURCE_CONTEXT_DOCUMENT_{word}:FEE"])
        self.assertFalse(o["list_covered"]); self.assertIn(f"DOCUMENT_{word}", o["brief"]); self.assertNotIn("listed obligations covered through", o["brief"])
        self.assertTrue(all(v == [code] for v in o["evidence"].values()), o["evidence"])
        self.assertEqual((o["package"], o["replay"]), ("REPRODUCED", "REPRODUCED"))            # history still reproduces

    def test_changed_deleted_unreadable_then_restored(self):
        base = self.observe(); self.assertEqual((base["claim"], base["list_covered"]), ("LISTED_OBLIGATIONS_COVERED", True))
        self.src.write_bytes(self.orig.replace(b"30", b"31")); self.check_withdrawn("CHANGED", "SOURCE_CHANGED")
        self.src.unlink(); self.check_withdrawn("MISSING", "SOURCE_MISSING")
        if not ROOT_UID0:
            self.src.write_bytes(self.orig); os.chmod(self.src, 0); self.check_withdrawn("UNREADABLE", "SOURCE_UNREADABLE"); os.chmod(self.src, 0o644)
        self.src.write_bytes(self.orig)
        again = self.observe(); self.assertEqual((again["claim"], again["list_covered"], again["replay"]), ("LISTED_OBLIGATIONS_COVERED", True, "REPRODUCED"))

    def test_plan_preview_then_source_change_is_stale_and_restore_saves(self):
        q = self.form("30", label="PQ2"); plan = FV.bind_contexts(self.d, FV.plan_from_form(q, "en")); tok = F.preview(plan)["token"]
        self.src.write_bytes(self.orig.replace(b"30", b"31"))
        with self.assertRaises(DeltaRefusal) as cm:
            F.save(self.d, FV.bind_contexts(self.d, FV.plan_from_form(q, "en")), tok, project=self.pid)
        self.assertEqual(cm.exception.code, "FPLAN_STALE_PREVIEW")
        self.src.write_bytes(self.orig)
        self.assertEqual(F.save(self.d, FV.bind_contexts(self.d, FV.plan_from_form(q, "en")), tok, project=self.pid)["revision"], 1)

    def test_workbook_return_preview_states_current_support_and_a_change_makes_it_stale(self):
        from openpyxl import load_workbook
        fold = pathlib.Path(self.tmp.name) / "x"; ex = WB.export(self.d, self.pq, project=self.pid, editable=["ops"], lang="en", folder=fold)
        data = (fold / ex["body"]["file"]).read_bytes(); sh, a = ex["body"]["allowlist"][0]["cell"].split("!")
        wb = load_workbook(io.BytesIO(data)); wb[sh][a] = 42; b = io.BytesIO(); wb.save(b); ret = b.getvalue()
        self.src.write_bytes(self.orig.replace(b"30", b"31"))
        ins = WB.inspect(self.d, ret, "r.xlsx", project=self.pid)
        self.assertEqual((ins["state"], ins["result"]["new"]["claim"]), ("PREVIEW", "NOT_SHOWN")); self.assertEqual({c["state"] for c in ins["source_contexts"]}, {"SOURCE_CHANGED"})
        self.src.write_bytes(self.orig)
        ins = WB.inspect(self.d, ret, "r.xlsx", project=self.pid); self.assertEqual(ins["result"]["new"]["claim"], "LISTED_OBLIGATIONS_COVERED"); self.assertEqual(ins["result"]["new"]["end_cash"], "8")
        self.src.write_bytes(self.orig.replace(b"30", b"31"))                                   # preview, then the bytes change
        with self.assertRaises(DeltaRefusal) as cm:
            WB.save(self.d, ins, ins["preview_id"], project=self.pid, data=ret)
        self.assertEqual(cm.exception.code, "WB_STALE")
        self.src.write_bytes(self.orig)                                                         # restore the original: the same preview saves
        self.assertEqual(WB.save(self.d, ins, ins["preview_id"], project=self.pid, data=ret)["child"]["revision"], 1)


class TypedNumberAndDisplayBoundaries(unittest.TestCase):
    BAD = ("3​0", "‮03", "3⁠0", "‏30", "３０", "30﻿", "3­0")

    def test_invisible_or_reordering_characters_in_a_typed_amount_are_refused(self):
        for lang in ("en", "fr"):
            for v in self.BAD:
                with self.assertRaises(DeltaRefusal, msg=(lang, ascii(v))):
                    F.parse_amount(v, lang)
                q = {"pid": ["PJ-1"], "fp_unit": ["USD"], "fp_entity": ["E"], "fp_asof": ["2027-01-01"], "fp_ob_1_id": ["DUE"], "fp_ob_1_date": ["2027-01-03"], "fp_ob_1_amount": [v]}
                with self.assertRaises(DeltaRefusal, msg=(lang, ascii(v))):
                    FV.plan_from_form(q, lang)
        for v in ("3​0", "‮03"):
            with self.assertRaises(DeltaRefusal):
                F._num(v, "x")

    def test_a_label_with_markup_and_bidi_controls_is_escaped_on_display(self):
        with tempfile.TemporaryDirectory() as td:
            from v9.delta import research as R
            d = type("D", (), {"root": pathlib.Path(td), "meta": {}})(); R.mark_isolated(d.root, "test")
            pj = P.create(d, name="x", question="q"); p = F.fixture("K01"); p["label"] = "<script>alert(1)</script>‮evil"
            F.save(d, p, F.preview(p)["token"], project=pj["id"])
            page = FV.v_funding(d, "en", {"pid": [pj["id"]]}, "x").decode()
            self.assertNotIn("<script>alert(1)</script>", page); self.assertIn("&lt;script&gt;", page)


if __name__ == "__main__":
    unittest.main()
