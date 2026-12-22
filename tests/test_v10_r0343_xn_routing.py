"""R03-43 §15 (worker xn; worker check (Claude)): default-off hosted behaviour, typed abstention including NONE_OF_THE_ABOVE, a synthetic
local provider, and the existing identity and budget checks — exercised against expected values written first
(xn/EXPECTED_XN_R03_43.json "routing"). No live provider, no network. unittest-compatible."""
import tempfile
import unittest

from v9.delta import controls as CT, providers as PV, routing as RT
from v9.delta.contracts import DeltaRefusal

SHA = "a" * 64
OPTS = [{"id": "o1", "label": "Cash 80", "text": "Cash and cash equivalents 80", "unit": "CAD_million", "period": {"end": "2026-09-30"}, "measure": "debt"}]


def _req(policy=None):
    return RT.request("SELECT_METRIC_SPAN", source_digest=SHA, source_available_at="2026-10-01T00:00:00Z", cutoff="2026-10-02T00:00:00Z", entity="ZZNR",
                      options=OPTS, criteria={"measure": "cash"}, unit="CAD_million", period={"end": "2026-09-30"}, policy=policy)


class Abstention(unittest.TestCase):
    def test_default_policy_never_calls_a_provider(self):
        fx = RT.OfflineRouteFixture({"SELECT_METRIC_SPAN": {"option_id": "o1"}})
        r = RT.Router(providers={fx.name: fx}).route(_req())
        self.assertEqual((r["decision"], r["status"]), ("NOT_STATED", "ABSTAINED")); self.assertEqual(fx.seen, [])

    def test_typed_model_answers(self):
        det = RT.deterministic(_req())
        exp = {"NONE_OF_THE_ABOVE": ("NONE_OF_THE_ABOVE", "ABSTAINED"), "NOT_STATED": ("NOT_STATED", "ABSTAINED"), "AMBIGUOUS": ("AMBIGUOUS", "ABSTAINED"),
               "o9": (det["decision"], "REJECTED_UNKNOWN_OPTION")}
        for oid, want in exp.items():
            r = RT.Router.validate_model_output(_req(), {"option_id": oid}, det); self.assertEqual((r["decision"], r["status"]), want, oid)
            self.assertTrue(str(r["authority"]).startswith("NONE"))
        r = RT.Router.validate_model_output(_req(), {"option_id": "o1", "approve": True}, det); self.assertEqual(r["status"], "REJECTED_MALFORMED")

    def test_synthetic_local_provider_answering_none_and_budget(self):
        pol = {"allow_model": True, "provider": "offline-fixture", "model_version": "fixture/1", "max_operations": 1}
        fx = RT.OfflineRouteFixture({"SELECT_METRIC_SPAN": {"option_id": "NONE_OF_THE_ABOVE"}}); rt = RT.Router(providers={fx.name: fx})
        r = rt.route(_req(pol)); self.assertEqual((r["decision"], r["status"]), ("NONE_OF_THE_ABOVE", "ABSTAINED"))
        self.assertEqual(len(fx.seen), 1)
        r0 = RT.Router(providers={fx.name: fx}).route(_req(dict(pol, max_operations=0)))
        self.assertIn("BUDGET_EXHAUSTED", r0.get("model_step", "")); self.assertEqual(len(fx.seen), 1)
        rv = RT.Router(providers={fx.name: fx}).route(_req(dict(pol, model_version="fixture/2")))
        self.assertIn("NOT_RUN", rv.get("model_step", "")); self.assertEqual(len(fx.seen), 1)


class _Store:
    def __init__(self):
        self.ev = []

    def records(self, kind):
        return list(self.ev)


class Gate(unittest.TestCase):
    def task(self, egress="NONE", ops=1):
        return {"task_id": "T1", "permitted_providers": [{"name": "offline-fixture", "model_version": "fixture/1"}], "local_storage_policy": {"egress": egress},
                "budget": {"max_operations": ops, "max_egress_bytes": 0, "max_cost_usd": "0"}}

    def test_identity_egress_and_budget(self):
        g = PV.ProviderGate(_Store(), self.task()); fx = PV.OfflineFixtureProvider()
        self.assertIn("budget", g.check(fx, payload_bytes=10, includes_source_text=True))
        class Other:
            name = "hosted-x"; model_version = "v1"; local = False
        class Wrong:
            name = "offline-fixture"; model_version = "fixture/9"; local = True
        class Hosted:
            name = "offline-fixture"; model_version = "fixture/1"; local = False
        for p, code in ((Other(), "PROVIDER_NOT_PERMITTED"), (Wrong(), "MODEL_VERSION_NOT_PINNED"), (Hosted(), "EGRESS_REFUSED")):
            with self.assertRaises(DeltaRefusal) as e:
                g.check(p, payload_bytes=10, includes_source_text=True)
            self.assertEqual(e.exception.code, code)
        s = _Store(); s.ev.append({"task_id": "T1", "provider": "offline-fixture", "bytes_egressed": 0, "cost_usd": "0"})
        with self.assertRaises(DeltaRefusal) as e:
            PV.ProviderGate(s, self.task()).check(fx, payload_bytes=10, includes_source_text=True)
        self.assertEqual(e.exception.code, "BUDGET_EXCEEDED")


class HostedDefaultOff(unittest.TestCase):
    def test_controls_state_hosted_inference_disabled(self):
        from v9.delta import desk as K, practice as PR
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(td + "/w"); s = CT.status(K.Desk(o["desk"]))
        self.assertEqual(s["hosted_inference"]["enabled"], False); self.assertEqual(s["hosted_inference"]["providers_permitted"], [])
        self.assertEqual(s["egress"]["product_runtime_destinations"], [])


if __name__ == "__main__":
    unittest.main()
