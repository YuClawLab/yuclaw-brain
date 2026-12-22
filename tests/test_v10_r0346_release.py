"""R03-46 regression cases. Fictional data only."""
import copy
import subprocess
import sys

import pytest

from v9.delta import (desk, etf, etfrel as er, etf_view, fcontrol, financing,
                      financing_view, fplan, holdings_view, prep, routing, rproject)
from v9.delta.contracts import DeltaRefusal


def holding(*weights):
    return dict(schema=er.SCHEMA, fund="F", as_of="2026-12-01", coverage="COMPLETE",
                weight_basis="NAV", identity=dict(exchange="XTSE", trading_currency="CAD", share_class="a"),
                positions=[dict(type="DIRECT_EQUITY", weight=w, issuer="Synthetic") for w in weights])


@pytest.mark.parametrize("weights", [(".6", ".6"), (".2", ".2"), ("-.15",), ("1.01",)])
def test_legacy_overlap_is_refused_without_rewriting(weights):
    a = holding(*weights)
    old = copy.deepcopy(a)
    result = er.overlap(a, holding(".6"))
    assert result["status"] == "REFUSED" and "overlap" not in result and a == old
    for lang in ("en", "fr"):
        assert etf_view.ov_reasons(result, lang)
    card = dict(ticker="F", structure="physical_equity", holdings=dict(
        completeness="COMPLETE", as_of=a["as_of"],
        rows=[dict(ticker="SY", exchange="XTSE", weight=str(float(w)*100)) for w in weights]))
    assert etf.overlap(card, card, {})["status"] == "REFUSED"


def test_distinct_lots_and_partial():
    a = holding(".2", ".4")
    for i,p in enumerate(a["positions"]):
        p["lot_id"] = str(i)
    assert er.overlap(a, holding(".7"))["overlap"] == "0.6"
    assert er.overlap(dict(a,coverage="PARTIAL"),a)["status"] == "REFUSED"


def test_document_preview_save_and_bilingual_overlap(tmp_path):
    root = tmp_path / "fictional"
    prep.init(root,label="Synthetic")
    doc = tmp_path / "doc.html"
    doc.write_text("<p>Holdings at 2026-12-01</p><p>Mock common 60.0%</p><p>Capital commitments 25</p>")
    sha = prep.add_document(root,doc,ticker="MOCK",name="Fictional",url="fictional:test/doc",
                            published="2026-12-01",retrieved="2026-12-01T16:00:00Z",title="Fictional",form="FICTIONAL")["sha256"]
    d = desk.Desk(root/"desk")
    pid = rproject.create(d,name="Fictional",question="Test")["id"]
    good = "DIRECT_EQUITY | 60 | Mock | Mock common 60.0%"
    q = dict(pid=pid,sha=sha,mode="LINES",fund="A",mic="XTSE",cls="units",ccy="CAD",map="Mock=Issuer",
             asof="2026-12-01",asofq="Holdings at 2026-12-01",basis="NAV",cov="COMPLETE",lines=good)
    for invalid,code in [(good+"\n"+good,"DUPLICATE_LINE"),(good.replace("60 |","-15 |"),"INVALID_WEIGHT"),
                         (good.replace("Mock common 60.0%","Capital commitments 25"),"WEIGHT_QUOTE")]:
        with pytest.raises(DeltaRefusal) as ex:
            holdings_view.snapshot(d,dict(q,lines=invalid))
        assert ex.value.code == code
    for f in ("A","B"):
        form = dict(q,fund=f)
        form["token"] = holdings_view._token(holdings_view.snapshot(d,form))
        assert holdings_view.post(d,"/project/holdings/save",form,{},"en","synthetic")[0] == "redirect"
    for lang in ("en","fr"):
        page = etf_view.v_etf(d,lang,dict(pid=[pid],ov=["1"],ova=["A"],ovb=["B"]),"synthetic")
        assert 'data-overlap="0.6"' in str(page)


@pytest.mark.parametrize("receipt,state", [(2,"SHORT_WHEN_DUE"),(6,"ORDER_DEPENDENT")])
def test_full_payment_is_distinct_from_amount(receipt,state):
    p = dict(schema=fplan.SCHEMA,semantics=fplan.NEW_DRAFT_SEMANTICS,money_unit="USD millions",entity="Synthetic",currency="USD",
             opening=dict(as_of="2027-01-01",pools=[dict(key="B",amount="4",permitted_uses="ANY")]),
             obligations=[dict(id="D",amount="10",origin="ASSUMPTION",use="debt",date="2027-01-06")],
             receipts=[dict(id="R",amount=str(receipt),date="2027-01-06",origin="ASSUMPTION",permitted_uses="ANY")],
             actions=[],instruments=[],facilities=[],horizon_end="2027-01-31")
    result = fplan.run(p)
    assert result["obligation_states"]["D"] == state
    if receipt == 2:
        assert result["prior_order_digest"] == "e2d8afef9ac07f8cab6cf81adc64892d3d82064cd78c1243b97a694466d63f1c"
        assert fcontrol.controlling(result,p)["classification"] == "FAILED_OBLIGATION"
        assert result["partial_payment_varies"] == ["D"]


def request(available,heading="Debt"):
    return routing.request("CHOOSE_FILING_SECTION",source_digest="7"*64,source_available_at=available,
                           cutoff="2026-12-12T16:00:00Z",entity="Fictional",options=[dict(id="D",label=heading)],
                           criteria=dict(heading_patterns=["^Debt$"]),policy=dict(allow_model=True,provider="offline-fixture",
                           model_version="fixture/1",max_operations=1))


@pytest.mark.parametrize("stamp,ok", [("2026-12-12T16:01:00Z",False),("2026-12-13T00:00:00+08:00",True),
    ("2026-12-12T10:00:00-08:00",False),("2026-12-12",False),("2026-12-11",True),("2026-12-12T15:00",False),
    ("2026-12-12T16:00:00.000001Z",False),("invalid",False)])
def test_time_boundary(stamp,ok):
    req = request(stamp)
    result = routing.Router().route(req)
    assert result["status"] == ("SELECTED" if ok else "REJECTED_STALE_BINDING")
    assert routing.verify_response(req,result)


@pytest.mark.parametrize("mode", ["cancel","missing","budget"])
def test_fallback_integrity(mode):
    provider = routing.OfflineRouteFixture({})
    engine = routing.Router(providers={} if mode=="missing" else {provider.name:provider})
    engine.calls = int(mode=="budget")
    req = request("2026-12-11","Other")
    result = engine.route(req,cancel=lambda:mode=="cancel")
    assert result["status"]=="ABSTAINED" and not provider.seen
    assert routing.verify_response(req,result) and routing.verify_response(req,engine.route(req))
    assert not routing.verify_response(req,dict(result,model_step="different"))


def test_labels():
    for fields in financing.KIND_FIELDS.values():
        for lang in ("en","fr"):
            assert all(f in financing_view.TERM_LABELS for f in fields)
            assert "_" not in financing_view._term_names(fields,lang)


def test_practice(tmp_path):
    folder = tmp_path / "demo"
    cmd = [sys.executable,"-B","-m","v9.delta","practice-init",str(folder),"--action-sources"]
    assert subprocess.run(cmd,capture_output=True).returncode == 1 and not folder.exists()
    run = subprocess.run(cmd+["--question-journey","--financing","--funding"],capture_output=True)
    assert run.returncode == 0, run.stderr
