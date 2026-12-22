"""R03-48 lead (R0348-LEAD-UI-03, order s27 "no internal field names in visible text"): the funding-plan migration note showed the stored
key and code ("Account field “restriction_basis” of ops (IMPLEMENTATION_LIMIT)"). The visible text now uses words in EN/FR; the technical
key stays only in the data attribute; the plan record is unchanged."""
import copy
import html
import json
import re
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_v10_r0343_xf4_migrate_allowlist as X  # noqa: E402
from v9.delta import fplan as FP, funding_view as FUV  # noqa: E402


def visible(h):
    return " ".join(html.unescape(re.sub(r"(?s)<[^>]+>", " ", h)).replace(" ", " ").split())


class MigrationNoteInWords(unittest.TestCase):
    def test_no_stored_keys_or_codes_in_visible_text(self):
        plan = FP.migrate_legacy(copy.deepcopy(X.cal_a()), [])
        before = json.dumps(plan, sort_keys=True)
        for lang, words in (("en", ("basis of the restriction", "model limit, not a source restriction", "rule assigning accounts to payments")),
                            ("fr", ("fondement de la restriction", "limite du modèle, pas une restriction de la source", "règle d’affectation des comptes aux paiements"))):
            h = FUV.migration_notes_html(lang, plan); v = visible(h)
            for k in ("restriction_basis", "allocation_policy", "IMPLEMENTATION_LIMIT", "DISCLOSED"):
                self.assertNotIn(k, v, (lang, k))
            for w in words:
                self.assertIn(w, v, lang)
            self.assertIn('data-not-migrated-field="account:restriction_basis"', h)
        self.assertEqual(json.dumps(plan, sort_keys=True), before)


if __name__ == "__main__":
    unittest.main()
