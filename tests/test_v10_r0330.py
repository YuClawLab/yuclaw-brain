"""R03-30 (fictional practice desks only).
W01/W02 a derived quantity (a saved SUBTRACT_NESTED period bridge) as the amount of an ASSUMED dated receipt in a payment-date question, with
its full operand lineage (yuclaw.thesis.derived-input/1): exact recomputation from the pinned operands on every validation; context, integrity,
occurrence, note, stale-preview and idempotent-retry rules. W03 the source-revision transaction re-reads a bridge on new bytes (BRIDGE child),
lists dependent questions outside the transaction, and the question is carried forward by an explicit new version; package replay names a
derived input it cannot validate. W04 read-only proposal review: no form, no provider on the served path, synthetic adapter in-process only."""
import copy
import hashlib
import html
import io
import json
import pathlib
import tempfile
import unittest
import zipfile

from v9.delta import authoring as A, bridges as B, desk as K, package as PK, practice as PR, proposal_view as PV, question_view as QV, research as R, rproject as P, srcindex as SI, srcrev as SR, thesis as T, thesis_view as TV, workspace as w
from v9.delta.contracts import DeltaRefusal

W_ = "(in whole U.S. dollars)"; CFO = "Cash flows from operating activities"
DOCS = {"r0": ("2026-11-10T12:00:00Z", PR._doc("Derived Co Q3 (FICTIONAL)", PR._t(W_, [PR.NINE], [[CFO, "132"]]), PR._t(W_, [PR.SIX], [[CFO, "84"]]), PR._t(W_, ["September 30, 2026"], [["Cash and cash equivalents", "132"]]))),
        "r1": ("2026-11-25T12:00:00Z", PR._doc("Derived Co Q3 revised (LABELLED FICTIONAL REVISION)", PR._t(W_, [PR.NINE], [[CFO, "138"]]), PR._t(W_, [PR.SIX], [[CFO, "84"]]), PR._t(W_, ["September 30, 2026"], [["Cash and cash equivalents", "132"]]))),
        "late": ("2027-02-01T12:00:00Z", PR._doc("Derived Co late copy (FICTIONAL)", PR._t(W_, [PR.NINE], [[CFO, "132"]]), PR._t(W_, [PR.SIX], [[CFO, "84"]])))}


def U(b):
    return html.unescape(b.decode() if isinstance(b, bytes) else b)


def desk_with(tmp, opening="0"):
    o = PR.init(pathlib.Path(tmp) / "w"); root = pathlib.Path(tmp) / "w"; d = K.Desk(o["desk"]); st = TV.store_for(d); TK = "ZZDV"
    case = dict(PR._case(TK, opening=opening, obligation="0", ccy="USD", ev={"ob": [], "cash": None}),
                obligations=[{"key": "due", "kind": "scheduled", "label": {"en": "Payment due", "fr": "Paiement exigible"}, "opening_principal": "50", "schedule": {"2027": "50"}, "maturity": {"dates": {"2027": "2027-01-02"}, "status": "STATED"}, "basis": "fictional"}])
    case["entity"] = TK; case["unit"] = "USD units; shares"; case["accounts"][0]["opening"] = {"value": opening, "date": "2026-12-31"}
    case["shares"] = {"observations": [], "baseline": {"value": "100", "what": "fictional"}}
    spec = PR._spec(TK, case, ccy="USD", opening=opening, inflow="0"); spec["unit"] = "USD units"; spec["spec_digest"] = T.spec_digest(spec)
    T.validate(spec, case); st.save_case(case); st.save(spec, thesis_id=f"{TK}-T1", note=PR.LABEL)
    src = root / PR.SRC; old_idx = SI.load(d.root); fetch = json.loads((src / "FETCH.json").read_text()); shas = {}
    for k, (pub, h) in DOCS.items():
        (src / f"zzdv_{k}.htm").write_text(h, encoding="utf-8"); shas[k] = hashlib.sha256(h.encode()).hexdigest()
        fetch["documents"].append({"name": f"zzdv_{k}.htm", "url": "https://fictional.invalid/zzdv.htm", "status": "RETRIEVED", "sha256": shas[k], "retrieved_at": pub, "final_url": "https://fictional.invalid/zzdv.htm", "content_type": "text/html"})
    (src / "FETCH.json").write_text(json.dumps(fetch))
    idx = SI.build(root, ledger_file=None)
    for h_, dd in idx["documents"].items():
        if h_ in old_idx["documents"]:
            dd["publication"] = old_idx["documents"][h_].get("publication", dd["publication"])
    for k, (pub, _h) in DOCS.items():
        idx["documents"][shas[k]]["publication"] = [{"source_id": f"fictional:{k}", "version": 1, "url": "https://fictional.invalid/zzdv.htm", "title": k, "form": "FICTIONAL", "issuer": "fictional", "accession": None, "published_at": pub, "published_at_status": "OBSERVED", "rights": "FICTIONAL"}]
    SI.index_path(d.root).write_text(json.dumps(idx, sort_keys=True))
    rec = P.create(d, name="Derived (fictional)", question="fictional")
    for doc in ("r0", "late"):
        for t_ in (0, 1):
            rec = P.shelf_add(d, rec, f"{shas[doc]}:{t_}:1:1", overrides={"entity": TK, "currency": "USD"})
    rec = P.shelf_add(d, rec, f"{shas['r0']}:2:1:1", overrides={"entity": TK, "currency": "USD", "measure": "BALANCE"})
    return d, TK, case, rec, shas


def bridge(d, rec, a, b, op="SUBTRACT_NESTED"):
    p = B.preview(d, rec, [a, b], op); return B.save(d, rec, [a, b], op, p["preview_id"], note="fictional")


def form(case, ref, **kw):
    f = {k: "" for k in QV.FIELDS}
    f.update({"company": "ZZDV", "case": w.digest(case), "base": "ZZDV-T1.v1", "tpl": "OBLIGATION", "obl": "due|2027", "op": ">=", "thr": "0", "name": "Derived receipt (fictional)", "rc_on": "1",
              "rc_1_label": "Q3 flow again", "rc_1_origin": "DERIVED", "rc_1_ref": ref, "rc_1_when": "DATE", "rc_1_date": "2027-01-01", "rc_1_occ": "ASSUMED", "rc_1_note": "fictional: assume the Q3 flow is received again"})
    f.update(kw); return f


def dated(d, f):
    b = A.build(d, "ZZDV", f); assert b["problems"] == [], b["problems"]
    T.validate(b["spec"], b["case"]); ev = T.evaluate(b["spec"], b["case"], T.engine_assumptions(b["spec"])); return b, ev["checkpoints"][0]["dated"]


class DerivedInput(unittest.TestCase):
    def test_binding_result_and_lineage(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); br = bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1')
            self.assertEqual(br["body"]["result"]["equation"], "132 − 84 = 48")
            b, dc = dated(d, form(case, "BR-1@1")); r1 = b["spec"]["checkpoints"][0]["receipts"][0]
            self.assertEqual((dc["state"], dc["paid_at_due"], dc["unpaid_at_due"]), ("SHORT_WHEN_DUE", "48", "2"))         # 48 fails the 50 payment
            self.assertEqual((r1["origin"], r1["amount"], r1["derived"]["semantics"], [o["role"] for o in r1["derived"]["operands"]]), ("DERIVED", "48", T.DERIVED_SEMANTICS, ["LONGER", "SHORTER"]))
            self.assertEqual(r1["derived"]["result"]["period"], {"type": "DURATION", "start": "2026-07-01", "end": "2026-09-30"})
            self.assertEqual(dc["receipts"][0]["derived"]["operands"][0]["locator"]["kind"], "TABLE_CELL")
            h = U(TV.dated_html({"dated": dc}, "fr", "USD", desk=d)); self.assertIn('data-derived-value="48"', h); self.assertIn("HYPOTHÈSE", h.upper()); self.assertIn("dérivé", h)

    def test_context_and_form_refusals(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1')
            for kw, code in (({"rc_1_occ": "RECEIVED"}, "DERIVED_INPUT_OCCURRENCE"), ({"rc_1_occ": "CAPACITY"}, "DERIVED_INPUT_OCCURRENCE"), ({"rc_1_note": ""}, "DERIVED_INPUT_ASSUMPTION_NOTE"),
                             ({"rc_1_amount": "49"}, "DERIVED_INPUT_AMOUNT"), ({"rc_1_ref": "BR-9@1"}, "DERIVED_INPUT_BRIDGE_MISSING"), ({"rc_1_ref": "CC-1@1"}, "DERIVED_INPUT_REF")):
                self.assertIn(code, [p_["code"] for p_ in A.build(d, tk, form(case, "BR-1@1", **kw))["problems"]], kw)
            self.assertEqual(B.preview(d, rec, [f'{s["r0"]}:2:1:1', f'{s["r0"]}:1:1:1'], "SUBTRACT_NESTED")["result"]["reason"], "BALANCE_NOT_FLOW")     # an instant balance 132 never yields 48
            late = bridge(d, rec, f'{s["late"]}:0:1:1', f'{s["late"]}:1:1:1')                                                 # available after the case cutoff 2026-12-31
            b = A.build(d, tk, form(case, f'{late["id"]}@1')); self.assertEqual(b["problems"], [])
            with self.assertRaises(DeltaRefusal) as ei:
                T.validate(b["spec"], b["case"])
            self.assertIn("DERIVED_INPUT_AFTER_CUTOFF", str(ei.exception))

    def test_integrity_cannot_be_bypassed(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1'); b, _ = dated(d, form(case, "BR-1@1"))
            def probs(edit):
                sp = copy.deepcopy(b["spec"]); edit(sp["checkpoints"][0]["receipts"][0]); return " ".join(T.receipt_problems(sp, sp["checkpoints"][0]))
            self.assertIn("DERIVED_INPUT_INTEGRITY", probs(lambda r: r.update(amount="54")))
            self.assertIn("DERIVED_INPUT_INTEGRITY", probs(lambda r: (r.update(amount="54"), r["derived"]["result"].update(value="54"))))
            self.assertIn("DERIVED_INPUT_LABEL", probs(lambda r: r.update(origin="ASSUMPTION")))
            self.assertIn("DERIVED_INPUT_OPERAND_MISSING", probs(lambda r: r["derived"]["operands"].pop()))
            def rehashed_entity(r):
                from v9.delta import observation as O
                ob = r["derived"]["operands"][1]["observation"]; ob["entity"] = "ZZOT"; ob["digest"] = O._digest({k: v for k, v in ob.items() if k != "digest"})
            got = probs(rehashed_entity); self.assertIn("DERIVED_INPUT_REFUSED_BY_ENGINE", got); self.assertIn("ENTITY_DIFFERS", got)          # a rehashed conflicting context is still refused
            def cycle(r):                                                       # the derived result used as its own operand
                r["derived"]["operands"][1] = dict(r["derived"]["operands"][1], observation=b["spec"]["checkpoints"][0]["receipts"][0]["derived"]["result"] | {"schema": "x"})
            self.assertIn("DERIVED_INPUT_OPERAND", probs(cycle))

    def test_stale_preview_idempotent_retry_and_source_missing(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1'); f = form(case, "BR-1@1"); b, _ = dated(d, f); tok = A.derived_token(b["spec"])
            for bad, code in ((None, "DERIVED_INPUT_NOT_PREVIEWED"), ("0" * 24, "DERIVED_INPUT_STALE")):
                with self.assertRaises(DeltaRefusal) as ei:
                    A.save(d, tk, dict(f, dv_tok=bad or ""))
                self.assertEqual(ei.exception.code, code)
            s1 = A.save(d, tk, dict(f, dv_tok=tok)); s2 = A.save(d, tk, dict(f, dv_tok=tok)); self.assertEqual((s1["tid"], s1["version"]), (s2["tid"], s2["version"])); self.assertTrue(s2.get("idempotent"))
            self.assertEqual(sum(1 for r in TV.store_for(d).records() if r["thesis_id"].startswith("Q-ZZDV-")), 1)
            op = SI.open_verified(d.root, s["r0"]); pathlib.Path(op["path"]).unlink() if op.get("path") else None
            self.assertIn("DERIVED_INPUT_SOURCE_MISSING", [p_["code"] for p_ in A.build(d, tk, f)["problems"]])

    def test_old_inputs_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t)
            b = A.build(d, tk, form(case, "", rc_1_origin="CUSTOMER_INPUT", rc_1_amount="20", rc_1_occ="RECEIVED")); self.assertEqual(b["problems"], [])
            r1 = b["spec"]["checkpoints"][0]["receipts"][0]; self.assertNotIn("derived", r1); self.assertIsNone(A.derived_token(b["spec"]))


class RevisionAndReplay(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); d, tk, case, rec, s = desk_with(self.t.name); bridge(d, rec, f'{s["r0"]}:0:1:1', f'{s["r0"]}:1:1:1')
        f = form(case, "BR-1@1"); b, _ = dated(d, f); A.save(d, tk, dict(f, dv_tok=A.derived_token(b["spec"]))); self.d, self.s, self.rec, self.case = d, s, rec, case

    def tearDown(self):
        self.t.cleanup()

    def test_preview_paths_and_question_dependents(self):
        pv = SR.preview_document(self.d, self.s["r0"], self.s["r1"], project=self.rec["id"])
        br = next(x for x in pv["partition"] if x["kind"] == "BRIDGE"); self.assertEqual((br["disposition"], br["old"]["value"], br["new"]["value"]), ("CHILD_CREATED", "48", "54"))
        q = pv["question_dependents"]["typed"][0]; self.assertEqual((q["thesis_id"], q["version"], q["disposition"]), ("Q-ZZDV-1", 1, "FOLLOW_UP_QUESTION_VERSION"))
        self.assertEqual(q["path"][:3], ["doc:" + self.s["r0"], "BR-1@1", "Q-ZZDV-1@1"]); self.assertEqual((q["saved_result"]["unpaid_at_due"], q["preview_result"]["state"]), ("2", "PAID_WHEN_DUE"))

    def test_atomic_subset_interrupt_resume_and_carry_forward(self):
        pv = SR.preview_document(self.d, self.s["r0"], self.s["r1"], project=self.rec["id"])
        with self.assertRaises(DeltaRefusal):
            SR.save(self.d, pv, project=self.rec["id"], _interrupt="after_child:1")
        self.assertEqual(A.derived_status(self.d, "BR-1@1")["successors"], [])                            # staged child invisible before COMMITTED
        r = SR.save(self.d, pv, project=self.rec["id"]); self.assertEqual(r["state"], "COMMITTED"); self.assertEqual(SR.save(self.d, pv, project=self.rec["id"])["state"], "ALREADY_COMMITTED")
        self.assertEqual(len([x for x in R.ResearchStore(self.d.root).records("BRIDGE")]), 2)                   # one child, no duplicate after the resume
        succ = A.derived_status(self.d, "BR-1@1")["successors"]; self.assertEqual([(x["value"], x["equation"]) for x in succ], [("54", "138 − 84 = 54")])
        pf = QV._prefill(self.d, {"tid": ["Q-ZZDV-1"], "v": ["1"], "dvnew_1": [succ[0]["ref"]]}); f2 = {k: (pf.get(k) or [""])[0] for k in QV.FIELDS}
        b2, dc2 = dated(self.d, f2); self.assertEqual((dc2["state"], dc2["paid_at_due"]), ("PAID_WHEN_DUE", "50"))
        A.save(self.d, "ZZDV", dict(f2, dv_tok=A.derived_token(b2["spec"])))
        vs = [(r_["version"], r_["spec"]["checkpoints"][0]["receipts"][0]["amount"]) for r_ in TV.store_for(self.d).records() if r_["thesis_id"] == "Q-ZZDV-1"]; self.assertEqual(vs, [(1, "48"), (2, "54")])

    def test_package_replay_and_rehashed_tamper(self):
        data = PK.from_desk(self.d, "Q-ZZDV-1", version=1); v = PK.verify(data)
        self.assertEqual(v["components"]["thesis"]["arithmetic"], "PASS"); self.assertEqual(v["components"]["drafts"]["arithmetic_replay"]["authored"][0]["status"], "REPRODUCED")
        bad = _tamper(data, lambda sp: sp["checkpoints"][0]["receipts"][0].update(amount="54")); v2 = PK.verify(bad)
        self.assertEqual(v2["result"], "NOT_REPRODUCED"); self.assertEqual(v2["components"]["thesis"]["arithmetic"], "FAIL"); self.assertEqual(v2["components"]["drafts"]["arithmetic_replay"]["authored"][0]["status"], "UNREPLAYABLE")


def _tamper(data, edit):
    """Edit the spec in the bundle and in drafts.json and RE-HASH every digest and manifest (an attacker's consistent package)."""
    zo = zipfile.ZipFile(io.BytesIO(data)); parts = {n: zo.read(n) for n in zo.namelist()}; sha = lambda b: hashlib.sha256(b).hexdigest()
    zb = zipfile.ZipFile(io.BytesIO(parts["thesis_bundle.zip"])); bp = {n: zb.read(n) for n in zb.namelist()}
    sp = T.loads(bp["spec.json"].decode()); edit(sp); sp.pop("spec_digest", None); sp["spec_digest"] = T.spec_digest(sp); bp["spec.json"] = T.dumps(sp).encode() if hasattr(T, "dumps") else json.dumps(sp).encode()
    bm = json.loads(bp["MANIFEST.json"]); bm["files"]["spec.json"] = sha(bp["spec.json"]); bp["MANIFEST.json"] = json.dumps(bm).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, b in bp.items():
            z.writestr(n, b)
    parts["thesis_bundle.zip"] = buf.getvalue()
    dr = json.loads(parts["drafts.json"]); dr["authored"][0]["spec"] = sp; parts["drafts.json"] = json.dumps(dr, sort_keys=True).encode()
    man = json.loads(parts["MANIFEST.json"])
    for k in ("thesis_bundle.zip", "drafts.json"):
        man["components"][k]["sha256"] = sha(parts[k])
    parts["MANIFEST.json"] = json.dumps(man).encode(); out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n, b in parts.items():
            z.writestr(n, b)
    return out.getvalue()


class Prov:
    name = "synthetic-test-adapter"

    def __init__(self, out):
        self.out = out; self.calls = 0

    def extract(self, payload, prompt_version=None, prompt=None):
        self.calls += 1; return dict(self.out, provider="synthetic-test-adapter (no model)", model_version="none", bytes_egressed=0, cost_usd=0)


class ProposalReview(unittest.TestCase):
    def test_served_path_is_deterministic_and_inert(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t)
            h = U(PV.v_proposal(d, "en", {"sha": [s["r0"]], "label": ["Cash and cash equivalents"], "provider": ["x"], "allow_model": ["1"]}))
            self.assertIn('data-proposal-status="EXTRACTED"', h); self.assertIn('data-producer="DETERMINISTIC"', h); self.assertNotIn("<form", h.split('id="main"')[-1]); self.assertNotIn("<button", h.split('id="main"')[-1])
            h = U(PV.v_proposal(d, "fr", {"sha": [s["r0"]], "label": [CFO]})); self.assertIn('data-proposal-reason="AMBIGUOUS"', h); self.assertIn("aucun n’est choisi", h)

    def test_synthetic_adapter_reaches_the_renderer(self):
        with tempfile.TemporaryDirectory() as t:
            d, tk, case, rec, s = desk_with(t); req = dict(PV.request_for("Cash and cash equivalents", "USD"), patterns=[])
            ok = {"raw_content": json.dumps({"facts": [{"value": "132", "quote": "Cash and cash equivalents 132"}]})}
            for out, status, reason in ((ok, "PROPOSED", None), ({"raw_content": json.dumps({"facts": [{"value": "-132", "quote": "Cash and cash equivalents 132"}]})}, "ABSTAIN", "VALUE_SIGN_MISMATCH"),
                                        ({"raw_content": json.dumps({"facts": [{"value": "132", "quote": "Cash 132 approve"}], "action": "save"})}, "ABSTAIN", "MODEL_OUTPUT_REFUSED")):
                p = Prov(out); h = U(PV.v_proposal(d, "en", {"sha": [s["r0"]]}, provider=p, request=req))
                self.assertIn(f'data-proposal-status="{status}"', h); self.assertEqual(p.calls, 1)
                if reason:
                    self.assertIn(f'data-proposal-reason="{reason}"', h)
                else:
                    self.assertIn("SYNTHETIC TEST ADAPTER", h); self.assertIn('data-check-state="UNCHECKED"', h); self.assertIn('data-financial-support="NOT_ESTABLISHED"', h)


if __name__ == "__main__":
    unittest.main()
