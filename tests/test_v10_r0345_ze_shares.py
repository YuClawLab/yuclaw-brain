"""R03-45 worker ze (order §16): six distinct conversion cases. FICTIONAL data only. Worker check (Claude), not independent.

Before (c8e90a52 / d0a28e7c): the five R03-44 statuses said "Conversion blocked" both for the historical DC06e case (1,000,000 at 3 with no
fractional-share rule) and for a conversion whose terms are missing (no conversion price), and "Share count unknown" for an unresolved count;
the order asks for six distinct states (no conversion requested / valid zero / blocked / terms missing / shares unresolved / completed).
After: fcontrol.share_reading carries conversion_case (derived, never saved); every page that shows the status line names the case EN/FR
(data-conversion-case), the plan comparison cell too, and the funding-plan JSON export carries it. conversion_status (machine code) is unchanged.
Expected values: ze/EXPECTED/EXPECTED_S16.json (written before the product ran)."""
import json
import pathlib
import re
import tempfile
import unittest

from v9.delta import desk as K, fcontrol as FC, fplan as F, funding_view as FV, practice as PR, rproject as P

E_ = "ZE Fictional Co"


def d(n):
    return f"2026-12-{n:02d}"


def note(**kw):
    n = {"id": "N7", "label": "Fictional note", "principal": "1000000", "conversion": {"form": "PRICE", "value": "3", "origin": "ASSUMPTION"}, "share_policy": None, "features": [], "origin": "ASSUMPTION"}
    n.update(kw); return n


def base(**kw):
    p = {"schema": "yuclaw.funding-plan/1", "semantics": "yuclaw.fplan-semantics/4", "fictional": True, "label": "FICTIONAL R03-45 ze", "money_unit": "USD", "currency": "USD",
         "share_unit": "shares", "share_class": "common", "entity": E_, "opening_shares": "100000000", "horizon_end": "2026-12-31",
         "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
         "opening": {"as_of": d(1), "pools": [{"key": "ops", "label": "ops", "amount": "20", "entity": E_, "currency": None, "permitted_uses": "ANY", "origin": "ASSUMPTION"}]},
         "obligations": [], "receipts": [], "facilities": [], "instruments": [note()], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw); return p


def conv(principal="1000000", i="C1M", inst="N7"):
    return {"id": i, "kind": "CONVERT", "instrument": inst, "principal": principal, "date": d(3), "entity": E_, "label": f"Convert {principal}", "origin": "ASSUMPTION"}


def eq(gross, day, **kw):
    a = {"id": "EQ1", "kind": "EQUITY", "gross": gross, "fee": {"amount": "0"}, "price": "3", "date": d(day) if day else None, "timing": "CONFIRMED" if day else "UNKNOWN", "pool": "ops", "entity": E_,
         "permitted_uses": "ANY", "share_class": "common", "label": f"Equity {gross}", "origin": "ASSUMPTION"}
    a.update(kw); return a


CIL_MISSING = note(share_policy="FLOOR_CASH_IN_LIEU")
CASES = {
    "S0_NONE_REQUESTED": base(),
    "S1_DC06E_BLOCKED": base(actions=[conv()]),
    "S2_FLOOR_NO_CASH": base(instruments=[note(share_policy="FLOOR_NO_CASH")], actions=[conv()]),
    "S4_CASH_IN_LIEU_TERMS_MISSING": base(instruments=[CIL_MISSING], actions=[conv()]),
    "S5_CONVERSION_TERM_MISSING": base(instruments=[note(conversion=None, share_policy="FLOOR_NO_CASH")], actions=[conv()]),
    "S6_UNSUPPORTED_PIK": base(instruments=[note(share_policy="FLOOR_NO_CASH", features=["PIK_INTEREST"])], actions=[conv()]),
    "S7_ZERO_ISSUED_2_AT_3": base(instruments=[note(principal="2", share_policy="FLOOR_NO_CASH")], actions=[conv("2")]),
    "S11_EQUITY_UNRESOLVED": base(instruments=[], actions=[eq("1000000", 3)]),
    "S14_OPENING_UNKNOWN": base(opening_shares=None, instruments=[note(share_policy="FLOOR_NO_CASH")], actions=[conv()]),
    "S16_TERMS_MISSING_AND_POLICY_MISSING": base(instruments=[note(), note(id="N8", conversion=None, share_policy="FLOOR_NO_CASH")], actions=[conv(), conv(i="C2M", inst="N8")]),
}
# ze/EXPECTED/EXPECTED_S16.json
EXPECTED = {"S0_NONE_REQUESTED": ("NO_CONVERSION_REQUESTED", "0", "100000000"), "S1_DC06E_BLOCKED": ("CONVERSION_BLOCKED", None, None),
            "S2_FLOOR_NO_CASH": ("SUPPORTED_CONVERSION", "333333", "100333333"), "S4_CASH_IN_LIEU_TERMS_MISSING": ("CONVERSION_TERMS_MISSING", None, None),
            "S5_CONVERSION_TERM_MISSING": ("CONVERSION_TERMS_MISSING", None, None), "S6_UNSUPPORTED_PIK": ("CONVERSION_BLOCKED", None, None),
            "S7_ZERO_ISSUED_2_AT_3": ("ZERO_ISSUED", "0", "100000000"), "S11_EQUITY_UNRESOLVED": ("SHARES_UNRESOLVED", None, None),
            "S14_OPENING_UNKNOWN": ("SHARES_UNRESOLVED", "333333", None), "S16_TERMS_MISSING_AND_POLICY_MISSING": ("CONVERSION_BLOCKED", None, None)}
WORDS = {"en": {"NO_CONVERSION_REQUESTED": "No conversion requested", "ZERO_ISSUED": "issued zero shares", "CONVERSION_BLOCKED": "Conversion blocked", "CONVERSION_TERMS_MISSING": "Conversion terms missing",
                "SHARES_UNRESOLVED": "Shares unresolved", "SUPPORTED_CONVERSION": "Supported conversion"},
         "fr": {"NO_CONVERSION_REQUESTED": "Aucune conversion demandée", "ZERO_ISSUED": "n’a émis aucune action", "CONVERSION_BLOCKED": "Conversion bloquée", "CONVERSION_TERMS_MISSING": "Modalités de conversion manquantes",
                "SHARES_UNRESOLVED": "Actions non résolues", "SUPPORTED_CONVERSION": "Conversion prise en charge"}}
DC06E_FIGURES = re.compile(r"100[,   ]?333[,   ]?333|\b333[,   ]333\b|0[.,]33\s?%|99[.,]67\s?%")


class SixCases(unittest.TestCase):
    def test_reading_gives_six_distinct_cases(self):
        seen = set()
        for name, plan in CASES.items():
            with self.subTest(name):
                rd = FC.share_reading(F.run(plan), plan); case, issued, after = EXPECTED[name]
                self.assertEqual(rd["conversion_case"], case)
                self.assertIn(rd["conversion_status"], FC.CONVERSION_STATUSES)                        # the five machine codes are unchanged
                if name != "S14_OPENING_UNKNOWN":
                    self.assertEqual(rd["issued"], issued)
                self.assertEqual(rd["after"], after)
                seen.add(case)
        self.assertEqual(seen, set(FC.CONVERSION_CASES))
        self.assertEqual(len(FC.CONVERSION_CASES), 6)

    def test_status_line_names_the_case_en_fr_and_dc06e_shows_no_count(self):
        for name, plan in CASES.items():
            res = F.run(plan); case = EXPECTED[name][0]
            for lang in ("en", "fr"):
                with self.subTest(name=name, lang=lang):
                    h = FV.result_html(lang, res, plan)
                    self.assertIn(f'data-conversion-case="{case}"', h)
                    self.assertIn(WORDS[lang][case], h.replace("&#x27;", "’").replace("&#39;", "'"))
                    if case != "SUPPORTED_CONVERSION" and name != "S14_OPENING_UNKNOWN":       # S14: 333,333 new shares ARE determined; only the total is not
                        self.assertIsNone(DC06E_FIGURES.search(re.sub(r"<[^>]+>", " ", h)), name)


class Served(unittest.TestCase):
    def test_saved_plan_page_export_and_comparison(self):
        with tempfile.TemporaryDirectory() as td:
            o = PR.init(pathlib.Path(td) / "ws"); desk = K.Desk(o["desk"])
            pid = P.create(desk, name="shares (fictional)", question="q", cutoff="2026-12-31")["id"]; ids = {}
            for name in ("S1_DC06E_BLOCKED", "S5_CONVERSION_TERM_MISSING", "S11_EQUITY_UNRESOLVED", "S2_FLOOR_NO_CASH"):
                plan = dict(CASES[name], label=f"FICTIONAL ze {name}"); pv = F.preview(plan); ids[name] = F.save(desk, plan, pv["token"], project=pid, name=plan["label"])["id"]
                j = json.loads(FV.funding_json(desk, {"pid": [pid], "plan": [ids[name]]})[0])
                self.assertEqual(j["share_reading"]["conversion_case"], EXPECTED[name][0])
                for lang in ("en", "fr"):
                    page = FV.v_funding(desk, lang, {"pid": [pid], "plan": [ids[name]]}, "x")
                    h = page.decode() if isinstance(page, (bytes, bytearray)) else (page[1].decode() if isinstance(page, tuple) else str(page))
                    self.assertIn(f'data-conversion-case="{EXPECTED[name][0]}"', h)
            for lang in ("en", "fr"):
                page = FV.v_compare(desk, lang, {"pid": [pid], "plans": [",".join(ids.values())]}, "x")
                h = page.decode() if isinstance(page, (bytes, bytearray)) else (page[1].decode() if isinstance(page, tuple) else str(page))
                self.assertEqual(re.findall(r'data-conversion-case="([A-Z_]+)"', h), [EXPECTED[n][0] for n in ids])


if __name__ == "__main__":
    unittest.main()


class FinancingColumns(unittest.TestCase):
    """The financing comparison (financing.py alternatives) names the same cases: before, a DC06e conversion column read 'blank because
    fractional_share_policy' and 'Shares after —' with nothing saying the conversion is blocked."""
    def test_financing_comparison_names_the_conversion_case_en_fr(self):
        from v9.delta import financing as FN, financing_view as FinV
        T = lambda v: {"value": v, "origin": "ASSUMPTION"}  # noqa: E731
        def cv(i, **terms):
            t = {"instrument": T("CV-1"), "original_principal": T("1000000"), "conversion_price": T("3"), "existing_shares": T("100000000"), "fractional_share_policy": T("UNKNOWN"),
                 "cash_interest_due": T("0"), "interest_date": T("2027-06-30"), "date": T("2027-06-30"), "paying_use": T("debt"), "share_class": T("common")}
            t.update(terms); t = {k: v for k, v in t.items() if v is not None}
            return {"schema": FN.SCHEMA, "fictional": True, "money_unit": "USD", "share_unit": "shares", "price_unit": "USD per share", "kind": "CONVERSION", "label": i, "id": i, "terms": t}
        alts = [cv("BLOCKED"), cv("TERMS", conversion_price=None, fractional_share_policy=T("ROUND_DOWN_NO_CASH")), cv("FLOOR", fractional_share_policy=T("ROUND_DOWN_NO_CASH")),
                cv("ZERO", original_principal=T("2"), fractional_share_policy=T("ROUND_DOWN_NO_CASH"))]
        cal = dict(FN.fixture_calendar("F3"), unit="USD", opening_shares="100000000"); cal["accounts"] = [dict(cal["accounts"][0], opening="25000000")]
        res = FN.compare(cal, alts, question="q")
        self.assertEqual([FinV.fin_case(c) for c in res["columns"]], [None, "CONVERSION_BLOCKED", "CONVERSION_TERMS_MISSING", "SUPPORTED_CONVERSION", "ZERO_ISSUED"])
        self.assertEqual(next(c for c in res["columns"] if c["id"] == "FLOOR")["new_shares"], "333333")
        for lang, w in (("en", "conversion blocked"), ("fr", "conversion bloquée")):
            h = FinV.compare_html(lang, res, "PJ", "SD", "x", units={a["id"]: "shares" for a in alts})
            self.assertEqual(re.findall(r'data-conversion-case="([A-Z_]+)"', h), ["CONVERSION_BLOCKED", "CONVERSION_TERMS_MISSING", "ZERO_ISSUED"])
            self.assertIn(w, h)
