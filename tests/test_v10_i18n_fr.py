"""French display layer: stored English text is shown in French where translated; source excerpts are never translated."""
from v9.delta import i18n_fr as F
from v9.delta import thesis as T


def test_engine_strings_and_patterns():
    for s in T.LIMITS if hasattr(T, "LIMITS") else []:
        assert F.fr(s) != s
    assert F.fr("2030: margin -746.483395 USD millions — unmet funding requirement of 746.483395 (not money held; no new financing assumed)").startswith("2030 : marge de -746.483395 millions de USD — besoin de financement")
    assert F.fr("Y2: margin 489.3 CAD millions — the condition holds with this margin; a change larger than the margin in this period breaks it").startswith("Y2 : marge de 489.3 millions de CAD")
    assert F.fr("CAD (XBRL units of the 40-F filed 2026-02-13)") == "CAD (unités XBRL du 40-F déposé le 2026-02-13)"
    assert F.fr("only 10 positions (84.8%) are disclosed in this document; the rest is not shown and is never rescaled").startswith("seulement 10 positions (84.8 %)")


def test_unknown_text_and_source_excerpts_unchanged():
    q = "The 2030 Convertible Notes will mature on May 15, 2030, unless earlier repurchased, redeemed or converted"
    assert F.fr(q) == q                                   # a source passage is never rewritten
    assert F.fr("") == "" and F.fr(None) is None


def test_views_label_original_excerpts():
    from v9.delta import thesis_view as TV, canada_view as CV
    assert TV._orig("x", "fr") == "extrait original (anglais)\u00a0: «\u00a0x\u00a0»" and TV._orig("x", "en") == "x"
    assert CV._q("x", "fr").startswith("extrait original (anglais)") and CV._q("x", "en") == "“x”"
