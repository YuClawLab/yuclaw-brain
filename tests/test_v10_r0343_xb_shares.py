"""R03-43 xb (order §05, DC06e; rows A05.04, A05.06, A05.07, A13.*): a blocked, unresolved or not-run share step never feeds a determined
current share count. One shared reading (fcontrol.share_reading) is used by the funding page, preview, brief/print, comparison and the JSON
export; the engine result, its digests and semantics/1-4 bytes are unchanged (pinned below from the installed R03-42C build). Financing
alternatives: an unsupported feature leaves the share count not determined, and share counts are not labelled "millions" when the
alternative states another unit. Expected values were written before running the product (evidence_r0343_*/xb/EXPECTED). FICTIONAL data."""
import copy
import html as _html
import json
import pathlib
import re
import tempfile
import unittest

from v9.delta import fcontrol as FC, financing as FN, financing_view as FNV, fplan as F, funding_view as FV, research as R, rproject as P

E = "XB Fictional Co"
U = lambda s: _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).replace(" ", " ").replace(" ", " ")  # noqa: E731


def d(n):
    return f"2026-12-{n:02d}"


def pool(amount):
    return {"key": "ops", "label": "ops", "amount": amount, "entity": E, "currency": None, "permitted_uses": "ANY", "origin": "ASSUMPTION"}


def note(**kw):
    n = {"id": "N7", "label": "Fictional note", "principal": "1000000", "conversion": {"form": "PRICE", "value": "3", "origin": "ASSUMPTION"}, "share_policy": None, "features": [], "origin": "ASSUMPTION"}
    n.update(kw); return n


def base(**kw):
    p = {"schema": "yuclaw.funding-plan/1", "semantics": "yuclaw.fplan-semantics/4", "fictional": True, "label": "FICTIONAL R03-43 xb DC06e", "money_unit": "USD", "currency": "USD",
         "share_unit": "shares", "share_class": "common", "entity": E, "opening_shares": "100000000", "horizon_end": "2026-12-31",
         "next_obligation_beyond_horizon": {"state": "NONE_LISTED", "checked": True}, "operating_uses": {"included": [], "omitted": []},
         "opening": {"as_of": d(1), "pools": [pool("20")]}, "obligations": [], "receipts": [], "facilities": [], "instruments": [note()], "actions": [], "ordering": {"same_day": "UNKNOWN"}}
    p.update(kw); return p


CONV = {"id": "C1M", "kind": "CONVERT", "instrument": "N7", "principal": "1000000", "date": d(3), "entity": E, "label": "Convert 1,000,000", "origin": "ASSUMPTION"}
MIX = {"id": "MX", "kind": "MIXED", "instrument": "N7", "cash_principal": "500000", "share_principal": "500000", "date": d(3), "basis": "HYPOTHETICAL_FIXED_SPLIT", "use": "debt", "entity": E, "label": "Mixed", "origin": "ASSUMPTION"}


def eq(i, gross, day, **kw):
    a = {"id": i, "kind": "EQUITY", "gross": gross, "fee": {"amount": "0"}, "price": "3", "date": d(day) if day else None, "timing": "CONFIRMED" if day else "UNKNOWN", "pool": "ops", "entity": E,
         "permitted_uses": "ANY", "share_class": "common", "label": f"Equity {gross}", "origin": "ASSUMPTION"}
    a.update(kw); return a


CASES = {
    "NONE_REQUESTED": base(),
    "ZERO_ISSUED_REDEEM": base(opening={"as_of": d(1), "pools": [pool("2000000")]}, actions=[{"id": "RD", "kind": "REDEEM", "instrument": "N7", "principal": "1000000", "date": d(3), "use": "debt", "entity": E, "label": "Redeem", "origin": "ASSUMPTION"}]),
    "BLOCKED_SHARE_POLICY": base(actions=[CONV]),
    "SUPPORTED_FLOOR_NO_CASH": base(instruments=[note(share_policy="FLOOR_NO_CASH")], actions=[CONV]),
    "SUPPORTED_CASH_IN_LIEU": base(instruments=[note(share_policy="FLOOR_CASH_IN_LIEU", cash_in_lieu={"reference_price": "3", "rule": "fictional: fraction x 3 paid in cash", "origin": "ASSUMPTION"})], actions=[CONV]),
    "CASH_IN_LIEU_MISSING": base(instruments=[note(share_policy="FLOOR_CASH_IN_LIEU")], actions=[CONV]),
    "CONVERSION_TERM_MISSING": base(instruments=[note(conversion=None)], actions=[CONV]),
    "UNSUPPORTED_PIK": base(instruments=[note(share_policy="FLOOR_NO_CASH", features=["PIK_INTEREST"])], actions=[CONV]),
    "MIXED_BLOCKED": base(opening={"as_of": d(1), "pools": [pool("1000000")]}, actions=[MIX]),
    "MIXED_FLOOR": base(opening={"as_of": d(1), "pools": [pool("1000000")]}, instruments=[note(share_policy="FLOOR_NO_CASH")], actions=[MIX]),
    "EQUITY_UNRESOLVED": base(instruments=[], actions=[eq("EQ1", "1000000", 3)]),
    "EQUITY_FLOOR": base(instruments=[], actions=[eq("EQ1", "1000000", 3, share_policy="FLOOR_NO_CASH")]),
    "EQUITY_TIMING_UNKNOWN": base(instruments=[], actions=[eq("EQ9", "900000", None)]),
    "FOLLOW_ON_EQUITY": base(actions=[CONV, eq("EQ9", "900000", 10)]),
}
# hand expectations (Fraction arithmetic in EXPECTED_DC06E.json): reading, determined issued/after, engine end cash
EXPECT = {"NONE_REQUESTED": ("DETERMINED", "0", "100000000", "20"), "ZERO_ISSUED_REDEEM": ("DETERMINED", "0", "100000000", "1000000"),
          "BLOCKED_SHARE_POLICY": ("UNDETERMINED", None, None, "20"), "SUPPORTED_FLOOR_NO_CASH": ("DETERMINED", "333333", "100333333", "20"),
          "SUPPORTED_CASH_IN_LIEU": ("DETERMINED", "333333", "100333333", "19"), "CASH_IN_LIEU_MISSING": ("UNDETERMINED", None, None, "20"),
          "CONVERSION_TERM_MISSING": ("UNDETERMINED", None, None, "20"), "UNSUPPORTED_PIK": ("UNDETERMINED", None, None, "20"),
          "MIXED_BLOCKED": ("UNDETERMINED", None, None, "1000000"), "MIXED_FLOOR": ("DETERMINED", "166666", "100166666", "500000"),
          "EQUITY_UNRESOLVED": ("UNDETERMINED", None, None, "1000020"), "EQUITY_FLOOR": ("DETERMINED", "333333", "100333333", "1000020"),
          "EQUITY_TIMING_UNKNOWN": ("UNDETERMINED", None, None, "20"), "FOLLOW_ON_EQUITY": ("UNDETERMINED", None, None, "900020")}
# engine result / projection digests observed on the installed, unmodified R03-42C wheel (f641550f…): the reading changes none of them
PINNED = {"NONE_REQUESTED": ("a1cb2fcc337be90c", "0412d320139148b2"), "ZERO_ISSUED_REDEEM": ("9d62bdd591f2c328", "e9aa97effa380bc6"), "BLOCKED_SHARE_POLICY": ("25318810a37c9d18", "594cb78698a6befa"),
          "SUPPORTED_FLOOR_NO_CASH": ("44a8bb650f63d00f", "1c15a0f1905edc20"), "SUPPORTED_CASH_IN_LIEU": ("b4751ff5e79bc034", "c30a29601613c162"), "CASH_IN_LIEU_MISSING": ("cf5f060bd2885620", "2e9a97e98a29d48f"),
          "CONVERSION_TERM_MISSING": ("8128ab717074f9a4", "0c1fb9dee5965a32"), "UNSUPPORTED_PIK": ("ae142610c2c97d3c", "fd04cc7033700b1d"), "MIXED_BLOCKED": ("1a68c0f8f1addf31", "6b6b00b542c74c9c"),
          "MIXED_FLOOR": ("1edbfa0f357cb6e2", "e5f28898d54ae4ca"), "EQUITY_UNRESOLVED": ("2b17ec35d23eba6c", "9c8cd890edbeb10e"), "EQUITY_FLOOR": ("1e9d47662f869636", "89fd935eff1331fb"),
          "EQUITY_TIMING_UNKNOWN": ("c1634a2ef01ec1fe", "d320b1ba873febc9"), "FOLLOW_ON_EQUITY": ("66c70e87f56c2a54", "d24bcc99ef1dc1b0")}


class Desk:
    def __init__(self, root):
        self.root = pathlib.Path(root); self.meta = {}


def shares_text(h):
    m = re.search(r"<section[^>]*><h3>(?:Shares|Actions)</h3>(.*?)</section>", h, re.S)
    return U(m.group(1)) if m else ""


class Reading(unittest.TestCase):
    def test_reading_matches_hand_expectations_and_engine_digests_are_unchanged(self):
        for name, p in CASES.items():
            res = F.run(copy.deepcopy(p)); rd = FC.share_reading(res, p)
            st_, iss, aft, cash = EXPECT[name]
            self.assertEqual((rd["state"], rd["issued"], rd["after"]), (st_, iss, aft), name)
            self.assertEqual(res["scenarios"][0]["outcomes"]["end_cash"], cash, name)
            self.assertEqual((res["result_digest"][:16], F.projection(p, res)["projection_digest"][:16]), PINNED[name], name)

    def test_the_five_distinctions(self):
        r = {n: FC.share_reading(F.run(CASES[n]), CASES[n]) for n in ("NONE_REQUESTED", "ZERO_ISSUED_REDEEM", "BLOCKED_SHARE_POLICY", "EQUITY_UNRESOLVED", "SUPPORTED_FLOOR_NO_CASH")}
        self.assertEqual(r["NONE_REQUESTED"]["basis"], "NO_SHARE_STEP")
        self.assertEqual(r["ZERO_ISSUED_REDEEM"]["basis"], "NO_SHARE_STEP")                     # a cash redemption creates no shares: determined zero
        self.assertEqual([(x["code"], x["action"], x["kind"]) for x in r["BLOCKED_SHARE_POLICY"]["reasons"]], [("SHARE_POLICY_MISSING", "C1M", "BLOCKED")])
        self.assertEqual(r["BLOCKED_SHARE_POLICY"]["engine_recorded"], {"issued": "0", "after": "100000000"})   # kept, labelled as the engine's figure
        self.assertEqual([(x["code"], x["kind"]) for x in r["EQUITY_UNRESOLVED"]["reasons"]], [("UNRESOLVED_SHARE_COUNT", "UNRESOLVED")])
        self.assertEqual((r["SUPPORTED_FLOOR_NO_CASH"]["basis"], r["SUPPORTED_FLOOR_NO_CASH"]["after"]), ("SHARES_ISSUED", "100333333"))
        fo = FC.share_reading(F.run(CASES["FOLLOW_ON_EQUITY"]), CASES["FOLLOW_ON_EQUITY"])
        self.assertEqual((fo["state"], fo["issued_by_step"]), ("UNDETERMINED", [{"action": "EQ9", "new_shares": "300000"}]))

    def test_cash_that_depends_on_the_blocked_step_is_named(self):
        for name, what in (("MIXED_BLOCKED", "CASH_LEG_NOT_RUN"), ("CASH_IN_LIEU_MISSING", "CASH_IN_LIEU_NOT_RUN")):
            rd = FC.share_reading(F.run(CASES[name]), CASES[name]); self.assertEqual([x["what"] for x in rd["cash_dependent"]], [what], name)
        for name in ("BLOCKED_SHARE_POLICY", "UNSUPPORTED_PIK", "CONVERSION_TERM_MISSING", "FOLLOW_ON_EQUITY"):       # a conversion creates no cash: cash stays computable
            self.assertEqual(FC.share_reading(F.run(CASES[name]), CASES[name])["cash_dependent"], [], name)
        h = FV.result_html("fr", F.run(CASES["MIXED_BLOCKED"]), CASES["MIXED_BLOCKED"])
        self.assertIn("excluent la part en espèces (500 000) de MX", _html.unescape(h).replace(" ", " "))
        self.assertIn('data-control="CASH_DEPENDS_ON_BLOCKED_STEP"', FV.result_html("en", F.run(CASES["CASH_IN_LIEU_MISSING"]), CASES["CASH_IN_LIEU_MISSING"]))


class Surfaces(unittest.TestCase):
    """On 4cfc2a72: an equity issue of unknown timing showed 'new shares: 0 · shares after: 100,000,000'; an unresolved equity count showed
    '—'; the JSON export carried result.shares {issued 0, after 100000000} for DC06e with nothing saying it is not a determined count."""
    def test_page_preview_brief_en_fr(self):
        for name, (st_, iss, aft, _c) in EXPECT.items():
            for lang in ("en", "fr"):
                h = FV.result_html(lang, F.preview(copy.deepcopy(CASES[name]))["result"], CASES[name]); txt = shares_text(h)
                self.assertIn(f'data-share-reading="{st_}"', h, (name, lang))
                if st_ == "UNDETERMINED":
                    self.assertIn("non déterminé" if lang == "fr" else "not determined", txt, (name, lang))
                    self.assertNotRegex(txt, r"(after|après)\s*:\s*100[ ,]000[ ,]000", (name, lang))
                    self.assertIn('data-control="SHARES_NOT_DETERMINED"', h, (name, lang))
                else:
                    self.assertNotIn("data-shares-not-determined", h, (name, lang))
                    self.assertIn(f'data-shares-after="{aft}"', h, (name, lang))
        h = FV.result_html("en", F.run(CASES["EQUITY_TIMING_UNKNOWN"]), CASES["EQUITY_TIMING_UNKNOWN"])
        self.assertIn('data-share-reasons="TIMING_UNKNOWN:EQ9"', h); self.assertIn("EQ9 would issue shares but is not run in this plan (date unknown)", U(h))
        self.assertNotIn("per share", U(h).lower())                                         # the plan engine states no per-share figure

    def test_saved_plan_routes_compare_and_json_export(self):
        with tempfile.TemporaryDirectory() as td:
            dk = Desk(td); R.mark_isolated(dk.root, "test"); pj = P.create(dk, name="XB", question="q"); ids = {}
            for name in ("BLOCKED_SHARE_POLICY", "SUPPORTED_FLOOR_NO_CASH", "EQUITY_TIMING_UNKNOWN", "EQUITY_UNRESOLVED"):
                ids[name] = F.save(dk, CASES[name], F.preview(CASES[name])["token"], project=pj["id"])["id"]
            for lang, nd in (("en", "not determined"), ("fr", "non déterminé")):
                for name in ("EQUITY_TIMING_UNKNOWN", "BLOCKED_SHARE_POLICY"):
                    for fpm in ([], ["brief"]):
                        q = {"pid": [pj["id"]], "plan": [ids[name]]} | ({"fpm": fpm} if fpm else {})
                        self.assertIn(nd, shares_text(FV.v_funding(dk, lang, q, "x").decode()), (name, lang, fpm))
                cmp = FV.v_compare(dk, lang, {"pid": [pj["id"]], "plans": [f'{ids["EQUITY_TIMING_UNKNOWN"]},{ids["SUPPORTED_FLOOR_NO_CASH"]}']}, "x").decode()
                self.assertIn('data-shares-not-determined="1"', cmp); self.assertIn("100,333,333" if lang == "en" else "100 333 333", U(cmp))
                self.assertNotRegex(U(cmp), r"100[ ,]000[ ,]000")
            for name, st_ in (("BLOCKED_SHARE_POLICY", "UNDETERMINED"), ("SUPPORTED_FLOOR_NO_CASH", "DETERMINED")):
                body, ct, fn = FV.funding_json(dk, {"plan": [ids[name]]}); doc = json.loads(body)
                self.assertEqual(doc.get("share_reading", {}).get("state"), st_, name)
                self.assertEqual(doc["result"]["result_digest"][:16], PINNED[name][0], name)          # the engine result travels unchanged
                self.assertEqual(doc["projection"]["projection_digest"][:16], PINNED[name][1], name)
            doc = json.loads(FV.funding_json(dk, {"plan": [ids["BLOCKED_SHARE_POLICY"]]})[0])
            self.assertEqual((doc["share_reading"]["issued"], doc["share_reading"]["after"], doc["share_reading"]["reasons"][0]["code"]), (None, None, "SHARE_POLICY_MISSING"))
            self.assertEqual((doc["result"]["shares"]["issued"], doc["result"]["shares"]["after"]), ("0", "100000000"))


def _t(v):
    return {"value": v, "origin": "ASSUMPTION"}


def conv_alt(i="CV-X", features=None, unit="shares"):
    a = {"schema": FN.SCHEMA, "fictional": True, "id": i, "kind": "CONVERSION", "label": f"Conversion {i}", "money_unit": "USD", "share_unit": unit, "price_unit": "USD per share",
         "terms": {"instrument": _t("N7"), "original_principal": _t("1000000"), "conversion_price": _t("3"), "existing_shares": _t("100000000"), "cash_interest_due": _t("0"), "interest_date": _t("2027-06-30"),
                   "date": _t("2027-06-30"), "paying_use": _t("debt"), "share_class": _t("common"), "fractional_share_policy": _t("ROUND_DOWN_NO_CASH")}}
    if features:
        a["features"] = list(features)
    return a


class FinancingAlternatives(unittest.TestCase):
    """On 4cfc2a72 a conversion alternative with PIK interest (unsupported) showed new shares 333,333, shares after 100,333,333 and 0.33 %
    ownership as determined, and a share count stated in single shares appeared under 'New shares (millions)'."""
    def setUp(self):
        cal = copy.deepcopy(FN.fixture_calendar("F3")); cal["unit"] = "USD"; cal["opening_shares"] = "100000000"; cal["accounts"][0]["opening"] = "20"
        self.res = FN.compare(cal, [conv_alt(), conv_alt("CV-P", ["PIK_INTEREST"])], question="fictional")

    def test_engine_outputs_unchanged(self):
        c = {x["id"]: x for x in self.res["columns"]}
        self.assertEqual((c["CV-P"]["new_shares"], c["CV-P"]["post_shares"]), ("333333", "100333333"))      # preview digests and saved comparisons unchanged

    def test_unsupported_feature_and_unit_in_compare_en_fr(self):
        units = {"CV-X": "shares", "CV-P": "shares"}
        for lang, nd in (("en", "not determined"), ("fr", "non déterminé")):
            h = FNV.compare_html(lang, self.res, "PJ-1", "SC-1", "CV-X,CV-P", units=units); txt = U(h)
            self.assertIn('data-shares-not-determined="CV-P"', h); self.assertIn(nd, txt); self.assertIn("PIK_INTEREST", txt)
            self.assertNotIn("(millions)", txt); self.assertIn("333,333 shares" if lang == "en" else "333 333 shares", txt)
            self.assertNotIn("0.33 %" if lang == "en" else "0,33 %", txt.split("Conversion CV-P")[-1].split("Not given")[0].split("Non donné")[0][-400:])
        h = FNV.compare_html("en", self.res, "PJ-1", "SC-1", "CV-X", units={"CV-X": "millions of shares"})
        self.assertIn("New shares (millions)", U(h))                                         # unchanged where every column is in millions

    def test_preview_and_read_corrections(self):
        for lang in ("en", "fr"):
            pv = FNV.preview_html(lang, FN.preview(conv_alt("CV-P", ["PIK_INTEREST"])))
            self.assertEqual(re.findall(r'data-shares-not-determined="([a-z_]+)"', pv), ["new_shares", "post_shares"])
            rc = FNV.read_corrections(lang, self.res["columns"], {"CV-X": "shares", "CV-P": "shares"})
            self.assertIn('data-shares-not-determined="CV-P"', rc); self.assertIn('data-share-unit="shares"', rc)
            if lang == "fr":
                self.assertIsNone(re.search(r" [;:!?]|'", _html.unescape(re.sub(r"<[^>]+>", "", rc))))       # U+00A0 before ; : and typographic apostrophes
        self.assertEqual(FNV.share_nd(dict(conv_alt("CV-T", ["TAX"]), unsupported=[{"feature": "TAX"}])), [])         # tax does not change a share count


if __name__ == "__main__":
    unittest.main()
