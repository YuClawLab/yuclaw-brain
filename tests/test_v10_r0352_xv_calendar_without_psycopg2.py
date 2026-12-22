"""R03-52 xv XV-U350-LAZY-01: the NYSE calendar (v3.u350.market_calendar) is pure Python, but v3/u350/__init__.py imported psycopg2 at
package import, so in the supported installation (no psycopg2) the calendar could not be imported and v3.web.useful_blocks silently
dropped the "(last completed U.S. trading day)" freshness tag (its calendar call is wrapped in `except Exception: return False`) —
the installed product printed a different, weaker stamp than the checkout. Database paths must still need psycopg2 and say so."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import v3

PRODUCT_ROOT = pathlib.Path(v3.__file__).resolve().parents[1]
BLOCK = ("import sys, importlib.abc\n"
         "class B(importlib.abc.MetaPathFinder):\n"
         "    def find_spec(self, n, p, t=None):\n"
         "        if n.split('.')[0] == 'psycopg2': raise ModuleNotFoundError(f\"No module named '{n}'\", name=n)\n"
         "sys.meta_path.insert(0, B())\n")


def child(code):
    return subprocess.run([sys.executable, "-B", "-c", BLOCK + code], capture_output=True, text=True, timeout=120,
                          env=dict(os.environ, PYTHONPATH=str(PRODUCT_ROOT)), cwd=tempfile.gettempdir())


class CalendarWithoutPsycopg2(unittest.TestCase):
    def test_calendar_imports_and_the_freshness_tag_is_computed(self):
        r = child("from datetime import datetime, timezone\n"
                  "from v3.u350 import market_calendar as mc\n"
                  "from v3.web import useful_blocks as UB\n"
                  "gen = datetime(2026, 9, 15, 2, 0, tzinfo=timezone.utc)\n"
                  "print('SESSION', mc.latest_completed_session(gen))\n"
                  "print('STRIP', UB.freshness_strip('2026-09-14', gen))\n"
                  "print('STRIP', UB.freshness_strip('2026-09-11', gen))\n"
                  "print('STRIP', UB.freshness_strip('2026-09-11', datetime(2026, 9, 12, 3, 0, tzinfo=timezone.utc)))\n")
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("SESSION 2026-09-14", r.stdout)
        self.assertEqual([l for l in r.stdout.splitlines() if l.startswith("STRIP ")], [            # installed counterpart of the product half of
            "STRIP Data through 2026-09-14 (last completed U.S. trading day); generated at 2026-09-15 02:00 UTC.",   # test_public_qa_20260915::
            "STRIP Data through 2026-09-11; generated at 2026-09-15 02:00 UTC.",                                      # SiteCorrections::test_freshness_
            "STRIP Data through 2026-09-11 (last completed U.S. trading day); generated at 2026-09-12 03:00 UTC."])  # formatter_is_per_artifact

    def test_the_database_path_still_needs_psycopg2_and_says_so(self):
        r = child("import v3.u350 as U\n"
                  "try:\n    U.u350_connection()\nexcept ModuleNotFoundError as e:\n    print('NEEDS', e.name)\n")
        self.assertEqual(r.returncode, 0, r.stderr[-800:]); self.assertIn("NEEDS psycopg2", r.stdout)
