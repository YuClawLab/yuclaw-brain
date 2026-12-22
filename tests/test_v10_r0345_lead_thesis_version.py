"""R03-45 lead (ZG-D12, found by worker zg): /thesis?...&v=abc silently showed the latest version (byte-identical to v=1 on the practice
workspace) while v=99 was refused. A version that is not a whole number is now refused with the same typed THESIS refusal; an empty v still
means the latest version. FICTIONAL practice workspace."""
import pathlib
import tempfile
import unittest


class ThesisVersionMustBeANumber(unittest.TestCase):
    def test_non_numeric_version_is_refused(self):
        from v9.delta import desk as K, practice as PR, thesis_view as TV
        from v9.delta.contracts import DeltaRefusal
        with tempfile.TemporaryDirectory() as td:
            d = K.Desk(PR.init(pathlib.Path(td) / "ws")["desk"])
            for bad in ("abc", "1.0", "-1", "1 "):
                with self.assertRaises(DeltaRefusal) as cm:
                    TV.load(d, "ZZNR", {"tid": ["ZZNR-T1"], "v": [bad]})
                self.assertEqual(cm.exception.code, "THESIS", bad)
            self.assertEqual(TV.load(d, "ZZNR", {"tid": ["ZZNR-T1"], "v": ["1"]})[2]["version"], 1)
            self.assertEqual(TV.load(d, "ZZNR", {"tid": ["ZZNR-T1"], "v": [""]})[2]["version"], 1)


if __name__ == "__main__":
    unittest.main()
