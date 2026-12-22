"""SEC EDGAR adapter for the delta layer — parsers first. Reuses v8.workbench.ingest (truthful SEC_USER_AGENT required,
https on allow-listed hosts only, bounded bodies). Adds: a disk cache keyed by URL, conservative pacing (default ≥1.0 s
between requests, far inside the published 10 req/s limit), at most two retries with backoff, submissions-index parsing
(latest annual/interim filings at a cutoff), and a deterministic companyfacts (XBRL frames) → Fact adapter whose
locator is the XBRL concept + accession. Lack of SEC access blocks a fetch, not the rest of the workflow."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import time
import urllib.error
from datetime import datetime, timezone

from v8.workbench import ingest
from v9.delta.contracts import DeltaRefusal, MONEY_UNIT, SHARE_UNIT

ANNUAL_FORMS = ("10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A")
INTERIM_FORMS = ("10-Q", "10-Q/A", "6-K")
MIN_INTERVAL = 1.0
MAX_RETRIES = 2
_last = [0.0]


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pace():
    wait = MIN_INTERVAL - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.monotonic()


class Cache:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.root.mkdir(parents=True, exist_ok=True)

    def _key(self, url: str) -> pathlib.Path:
        return self.root / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".bin")

    def get(self, url: str) -> dict | None:
        p = self._key(url); m = p.with_suffix(".meta.json")
        if p.exists() and m.exists():
            meta = json.loads(m.read_text()); body = p.read_bytes()
            if hashlib.sha256(body).hexdigest() == meta["sha256"]:
                return dict(meta, body=body, cache_hit=True)
        return None

    def put(self, rec: dict):
        p = self._key(rec["url"]); p.write_bytes(rec["body"])
        p.with_suffix(".meta.json").write_text(json.dumps({k: v for k, v in rec.items() if k != "body"}, indent=1))


def fetch(url: str, cache: Cache | None = None, *, max_bytes: int = ingest.MAX_BYTES, log=None) -> dict:
    """Bounded, paced, cached GET through v8.workbench.ingest.fetch. Transient failures retry at most twice with backoff;
    HTTP 4xx and size refusals are deterministic and surface at once as DeltaRefusal(SEC_FETCH)."""
    if cache is not None:
        hit = cache.get(url)
        if hit:
            return hit
    from v9.delta import controls
    if controls.offline():
        raise DeltaRefusal("DEFERRED_OFFLINE", "offline mode permits only cached filings")
    attempt = 0
    while True:
        _pace()
        try:
            rec = ingest.fetch(url, max_bytes=max_bytes)
            rec["cache_hit"] = False
            if cache is not None:
                cache.put(rec)
            if log is not None:
                log.append({"url": url, "status": rec["status"], "bytes": rec["bytes"], "sha256": rec["sha256"], "retrieved_at": rec["retrieved_at"], "attempts": attempt + 1})
            return rec
        except ingest.IngestError as exc:
            msg = str(exc); transient = ("fetch failed" in msg) or ("HTTP 429" in msg) or ("HTTP 5" in msg)
            if log is not None:
                log.append({"url": url, "error": msg, "attempt": attempt + 1, "at": _ts()})
            if not transient or attempt >= MAX_RETRIES:
                raise DeltaRefusal("SEC_FETCH", msg) from None
            attempt += 1; time.sleep(2.0 * attempt)


def submissions_url(cik: int) -> str:
    return f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"


def companyfacts_url(cik: int) -> str:
    return f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json"


def doc_url(cik: int, accession: str, primary_document: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{primary_document}"


def filings(sub: dict) -> list[dict]:
    """Flatten the submissions 'recent' table into rows."""
    r = sub["filings"]["recent"]; n = len(r["accessionNumber"]); rows = []
    for i in range(n):
        rows.append({"accession": r["accessionNumber"][i], "form": r["form"][i], "filing_date": r["filingDate"][i], "report_date": r["reportDate"][i] or None,
                     "acceptance": r["acceptanceDateTime"][i], "primary_document": r["primaryDocument"][i], "primary_description": r["primaryDocDescription"][i],
                     "is_xbrl": bool(r["isXBRL"][i]), "is_inline_xbrl": bool(r["isInlineXBRL"][i]), "size": r["size"][i]})
    return rows


def latest(sub: dict, forms: tuple, cutoff_date: str, *, originals_only: bool = True) -> dict | None:
    """Most recent ORIGINAL filing of one of `forms` with filing_date <= cutoff (YYYY-MM-DD). An amendment (/A) is often a
    partial document (Part III, an exhibit, a cover page) and never replaces the original report; amendments are listed by
    amendments_after(). Publication = filing_date; the economic period = report_date; both are kept apart. A filing after
    the cutoff is not 'available' for the task."""
    cands = [f for f in filings(sub) if f["form"] in forms and f["filing_date"] <= cutoff_date and (not originals_only or not f["form"].endswith("/A"))]
    return max(cands, key=lambda f: (f["filing_date"], f["acceptance"])) if cands else None


def amendments_after(sub: dict, original: dict | None, cutoff_date: str) -> list[dict]:
    """Amendments of the SAME report (same form family and same report period) filed on/after `original` and on/before the
    cutoff — to be read and classified, never silently merged or ignored."""
    if original is None:
        return []
    return [f for f in filings(sub) if f["form"] == original["form"] + "/A" and f["report_date"] == original["report_date"] and original["filing_date"] <= f["filing_date"] <= cutoff_date]


def prior_period_amendments(sub: dict, cutoff_date: str, *, since: str) -> list[dict]:
    """Amendments of EARLIER annual/interim reports filed in [since, cutoff]: they can restate comparatives the current
    report relies on, so they are listed separately from same-period amendments."""
    forms = tuple(f + "/A" for f in ANNUAL_FORMS + INTERIM_FORMS if not f.endswith("/A"))
    latest_ann = latest(sub, ANNUAL_FORMS, cutoff_date)
    return [f for f in filings(sub) if f["form"] in forms and since <= f["filing_date"] <= cutoff_date and not (latest_ann and f["report_date"] == latest_ann["report_date"] and f["form"] == latest_ann["form"] + "/A")]


AMENDMENT_CLASSES = ("FINANCIAL_RESTATEMENT", "NARRATIVE_CORRECTION", "GOVERNANCE_PART_III", "EXHIBIT_ONLY", "FINANCIAL_STATEMENTS_INCLUDED", "UNKNOWN_REVIEW_REQUIRED")
MODEL_USE = {"FINANCIAL_RESTATEMENT": "restated periods: values from the earlier filing are superseded by the restatement; comparatives must come from the amendment",
             "NARRATIVE_CORRECTION": "facts from the corrected sections must come from the amendment; the original financial statements stand",
             "GOVERNANCE_PART_III": "the original report stays the financial source; the amendment adds governance items only",
             "EXHIBIT_ONLY": "the original report stays the financial source; the amendment adds exhibits only",
             "FINANCIAL_STATEMENTS_INCLUDED": "statements are included without a stated restatement: compare with the original before use",
             "UNKNOWN_REVIEW_REQUIRED": "explanatory note not recognised: read before using either filing"}


def classify_amendment(raw: bytes) -> dict:
    """Classify an amendment from its explanatory note (exact quote + byte range), not from words anywhere in the document."""
    import re as _re
    from v9.delta import passages
    v = passages.text_view(raw); t = v["text"]
    m = _re.search(r"(?i)explanatory note", t)
    note = t[m.start():m.start() + 2500] if m else ""
    has_auditor = "Report of Independent Registered Public Accounting Firm" in t
    items = sorted(set(_re.findall(r"Item \d+[A-C]?", note)))
    if _re.search(r"(?i)restate|non-reliance|correct (?:identified )?errors in (?:its )?previously issued (?:consolidated )?financial statements", note):
        cls = "FINANCIAL_RESTATEMENT"
    elif _re.search(r"(?i)(solely|sole purpose).{0,160}?exhibit", note):
        cls = "EXHIBIT_ONLY"
    elif "Part III" in note and _re.search(r"Items? 1[0-4]", note):
        cls = "GOVERNANCE_PART_III"
    elif _re.search(r"(?i)(solely|sole purpose).{0,220}?(correct|error)", note) and _re.search(r"Management.s Discussion|MD&A", note):
        cls = "NARRATIVE_CORRECTION"
    elif has_auditor:
        cls = "FINANCIAL_STATEMENTS_INCLUDED"
    else:
        cls = "UNKNOWN_REVIEW_REQUIRED"
    quote = note[:600] if note else None
    return {"class": cls, "model_use": MODEL_USE[cls], "sections_named_in_note": items, "financial_statements_present": has_auditor,
            "explanatory_note_locator": passages.locate(v, quote) if quote else None, "text_view_sha256": v["sha256"], "chars": len(t)}


def coverage_record(ticker: str, sub: dict, cutoff_date: str, *, retrieved_at: str, sha256: str) -> dict:
    """Identity + disclosure-calendar status for one issuer at a cutoff. Missing reports are NOT zero events."""
    ann = latest(sub, ANNUAL_FORMS, cutoff_date); inter = latest(sub, INTERIM_FORMS, cutoff_date)
    ann_amend = amendments_after(sub, ann, cutoff_date)
    prior_amend = prior_period_amendments(sub, cutoff_date, since=str(int(cutoff_date[:4]) - 1) + cutoff_date[4:])
    recent_other = [f for f in filings(sub) if f["form"] in ("8-K", "8-K/A", "6-K") and f["filing_date"] <= cutoff_date][:5]
    filer_regime = ("DOMESTIC_10K_10Q" if ann and ann["form"].startswith("10-K") else "FOREIGN_PRIVATE_ISSUER_20F_6K" if ann and ann["form"].startswith("20-F")
                    else "CANADIAN_MJDS_40F_6K" if ann and ann["form"].startswith("40-F") else "UNKNOWN")
    return {"schema": "yuclaw.delta.issuer-coverage/1", "ticker": ticker, "cik": f"{int(sub['cik']):010d}", "sec_name": sub.get("name"),
            "exchanges": sub.get("exchanges"), "sec_tickers": sub.get("tickers"), "sic": sub.get("sic"), "sic_description": sub.get("sicDescription"),
            "state_of_incorporation": sub.get("stateOfIncorporation"), "fiscal_year_end": sub.get("fiscalYearEnd"), "filer_regime": filer_regime,
            "entity_type": sub.get("entityType"), "former_names": sub.get("formerNames"),
            "cutoff_date": cutoff_date, "latest_annual": ann, "annual_amendments": ann_amend, "prior_period_amendments": prior_amend, "latest_interim": inter, "recent_current_reports": recent_other,
            "annual_status": "RETRIEVABLE" if ann else "NOT_FOUND_AT_CUTOFF (missing is not zero; check older pages of the submissions index)",
            "interim_status": "RETRIEVABLE" if inter else "NOT_FOUND_AT_CUTOFF",
            "submissions_source": {"url": submissions_url(int(sub["cik"])), "sha256": sha256, "retrieved_at": retrieved_at, "observed_time_note": "retrieved_at is observation time; filing_date is publication time; report_date is the economic period end"},
            "identity_status": "RESOLVED_FROM_SEC_SUBMISSIONS", "model_status": "NOT_BUILT", "investment_recommendation": None}


# ------------------------------------------------------------------ companyfacts → Fact
# concept → (metric, unit) ; values in companyfacts are in base units (USD, shares); we convert to the model's million units exactly
CONCEPTS = {
    "us-gaap:NetCashProvidedByUsedInOperatingActivities": ("operating_cash_flow_reported", "USD"),
    "us-gaap:PaymentsToAcquirePropertyPlantAndEquipment": ("capex_ppe_payments", "USD"),
    "us-gaap:InterestPaidNet": ("cash_interest_paid_net", "USD"),
    "us-gaap:InterestPaid": ("cash_interest_paid", "USD"),
    "us-gaap:RepaymentsOfLongTermDebt": ("debt_repayments", "USD"),
    "us-gaap:ProceedsFromIssuanceOfLongTermDebt": ("debt_issuance_proceeds", "USD"),
    "us-gaap:ProceedsFromIssuanceOfCommonStock": ("equity_issuance_proceeds", "USD"),
    "us-gaap:PaymentsOfDividends": ("dividends_paid", "USD"),
    "us-gaap:PaymentsOfDividendsCommonStock": ("dividends_paid_common", "USD"),
    "us-gaap:PaymentsForRepurchaseOfCommonStock": ("buybacks_paid", "USD"),
    "us-gaap:CashAndCashEquivalentsAtCarryingValue": ("cash_and_equivalents", "USD"),
    "us-gaap:LongTermDebt": ("long_term_debt_total", "USD"),
    "us-gaap:LongTermDebtCurrent": ("long_term_debt_current", "USD"),
    "us-gaap:LongTermDebtNoncurrent": ("long_term_debt_noncurrent", "USD"),
    "us-gaap:Revenues": ("revenue", "USD"),
    "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax": ("revenue_from_contracts", "USD"),
    "us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding": ("shares_weighted_average_diluted", "shares"),
    "dei:EntityCommonStockSharesOutstanding": ("shares_outstanding_cover_page", "shares"),
}
CONCEPTS_IFRS = {
    "ifrs-full:CashFlowsFromUsedInOperatingActivities": ("operating_cash_flow_reported", "MONEY"),
    "ifrs-full:InterestPaidClassifiedAsOperatingActivities": ("cash_interest_paid_in_operating_activities", "MONEY"),
    "ifrs-full:InterestPaidClassifiedAsFinancingActivities": ("cash_interest_paid_in_financing_activities", "MONEY"),
    "ifrs-full:InterestPaidClassifiedAsInvestingActivities": ("cash_interest_paid_in_investing_activities", "MONEY"),
    "ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities": ("capex_ppe_payments", "MONEY"),
    "ifrs-full:RepaymentsOfBorrowingsClassifiedAsFinancingActivities": ("debt_repayments", "MONEY"),
    "ifrs-full:ProceedsFromBorrowingsClassifiedAsFinancingActivities": ("debt_issuance_proceeds", "MONEY"),
    "ifrs-full:DividendsPaidClassifiedAsFinancingActivities": ("dividends_paid", "MONEY"),
    "ifrs-full:PaymentsToAcquireOrRedeemEntitysShares": ("buybacks_paid", "MONEY"),
    "ifrs-full:CashAndCashEquivalents": ("cash_and_equivalents", "MONEY"),
    "ifrs-full:WeightedAverageShares": ("shares_weighted_average_basic", "shares"),
    "ifrs-full:AdjustedWeightedAverageShares": ("shares_weighted_average_diluted", "shares"),
}
_MILLION = 1_000_000


def _to_million(v, unit) -> str:
    """Exact: companyfacts integers divided by one million as a decimal string (no float)."""
    from decimal import Decimal
    d = Decimal(str(v))
    if not d.is_finite():
        raise DeltaRefusal("NONFINITE_VALUE", str(v))
    q = d / Decimal(_MILLION)
    return format(q.normalize() if q != 0 else Decimal(0), "f")


def facts_from_companyfacts(ticker: str, cf: dict, *, cutoff_date: str, source_id_prefix: str, concepts: dict | None = None, observed_at: str | None = None, reporting_cik: str | None = None) -> tuple[list[dict], list[dict]]:
    """Deterministic parser. Returns (facts, skipped). Each fact: OBSERVED, PARSER_EXTRACTED, locator = XBRL concept + accession,
    available_at = filing date of the filing that reported the value (publication time), period = fiscal frame/period.
    Values are converted USD → USD_million and shares → million_shares exactly. Duration facts of less than ~330 days
    (quarters, YTD) are kept with period type Q/CUSTOM, never mixed with FY."""
    concepts = concepts or CONCEPTS; obs = observed_at or _ts(); facts = []; skipped = []
    for concept, (metric, base_unit) in concepts.items():
        tax, name = concept.split(":")
        node = cf.get("facts", {}).get(tax, {}).get(name)
        if not node:
            skipped.append({"concept": concept, "reason": "CONCEPT_ABSENT_FOR_ISSUER"}); continue
        units = node.get("units", {})
        if base_unit == "MONEY":
            ccys = [u for u in units if len(u) == 3 and u.isupper()]
            if len(ccys) != 1:
                skipped.append({"concept": concept, "reason": f"CURRENCY_NOT_SINGLE ({list(units)})"}); continue
            base_unit = ccys[0]
        series = units.get(base_unit) if base_unit != "shares" else units.get("shares")
        if not series:
            skipped.append({"concept": concept, "reason": f"UNIT_ABSENT ({list(units)})"}); continue
        seen = set()
        for row in series:
            filed = row.get("filed")
            if not filed or filed > cutoff_date:
                continue          # not available at the cutoff — future evidence is excluded, not back-filled
            start, end, fy, fp, form, acc = row.get("start"), row.get("end"), row.get("fy"), row.get("fp"), row.get("form"), row.get("accn")
            if end is None or acc is None:
                continue
            if start:
                days = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).days
                ptype = "FY" if 350 <= days <= 380 else ("Q" if 80 <= days <= 100 else ("H" if 170 <= days <= 190 else "CUSTOM"))
            else:
                ptype = "POINT"
            label = f"{ptype}:{start or ''}..{end}"
            key = (concept, label, acc)
            if key in seen:
                continue
            seen.add(key)
            unit = SHARE_UNIT if base_unit == "shares" else (MONEY_UNIT if base_unit == "USD" else f"{base_unit}_million")
            facts.append({"fact_id": f"fact:{ticker}:{metric}:{label}:{acc}", "entity": ticker, "metric": metric,
                          "period": {"label": label, "type": ptype, "start": start, "end": end}, "epistemic": "OBSERVED", "value": _to_million(row["val"], base_unit),
                          "unit": unit, "currency": None if base_unit == "shares" else base_unit, "source_id": f"{source_id_prefix}:{acc}", "source_version": 1,
                          "locator": {"xbrl_concept": concept, "table_cell": f"companyfacts {tax}:{name} units={base_unit} end={end} accn={acc}"},
                          "available_at": f"{filed}T00:00:00Z", "observed_at": obs, "support_review_status": "PARSER_EXTRACTED",
                          "notes": f"form={form} fy={fy} fp={fp}; value converted exactly from base units to {unit}; frame={row.get('frame')}"}
                         | ({"reporting_cik": reporting_cik} if reporting_cik else {}))
    return facts, skipped


def source_for_filing(ticker: str, cik: int, f: dict, *, observed_at: str, sha256: str | None = None, nbytes: int | None = None, rights: str = "SEC_PUBLIC_FILING") -> dict:
    return {"source_id": f"sec:{ticker}:{f['accession']}", "title": f"{ticker} {f['form']} filed {f['filing_date']} (period {f['report_date']})", "issuer": ticker,
            "url": doc_url(cik, f["accession"], f["primary_document"]), "form": f["form"], "accession": f["accession"], "rights": rights, "fictional": False,
            "published_at": f["acceptance"].replace(".000", "") + ("Z" if not f["acceptance"].endswith("Z") else ""), "observed_at": observed_at, "available_as_of": observed_at,
            "version": 1, "sha256": sha256, "bytes": nbytes, "notes": "SEC primary document; text not stored in the ledger (locator only)"}
