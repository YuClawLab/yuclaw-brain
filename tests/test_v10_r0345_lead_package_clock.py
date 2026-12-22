"""R03-45 lead (order section 34 / 41: the English/French export timing issue). FICTIONAL desk from tests/test_v10_package.py.

Root cause (measured): proposal.json in a case package is a proposal DRAFTED AT EXPORT TIME from the workbook in workbooks/inbox
(package.from_desk -> workbook_view.build -> xlupdate: created_at = now_ts()). Its identity is proposal_digest, which by the product's own
rule excludes created_at, status and note (xlupdate line ~883, package._proposal_digest). controls.json carries generated_at (excluded by the
older test). Two exports made in different seconds therefore differ only in those export-time fields; every financial component is identical.
The R03-44 note blamed change.json computed_at: wrong — that card is stored once (ChangeStore is idempotent) and embedded unchanged.

These tests pin the clock, so the difference is reproduced deterministically instead of depending on a second boundary."""
import io
import json
import unittest
import urllib.parse
import zipfile
from unittest import mock

from tests import test_v10_package as P


def _export(desk, lang):
    from v9.delta import thesis_view as TV
    data, _ct, _fn = TV.export(desk, lang, "ZZNR", urllib.parse.parse_qs(f"company=ZZNR&tid={P.TID}&kind=package&gc=1.0"))
    z = zipfile.ZipFile(io.BytesIO(data))
    man = json.loads(z.read("MANIFEST.json"))
    return z, {k: v.get("sha256") for k, v in man["components"].items()}


class EnglishFrenchPackagesAcrossSeconds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        P.PackageOnAFictionalDesk.setUpClass()
        cls.fx = P.PackageOnAFictionalDesk("test_english_and_french_exports_carry_identical_components")
        cls.fx.setUp()

    @classmethod
    def tearDownClass(cls):
        if hasattr(P.PackageOnAFictionalDesk, "tearDownClass"):
            P.PackageOnAFictionalDesk.tearDownClass()

    def _two_seconds_apart(self):
        from v9.delta import xlupdate as X
        with mock.patch.object(X, "now_ts", return_value="2027-01-05T10:00:00Z"):
            za, a = _export(self.fx.d, "en")
        with mock.patch.object(X, "now_ts", return_value="2027-01-05T10:00:03Z"):
            zb, b = _export(self.fx.d, "fr")
        return za, a, zb, b

    def test_raw_component_digests_differ_only_in_export_time_components(self):
        za, a, zb, b = self._two_seconds_apart()
        self.assertEqual(set(a), set(b))
        differ = sorted(k for k in a if a[k] != b[k])
        self.assertTrue(set(differ) <= {"controls.json", "proposal.json"}, differ)
        self.assertIn("proposal.json", differ)            # the original R03-44 failure, now reproduced every time

    def test_the_proposal_is_the_same_proposal_by_the_products_identity_rule(self):
        from v9.delta import package as PK
        za, a, zb, b = self._two_seconds_apart()
        pa, pb = json.loads(za.read("proposal.json")), json.loads(zb.read("proposal.json"))
        self.assertNotEqual(pa["proposal"]["created_at"], pb["proposal"]["created_at"])
        self.assertEqual(pa["proposal"]["proposal_digest"], pb["proposal"]["proposal_digest"])
        self.assertEqual(PK._proposal_digest(pa["proposal"]), PK._proposal_digest(pb["proposal"]))
        strip = lambda d: {**d, "proposal": {k: v for k, v in d["proposal"].items() if k != "created_at"}}   # noqa: E731
        self.assertEqual(strip(pa), strip(pb))           # nothing else in the component differs (note/status included)


if __name__ == "__main__":
    unittest.main()
