"""R03-38 fa worker: regression tests for the internal review findings R0338-IR-01, -03, -05, -07 and -10 (fixed on the fa branch).
Each test fails on 582cbed9 and passes after the fix. Fictional practice workspace in a temp dir only; the synthetic documents and
calendars below are written by this test. Expected FX values come from Fraction arithmetic (evidence fa/EXPECTED_FX_INDEPENDENT.json)."""
import hashlib
import json
import os
import pathlib
import tempfile
import unittest
from fractions import Fraction

from v9.delta import batch as BA, citectx as CX, ctxbind as CB, desk as K, paycal as PC, practice as PR, project_view2 as PV2, research as R, revision_view as RV, rproject as P, srcindex as SI, srcrev as SR, tables as TB
from v9.delta.contracts import DeltaRefusal

EARLY = {"date": "2026-11-25", "calendar": "UTC_END_OF_DAY"}      # after S0 (2026-11-20), before S1 (2026-12-01T12:00Z)
LATE = {"date": "2026-12-05", "calendar": "UTC_END_OF_DAY"}


def tree(root) -> dict:
    out = {}
    for dp, dns, fns in os.walk(root):
        for n in dns + fns:
            p = pathlib.Path(dp) / n; s = p.stat(); out[str(p)] = (s.st_size, s.st_mtime_ns, p.is_dir())
    return out


class _Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.root = pathlib.Path(o["root"]); self.d = K.Desk(o["desk"])
        self.st = R.ResearchStore(self.d.root); self.f = PR.seed_f15(self.d, self.root); self.pid = self.f["project"]
        self.s0, self.s1 = self.f["documents"]["s0"], self.f["documents"]["s1"]

    def page(self, lang, **q):
        b = RV.v_revisions(self.d, lang, {k: [v] for k, v in dict(pid=self.pid, **q).items()}, "tok")
        return b.decode() if isinstance(b, bytes) else b

    def assoc_on(self, sha, raw, note):
        """A saved replacement association for 'Payment due' pinned to the exact document `sha` (no publication stated on the association)."""
        t, r, c = SR._locate(TB.extract(raw), "Payment due", [PR.F15_DUE])[0]; pp = CB.propose(raw, t, r, c)
        prop = {"state": "PROPOSED", "question": {"tid": "ZZ-PRACTICE (fictional, no question)", "version": 1},
                "citation": {"fact_id": "fact:ZZFX:payment-due (fictional)", "sha256": sha, "value": pp["value"]["value"], "unit": "USD_million", "quote": "Payment due"}, "proposal": pp, "dei_mapping": {}}
        body = CX.draft(prop, {"currency": "USD"}, use_source_mapping=False); body["note"] = note
        return CX.save(self.d, body, project=self.pid, name=f"Citation context: Payment due ({note})")

    def add_unpublished_copy(self):
        """S1's table with one extra caption line: new exact bytes whose index entry states NO publication time (retrieved before the cutoff)."""
        raw = (self.root / PR.SRC / "zzfx_s1.htm").read_bytes().replace(b"</body>", b"<p>synthetic copy (R03-38 fa)</p></body>")
        sha = hashlib.sha256(raw).hexdigest(); (self.root / PR.SRC / "zzfx_s1_nopub.htm").write_bytes(raw)
        ip = SI.index_path(self.d.root); idx = json.loads(ip.read_text())
        idx["documents"][sha] = {"bytes": len(raw), "derived_from": [], "events": [{"content_type": "text/html", "final_url": "https://fictional.invalid/zzfx/copy.htm", "log": "synthetic (R03-38 fa test)", "reconstructed": False,
                                                                                     "retrieved_at": "2026-11-21T01:00:00Z", "url": "https://fictional.invalid/zzfx/copy.htm"}],
                                 "media_type": "text/html", "paths": [f"{PR.SRC}/zzfx_s1_nopub.htm"], "roles": ["FIXTURE"], "sha256": sha, "publication": []}
        ip.write_text(json.dumps(idx, sort_keys=True)); return sha, raw


class AssociationCutoff(_Workspace):
    """R0338-IR-01: an association revision at a cutoff applies the document-mode availability rule to the new association's own document."""

    def test_document_published_after_the_cutoff_is_refused_in_preview_page_and_save(self):
        c1 = self.st.get(self.f["C1"]); c1n = self.assoc_on(self.s1, (self.root / PR.SRC / "zzfx_s1.htm").read_bytes(), "fictional context on S1")
        pv = SR.preview(self.d, c1, c1n, cutoff=EARLY, project=self.pid)
        self.assertEqual(pv["documents"]["new"]["availability"]["state"], "UNAVAILABLE")
        self.assertEqual((pv["save_blocked"] or {}).get("code"), "SRCREV_NOT_AVAILABLE_AT_CUTOFF")
        n0 = len(self.st.records())
        with self.assertRaises(DeltaRefusal) as cm:
            SR.save(self.d, pv, project=self.pid)
        self.assertEqual(cm.exception.code, "SRCREV_NOT_AVAILABLE_AT_CUTOFF"); self.assertEqual(len(R.ResearchStore(self.d.root).records()), n0)
        old_v, new_v = f'{c1["id"]}@{c1["revision"]}', f'{c1n["id"]}@{c1n["revision"]}'
        for lang in ("en", "fr"):
            html = self.page(lang, go="1", old=old_v, new=new_v, cutoff="2026-11-25")
            self.assertIn('data-save-blocked="SRCREV_NOT_AVAILABLE_AT_CUTOFF"', html); self.assertIn('data-save-offered="0"', html)
            self.assertNotIn("/project/revisions/save", html)
        before = tree(self.root)
        kind, code, _b = RV.post(self.d, "/project/revisions/save", {"pid": self.pid, "old": old_v, "new": new_v, "cutoff": "2026-11-25", "token": pv["logical_request"], "csrf": "tok"}, {}, "en", "tok")
        self.assertEqual((kind, code), ("html", 409)); self.assertEqual(tree(self.root), before)
        self.assertIsNone(SR.preview(self.d, c1, c1n, cutoff=LATE, project=self.pid)["save_blocked"])           # on/after publication: may be saved
        self.assertIsNone(SR.preview(self.d, c1, c1n, project=self.pid)["save_blocked"])                        # no cutoff: drafts as of now

    def test_unknown_publication_of_the_new_document_is_refused_at_any_cutoff(self):
        sha, raw = self.add_unpublished_copy(); c1 = self.st.get(self.f["C1"]); c1n = self.assoc_on(sha, raw, "fictional context on an undated copy")
        for cut in (EARLY, LATE):
            pv = SR.preview(self.d, c1, c1n, cutoff=cut, project=self.pid)
            self.assertEqual(pv["documents"]["new"]["availability"]["state"], "UNKNOWN")
            self.assertEqual(((pv["save_blocked"] or {}).get("code"), pv["save_blocked"]["state"]), ("SRCREV_NOT_AVAILABLE_AT_CUTOFF", "UNKNOWN"))
            n0 = len(self.st.records())
            with self.assertRaises(DeltaRefusal):
                SR.save(self.d, pv, project=self.pid)
            self.assertEqual(len(R.ResearchStore(self.d.root).records()), n0)


class AssociationNoChange(_Workspace):
    """R0338-IR-05: the same association version as old and new revises nothing (as document mode: SRCREV_NO_CHANGE)."""

    def test_same_version_is_refused_offers_no_save_and_writes_nothing(self):
        c1 = self.st.get(self.f["C1"]); v = f'{c1["id"]}@{c1["revision"]}'; before = tree(self.root)
        with self.assertRaises(DeltaRefusal) as cm:
            SR.preview(self.d, c1, c1, project=self.pid)
        self.assertEqual(cm.exception.code, "SRCREV_NO_CHANGE")
        for lang, words in (("en", "same version"), ("fr", "même version")):
            html = self.page(lang, go="1", old=v, new=v)
            self.assertIn('data-refused="SRCREV_NO_CHANGE"', html); self.assertIn('data-save-offered="0"', html); self.assertIn(words, html)
            self.assertNotIn("/project/revisions/save", html)
        kind, code, _b = RV.post(self.d, "/project/revisions/save", {"pid": self.pid, "old": v, "new": v, "cutoff": "", "token": "x", "csrf": "tok"}, {}, "fr", "tok")
        self.assertEqual(kind, "html"); self.assertEqual(tree(self.root), before)

    def test_a_new_version_with_an_identical_snapshot_is_also_no_change(self):
        c1 = self.st.get(self.f["C1"]); c1b = self.st.save("CITATION_CONTEXT", dict(c1["body"], note="only the note differs"), parent=c1, name="note only")
        with self.assertRaises(DeltaRefusal) as cm:
            SR.preview(self.d, c1, c1b, project=self.pid)
        self.assertEqual(cm.exception.code, "SRCREV_NO_CHANGE")


def _cal(amount, rate, conv, schema=PC.SCHEMA_EXACT):
    fx = {"rate": rate, "rate_date": "2027-01-09", "rate_source": "FICTIONAL", "convention": conv}
    return {"schema": schema, "currency": "USD", "unit": "USD", "fictional": True, "label": "FICTIONAL",
            "accounts": [{"key": "ops", "opening": "0", "allowed_uses": ["debt"], "restriction_basis": "SCENARIO_POLICY"}],
            "items": [{"id": "RC", "kind": "receipt", "status": "ASSUMED", "amount": amount, "account": "ops", "date": "2027-01-10", "currency": "CAD", "fx": fx},
                      {"id": "PAY", "kind": "payment", "status": "ASSUMED", "amount": "1", "use": "debt", "date": "2027-01-20"}]}


class ExportUnderTheCalendarContract(unittest.TestCase):
    """R0338-IR-03: the project export never writes a value the exact calendar refuses (10 CAD at 3 CAD per USD = 10/3)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        o = PR.init(pathlib.Path(self.tmp.name) / "p"); self.d = K.Desk(o["desk"]); self.r = P.create(self.d, name="FX export (fictional)", question="Is the receipt exported exactly?", cutoff="")

    def project_with(self, cal):
        sc = PC.save(self.d, cal, project=self.r["id"], name="FX calendar (fictional)")
        self.r = P.add_member(self.d, self.r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": "FX"}); return sc

    def test_non_terminating_conversion_is_exported_as_refused_never_as_a_long_decimal(self):
        for rate in ("3", "1.35"):                                                     # 10/3 and 200/27: no terminating decimal
            with self.subTest(rate=rate):
                with self.assertRaises(DeltaRefusal) as cm:
                    PC.run(_cal("10", rate, "from_per_to"))
                self.assertEqual(cm.exception.code, "CALC_PRECISION")
                with self.assertRaises(DeltaRefusal) as cm:
                    PC.expand(_cal("10", rate, "from_per_to"))
                self.assertEqual(cm.exception.code, "CALC_PRECISION")
        self.project_with(_cal("10", "3", "from_per_to")); rows = PV2.export_rows(self.d, self.r)
        self.assertEqual([(x["kind"], x["value"], x["transformation"], x["draft_state"]) for x in rows], [("calendar", "", "CALC_PRECISION_REFUSED", "REFUSED")])
        self.assertNotIn("3.333", PV2.to_csv_rows(rows).decode())
        for lang in ("en", "fr"):
            html = PV2.v_export(self.d, lang, {"pid": [self.r["id"]]}, "tok"); html = html.decode() if isinstance(html, bytes) else html
            self.assertIn('data-export-refused="CALC_PRECISION"', html)

    def test_terminating_conversions_keep_their_exact_values_and_legacy_keeps_its_rows(self):
        self.project_with(_cal("10", "1.35", "to_per_from")); self.project_with(_cal("10", "1.25", "from_per_to"))
        vals = [x["value"] for x in PV2.export_rows(self.d, self.r) if x["item"] == "RC"]
        self.assertEqual([Fraction(v) for v in vals], [Fraction(27, 2), Fraction(8)]); self.assertEqual(vals, ["13.5", "8"])
        leg = P.create(self.d, name="legacy (fictional)", question="q", cutoff=""); sc = PC.save(self.d, PR.calendar_period_payment())
        leg = P.add_member(self.d, leg, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": "Calendar"})
        self.assertEqual([(x["item"], x["value"], x["kind"]) for x in PV2.export_rows(self.d, leg)], [("payment", "100", "payment"), ("receipt", "80", "receipt")])


class FxPrecisionAndRateFormat(unittest.TestCase):
    """R0338-IR-07: the exact contract computes a terminating product exactly (no 28-digit ceiling); a rate with more than 12 decimals is
    a typed CALENDAR_INPUT refusal at validation, never an untyped error (a 500 page) during the run."""

    def test_long_terminating_product_is_exact(self):
        exp = Fraction("12345678901234567.89") * Fraction("1.123456789012")
        self.assertEqual(exp, Fraction(346745919413854598107918000617, 25000000000000))
        got = next(e for e in PC.run(_cal("12345678901234567.89", "1.123456789012", "to_per_from"))["expansion"]["events"] if e["id"] == "RC")["amount"]
        self.assertEqual(Fraction(got), exp); self.assertEqual(got, "13869836776554183.92431672002468")

    def test_legacy_calendar_keeps_its_recorded_28_digit_conversion(self):
        got = next(e for e in PC.expand(_cal("12345678901234567.89", "1.123456789012", "to_per_from", schema=PC.SCHEMA))["events"] if e["id"] == "RC")["amount"]
        self.assertEqual(got, "13869836776554183.92431672002")

    def test_rate_with_more_than_12_decimals_is_a_typed_input_refusal(self):
        c = _cal("10", "1.3612345678901234", "to_per_from")
        for fn in (PC.validate, PC.run):
            with self.assertRaises(DeltaRefusal) as cm:
                fn(c)
            self.assertEqual(cm.exception.code, "CALENDAR_INPUT"); self.assertIn("12 digits after the point", str(cm.exception))
        from v9.delta import project_view as V
        self.assertEqual(V.refusal(cm.exception, "fr"), V.REFUSALS_FR["CALENDAR_INPUT"])
        with self.assertRaises(DeltaRefusal) as cm:
            PC.validate(dict(_cal("10", "1.35", "to_per_from"), items=[dict(_cal("10", "1.35", "to_per_from")["items"][0], fx={"rate": "1.35", "rate_date": "2027-13-40", "rate_source": "FICTIONAL"})]))
        self.assertEqual(cm.exception.code, "CALENDAR_INPUT")


class BatchRetryRevision(unittest.TestCase):
    """R0338-IR-10: a batch completed on retry records the project revision its checkpoint was attached in, not the revision at retry time."""

    def test_completed_on_retry_after_a_later_project_edit_names_the_attach_revision(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); o = PR.init(pathlib.Path(tmp.name) / "p"); d = K.Desk(o["desk"])
        r = P.create(d, name="Period and payment", question="Does cash cover the February payment?", cutoff="")
        sc = PC.save(d, PR.calendar_period_payment()); r = P.add_member(d, r, {"kind": "SCHEDULE", "id": sc["id"], "rev": sc["revision"], "label": "Calendar"})
        rows = [{"id": "ok", "target": sc["id"], "item": "receipt", "field": "amount", "new": "60", "source": {"sha": o["documents"]["zznr_q3.htm"]}}]
        p = BA.preview(d, r, rows, ["ok"])
        with self.assertRaises(RuntimeError):
            BA.save(d, r, rows, ["ok"], p["preview_id"], fail_after="after_publish")
        attached = P.get(d, r["id"]); self.assertEqual(attached["revision"], r["revision"] + 1)
        P.set_meta(d, attached, notes="edited before the retry"); self.assertEqual(P.get(d, r["id"])["revision"], r["revision"] + 2)
        out = BA.save(d, r, rows, ["ok"], p["preview_id"])
        self.assertTrue(out["reused"]); self.assertTrue(out["batch"]["body"]["completed_on_retry"])
        self.assertEqual(out["batch"]["body"]["project_rev_after"], attached["revision"])
        again = BA.save(d, r, rows, ["ok"], p["preview_id"]); self.assertEqual(again["batch"]["revision"], out["batch"]["revision"])


if __name__ == "__main__":
    unittest.main()
