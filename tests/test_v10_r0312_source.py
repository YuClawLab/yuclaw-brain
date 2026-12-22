"""R03-12 W2: a citation opens the version it refers to. Oracles F1 and F2 from tests/data/r0312_oracles.json; identities are fictional.
Real-citation checks at the end use the real desk read-only, through an isolated copy."""
import hashlib
import html
import http.client
import json
import os
import pathlib
import re
import shutil
import threading
import urllib.parse

import pytest

from v9.delta import desk as K, source_view as SV, srcindex as SI
from v9.delta.contracts import DeltaRefusal

try:
    import ym_fx_g3 as YF
except ImportError:                                                     # imported as tests.<module> with only the repo root on sys.path
    from tests import ym_fx_g3 as YF

ORACLES = json.loads((pathlib.Path(__file__).parent / "data/r0312_oracles.json").read_text())
RUN = pathlib.Path("/nonexistent/yuclaw-test-home/yuclaw_test_archive/20261029/run")
F1 = ORACLES["F1_same_url_different_bytes"]
A, B = (F1[k]["text"].encode() for k in ("snapshot_a", "snapshot_b"))
sha = lambda b: hashlib.sha256(b).hexdigest()


def _archive(root, name, url, raw, retrieved_at):
    d = root / "v10/sources" / name; d.mkdir(parents=True)
    (d / "doc.htm").write_bytes(raw)
    (d / "FETCH.json").write_text(json.dumps({"documents": [{"name": "doc.htm", "url": url, "status": "RETRIEVED", "sha256": sha(raw), "retrieved_at": retrieved_at}]}))


def _desk(root):
    (root / "desk/changes").mkdir(parents=True); (root / "desk/scenarios").mkdir(); (root / "desk/theses").mkdir()
    (root / "desk/DESK.json").write_text(json.dumps({"companies": {}, "pools": {}}))
    return K.Desk(root / "desk")


@pytest.fixture
def two(tmp_path):
    d = _desk(tmp_path); _archive(tmp_path, "a", F1["url"], A, F1["snapshot_a"]["retrieved_at"]); _archive(tmp_path, "b", F1["url"], B, F1["snapshot_b"]["retrieved_at"])
    return d, tmp_path


@pytest.mark.parametrize("flip", [False, True])
def test_f1_pinned_citation_opens_those_bytes_whatever_the_retrieval_order(tmp_path, flip):
    d = _desk(tmp_path); ta, tb = F1["snapshot_a"]["retrieved_at"], F1["snapshot_b"]["retrieved_at"]
    if flip:
        ta, tb = tb, ta
    _archive(tmp_path, "z" if flip else "a", F1["url"], A, ta); _archive(tmp_path, "a" if flip else "b", F1["url"], B, tb)
    r = SV.reference(d, F1["url"], None, sha(A))
    assert r["status"] == "ARCHIVED" and r["_text"] == F1["pinned_to_a_opens"] and r["sha256"] == sha(A) and r["pin"] == {"state": "PINNED", "sha256": sha(A), "basis": "CITING_LINK"} and r["other_versions"] == [sha(B)]


def test_f1_a_reference_with_no_hash_is_ambiguous_and_opens_nothing(two):
    d, _t = two
    r = SV.reference(d, F1["url"], "Cash")
    assert r["status"] == "UNPINNED" and r["pin"]["state"] == F1["unpinned_state"] and "_text" not in r and sorted(c["sha256"] for c in r["candidates"]) == sorted([sha(A), sha(B)])
    assert {c["sha256"]: c["quote_occurrences"] for c in r["candidates"]} == {sha(A): 1, sha(B): 1}          # a quotation found in both distinguishes nothing
    assert json.loads(SV.export(r))["pin"]["state"] == F1["unpinned_state"]


def test_f1_removing_the_pinned_snapshot_never_falls_back_to_the_other(two):
    d, t = two
    shutil.rmtree(t / "v10/sources/a")
    r = SV.reference(d, F1["url"], "Cash", sha(A))
    assert r["status"] == F1["after_removing_a_state"] and "_text" not in r and r["other_versions"] == [sha(B)]


def test_one_unpinned_copy_is_shown_but_labelled_unbound(tmp_path):
    d = _desk(tmp_path); _archive(tmp_path, "a", F1["url"], A, F1["snapshot_a"]["retrieved_at"])
    r = SV.reference(d, F1["url"], "Cash 100")
    assert r["status"] == "ARCHIVED" and r["pin"]["state"] == "UNPINNED_ONE_COPY" and r["pin"]["basis"] is None and r["location"]["status"] == "EXACT"


def test_changed_bytes_under_a_logged_hash_are_a_mismatch_not_a_pending_source(two):
    d, t = two
    (t / "v10/sources/a/doc.htm").write_bytes(b"Cash 999")
    r = SV.reference(d, F1["url"], "Cash", sha(A))
    assert r["status"] == "PIN_BYTES_MISMATCH" and "_text" not in r


def test_no_archive_at_all_is_source_pending(tmp_path):
    assert SV.reference(_desk(tmp_path), "https://fictional.invalid/none.htm", "x")["status"] == "SOURCE_PENDING"


@pytest.mark.parametrize("bad", ["../../etc/passwd", "A" * 64, "abc", "/etc/passwd"])
def test_a_hash_parameter_is_never_a_path(two, bad):
    with pytest.raises(DeltaRefusal, match="64 lowercase"):
        SV.reference(two[0], F1["url"], None, bad)


F2 = ORACLES["F2_repeated_text"]
DOC2 = ("<p>Report</p><table><caption>" + F2["table_1"]["caption"] + "</caption><tr><th>Item</th><th>" + F2["table_1"]["header"] + "</th></tr><tr><td>Capital expenditures</td><td>25</td></tr></table>"
        "<table><caption>" + F2["table_2"]["caption"] + "</caption><tr><th>Item</th><th>" + F2["table_2"]["header"] + "</th></tr><tr><td>Capital expenditures</td><td>25</td></tr></table>").encode()


def test_f2_repeated_quotation_needs_a_selected_occurrence(tmp_path):
    d = _desk(tmp_path); _archive(tmp_path, "a", "https://fictional.invalid/r2.htm", DOC2, "2026-11-09T01:00:00Z")
    r = SV.reference(d, "https://fictional.invalid/r2.htm", F2["quote"], sha(DOC2))
    assert r["location"]["status"] == F2["no_selection_state"] and r["location"]["occurrences"] == F2["occurrences"] and "char_start" not in r["location"]
    one, two_ = [SV.reference(d, "https://fictional.invalid/r2.htm", F2["quote"], sha(DOC2), occ=k)["location"] for k in (1, 2)]
    assert one["status"] == two_["status"] == "EXACT_SELECTED" and one["char_start"] < two_["char_start"] and one["occurrence_id"] != two_["occurrence_id"]
    assert SV.reference(d, "https://fictional.invalid/r2.htm", F2["quote"], sha(DOC2), occ=3)["location"]["status"] == "OCCURRENCE_OUT_OF_RANGE"


def test_a_quotation_longer_than_a_link_cannot_become_an_exact_match(two):
    d, _t = two; q = "Cash 100" + "x" * 2000
    u = urllib.parse.urlsplit(SV.href("en", F1["url"], q, sha=sha(A))); p = urllib.parse.parse_qs(u.query)
    assert len(p["q"][0]) == 400 and p["qh"][0] == sha(q.encode()) and p["qn"][0] == str(len(q))
    short = "Cash 100"
    r = SV.reference(d, F1["url"], short, sha(A), quote_sha=sha(q.encode()), quote_len=len(q))
    assert r["location"]["status"] == "QUOTE_INCOMPLETE" and "char_start" not in r["location"]


def test_a_quotation_within_the_link_limit_travels_whole():
    q = "y" * SV.QUOTE_LINK_MAX
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(SV.href("en", F1["url"], q)).query)["q"][0] == q


def test_a_stored_locator_replays_or_reports_why_not(tmp_path):
    from v9.delta import passages as P
    d = _desk(tmp_path); raw = b"<p>Cash 100 and later Cash 100</p>"; v = P.text_view(raw); loc = P.locate(v, "Cash 100", occurrence=2)
    b = {"text_view_sha256": v["sha256"], "byte_start": loc["byte_start"], "byte_end": loc["byte_end"]}
    got = SV._locate(v, "Cash 100", None, b, None, None)
    assert got["status"] == "EXACT_SELECTED" and got["occurrence"] == 2 and got["basis"] == "STORED_LOCATOR"
    assert SV._locate(v, "Cash 100", None, b | {"text_view_sha256": "0" * 64}, None, None)["status"] == "DERIVATIVE_CHANGED"
    assert SV._locate(v, "Cash 100", None, b | {"byte_start": 2, "byte_end": 10}, None, None)["status"] == "LOCATOR_MISMATCH"


def test_a_fuzzy_suggestion_stays_a_suggestion(tmp_path):
    d = _desk(tmp_path); raw = b"<p>Total capital expenditures for the period were 1,234 million dollars overall</p>"; _archive(tmp_path, "a", "https://fictional.invalid/f.htm", raw, "2026-11-09T01:00:00Z")
    q = "Total capital expenditures for the period were 1,235 million dollars overall"
    assert SV.reference(d, "https://fictional.invalid/f.htm", q, sha(raw))["location"]["status"] == "LOCATION_UNAVAILABLE"
    page = SV.v_source(d, "en", {"url": ["https://fictional.invalid/f.htm"], "q": [q], "sha": [sha(raw)]}).decode()
    assert "<mark>" not in page and "unverified suggestions" in page


# ---------------------------------------------------------------- the page itself, over HTTP
@pytest.fixture
def server(two):
    from v9.delta import web
    d, t = two
    (t / "research/ledger").mkdir(parents=True); (t / "o").mkdir()
    s = web.DeltaServer(str(t / "research/ledger"), str(t / "o"), port=0, desk_dir=str(t / "desk")); threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s, d, t
    s.shutdown()


def _get(s, p):
    c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=30); c.request("GET", p, headers={"Host": "127.0.0.1"}); r = c.getresponse()
    return r.status, r.read().decode("utf-8", "replace")


def test_f1_language_switch_download_and_links_keep_the_pin(server):
    s, _d, _t = server
    for lang in F1["languages"]:
        st, page = _get(s, SV.href(lang, F1["url"], "Cash 100", sha=sha(A)))
        assert st == 200 and "Cash 100" in html.unescape(page) and "Cash 160" not in html.unescape(page) and "<mark>" in page
        other = "fr" if lang == "en" else "en"
        sw = [html.unescape(x) for x in re.findall(r'href="([^"]+)"[^>]*lang="%s"' % other, page)]
        assert sw and all(sha(A) in x for x in sw), sw
        dl = [html.unescape(x) for x in re.findall(r'href="(/source\.json[^"]+)"', page)]
        st, js = _get(s, dl[0]); doc = json.loads(js)
        assert st == 200 and doc["sha256"] == sha(A) and doc["pin"]["state"] == "PINNED" and "_text" not in doc


def test_pages_explain_each_state_in_plain_words(server):
    s, _d, t = server
    assert "does not say which version" in _get(s, SV.href("en", F1["url"], "Cash"))[1]
    assert "ne précise pas quelle version" in _get(s, SV.href("fr", F1["url"], "Cash"))[1]
    shutil.rmtree(t / "v10/sources/a")
    page = _get(s, SV.href("en", F1["url"], "Cash", sha=sha(A)))[1]
    assert "Source file missing" in page and "Cash 160" not in page


def test_untrusted_quotation_is_escaped(server):
    s, _d, _t = server
    page = _get(s, SV.href("en", F1["url"], "<script>alert(1)</script>", sha=sha(A)))[1]
    assert "<script>alert" not in page and "&lt;script&gt;" in page


def test_return_link_accepts_only_local_desk_paths(server):
    s, _d, _t = server
    ok = _get(s, SV.href("en", F1["url"], "Cash 100", sha=sha(A), ret="/thesis?tid=X&lang=en"))[1]
    assert "Back to where you were" in ok
    for bad in ("https://evil.invalid/", "//evil.invalid/x", "/etc/passwd", "javascript:alert(1)"):
        assert "Back to where you were" not in _get(s, SV.href("en", F1["url"], "Cash 100", sha=sha(A), ret=bad))[1]


# ---------------------------------------------------------------- real citations (the real desk is copied, never written)
@pytest.mark.skipif(os.environ.get("YUCLAW_TESTS_PRIVATE_DATA") != "1" or not (RUN / "v10/sources/index_r0312/SOURCE_INDEX.json").exists(),
                    reason="REAL_RECORD_PROPERTY: named real ledger facts (CNQ cash, AMD nine-month CFO) and the real review overlay; read only under YUCLAW_TESTS_PRIVATE_DATA=1. Synthetic twins: TestSyntheticTwins")
class TestReal:
    @pytest.fixture(scope="class")
    def desk(self):
        return K.Desk(RUN / "desk")

    def test_a_ledger_fact_opens_its_own_bytes_at_its_recorded_position(self, desk):
        r = SV.reference(desk, None, None, None, fact_id="fact:CNQ:cash.20260930")
        led = SI.ledger_records(RUN / "research/ledger/delta.jsonl"); f = led["facts"]["fact:CNQ:cash.20260930"]
        assert r["status"] == "ARCHIVED" and r["pin"]["basis"] == "LEDGER_FACT" and r["sha256"] == led["sources"][f["source_id"]][f["source_version"]]["sha256"]
        assert r["location"]["status"] in ("EXACT", "EXACT_SELECTED") and r["location"]["basis"] == "STORED_LOCATOR" and r["_text"][r["location"]["char_start"]:r["location"]["char_end"]] == f["locator"]["quote"]

    def test_a_filing_outside_the_fetch_logs_is_now_reachable_by_its_hash(self, desk):
        r = SV.reference(desk, None, None, None, fact_id="fact:AMD:cfo.9m.2026")
        assert r["status"] == "ARCHIVED" and r["location"]["status"] in ("EXACT", "EXACT_SELECTED") and r["publication"]["published_at_status"] == "OBSERVED"

    def test_citation_without_a_pin_stays_unpinned_on_the_real_review_item(self, desk):
        ov = json.loads((RUN / "desk/review/overlay.json").read_text())
        p = next(x for x in ov["items"]["CNQ-T2:U-capex"]["passages"] if x.get("url"))
        assert SV.reference(desk, p["url"], p["quote"])["pin"]["state"] == "UNPINNED_ONE_COPY"


class TestSyntheticTwins:
    """R03-44 ym: the same three properties on the fictional evidence workspace (tests/ym_fx_g3.py): a fictional ledger fact bound to
    the fictional Q3 report by its byte range; a fictional filing that is in the source index but in no fetch log, reached through its
    ledger fact; and the fictional review overlay passage that names a URL with one archived copy but no hash."""
    @pytest.fixture(scope="class")
    def ws(self, tmp_path_factory):
        SI._cache.clear()
        return YF.evidence_root(tmp_path_factory.mktemp("g3src"))

    def test_a_ledger_fact_opens_its_own_bytes_at_its_recorded_position(self, ws):
        root, desk = ws
        r = SV.reference(desk, None, None, None, fact_id=YF.FACT_CASH)
        led = SI.ledger_records(root / "research/ledger/delta.jsonl"); f = led["facts"][YF.FACT_CASH]
        assert r["status"] == "ARCHIVED" and r["pin"]["basis"] == "LEDGER_FACT" and r["sha256"] == led["sources"][f["source_id"]][f["source_version"]]["sha256"]
        assert r["location"]["status"] in ("EXACT", "EXACT_SELECTED") and r["location"]["basis"] == "STORED_LOCATOR" and r["_text"][r["location"]["char_start"]:r["location"]["char_end"]] == f["locator"]["quote"]

    def test_a_filing_outside_the_fetch_logs_is_now_reachable_by_its_hash(self, ws):
        root, desk = ws
        from v9.delta import watch_adapter as WA
        assert not WA.all_snapshots(YF.URL["nolog"], SV.roots(desk))                      # no fetch log knows it
        r = SV.reference(desk, None, None, None, fact_id=YF.FACT_CFO)
        assert r["status"] == "ARCHIVED" and r["location"]["status"] in ("EXACT", "EXACT_SELECTED") and r["publication"]["published_at_status"] == "OBSERVED"

    def test_citation_without_a_pin_stays_unpinned_on_the_real_review_item(self, ws):
        root, desk = ws
        ov = json.loads((root / "desk/review/overlay.json").read_text())
        p = next(x for x in ov["items"]["ZZNR-T2:U-capex"]["passages"] if x.get("url"))
        assert SV.reference(desk, p["url"], p["quote"])["pin"]["state"] == "UNPINNED_ONE_COPY"
