"""Catalog observation selection: stale concepts cannot supply old periods; CAD trading never changes USD reporting."""
from v9.delta import catalog_obs as C

FACTS = {"ifrs-full": {"PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities": {"units": {"CAD": [
             {"start": "2020-01-01", "end": "2020-12-31", "val": 811000000, "form": "40-F", "accn": "old", "filed": "2021-02-09", "fp": "FY"}]}},
         "LongtermBorrowings": {"units": {"CAD": [{"end": "2025-12-31", "val": 9014000000, "form": "40-F", "accn": "new", "filed": "2026-02-26", "fp": "FY"},
                                                  {"end": "2021-12-31", "val": 1, "form": "40-F", "accn": "older", "filed": "2022-03-01", "fp": "FY"}]}}}}


def test_stale_annual_concept_is_not_used():
    capex = [("ifrs-full", "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities")]
    assert C.pick_current(FACTS, capex, annual=True) is None                  # the 2020 value (the v4 CVE defect) is refused


def test_current_balance_selected_and_older_one_ignored():
    got = C.pick_current(FACTS, [("ifrs-full", "LongtermBorrowings")], annual=False)
    assert got and got[3]["accn"] == "new" and got[3]["end"] == "2025-12-31"


def test_cad_listing_does_not_change_usd_reporting():
    card = {"listing": {"listing_id": "XTSE:IVN:CAD"}, "reporting_currency": "USD (MD&A introduction)", "observations": [{"what": "cash", "unit": "USD m"}]}
    assert C.reporting_is_independent_of_listing(card) == []
    card["observations"].append({"what": "cash in CAD", "unit": "CAD m"})
    assert C.reporting_is_independent_of_listing(card)
