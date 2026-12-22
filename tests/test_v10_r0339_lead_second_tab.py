"""R03-39 lead (wb handoff T5-UNBOUND-SAVE): the workspace 'save as new version' form now carries the latest version the page saw (`base`).
Tab A opens a scenario; tab B saves v2; tab A's save is refused (SCENARIO_NEWER_SAVED, EN/FR) and writes nothing. Saving identical inputs is
still 'nothing more written'; a deliberate restore from an older version opened while it was not the latest still saves; a version
save without `base` is refused (internal review R0339-IR-08). Real HTTP on a fictional workspace (the wa test fixture)."""
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0339_wa_errors import Base, tree  # noqa: E402
from v9.delta import desk as K  # noqa: E402


def form_base(html):
    m = re.search(r'name="base" value="([0-9a-f]*)"', html)
    return m.group(1) if m else None


class SecondTab(Base):
    def store(self):
        d = K.Desk(self.desk); return d, d.case("TSTCO")

    def test_tab_a_is_refused_after_tab_b_saved_and_nothing_is_written(self):
        for lang in ("en", "fr"):
            d, case = self.store(); h0 = d.store.history(self.sid)
            s, page, _ = self.get(f"/workspace?company=TSTCO&sid={self.sid}&lang={lang}"); self.assertEqual(s, 200); base = form_base(page)
            self.assertEqual(base, h0[-1]["digest"])                                         # tab A saw the latest
            nb = len(h0) + 1; d.store.save(case, "tab B", {"target_per_share": str(nb)}, scenario_id=self.sid)   # tab B saves a new version
            before = tree(self.ws)
            s, page, _ = self.post(f"/workspace/save?lang={lang}", {"company": "TSTCO", "mode": "version", "sid": self.sid, "base": base, "name": "tab A",
                                                                    "a": json.dumps({"target_per_share": "99"}), "lang": lang})
            self.assertEqual(s, 409)                                                         # the workspace page again, with the refusal as its flash
            self.assertIn("Une version plus récente de ce scénario" if lang == "fr" else "A newer version", page)
            self.assertIn("rien n’a été enregistré" if lang == "fr" else "nothing was saved", page)
            self.assertEqual(tree(self.ws), before, "nothing written")
            self.assertEqual(len(K.Desk(self.desk).store.history(self.sid)), nb)

    def test_identical_save_restore_and_a_save_without_base_is_refused(self):
        d, case = self.store(); base = d.store.history(self.sid)[-1]["digest"]
        s, _, _ = self.post("/workspace/save?lang=en", {"company": "TSTCO", "mode": "version", "sid": self.sid, "base": base, "name": "v2", "a": json.dumps({"target_per_share": "2"})})
        self.assertEqual(s, 303); h = K.Desk(self.desk).store.history(self.sid); self.assertEqual(len(h), 2)
        # restore: open v1 while v2 is latest; the page binds to v2 (the latest it saw), so saving v1's inputs as v3 is allowed
        s, page, _ = self.get(f"/workspace?company=TSTCO&sid={self.sid}&v=1&lang=en"); base2 = form_base(page); self.assertEqual(base2, h[-1]["digest"])
        s, _, _ = self.post("/workspace/save?lang=en", {"company": "TSTCO", "mode": "version", "sid": self.sid, "base": base2, "name": "restore", "a": json.dumps(h[0]["assumptions"])})
        self.assertEqual(s, 303); self.assertEqual(len(K.Desk(self.desk).store.history(self.sid)), 3)
        # R0339-IR-08 (internal review): a version save without base is refused, EN/FR, nothing written (fail closed)
        for lang in ("en", "fr"):
            before = tree(self.ws)
            s, page, _ = self.post(f"/workspace/save?lang={lang}", {"company": "TSTCO", "mode": "version", "sid": self.sid, "name": "script", "a": json.dumps({"target_per_share": "4"})})
            self.assertEqual(s, 409); self.assertIn("n’indique pas de quelle version" if lang == "fr" else "does not say which saved version", page)
            self.assertEqual(tree(self.ws), before); self.assertEqual(len(K.Desk(self.desk).store.history(self.sid)), 3)


if __name__ == "__main__":
    unittest.main()
