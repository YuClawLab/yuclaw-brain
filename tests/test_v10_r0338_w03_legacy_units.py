"""R03-38 W03: usable legacy-unit confirmation. A saved scenario whose unit is not recorded and whose case changed is listed, explained, compared under
every supported reading (nothing chosen), and converted only after an explicit choice, a preview and a confirmation bound to the record version and
digest AND to the scenario's latest version. Concurrent edit, stale preview, unchanged retry, interrupted save, incompatible choice, correct
confirmation and leaks into workbook / print / package are covered. All data is FICTIONAL."""
import html as _html
import json
import pathlib
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from fractions import Fraction

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0336_units import case, inputs, old_build  # noqa: E402
from test_v9_delta_desk import BRIEF  # noqa: E402
from v9.delta import desk as K, scenario_package as SP, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402
from v9.delta.store import DeltaStore  # noqa: E402

U = lambda b: _html.unescape(b.decode())  # noqa: E731
THOU = "USD thousands; thousand shares"


def changed(c, n=2):
    return dict(c, version=n)


class Store(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.st = w.ScenarioStore(pathlib.Path(self.t.name) / "s"); self.a = case(THOU, 1000, 1000); self.b = changed(self.a)

    def files(self):
        return {p.name: p.read_bytes() for p in self.st.root.iterdir() if p.name != ".lock"}

    def refused(self, fn, *a, **k):
        before = self.files()
        with self.assertRaises(DeltaRefusal) as e:
            fn(*a, **k)
        self.assertEqual(self.files(), before, "a refusal writes nothing"); return e.exception

    # ---- classification
    def test_every_class_and_agreement_with_record_limit(self):
        A = self.st.save(self.a, "a", dict(inputs(1000), share_issuance={"2027": "7"}), contract="legacy")
        D = self.st.save(self.a, "d", inputs(1000), contract="legacy")
        X = self.st.save(self.a, "x", inputs(1000))                                         # exact, unit recorded
        with old_build():
            E = self.st.save(case("USD thousands; million shares", 1000, 10 ** 6), "e", inputs(1000), contract="legacy")
        cad, mil, unread = case("CAD thousands; thousand shares", 1000, 1000), case("USD millions; million shares", 10 ** 6, 10 ** 6), case("USD m", 1000, 1000)
        cases = [(self.b, A, "A_UNIT_ABSENT_CASE_CHANGED"), (cad, X, "B_UNIT_INCOMPATIBLE"), (mil, X, "C_CASE_UNIT_CHANGED"), (self.a, D, "D_NO_ACTION"),
                 (case("USD thousands; million shares", 1000, 10 ** 6), E, "E_SCALE_CONVERSION_PENDING"), (unread, X, "F_CASE_UNIT_UNREADABLE"), (None, X, "G_NO_CASE")]
        for c, r, cls in cases:
            st = w.unit_status(c, r); self.assertEqual(st["class"], cls)
            if c is not None:
                self.assertEqual(w.record_limit(c, r) is None, cls == "D_NO_ACTION", cls)
        st = w.unit_status(self.b, A)
        self.assertEqual((st["missing"], st["recorded_unit"]), (["currency", "money_scale", "share_scale"], None))
        self.assertEqual(st["affects"]["share_scale"], ["share_issuance.2027"]); self.assertIn("operating_cash.2027", st["affects"]["money_scale"]); self.assertIn("target_per_share", st["affects"]["currency"])
        self.assertEqual({x["path"]: x["value"] for x in st["inputs"]}["operating_cash.2027"], "1000"); self.assertEqual(w.unit_status(cad, X)["reason"], "OTHER_CURRENCY")
        bad = dict(X, units={"money_unit": "dollars", "share_unit": "lots"}); self.assertEqual(w.unit_status(self.a, bad)["reason"], "RECORDED_UNIT_UNREADABLE")

    def test_never_inferred_from_label_issuer_or_magnitude(self):
        r = self.st.save(self.a, "USD thousands scenario", inputs(1000), contract="legacy")
        for c in (self.b, dict(self.b, label="USD thousands; thousand shares (as before)"), dict(self.b, entity="FICT")):
            self.assertEqual(w.unit_status(c, r)["class"], "A_UNIT_ABSENT_CASE_CHANGED")
            e = self.refused(self.st.migration, c, r["scenario_id"]); self.assertEqual(e.code, "SCENARIO_UNIT_NEEDED")

    # ---- the comparison of readings
    def test_interpretations_compare_every_reading_and_choose_nothing(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy"); before = self.files()
        rows = self.st.interpretations(self.b, r["scenario_id"]); self.assertEqual(self.files(), before)
        self.assertEqual(len(rows), len(w.MONEY_SCALES) * len(w.SHARE_SCALES)); self.assertTrue(all(x["unit"].startswith("USD ") for x in rows))
        self.assertFalse(any("selected" in x or "chosen" in x for x in rows))
        by = {x["unit"]: x for x in rows}
        # expected by hand: 1 thousand entered = 1000 dollars of operating cash, closing cash 1000 dollars over 3,000,000 shares
        exp = {"USD units; thousand shares": Fraction(1, 3000), "USD thousands; thousand shares": Fraction(1, 3), "USD millions; thousand shares": Fraction(1000, 3), "USD billions; thousand shares": Fraction(10 ** 6, 3)}
        for u, ps in exp.items():
            self.assertEqual(w.q(by[u]["figures"]["2027"]["per_share"]), ps, u)
        self.assertEqual(by["USD thousands; thousand shares"]["same_result_as"], "USD thousands; shares")              # no share count was saved: the share scale changes nothing
        self.assertEqual(by["USD millions; thousand shares"]["figures"]["2027"]["closing_usable_cash"], "1000000")
        x = self.st.save(self.a, "exact", inputs(1000))
        self.assertEqual(self.refused(self.st.interpretations, self.b, x["scenario_id"]).code, "SCENARIO_UNITS")

    def test_comparison_and_preview_show_exact_values_unrounded(self):
        r = self.st.save(self.a, "old", inputs(1000, op=1234567), contract="legacy")                # 1234.567 thousand entered
        dk = type("D", (), {"store": self.st})()
        h = K.interpretations_html(dk, self.b, r, "en")
        self.assertIn('data-interp="USD thousands; thousand shares|2027|closing_usable_cash|1234.567">1,234.567<', h)     # case is in thousands
        self.assertIn('data-interp="USD units; shares|2027|closing_usable_cash|1.234567">1.234567<', h)                    # every exact decimal shown
        self.assertIn('|per_share|1234567/3000000000">1234567/3000000000 (≈ 0.0004115223333)<', h)
        h = K.migration_html(dk, self.b, r, "en", "FICT", "x", "USD millions; thousand shares")
        self.assertIn('data-mig-after="2027|closing_usable_cash|1234567">1,234,567.00000000<', h); self.assertIn('name="token"', h)

    # ---- confirmation
    def test_correct_confirmation_keeps_the_original_with_its_warning(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy")
        p = self.st.migration(self.b, r["scenario_id"], unit=THOU); n = self.st.migrate(self.b, r["scenario_id"], None, p["token"], unit=THOU)
        self.assertEqual((n["version"], n["schema"]), (2, w.SCENARIO_SCHEMA_EXACT))
        self.assertEqual({k: n["migration"][k] for k in ("from", "from_version", "unit_from", "unit_basis", "preview", "record_digest")},
                         {"from": w.SCENARIO_SCHEMA, "from_version": 1, "unit_from": THOU, "unit_basis": "STATED_BY_USER", "preview": p["token"], "record_digest": r["digest"]})
        self.assertEqual(self.st.get(r["scenario_id"], 1), r); ro = self.st.reopen(self.b, r["scenario_id"], 1)
        self.assertEqual((ro["status"], ro["result"]), ("CASE_CHANGED", None)); self.assertIn("does not say in which unit", ro["limitation"])
        ro = self.st.reopen(self.b, r["scenario_id"]); self.assertEqual((ro["status"], ro["result"]["waterfall"]["2027"]["per_share"]), ("REPRODUCED", "1/3"))

    def test_incompatible_choice_is_refused(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy")
        for u in ("OTHER", "CAD thousands; thousand shares", "USD thousands", "USD thousands; thousand shares; shares", ""):
            e = self.refused(self.st.migration, self.b, r["scenario_id"], unit=u); self.assertIn(e.code, ("SCENARIO_UNITS", "SCENARIO_UNIT_NEEDED"), u)
            self.refused(self.st.migrate, self.b, r["scenario_id"], None, "0" * 64, unit=u)

    def test_stale_preview_after_the_case_changed(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy"); p = self.st.migration(self.b, r["scenario_id"], unit=THOU)
        e = self.refused(self.st.migrate, changed(self.a, 3), r["scenario_id"], None, p["token"], unit=THOU); self.assertIn("no longer matches", str(e))

    def test_unchanged_retry_writes_one_version(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy"); p = self.st.migration(self.b, r["scenario_id"], unit=THOU)
        n = self.st.migrate(self.b, r["scenario_id"], None, p["token"], unit=THOU); after = self.files()
        for _ in range(3):
            self.assertEqual(self.st.migrate(self.b, r["scenario_id"], 1, p["token"], unit=THOU), n)
        self.assertEqual(self.files(), after); self.assertEqual([h["version"] for h in self.st.history(r["scenario_id"])], [1, 2])

    def test_concurrent_edit_after_the_preview_is_refused(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy")
        p1 = self.st.migration(self.b, r["scenario_id"], unit=THOU); p2 = self.st.migration(self.b, r["scenario_id"], unit="USD millions; million shares")
        other = w.ScenarioStore(self.st.root); n2 = other.migrate(self.b, r["scenario_id"], None, p2["token"], unit="USD millions; million shares")      # another tab confirms first
        e = self.refused(self.st.migrate, self.b, r["scenario_id"], 1, p1["token"], unit=THOU); self.assertIn("newer version (v2)", str(e))      # as the page posts it (v=1)
        e = self.refused(self.st.migrate, self.b, r["scenario_id"], None, p1["token"], unit=THOU); self.assertIn("no longer matches", str(e))
        self.assertEqual(self.st.get(r["scenario_id"])["digest"], n2["digest"])

    def test_concurrent_edit_inside_the_write_window_is_refused_under_the_lock(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy")
        p1 = self.st.migration(self.b, r["scenario_id"], unit=THOU); p2 = self.st.migration(self.b, r["scenario_id"], unit="USD units; shares")
        other = w.ScenarioStore(self.st.root); orig = self.st.save

        def racing_save(*a, **k):                           # the other writer lands after migrate() checked the preview and before the append
            other.migrate(self.b, r["scenario_id"], None, p2["token"], unit="USD units; shares"); return orig(*a, **k)
        self.st.save = racing_save
        with self.assertRaises(DeltaRefusal) as e:
            self.st.migrate(self.b, r["scenario_id"], None, p1["token"], unit=THOU)
        self.assertIn("saved after this preview", str(e.exception)); self.assertEqual([h["version"] for h in self.st.history(r["scenario_id"])], [1, 2])
        self.assertEqual(self.st.get(r["scenario_id"])["migration"]["unit_from"], "USD units; shares")

    def test_an_earlier_version_is_never_saved_over_a_later_one(self):
        r1 = self.st.save(self.a, "old", inputs(1000), contract="legacy"); r2 = self.st.save(self.a, "old", dict(inputs(1000), capex={"2027": "5"}), scenario_id=r1["scenario_id"])
        p = self.st.migration(self.b, r1["scenario_id"], 1, unit=THOU); self.assertEqual(p["latest"]["version"], 2)
        self.refused(self.st.migrate, self.b, r1["scenario_id"], 1, p["token"], unit=THOU)
        p = self.st.migration(self.b, r1["scenario_id"], 2, unit=THOU); n = self.st.migrate(self.b, r1["scenario_id"], 2, p["token"], unit=THOU)
        self.assertEqual((n["version"], n["assumptions"]["capex"], n["migration"]["from_version"]), (3, {"2027": "5"}, 2)); self.assertEqual(self.st.get(r1["scenario_id"], 2), r2)

    def test_two_version_saves_never_share_a_number(self):
        r = self.st.save(self.a, "s", inputs(1000)); other = w.ScenarioStore(self.st.root); orig = self.st._append

        def racing_append(rec, **k):
            other.save(self.a, "s", inputs(1000, op=2000), scenario_id=r["scenario_id"]); return orig(rec, **k)
        self.st._append = racing_append
        n = self.st.save(self.a, "s", inputs(1000, op=3000), scenario_id=r["scenario_id"])
        self.assertEqual(n["version"], 3); self.assertEqual([h["version"] for h in self.st.history(r["scenario_id"])], [1, 2, 3])

    # ---- interrupted save
    def test_interrupted_write_leaves_no_partial_or_duplicate_record(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy"); p = self.st.migration(self.b, r["scenario_id"], unit=THOU)
        body = json.dumps({"schema": w.SCENARIO_SCHEMA_EXACT, "scenario_id": r["scenario_id"], "version": 2}, sort_keys=True)
        with open(self.st.path_exact, "w") as f:                                    # the process died half way through its one line
            f.write(body[: len(body) // 2])
        self.assertEqual([h["version"] for h in self.st.history(r["scenario_id"])], [1])
        self.assertEqual(self.st.reopen(self.b, r["scenario_id"])["status"], "CASE_CHANGED")
        n = self.st.migrate(self.b, r["scenario_id"], None, p["token"], unit=THOU); self.assertEqual(self.st.migrate(self.b, r["scenario_id"], None, p["token"], unit=THOU), n)
        raw = self.st.path_exact.read_text(); self.assertTrue(raw.endswith("\n")); self.assertEqual([json.loads(x)["version"] for x in raw.splitlines()], [2])   # fragment removed; one record

    def test_record_whose_newline_was_lost_counts_once(self):
        r = self.st.save(self.a, "old", inputs(1000), contract="legacy"); p = self.st.migration(self.b, r["scenario_id"], unit=THOU)
        n = self.st.migrate(self.b, r["scenario_id"], None, p["token"], unit=THOU)
        self.st.path_exact.write_text(self.st.path_exact.read_text().rstrip("\n"))      # written, but the process died before the newline
        self.assertEqual(self.st.migrate(self.b, r["scenario_id"], None, p["token"], unit=THOU), n)
        m = self.st.save(self.b, "old", dict(n["assumptions"], capex={"2027": "1"}), scenario_id=r["scenario_id"]); self.assertEqual(m["version"], 3)
        self.assertEqual([json.loads(x)["version"] for x in self.st.path_exact.read_text().splitlines()], [2, 3])

    def test_a_broken_committed_line_still_refuses(self):
        self.st.save(self.a, "x", inputs(1000))
        self.st.path_exact.write_text("not json\n" + self.st.path_exact.read_text())
        self.assertEqual(self.refused(self.st.records).code, "SCENARIO_STORE")


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v9.delta.web import DeltaServer
        cls.tmp = tempfile.TemporaryDirectory(); d = pathlib.Path(cls.tmp.name); root = d / "desk"; cls.root = root
        cls.a = case(THOU, 1000, 1000, entity="LEGU"); cls.b = changed(cls.a)
        meta = {}
        for k, c in (("LEGU", cls.a), ("OKCO", case(THOU, 1000, 1000, entity="OKCO"))):
            (root / f"{k}/files").mkdir(parents=True); (root / f"{k}/case.json").write_text(json.dumps(c)); (root / f"{k}/brief.json").write_text(json.dumps(BRIEF))
            meta[k] = {"name": k, "pool": "neocloud", "case": f"{k}/case.json", "brief": f"{k}/brief.json", "files_dir": f"{k}/files", "files": [], "coverage": {"state": "BRIEF", "detail": {"en": "d", "fr": "d"}},
                       "freshness": {"label": {"en": "c", "fr": "c"}}, "latest_filing": None}
        (root / "DESK.json").write_text(json.dumps({"schema": "yuclaw.delta.desk/1", "pools": {"neocloud": list(meta)}, "freshness_note": {"en": "f", "fr": "f"}, "companies": meta}))
        DeltaStore(d / "ws", create=True); (d / "out").mkdir()
        cls.srv = DeltaServer(d / "ws", d / "out", port=0, desk_dir=root); cls.P = cls.srv.server_address[1]; st = cls.srv.desk.store
        cls.old = st.save(cls.a, "Legacy plan", dict(inputs(1000), share_issuance={"2027": "7"}), contract="legacy")
        cls.ok = st.save(json.loads((root / "OKCO/case.json").read_text()), "Fine plan", inputs(1000))
        (root / "LEGU/case.json").write_text(json.dumps(cls.b))                     # the case changes after the legacy save
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, data=None, **q):
        class NR(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        u = f"http://127.0.0.1:{self.P}{path}?{urllib.parse.urlencode(q)}"
        try:
            with urllib.request.build_opener(NR).open(urllib.request.Request(u, data=urllib.parse.urlencode(data).encode() if data else None), timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def journals(self):
        return {p.name: p.read_bytes() for p in self.srv.desk.store.root.iterdir() if p.name != ".lock"}

    def test_1_review_list_and_unit_needed_page_en_fr(self):
        before = self.journals(); sid = self.old["scenario_id"]
        for lang, words in (("en", ("unit not recorded and the case has changed", "comparison only", "share_issuance.2027")), ("fr", ("unité non enregistrée et dossier modifié", "comparaison seulement", "share_issuance.2027"))):
            s_, b = self.req("/review/scenarios", lang=lang); h = U(b); self.assertEqual(s_, 200)
            self.assertIn('data-unit-class="A_UNIT_ABSENT_CASE_CHANGED" data-unit-class-n="1"', h); self.assertIn('data-unit-class="D_NO_ACTION" data-unit-class-n="1"', h); self.assertIn('data-unit-need="1"', h)
            self.assertIn(words[0], h); self.assertIn(f"sid={sid}&amp;v=1", b.decode()); self.assertIn("Legacy plan", h); self.assertIn("share_issuance.2027</code> = 7", h)
            s_, b = self.req("/workspace", company="LEGU", sid=sid, v="1", lang=lang); h = U(b); self.assertEqual(s_, 200)
            self.assertIn('data-migration="UNIT_NEEDED"', h); self.assertIn('data-interpretations="16"', h); self.assertIn(words[1], h)
            for m in ("currency", "money_scale", "share_scale"):
                self.assertIn(f'data-unit-missing="{m}"', h)
            self.assertIn(f'data-as-entered="{words[2]}">7<', h); self.assertIn('data-interp="USD millions; thousand shares|2027|per_share|1000000/3007"', h)
            self.assertNotIn("selected", h); self.assertNotIn("data-live", h); self.assertNotIn("data-mig-after", h); self.assertNotIn('name="token"', h)
            self.assertIn('<option value="">', h)
            if lang == "fr":                                            # R03-38 lead: unit choices and readings are labelled in French; the submitted value stays canonical
                self.assertRegex(h, '<option value="USD thousands; thousand shares">milliers de USD[ \u00a0\u202f];[ ]milliers d’actions</option>'); self.assertRegex(h, '<th scope="row">millions de USD[ \u00a0\u202f];[ ]milliers d’actions</th>')
        self.assertEqual(self.journals(), before)

    def test_2_no_leak_of_the_ambiguous_record(self):
        before = self.journals(); sid = self.old["scenario_id"]
        for lang in ("en", "fr"):
            for q in ({"sid": sid}, {"sid": sid, "v": "1"}, {"compare": sid}, {"compare": sid, "cv": "1"}, dict(K.query_from_assumptions(self.b, inputs(1000)), sid=sid)):
                s_, b = self.req("/workspace/export", company="LEGU", lang=lang, **q); self.assertEqual(s_, 400, q); self.assertNotEqual(b[:2], b"PK")
            s_, b = self.req("/print", company="LEGU", sid=sid, v="1", lang=lang); h = U(b); self.assertEqual(s_, 200); self.assertIn('data-refusal="SCENARIO_UNITS"', h); self.assertNotIn("data-live", h)
            for v in ("", "1"):
                self.assertEqual(self.req("/workspace/package", company="LEGU", sid=sid, v=v, lang=lang)[0], 400)
            s_, b = self.req("/workspace", company="LEGU", sid=sid, lang=lang); h = U(b); self.assertNotIn("data-live", h); self.assertNotIn("/workspace/export", h); self.assertNotIn("/workspace/package?", h)
        self.assertEqual(self.journals(), before)

    def test_3_choose_preview_confirm_then_retry_and_old_version(self):
        sid = self.old["scenario_id"]; before = self.journals()
        s_, b = self.req("/workspace/save", {"csrf": self.srv.csrf, "company": "LEGU", "sid": sid, "v": "1", "mu": "OTHER", "token": "0" * 64, "mode": "migrate"}, lang="fr")
        self.assertEqual(s_, 409); self.assertEqual(self.journals(), before)
        s_, b = self.req("/workspace", company="LEGU", sid=sid, v="1", mu="OTHER", lang="en"); self.assertIn('data-migration="REFUSED"', U(b))
        s_, b = self.req("/workspace", company="LEGU", sid=sid, v="1", mu=THOU, lang="en"); h = U(b)
        self.assertIn('data-migration="PREVIEW"', h); self.assertIn('data-mig-after="2027|per_share|', h); self.assertEqual(self.journals(), before)
        tok = re.search(r'name="token" value="([0-9a-f]{64})"', h).group(1); form = {"csrf": self.srv.csrf, "company": "LEGU", "sid": sid, "v": "1", "mu": THOU, "token": tok, "mode": "migrate"}
        self.assertEqual(self.req("/workspace/save", form, lang="en")[0], 303); after = self.journals()
        self.assertEqual(self.req("/workspace/save", form, lang="en")[0], 303); self.assertEqual(self.journals(), after)      # unchanged retry
        self.assertEqual([h["version"] for h in self.srv.desk.store.history(sid)], [1, 2])
        h = U(self.req("/workspace", company="LEGU", sid=sid, v="1", lang="fr")[1]); self.assertIn("pas une réponse actuelle", h); self.assertIn('data-migration-not-latest="2"', h)
        self.assertIn('data-converted-as="2"', h); self.assertIn("déjà été convertie et enregistrée comme v2", h); self.assertIn(THOU, h)    # R03-38 W13 (lead): the original says it was converted, with the unit chosen
        self.assertNotIn('<option selected', h); self.assertNotIn('name="token"', h)
        h = U(self.req("/workspace", company="LEGU", sid=sid, v="1", mu=THOU, lang="en")[1]); self.assertIn('data-converted-as="2"', h); self.assertNotIn('name="token"', h)
        s_, pk = self.req("/workspace/package", company="LEGU", sid=sid, lang="en"); self.assertEqual((s_, SP.verify(pk)["result"]), (200, "REPRODUCED"))
        self.assertEqual(self.req("/workspace/export", company="LEGU", sid=sid, v="1", lang="en")[0], 400)              # the original stays refused
        self.assertEqual(self.req("/workspace/export", company="LEGU", sid=sid, v="2", lang="en")[0], 200)
        self.assertEqual(self.req("/workspace/export", company="LEGU", compare=sid, cv="1", lang="en")[0], 400)      # the compared version, not only the latest, is checked
        h = U(self.req("/print", company="LEGU", sid=sid, v="1", lang="en")[1]); self.assertIn('data-refusal="SCENARIO_UNITS"', h); self.assertNotIn("data-live", h)    # print honours v
        h = U(self.req("/print", company="LEGU", sid=sid, v="2", lang="en")[1]); self.assertIn("data-live", h)
        h = U(self.req("/review/scenarios", lang="en")[1]); self.assertIn('data-unit-need="0"', h); self.assertIn("data-unit-older=\"A_UNIT_ABSENT_CASE_CHANGED=1\"", h)


if __name__ == "__main__":
    unittest.main()
