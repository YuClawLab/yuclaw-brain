"""R03-39 lead: regressions for the R03-39 internal review findings (Claude review, not Codex). FICTIONAL practice data in temp dirs only.

IR-01 a company link dated at a research cutoff never rests on fund holdings (or a newer company document) published after it: save and
      recheck are refused, nothing written; a later cutoff still saves.
IR-02 one saved question of a later spec version does not refuse every company's question pages; only that question is refused by name.
IR-03 a save on a research journal with a damaged interior line AND a torn tail changes nothing (the refusal says so truthfully).
IR-04 a payment-calendar edit from a page opened before another revision was saved is refused (CALENDAR_NEWER_SAVED), nothing written.
IR-05 a stored JSON file emptied to zero bytes answers the typed RECORD_MALFORMED page, not a user-input refusal.
IR-06/10 French refusals for SCENARIO_STORE and CALC_PRECISION state the same cause as English.
IR-07 an FX rate with no stated quotation is carried to a new version only for the same (calendar currency, item currency) pair.
IR-09 the catalog company card says its saved links could not be read (typed), never shows a damaged store as 'no saved link'.
(IR-08 is in test_v10_r0339_lead_second_tab.py.)"""
import copy
import json
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_v10_r0339_wa_errors import Base, tree  # noqa: E402
from v9.delta import desk as K, etf_view as EV, practice as PR, project_view2 as PV2, research as R, thesis_view as TV  # noqa: E402
from v9.delta.contracts import DeltaRefusal  # noqa: E402


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(pathlib.Path(root).rglob("*")) if p.is_file()}


class Seeded(Base):
    """The wa HTTP harness on a workspace seeded with the funding fixtures (F/Q holdings, a project)."""
    def setUp(self):
        super().setUp()
        self.srv.shutdown(); self.srv.server_close()
        import shutil
        import threading
        from v9.delta.web import DeltaServer
        shutil.rmtree(self.ws); PR.init(self.ws); self.E = PR.seed_funding(self.ws)["E"]; self.desk = self.ws / "desk"
        self.srv = DeltaServer(self.ws / "research/ledger", self.ws / "out", port=0, desk_dir=self.desk)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


class LinkCutoff(Seeded):
    def test_ir01_link_at_a_cutoff_never_rests_on_later_holdings(self):
        pid = self.E["project"]; d = K.Desk(self.desk); st = R.ResearchStore(d.root)
        s, _, _ = self.post("/project/etf/save?lang=en", {"pid": pid, "fund": "F", "company": "Q", "cutoff": "2027-01-10"}); self.assertEqual(s, 303)
        lk = [r for r in st.current("COMPANY_LINK") if r["body"].get("project") == pid][-1]
        old = st.get(self.E["holdings"]["F"]); nb = json.loads(json.dumps(old["body"]))
        nb["as_of"] = "2027-01-31"; nb["source"]["publication"] = {"date": "2027-02-20", "calendar": "UTC_END_OF_DAY"}
        nb["positions"] = [{"type": "DIRECT_EQUITY", "issuer": "Q", "weight": "0.30"}, {"type": "UNKNOWN", "weight": "0.70"}]
        st.save("ETF_HOLDINGS", nb, parent=old, name="Holdings of F (fictional, published 2027-02-20)")
        x = EV.recheck(d, pid, lk["id"], {"pid": [pid], "act": ["recheck"], "rec": [lk["id"]]})
        self.assertEqual(x["blocked"], "RECHECK_NOT_AVAILABLE_AT_CUTOFF"); self.assertEqual(x["view"]["root_not_available_by_cutoff"], "UNAVAILABLE")
        self.assertEqual(x["view"]["direct"], []); self.assertTrue(any("F_NOT_AVAILABLE_BY_CUTOFF" in w_ for u in x["view"]["unresolved"] for w_ in u["why"]))
        for lang in ("en", "fr"):
            before = tree(self.ws)
            s, page, _ = self.post(f"/project/etf/recheck?lang={lang}", {"pid": pid, "act": "recheck", "rec": lk["id"], "rev": str(lk["revision"]), "token": x.get("token", ""), "ack": "1"})
            self.assertNotEqual(s, 303); self.assertEqual(tree(self.ws), before)
            s, page, _ = self.post(f"/project/etf/save?lang={lang}", {"pid": pid, "fund": "F", "company": "Q", "cutoff": "2027-01-10"})
            self.assertEqual(s, 409); self.assertEqual(tree(self.ws), before)
            self.assertIn("ne sont pas établis comme publiés à la date limite" if lang == "fr" else "not shown to be published by the research cutoff", page)
        self.assertEqual([r["revision"] for r in st.history(lk["id"])], [1])
        s, _, _ = self.post("/project/etf/save?lang=en", {"pid": pid, "fund": "F", "company": "Q", "cutoff": "2027-02-20"}); self.assertEqual(s, 303)   # on or after publication: saved
        s, _, _ = self.post("/project/etf/save?lang=en", {"pid": pid, "fund": "F", "company": "Q"}); self.assertEqual(s, 303)                           # no cutoff: as of now


class Journal(unittest.TestCase):
    def test_ir03_interior_damage_plus_torn_tail_changes_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); st = R.ResearchStore(d.root)
            st.save("NOTE", {"text": "one"}, name="n1"); st.save("NOTE", {"text": "two"}, name="n2")
            p = st.path; ls = p.read_bytes().split(b"\n"); ls.insert(1, b'{"kind": "NOTE", not json'); p.write_bytes(b"\n".join(ls) + b'{"schema": "x", "te')
            before = snapshot(p.parent)
            with self.assertRaises(DeltaRefusal) as cm:
                st.save("NOTE", {"text": "must not be written"}, name="n3")
            self.assertEqual(cm.exception.code, "JOURNAL_DAMAGED"); self.assertIn("kept as it is", str(cm.exception))
            self.assertEqual(snapshot(p.parent), before)


class Calendar(unittest.TestCase):
    def test_ir04_second_tab_calendar_edit_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); seeds = PR.seed_financing(o["root"]); d = K.Desk(o["desk"]); st = R.ResearchStore(d.root)
            pid = seeds["A"]["project"]; sc = seeds["A"]["calendars"][0]
            page = PV2.v_calendar(d, "en", {"pid": [pid], "sc": [sc]}, "c"); page = page.decode() if isinstance(page, bytes) else page
            latest = re.search(r'name="latest" value="(\d+)"', page).group(1); rev = st.history(sc)[-1]["revision"]
            item = PV2.V.PC_cal(st.history(sc)[-1])["items"][0]["id"]
            form = {"csrf": "c", "pid": pid, "sc": sc, "rev": str(rev), "latest": latest}
            PV2.post(d, "/project/calendar/save", dict(form, **{f"d_{item}": "2027-06-30", f"a_{item}": "60"}), {}, "en", "c")   # tab B
            n = len(st.history(sc)); self.assertEqual(n, rev + 1)
            before = snapshot(o["desk"])
            for lang in ("en", "fr"):
                out = PV2.post(d, "/project/calendar/save", dict(form, **{f"d_{item}": "2027-06-30", f"a_{item}": "50"}), {}, lang, "c")          # tab A, opened before tab B saved
                txt = out[2].decode() if isinstance(out, tuple) else str(out)
                self.assertEqual(out[1], 409); self.assertIn("une révision plus récente" if lang == "fr" else f"a newer revision (r{n})", txt)
            self.assertEqual(snapshot(o["desk"]), before); self.assertEqual(len(st.history(sc)), n)
            self.assertEqual([i["amount"] for i in PV2.V.PC_cal(st.history(sc)[-1])["items"] if i["id"] == item], ["60"])
            missing = PV2.post(d, "/project/calendar/save", {"csrf": "c", "pid": pid, "sc": sc, "rev": str(n), f"d_{item}": "2027-06-30", f"a_{item}": "70"}, {}, "en", "c")
            self.assertEqual(missing[1], 409); self.assertIn("does not say which saved revision", missing[2].decode()); self.assertEqual(len(st.history(sc)), n)


class Thesis(Seeded):
    def test_ir02_one_later_version_question_does_not_refuse_other_companies(self):
        d = K.Desk(self.desk); st = TV.store_for(d)
        src = st.get("ZZCP-T1"); spec = copy.deepcopy(src["spec"]); spec["schema"] = "yuclaw.thesis.spec/5"; spec.pop("spec_digest", None)
        st.save(spec, thesis_id="ZZCP-T9", note="later-version record (fictional)")
        for path in ("/thesis?company=ZZNR&lang=en", "/thesis?company=ZZNR&lang=fr", "/thesis?company=ZZCP&lang=en"):
            self.assertEqual(self.get(path)[0], 200, path)
        s, page, _ = self.get("/thesis?company=ZZCP&tid=ZZCP-T9&lang=en"); self.assertEqual(s, 409); self.assertIn("UNSUPPORTED_VERSION", page); self.assertIn("ZZCP-T9", page)


class Errors(Seeded):
    def test_ir05_empty_stored_json_is_a_stored_fault(self):
        import json as _j
        from v9.delta.web import _stored_fault
        self.assertTrue(_stored_fault(_j.JSONDecodeError("Expecting value", "", 0), {"company": "X", "note": ""}))
        self.assertFalse(_stored_fault(_j.JSONDecodeError("Expecting value", "{x", 1), {"a": "{x"}))

    def test_ir06_ir10_french_states_the_same_cause(self):
        name = DeltaRefusal("SCENARIO_STORE", "scenario name: 1–80 letters, digits, spaces and . , ' ( ) & / + -")
        fr = K.refusal_plain(name, "fr"); self.assertIn("nom du scénario", fr); self.assertIn("1 à 80", fr); self.assertNotIn("ne peut pas être utilisé", fr)
        for en, word in (("a boolean is not an amount", "booléenne"), ("a binary floating-point value is not an exact amount", "virgule flottante"), ("a rational amount has a zero denominator", "dénominateur nul"),
                         ("1/3 has no terminating decimal form; nothing was rounded", "1/3")):
            fr = K.refusal_plain(DeltaRefusal("CALC_PRECISION", en), "fr"); self.assertIn(word, fr); self.assertNotIn("anglais", fr)
            self.assertNotIn("n’a pas de décimale finie : selon", fr)                    # the earlier code-only meaning (always 'no finite decimal')


class FxPair(unittest.TestCase):
    def test_ir07_unstated_quotation_not_carried_to_another_pair(self):
        from v9.delta import paycal as PC
        with tempfile.TemporaryDirectory() as t:
            o = PR.init(pathlib.Path(t) / "w"); d = K.Desk(o["desk"]); st = R.ResearchStore(d.root)
            c = {"schema": PC.NEW_CALENDAR_SCHEMA, "fictional": True, "currency": "USD", "unit": "USD millions", "label": "FICTIONAL FX", "entity": "ZZ Example Co",
                 "accounts": [{"key": "ops", "label": "Usable cash", "opening": "100", "allowed_uses": ["debt", "operations"], "restriction_basis": "IMPLEMENTATION_LIMIT"}], "horizon_end": "2028-03-31",
                 "items": [{"id": "P1", "kind": "payment", "date": "2027-03-31", "amount": "135", "currency": "CAD", "use": "debt", "label": "CAD payment", "status": "ASSUMED",
                            "fx": {"rate": "0.74", "rate_date": "2027-03-01", "rate_source": "fictional"}}]}
            old = st.save("SCHEDULE", c | {"project": None}, name="recorded unstated (fictional)")
            same = PC.save(d, copy.deepcopy(c), parent=old, name="same pair")                 # unchanged pair: carried (recorded reading)
            for change in ({"item": "EUR"}, {"cal": "CAD", "item": "USD"}):
                nv = copy.deepcopy(c); nv["items"][0]["currency"] = change["item"]
                if "cal" in change:
                    nv["currency"] = change["cal"]; nv["unit"] = "CAD millions"
                n = len(st.history(old["id"]))
                with self.assertRaises(DeltaRefusal) as cm:
                    PC.save(d, nv, parent=st.history(old["id"])[-1], name="pair changed")
                self.assertEqual(cm.exception.code, "CALENDAR_INPUT"); self.assertEqual(len(st.history(old["id"])), n)
            self.assertEqual(same["revision"], 2)


class CardLinks(Seeded):
    def test_ir09_damaged_store_is_stated_on_the_company_card(self):
        pid = self.E["project"]
        s, _, _ = self.post("/project/etf/save?lang=en", {"pid": pid, "fund": "F", "company": "Q"}); self.assertEqual(s, 303)
        f = self.desk / "review/research.jsonl"; ls = f.read_bytes().split(b"\n"); ls[1] = b'{"kind": "NOTE", damaged'; f.write_bytes(b"\n".join(ls))
        for lang in ("en", "fr"):
            s, page, _ = self.get(f"/canada/company?t=ZZNR&lang={lang}")
            self.assertEqual(s, 200); self.assertIn('data-saved-links="UNREADABLE"', page); self.assertIn("JOURNAL_DAMAGED", page)
            self.assertIn("ce qui ne veut pas dire qu’il n’y en a pas" if lang == "fr" else "does not mean there are none", page)


if __name__ == "__main__":
    unittest.main()
