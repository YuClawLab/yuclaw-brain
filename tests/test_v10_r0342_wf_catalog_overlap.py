"""R03-42 worker wf (worker check (Claude), not Codex): Canadian catalog pages and the typed holdings overlap. FICTIONAL data in temp dirs.

WF-01  French catalog pages (/canada ETF and company cards): a no-break space before ; : ! ? in the page's own phrases (catalog phrase table,
       the 'extrait original (anglais)' label, the completion warning, the listing-state words). Before (3dee21eb): plain spaces.
WF-02  /project/etf overlap of two typed snapshots: a snapshot declared COMPLETE whose document leaves weight unattributed (the UNKNOWN remainder)
       is disclosed beside the overlap with the most it can hide (min(a+x, b+y) <= min(a,b)+x+y). The overlap value, status and digest are unchanged.
       Before (3dee21eb): 'Overlap 30%' with no word about the 20% the document does not attribute.
WF-03  The same page in French: the overlap's limitation and the refusal reasons are French (English page unchanged). Before: English on the
       French page ('ZZA: PARTIAL snapshot (2026-12-31)', 'lines keyed only by listing line ...').
WF-04  /project/etf relationship view (FR): labels and phrases take a no-break space before : and ; ('Relation : détention directe',
       'Attribution brute longue connue : 12,5 %', '« quotation »'). Before (3dee21eb): 'Relation: détention directe' (no space) and plain spaces."""
import html
import json
import pathlib
import re
import shutil
import tempfile
import unittest
from decimal import Decimal as D

from v9.delta import canada_view as CV, desk as K, etf_view as EV, etfrel as ER, holdings_view as HV, practice as PR, prep as PRP, rproject as P

NB = " "
HEAD = '﻿Fund Holdings as of,"Dec 31, 2026"\n \nTicker,Name,Sector,Asset Class,Market Value,Weight (%),Notional Value,Shares,Price,Location,Exchange,Currency,FX Rate,Market Currency\n'
ROW = lambda tk, nm, w: f'"{tk}","{nm}","Energy","Equity","{w}","{w}","{w}","10.00","1.00","Canada","Toronto Stock Exchange","CAD","1.00","CAD"\n'
CASH = lambda w: f'"CAD","CAD CASH","Cash and/or Derivatives","Cash","{w}","{w}","{w}","{w}","1.00","Canada","-","CAD","1.00","CAD"\n'


def text(b: bytes) -> str:
    return re.sub(r"[ \t\r\n]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", b.decode("utf-8"))))           # ASCII whitespace only: no-break spaces are kept


def plain_space_before_punct(t: str) -> list:
    return sorted({m.group(0) for m in re.finditer(r"\S{0,20} [;:!?](?=\s)", t)})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp()); self.ws = self.tmp / "ws"; PRP.init(self.ws, label="R03-42 wf test (FICTIONAL)")
        cat = PR.catalog()
        e = cat["etfs"]["ZZEF"]
        e["fees"] = [{"component": "management fee", "value_percent": "0.55", "period": "not stated on the page; retrieved 2027-01-04"}]
        e["share_class"] = "units"; e["identity_evidence"] = ["FICTIONAL units of ZZEF are listed on the TSX"]; e["currency_note"] = "trading currency CAD (FICTIONAL)"
        e["corporate_actions"] = [{"event": "FICTIONAL 10-for-1 unit split announced", "consequence": "raw prices must be split-adjusted"}]
        cat["companies"]["ZZNR"].update({"listing": {"listing_id": "FICT:ZZNR:CAD", "next_source": None, "evidence": [{"quote": "FICTIONAL Northern Resources common shares are listed on the TSX under the symbol ZZNR"}]},
                                         "exposure": "Fictional energy", "reporting_currency": "CAD", "card_status": "IDENTITY_ONLY", "etf_weights": [], "observations": [], "gaps": [], "ticker": "ZZNR"})
        (self.ws / "desk/canada/CATALOG_v1.json").write_text(json.dumps(cat, ensure_ascii=False)); (self.ws / "desk/canada/CURRENT.txt").write_text("CATALOG_v1.json\n")
        self.d = K.Desk(self.ws / "desk")

    def tearDown(self):
        shutil.rmtree(self.tmp)


class FrenchCatalogTypography(Base):
    def test_fr_cards_put_a_no_break_space_before_double_punctuation(self):
        e_fr = text(CV.v_etf(self.d, "fr", {"t": ["ZZEF"]})); c_fr = text(CV.v_company(self.d, "fr", {"t": ["ZZNR"]}))
        self.assertIn(f"extrait original (anglais){NB}: «{NB}FICTIONAL units of ZZEF are listed on the TSX{NB}»", e_fr)
        self.assertIn(f"non indiquée sur la page{NB}; récupéré le 2027-01-04", e_fr)                                  # catalog phrase table (cf)
        self.assertIn(f"fiche{NB}; une date passée", e_fr)                                                             # completion warning
        self.assertIn(f"Non établie{NB}: des éléments manquent", c_fr)                                                 # listing-state words
        self.assertEqual(plain_space_before_punct(e_fr), []); self.assertEqual(plain_space_before_punct(c_fr), [])

    def test_english_cards_unchanged_in_wording(self):
        e_en = text(CV.v_etf(self.d, "en", {"t": ["ZZEF"]}))
        self.assertIn("“FICTIONAL units of ZZEF are listed on the TSX”", e_en); self.assertIn("not stated on the page; retrieved 2027-01-04", e_en)
        self.assertNotIn(NB + ";", e_en)

    def test_nbsp_helper_leaves_identifiers_and_existing_spacing_alone(self):
        self.assertEqual(CV._nbsp("XTSE:ZZEF:CAD ; a ; b : c ! d ? e"), f"XTSE:ZZEF:CAD{NB}; a{NB}; b{NB}: c{NB}! d{NB}? e")
        self.assertEqual(CV._nbsp("12:30 UTC; x"), "12:30 UTC; x")                                                    # no space before: untouched
        self.assertEqual(CV._nbsp(f"a{NB}; b"), f"a{NB}; b")


class OverlapDisclosure(Base):
    def setUp(self):
        super().setUp(); self.pid = P.create(self.d, name="wf", question="q")["id"]

    def add(self, name, body, tk):
        p = self.tmp / name; p.write_text(body, encoding="utf-8")
        return PRP.add_document(self.ws, p, ticker=tk, name=tk, url=f"fictional:t/{name}", published="2027-01-05", retrieved="2027-01-05T00:00:00Z", title=f"FICTIONAL {name}", form="FICTIONAL")["sha256"]

    def snap(self, sha, fund, cov="COMPLETE"):
        q = {"sha": sha, "mode": "CSV", "fund": fund, "mic": "XTSE", "cls": "units", "ccy": "CAD", "basis": "NAV", "cov": cov, "map": "QQ=ZZNR\nRR=ZZRR\nSS=ZZSS", "pid": self.pid}
        q["token"] = HV._token(HV.snapshot(self.d, {k: [v] for k, v in q.items()})); self.assertEqual(HV.post(self.d, "/project/holdings/save", q, {}, "en", "x")[0], "redirect")

    def page(self, lang, a="ZZA", b="ZZB"):
        return EV.v_etf(self.d, lang, {"pid": [self.pid], "ov": ["1"], "ova": [a], "ovb": [b]}, "x").decode()

    def test_unattributed_remainder_is_disclosed_and_the_overlap_is_unchanged(self):
        # ZZA: Q 30 %, R 20 %, cash 30 % -> the document attributes 80 %; declared COMPLETE. ZZB: Q 10 %, R 40 %, S 50 %.
        self.snap(self.add("a.csv", HEAD + ROW("QQ", "Q", "30.00") + ROW("RR", "R", "20.00") + CASH("30.00"), "ZZA"), "ZZA")
        self.snap(self.add("b.csv", HEAD + ROW("QQ", "Q", "10.00") + ROW("RR", "R", "40.00") + ROW("SS", "S", "50.00"), "ZZB"), "ZZB")
        sn = {f: r["body"] for f, r in EV._snaps(self.d, self.pid).items()}
        ov = ER.overlap(sn["ZZA"], sn["ZZB"])
        self.assertEqual((ov["status"], ov["overlap"]), ("COMPUTED", "0.30"))                                          # min(.30,.10) + min(.20,.40)
        self.assertEqual({k: D(v) for k, v in ov["unattributed"].items()}, {"ZZA": D("0.2")}); self.assertEqual(D(ov["understated_by_at_most"]), D("0.2"))
        en, fr = self.page("en"), self.page("fr")
        self.assertRegex(en, r'data-overlap-unattributed="0\.20?"'); self.assertIn("Not attributed by the document: ZZA 20%", text(en.encode()))
        self.assertIn("can be understated by at most 20%", text(en.encode()))
        self.assertRegex(text(fr.encode()), f"Non attribué par le document{NB}: ZZA 20[ {NB}]%"); self.assertRegex(text(fr.encode()), f"sous-estimé d’au plus 20[ {NB}]%")

    def test_no_remainder_no_disclosure_and_same_digest_keys(self):
        self.snap(self.add("a.csv", HEAD + ROW("QQ", "Q", "30.00") + ROW("RR", "R", "20.00") + CASH("50.00"), "ZZA"), "ZZA")
        self.snap(self.add("b.csv", HEAD + ROW("QQ", "Q", "10.00") + ROW("RR", "R", "40.00") + ROW("SS", "S", "50.00"), "ZZB"), "ZZB")
        sn = {f: r["body"] for f, r in EV._snaps(self.d, self.pid).items()}
        ov = ER.overlap(sn["ZZA"], sn["ZZB"])
        self.assertNotIn("unattributed", ov); self.assertNotIn("data-overlap-unattributed", self.page("en"))
        from v9.delta import workspace as w
        self.assertEqual(ov["overlap_digest"], w.digest({k: ov[k] for k in ("funds", "as_of", "weight_basis", "overlap", "common_keys", "largest")}))

    def test_french_page_says_the_limitation_and_refusal_reasons_in_french(self):
        self.snap(self.add("a.csv", HEAD + ROW("QQ", "Q", "30.00") + ROW("RR", "R", "20.00") + CASH("50.00"), "ZZA"), "ZZA", cov="PARTIAL")
        self.snap(self.add("b.csv", HEAD + ROW("QQ", "Q", "10.00") + ROW("RR", "R", "40.00") + ROW("SS", "S", "50.00"), "ZZB"), "ZZB")
        fr, en = text(self.page("fr").encode()), text(self.page("en").encode())
        self.assertIn(f"ZZA{NB}: relevé partiel (2026-12-31)", fr); self.assertNotIn("PARTIAL snapshot", fr)
        self.assertIn("ZZA: PARTIAL snapshot (2026-12-31)", en)                                                       # English unchanged
        self.snap(self.add("c.csv", HEAD + ROW("QQ", "Q", "30.00") + ROW("RR", "R", "20.00") + CASH("50.00"), "ZZA"), "ZZA")
        fr2 = text(self.page("fr").encode())
        self.assertIn("ne sont pas regroupées entre bourses", fr2); self.assertNotIn("lines keyed only by listing line", fr2)


class RelationshipViewFrench(OverlapDisclosure):
    STMT = "<html><body><p>FICTIONAL CONTROL DOCUMENT</p><p>Northern Resources did not pay the January note; the instalment remains outstanding.</p></body></html>"
    Q = "Northern Resources did not pay the January note; the instalment remains outstanding."

    def test_fr_relationship_view_uses_french_punctuation_and_en_is_unchanged(self):
        self.snap(self.add("a.csv", HEAD + ROW("QQ", "Q", "12.50") + ROW("RR", "R", "30.00") + CASH("57.50"), "ZZA"), "ZZA")
        s1 = self.add("n.html", self.STMT, "ZZNR")
        q = lambda lang: {"pid": [self.pid], "go": ["1"], "fund": ["ZZA"], "company": ["ZZNR"], "cond": ["STATEMENT"], "csha": [s1], "cq": [self.Q], "cdate": ["2027-01-15"]}
        fr, en = text(EV.v_etf(self.d, "fr", q("fr"), "x")), text(EV.v_etf(self.d, "en", q("en"), "x"))
        self.assertIn(f"Relation{NB}: détention directe", fr); self.assertIn(f"Attribution brute longue connue{NB}: 12,5", fr)
        self.assertIn(f"Énoncé{NB}: «{NB}Northern Resources did not pay", fr); self.assertIn(f"Hypothèses{NB}:", fr)
        own = re.sub(re.escape(self.Q), "", fr)                                                                         # the quotation keeps its own punctuation
        self.assertEqual([x for x in plain_space_before_punct(own) if "supposée" not in x], [])                        # prep banner (prep.py) is outside this page's tables
        self.assertNotRegex(own, r"[A-Za-zéèàù)][:;] ")
        self.assertIn("Relationship: direct holding", en); self.assertIn("Statement: “Northern Resources did not pay", en)


if __name__ == "__main__":
    unittest.main()
