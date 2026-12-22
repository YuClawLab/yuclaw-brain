"""R03-43 xe (order §09 last paragraph, rows A13.01 / A13.03): the recipient page reports integrity, arithmetic agreement, chronology and
semantic interpretation as FOUR separate results, each with what it does not establish; a package made from a checkpoint is shown as
"as of the sender's checkpoint ...: a saved point, not a current result".

Before (4cfc2a72): /project/received showed numbered technical sections (integrity, arithmetic, source bytes, locations, typed context,
plans, citations) with no chronology result at all (no cutoff, no checkpoint, no statement that a result is not current) and no separate
semantic-interpretation result; a checkpoint package and a current export looked the same. Reading writes nothing in either workspace.
Expected values first: evidence xe/EXPECTED/RECIPIENT_FOUR_RESULTS_EXPECTED.json. FICTIONAL F15 practice data. worker check (Claude).
"""
import hashlib
import io
import json
import pathlib
import re
import tempfile
import unittest
import zipfile

from v9.delta import desk as K, financing_view as FV, pcheck as CK, ppackage as PP, practice as PR, rproject as P, srcrev as SR


def tree(root):
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pathlib.Path(root).rglob("*")) if p.is_file() and not p.name.endswith(".lock")}


def _damaged(data):
    z = zipfile.ZipFile(io.BytesIO(data)); fz = {n: z.read(n) for n in z.namelist()}; d16 = json.loads(fz[PP.DRAFTS16])
    sv = next(r for r in d16["records"] if r["kind"] == "SOURCE_REVISION")
    x = next(x for x in sv["body"]["partition"] if x.get("kind") == "CITATION_CONTEXT" and x["derived"].get("value") == "28"); x["derived"]["value"] = "27"
    fz[PP.DRAFTS16] = json.dumps(d16, sort_keys=True).encode(); m = json.loads(fz["MANIFEST.json"]); m["components"][PP.DRAFTS16]["sha256"] = hashlib.sha256(fz[PP.DRAFTS16]).hexdigest()
    fz["MANIFEST.json"] = json.dumps(m, sort_keys=True).encode(); bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w") as zz:
        for n in ["MANIFEST.json"] + sorted(k for k in fz if k != "MANIFEST.json"):
            zz.writestr(n, fz[n])
    return bio.getvalue()


class FourResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); root = pathlib.Path(cls.tmp.name)
        o = PR.init(root / "sender"); d = K.Desk(o["desk"]); f = PR.seed_f15(d, o["root"])
        SR.save(d, SR.preview_document(d, f["documents"]["s0"], f["documents"]["s1"], project=f["project"]))
        rec = P.get(d, f["project"]); cls.asmade = PP.export3(d, rec); ck, _ = CK.checkpoint_and_attach(d, rec, note="FICTIONAL checkpoint")
        cls.ck_id = ck["id"]; cls.ckpkg = PP.export_checkpoint(d, P.get(d, f["project"]), ck); cls.sender = d.root
        o2 = PR.init(root / "recipient"); cls.d2 = K.Desk(o2["desk"]); inbox = cls.d2.root / "packages/inbox"; inbox.mkdir(parents=True, exist_ok=True)
        for n, b in (("asmade.zip", cls.asmade), ("ck.zip", cls.ckpkg), ("damaged.zip", _damaged(cls.asmade)), ("trunc.zip", cls.asmade[: len(cls.asmade) // 2])):
            (inbox / n).write_bytes(b)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def page(self, lang, f):
        pg = FV.v_received(self.d2, lang, {"f": [f], "lang": [lang]}, "x"); return pg.decode() if isinstance(pg, bytes) else pg

    def states(self, pg):
        return dict(re.findall(r'data-result="(\w+)" data-state="(\w+)"', pg))

    def test_as_made(self):
        v = PP.verify3(self.asmade)["four_results"]
        self.assertEqual({k: v[k]["state"] for k in v}, {"integrity": "SELF_CONSISTENT", "arithmetic": "REPRODUCED", "chronology": "AS_OF_EXPORT", "semantic": "READINGS_NOT_CHECKED_HERE"})
        self.assertIs(v["chronology"]["current"], False); self.assertEqual(v["integrity"]["authenticity"], "UNSIGNED")

    def test_checkpoint_package_is_not_a_current_result(self):
        v = PP.verify3(self.ckpkg)["four_results"]; self.assertEqual((v["chronology"]["state"], v["chronology"]["checkpoint"]), ("AS_OF_CHECKPOINT", self.ck_id))
        for lang, words in (("en", f"as of the sender's checkpoint {self.ck_id}: a saved point, not a current result"), ("fr", f"à la date du point de contrôle {self.ck_id} de l’expéditeur : un point enregistré, pas un résultat actuel")):
            pg = self.page(lang, "ck.zip"); self.assertIn(words, pg.replace("&#x27;", "'").replace("&#39;", "'"))      # 4cfc2a72: no chronology result at all
            self.assertEqual(self.states(pg)["chronology"], "AS_OF_CHECKPOINT")

    def test_damaged_and_refused(self):
        self.assertEqual(self.states(self.page("en", "damaged.zip")), {"integrity": "SELF_CONSISTENT", "arithmetic": "NOT_REPRODUCED", "chronology": "AS_OF_EXPORT", "semantic": "READINGS_NOT_CHECKED_HERE"})
        self.assertEqual(self.states(self.page("fr", "trunc.zip")), {"integrity": "REFUSED", "arithmetic": "NOT_RUN", "chronology": "NOT_RUN", "semantic": "NOT_RUN"})

    def test_four_rows_same_in_en_and_fr_and_nothing_written(self):
        before_s, before_r = tree(self.sender), tree(self.d2.root)
        for f in ("asmade.zip", "ck.zip", "damaged.zip", "trunc.zip"):
            en, fr = self.page("en", f), self.page("fr", f)
            self.assertIn('data-four-results="1"', en); self.assertEqual(self.states(en), self.states(fr)); self.assertEqual(len(self.states(en)), 4)   # 4cfc2a72: no such section
            self.assertNotIn(self.tmp.name, en + fr)
        self.assertEqual(tree(self.sender), before_s); self.assertEqual(tree(self.d2.root), before_r)

    def test_french_strings(self):
        for k, v in FV.FOUR["fr"].items():
            self.assertNotIn("'", v, k); self.assertIsNone(re.search(r"[^ ][;:!?]", v), k)
        self.assertEqual(set(FV.FOUR["fr"]), set(FV.FOUR["en"]))


if __name__ == "__main__":
    unittest.main()
