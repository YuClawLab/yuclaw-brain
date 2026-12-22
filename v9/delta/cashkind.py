"""R03-44 yc (order §07/§08): the KIND of a cash answer, read at display time from a payment calendar or a funding-plan result.

Derived only: nothing here is saved, no result, digest, saved format or engine rule changes. Six kinds (one per answer):
  CONFIRMED_PAY              every listed payment is paid in every tested case (and no unknown item can change that)
  CONFIRMED_FAILURE          a listed payment is short in every tested case (and no unknown item can change that)
  INSUFFICIENT_TIMING        the answer depends on a date or a same-day order that is not known
  INSUFFICIENT_FUNDING_INFO  the answer depends on which cash may pay or move (permitted uses, release, which cash pays first)
  SEARCH_EXHAUSTED           the cases needed to decide it exceed the search limit; nothing is inferred from the cases tested
  UNSUPPORTED_CONDITION      the calculation rests on something the model does not support (an amount counted without
                             currency conversion, interest after a principal change, an unsupported feature)

Payment calendars (calendar_kind), R03-44 lead after internal review sets 1 and 2 (IR44-S1-01/02, IR44-S2-01..05): a CONFIRMED kind is
given only to calendars where no order or allocation choice exists, so the computed answer is the only possible one:
  - no item without a date and no release with an unknown prerequisite (no date is guessed; the yc placement search was withdrawn);
  - each date carries one event, or one payment with receipts only (receipts only add cash, so payments-first and receipts-first,
    both tested by the run, bound every order of that day); several payments, or a transfer, sharing a date: INSUFFICIENT_TIMING;
  - every payment that more than one account may pay has a stated allocation (allocation_policy for it or a default); otherwise
    INSUFFICIENT_FUNDING_INFO (a split between accounts can succeed where every whole-account order fails, so tested orders cannot confirm it).
Earlier enumeration attempts (same-day permutations x allocations) were each shown incomplete by review; none is used.
Funding plans (from_control): read from fcontrol.controlling's classification; the conservative R03-42 undated rule stays."""
from __future__ import annotations


SCHEMA = "yuclaw.cash-answer-kind/1"          # derived at read time; never saved, never part of a digest
KINDS = ("CONFIRMED_PAY", "CONFIRMED_FAILURE", "INSUFFICIENT_TIMING", "INSUFFICIENT_FUNDING_INFO", "SEARCH_EXHAUSTED", "UNSUPPORTED_CONDITION")
_STATUS_KIND = {"HOLDS": "CONFIRMED_PAY", "FAILS": "CONFIRMED_FAILURE"}


def _day_choices(lg: dict) -> list:
    """Dates where the order of events is a choice: more than one payment, a transfer with any other event, or (IR44-S3-01) a receipt
    with a payment that more than one account may pay (the order decides which account is drained)."""
    from v9.delta import cashtrace as CT
    days = {}
    for e in lg["events"]:
        if e.get("date"):
            days.setdefault(e["date"], []).append(e)
    def choice(es):
        ks = [e["kind"] for e in es]
        multi = any(e["kind"] == "payment" and len(CT._eligible(lg, e)) > 1 for e in es)
        return len(es) > 1 and (ks.count("payment") > 1 or "transfer" in ks or ("receipt" in ks and multi))
    return sorted(d for d, es in days.items() if choice(es))


def _allocation_choices(lg: dict) -> list:
    """Payments whose paying account is not fully stated: more than one account may pay and no allocation is stated, or (IR44-S3-02) a
    stated allocation (its own or the default) that does not list every account that may pay it (a typo or an omission would otherwise
    leave cash unused and confirm a failure)."""
    from v9.delta import cashtrace as CT
    decl = lg.get("allocation_policy") or {}; out = []
    for e in lg["events"]:
        if e["kind"] != "payment":
            continue
        el = CT._eligible(lg, e); st = decl.get(e["id"]) or decl.get("default")
        if (len(el) > 1 and not st) or (st and not set(el) <= set(st)):
            out.append(e["id"])
    return out


def _partial_transfers(r: dict) -> list:
    """IR44-S3-03: stated transfers that moved less than stated in a tested order (the engine moves what is available; whether the real
    transfer is partial or all-or-nothing is not stated)."""
    from decimal import Decimal as D
    from v9.delta import cashtrace as CT
    out = set()
    for o in r.get("orders_tested") or []:
        for row in CT._simulate(r["ledger"], o, frozenset(), {})["rows"]:
            if row.get("transfer_short") not in (None, "") and D(str(row["transfer_short"])) > 0:
                out.add(row["id"])
    return sorted(out)


def calendar_kind(cal: dict, run: dict | None = None) -> dict:
    """{schema, derived, kind, codes, recorded_status, undated, placements} for one payment calendar (engine body, as paycal.run reads it)."""
    from v9.delta import fxdisclose as FXD, paycal as PC
    from v9.delta.contracts import DeltaRefusal
    r = run if run is not None else PC.run(cal)
    out = {"schema": SCHEMA, "derived": True, "recorded_status": r["status"], "codes": [], "undated": [], "placements": None}
    acc = (FXD.input_notes(cal).get("account_currency_not_converted") or [])
    if acc:                                                                    # R03-44 yc (XF1-PAYCAL-ACCT-CCY-01): no confirmed answer rests on it
        return out | {"kind": "UNSUPPORTED_CONDITION", "codes": ["ACCOUNT_CURRENCY_NOT_CONVERTED"], "accounts": [a["account"] for a in acc]}
    kinds = {i.get("id"): i.get("kind") for i in cal.get("items") or [] if isinstance(i, dict)}
    und = [u["id"] for u in r.get("unknown_not_simulated") or []]
    rel = [u["id"] for u in r.get("unknown_releases_in_run") or []] + [k for k in und if kinds.get(k) == "transfer"]
    out["undated"] = und
    if rel:
        return out | {"kind": "INSUFFICIENT_FUNDING_INFO", "codes": ["TRANSFER_TIMING_OR_RELEASE_UNKNOWN"], "items": rel}
    if und:                                                                    # R03-44 lead (IR44-S1-02): no date is guessed, no placement inferred
        return out | {"kind": "INSUFFICIENT_TIMING", "codes": ["UNDATED_ITEMS"]}
    if r["status"] not in _STATUS_KIND:
        return out | {"kind": "INSUFFICIENT_TIMING", "codes": ["SAME_DAY_ORDER"]}
    days = _day_choices(r["ledger"])                                           # R03-44 lead (IR44-S2-01..04): no enumeration, no cap
    if days:
        return out | {"kind": "INSUFFICIENT_TIMING", "codes": ["SAME_DAY_EVENTS"], "dates": days}
    part = _partial_transfers(r)                                               # R03-44 lead (IR44-S3-03)
    if part:
        return out | {"kind": "INSUFFICIENT_FUNDING_INFO", "codes": ["TRANSFER_MOVED_LESS"], "items": part}
    alloc = _allocation_choices(r["ledger"])                                   # R03-44 lead (IR44-S2-01/05)
    if alloc:
        return out | {"kind": "INSUFFICIENT_FUNDING_INFO", "codes": ["ALLOCATION_NOT_STATED"], "items": alloc}
    return out | {"kind": _STATUS_KIND[r["status"]]}


_TIMING_CODES = ("TIMING_DECIDES", "TIMING_UNKNOWN", "OPENING_DATE_UNKNOWN", "INFLOW_NOT_RUN", "ITEM_NOT_RUN", "SAME_DAY_ORDER", "UNTESTED_SAME_DAY_ORDERS", "SAMEDAY_LABEL_SCOPE")


def from_control(ctl: dict, res: dict | None = None) -> dict:
    """The kind of a funding-plan answer, from fcontrol.controlling (derived)."""
    cl = ctl.get("classification"); codes = [c.get("code") for c in ctl.get("controls") or []]
    also = [str(r_).split(":")[0] for r_ in ctl.get("also") or []]
    out = {"schema": SCHEMA, "derived": True, "classification": cl, "codes": sorted({c for c in codes if c})}
    claim = ((res or {}).get("claim") or {}).get("state")
    if cl == "COVERED":
        if claim == "LISTED_OBLIGATIONS_COVERED_UNDER_UNSUPPORTED_ASSUMPTIONS":
            return out | {"kind": "UNSUPPORTED_CONDITION", "codes": ["UNSUPPORTED_ASSUMPTIONS"]}
        return out | {"kind": "CONFIRMED_PAY"}
    if cl == "FAILED_OBLIGATION":
        return out | {"kind": "CONFIRMED_FAILURE"}
    if cl == "ORDER_DEPENDENT":
        return out | {"kind": "INSUFFICIENT_TIMING"}
    if cl in ("ALLOCATION_DEPENDENT", "CONDITIONAL"):
        return out | {"kind": "INSUFFICIENT_FUNDING_INFO"}
    if cl == "UNKNOWN_INPUT" and "FX_NOT_CONVERTED_DECIDES" in codes:      # R03-52 xf (XF52-FX-BLOCKED-01): an amount left unconverted
        return out | {"kind": "UNSUPPORTED_CONDITION"}
    if cl == "UNKNOWN_INPUT":
        timing = any(c in _TIMING_CODES for c in codes + also)
        return out | {"kind": "INSUFFICIENT_TIMING" if timing else "INSUFFICIENT_FUNDING_INFO"}
    if cl == "INCONCLUSIVE_SEARCH":
        return out | {"kind": "SEARCH_EXHAUSTED"}
    return out | {"kind": "UNSUPPORTED_CONDITION"}                            # MODEL_LIMIT, NOT_SHOWN (other reasons), NOT_RUN


# ---------------------------------------------------------------- words (EN/FR; French: ’ and a no-break space before ; : ! ?)
NB = " "
W = {"en": {"h": "Kind of result", "CONFIRMED_PAY": "Confirmed: every listed payment is paid in every tested case.",
            "CONFIRMED_FAILURE": "Confirmed: a listed payment is not paid when due in every tested case.",
            "INSUFFICIENT_TIMING": "Not decided: the answer depends on a date or a same-day order that is not known.",
            "INSUFFICIENT_FUNDING_INFO": "Not decided: the answer depends on which cash may pay or be moved, which is not known.",
            "SEARCH_EXHAUSTED": "Not decided: the cases needed exceed the search limit; nothing is inferred from the cases tested.",
            "UNSUPPORTED_CONDITION": "Not decided: the calculation rests on a condition the model does not support.",
            "ACCOUNT_CURRENCY_NOT_CONVERTED": "An account in another currency is counted without conversion ({items}).",
            "TRANSFER_TIMING_OR_RELEASE_UNKNOWN": "Whether or when {items} moves cash is not known; it is not placed on any date.",
            "UNDATED_ITEMS": "Items without a date ({items}): no date is assumed, so the answer is not decided.",
            "SAME_DAY_EVENTS": "Several payments, or a transfer, share a date ({dates}) and their order is not stated; the answer is not confirmed.",
            "ALLOCATION_NOT_STATED": "Which account pays {items} is not fully stated (more than one account may pay it, or the stated allocation leaves out an account that may); the answer is not confirmed.",
            "TRANSFER_MOVED_LESS": "{items} moved less than stated in a tested case; whether a partial transfer is possible is not stated, so the answer is not confirmed.",
            "SAME_DAY_ORDER": "The same-day order decides it; no order is stated.",
            "recorded": "Calculated status as shown above: {st}."},
     "fr": {"h": "Nature du résultat", "CONFIRMED_PAY": "Confirmé : chaque paiement listé est payé dans chaque cas testé.",
            "CONFIRMED_FAILURE": "Confirmé : un paiement listé n’est pas payé à l’échéance dans chaque cas testé.",
            "INSUFFICIENT_TIMING": "Non tranché : la réponse dépend d’une date ou d’un ordre le même jour qui n’est pas connu.",
            "INSUFFICIENT_FUNDING_INFO": "Non tranché : la réponse dépend de la trésorerie qui peut payer ou être déplacée, qui n’est pas connue.",
            "SEARCH_EXHAUSTED": "Non tranché : les cas nécessaires dépassent la limite de recherche ; rien n’est déduit des cas testés.",
            "UNSUPPORTED_CONDITION": "Non tranché : le calcul repose sur une condition que le modèle ne prend pas en charge.",
            "ACCOUNT_CURRENCY_NOT_CONVERTED": "Un compte dans une autre devise est compté sans conversion ({items}).",
            "TRANSFER_TIMING_OR_RELEASE_UNKNOWN": "On ne sait pas si ni quand {items} déplace de la trésorerie ; aucune date ne lui est attribuée.",
            "UNDATED_ITEMS": "Éléments sans date ({items}) : aucune date n’est supposée, la réponse n’est donc pas tranchée.",
            "SAME_DAY_EVENTS": "Plusieurs paiements, ou un transfert, tombent à la même date ({dates}) et leur ordre n’est pas indiqué ; la réponse n’est pas confirmée.",
            "ALLOCATION_NOT_STATED": "Le compte qui paie {items} n’est pas entièrement indiqué (plusieurs comptes peuvent le payer, ou la répartition indiquée omet un compte qui le peut) ; la réponse n’est pas confirmée.",
            "TRANSFER_MOVED_LESS": "{items} a déplacé moins que le montant indiqué dans un cas testé ; on ne sait pas si un transfert partiel est possible, la réponse n’est donc pas confirmée.",
            "SAME_DAY_ORDER": "L’ordre le même jour décide ; aucun ordre n’est indiqué.",
            "recorded": "Statut calculé ci-dessus : {st}."}}


def lines(k: dict, lang: str) -> list:
    """The kind and its reasons as plain sentences (same text on every surface)."""
    L = "fr" if lang == "fr" else "en"; t = W[L]
    items = ", ".join(k.get("accounts") or k.get("items") or k.get("undated") or [])
    out = [t[k["kind"]]]
    for c in k.get("codes") or []:
        if c in t:
            out.append(t[c].format(items=items, dates=", ".join(k.get("dates") or [])))
    return out


def html(k: dict, lang: str) -> str:
    from v9.delta import desk as K
    L = "fr" if lang == "fr" else "en"; ls = lines(k, lang)
    cls = "mut" if k["kind"].startswith("CONFIRMED") else "una"
    return (f'<p class="{cls}" role="note" data-cash-answer-kind="{K.esc(k["kind"])}" data-cash-answer-codes="{K.esc(",".join(k.get("codes") or []))}">'
            f'<strong>{K.esc(W[L]["h"])}{NB if L == "fr" else ""}:</strong> {K.esc(" ".join(ls))}</p>')


from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(W)
