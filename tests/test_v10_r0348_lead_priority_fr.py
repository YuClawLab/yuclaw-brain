"""R03-48 lead (ZG-D13, order s27 "fix residual English engine text on French priority detail screens without altering historical
record bytes"): the French priority detail page showed the stored English reason of a structural blocker ("Pourquoi : CHRONOLOGY (r1):
available 2027-01-01T01:00:00+05:00 is after the cutoff 2026-12-31T23:59:59Z"). The French line is now read from the stored blockers;
the saved record's bytes and the English page are unchanged. Uses the R03-45 zg fixture (record written by the installed R03-44C)."""
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0345_zg_priority_why as Z  # noqa: E402
from v9.delta import priority_view as PV, research as R  # noqa: E402


class FrenchPriorityReasonIsFrench(Z.PriorityNotReproducedSaysWhy):
    def _saved(self):
        return json.dumps(R.ResearchStore(self.desk.root).get(self.rid)["body"], sort_keys=True).encode()

    def test_french_reason_has_no_english_engine_text(self):
        before = hashlib.sha256(self._saved()).hexdigest()
        fr = self.page("fr")
        self.assertNotIn("is after the cutoff", fr)
        self.assertNotIn("CHRONOLOGY", fr)
        flat = " ".join(fr.replace("\u00a0", " ").split())
        self.assertIn("Pourquoi : Chronologie (r1) : disponible le 2027-01-01T01:00:00+05:00, après la date limite 2026-12-31T23:59:59Z", flat)
        self.assertEqual(hashlib.sha256(self._saved()).hexdigest(), before)
        en = self.page("en")
        self.assertIn("Why : CHRONOLOGY (r1): available 2027-01-01T01:00:00+05:00 is after the cutoff 2026-12-31T23:59:59Z", en)

    def test_other_french_blocker_readings(self):
        self.assertEqual(PV._blocker_fr({"kind": "INCOMPATIBLE_UNIT", "candidate": "c2", "detail": "USD_thousands vs the analysis unit USD_millions"}).replace(" ", " "),
                         "Unité incompatible (c2) : USD_thousands au lieu de l’unité de l’analyse USD_millions")
        self.assertEqual(PV._blocker_fr({"kind": "UNSUPPORTED_POLICY", "candidate": "c3", "detail": "EQUITY_RAISE is not a supported financing policy"}).replace(" ", " "),
                         "Règle non prise en charge (c3) : EQUITY_RAISE n’est pas une règle de financement prise en charge")


del Z.PriorityNotReproducedSaysWhy                 # run only this file's tests (the parent class runs in its own file)

if __name__ == "__main__":
    unittest.main()
