"""R03-45 zc (order §06, §07 A15.09): the AI Protection page answers the order's sixteen customer questions in EN and FR, each from what it
actually read; Unknown / Not configured / none recorded are never reassuring; each statement links to its evidence; the eight kinds of
assurance stay visible and separate (no score); the page stays understandable when checks are missing, provider information is
unavailable, evidence names another build, the running build differs, the record is stale or malformed, or the offline setting is on; and
opening it writes nothing. Expected values: evidence_r0345_*/zc/expected/EXPECTED_ZC.json (P06), written before the implementation.
FICTIONAL practice workspaces only. Worker check (Claude), not independent."""
import datetime
import json
import os
import pathlib
import re
import tempfile
import unittest
from unittest import mock

try:
    import r0344_ya_helpers as H
except ImportError:
    from tests import r0344_ya_helpers as H

from v9.delta import desk as K, fixtures as FX, practice as PR, protection_answers as PA, protection_view as PV
from v9.delta.store import DeltaStore

KEYS16 = ["hosted_ai", "local_provider", "provider_state", "from_config", "observed", "last_check", "which_build", "this_build", "external", "approval", "ai_calc", "inspect",
          "source_changed", "source_unavailable", "incomplete", "uncertain"]
EIGHT = ["IMPLEMENTED_TESTED", "OBSERVED_IN_TEST", "ENFORCED_BY_APPLICATION", "ENFORCED_BY_ENVIRONMENT", "CONFIGURED_UNVERIFIED", "NOT_IMPLEMENTED", "RESERVED", "UNKNOWN"]


def _now(days=0):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _attr(h, key, name):
    m = re.search(rf'<dd data-answer="{key}"[^>]*\b{name}="([^"]*)"', h); return m and m.group(1)


def _dd(h, key):
    return H.text(re.search(rf'(?s)<dd data-answer="{key}".*?</dd>', h).group(0))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.tmp.name)
        self.o = PR.init(self.root / "w"); self.desk = pathlib.Path(self.o["desk"]); self.s = H.Served(self.o["workspace"], self.o["out"], self.o["desk"])

    def tearDown(self):
        self.s.close(); self.tmp.cleanup()

    def page(self, lang="en"):
        st, h, _ = self.s.req("/protection", lang=lang); self.assertEqual(st, 200, h[:300]); return h

    def task(self, providers, egress="NONE", tid=None):
        t = FX.task_record(self.o["workspace"]); t["permitted_providers"] = providers; t["local_storage_policy"]["egress"] = egress
        if tid:
            t["task_id"] = tid
        DeltaStore(self.o["workspace"], create=False).put("TaskSetup", t, op_id="zc:task-" + providers[0]["name"])

    def evidence(self, obj=None, raw=None):
        (self.desk / PV.EVIDENCE_FILE).write_text(raw if raw is not None else json.dumps(obj), encoding="utf-8")

    def understandable(self, h, lang):
        """Every scenario: the sixteen answers, the eight kinds of assurance, no score, no percentage."""
        self.assertEqual(re.findall(r'<dd data-answer="([a-z_]+)"', h)[:16], KEYS16, lang)
        for d_ in EIGHT:
            self.assertIn(f'data-distinction-count="{d_}:', h, (lang, d_))
        t = H.text(h).lower().replace("no protection score or probability is computed", "").replace("aucun score ni aucune probabilité de protection n’est calculé", "")
        self.assertNotIn("score", t, lang); self.assertIsNone(re.search(r"\d\s*%", t), lang)


class SixteenAnswers(Base):
    def test_sixteen_questions_in_order_en_fr_with_evidence_links(self):
        before = H.tree(self.root / "w")
        for lang, q1, q16 in (("en", "Is hosted AI currently enabled?", "What should I do when information is uncertain?"),
                              ("fr", "L’IA hébergée est-elle actuellement activée ?", "Que faire quand une information est incertaine ?")):
            h = self.page(lang); self.understandable(h, lang)
            self.assertIn('data-questions="16"', h); t = H.text(h); self.assertIn(q1, t); self.assertIn(q16, t)
            for k in KEYS16:
                self.assertGreater(len(_dd(h, k)), 40, (lang, k))
            for k in ("hosted_ai", "local_provider", "from_config", "observed", "last_check", "which_build", "this_build", "approval", "ai_calc", "inspect",
                      "source_changed", "source_unavailable", "incomplete", "uncertain"):
                dd = re.search(rf'(?s)<dd data-answer="{k}".*?</dd>', h).group(0); hrefs = re.findall(r'href="([^"]+)"', dd)
                self.assertTrue(hrefs, (lang, k)); self.assertTrue(all(x.startswith("/") for x in hrefs), (lang, k, hrefs))
                for x in hrefs:
                    if "#" in x:                                               # every in-page link has its target on the page
                        self.assertIn(f'id="{x.split("#", 1)[1]}"', h, (lang, k, x))
            self.assertIn(f'href="/review/proposal/check?lang={lang}"', re.search(r'(?s)<dd data-answer="ai_calc".*?</dd>', h).group(0))
            if lang == "fr":
                self.assertNotRegex(t, r"\S[ ]?[;:!?](?=\s)".replace("[ ]?", " "))   # no ordinary space before ; : ! ?
        self.assertEqual(H.changed(before, H.tree(self.root / "w")), [])

    def test_p06_local_provider_states_are_never_reassuring(self):
        before = H.tree(self.root / "w")
        h = self.page(); self.assertEqual(_attr(h, "local_provider", "data-local-provider"), "NOT_CONFIGURED")             # P06 no_task_setup
        self.assertEqual(_attr(h, "hosted_ai", "data-hosted-ai"), "OFF")
        self.assertEqual(_attr(h, "last_check", "data-last-check"), "NONE_RECORDED"); self.assertEqual(_attr(h, "which_build", "data-which-build"), "NONE")
        self.assertEqual(H.changed(before, H.tree(self.root / "w")), [])
        self.task([{"name": "ollama", "model_version": "llama3:8b", "local": True}])                                        # P06 ledger_names_ollama
        for lang, word in (("en", "Not observed"), ("fr", "Non observé")):
            h = self.page(lang); self.understandable(h, lang)
            self.assertEqual(_attr(h, "local_provider", "data-local-provider"), "CONFIGURED_NOT_OBSERVED")
            self.assertIn("ollama llama3:8b", _dd(h, "local_provider")); self.assertIn(word, _dd(h, "local_provider"))
        self.task([{"name": "example-hosted", "model_version": "m-1", "local": False}], egress="PERMITTED_PROVIDERS_ONLY", tid="task:zc-hosted")
        h = self.page(); self.assertEqual(_attr(h, "hosted_ai", "data-hosted-ai"), "OFF_PERMISSION_RECORDED"); self.assertIn("example-hosted m-1", _dd(h, "hosted_ai"))
        self.assertIn("is not use", _dd(h, "hosted_ai"))

    def test_p06_fixture_provider_is_not_a_local_model(self):
        DeltaStore(self.o["workspace"], create=False).put("TaskSetup", FX.task_record(self.o["workspace"]), op_id="zc:fixture")
        h = self.page(); self.assertEqual(_attr(h, "local_provider", "data-local-provider"), "NOT_CONFIGURED"); self.assertEqual(_attr(h, "hosted_ai", "data-hosted-ai"), "OFF")

    def test_p06_unreadable_or_absent_ledger_is_unknown(self):
        from v9.delta import store as ST
        j = pathlib.Path(self.o["workspace"]) / ST.JOURNAL; j.write_bytes((j.read_bytes() if j.exists() else b"") + b"[1]\n")      # P06 ledger_unreadable
        for lang in ("en", "fr"):
            h = self.page(lang); self.understandable(h, lang)
            self.assertEqual(_attr(h, "local_provider", "data-local-provider"), "UNKNOWN"); self.assertEqual(_attr(h, "hosted_ai", "data-hosted-ai"), "OFF_LEDGER_UNKNOWN")
        h = PV.v_protection(K.Desk(self.o["desk"]), "en", {}, store=None).decode()                                              # P06 no_ledger
        self.assertEqual(_attr(h, "local_provider", "data-local-provider"), "UNKNOWN")


class UnderstandableUnderFailure(Base):
    """A15.09: missing checks, other-build evidence, a differing running build, stale / malformed records, offline: understandable, never reassuring."""

    def test_other_build_evidence(self):
        self.evidence({"checks": [{"check": "loopback only", "pass": True}], "observed_at": _now(1), "build": {"record_sha256": "0" * 64, "candidate": "R03-OTHER"}})
        for lang in ("en", "fr"):
            h = self.page(lang); self.understandable(h, lang)
            self.assertEqual(_attr(h, "which_build", "data-which-build"), "NAMED"); self.assertIn("R03-OTHER", _dd(h, "which_build"))
            self.assertEqual(_attr(h, "this_build", "data-evidence-binding"), "OTHER"); self.assertNotEqual(_attr(h, "last_check", "data-evidence-state"), "SUPPORTED")

    def test_stale_and_malformed_records(self):
        self.evidence({"checks": [{"check": "c", "pass": True}], "observed_at": _now(40), "build": {"record_sha256": "0" * 64}})
        for lang, w in (("en", "40 day(s) ago"), ("fr", "il y a 40 jour(s)")):
            h = self.page(lang); self.understandable(h, lang); self.assertEqual(_attr(h, "last_check", "data-last-check"), "OTHER")
            self.assertIn(w.replace(" ", " "), _dd(h, "last_check").replace(" ", " "))
        for raw in ("{", json.dumps({"checks": [{"check": "c", "pass": True}], "observed_at": "yesterday-ish"})):
            self.evidence(raw=raw)
            for lang in ("en", "fr"):
                h = self.page(lang); self.understandable(h, lang)
                self.assertEqual(_attr(h, "last_check", "data-last-check"), "UNKNOWN", raw); self.assertNotIn("yesterday-ish", _dd(h, "last_check"))

    def test_running_build_differs_and_offline_setting(self):
        with mock.patch.object(PV, "installed", return_value={"state": "OBSERVED", "version": "9", "record_sha256": "a" * 64, "match": "MODIFIED", "files": 2, "differing": 1}), \
                mock.patch.dict(os.environ, {"YUCLAW_OFFLINE": "1"}):
            for lang, w in (("en", "on (YUCLAW_OFFLINE=1)"), ("fr", "activé (YUCLAW_OFFLINE=1)")):
                h = self.page(lang); self.understandable(h, lang)
                self.assertEqual(_attr(h, "observed", "data-build-match"), "MODIFIED"); self.assertIn(w, _dd(h, "from_config"))
                self.assertIn("None of these is a measurement" if lang == "en" else "Aucune de ces informations n’est une mesure", _dd(h, "from_config"))


class Distinctions(Base):
    def test_eight_kinds_of_assurance_visible_and_separate_en_fr(self):
        for lang in ("en", "fr"):
            h = self.page(lang)
            self.assertIn(f'data-distinctions="{",".join(EIGHT)}"', h)
            reg = re.search(r'(?s)<section data-protection="register".*?</section>', h).group(0)
            rows = re.findall(r'(?s)<tr>.*?</tr>', reg)[1:]
            self.assertEqual(len(rows), len(PA.SAFEGUARDS))
            for r in rows:
                self.assertRegex(r, r'data-distinction="(' + "|".join(EIGHT + ["OBSERVED_NOW"]) + ')"')
            for d_ in EIGHT:
                self.assertIn(PA.DIST_TEXT[lang][d_], H.text(h), (lang, d_))
        reg = PA.register("en"); ids = {r["id"]: r for r in reg}
        self.assertEqual(ids["U05"]["distinctions"], ["UNKNOWN"]); self.assertEqual(ids["O04"]["distinctions"], ["OBSERVED_IN_TEST"])
        self.assertIn("ENFORCED_BY_ENVIRONMENT", ids["E01"]["distinctions"]); self.assertEqual(ids["U04"]["distinctions"], ["CONFIGURED_UNVERIFIED"])
        for r in reg:                                                       # a reserved, unknown or not-implemented row never also claims enforcement
            if set(r["distinctions"]) & {"RESERVED", "UNKNOWN", "CONFIGURED_UNVERIFIED"}:
                self.assertFalse(set(r["distinctions"]) & {"ENFORCED_BY_APPLICATION", "ENFORCED_BY_ENVIRONMENT", "IMPLEMENTED_TESTED"}, r["id"])
            if r["label"] == "IMPLEMENTED_SAFEGUARD":
                self.assertTrue(r["tests"], r["id"])


if __name__ == "__main__":
    unittest.main()
