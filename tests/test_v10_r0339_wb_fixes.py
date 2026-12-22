"""R03-39 worker wb: regression tests for the defects found by the wb worker checks (historical cutoff, exact calendars, journals,
recovery caps). Each test fails on 26671a49 and passes after the repair. Fictional data in temp dirs only."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v9.delta import citectx as CX, ctxbind as CB, desk as K, operations as OP, paycal as PC, practice as PR, receipts as RC          # noqa: E402
from v9.delta import research as R, revision_view as RV, srcindex as SI, srcrev as SR, stress as S, stress_view as SV, tables as TB       # noqa: E402
from v9.delta import thesis_fixtures as F, watch_adapter as WA, workspace as w                                                          # noqa: E402
from v9.delta.contracts import DeltaRefusal                                                                                           # noqa: E402


def _tree(root):
    out = {}
    for dp, dns, fns in os.walk(root):
        for n in dns + fns:
            p = pathlib.Path(dp) / n; s = p.stat(); out[str(p)] = (s.st_size, s.st_mtime_ns)
    return out


def _cut(d):
    return {"date": d, "calendar": "UTC_END_OF_DAY"}


class _WS:
    """A fictional practice workspace with one extra document whose recorded publication the test controls."""

    def __init__(self, tc):
        tmp = tempfile.TemporaryDirectory(); tc.addCleanup(tmp.cleanup); o = PR.init(pathlib.Path(tmp.name) / "p")
        self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"]); self.st = R.ResearchStore(self.d.root); self.f = PR.seed_f15(self.d, self.root)
        self.pid = self.f["project"]; self.s0 = self.f["documents"]["s0"]

    def add(self, tag, pubs):
        url = "https://fictional.invalid/zzfx/obligations.htm"
        html = PR._doc(f"Fixture Co obligations ({tag}, synthetic R03-39 wb)", PR._t(PR.USD, [PR.F15_DUE], [["Interest received", "9"], ["Payment due", "28"], ["Service fee", "4"]]))
        b = html.encode(); sha = hashlib.sha256(b).hexdigest(); (self.root / PR.SRC / f"wb_{tag}.htm").write_bytes(b)
        ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text())
        idx["documents"][sha] = {"bytes": len(b), "derived_from": [], "events": [{"content_type": "text/html", "final_url": url, "log": "synthetic", "reconstructed": False, "retrieved_at": "2026-12-02T01:00:00Z", "url": url}],
                                 "media_type": "text/html", "paths": [f"{PR.SRC}/wb_{tag}.htm"], "roles": ["FIXTURE"], "sha256": sha, "publication": []}
        ip.write_text(json.dumps(idx, sort_keys=True)); self.set_pubs(sha, pubs); return sha, b

    def set_pubs(self, sha, pubs):
        ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text())
        idx["documents"][sha]["publication"] = [{"source_id": f"fictional:{sha[:8]}:{i}", "version": 1, "url": "https://fictional.invalid/zzfx/obligations.htm", "title": "t", "form": "FICTIONAL", "issuer": "fictional",
                                                 "accession": None, "published_at": p, "published_at_status": "OBSERVED", "rights": "FICTIONAL"} for i, p in enumerate(pubs)]
        ip.write_text(json.dumps(idx, sort_keys=True))

    def assoc(self, sha, raw):
        t, r, c = SR._locate(TB.extract(raw), "Payment due", [PR.F15_DUE])[0]; pp = CB.propose(raw, t, r, c)
        prop = {"state": "PROPOSED", "question": {"tid": "ZZ-PRACTICE (fictional, no question)", "version": 1}, "citation": {"fact_id": "fact:ZZFX:payment-due (fictional)", "sha256": sha, "value": pp["value"]["value"], "unit": "USD_million", "quote": "Payment due"},
                "proposal": pp, "dei_mapping": {}}
        return CX.save(self.d, CX.draft(prop, {"currency": "USD"}, use_source_mapping=False), project=self.pid, name="Citation context: Payment due (wb)")

    def preview(self, mode, sha, raw, cutoff):
        if mode == "DOC":
            return SR.preview_document(self.d, self.s0, sha, project=self.pid, cutoff=cutoff)
        return SR.preview(self.d, self.st.get(self.f["C1"]), self.assoc(sha, raw), cutoff=cutoff, project=self.pid)


def _avail(pv):
    return ((pv.get("documents") or {}).get("new") or {}).get("availability") or {}


class HistoricalCutoff(unittest.TestCase):
    def test_conflicting_publication_records_are_unknown_in_either_order(self):
        """R0339-WB-PUBCONFLICT: two OBSERVED publications on either side of the cutoff were decided by list order (AVAILABLE one way round,
        UNAVAILABLE the other)."""
        for pubs in (["2026-11-21T09:00:00Z", "2026-12-03T09:00:00Z"], ["2026-12-03T09:00:00Z", "2026-11-21T09:00:00Z"]):
            ws = _WS(self); sha, raw = ws.add("conflict", pubs); pv = ws.preview("DOC", sha, raw, _cut("2026-11-25"))
            self.assertEqual(_avail(pv).get("state"), "UNKNOWN", pubs); self.assertTrue(pv.get("save_blocked"), pubs)
        ws = _WS(self); sha, raw = ws.add("agree", ["2026-11-21T09:00:00Z", "2026-11-22T09:00:00Z"])
        self.assertEqual(_avail(ws.preview("DOC", sha, raw, _cut("2026-11-25"))).get("state"), "AVAILABLE")

    def test_stale_preview_after_a_publication_correction_saves_nothing(self):
        """R0339-WB-STALE-AVAIL: a preview made while the document read as published before the cutoff, saved after the publication record was
        corrected to after the cutoff, wrote the proposal (unsupported historical evidence) through the API and the direct POST."""
        for mode in ("DOC", "ASSOC"):
            ws = _WS(self); sha, raw = ws.add("stale", ["2026-12-01T09:00:00Z"]); pv = ws.preview(mode, sha, raw, _cut("2026-12-05"))
            self.assertEqual(_avail(pv).get("state"), "AVAILABLE"); ws.set_pubs(sha, ["2026-12-07T09:00:00Z"]); before = _tree(ws.root)
            with self.assertRaises(DeltaRefusal, msg=mode):
                SR.save(ws.d, pv, project=ws.pid)
            self.assertEqual(_tree(ws.root), before, mode)
        ws = _WS(self); sha, raw = ws.add("stale", ["2026-12-01T09:00:00Z"]); pv = ws.preview("DOC", sha, raw, _cut("2026-12-05")); ws.set_pubs(sha, ["2026-12-07T09:00:00Z"]); before = _tree(ws.root)
        f = {"pid": ws.pid, "cutoff": "2026-12-05", "token": pv["logical_request"], "csrf": "tok", "mode": "doc", "doc_old": ws.s0, "doc_new": sha}
        RV.post(ws.d, "/project/revisions/save", f, {}, "en", "tok"); self.assertEqual(_tree(ws.root), before)
        self.assertEqual(R.ResearchStore(ws.d.root).records("SOURCE_REVISION"), [])

    def test_fractional_second_publication_after_an_instant_cutoff(self):
        """R0339-WB-INSTANT: 23:59:59.500 was read as 23:59:59 and called AVAILABLE at a 23:59:59 cutoff."""
        self.assertEqual(SR.availability(SR.instant("2026-11-30T23:59:59.500Z"), {"utc": "2026-11-30T23:59:59Z"})["state"], "UNAVAILABLE")
        self.assertEqual(SR.availability(SR.instant("2026-11-30T23:59:59Z"), {"utc": "2026-11-30T23:59:59Z"})["state"], "AVAILABLE")
        self.assertEqual(SR.availability(SR.instant("2026-11-30T23:59:59.500Z"), _cut("2026-11-30"))["state"], "AVAILABLE")

    def test_association_mode_records_the_availability_it_checked(self):
        """R0339-WB-ASSOC-AVAIL: association-mode previews checked the cutoff but recorded no availability, so the saved proposal did not say
        on which publication its historical support rested."""
        ws = _WS(self); sha, raw = ws.add("assoc", ["2026-12-01T09:00:00Z"]); pv = ws.preview("ASSOC", sha, raw, _cut("2026-12-05"))
        self.assertEqual((pv.get("availability") or {}).get("new", {}).get("state"), "AVAILABLE")


def _cal(items):
    return {"schema": PC.SCHEMA_EXACT, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL wb", "items": items,
            "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}]}


def _rc(conv=None):
    fx = {"rate": "1.25", "rate_date": "2027-01-09", "rate_source": "FICTIONAL"} | ({"convention": conv} if conv else {})
    return {"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": "10", "account": "ops", "date": "2027-01-10", "label": "receipt", "currency": "CAD", "fx": fx}


class ExactCalendars(unittest.TestCase):
    def test_a_new_cross_currency_calendar_must_state_the_quotation_direction(self):
        """R0339-WB-FX-AMBIG: 1.25 with no convention was saved and multiplied (12.5); read the other way it is 8. A new save is refused."""
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); d = K.Desk(PR.init(pathlib.Path(t.name) / "p")["desk"])
        pay = {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "8", "use": "debt", "date": "2027-01-20", "label": "payment"}
        n0 = len(R.ResearchStore(d.root).records())
        with self.assertRaises(DeltaRefusal) as cm:
            PC.save(d, _cal([_rc(), pay]), name="no convention (fictional)")
        self.assertEqual(cm.exception.code, "CALENDAR_INPUT"); self.assertEqual(len(R.ResearchStore(d.root).records()), n0)
        for conv, end in (("from_per_to", "0"), ("to_per_from", "4.5")):
            PC.save(d, _cal([_rc(conv), pay]), name=f"{conv} (fictional)"); self.assertEqual(PC.run(_cal([_rc(conv), pay]))["worst"]["end_total"], end)


def _damage_interior(p):
    ls = p.read_bytes().split(b"\n"); ls[0] = b'{"broken interior'; p.write_bytes(b"\n".join(ls))


class Journals(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = pathlib.Path(t.name)

    def test_research_journal_survives_a_write_killed_inside_a_multibyte_character(self):
        """R0339-WB-JOURNAL (J03): the torn tail was decoded before it was cut, so every earlier record became unreadable."""
        st = R.ResearchStore(self.t / "r"); st.save("NOTE", {"text": "first"}, name="n1"); st.save("NOTE", {"text": "ééé €€€ 日本語"}, name="n2")
        b = st.path.read_bytes(); st.path.write_bytes(b[:b.rindex("€".encode()) + 1])
        self.assertEqual(len(st.records()), 1); st.save("NOTE", {"text": "third"}, name="n3"); self.assertEqual([r["body"]["text"] for r in st.records()], ["first", "third"])

    def test_research_whole_last_record_without_newline_is_not_glued_onto(self):
        """R0339-WB-JOURNAL (J04): the next save was appended to the same line, and the journal stopped reading (history lost)."""
        st = R.ResearchStore(self.t / "r"); st.save("NOTE", {"text": "a"}, name="n1"); st.save("NOTE", {"text": "b"}, name="n2"); st.path.write_bytes(st.path.read_bytes()[:-1])
        st.save("NOTE", {"text": "c"}, name="n3"); self.assertEqual([r["body"]["text"] for r in st.records()], ["a", "b", "c"])

    def test_interior_damage_is_refused_and_never_appended_over(self):
        """R0339-WB-JOURNAL (J06): the operations log skipped a broken interior line silently, and it, the watch events and the protection
        receipts appended new records after the damage."""
        log = OP.OperationLog(self.t / "ops"); log.start("BATCH_CHECKPOINT", {"x": 1}, label="a"); log.start("BATCH_CHECKPOINT", {"x": 2}, label="b"); _damage_interior(log.path); dmg = log.path.read_bytes()
        with self.assertRaises(DeltaRefusal) as cm:
            log.all_states()
        self.assertEqual(cm.exception.code, "JOURNAL_DAMAGED")
        with self.assertRaises(DeltaRefusal):
            log.start("BATCH_CHECKPOINT", {"x": 3}, label="c")
        self.assertEqual(log.path.read_bytes(), dmg)
        ev = WA.Events(self.t / "w"); ev.append({"event_key": "e1"}); ev.append({"event_key": "e2"}); _damage_interior(ev.path); dmg = ev.path.read_bytes()
        with self.assertRaises(DeltaRefusal):
            ev.append({"event_key": "e3"})
        self.assertEqual(ev.path.read_bytes(), dmg)
        root = self.t / "rc"; root.mkdir()
        rec = lambda i: RC.record(root, {"schema": RC.SCHEMA, "observed_at": "2026-12-10T00:00:00Z", "build": {"record_sha256": "a" * 64}, "checked_by": "worker check", "checks": [{"check": f"c{i}", "pass": True}]})      # noqa: E731
        rec(1); rec(2); _damage_interior(root / RC.FILE); dmg = (root / RC.FILE).read_bytes()
        with self.assertRaises(DeltaRefusal) as cm:
            rec(3)
        self.assertEqual(cm.exception.code, "PROTECTION_RECEIPT"); self.assertEqual((root / RC.FILE).read_bytes(), dmg)

    def test_a_complete_line_that_is_not_an_object_is_typed_damage(self):
        """R0339-WB-JOURNAL (J07b): `[1, 2, 3]` was read as a record by some stores (writers then crashed with TypeError) and raised untyped
        errors in others."""
        ss = S.StressStore(self.t / "s"); ss.save({"thesis_id": "X", "spec_digest": "1"}, note="a"); ss.path.write_bytes(ss.path.read_bytes() + b"[1, 2, 3]\n")
        with self.assertRaises(DeltaRefusal) as cm:
            ss.records()
        self.assertEqual(cm.exception.code, "JOURNAL_DAMAGED")
        st = R.ResearchStore(self.t / "r"); st.save("NOTE", {"text": "a"}, name="n1"); st.path.write_bytes(st.path.read_bytes() + b"[1, 2, 3]\n")
        with self.assertRaises(DeltaRefusal) as cm:
            st.records()
        self.assertEqual(cm.exception.code, "JOURNAL_DAMAGED")

    def test_scenario_store_refuses_a_complete_invalid_last_record_instead_of_dropping_it(self):
        """R0339-WB-JOURNAL (J07a/J07c): a parseable last record without its newline that broke the chain was silently dropped and moved aside."""
        from test_v10_r0336_units import case, inputs
        for tail in ("tamper", "array"):
            sc = w.ScenarioStore(self.t / f"scen_{tail}"); c_ = case("USD units; shares"); sc.save(c_, "s", inputs()); sc.save(c_, "s", inputs(op=2000000))
            p = next(x for x in (sc.path_typed, sc.path_exact, sc.path) if x.exists()); ls = p.read_bytes().rstrip(b"\n").split(b"\n")
            if tail == "tamper":
                r_ = json.loads(ls[-1]); r_["digest"] = "0" * 64; ls[-1] = json.dumps(r_, sort_keys=True).encode(); dmg = b"\n".join(ls)
            else:
                dmg = b"\n".join(ls) + b"\n[1, 2, 3]"
            p.write_bytes(dmg)
            with self.assertRaises(DeltaRefusal, msg=tail):
                sc.records()
            with self.assertRaises(DeltaRefusal, msg=tail):
                sc.save(c_, "s", inputs(op=3000000))
            self.assertEqual(p.read_bytes(), dmg, tail); self.assertEqual([x for x in p.parent.iterdir() if ".interrupted-" in x.name], [], tail)


def _lev(i, amt):
    return {"id": f"L{i}", "kind": "ADDITIONAL_OPERATING_CASH", "label": {"en": f"+{amt}", "fr": f"+{amt}"}, "amount": str(amt), "date": "2027-06-30", "binding": {"origin": "ASSUMPTION", "note": {"en": "FICTIONAL", "fr": "FICTIF"}}}


class RecoveryCaps(unittest.TestCase):
    def test_combination_cap_is_in_the_structure_and_the_text(self):
        """R0339-WB-COMBO-CAP: with nine combinable levers the domain said "all subsets of the 6 combinable levers" and the page said
        "Smallest sets"; the cap and whether minimality is established were not in the returned structure."""
        rv = S.ledger_recovery_sets(F.timing_ledger(), [_lev(i, 1) for i in range(1, 7)] + [_lev(7, 14), _lev(8, 2), _lev(9, 25)])
        self.assertEqual((rv["cap"], rv["combinable_listed"], rv["combined"], rv["minimality"]), (6, 9, 6, "AMONG_TESTED_COMBINATIONS_ONLY"))
        self.assertIn("first 6 of the 9", rv["domain"]["en"]); self.assertIn("6 premiers des 9", rv["domain"]["fr"])
        for lang in ("en", "fr"):
            h = SV.combinations_table(rv, lang, "FICT units"); self.assertNotIn("Smallest", h); self.assertNotIn("Plus petits", h); self.assertIn('data-minimality="AMONG_TESTED_COMBINATIONS_ONLY"', h)
        full = S.ledger_recovery_sets(F.timing_ledger(), [_lev(i, 4) for i in range(1, 7)])
        self.assertEqual((full["complete"], full["minimality"]), (True, "ESTABLISHED_FOR_THE_LISTED_LEVERS"))

    def test_single_lever_comparison_lists_levers_past_the_cap(self):
        """R0339-WB-LEVER-CAP: ledger_recovery() and recovery() compared the first eight levers and dropped the rest without a word."""
        r = S.ledger_recovery(F.timing_ledger(), [_lev(i, 1) for i in range(1, 11)])
        self.assertEqual(len(r["rows"]), 8); self.assertFalse(r["complete"]); self.assertEqual([x["id"] for x in r["not_evaluated"]], ["L9", "L10"])
        self.assertEqual({x["status"] for x in r["not_evaluated"]}, {"NOT_EVALUATED_LIMIT"})
        ok = S.ledger_recovery(F.timing_ledger(), [_lev(i, 1) for i in range(1, 4)]); self.assertTrue(ok["complete"]); self.assertEqual(ok["not_evaluated"], [])


if __name__ == "__main__":
    unittest.main()
