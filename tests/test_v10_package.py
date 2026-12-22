"""R03-6 N6: portable case package — reopen and recompute offline, explicit version/field refusals, status as recorded.

R03-43 follow-up (worker xn): this read the real desk (AEM-T1 for the package, CNQ-T2 for the forged review item). It now builds
a fictional practice desk with every package component (tests/xn_synthetic_fixtures.package_desk): ZZNR-T4 plays both. The
review workspace lists its theses by real id (review_view.THESES); the fixture adds ZZNR-T4 to that tuple with mock.patch so the
package carries review items, which the forgery test needs. Every assertion is unchanged except identifiers."""
import io
import json
import pathlib
import socket
import urllib.parse
import zipfile

import tempfile
import unittest
from unittest import mock

from v9.delta import package as PK
from v9.delta.contracts import DeltaRefusal

try:
    import xn_synthetic_fixtures as X
except ImportError:
    from tests import xn_synthetic_fixtures as X

TID = "ZZNR-T4"


def _rewrite(data, fn):
    z = zipfile.ZipFile(io.BytesIO(data)); files = {n: z.read(n) for n in z.namelist()}; fn(files)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as o:
        for n, b in files.items():
            o.writestr(n, b)
    return buf.getvalue()


class PackageOnAFictionalDesk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(); cls.d = X.package_desk(cls._tmp.name, TID)
        cls._patch = X.review_patch(TID); cls._patch.start()
        cls.pkg = PK.from_desk(cls.d, TID)

    @classmethod
    def tearDownClass(cls):
        cls._patch.stop(); cls._tmp.cleanup()

    def test_reopens_and_recomputes_with_network_blocked(self):
        pkg = self.pkg
        def no_net(*a, **k):
            raise AssertionError("network attempted")
        with mock.patch.object(socket, "socket", no_net), mock.patch.object(socket, "create_connection", no_net):
            v = PK.verify(pkg)
        self.assertTrue(v["result"] == "REPRODUCED" and v["components"]["thesis"]["arithmetic"] == "PASS" and v["components"]["stress"]["replay"] == "REPRODUCED")
        self.assertTrue(v["components"]["notebook"]["view_digest_match"] and v["components"]["change"]["new_answer_reproduced"] and v["components"]["change"]["old_answer_reproduced"])
        self.assertTrue(v["components"]["review"]["owner_reviewed_true"] == 0 and v["components"]["review"]["owner_actions_recorded"] == 0)
        self.assertTrue(v["components"]["proposal"]["apply"].startswith("REFUSED"))


    def test_unknown_versions_and_fields_are_refused_not_dropped(self):
        pkg = self.pkg
        def man(f, **kw):
            m = json.loads(f["MANIFEST.json"]); m.update(kw); f["MANIFEST.json"] = json.dumps(m).encode()
        for kw, code in (({"schema": "yuclaw.case.package/99", "reader_min": "yuclaw.case.package/99"}, "UNSUPPORTED_PACKAGE_VERSION"), ({"reader_min": "yuclaw.case.package/99"}, "UNSUPPORTED_PACKAGE_VERSION"), ({"future_field": 1}, "UNSUPPORTED_PACKAGE_FIELD"),   # /3 is current since R03-10
                         ({"engines": {"thesis_spec": "yuclaw.thesis.spec/2"}}, "UNSUPPORTED_ENGINE_VERSION")):
            with self.assertRaisesRegex(DeltaRefusal, code):
                PK.open_package(_rewrite(pkg, lambda f: man(f, **kw)))
        def add_field(f):
            o = json.loads(f["notebook.json"]); o["new_field"] = 1; b = json.dumps(o).encode(); f["notebook.json"] = b
            m = json.loads(f["MANIFEST.json"]); m["components"]["notebook.json"]["sha256"] = PK._sha(b); f["MANIFEST.json"] = json.dumps(m).encode()
        with self.assertRaisesRegex(DeltaRefusal, "UNSUPPORTED_COMPONENT_FIELD"):
            PK.open_package(_rewrite(pkg, add_field))
        with self.assertRaisesRegex(DeltaRefusal, "PACKAGE_INTEGRITY"):
            PK.open_package(_rewrite(pkg, lambda f: f.__setitem__("stress.json", f["stress.json"].replace(b'"0.0"', b'"9.9"', 1))))


    def test_importing_cannot_manufacture_approval_and_hosted_call_is_refused(self):
        pkg = self.pkg; tmp_path = pathlib.Path(self._tmp.name)
        from v9.delta import routing as RT
        cnq = self.pkg
        self.assertTrue(json.loads(zipfile.ZipFile(io.BytesIO(cnq)).read("review.json"))["items"])
        def forge(f):                                                              # re-hashed forgery: the reader still reports status as recorded, never an approval
            o = json.loads(f["review.json"]); o["items"][0]["owner_reviewed"] = True; b = json.dumps(o).encode(); f["review.json"] = b
            m = json.loads(f["MANIFEST.json"]); m["components"]["review.json"]["sha256"] = PK._sha(b); f["MANIFEST.json"] = json.dumps(m).encode()
        with self.assertRaisesRegex(DeltaRefusal, "PACKAGE_AUTHORITY_REFUSED"):          # R03-7: an authority claim is refused explicitly (R03-6 only reported it)
            PK.verify(_rewrite(cnq, forge))
        self.assertTrue(not list(tmp_path.rglob("approvals.jsonl")))
        req = RT.request("CHOOSE_FILING_SECTION", source_digest="c" * 64, source_available_at=None, cutoff="2026-11-02", entity="ZZNR", criteria={"heading_patterns": ["zzz"]},
                         options=[{"id": "a", "label": "Note 1"}], policy={"allow_model": True, "provider": "hosted-x", "model_version": "x/1", "max_operations": 3})
        h = PK.verify(pkg, hosted_request=req)["hosted_call"]
        self.assertTrue(h["model_step"].startswith("NOT_RUN") and h["status"].startswith("REFUSED"))


    def test_stale_workbook_apply_is_refused_from_the_package(self):
        pkg = self.pkg
        def stale(f):
            o = json.loads(f["proposal.json"]); o["proposal"]["source_versions"]["case_digest"] = "0" * 64
            from v9.delta import xlupdate as X
            p = o["proposal"]; p["proposal_digest"] = X.digest({k: v for k, v in p.items() if k not in ("proposal_digest", "status", "created_at", "note")}); b = json.dumps(o).encode(); f["proposal.json"] = b
            m = json.loads(f["MANIFEST.json"]); m["components"]["proposal.json"]["sha256"] = PK._sha(b); f["MANIFEST.json"] = json.dumps(m).encode()
        self.assertTrue(PK.verify(_rewrite(pkg, stale))["components"]["proposal"]["apply"] == "REFUSED_STALE_SOURCES")


    def test_english_and_french_exports_carry_identical_components(self):
        from v9.delta import thesis_view as TV
        d = self.d; out = []
        for lang in ("en", "fr"):
            data, ctype, fn = TV.export(d, lang, "ZZNR", urllib.parse.parse_qs(f"company=ZZNR&tid={TID}&kind=package&gc=1.0"))
            zz = zipfile.ZipFile(io.BytesIO(data)); m = json.loads(zz.read("MANIFEST.json"))
            # R03-45 lead: proposal.json is a draft made at export time; compare it by content without its created_at (its identity, proposal_digest,
            # excludes created_at by the product's rule); every other component is compared by digest (controls.json: generated_at, as before)
            row = {k: v.get("sha256") for k, v in m["components"].items() if k not in ("controls.json", "proposal.json")}
            if "proposal.json" in m["components"]:
                pj = json.loads(zz.read("proposal.json")); pj["proposal"].pop("created_at", None); row["proposal.json"] = json.dumps(pj, sort_keys=True)
            out.append(row)
            sx = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("stress.json"))
            self.assertTrue(ctype == "application/zip" and sx["selected_cell"] == "1.0" and sx["exported_at"] is None)     # no wall-clock inside a component
        self.assertTrue(out[0] == out[1])


    def test_old_reader_can_still_verify_the_embedded_thesis_bundle(self):
        pkg = self.pkg
        from v9.delta import thesis_export as XP
        inner = zipfile.ZipFile(io.BytesIO(pkg)).read("thesis_bundle.zip")
        self.assertTrue(XP.verify_bundle(inner)["integrity"] == "PASS")



    def test_missing_required_field_and_v1_package_still_readable(self):
        pkg = self.pkg
        def drop(f):
            o = json.loads(f["stress.json"]); o.pop("request"); b = json.dumps(o).encode(); f["stress.json"] = b
            m = json.loads(f["MANIFEST.json"]); m["components"]["stress.json"]["sha256"] = PK._sha(b); f["MANIFEST.json"] = json.dumps(m).encode()
        with self.assertRaisesRegex(DeltaRefusal, "MISSING_REQUIRED_FIELD"):
            PK.open_package(_rewrite(pkg, drop))
        def as_v1(f):                                                            # an R03-6 (/1) package: review items without matter/ledger fields
            o = json.loads(f["review.json"]); o["schema"] = "yuclaw.case.package.review/1"
            for i in o["items"]:
                i.pop("matter_id", None); i.pop("ledger", None)
            b = json.dumps(o).encode(); f["review.json"] = b
            m = json.loads(f["MANIFEST.json"]); m["schema"] = m["reader_min"] = "yuclaw.case.package/1"; m["components"]["review.json"] = {"schema": "yuclaw.case.package.review/1", "sha256": PK._sha(b)}
            m["components"].pop("research.json", None); f.pop("research.json", None)                 # a /1 package has no research component (added in /3)
            m["components"].pop("drafts.json", None); f.pop("drafts.json", None)                     # nor a drafts component (added in /4)
            m["components"].pop("evidence.json", None); f.pop("evidence.json", None)                 # nor an evidence component (added in /5)
            f["MANIFEST.json"] = json.dumps(m).encode()
        self.assertTrue(PK.verify(_rewrite(pkg, as_v1))["result"] == "REPRODUCED")
