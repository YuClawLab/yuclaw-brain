"""R03-16 Stage A compatibility guard (A3): semantics/2 plans survive a /3 package and are replayed under their own semantics;
the package then DECLARES yuclaw.fplan-semantics/2 in required_semantics (a marker the sealed R03-15 reader already checks and
refuses); a package with only semantics/1 plans keeps the R03-15 list. The actual sealed old readers are exercised by
run/v10/tools/old_readers_r0316.py against these same bytes (evidence, not this unit test)."""
import io
import json
import pathlib
import tempfile
import unittest
import zipfile

from v9.delta import fplan as F, ppackage as PP, research as R, rproject as P

C = json.loads((pathlib.Path(__file__).parent / "fixtures/r0316/FIXTURE_CONTRACT_R03_16_v1.json").read_text())["fixtures"]


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def package_with(plans):
    t = tempfile.TemporaryDirectory(); d = Desk(t.name); R.mark_isolated(d.root, "test")
    pj = P.create(d, name="Pkg", question="q")
    for p in plans:
        F.save(d, p, F.preview(p)["token"], project=pj["id"])
    return t, PP.export3(d, P.get(d, pj["id"]))


class PackageSemantics(unittest.TestCase):
    def test_v2_plans_declare_semantics_2_and_replay_under_it(self):
        plans = [C["F02"]["cases"]["shared_cash"]["plan"], C["F03"]["cases"]["explicit_release"]["plan"], C["F01"]["cases"]["three_event_interleaving"]["plan"]]
        t, data = package_with(plans)
        m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
        self.assertIn("yuclaw.fplan-semantics/2", m["required_semantics"])
        v = PP.verify3(data)
        self.assertEqual(v["plans"]["state"], "REPRODUCED")
        rows = {r["plan"]: r for r in v["plans"]["rows"]}
        self.assertTrue(all(r["semantics"] == F.SEMANTICS for r in rows.values()))
        states = [r["obligation_states"] for r in rows.values()]
        self.assertIn("UNRESOLVED_FUNDING_DEPENDS_ON_UNKNOWN_AMOUNT", [s.get("B") for s in states])
        self.assertIn("ORDER_DEPENDENT", [s.get("P2") for s in states])
        t.cleanup()

    def test_v1_only_package_keeps_the_r0315_marker_list(self):
        t, data = package_with([F.fixture("K01"), F.fixture("K02staged")])
        m = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("MANIFEST.json"))
        self.assertEqual(m["required_semantics"], list(PP.REQUIRED_SEMANTICS))
        v = PP.verify3(data); self.assertEqual(v["plans"]["state"], "REPRODUCED")
        self.assertTrue(all(r["known_limits"] for r in v["plans"]["rows"]))
        t.cleanup()

    def test_recorded_context_states_travel_and_block_the_claim(self):
        p = json.loads(json.dumps(C["F01"]["cases"]["p_after_r_receipts_first"]["plan"]))
        p["receipts"][0]["context_ref"] = {"id": "CC-9", "rev": 1, "recorded_state": "CONFLICT"}
        r_ = F.run(p); self.assertEqual(r_["claim"]["state"], "NOT_SHOWN")
        self.assertTrue(any(x.startswith("SOURCE_CONTEXT_CONFLICT") for x in r_["claim"]["reasons"]))
        self.assertEqual(r_["source_contexts"][0]["basis"], "RECORDED_IN_PLAN (not rechecked here)")

    def test_a_tampered_semantics_marker_or_unknown_semantics_is_refused(self):
        t, data = package_with([C["F02"]["cases"]["shared_cash"]["plan"]])
        z = zipfile.ZipFile(io.BytesIO(data)); m = json.loads(z.read("MANIFEST.json")); m["required_semantics"].append("yuclaw.fplan-semantics/99")   # R03-22: /3 is now implemented (action amount sources); an unknown version is still refused
        bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as o:
            o.writestr("MANIFEST.json", json.dumps(m))
            for n in z.namelist():
                if n != "MANIFEST.json":
                    o.writestr(n, z.read(n))
        self.assertEqual(PP.verify3(bio.getvalue())["integrity"]["state"], "REFUSED")
        t.cleanup()


if __name__ == "__main__":
    unittest.main()
