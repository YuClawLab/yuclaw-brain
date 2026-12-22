"""R03-51 lead (W-J-01, part 1 of 3: byte corruption inside a well-formed line). A saved research record carries record_digest since R03-11
(sha256 of the canonical record without id, created_at and the digest itself). Before R03-51 a byte change that kept the line valid JSON
(an amount 100 -> 900, a renamed field) read silently as a genuine record. Now such a line is JOURNAL_DAMAGED (nothing skipped, nothing written),
and a whole, unchanged journal reads exactly as before. Expected digests are recomputed here with hashlib, not taken from the product."""
import hashlib
import json

import pytest

from v9.delta import research as R
from v9.delta.contracts import DeltaRefusal


def _canon_digest(rec: dict) -> str:
    core = {k: v for k, v in rec.items() if k not in ("id", "created_at", "record_digest")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _store(tmp_path):
    desk = tmp_path / "desk"; desk.mkdir(); R.mark_isolated(desk, "test")
    st = R.ResearchStore(desk)
    a = st.save("NOTE", {"text": "cash 100 at 2026-01-31", "amount": "100"}, name="first")
    b = st.save("NOTE", {"text": "second note", "amount": "7"}, name="second")
    return desk, st, a, b


def test_saved_digest_is_the_documented_canonical_digest(tmp_path):
    _, st, a, b = _store(tmp_path)
    for rec in st.records():
        assert rec["record_digest"] == _canon_digest(rec)


def test_whole_journal_reads_as_before(tmp_path):
    _, st, a, b = _store(tmp_path)
    got = st.records()
    assert [r["id"] for r in got] == [a["id"], b["id"]]
    assert got[0]["body"]["amount"] == "100"


@pytest.mark.parametrize("old,new", [('"amount": "100"', '"amount": "900"'), ('"name": "second"', '"name": "secord"'), ('"is_owner_decision": false', '"is_owner_decision": true')])
def test_changed_bytes_in_a_valid_line_are_refused_not_read(tmp_path, old, new):
    desk, st, a, b = _store(tmp_path)
    p = desk / "review" / "research.jsonl"; raw = p.read_text()
    assert old in raw
    p.write_text(raw.replace(old, new, 1)); before = p.read_bytes()
    with pytest.raises(DeltaRefusal) as ei:
        st.records()
    assert ei.value.code == "JOURNAL_DAMAGED"
    with pytest.raises(DeltaRefusal):
        st.save("NOTE", {"text": "third"}, name="third")
    assert p.read_bytes() == before                                   # nothing written, nothing moved


def test_a_removed_digest_is_refused(tmp_path):
    desk, st, a, b = _store(tmp_path)
    p = desk / "review" / "research.jsonl"; lines = p.read_text().splitlines()
    r = json.loads(lines[0]); del r["record_digest"]; lines[0] = json.dumps(r, sort_keys=True, ensure_ascii=False)
    p.write_text("\n".join(lines) + "\n")
    with pytest.raises(DeltaRefusal) as ei:
        st.records()
    assert ei.value.code == "JOURNAL_DAMAGED"
