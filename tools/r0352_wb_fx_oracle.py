"""R03-52 xw (worker, Claude; developer evidence, not independent, not native): an INDEPENDENT oracle for the FX funding-workbook decision
of MASTER s5 ("Reproduce the customer decision with an independent oracle"). Standard library only (fractions, decimal); it imports nothing
from the product, so a product defect cannot leak into an expectation.

The fictional plan (identical to the R03-51 handoff plan): pool `ops` 7000 CAD thousands (editable, Inputs!F4), pool `usd` 2 USD millions,
obligation RENT 400 EUR thousands at 0.8 EUR per USD, obligation PAY 6 USD millions; rates 1.6 CAD per 1 USD and 0.8 EUR per 1 USD;
plan unit USD millions. Net obligation in USD millions = 6 + 400*1000/0.8/10^6 - 2 = 4.5. Converted ops in USD millions = amount*1000/1.6/10^6
= amount/1600. Balance = amount/1600 - 4.5; the exact comparison is amount against 7200.

For each amount the oracle states, from integers and decimal strings only:
  exact      converted, net, sign, outcome (SHORT / EXACTLY_COVERED / COVERED) and the PAY state that follows (SHORT_WHEN_DUE / PAID);
  display    what a 2-decimal and a cent-level (8 decimals of USD millions) half-up presentation prints, and whether that presentation is a
             zero that is NOT a mathematical zero (presentation zero);
  settlement each settlement rule of the product's competing set (EXACT; 0.01 USD HALF_UP / HALF_EVEN / DOWN) plus UP and a whole-dollar
             rule, applied to the converted amount in whole USD: settled net and outcome. A settlement rule changes the actual amount settled;
             it is a stated policy, never a tolerance;
  workbook   the IEEE-754 double a spreadsheet computes for FX!L11 = amount/1600 and Result!B1 = L11+2-0.5-6 (left to right, the operand order
             of the exported formula), its exact value as a Fraction, and the error against the exact balance.

DECLARED TOLERANCE (written before any measurement): for the workbook's FX!L11 and Result!B1 only, a measured double may differ from the
exact value by at most 1E-15 USD millions (one representation of the sum near 6); it never applies to YUCLAW's own answer (which must be
exact) and it never decides a verdict: the measured sign must equal the exact sign, and an exact zero must be measured as exactly 0.

usage: python3 -I r0352_wb_fx_oracle.py [OUT.json]"""
import json
import struct
import sys
from decimal import Decimal as D
from fractions import Fraction as F

AMOUNTS = ("7000", "7199.99999", "7200", "7200.00001", "8000")
RATE_CAD, RATE_EUR = F(D("1.6")), F(D("0.8"))
SCALE_K, SCALE_M = 1000, 10 ** 6
USD_POOL, RENT_EUR_K, PAY = F(2), F(400), F(6)
RENT = RENT_EUR_K * SCALE_K / RATE_EUR / SCALE_M
NET = PAY + RENT - USD_POOL
TOLERANCE = F(1, 10 ** 15)
SETTLEMENT_RULES = (("EXACT", None, None), ("HALF_UP 0.01", F(1, 100), "HALF_UP"), ("HALF_EVEN 0.01", F(1, 100), "HALF_EVEN"), ("DOWN 0.01", F(1, 100), "DOWN"),
                    ("UP 0.01", F(1, 100), "UP"), ("HALF_EVEN 1 (whole dollar; not offered by the product)", F(1), "HALF_EVEN"))


def dec(x: F) -> str:
    """Exact decimal text of a Fraction whose denominator divides a power of ten (raises otherwise)."""
    s = "-" if x < 0 else ""; x = abs(x); n = 0
    while (x * 10 ** n).denominator != 1:
        n += 1
        if n > 60:
            raise ValueError("no terminating decimal")
    v = str((x * 10 ** n).numerator).rjust(n + 1, "0")
    return s + (v[:-n] + "." + v[-n:] if n else v)


def rnd(x: F, inc: F, mode: str) -> F:
    """x rounded to a multiple of inc (HALF_UP / HALF_EVEN / DOWN / UP; DOWN and UP toward and away from zero), sign-symmetric."""
    q = x / inc
    if q.denominator == 1:
        return x
    sg = -1 if q < 0 else 1; m = abs(q); fl = m.numerator // m.denominator; rem = m - fl
    if mode == "DOWN":
        k = fl
    elif mode == "UP":
        k = fl + 1
    elif rem > F(1, 2) or (rem == F(1, 2) and (mode == "HALF_UP" or fl % 2 == 1)):
        k = fl + 1
    else:
        k = fl
    return sg * k * inc


def show(x: F, places: int) -> str:
    """Half-up presentation with `places` decimals; a negative value that rounds to zero prints as -0.00 (the sign is kept visible)."""
    r = rnd(x, F(1, 10 ** places), "HALF_UP"); t = dec(abs(r))
    if "." not in t:
        t += "." + "0" * places
    t = t + "0" * (places - len(t.split(".")[1]))
    return ("-" if x < 0 else "") + t


def outcome(net: F) -> str:
    return "SHORT" if net < 0 else ("EXACTLY_COVERED" if net == 0 else "COVERED")


def double_bits(x: float) -> str:
    return struct.pack(">d", x).hex()


def row(amount: str) -> dict:
    a = F(D(amount))
    conv = a * SCALE_K / RATE_CAD / SCALE_M
    net = conv - NET
    usd_whole = conv * SCALE_M                                            # converted amount in whole USD (the settlement unit)
    sett = []
    for name, inc, mode in SETTLEMENT_RULES:
        s_ = usd_whole if inc is None else rnd(usd_whole, inc, mode)
        n_ = s_ / SCALE_M - NET
        sett.append({"rule": name, "settled_usd": dec(s_), "net_usd_millions": dec(n_), "outcome": outcome(n_), "changes_outcome": outcome(n_) != outcome(net)})
    l_ = float(a) / 1600.0                                                # one correctly rounded division (a typed decimal parsed to the nearest double first)
    b_ = l_ + 2.0 - 0.5 - 6.0
    wb = {"fx_l11_double": repr(l_), "fx_l11_bits": double_bits(l_), "fx_l11_exact_of_double": f"{F(l_).numerator}/{F(l_).denominator}",
          "result_b1_double": repr(b_), "result_b1_bits": double_bits(b_), "result_b1_exact_of_double": f"{F(b_).numerator}/{F(b_).denominator}",
          "result_b1_error_vs_exact": str(abs(F(b_) - net)), "within_declared_tolerance": abs(F(b_) - net) <= TOLERANCE,
          "sign_matches_exact": (b_ > 0) - (b_ < 0) == (net > 0) - (net < 0), "zero_is_exact_zero": (net != 0) or b_ == 0.0}
    p2, p8 = show(net, 2), show(net, 8)
    return {"amount_cad_thousands": amount, "converted_usd_millions": dec(conv), "net_usd_millions": dec(net), "sign": (net > 0) - (net < 0), "outcome": outcome(net),
            "pay_state": "PAID" if net >= 0 else "SHORT_WHEN_DUE", "comparison_with_7200": ("<" if a < 7200 else "=" if a == 7200 else ">"),
            "display": {"two_decimals": p2, "cent_level_8_decimals": p8,
                        "presentation_zero_at_2dp": rnd(net, F(1, 100), "HALF_UP") == 0 and net != 0,
                        "presentation_zero_at_8dp": rnd(net, F(1, 10 ** 8), "HALF_UP") == 0 and net != 0},
            "settlement": sett, "workbook_double_model": wb}


def oracle() -> dict:
    assert RENT == F(1, 2) and NET == F(9, 2)
    assert 7200 * F(SCALE_K) / RATE_CAD / SCALE_M == NET                   # the threshold: 7200 CAD thousands = 4.5 USD millions exactly
    rows = [row(a) for a in AMOUNTS]
    assert [r["outcome"] for r in rows] == ["SHORT", "SHORT", "EXACTLY_COVERED", "COVERED", "COVERED"]
    assert [r["net_usd_millions"] for r in rows] == ["-0.125", "-0.00000000625", "0", "0.00000000625", "0.5"]
    return {"schema": "r0352-xw-fx-oracle/1", "author": "Claude worker xw (R03-52); independent of product code (stdlib only); developer evidence",
            "plan": {"ops": "7000 CAD thousands (editable Inputs!F4)", "usd_pool": "2 USD millions", "RENT": "400 EUR thousands", "PAY": "6 USD millions",
                     "rates": ["1.6 CAD per 1 USD", "0.8 EUR per 1 USD"], "plan_unit": "USD millions", "net_obligation_usd_millions": dec(NET), "threshold_cad_thousands": "7200",
                     "factor": "1000/1.6/10^6 = 1/1600"},
            "declared_tolerance": {"value": "1E-15", "unit": "USD millions", "applies_to": ["workbook FX!L11", "workbook Result!B1"], "never_applies_to": ["YUCLAW's answer (exact)", "any verdict"],
                                   "rule": "measured sign must equal the exact sign; an exact zero must be measured as exactly 0; the tolerance only bounds the magnitude difference"},
            "distinctions": {"presentation_zero": "a printed value that rounds to 0 while the exact value is not 0 (e.g. -0.00000000625 at 2 decimals): a display artefact, never a verdict",
                             "mathematical_zero": "the exact value is 0 (7200 CAD thousands): EXACTLY_COVERED",
                             "settlement_rounding": "a stated rule that changes the amount actually settled (e.g. DOWN 0.01 USD turns +0.00625 USD into 0): it can change an outcome and is a policy, not a tolerance"},
            "rows": rows}


if __name__ == "__main__":
    o = oracle(); s = json.dumps(o, indent=1, ensure_ascii=False) + "\n"
    if len(sys.argv) > 1:
        open(sys.argv[1], "w").write(s)
    print(json.dumps([[r["amount_cad_thousands"], r["net_usd_millions"], r["outcome"], r["display"]["two_decimals"], r["workbook_double_model"]["result_b1_double"]] for r in o["rows"]]))
