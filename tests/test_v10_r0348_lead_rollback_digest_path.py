"""R03-48 lead (WV-P03, found by worker wv in the installed run): rollback._expected_digest took a .sha256 file whose PATH is exactly 64
characters long for the digest itself and refused it (ROLLBACK_SNAPSHOT); 63 and 65 worked. Only 64 hexadecimal characters are a digest."""
import os
import pathlib
import tempfile
import unittest

from v9.delta import rollback as RB
from v9.delta.contracts import DeltaRefusal

HEX = "ab" * 32


class DigestOrFile(unittest.TestCase):
    def test_a_file_path_of_any_length_is_read(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as td:
            for n in (63, 64, 65):
                f = td + "/" + "x" * (n - len(td) - 8) + ".sha256"; self.assertEqual(len(f), n)
                pathlib.Path(f).write_text(HEX + "  -\n")
                self.assertEqual(RB._expected_digest(f), HEX, n)

    def test_a_hex_value_is_the_digest_and_junk_is_refused(self):
        self.assertEqual(RB._expected_digest(HEX.upper()), HEX)
        with self.assertRaises(DeltaRefusal):
            RB._expected_digest("z" * 64)


if __name__ == "__main__":
    unittest.main()
