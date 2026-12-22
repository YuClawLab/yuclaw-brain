"""R03-9 rev2 §4/§5 at the watch-import boundary (FICTIONAL, isolated): a source rule's unit × scale must be exactly the
case unit (no silent thousands-as-millions, no CAD→USD conversion), and a thesis assumption that repeats a changed case
value must move with it explicitly (spec_path) — otherwise the draft would show a changed case with an unchanged result."""
import hashlib
import importlib.util
import json
import pathlib

import pytest

from v9.delta import thesis as T, watch_adapter as WA, workspace as w

_s = importlib.util.spec_from_file_location("wfix", pathlib.Path(__file__).with_name("test_v10_watch_adapter.py")); WF = importlib.util.module_from_spec(_s); _s.loader.exec_module(WF)
_c = importlib.util.spec_from_file_location("cfix", pathlib.Path(__file__).with_name("test_v10_changes.py")); CF = importlib.util.module_from_spec(_c); _c.loader.exec_module(CF)
URL = "https://fixture.invalid/S1/balance-2026-09-30.htm"


def _desk(tmp, field):
    c, s = CF.case_spec("S1"); c["accounts"][0]["opening"] = {"value": "100", "date": "2026-09-30"}
    s["origins"] = [o for o in s["origins"] if o["path"] != "opening_usable_cash"] + [{"path": "opening_usable_cash", "origin": "SOURCE", "ref": "fixture://S1/q3", "as_of": "2026-09-30", "quote": "cash 100 (fixture)"}]
    s["case"]["digest"] = w.digest(c); s.pop("spec_digest", None); s["spec_digest"] = T.spec_digest(s)
    st = T.ThesisStore(tmp / "desk/theses"); st.save_case(c); st.save(s, thesis_id="S1-T1", note="fixture")
    (tmp / "desk/changes").mkdir(parents=True, exist_ok=True)
    (tmp / "desk/changes/source_rules.json").write_text(json.dumps({"schema": WA.RULES_SCHEMA, "rules": [
        {"rule_id": "S1-cash", "entity": "S1", "thesis_ids": ["S1-T1"], "source_url": URL, "title": "S1 balance (fictional)", "case_as_of": "2026-07-31",
         "fields": [dict({"path": "accounts.0.opening.value", "pattern": r"cash at 30 September 2026 was \$([\d,]+)", "period": "POINT 2026-09-30"}, **field)]}]}))
    return tmp / "desk"


def _go(tmp, field, body):
    desk = _desk(tmp, field); WF._snapshot(tmp, "s1", body, url=URL)
    WF._report(tmp / "inbox", [WF.F("s1-balance", src=URL, fact="Fictional balance notice.")])
    out = WF._run(desk, tmp); f = next(x for r in out["reports"] for x in r.get("findings", []))
    return desk, f


@pytest.mark.parametrize("field,why", [({"unit": "USD thousands"}, "declare the scale"), ({"unit": "USD"}, "declare the scale"),
                                       ({"unit": "CAD millions"}, "no conversion method"), ({}, "no currency/scale"), ({"unit": "USD thousands", "scale": "0.01"}, "declare the scale")])
def test_unit_and_scale_must_be_explicit_and_exact(tmp_path, field, why):
    desk, f = _go(tmp_path, dict(field, spec_path="opening_usable_cash"), "<p>Fictional: cash at 30 September 2026 was $90,000.</p>")
    assert f["state"] == "NEEDS_INTERPRETATION" and why in f["reason"], f
    assert T.ThesisStore(desk / "theses").get("S1-T1")["version"] == 1                      # nothing recomputed


def test_mirrored_assumption_needs_spec_path_then_moves_with_the_case(tmp_path):
    desk, f = _go(tmp_path / "a", {"unit": "USD thousands", "scale": "0.001"}, "<p>Fictional: cash at 30 September 2026 was $90,000.</p>")
    assert f["state"] == "NEEDS_INTERPRETATION" and "opening_usable_cash repeats this case value" in f["reason"] and T.ThesisStore(desk / "theses").get("S1-T1")["version"] == 1
    desk, f = _go(tmp_path / "b", {"unit": "USD thousands", "scale": "0.001", "spec_path": "opening_usable_cash"}, "<p>Fictional: cash at 30 September 2026 was $90,000.</p>")
    st = T.ThesisStore(desk / "theses"); v1, v2 = st.get("S1-T1", 1), st.get("S1-T1")
    c2 = st.case(v2["spec"]["case"]["digest"])
    assert f["state"] == "COMPUTED_DRAFT" and v2["version"] == 2 and c2["accounts"][0]["opening"]["value"] in ("90", "90.000"), (f["state"], c2["accounts"][0]["opening"])
    assert str(v2["spec"]["base"]["opening_usable_cash"]) in ("90", "90.000") and next(o for o in v2["spec"]["origins"] if o["path"] == "opening_usable_cash")["ref"] == URL
    m1 = T.evaluate(v1["spec"], st.case(v1["spec"]["case"]["digest"]), T.engine_assumptions(v1["spec"]))["binding_margin"]
    m2 = T.evaluate(v2["spec"], c2, T.engine_assumptions(v2["spec"]))["binding_margin"]
    assert T._num(m1, "m") - T._num(m2, "m") == 10                                               # the condition moved by exactly the revision (100 → 90)
