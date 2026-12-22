"""R03-44 ym: the disposable PostgreSQL 16 test nodes get a socket path within the kernel limit (pg16_harness).

Root cause of the 8 PG16 skips in the R03-43 suite: TMPDIR was a long scratch folder, so `<tmp>/yuclaw-pg16-xxxxxxxx/.s.PGSQL.<port>`
exceeded 107 bytes and the postmaster stopped with "Unix-domain socket path ... is too long". Only the socket location changes."""
import os
import tempfile
import unittest

try:
    import pg16_harness as PGH
except ImportError:
    from tests import pg16_harness as PGH


class SocketDir(unittest.TestCase):
    def test_short_folder_is_kept_and_nothing_is_created(self):
        d, own = PGH.socket_dir("/tmp/x", 54123)
        self.assertEqual((d, own), ("/tmp/x", False))

    def test_long_folder_moves_only_the_socket_to_a_private_short_folder(self):
        long_dir = "/tmp/" + "a" * 120
        self.assertFalse(PGH.fits(long_dir, 54123))
        d, own = PGH.socket_dir(long_dir, 54123)
        try:
            self.assertTrue(own)
            self.assertTrue(PGH.fits(d, 54123))
            self.assertLessEqual(len(os.fsencode(PGH.socket_path(d, 54123))), 107)
            self.assertEqual(os.stat(d).st_mode & 0o777, 0o700)          # private, as tempfile.mkdtemp makes it
            self.assertEqual(os.listdir(d), [])
        finally:
            PGH.cleanup(d, own)
        self.assertFalse(os.path.exists(d))

    def test_the_r0343_suite_path_was_over_the_limit(self):
        p = "/tmp/xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx/tmp/yuclaw-pg16-pXdZiXlH"
        self.assertFalse(PGH.fits(p, 54999))                                  # the observed postmaster refusal (logs/pg16_rootcause_postmaster.log)

    def test_cleanup_never_removes_a_folder_it_did_not_create(self):
        d = tempfile.mkdtemp()
        try:
            PGH.cleanup(d, False)
            self.assertTrue(os.path.isdir(d))
        finally:
            os.rmdir(d)


if __name__ == "__main__":
    unittest.main()
