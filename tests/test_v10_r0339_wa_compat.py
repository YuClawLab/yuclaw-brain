"""R03-39 worker wa (W06 version compatibility) regressions. FICTIONAL practice data in temp dirs only.

Before (26671a49): a record saved by a LATER build (valid digest, later schema) was refused as if it were not that kind of record at all
(THESIS_SPEC "not a thesis specification", CALENDAR_INPUT "not a payment calendar", FPLAN_INPUT "not a funding plan", LEDGER_INPUT), a
later content-review item silently vanished from the list, a later decision receipt answered a 500, and a later scenario placed in a
known journal was reopened and calculated. After: UNSUPPORTED_VERSION (409, EN/FR) by name, before anything is evaluated, run or saved;
integrity failures keep their own codes."""
import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0339_wa_errors import Base  # noqa: E402
from v9.delta import content_review as CR, contracts as C, desk as K, fplan as F, paycal as PC, research as R, stress as S, thesis as T, workspace as w  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


class Compat(Base):
    def code(self, fn):
        try:
            fn()
        except DeltaRefusal as e:
            return e.code
        return None

    def test_registry_accepts_every_current_version_and_names_later_ones(self):
        for fam, (prefix, known) in C.FORMATS.items():
            for s in known:
                C.require_supported(fam, s)
            later = prefix + str(max(int(k.rsplit("/", 1)[1].split(".")[0]) for k in known) + 1)    # R03-49 wf: fplan-semantics/4.1 is a dotted version
            self.assertTrue(C.later_version(fam, later), fam); self.assertEqual(self.code(lambda: C.require_supported(fam, later)), "UNSUPPORTED_VERSION")
            self.assertFalse(C.later_version(fam, "something-else/9"))
        self.assertEqual(set(C.FORMATS["thesis.spec"][1]), set(T.SPEC_SCHEMAS)); self.assertEqual(set(C.FORMATS["payment-calendar"][1]), set(PC.SCHEMAS))
        self.assertEqual(set(C.FORMATS["dated-ledger"][1]), set(S.LEDGER_SCHEMAS)); self.assertEqual(set(C.FORMATS["fplan.semantics"][1]), set(F.SEMANTICS_ALL))

    def test_validators_name_a_later_version_and_keep_their_own_code_for_non_records(self):
        # R03-40 wc: payment-calendar/3 became a declared version (R0340-WC-P1), so the "later version" fixture moved to /4; the expectation is unchanged
        # R03-48 wf: payment-calendar/4 became a declared (opt-in) version, so the fixture moved to /5; the expectation is unchanged
        self.assertEqual(self.code(lambda: PC.validate({"schema": "yuclaw.payment-calendar/5"})), "UNSUPPORTED_VERSION")
        self.assertEqual(self.code(lambda: PC.validate({"schema": "bogus"})), "CALENDAR_INPUT")
        self.assertEqual(self.code(lambda: S.validate_ledger({"schema": "yuclaw.dated-ledger/3"})), "UNSUPPORTED_VERSION")
        self.assertEqual(self.code(lambda: S.validate_ledger({"schema": "bogus"})), "LEDGER_INPUT")
        self.assertEqual(self.code(lambda: F.validate({"schema": "yuclaw.funding-plan/2"})), "UNSUPPORTED_VERSION")
        self.assertEqual(self.code(lambda: F.validate({"schema": "bogus"})), "FPLAN_INPUT")

    def test_later_thesis_spec_with_a_valid_digest_versus_a_corrupted_one(self):
        from v9.delta import thesis_view as TV
        d = K.Desk(self.desk); st = TV.store_for(d); last = st.get("ZZNR-T1"); spec = copy.deepcopy(last["spec"])
        spec.update(schema="yuclaw.thesis.spec/5", version=last["version"] + 1, parent_digest=last["spec_digest"]); spec.pop("spec_digest", None); spec["spec_digest"] = T.spec_digest(spec)
        with open(st.path, "a") as f:
            f.write(T.canonical({"thesis_id": "ZZNR-T1", "version": spec["version"], "saved_at": "2026-12-10T00:00:00Z", "note": "later build (fictional)", "spec_digest": spec["spec_digest"], "spec": spec}) + "\n")
        self.assertEqual(self.code(lambda: st.get("ZZNR-T1")), "UNSUPPORTED_VERSION")
        for lang, words in (("en", "later version"), ("fr", "version plus récente")):
            s, h, _ = self.get(f"/thesis?company=ZZNR&tid=ZZNR-T1&lang={lang}"); self.assertEqual(s, 409); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h); self.assertIn(words, h)
        raw = st.path.read_text(); st.path.write_text(raw.replace('"threshold":"', '"threshold":"9', 1))
        self.assertEqual(self.code(lambda: st.get("ZZNR-T1", 1)), "THESIS")                       # integrity failure keeps its own code

    def test_later_calendar_and_plan_records_are_refused_on_their_pages(self):
        d = K.Desk(self.desk); st = R.ResearchStore(d.root)
        cal = next(r for r in st.current("SCHEDULE") if r["body"].get("project") == "PJ-1"); b = copy.deepcopy(cal["body"]); b["schema"] = "yuclaw.payment-calendar/5"   # R03-48 wf: /4 is now declared
        new = st.save("SCHEDULE", b, parent=cal, name=cal["name"])
        plan = next(r for r in st.current("FUNDING_PLAN") if r["body"].get("project") == "PJ-1"); b = copy.deepcopy(plan["body"]); b["schema"] = "yuclaw.funding-plan/2"
        newp = st.save("FUNDING_PLAN", b, parent=plan, name=plan["name"])
        for url in (f"/project/calendar?pid=PJ-1&sc={new['id']}", f"/project/funding?pid=PJ-1&plan={newp['id']}"):
            for lang in ("en", "fr"):
                s, h, _ = self.get(url + f"&lang={lang}"); self.assertEqual(s, 409, url); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h)

    def test_later_content_item_is_refused_not_dropped_and_later_receipt_is_not_counted(self):
        from test_v10_r0337_w03_review import item
        d = K.Desk(self.desk); it = CR.save(d, item(), project="PJ-1"); self.assertEqual([r["id"] for r in CR.items(d, "PJ-1")], [it["id"]])
        jp = CR._journal(d); jp.parent.mkdir(parents=True, exist_ok=True)
        rec = {"schema": "yuclaw.content-decision-receipt/2", "item": it["id"], "key": it["body"]["key"], "revision": it["revision"], "draft_digest": CR.draft_digest(it), "decision": "ACCEPT",
               "note": "", "source_states": [], "scope": None, "at": "2026-12-10T00:00:00Z", "replaces": None, "prev": "0" * 64, "source_digest": None, "confirmation": "x", "actor": {"who": "later"}}
        rec["digest"] = w.digest(rec); jp.write_text(json.dumps(rec, sort_keys=True) + "\n")
        self.assertEqual(self.code(lambda: CR.state(d, it)), "UNSUPPORTED_VERSION")
        s, h, _ = self.get(f"/project/content?pid=PJ-1&item={it['id']}&lang=fr"); self.assertEqual(s, 409); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h)
        jp.unlink(); st = R.ResearchStore(d.root); b = copy.deepcopy(st.get(it["id"])["body"]); b["schema"] = "yuclaw.content-review-item/2"
        st.save("NOTE", b, parent=st.get(it["id"]), name=it["name"])
        self.assertEqual(self.code(lambda: CR.items(d, "PJ-1")), "UNSUPPORTED_VERSION")
        s, h, _ = self.get("/project/content?pid=PJ-1&lang=en"); self.assertEqual(s, 409); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h)

    def test_later_scenario_in_a_known_journal_is_not_reopened_or_saved_over(self):
        jp = self.desk / "scenarios/scenarios_exact.jsonl"; recs = [json.loads(x) for x in jp.read_text().splitlines() if x.strip()]
        r4 = dict(recs[-1], schema="yuclaw.delta.scenario/4", version=recs[-1]["version"] + 1, prev=recs[-1]["digest"], seq=len(recs) + 1); r4.pop("digest"); r4["digest"] = w.digest(r4)
        with open(jp, "a") as f:
            f.write(json.dumps(r4, sort_keys=True) + "\n")
        before = jp.read_bytes()
        for lang in ("en", "fr"):
            s, h, _ = self.get(f"/workspace?company=TSTCO&sid={self.sid}&lang={lang}"); self.assertEqual(s, 409); self.assertIn('data-refusal="UNSUPPORTED_VERSION"', h); self.assertNotIn('name="a"', h)
            s, h, _ = self.post(f"/workspace/save?lang={lang}", {"lang": lang, "company": "TSTCO", "sid": self.sid, "name": "x", "a": "{}"}); self.assertEqual(s, 409); self.assertIn("UNSUPPORTED_VERSION", h)
        self.assertEqual(jp.read_bytes(), before)
        s, h, _ = self.get(f"/workspace?company=TSTCO&sid={self.sid}&v=1&lang=en"); self.assertEqual(s, 200, "the earlier version still opens")


if __name__ == "__main__":
    unittest.main()
