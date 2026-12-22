"""V10 R03 C5 exposure layer: identity, partial coverage, overlap compatibility, comparison basis. Fictional rows."""
import pytest
from v9.delta import etf
from v9.delta.contracts import DeltaRefusal

CSV = '﻿Fund Holdings as of,"Nov 2, 2026"\n \nTicker,Name,Sector,Asset Class,Market Value,Weight (%),Notional Value,Shares,Price,Location,Exchange,Currency,FX Rate,Market Currency\n' \
      '"AAA","ALPHA CO","Energy","Equity","1","60.00","1","1","1","Canada","Toronto Stock Exchange","CAD","1.00","CAD"\n' \
      '"BBB","BETA CO","Energy","Equity","1","39.90","1","1","1","United States","New York Stock Exchange Inc.","CAD","1.39","USD"\n' \
      '"CAD","CAD CASH","Cash","Cash","1","0.10","1","1","1","Canada","-","CAD","1.00","CAD"\n'


def card(t, h, structure="physical_equity"):
    return {"schema": etf.CARD_SCHEMA, "ticker": t, "listing_id": f"XTSE:{t}:CAD", "trading_currency": "CAD", "structure": structure, "fees": [{"component": "MER", "value_percent": "0.6", "period": "x"}], "holdings": h}


def test_valuation_currency_is_not_trading_currency():
    h = etf.parse_blackrock_csv(CSV)
    b = etf.line_identity(h["rows"][1])
    assert b["valuation_currency"] == "CAD" and b["trading_currency"] == "USD" and b["mic"] == "XNYS" and not b["tsx_cad_line"]
    assert etf.line_identity(h["rows"][0])["tsx_cad_line"] and etf.line_identity(h["rows"][2])["status"] == "NOT_A_LISTED_EQUITY_LINE"


def test_look_through_split_and_dual_listing_single_issuer():
    h = etf.parse_blackrock_csv(CSV)
    keys = {"AAA": "cik:1", "BBB": "cik:1"}                                  # one issuer listed twice → one exposure
    lt = etf.look_through(card("XAA", h), "cik:1", keys, {"cik:1"})
    assert lt["weight"] == "99.90" and lt["modeled_weight"] == "99.90" and lt["cash_and_other_weight"] == "0.10"
    lt2 = etf.look_through(card("XAA", h), "cik:1", {"AAA": "cik:1"}, set())
    assert (lt2["weight"], lt2["unmodeled_weight"], lt2["unmatched_weight"]) == ("60.00", "60.00", "39.90")


def test_partial_holdings_never_rescaled():
    p = etf.partial_holdings("2025-11-30", [{"name": "A", "weight": "12.1", "ticker": None, "asset_class": "Equity"}, {"name": "B", "weight": "8.3", "ticker": None, "asset_class": "Equity"}], 12, "ETF_FACTS_TOP_10")
    lt = etf.look_through(card("ZZZ", p), "k:a", {"A": "k:a"}, set())
    assert lt["weight"] == "12.1" and lt["not_shown_weight"] == "79.6" and lt["completeness"] == "PARTIAL"
    assert etf.concentration(p)["note"].startswith("partial")
    bad = card("ZZZ", dict(p, weight_total="100"))
    with pytest.raises(DeltaRefusal):
        etf.check_card(bad)


def test_overlap_requires_same_date_complete_physical():
    h = etf.parse_blackrock_csv(CSV); keys = {"AAA": "cik:1", "BBB": "cik:2"}
    ok = etf.overlap(card("X1", h), card("X2", h), keys)
    assert ok["status"] == "COMPUTED" and ok["overlap_percent"] == "99.90"           # independent: min(60,60)+min(39.9,39.9)
    later = dict(h, as_of="2026-11-03")
    assert etf.overlap(card("X1", h), card("X2", later), keys)["status"] == "REFUSED"
    assert etf.overlap(card("X1", h), card("X2", h, "synthetic_total_return_swap"), keys)["status"] == "REFUSED"
    part = etf.partial_holdings("2026-11-02", h["rows"][:1], 2, "TOP")
    assert etf.overlap(card("X1", h), card("X2", part), keys)["status"] == "REFUSED"


def test_missing_holdings_and_comparison_basis():
    nh = dict(card("HXE", None), holdings=None, holdings_unavailable="HTTP 403")
    assert etf.look_through(nh, "cik:1", {}, set())["status"] == "NO_HOLDINGS"
    a = dict(card("X1", None), performance={"basis_key": "NAV_TR|YTD|CAD|2026-11-02", "value": "59.17"})
    b = dict(card("X2", None), performance={"basis_key": "PRICE|YTD|CAD|2026-10-31", "value": "12.0"})
    assert etf.compare([a, b])["ranking"]["status"] == "REFUSED"
    assert etf.compare([a, dict(a, ticker="X3")])["ranking"]["status"] == "SAME_BASIS"
    with pytest.raises(DeltaRefusal):
        etf.compare([a, a, a, a])


def test_non_tsx_or_non_cad_card_refused():
    c = card("ABC", None); c["listing_id"] = "XNYS:ABC:USD"; c["trading_currency"] = "USD"
    with pytest.raises(DeltaRefusal):
        etf.check_card(c)
    c2 = card("ABC", None); c2["fees"] = [{"component": "MER", "value_percent": "0.6"}]
    with pytest.raises(DeltaRefusal):
        etf.check_card(c2)
